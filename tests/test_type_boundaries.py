"""Runtime characterization of the gradual typed contracts (ordinary dictionaries)."""
from copy import deepcopy
import json
from pathlib import Path
from typing import get_type_hints, get_args
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TypeBoundaryTests(unittest.TestCase):
    def test_pure_aliases_and_status_records(self):
        from ds import scene_types
        from ds.compiler import compile_scene, validate_scene
        from ds.handoff_receipt import handoff_receipt
        from ds.json_values import JSONValue, _clone_json, _is_text
        from typing import TypeGuard

        self.assertEqual(get_type_hints(_clone_json)["return"], JSONValue)
        self.assertEqual(get_type_hints(_clone_json)["value"], object)
        self.assertIs(get_type_hints(_is_text)["return"].__origin__, TypeGuard)
        for cls in (scene_types.FixedField, scene_types.VariableField, scene_types.InactiveField):
            self.assertEqual(cls.__required_keys__, frozenset({"value", "status"}))
            self.assertEqual(cls.__optional_keys__, frozenset({"source", "locked"}))
        self.assertEqual(get_args(get_type_hints(scene_types.VariableField)["locked"]), (False,))
        self.assertIs(get_type_hints(scene_types.InactiveField)["value"], type(None))
        self.assertEqual(scene_types.SceneSpec.__required_keys__,
                         frozenset({"schema_version", "goal", "profile", "fields"}))
        self.assertEqual(scene_types.Issue.__required_keys__, frozenset({"severity", "code", "path", "message"}))
        self.assertIs(get_type_hints(compile_scene)["return"], scene_types.CompileResult)
        self.assertIs(get_type_hints(compile_scene)["scene"], object)
        self.assertIs(get_type_hints(validate_scene)["return"], scene_types.ValidationResult)
        self.assertIs(get_type_hints(handoff_receipt)["return"], scene_types.HandoffReceipt)

    def test_field_records_are_normalized_and_plain(self):
        from ds.scene_types import FieldRecord
        from ds.scene_validation import _field_entry

        self.assertIn(FieldRecord, get_args(get_type_hints(_field_entry)["return"]))
        self.assertIs(get_type_hints(_field_entry)["raw"], object)
        for raw, expected in (
            ({"status": "unknown"}, {"value": None, "status": "unknown"}),
            ({"value": None, "status": "not_applicable", "locked": False},
             {"value": None, "status": "not_applicable", "locked": False}),
            ({"status": "variable", "value": 0, "source": "user", "locked": False},
             {"value": 0, "status": "variable", "source": "user", "locked": False}),
            ({"status": "specified", "value": False, "locked": True},
             {"value": False, "status": "specified", "locked": True}),
        ):
            with self.subTest(raw=raw):
                issues = []
                normalized = _field_entry("mood", raw, issues)
                self.assertEqual(issues, [])
                self.assertIs(type(normalized), dict)
                self.assertEqual(normalized, expected)
                self.assertEqual(list(normalized), list(expected))
        for raw, code in (
            ({"status": "variable", "value": 0, "locked": True}, "LOCK_CONFLICT"),
            ({"status": "unknown", "value": "x"}, "STATUS_VALUE_CONFLICT"),
            ({"status": "specified", "value": None}, "EMPTY_VALUE"),
            ({"status": "specified", "value": float("inf")}, "INVALID_VALUE"),
        ):
            issues = []
            self.assertIsNone(_field_entry("mood", raw, issues))
            self.assertEqual(issues[0]["code"], code)

    def test_normalized_source_is_not_admission(self):
        from ds.compiler import compile_scene
        from ds.handoff_receipt import handoff_receipt

        base = json.loads((ROOT / "examples/00-portrait-single.json").read_text(encoding="utf-8"))
        for key, invalid, code in (("production", [], "INVALID_PRODUCTION"),
                                   ("coherence", [], "COHERENCE_INVALID_POLICY")):
            scene = {**deepcopy(base), key: invalid}
            result = compile_scene(scene, delivery=True)
            self.assertFalse(result["ok"])
            self.assertEqual(result["scene"][key], invalid)
            self.assertIsNone(result["prompt"])
            self.assertIn(code, [issue["code"] for issue in result["issues"]])
            receipt = handoff_receipt(result, scene, prompt_style="legacy",
                                      delivery=True, require_coordination=False)
            self.assertEqual(receipt["status"], "blocked")
            self.assertIsNone(receipt["prompt"])
            self.assertFalse(receipt["backend_called"])

        missing = deepcopy(base)
        missing["fields"].pop("scene")
        result = compile_scene(missing, delivery=True)
        self.assertFalse(result["ok"])
        self.assertIsNotNone(result["scene"])
        self.assertIn("MISSING_REQUIRED", [issue["code"] for issue in result["issues"]])

    def test_non_strict_goal_only_compile_has_no_other_emitted_evidence(self):
        from ds.compiler import compile_scene
        scene = {"schema_version": 1, "goal": "空旷海边", "profile": "scene", "fields": {}}
        result = compile_scene(scene, strict=False)
        self.assertTrue(result["ok"])
        self.assertIn("空旷海边", result["prompt"])
        self.assertNotIn("goal_projection", result)

    def test_issue_header_proof_preserves_open_details(self):
        from ds.scene_types import is_issue_records

        row = {"severity": "warning", "code": "X", "path": "scene", "message": "说明",
               "actual": ["a"], "related_paths": ["fields.light"], "domain_metadata": {"x": 1}}
        values = [row]
        self.assertTrue(is_issue_records(values))
        self.assertIs(values[0], row)
        self.assertEqual(row["domain_metadata"], {"x": 1})
        self.assertFalse(is_issue_records([{"severity": "warning", "code": "X", "message": "bad"}]))

    def test_error_envelope_and_checked_scene_preserve_mutability_identity(self):
        from ds.cli import _CommandError
        from ds.domain_errors import OperationError
        from ds.scene_validation import checked_scene

        self.assertIs(_CommandError, OperationError)
        error = OperationError("test", "message", extra={"detail": 1})
        error.data["error"]["candidate_index"] = 4
        error.data["issues"] = [{"severity": "error", "code": "X", "path": "fields",
                                "message": "detail", "related_paths": ["a", "b"]}]
        self.assertEqual(error.data["error"]["extra"], {"detail": 1})
        original = {"schema_version": 1, "goal": "测试", "profile": "portrait",
                    "fields": {"character.pose": {"status": "unknown"}}}
        self.assertIs(checked_scene(original, "test"), original)
        self.assertNotIn("value", original["fields"]["character.pose"])


if __name__ == "__main__":
    unittest.main()
