import json
import math
import unittest
from copy import deepcopy

from ds.compiler import compile_scene, scene_schema, validate_scene


def field(value, status="specified", **metadata):
    return {"value": value, "status": status, **metadata}


def make_scene(profile="scene"):
    return {
        "schema_version": 1,
        "goal": "窗边观察",
        "profile": profile,
        "fields": {
            "scene": field("窗边旧木桌"),
            "composition": field("桌沿从画面左下引向主体"),
            "framing": field("中景"),
            "aspect_ratio": field("3:2"),
            "palette": field(["暖棕", "冷灰"]),
            "style": field("自然纪实"),
            "light": field({"direction": "从主体画面左侧照入", "quality": "柔光"}),
            "aesthetics": field("保留可见的真实使用痕迹"),
            "material": field("旧木"),
            "texture": field("沿桌边可见木纹"),
            "camera.lens_mm": field(50),
            "camera.angle": field("与主体视线齐平"),
        },
    }


def add_subject(spec, identity):
    for attr, val in {
        "appearance": "椭圆脸、鼻梁有雀斑",
        "hair": "深棕长卷发",
        "clothing": "灰色棉外套",
        "pose": "左手搭在窗台，重心落在右腿",
        "expression": "嘴角略微抬起",
        "gaze": "看向右手的杯口",
    }.items():
        spec["fields"][f"subjects.{identity}.{attr}"] = field(val)


def issues_at(result, path):
    return [item for item in result["issues"] if item["path"] == path]


