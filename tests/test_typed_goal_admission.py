"""Goal admission resolves only registered typed shot and offscreen aliases."""
from copy import deepcopy
import json
import unittest

from test_goal_bound_controls import fixture
from test_method_cli import run


class TypedGoalAdmissionTests(unittest.TestCase):
    def assert_blocked(self, scene, code, path):
        rc, out = run("compile", "-", "--delivery", "--prompt-style", "compact", "--json",
                      data=json.dumps(scene))
        self.assertEqual(rc, 2, out)
        self.assertIsNone(out["prompt"])
        self.assertTrue(any(i["code"] == code and i["related_path"] == path for i in out["issues"]), out)

    def assert_admitted(self, scene):
        rc, out = run("compile", "-", "--delivery", "--json", data=json.dumps(scene))
        self.assertEqual(rc, 0, out)

    def test_opposing_offscreen_target_ids(self):
        for goal, target in (("看向左侧", "offscreen:right"), ("看向右侧", "offscreen:left"),
                             ("看向上方", "offscreen:down"), ("看向下方", "offscreen:up")):
            with self.subTest(goal=goal, target=target):
                scene = fixture()
                scene["goal"] = goal
                scene["fields"]["subjects.a.gaze"]["value"] = {"target": target}
                self.assert_blocked(scene, "GOAL_LITERAL_CONFLICT", "subjects.a.gaze")

    def test_registered_typed_shot_aliases(self):
        for shot in ("头肩近景", "headshot", "half_body"):
            with self.subTest(shot=shot):
                scene = fixture()
                scene["goal"] = "全身"
                scene["fields"]["framing"]["value"] = {"shot": shot}
                self.assert_blocked(scene, "GOAL_LITERAL_CONFLICT", "framing")
        scene = fixture()
        scene["goal"] = "全身"
        scene["fields"]["framing"]["value"] = {"controls": {"scale": "waist_up"}}
        self.assert_blocked(scene, "GOAL_LITERAL_CONFLICT", "framing")

    def test_explicit_face_shot_outside_visible_scope(self):
        for framing in ({"subject_visibility": {"a": {"mode": "partial", "parts": ["hands"]}}},
                        {"subject_visibility": {"a": {"mode": "offscreen"}}},
                        {"excluded": ["subjects.a.face"]}):
            with self.subTest(framing=framing):
                scene = fixture()
                scene["goal"] = "面部特写"
                scene["fields"]["framing"]["value"] = framing
                self.assert_blocked(scene, "GOAL_LITERAL_SCOPE_CONFLICT", "framing")

    def test_compatible_typed_targets_shots_and_crops(self):
        scene = fixture()
        scene["goal"] = "看向左侧"
        scene["fields"]["subjects.a.gaze"]["value"] = {"target": "offscreen:left"}
        self.assert_admitted(scene)
        scene["fields"]["subjects.a.gaze"]["value"] = {"target": "窗外"}
        self.assert_admitted(scene)
        source = fixture()
        for goal, framing in (
            ("全身", {"shot": "full_body"}),
            ("半身", {"shot": "half_body"}),
            ("面部特写", {"shot": "headshot"}),
            ("面部特写", {"subject_visibility": {"a": {"mode": "partial", "parts": ["eyes"]}}}),
            ("大特写", {"subject_visibility": {"a": {"mode": "partial", "parts": ["hands"]}}}),
            ("全身", {"description": "标牌写着“headshot”"}),
        ):
            with self.subTest(goal=goal, framing=framing):
                scene = deepcopy(source)
                scene["goal"] = goal
                scene["fields"]["framing"]["value"] = framing
                self.assert_admitted(scene)
