"""Relocation clears old environmental decisions without unlocking the cast."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.compiler import compile_scene
from ds.relocate import relocate_scene, relocation_requirements
from ds.workflow import WorkflowError


class RelocationTests(unittest.TestCase):
    def setUp(self):
        example = Path(__file__).resolve().parents[1] / "examples" / "00-portrait-single.json"
        self.base = json.loads(example.read_text(encoding="utf-8"))
        self.base["fields"]["subjects.a.hair"]["locked"] = True
        self.base["fields"]["light"]["source"] = "window-only"

    def plan(self, scene=None):
        scene = self.base if scene is None else scene
        return {
            "goal": "由人物的视线引向潮线",
            "scene": "空旷的海滩，前方是退潮水线",
            "decisions": {
                row["path"]: "keep" for row in relocation_requirements(scene)["required"]
            },
        }

    def test_window_to_beach_does_not_compile_inherited_book_window_or_light(self):
        plan = self.plan()
        changes = {
            "composition": "人物偏右，左侧给潮线留出空间",
            "framing": "竖幅单人半身，清楚显示一只近侧眼",
            "palette": "蓝灰海水与暖沙",
            "light": "阴天下的漫射天光",
            "material": "棉布、湿沙",
            "texture": "棉布细纹及潮水退去后的沙纹",
            "subjects.a.pose": "身体侧向水线，双手自然放下",
            "subjects.a.expression": "眉眼舒展，安静观察",
            "subjects.a.gaze": "望向退潮水线",
        }
        decisions = plan["decisions"]
        self.assertTrue(set(changes) <= decisions.keys())
        for path, value in changes.items():
            decisions[path] = {"replace": value}
        before = deepcopy(self.base)
        relocated = relocate_scene(self.base, plan)
        result = compile_scene(relocated, delivery=True)
        self.assertTrue(result["ok"], result["issues"])
        for stale in ("窗边", "窗框", "窗光", "窗外", "书页", "木桌"):
            self.assertNotIn(stale, result["prompt"])
        self.assertIn("退潮水线", result["prompt"])
        self.assertEqual(relocated["fields"]["subjects.a.hair"], before["fields"]["subjects.a.hair"])
        self.assertEqual(relocated["fields"]["subjects.a.clothing"], before["fields"]["subjects.a.clothing"])
        self.assertNotIn("source", relocated["fields"]["light"])
        self.assertEqual(self.base, before)

    def test_missing_scene_decisions_are_reported_rather_than_inherited(self):
        for path in ("light", "subjects.a.gaze", "subjects.a.pose"):
            with self.subTest(path=path):
                plan = self.plan()
                del plan["decisions"][path]
                with self.assertRaises(WorkflowError) as caught:
                    relocate_scene(self.base, plan)
                self.assertEqual(caught.exception.code, "relocation_missing_decisions")
                self.assertEqual(caught.exception.details["missing"], [path])

    def test_clear_old_required_field_leaves_a_draft(self):
        plan = self.plan()
        plan["decisions"]["light"] = "clear"
        result = relocate_scene(self.base, plan)
        self.assertEqual(result["fields"]["light"], {"status": "unknown", "value": None})
        compiled = compile_scene(result)
        self.assertFalse(compiled["ok"])
        self.assertIn("light", compiled["coverage"]["missing"])

    def test_keep_is_explicit_and_keeps_source(self):
        result = relocate_scene(self.base, self.plan())
        self.assertEqual(result["fields"]["light"], self.base["fields"]["light"])

    def test_cannot_override_protected_appearance_even_if_not_individually_locked(self):
        plan = self.plan()
        plan["decisions"]["subjects.a.clothing"] = {"replace": "陌生外套"}
        with self.assertRaises(WorkflowError) as caught:
            relocate_scene(self.base, plan)
        self.assertEqual(caught.exception.code, "relocation_protected")
        self.assertEqual(caught.exception.path, "subjects.a.clothing")

    def test_fixed_and_locked_non_identity_fields_are_keep_only(self):
        for protected in ("light", "composition"):
            with self.subTest(path=protected):
                base = deepcopy(self.base)
                if protected == "light":
                    base["fields"][protected]["locked"] = True
                else:
                    base["coherence"] = {"fixed": {protected: base["fields"][protected]["value"]}}
                plan = self.plan(base)
                plan["decisions"][protected] = "clear"
                with self.assertRaises(WorkflowError) as caught:
                    relocate_scene(base, plan)
                self.assertEqual(caught.exception.code, "relocation_protected")
                self.assertEqual(caught.exception.path, protected)

    def test_same_or_locked_scene_is_not_relocation(self):
        plan = self.plan()
        plan["scene"] = self.base["fields"]["scene"]["value"]
        with self.assertRaises(WorkflowError) as caught:
            relocate_scene(self.base, plan)
        self.assertEqual(caught.exception.code, "relocation_scene_unchanged")
        self.base["fields"]["scene"]["locked"] = True
        with self.assertRaises(WorkflowError) as caught:
            relocate_scene(self.base, self.plan())
        self.assertEqual(caught.exception.code, "relocation_protected")

    def test_can_clear_old_background_and_timeline_without_losing_identity_reference(self):
        self.base["refs"] = [
            {"id": "synthetic-face", "role": "identity", "subject": "a"},
            {"id": "synthetic-window", "role": "scene"},
        ]
        self.base["production"] = {
            "cast": {"a": {"id": "person-a", "revision": 1}},
            "reference_bindings": [
                {"ref_id": "synthetic-face", "subject": "a", "parts": ["face"]},
                {"ref_id": "synthetic-window", "parts": ["background"]},
            ],
            "timeline": {"mode": "independent"},
            "look": {"environment": {"weather": "窗外有雨"}},
        }
        plan = self.plan()
        plan["decisions"].update({
            "refs": "clear",
            "production.timeline": "clear",
            "production.look.environment": {"replace": {"weather": "阴天"}},
        })
        result = relocate_scene(self.base, plan)
        self.assertEqual(result["refs"], [self.base["refs"][0]])
        self.assertEqual(result["production"]["cast"], self.base["production"]["cast"])
        self.assertEqual(result["production"]["reference_bindings"],
                         [self.base["production"]["reference_bindings"][0]])
        self.assertEqual(result["production"]["look"], {"environment": {"weather": "阴天"}})
        self.assertNotIn("timeline", result["production"])

    def test_cannot_replace_scene_reference_with_identity_or_take_identity_id(self):
        self.base["refs"] = [
            {"id": "synthetic-face", "role": "identity", "subject": "a"},
            {"id": "synthetic-window", "role": "scene"},
        ]
        for record in (
            {"id": "unsafe", "role": "identity", "subject": "a"},
            {"id": "synthetic-face", "role": "scene"},
        ):
            with self.subTest(record=record):
                plan = self.plan()
                plan["decisions"]["refs"] = {"replace": [record]}
                with self.assertRaises(WorkflowError) as caught:
                    relocate_scene(self.base, plan)
                self.assertEqual(caught.exception.code, "relocation_protected")

    def test_kept_scene_reference_source_is_exactly_retained(self):
        self.base["refs"] = [{"id": "synthetic-window", "role": "scene", "note": "old window"}]
        result = relocate_scene(self.base, self.plan())
        self.assertEqual(result["refs"], self.base["refs"])

    def test_reference_edit_cannot_authorize_changing_preserved_face_or_clothes(self):
        self.base["refs"] = [
            {"id": "synthetic-edit", "role": "edit_base", "subject": "a"},
        ]
        row = {
            "ref_id": "synthetic-edit", "target": "field:subjects.a.clothing",
            "policy": "preserve", "evidence": "observed",
        }
        self.base["production"] = {"reference_edits": [row]}
        for decision in ("clear", {"replace": [{**row, "policy": "change"}]}):
            with self.subTest(decision=decision):
                plan = self.plan()
                plan["decisions"]["production.reference_edits"] = decision
                with self.assertRaises(WorkflowError) as caught:
                    relocate_scene(self.base, plan)
                self.assertEqual(caught.exception.code, "relocation_protected")

    def test_malformed_edit_replacement_stays_workflow_error_when_clearing_references(self):
        self.base["refs"] = [{"id": "synthetic-window", "role": "scene"}]
        self.base["production"] = {"reference_edits": []}
        plan = self.plan()
        plan["decisions"]["production.reference_edits"] = {"replace": None}
        plan["decisions"]["refs"] = "clear"
        with self.assertRaises(WorkflowError) as caught:
            relocate_scene(self.base, plan)
        self.assertEqual(caught.exception.code, "relocation_invalid_result")

    def test_clear_explicitly_reviewed_background_crop_on_shared_identity_reference(self):
        self.base["refs"] = [{"id": "synthetic-shared", "role": "edit_base", "subject": "a"}]
        self.base["production"] = {
            "reference_bindings": [{
                "ref_id": "synthetic-shared", "subject": "a", "parts": ["face", "background"],
                "regions": {"face": [0.2, 0.2, 0.2, 0.2], "background": [0.0, 0.0, 0.8, 0.6]},
                "priority": 80,
            }],
        }
        plan = self.plan()
        self.assertIn("refs", plan["decisions"])
        plan["decisions"]["refs"] = "clear"
        result = relocate_scene(self.base, plan)
        self.assertEqual(result["refs"], self.base["refs"])
        self.assertEqual(result["production"]["reference_bindings"], [{
            "ref_id": "synthetic-shared", "subject": "a", "parts": ["face"],
            "regions": {"face": [0.2, 0.2, 0.2, 0.2]}, "priority": 80,
        }])
