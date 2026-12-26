"""Typed light-rig checks with synthetic scenes and no image rendering."""
import copy
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import unittest

try:
    from ds import lighting
except ImportError:
    lighting = None


def rig():
    return {
        "description": "临海旧邮局内完成递信动作；信封不能被亮窗压下去。",
        "lights": [
            {
                "id": "warm_edge", "role": "rim", "label": "纸边缘光", "target": {"kind": "prop", "label": "奶油白信封"},
                "azimuth_deg": 135, "elevation_deg": 28, "color": "淡琥珀", "modifier": "grid", "quality": "defined",
                "distance_m": 1.8, "size_m": .32, "kelvin": 3800,
            },
            {
                "id": "window", "role": "key", "label": "北窗主光", "target": {"kind": "subjects", "ids": ["cen", "ling"]},
                "azimuth_deg": -55, "elevation_deg": 20, "modifier": "diffusion", "quality": "soft",
                "distance_m": 2.8, "size_m": 1.2, "kelvin": 6200, "relative_ev": 0,
            },
            {
                "id": "bounce", "role": "fill", "target": {"kind": "subjects", "ids": ["cen", "ling"]},
                "azimuth_deg": 25, "elevation_deg": 2, "modifier": "bounce", "falloff": "gentle", "relative_ev": -1.5,
            },
            {
                "id": "desk_lamp", "role": "practical", "label": "桌上可见黄铜灯", "target": {"kind": "background", "label": "后排信格"},
                "modifier": "lampshade", "kelvin": 2800, "color": "少量柔暖",
            },
        ],
        "ambient": {"description": "墙面回一点漫反光", "kelvin": 6000, "color": "中性偏冷"},
        "reference_light": "window",
        "checks": ["信封的亮边不要糊掉邮戳；两人的眼窝都有细节。"],
    }


class LightingTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(lighting, "typed light module not implemented")

    def codes(self, value, subject_ids=None):
        return {issue["code"] for issue in lighting.validate_light(value, subject_ids)}

    def test_legacy_string_and_existing_light_map_do_not_opt_in(self):
        for legacy in ("阴窗柔光", {"description": "窗侧入光", "direction": "镜头左", "quality": "柔光"},
                       {"ambient": "原有环境描述", "reference_light": "legacy prose"}):
            with self.subTest(legacy=legacy):
                self.assertFalse(lighting.is_typed_light(legacy))
                self.assertEqual(lighting.validate_light(legacy, {"a"}), [])

    def test_role_order_and_camera_relative_direction_are_described_visually(self):
        value = rig()
        self.assertEqual(lighting.validate_light(value, {"cen", "ling"}), [])
        visual = lighting.format_light_visual(value)
        fragments = ("北窗主光", "画面左前方", "补光", "纸边缘光", "画面右后方", "桌上可见黄铜灯",
                     "后排信格", "墙面回一点漫反光", "信封的亮边不要糊掉邮戳")
        locations = [visual.index(piece) for piece in fragments]
        self.assertEqual(locations, sorted(locations))
        self.assertIn("cen、ling", visual)
        for technical in ("6200", "-55°", "1.2 m", "-1.5 EV"):
            self.assertNotIn(technical, visual)
        self.assertIn("柔", visual)

    def test_numeric_settings_keep_physical_dimensions_and_explicit_ev_reference(self):
        value = rig()
        snapshot = copy.deepcopy(value)
        settings = lighting.format_light_settings(value)
        for piece in ("方位 -55°", "仰角 +20°", "2.8 m", "1.2 m", "6200 K", "0 EV", "-1.5 EV", "北窗主光", "6000 K"):
            self.assertIn(piece, settings)
        self.assertIn("亮度意图", settings)
        self.assertNotIn("照度比", settings)
        self.assertNotIn("瓦", settings)
        formatted = lighting.format_light(value)
        self.assertIn(lighting.format_light_visual(value), formatted)
        self.assertIn(settings, formatted)
        self.assertEqual(value, snapshot)

    def test_no_automatic_kelvin_to_observed_hue(self):
        value = {"lights":[{"id":"s","role":"key","target":{"kind":"scene"},"azimuth_deg":0,"elevation_deg":0,"kelvin":2900}]}
        visual = lighting.format_light_visual(value)
        self.assertNotIn("暖", visual)
        self.assertNotIn("2900", visual)
        self.assertIn("2900 K", lighting.format_light_settings(value))

    def test_only_practicals_can_omit_both_angles(self):
        base = {"id": "lamp", "role": "practical", "target": {"kind": "scene"}}
        self.assertEqual(lighting.validate_light({"lights":[base]}), [])
        self.assertEqual(lighting.format_light_settings({"lights":[base]}), "")
        for invalid in ({**base, "role": "key"}, {**base, "azimuth_deg": 20}):
            with self.subTest(invalid=invalid):
                self.assertIn("LIGHT_MISSING_ANGLES", self.codes({"lights":[invalid]}))
        overhead = {"lights":[{**base, "role":"key", "azimuth_deg":110, "elevation_deg":90}]}
        self.assertEqual(lighting.validate_light(overhead), [])
        self.assertIn("正上方", lighting.format_light_visual(overhead))
        self.assertIn("方位 +110°", lighting.format_light_settings(overhead))

    def test_invalid_geometry_ev_and_kelvin_fail_at_their_fields(self):
        for key, invalid in [
            ("azimuth_deg", -181), ("azimuth_deg", True), ("elevation_deg", "30"),
            ("elevation_deg", 90.01), ("distance_m", 0), ("size_m", -1), ("size_m", 10**1000),
            ("size_m", math.inf), ("relative_ev", math.nan), ("relative_ev", 21),
            ("kelvin", 0), ("kelvin", 6200.5), ("kelvin", True),
        ]:
            with self.subTest(key=key, invalid=type(invalid).__name__):
                value = rig()
                value["lights"][1][key] = invalid
                self.assertTrue(any(
                    issue["path"] == f"fields.light.value.lights.1.{key}"
                    and issue["severity"] == "error"
                    for issue in lighting.validate_light(value, {"cen", "ling"})
                ))

    def test_ev_requires_a_declared_reference_at_exact_zero(self):
        missing = rig()
        del missing["reference_light"]
        self.assertIn("LIGHT_EV_REFERENCE_REQUIRED", self.codes(missing))
        unknown = rig()
        unknown["reference_light"] = "does_not_exist"
        self.assertIn("LIGHT_UNKNOWN_REFERENCE", self.codes(unknown))
        lack_zero = rig()
        lack_zero["lights"][1]["relative_ev"] = 1
        self.assertIn("LIGHT_REFERENCE_NOT_ZERO", self.codes(lack_zero))
        del lack_zero["lights"][1]["relative_ev"]
        self.assertIn("LIGHT_REFERENCE_NOT_ZERO", self.codes(lack_zero))

    def test_targets_must_be_declared_and_plural_target_ids_distinct(self):
        wrongly_named = rig()
        wrongly_named["lights"][1]["target"]["ids"] = ["cen", "ghost"]
        self.assertIn("LIGHT_UNKNOWN_SUBJECT", self.codes(wrongly_named, {"cen", "ling"}))
        single = rig()
        single["lights"][1]["target"] = {"kind":"subject", "id":"ghost"}
        self.assertIn("LIGHT_UNKNOWN_SUBJECT", self.codes(single, {"cen", "ling"}))
        duplicate = rig()
        duplicate["lights"][1]["target"]["ids"] = ["cen", "cen"]
        self.assertIn("LIGHT_DUPLICATE_TARGET_SUBJECT", self.codes(duplicate, {"cen", "ling"}))
        wrongly_named["lights"][1]["target"]["ids"] = ["cen"]
        self.assertIn("LIGHT_INVALID_TARGET", self.codes(wrongly_named))

    def test_rejects_duplicate_sources_and_unknown_nested_attributes(self):
        value = rig()
        value["lights"][0]["id"] = "window"
        value["allowed_by_accident"] = True
        value["ambient"]["watts"] = 40
        value["lights"][0]["target"]["spiral"] = 1
        value["lights"][0]["modifier"] = "unknown modifier"
        value["lights"][0]["role"] = "fill_later"
        issues = lighting.validate_light(value)
        paths = {i["path"] for i in issues}
        for key in ("allowed_by_accident", "ambient.watts", "lights.0.target.spiral",
                    "lights.0.modifier", "lights.0.role", "lights.1.id"):
            self.assertIn(f"fields.light.value.{key}", paths)
        self.assertIn("LIGHT_DUPLICATE_ID", {i["code"] for i in issues})

    def test_bad_payload_fails_cleanly_and_formatter_does_not_emit_partial_rig(self):
        for bad in ({"lights": []}, {"lights": True}, {"lights": [None]},
                    {"lights": [rig()["lights"][0]], "ambient": {}},
                    {"lights": [rig()["lights"][0]], "checks": ["  "]}):
            with self.subTest(value=bad):
                self.assertTrue(lighting.is_typed_light(bad))
                self.assertTrue(lighting.validate_light(bad))
                with self.assertRaises(ValueError):
                    lighting.format_light(bad)

    def test_two_subject_keys_are_allowed_without_claiming_a_universal_setup(self):
        value = {"lights":[
            {"id":"one","role":"key","target":{"kind":"subject","id":"first"},"azimuth_deg":-65,"elevation_deg":20},
            {"id":"two","role":"key","target":{"kind":"subject","id":"second"},"azimuth_deg":65,"elevation_deg":20},
        ]}
        self.assertEqual(lighting.validate_light(value, {"first", "second"}), [])
        groups = lighting.format_light_visual(value)
        self.assertIn("主体 first", groups)
        self.assertIn("主体 second", groups)
        self.assertIn("画面左前方", groups)
        self.assertIn("画面右前方", groups)


