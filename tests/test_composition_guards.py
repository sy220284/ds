"""Authored readability checks, not visual inspection of generated outputs."""
import json
import subprocess
import sys
import unittest
from copy import deepcopy

from ds.compiler import compile_scene
from test_compiler import add_subject, field, make_scene

IRIS = "COHERENCE_IRIS_SCALE_WARNING"
HANDS = "COHERENCE_HAND_VISIBILITY_CONFLICT"


def portrait():
    scene = make_scene("portrait")
    add_subject(scene, "a")
    scene["fields"]["subjects.a.iris_color"] = field("深棕虹膜")
    return scene


class CompositionGuardTests(unittest.TestCase):
    def test_long_shot_with_explicit_primary_iris_warns_without_blocking(self):
        scene = portrait()
        scene["fields"]["framing"] = field({"shot": "long_shot"})
        scene["fields"]["focus"] = field({"primary": "subjects.a.iris_color"})
        before = deepcopy(scene)
        result = compile_scene(scene)
        self.assertTrue(result["ok"], result["issues"])
        issue = next((i for i in result["issues"] if i["code"] == IRIS), None)
        self.assertIsNotNone(issue)
        self.assertEqual(issue["severity"], "warning")
        self.assertIn("subjects.a.iris_color", issue["related_paths"])
        self.assertEqual(scene, before)

    def test_iris_attribute_alone_secondary_focus_undefined_subject_and_prose_do_not_warn(self):
        for framing, focus in (
            ("远景", None), ("远景", {"secondary": "subjects.a.iris_color"}),
            ("远景", {"primary": "subjects.b.iris_color"}),
            ("中景", {"primary": "subjects.a.iris_color"}),
            ("宽幅3:2", {"primary": "subjects.a.iris_color"}),
            ("先远景再近景", {"primary": "subjects.a.iris_color"}),
            ("远景", "把虹膜作为视觉中心"),
        ):
            with self.subTest(framing=framing, focus=focus):
                scene = portrait()
                scene["fields"]["framing"] = field(framing)
                if focus is not None:
                    scene["fields"]["focus"] = field(focus)
                self.assertNotIn(IRIS, [i["code"] for i in compile_scene(scene)["issues"]])

    def test_layout_primary_named_iris_requires_owner_and_active_iris(self):
        scene = portrait()
        scene["fields"]["framing"] = field("全景")
        scene["fields"]["layout"] = field({"anchors": [
            {"id": "a-iris", "subject": "a", "label": "虹膜", "role": "subject", "box": [.4,.2,.1,.1]},
            {"id": "window", "label": "窗", "role": "environment", "box": [.1,.1,.3,.7]}],
            "attention": ["a-iris", "window"]})
        self.assertIn(IRIS, [i["code"] for i in compile_scene(scene)["issues"]])
        scene["fields"]["layout"]["value"]["attention"].reverse()
        self.assertNotIn(IRIS, [i["code"] for i in compile_scene(scene)["issues"]])
        scene["fields"]["layout"]["value"]["attention"].reverse()
        scene["fields"]["subjects.a.iris_color"]["status"] = "unknown"
        self.assertNotIn(IRIS, [i["code"] for i in compile_scene(scene)["issues"]])

    def test_required_contact_hands_conflict_with_cropped_same_side(self):
        scene = portrait()
        scene["fields"]["subjects.a.action"] = field({
            "description": "虚构角色接住杯柄", "must_show": ["subjects.a.left_hand"]})
        scene["fields"]["framing"] = field({"shot": "中景", "excluded": ["subjects.a.hands"]})
        result = compile_scene(scene)
        self.assertFalse(result["ok"])
        self.assertIn(HANDS, [i["code"] for i in result["issues"]])
        self.assertIsNone(result["prompt"])

    def test_exact_hand_crop_phrase_and_explicit_visibility_are_checked(self):
        scene = portrait()
        scene["fields"]["framing"] = field({"visible": ["hands"], "description": "中景"})
        scene["fields"]["negative"] = field("裁掉双手。")
        self.assertIn(HANDS, [i["code"] for i in compile_scene(scene)["issues"]])

    def test_no_hand_inference_from_prop_prose_owner_mismatch_or_opposite_side(self):
        for must, excluded, description in (
            (["subjects.a.left_hand"], ["subjects.a.right_hand"], "中景"),
            (["subjects.a.hands"], ["subjects.b.hands"], "中景"),
            (["object:cup"], ["hands"], "中景"),
            ([], ["hands"], "中景"),
            (["hands"], [], "招牌写着「裁掉双手」"),
            (["hands"], [], "如果裁掉双手则改拍近景"),
        ):
            with self.subTest(must=must, excluded=excluded, description=description):
                scene = portrait()
                scene["fields"]["subjects.a.action"] = field({"description": "递出杯子", "must_show": must})
                scene["fields"]["framing"] = field({"excluded": excluded, "description": description})
                self.assertNotIn(HANDS, [i["code"] for i in compile_scene(scene)["issues"]])

    def test_real_cli_emits_nonblocking_warning(self):
        scene = portrait()
        scene["fields"]["framing"] = field("远景")
        scene["fields"]["focus"] = field({"primary": "subjects.a.iris_color"})
        run = subprocess.run([sys.executable,"-m","ds","compile","-","--json"],
                             input=json.dumps(scene), text=True, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertIn(IRIS, [i["code"] for i in result["issues"]])

class CompositionGuardBoundaries(unittest.TestCase):
    def test_disabled_values_quoted_crops_and_labels_do_not_become_facts(self):
        scene = portrait()
        scene["fields"]["framing"] = field("远景", "unknown")
        scene["fields"]["focus"] = field({"primary": "subjects.a.iris_color"})
        self.assertNotIn(IRIS, [i["code"] for i in compile_scene(scene, strict=False)["issues"]])
        scene["fields"]["framing"] = field({"excluded":["hands"]})
        scene["fields"]["subjects.a.action"] = field({"description":"手递杯", "must_show":["hands"]},"unknown")
        self.assertNotIn(HANDS, [i["code"] for i in compile_scene(scene)["issues"]])
        scene["fields"]["subjects.a.action"] = field({"description":"手递杯", "must_show":["hands"]})
        scene["fields"]["framing"] = field("中景")
        scene["fields"]["negative"] = field('标牌写“注意；裁掉双手；测试”')
        self.assertNotIn(HANDS, [i["code"] for i in compile_scene(scene)["issues"]])

    def test_local_unspecified_owner_cannot_match_another_actors_hands(self):
        scene = portrait()
        scene["fields"]["subjects.a.action"] = field({"must_show":["hands"],"description":"接杯柄"})
        scene["fields"]["framing"] = field({"excluded":["subjects.b.hands"]})
        self.assertNotIn(HANDS, [i["code"] for i in compile_scene(scene)["issues"]])
        scene["fields"]["framing"]["value"]["excluded"] = ["subjects.a.right_hand"]
        self.assertIn(HANDS, [i["code"] for i in compile_scene(scene)["issues"]])

    def test_cli_crop_conflict_blocks_prompt(self):
        scene = portrait()
        scene["fields"]["subjects.a.action"] = field({"must_show":["hands"],"description":"接杯柄"})
        scene["fields"]["framing"] = field({"excluded":["hands"]})
        run = subprocess.run([sys.executable,"-m","ds","compile","-","--json"],
                             input=json.dumps(scene),text=True,capture_output=True)
        self.assertEqual(run.returncode,2)
        result=json.loads(run.stdout)
        self.assertIsNone(result["prompt"])
        self.assertIn(HANDS,[i["code"] for i in result["issues"]])
