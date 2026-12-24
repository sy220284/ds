from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import ds.methods as methods


WIDE = {
    "id": "atl-01-b6afe7789a12",
    "name": "广角贴近",
    "category": "01",
    "target": "camera.lens_mm",
    "params": {
        "focal_mm": {"type": "integer", "default": 24, "min": 14, "max": 35, "unit": "mm"},
        "subject_m": {"type": "number", "default": 1.2, "min": 0.2, "max": 3, "unit": "m"},
        "foreground_m": {"type": "number", "default": 0.5, "min": 0.05, "max": 2, "unit": "m"},
        "subject_position": {"type": "enum", "default": "左三分位", "choices": ["左三分位", "右三分位"]},
        "foreground": {"type": "string", "default": "窗边木框"},
        "keep_vertical": {"type": "boolean", "default": True},
    },
    "template": "用{focal_mm} mm镜头，主体放在离机位{subject_m}米的{subject_position}；"
                "{foreground}处于{foreground_m}米；校准垂线：{keep_vertical}。",
    "checks": ["{foreground}不能遮住主体下巴。", "主体和近物各自可辨。"],
    "constraints": [
        {"left": "foreground_m", "op": "lt", "right": "subject_m", "message": "前景必须比主体更靠近机位。"},
    ],
}
POSE = {
    "id": "atl-15-c6afe7789a12",
    "name": "单腿承重",
    "category": "15",
    "target": "subjects.{subject}.pose",
    "params": {
        "weight_on": {"type": "enum", "default": "右腿", "choices": ["左腿", "右腿"]},
        "hip_shift": {"type": "integer", "default": 4, "min": 0, "max": 15, "unit": "cm"},
    },
    "template": "重心放到{weight_on}，骨盆向支撑脚平移{hip_shift}厘米，上半身不要整体倾倒。",
    "checks": "非承重脚仍可触地。",
}


class MethodEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "method_data").mkdir()
        self.addCleanup(methods._method_index.cache_clear)
        methods._method_index.cache_clear()
        # Only the method pack is synthetic. Leave the separate scope reviews
        # and other packages on their real resource loaders, even on first import.
        resources = patch.object(methods, "resources")
        resources.start().files.return_value = self.root
        self.addCleanup(resources.stop)
        self.write("test-pack.json", [WIDE, POSE])

    def write(self, name, data):
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        (self.root / "method_data" / name).write_text(text, encoding="utf-8")

    def assert_method_error(self, code, call, parameter=None):
        with self.assertRaises(methods.MethodError) as caught:
            call()
        self.assertEqual(caught.exception.code, code)
        if parameter is not None:
            self.assertEqual(caught.exception.parameter, parameter)
        return caught.exception

    def test_loads_all_json_lists_and_exposes_independent_schema_copies(self):
        self.write("test-pack.json", [WIDE])
        self.write("second.json", [POSE])
        catalog = methods.load_methods()
        self.assertEqual(list(catalog), [WIDE["id"], POSE["id"]])
        catalog[WIDE["id"]]["params"]["focal_mm"]["default"] = 99
        self.assertEqual(methods.method_schema(WIDE["id"])["params"]["focal_mm"]["default"], 24)

    def test_uses_actual_distinct_templates_and_resolved_defaults(self):
        first = methods.render_method(WIDE["id"])
        second = methods.render_method(POSE["id"], {"weight_on": "左腿", "hip_shift": 0})
        self.assertIn("用24 mm镜头", first["instruction"])
        self.assertIn("校准垂线：是", first["instruction"])
        self.assertIn("窗边木框不能遮住主体下巴", first["checks"][0])
        self.assertEqual(second["target"], "subjects.{subject}.pose")
        self.assertIn("左腿", second["instruction"])
        self.assertIn("0厘米", second["instruction"])
        self.assertEqual(second["checks"], ["非承重脚仍可触地。"])

    def test_parameter_overrides_are_typed_and_keep_chinese_and_braces_as_data(self):
        overrides = {
            "focal_mm": 35, "subject_m": 1.05, "foreground_m": 0.65,
            "subject_position": "右三分位", "foreground": "衣角 {轮廓}", "keep_vertical": False,
        }
        actual = methods.render_method(WIDE["id"], overrides)
        self.assertEqual(actual["parameters"], overrides)
        self.assertIn("衣角 {轮廓}处于0.65米", actual["instruction"])
        self.assertIn("校准垂线：否", actual["instruction"])
        self.assertEqual(actual, methods.render_method(WIDE["id"], dict(reversed(list(overrides.items())))))

    def test_data_preserves_literal_delimiters_and_does_not_use_eval(self):
        record = deepcopy(POSE)
        record["template"] += "同时保留 {{腰线}}。"
        self.write("test-pack.json", [record])
        self.assertIn("保留 {腰线}", methods.render_method(POSE["id"])["instruction"])

    def test_unknown_technique_or_parameter_has_stable_error(self):
        error = self.assert_method_error("UNKNOWN_METHOD", lambda: methods.render_method("not-registered"))
        self.assertEqual(error.method_id, "not-registered")
        self.assert_method_error(
            "UNKNOWN_PARAMETER", lambda: methods.render_method(WIDE["id"], {"focus_mm": 28}), "focus_mm",
        )
        self.assert_method_error("INVALID_PARAMETERS", lambda: methods.render_method(WIDE["id"], []))

    def test_negative_cases_distinguish_type_range_and_enum(self):
        invalid = [
            ("focal_mm", True, "INVALID_PARAMETER_TYPE"),
            ("focal_mm", 24.0, "INVALID_PARAMETER_TYPE"),
            ("focal_mm", 13, "PARAMETER_OUT_OF_RANGE"),
            ("focal_mm", 36, "PARAMETER_OUT_OF_RANGE"),
            ("subject_m", False, "INVALID_PARAMETER_TYPE"),
            ("subject_m", math.inf, "INVALID_PARAMETER_TYPE"),
            ("subject_m", math.nan, "INVALID_PARAMETER_TYPE"),
            ("subject_position", "中心", "INVALID_PARAMETER_CHOICE"),
            ("foreground", "   ", "INVALID_PARAMETER_TYPE"),
            ("foreground", "\ud800", "INVALID_PARAMETER_TYPE"),
            ("keep_vertical", 1, "INVALID_PARAMETER_TYPE"),
        ]
        for key, value, code in invalid:
            with self.subTest(key=key, value=repr(value)):
                self.assert_method_error(code, lambda: methods.render_method(WIDE["id"], {key: value}), key)

    def test_relational_check_rejects_each_individually_valid_but_conflicting_pair(self):
        error = self.assert_method_error(
            "CONSTRAINT_FAILED", lambda: methods.render_method(WIDE["id"], {"foreground_m": 1.3}),
            "foreground_m",
        )
        self.assertIn("前景必须比主体更靠近机位", str(error))
        self.assertEqual(methods.render_method(WIDE["id"], {"foreground_m": 1.3, "subject_m": 1.7})["parameters"]["subject_m"], 1.7)

    def test_bad_rule_data_is_not_mistaken_for_a_user_input_error(self):
        alternatives = (
            "{weight_on} {who} {hip_shift}",
            "{weight_on} {hip_shift.attr}",
            "{weight_on} {hip_shift[0]}",
            "{weight_on} {hip_shift!r}",
            "{weight_on} {hip_shift:}",
            "{weight_on} {hip_shift:02d}",
            "{weight_on} {hip_shift",
            "{weight_on}",
        )
        for template in alternatives:
            with self.subTest(template=template):
                record = deepcopy(POSE)
                record["template"] = template
                self.write("test-pack.json", [record])
                self.assert_method_error("INVALID_METHOD_DATA", methods.load_methods)

    def test_schema_rejects_inconsistent_defaults_and_unusable_constraints(self):
        for edit in ("enum", "range", "default", "constraint", "checks"):
            with self.subTest(edit=edit):
                record = deepcopy(WIDE)
                if edit == "enum":
                    record["params"]["subject_position"]["choices"] = ["靠左"]
                elif edit == "range":
                    record["params"]["focal_mm"]["min"] = 100
                elif edit == "default":
                    record["params"]["foreground_m"]["default"] = 1.5
                elif edit == "constraint":
                    record["constraints"][0]["left"] = "foreground"
                else:
                    record["checks"] = ["{unknown}"]
                self.write("test-pack.json", [record])
                self.assert_method_error("INVALID_METHOD_DATA", methods.load_methods)

    def test_loader_rejects_duplicate_ids_duplicate_keys_or_nonfinite_json(self):
        for data in [json.dumps([WIDE, WIDE]), '[{"id":"x","id":"y"}]', '[{"test":NaN}]']:
            with self.subTest(data=data[:65]):
                self.write("test-pack.json", data)
                self.assert_method_error("INVALID_METHOD_DATA", methods.load_methods)

    def test_structured_writes_return_resolved_typed_values(self):
        record = deepcopy(WIDE)
        record["target"] = "camera.distance"
        record["writes"] = {
            "camera.lens_mm": {"param": "focal_mm"},
            "aspect_ratio": "16:9",
        }
        self.write("test-pack.json", [record])
        actual = methods.render_method(WIDE["id"], {"focal_mm": 30})
        self.assertEqual(actual["writes"], {"camera.lens_mm": 30, "aspect_ratio": "16:9"})
        self.assertEqual(actual["target"], "camera.distance")
        self.assertEqual(methods.method_schema(WIDE["id"])["writes"]["camera.lens_mm"], {"param": "focal_mm"})

    def test_writes_cannot_replace_primary_target_or_reference_missing_parameters(self):
        for writes in (
            {"camera.lens_mm": 22},
            {"camera": 1},
            {"camera.angle": {"param": "missing"}},
            {"camera.angle": {"param": "focal_mm", "then": "unexpected"}},
            {"camera.angle": None},
            {"invalid path": False},
        ):
            with self.subTest(writes=writes):
                record = deepcopy(WIDE)
                record["writes"] = writes
                self.write("test-pack.json", [record])
                self.assert_method_error("INVALID_METHOD_DATA", methods.load_methods)

    def test_loader_supports_zip_traversable_resources(self):
        archive = self.root / "embedded.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("ds/method_data/01.json", json.dumps([WIDE], ensure_ascii=False))
        with zipfile.ZipFile(archive) as bundle:
            with patch.object(methods.resources, "files", return_value=zipfile.Path(bundle, "ds/")):
                self.assertIn("24 mm", methods.render_method(WIDE["id"])["instruction"])


if __name__ == "__main__":
    unittest.main()
