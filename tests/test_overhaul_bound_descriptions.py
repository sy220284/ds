"""Structured controls and their local prose must describe the same instant."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_goal_bound_controls import fixture
from test_method_cli import run


class BoundDescriptions(unittest.TestCase):
    def compile(self, axis, value):
        scene = fixture()
        scene["goal"] = "安静的肖像"
        scene["fields"]["subjects.a.gaze"]["value"] = "目光放松"
        scene["fields"]["subjects.a." + axis] = {
            "value": value, "status": "specified", "source": "user", "locked": False,
        }
        before = deepcopy(scene)
        rc, report = run("compile", "-", "--delivery", "--json", data=json.dumps(scene))
        self.assertEqual(scene, before)
        return rc, report

    def test_target_and_local_prose_cannot_disagree(self):
        for target, description, witness in (
            ("camera:lens", "目光柔和，绝不看镜头", "绝不看镜头"),
            ("camera:lens", "绝不看镜头；眼神自然", "绝不看镜头"),
            ("窗外", "不要看窗外", "不要看窗外"),
            ("camera:lens", "眼神柔和，看向窗外", "看向窗外"),
            ("左侧", "视线向右", "视线向右"),
            ("offscreen:left", "看向画外右侧", "看向画外右侧"),
        ):
            with self.subTest(target=target, description=description):
                rc, result = self.compile("gaze", {"target": target, "description": description})
                self.assertEqual(rc, 2, result)
                self.assertIsNone(result["prompt"])
                self.assertTrue(any(i["code"] == "GAZE_DESCRIPTION_CONFLICT"
                                    and i["source_text"] == witness for i in result["issues"]), result)

    def test_local_physical_state_and_description_share_validation(self):
        for axis, value in (
            ("mouth_expression", {"state": "closed", "description": "嘴唇张开，眼神柔和"}),
            ("mouth_expression", {"state": "open", "description": "嘴唇闭合"}),
            ("mouth_expression", {"teeth_visible": False, "description": "露齿"}),
            ("mouth_expression", {"smile_intensity": "subtle", "description": "绝不微笑，眼神柔和"}),
            ("expression", {"mouth": "closed", "description": "嘴唇张开"}),
            ("eyelids", {"state": "closed", "description": "双眼睁开"}),
            ("eyelids", {"state": "open", "description": "闭眼"}),
        ):
            with self.subTest(axis=axis, value=value):
                rc, result = self.compile(axis, value)
                self.assertEqual(rc, 2, result)
                self.assertIsNone(result["prompt"])
                self.assertTrue(any(i["code"] == "GOAL_LITERAL_CONFLICT"
                                    and i["path"] == "fields.subjects.a." + axis for i in result["issues"]), result)

    def test_compatible_or_unproved_descriptions_do_not_become_conflicts(self):
        for axis, value in (
            ("gaze", {"target": "camera:lens", "description": "目光柔和，直视镜头"}),
            ("gaze", {"target": "窗外", "description": "不要看镜头，注视窗外"}),
            ("gaze", {"target": "offscreen:left", "description": "视线向左"}),
            ("gaze", {"target": "camera:lens", "description": "主体 b 侧身，绝不看镜头"}),
            ("gaze", {"target": "camera:lens", "description": "胸牌写着“绝不看镜头”"}),
            ("gaze", {"target": "camera:lens", "description": "如果不看镜头，眼神自然"}),
            ("mouth_expression", {"state": "closed", "description": "闭唇浅笑"}),
            ("mouth_expression", {"state": "closed", "description": "海报上写着“嘴唇张开”"}),
            ("mouth_expression", {"state": "closed", "description": "如果张嘴，嘴唇张开"}),
            ("eyelids", {"state": "closed", "description": "闭眼"}),
        ):
            with self.subTest(axis=axis, value=value):
                rc, result = self.compile(axis, value)
                self.assertEqual(rc, 0, result)
                self.assertIn(value["description"], result["prompt"])

    def test_revision_and_author_control_do_not_certify_the_conflicting_record(self):
        from ds.goal_claims import control_value
        scene = fixture()
        scene["goal"] = "安静的肖像"
        path = "subjects.a.gaze"
        scene["fields"][path]["value"] = "目光放松"
        with tempfile.TemporaryDirectory() as directory:
            patch = Path(directory) / "changes.json"
            for description, target in (("目光柔和，绝不看镜头", None),
                                        ("目光柔和，直视镜头", "camera:lens")):
                value = {"target": "camera:lens", "description": description}
                self.assertEqual(control_value(path, {"status": "specified", "value": value}), target)
                patch.write_text(json.dumps({path: value}, ensure_ascii=False), encoding="utf-8")
                rc, report = run("revise", "-", "--changes", str(patch), "--json", data=json.dumps(scene))
                self.assertEqual(rc, 0 if target else 2, report)
                if target:
                    self.assertEqual(report["fields"][path]["value"], value)
                    rc, compiled = run("compile", "-", "--delivery", "--json", data=json.dumps(report))
                    self.assertEqual(rc, 0, compiled)
                    self.assertIn(description, compiled["prompt"])
                else:
                    self.assertNotIn("fields", report)
                    self.assertTrue(any(i["code"] == "GAZE_DESCRIPTION_CONFLICT" for i in report["issues"]), report)
