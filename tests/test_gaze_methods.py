"""Regression tests for structured gaze across the actual command line."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.method_parameter_receipts import trusted_method_parameter_sources
from ds.methods import render_method


ROOT = Path(__file__).resolve().parents[1]
CAMERA = "atl-22-0f5621eff52b"
BLINK = "atl-22-06af02aa0b17"
NEAR_LENS = "atl-22-cfdfb51d6cf8"
GAZE = "subjects.a.gaze"


def cli(*args, data):
    result = subprocess.run([sys.executable, "-m", "ds", *args, "--json"],
                            cwd=ROOT, input=json.dumps(data, ensure_ascii=False),
                            text=True, capture_output=True, check=False)
    return result.returncode, json.loads(result.stdout)


def scene(target=None):
    obj = json.loads((ROOT / "examples/01-portrait.json").read_text(encoding="utf-8"))
    if target is not None:
        obj["fields"]["interaction"] = {
            "status": "specified",
            "value": {"participants": ["a", "b"], "action": "一起整理一把伞",
                      "gaze_targets": {"a": target, "b": "伞扣"}},
        }
        obj["fields"][GAZE] = {"status": "specified",
                              "value": {"target": target, "description": "眼睑自然停住"}}
    return obj


def apply(raw, method=CAMERA, *extra):
    return cli("method", "apply", "-", method, "--subject", "a", *extra, data=raw)


class GazeMethodTests(unittest.TestCase):
    def assert_only_gaze_changed(self, before, after, *, receipt_expected=False):
        # A complete exact method write also records its selection provenance.
        # Composed or subject-specific prose must not acquire a falsely trusted
        # receipt. No other owner/attribute is permitted to change.
        self.assertEqual(set(after), set(before) | ({"provenance"} if receipt_expected else set()))
        if receipt_expected:
            self.assertEqual(set(after["provenance"]), {"original_goal", "method_parameter_receipts"})
            self.assertEqual(after["provenance"]["original_goal"], before["goal"])
            self.assertEqual(set(after["provenance"]["method_parameter_receipts"]), {GAZE})
            receipt = after["provenance"]["method_parameter_receipts"][GAZE]
            method = render_method(CAMERA)
            self.assertEqual(receipt["method_id"], CAMERA)
            self.assertEqual(receipt["parameters"], method["parameters"])
            self.assertEqual(trusted_method_parameter_sources(after, GAZE),
                             {k: "catalog_default" for k in method["parameters"]})
        else:
            self.assertIsNone(trusted_method_parameter_sources(after, GAZE))
        self.assertEqual({k: v for k, v in after["fields"].items() if k != GAZE},
                         {k: v for k, v in before["fields"].items() if k != GAZE})
        for key in before.keys() - {"fields"}:
            self.assertEqual(after[key], before[key])

    def test_existing_person_cannot_silently_be_replaced_by_camera(self):
        raw = scene("subject:b")
        for extra in ((), ("--append",)):
            with self.subTest(extra=extra):
                code, out = apply(raw, CAMERA, *extra)
                self.assertEqual((code, out.get("error", {}).get("code")),
                                 (2, "method_gaze_target_conflict"))
                self.assertNotIn("fields", out)

    def test_camera_target_can_be_written_on_top_of_old_text(self):
        raw = scene()
        code, out = apply(raw)
        self.assertEqual(code, 0, out)
        self.assert_only_gaze_changed(raw, out, receipt_expected=True)
        self.assertEqual(out["fields"][GAZE]["value"]["target"], "camera:lens")
        code, compiled = cli("compile", "-", data=out)
        self.assertEqual(code, 0, compiled)
        self.assertIn("看向镜头", compiled["prompt"])
        self.assertNotIn("camera:lens", compiled["prompt"])

    def test_consistent_camera_roles_work_with_legacy_existing_label(self):
        for target in ("camera:lens", "镜头"):
            raw = scene(target)
            for extra in ((), ("--append",)):
                with self.subTest(target=target, extra=extra):
                    code, out = apply(raw, CAMERA, *extra)
                    self.assertEqual(code, 0, out)
                    self.assertEqual(out["fields"][GAZE]["value"]["target"], target)
                    self.assert_only_gaze_changed(raw, out, receipt_expected=not extra)
                    if extra:
                        self.assertIn("眼睑自然停住", out["fields"][GAZE]["value"]["description"])

    def test_exact_scalar_camera_renders_chinese_without_parsing_prose(self):
        raw = scene("镜头")
        raw["fields"][GAZE]["value"] = "camera:lens"
        code, compiled = cli("compile", "-", data=raw)
        self.assertEqual(code, 0, compiled)
        self.assertEqual(compiled["prompt"].count("看向镜头"), 1)
        self.assertNotIn("camera:lens", compiled["prompt"])
        apply_code, out = apply(raw, BLINK, "--append")
        self.assertEqual(apply_code, 0, out)
        self.assertEqual(out["fields"][GAZE]["value"]["target"], "camera:lens")
        self.assertIn("镜头", out["fields"][GAZE]["value"]["description"])
        raw["fields"]["interaction"]["value"]["gaze_targets"]["a"] = "subject:b"
        code, report = cli("validate", "-", data=raw)
        self.assertEqual(code, 2, report)
        self.assertIn("GAZE_TARGET_CONFLICT", [issue["code"] for issue in report["issues"]])
        raw["fields"][GAZE]["value"] = "看向 camera:lens 旁的人"
        code, compiled = cli("compile", "-", data=raw)
        self.assertEqual(code, 0, compiled)
        self.assertIn("看向 camera:lens 旁的人", compiled["prompt"])

    def test_camera_is_not_a_person_or_place_near_the_camera(self):
        for target in ("镜头旁的人", "camera", "相机"):
            with self.subTest(target=target):
                code, out = apply(scene(target))
                self.assertEqual((code, out.get("error", {}).get("code")),
                                 (2, "method_gaze_target_conflict"))

    def test_non_resolvable_method_cannot_erase_a_structured_target(self):
        raw = scene("camera:lens")
        code, out = apply(raw, NEAR_LENS, "--append")
        self.assertEqual((code, out.get("error", {}).get("code")),
                         (2, "method_gaze_target_unresolved"))
        code, out = apply(scene(), NEAR_LENS)
        self.assertEqual(code, 0, out)
        self.assertIsInstance(out["fields"][GAZE]["value"], str)

    def test_blink_preserves_global_only_or_local_explicit_target(self):
        for global_only in (False, True):
            raw = scene("subject:b")
            if global_only:
                raw["fields"][GAZE] = {"status": "specified", "value": "旧视线说明"}
            code, out = apply(raw, BLINK)
            self.assertEqual(code, 0, out)
            self.assert_only_gaze_changed(raw, out)
            gaze = out["fields"][GAZE]["value"]
            self.assertEqual(gaze["target"], "subject:b")
            self.assertIn("主体 b", gaze["description"])
            self.assertNotIn("正在交流的对象", gaze["description"])
            code, compiled = cli("compile", "-", data=out)
            self.assertEqual(code, 0, compiled)
            self.assertNotIn("subject:b", compiled["prompt"])

    def test_blink_target_override_cannot_change_structured_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "params.json"
            for given in ("subject:b", "b", "镜头"):
                with self.subTest(given=given):
                    p.write_text(json.dumps({"target": given}), encoding="utf-8")
                    code, out = apply(scene("subject:b"), BLINK, "--params", str(p))
                    if given == "镜头":
                        self.assertEqual((code, out.get("error", {}).get("code")),
                                         (2, "method_gaze_target_conflict"))
                    else:
                        self.assertEqual(code, 0, out)
                        self.assertIn("主体 b", out["fields"][GAZE]["value"]["description"])

    def test_append_never_silently_combines_unstructured_eye_destinations(self):
        for method in (CAMERA, BLINK, NEAR_LENS):
            with self.subTest(method=method):
                code, out = apply(scene(), method, "--append")
                self.assertEqual((code, out.get("error", {}).get("code")),
                                 (2, "method_gaze_append_unverified"))

    def test_compose_uses_the_same_preservation_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "choices.json"
            def compose(second):
                p.write_text(json.dumps({"selections": [
                    {"id": CAMERA, "subject": "a"}, {"id": second, "subject": "a", "append": True},
                ]}), encoding="utf-8")
                return cli("method", "compose", "-", "--selections", str(p), data=scene())
            code, out = compose(BLINK)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["fields"][GAZE]["value"]["target"], "camera:lens")
            self.assertIn("镜头中心", out["fields"][GAZE]["value"]["description"])
            self.assertIn("眨眼", out["fields"][GAZE]["value"]["description"])
            code, out = compose(NEAR_LENS)
            self.assertEqual((code, out.get("error", {}).get("code")),
                             (2, "method_gaze_target_unresolved"))
            self.assertNotIn("fields", out)

    def test_series_plan_cannot_emit_a_conflicting_beat(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "beats.json"
            p.write_text(json.dumps({"beats": [{
                "id": "intro", "purpose": "停步", "selections": [],
            }, {
                "id": "conflict", "purpose": "相遇",
                "selections": [{"id": CAMERA, "subject": "a"}],
            }]}), encoding="utf-8")
            code, out = cli("series-plan", "-", "--beats", str(p), data=scene("subject:b"))
        self.assertEqual((code, out.get("error", {}).get("code")),
                         (2, "method_gaze_target_conflict"))
        self.assertEqual(out["error"]["beat_index"], 2)
        self.assertNotIn("scenes", out)

    def test_locked_gaze_still_returns_locked_field(self):
        raw = scene("镜头")
        raw["fields"][GAZE]["locked"] = True
        code, out = apply(raw)
        self.assertEqual((code, out.get("error", {}).get("code")), (2, "locked_field"))


if __name__ == "__main__":
    unittest.main()