class LightingCLITests(unittest.TestCase):
    root = Path(os.environ.get("DS_LIGHT_TEST_ROOT", Path(__file__).resolve().parents[1]))

    def setUp(self):
        source = self.root / "exercises" / "portrait-prompt-golden.json"
        self.scene = json.loads(source.read_text(encoding="utf-8"))
        self.scene["fields"]["light"] = {"value":rig(), "status":"specified"}

    def run_cli(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "ds", *args, "--json"], cwd=self.root,
            encoding="utf-8", input=json.dumps(self.scene, ensure_ascii=False),
            capture_output=True, timeout=15, check=False,
        )
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def test_compiler_projects_visual_terms_and_report_retains_numeric_settings(self):
        compilation = self.run_cli("compile", "-")
        report = self.run_cli("lighting-report", "-")
        self.assertTrue(compilation["ok"])
        self.assertEqual(report["rig"], self.scene["fields"]["light"]["value"])
        self.assertEqual(compilation["scene"]["fields"]["light"]["value"], report["rig"])
        blocks = {b["id"]: b["text"] for b in compilation["prompt_blocks"]}
        self.assertIn("画面左前方", blocks["visual_details"])
        self.assertNotIn("6200 K", blocks["visual_details"])
        self.assertIn("6200 K", blocks["camera"])
        self.assertIn("2.8 m", blocks["camera"])
        self.assertEqual(compilation["prompt"].count("6200 K"), 1)
        self.assertIn(report["settings"], blocks["camera"])
        self.assertNotIn(report["settings"], compilation["prompt"])
        for cue in ("画面左前方", "画面右后方", "阴影边缘柔和", "比北窗主光明显较弱",
                    "照向道具「奶油白信封」", "参考色温 6200 K", "少量柔暖"):
            self.assertIn(cue, compilation["prompt"])
        for exact_setup in ("方位 -55°", "仰角 +20°", "2.8 m", "1.2 m", "-1.5 EV"):
            self.assertIn(exact_setup, report["settings"])
            self.assertNotIn(exact_setup, compilation["prompt"])
        trace = {r["path"]: r for r in compilation["prompt_projection"]["semantic_trace"]}
        for index, light in enumerate(report["rig"]["lights"]):
            for key in ("azimuth_deg", "elevation_deg", "distance_m", "size_m", "relative_ev"):
                if key in light:
                    record = trace[f"fields.light.value.lights.{index}.{key}"]
                    self.assertEqual(record["value"], light[key])
                    self.assertEqual(record["precision"], "exact_internal")
        for style in ("compact", "full", "legacy"):
            alias = self.run_cli("compile", "-", "--prompt-style", style)
            self.assertEqual(alias["prompt"], compilation["prompt"])
            self.assertEqual(alias["scene"], self.scene)

    def test_locked_typed_setup_keeps_exact_source_and_lock_even_when_visualized(self):
        field = self.scene["fields"]["light"]
        field.update(source="author", locked=True)
        compilation = self.run_cli("compile", "-")
        self.assertEqual(compilation["scene"], self.scene)
        self.assertIn("保持光线：", compilation["prompt"])
        self.assertNotIn("-1.5 EV", compilation["prompt"])
        trace = {r["path"]: r for r in compilation["prompt_projection"]["semantic_trace"]}
        record = trace["fields.light.value.lights.2.relative_ev"]
        self.assertEqual(record["value"], -1.5)
        self.assertEqual(record["source"], "author")
        self.assertTrue(record["locked"])
        self.assertEqual(record["precision"], "exact_internal")
        self.assertIn("-1.5 EV", self.run_cli("lighting-report", "-")["settings"])

    def test_missing_reference_and_subject_do_not_yield_partial_prompt(self):
        target = self.scene["fields"]["light"]["value"]
        del target["reference_light"]
        target["lights"][1]["target"]["ids"] = ["cen", "undeclared"]
        result = self.run_cli("compile", "-", expected=2)
        self.assertFalse(result["ok"])
        self.assertIsNone(result["prompt"])
        self.assertTrue(
            {"LIGHT_EV_REFERENCE_REQUIRED", "LIGHT_UNKNOWN_SUBJECT"} <= {i["code"] for i in result["issues"]}
        )

    def test_legacy_text_preset_cannot_replace_rig_but_preserves_legacy_behavior(self):
        protected = self.run_cli("method", "apply", "-", "atl-05-6abebc6447ca", expected=2)
        self.assertEqual(protected["error"]["code"], "method_structured_light")
        self.scene["fields"]["light"]["value"] = {"description":"原有灯光照常", "quality":"柔光"}
        legacy = self.run_cli("compile", "-")
        self.assertIn("原有灯光照常", legacy["prompt"])
        self.assertNotIn("灯位参数：", legacy["prompt"])


if __name__ == "__main__":
    unittest.main()
