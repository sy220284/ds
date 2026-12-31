"""R22: body-axis composition is a witnessed design, not invented scenery."""
import unittest
from copy import deepcopy

from ds.compiler import compile_scene
from ds.create import create_portraits, create_brief
from ds.frame_coordination import require_coordination
from ds.shot_language import method_for_frame
from ds.workflow import revise_scene, merge_scenes


class DiagonalBodyTests(unittest.TestCase):
    def historical_scene(self):
        scene=create_portraits("女生在古镇，迈步，全身，对角线构图")["options"][0]["scene"]
        scene["goal"]="女生在古镇，全身，对角线构图"
        scene["fields"]["subjects.a.action"]["source"]="shot:director-body-diagonal"
        return scene

    def test_body_axis_proposal_for_explicit_method_without_structure(self):
        row = create_brief("一位女生在古镇，全身，对角线构图")["options"][0]
        scene = row["scene"]
        fields = scene["fields"]
        self.assertEqual(fields["composition"]["value"], "对角线构图")
        self.assertEqual(fields["aspect_ratio"]["value"], "9:16")
        self.assertNotIn("subjects.a.action",fields)
        self.assertNotIn("迈步",row["prompt"])
        self.assertIn("对角线构图",row["prompt"])
        self.assertTrue(require_coordination(compile_scene(scene, delivery=True))["ok"])
        # Without a witnessed carrier, do not claim a selected body-axis method.
        self.assertNotIn("composition_method",row["policy"])

    def test_authored_walking_action_retained(self):
        row = create_portraits("女生在古镇，迈步，全身，对角线构图")["options"][0]
        self.assertEqual(row["scene"]["fields"]["subjects.a.action"]["value"], "迈步")
        self.assertEqual(row["scene"]["fields"]["subjects.a.action"]["source"], "intent:literal")
        self.assertEqual(row["policy"]["composition_method"]["parameters"]["figure_relation"], "沿斜向前进")
        row = create_portraits("女生在古镇，姿势：迈步，全身，对角线构图")["options"][0]
        self.assertEqual(row["scene"]["fields"]["subjects.a.pose"]["value"], "迈步")
        self.assertNotIn("subjects.a.action", row["scene"]["fields"])

    def test_incompatible_explicit_pose_and_visibility_still_block(self):
        # No movement is required merely to compose diagonally. An actual
        # incompatible walking-axis witness still must not be certified.
        for extra in ("，站立不动","，坐着","，不要迈步","，不要跑步","，不要头发飘动"):
            with self.subTest(extra=extra):
                row=create_brief("女生在古镇，全身，对角线构图"+extra)["options"][0]
                self.assertIn(extra[1:],row["prompt"])
                self.assertNotEqual(row["scene"]["fields"].get("subjects.a.action",{}).get("value"),"迈步")
                self.assertNotIn("composition_method",row["policy"])

    def test_body_axis_witness_revalidates_actual_motion_and_frame(self):
        scene = create_portraits("女生在古镇，迈步，全身，对角线构图")["options"][0]["scene"]
        for path, replacement in (("subjects.a.action", "坐着"), ("framing", "半身")):
            with self.subTest(path=path):
                edited = deepcopy(scene)
                edited["fields"][path] = {"status":"specified","value":replacement,"source":"author"}
                self.assertIsNone(method_for_frame(edited["fields"], goal=edited["goal"]))
                self.assertFalse(compile_scene(edited, delivery=True)["ok"])
        edited = deepcopy(scene)
        edited["fields"]["layout"]["value"]["anchors"][0]["box"][2] = .25
        self.assertIsNone(method_for_frame(edited["fields"], goal=edited["goal"]))
        self.assertFalse(compile_scene(edited, delivery=True)["ok"])
        edited = deepcopy(scene)
        edited["fields"]["layout"]["source"] = "author"
        self.assertIsNone(method_for_frame(edited["fields"], goal=edited["goal"]))
        # Same author-specified geometry is valid without certifying a
        # generated body-axis method.
        self.assertTrue(compile_scene(edited, delivery=True)["ok"])


    def test_generated_action_retired_with_composition_or_scene_change(self):
        scene = self.historical_scene()
        changed = revise_scene(scene, {"composition":"人物居中",
                                      "goal":"女生在古镇，全身，人物居中"})
        self.assertNotIn("subjects.a.action", changed["fields"])
        self.assertTrue(compile_scene(changed, delivery=True)["ok"])
        changed = revise_scene(scene, {"scene":"在图书馆",
                                      "goal":"女生在图书馆，全身，对角线构图"})
        self.assertNotIn("subjects.a.action", changed["fields"])
        self.assertFalse(compile_scene(changed, delivery=True)["ok"])

    def test_same_value_action_claim_preserves_author_on_method_change(self):
        scene = self.historical_scene()
        changed = revise_scene(scene, {"subjects.a.action":"迈步"})
        self.assertNotIn("source", changed["fields"]["subjects.a.action"])
        changed = revise_scene(changed, {"composition":"人物居中",
                                        "goal":"女生在古镇，迈步，全身，人物居中"})
        self.assertEqual(changed["fields"]["subjects.a.action"]["value"], "迈步")
        self.assertTrue(compile_scene(changed, delivery=True)["ok"])


    def test_merged_method_retires_unchanged_inherited_proposal(self):
        scene = self.historical_scene()
        changed = merge_scenes(scene, {"goal":"女生在古镇，全身，人物居中",
                                       "fields":{"composition":{"status":"specified","value":"人物居中"}}},
                               replace_goal=True)
        self.assertNotIn("subjects.a.action", changed["fields"])
        self.assertTrue(compile_scene(changed, delivery=True)["ok"])