class CompilerTests(unittest.TestCase):
    def test_compiles_in_semantic_order_with_no_lost_details(self):
        spec = make_scene("portrait")
        add_subject(spec, "a")
        spec["fields"]["post"] = field("尾段标记" * 3000)
        result = compile_scene(spec)
        self.assertTrue(result["ok"], result["issues"])
        prompt = result["prompt"]
        self.assertIn("50 mm", prompt)
        self.assertIn("从主体画面左侧照入", prompt)
        self.assertIn("嘴角略微抬起", prompt)
        self.assertIn("尾段标记" * 3000, prompt)
        paths = [section["path"] for section in result["sections"]]
        self.assertLess(paths.index("subjects.a.appearance"), paths.index("camera.angle"))
        self.assertEqual(set(paths) - {"goal"}, set(spec["fields"]))

    def test_canonical_and_detached_from_input_including_nested_values(self):
        spec = make_scene()
        reordered = deepcopy(spec)
        reordered["fields"] = dict(reversed(list(reordered["fields"].items())))
        reordered["fields"]["light"]["value"] = {"quality": "柔光", "direction": "从主体画面左侧照入"}
        first = compile_scene(spec)
        second = compile_scene(reordered)
        self.assertEqual(json.dumps(first, ensure_ascii=False), json.dumps(second, ensure_ascii=False))
        first["scene"]["fields"]["light"]["value"]["quality"] = "硬光"
        self.assertEqual(spec["fields"]["light"]["value"]["quality"], "柔光")

    def test_missing_and_unknown_required_fields_are_actionable(self):
        spec = make_scene()
        del spec["fields"]["composition"]
        spec["fields"]["framing"] = field(None, "unknown")
        strict = compile_scene(spec)
        self.assertFalse(strict["ok"])
        self.assertIsNone(strict["prompt"])
        self.assertEqual(strict["coverage"]["missing"], ["composition", "framing"])
        for path in ("composition", "framing"):
            self.assertEqual(issues_at(strict, path)[0]["severity"], "error")
        draft = compile_scene(spec, strict=False)
        self.assertTrue(draft["ok"])
        self.assertNotIn("unknown", draft["prompt"])
        self.assertEqual(issues_at(draft, "composition")[0]["severity"], "warning")

    def test_not_applicable_is_distinct_from_active_and_missing(self):
        spec = make_scene()
        spec["fields"]["camera.lens_mm"] = field(None, "not_applicable", source="抽象绘画无实际镜头")
        output = compile_scene(spec)
        self.assertTrue(output["ok"])
        self.assertIn("camera.lens_mm", output["coverage"]["not_applicable"])
        self.assertNotIn("抽象绘画无实际镜头", output["prompt"])
        spec["fields"]["light"] = field(None, "not_applicable")
        self.assertFalse(compile_scene(spec)["ok"])

    def test_portrait_subject_and_per_subject_omissions(self):
        spec = make_scene("portrait")
        self.assertEqual(validate_scene(spec, strict=True)["coverage"]["missing"], ["subjects"])
        add_subject(spec, "a")
        add_subject(spec, "b")
        del spec["fields"]["subjects.b.gaze"]
        result = validate_scene(spec, strict=True)
        self.assertFalse(result["ok"])
        self.assertIn("subjects.b.gaze", result["coverage"]["missing"])
        self.assertIn("interaction", result["coverage"]["missing"])

    def test_pair_interaction_is_validated_and_rendered_in_context(self):
        spec = make_scene("portrait")
        add_subject(spec, "a")
        add_subject(spec, "b")
        spec["fields"]["interaction"] = field({"participants": ["b", "a"], "description": "b托住a的左肘，不遮住她的脸"})
        output = compile_scene(spec)
        self.assertTrue(output["ok"], output["issues"])
        self.assertIn("b托住a的左肘，不遮住她的脸", output["prompt"])
        spec["fields"]["interaction"]["value"]["participants"] = ["b", "c"]
        output = validate_scene(spec, strict=False)
        self.assertFalse(output["ok"])
        self.assertEqual(issues_at(output, "interaction")[0]["code"], "UNDECLARED_SUBJECT")

    def test_pair_interaction_rejects_status_hiding_an_active_relation(self):
        spec = make_scene("portrait")
        add_subject(spec, "a")
        add_subject(spec, "b")
        spec["fields"]["interaction"] = field(None, "not_applicable")
        spec["fields"]["subjects.a.interaction"] = field("a向b伸手")
        self.assertFalse(validate_scene(spec)["ok"])

    def test_structured_global_interaction_needs_visible_action(self):
        spec = make_scene("portrait")
        add_subject(spec, "a")
        add_subject(spec, "b")
        spec["fields"]["interaction"] = field({"participants": ["a", "b"]})
        result = validate_scene(spec)
        self.assertFalse(result["ok"])
        self.assertTrue(issues_at(result, "interaction"))

    def test_structured_pair_does_not_cover_a_third_unmentioned_person(self):
        spec = make_scene("portrait")
        for identity in ("a", "b", "c"):
            add_subject(spec, identity)
        spec["fields"]["interaction"] = field({
            "participants": ["a", "b"], "description": "a把书递给b",
        })
        result = validate_scene(spec, strict=True)
        self.assertIn("subjects.c.interaction", result["coverage"]["missing"])
        spec["fields"]["subjects.c.interaction"] = field(None, "not_applicable")
        self.assertTrue(validate_scene(spec, strict=True)["ok"])

    def test_structured_framing_keeps_visibility_constraints_consistent(self):
        spec = make_scene()
        spec["fields"]["framing"] = field({
            "description": "近景",
            "visible": ["手", "书"],
            "excluded": ["椅子", "手"],
        })
        self.assertEqual(issues_at(validate_scene(spec), "framing")[0]["code"], "FRAMING_CONFLICT")

    def test_structured_continuity_observes_locks_and_declared_paths(self):
        spec = make_scene()
        spec["fields"]["palette"]["locked"] = True
        spec["fields"]["texture"]["locked"] = True
        spec["fields"]["continuity"] = field({
            "locked_fields": ["texture"],
            "varied_fields": ["palette", "missing.field"],
        })
        result = validate_scene(spec)
        self.assertFalse(result["ok"])
        self.assertEqual(
            {item["code"] for item in issues_at(result, "continuity")},
            {"CONTINUITY_CONFLICT", "UNDECLARED_FIELD"},
        )

    def test_continuity_cannot_claim_locks_or_variation_not_in_field_records(self):
        spec = make_scene()
        spec["fields"]["continuity"] = field({
            "locked_fields": ["composition"],
            "varied_fields": ["palette"],
        })
        spec["fields"]["composition"]["status"] = "variable"
        result = validate_scene(spec, strict=False)
        self.assertFalse(result["ok"])
        self.assertEqual(
            {item["code"] for item in issues_at(result, "continuity")},
            {"CONTINUITY_LOCK_MISMATCH", "CONTINUITY_VARIATION_MISMATCH"},
        )
        spec["fields"]["composition"].update(status="specified", locked=True)
        spec["fields"]["palette"]["status"] = "variable"
        self.assertTrue(validate_scene(spec, strict=True)["ok"])

    def test_schema_describes_paths_without_sharing_mutable_state(self):
        schema = scene_schema()
        self.assertIn("camera.lens_mm", schema["dimensions"])
        self.assertIn("variable", schema["field_entry"]["active_statuses"])
        self.assertNotIn("unknown", schema["field_entry"]["active_statuses"])
        schema["dimensions"].clear()
        self.assertIn("camera.lens_mm", scene_schema()["dimensions"])

    def test_portrait_alias_requires_no_ambiguous_ownership(self):
        spec = make_scene("portrait")
        add_subject(spec, "a")
        spec["fields"] = {
            key.replace("subjects.a.", "character."): value for key, value in spec["fields"].items()
        }
        self.assertTrue(compile_scene(spec)["ok"])
        spec["fields"]["subjects.b.gaze"] = field("看向手中的书")
        self.assertFalse(validate_scene(spec)["ok"])

    def test_product_material_and_texture_must_be_resolved(self):
        spec = make_scene("product")
        spec["fields"]["texture"] = field(None, "not_applicable")
        self.assertFalse(validate_scene(spec, strict=True)["ok"])
        self.assertTrue(validate_scene(spec, strict=False)["ok"])

    def test_references_are_preserved_detached_and_not_inserted_into_prompt(self):
        spec = make_scene("portrait")
        add_subject(spec, "a")
        spec["refs"] = [
            {"id": "ref-a", "role": "identity", "subject": "a",
             "path": "_metadata_only_/example.jpg", "note": "不可进入提示词"},
        ]
        result = compile_scene(spec)
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(result["scene"]["refs"], spec["refs"])
        self.assertNotIn("example.jpg", result["prompt"])
        self.assertNotIn("不可进入提示词", result["prompt"])
        result["scene"]["refs"][0]["path"] = "different.jpg"
        self.assertEqual(spec["refs"][0]["path"], "_metadata_only_/example.jpg")

    def test_references_require_unique_ids_and_valid_roles(self):
        for refs in [
            {"not": "an array"},
            [{"role": "identity", "path": "a.jpg"}],
            [{"id": "r", "role": "unspecified"}],
            [{"id": "r", "role": "identity"}, {"id": "r", "role": "clothing"}],
            [{"id": "r", "role": "identity", "note": math.nan}],
        ]:
            with self.subTest(refs=refs):
                spec = make_scene()
                spec["refs"] = refs
                result = compile_scene(spec, strict=False)
                self.assertFalse(result["ok"])
                self.assertTrue(any(issue["code"] == "INVALID_REFS" for issue in result["issues"]))
                json.dumps(result, allow_nan=False)

    def test_bad_aspect_lens_and_lock_are_hard_errors_in_draft(self):
        spec = make_scene()
        spec["fields"]["camera.lens_mm"] = field(True)
        spec["fields"]["aspect_ratio"] = field("3:0")
        spec["fields"]["light"]["locked"] = True
        spec["fields"]["light"]["status"] = "variable"
        result = compile_scene(spec, strict=False)
        self.assertFalse(result["ok"])
        for path in ("camera.lens_mm", "aspect_ratio", "light"):
            self.assertEqual(issues_at(result, path)[0]["severity"], "error")
        self.assertIsNone(result["prompt"])

    def test_explicit_metadata_and_variable_instruction_survive(self):
        spec = make_scene()
        spec["fields"]["composition"] = field("右侧留白", status="variable", source="series.a")
        spec["fields"]["light"]["locked"] = True
        output = compile_scene(spec)
        self.assertTrue(output["ok"])
        self.assertIn("右侧留白", output["prompt"])
        self.assertNotIn("series.a", output["prompt"])
        self.assertEqual(output["scene"]["fields"]["composition"]["source"], "series.a")
        self.assertTrue(output["scene"]["fields"]["light"]["locked"])

    def test_malformed_values_fail_cleanly_with_json_safe_diagnostics(self):
        for path, value in [
            ("composition", {"nested": [math.inf]}),
            ("composition", {None: "not a JSON key"}),
            ("composition", {"meaningless": [None, "", []]}),
            ("composition", "\ud800"),
            ("composition", {"cycle": None}),
            ("composition", " " * 12),
        ]:
            with self.subTest(value=repr(value)):
                if isinstance(value, dict) and "cycle" in value:
                    value["cycle"] = value
                spec = make_scene()
                spec["fields"][path] = field(value)
                result = compile_scene(spec)
                self.assertFalse(result["ok"])
                self.assertTrue(issues_at(result, path))
                json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")

    def test_malformed_schema_types_and_unknown_path_never_silently_pass(self):
        for spec in [
            None, [], {"schema_version": False},
            {**make_scene(), "profile": {"type": "scene"}},
            {**make_scene(), "fields": [1, "invalid"]},
        ]:
            with self.subTest(spec=spec):
                self.assertFalse(compile_scene(spec, strict=False)["ok"])
        spec = make_scene()
        spec["fields"]["camer.lens_mm"] = field(85)
        spec["fields"]["focus"] = {"status": {"bad": True}, "value": "眼部"}
        spec["fields"][42] = field("not a string key")
        output = compile_scene(spec, strict=False)
        self.assertFalse(output["ok"])
        self.assertTrue(issues_at(output, "camer.lens_mm"))
        self.assertTrue(issues_at(output, "focus"))


if __name__ == "__main__":
    unittest.main()
