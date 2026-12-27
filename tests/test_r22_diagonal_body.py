"""R22: body-axis composition is a witnessed design, not invented scenery."""
import unittest
from copy import deepcopy

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.frame_coordination import require_coordination
from ds.portrait_motion import pose_kind
from ds.shot_language import method_for_frame
from ds.workflow import revise_scene, merge_scenes
from ds.frame_review import frame_review_plan
from ds.composition_policy import classify_scene


class DiagonalBodyTests(unittest.TestCase):
    def test_body_axis_proposal_for_explicit_method_without_structure(self):
        row = create_portraits("一位女生在古镇，全身，对角线构图")["options"][0]
        scene = row["scene"]
        fields = scene["fields"]
        self.assertEqual(fields["composition"]["value"], "对角线构图")
        self.assertEqual(fields["aspect_ratio"]["value"], "9:16")
        self.assertEqual(fields["layout"]["value"]["anchors"][0]["role"], "人物全身")
        self.assertEqual(fields["subjects.a.action"]["value"], "迈步")
        self.assertTrue(fields["subjects.a.action"]["source"].startswith("shot:"))
        self.assertEqual(pose_kind(fields), "stride")
        self.assertFalse(any(e["fact"]=="action" and e["path"]=="subjects.a.action"
                             for e in classify_scene(scene)["evidence"]))
        method = row["policy"]["composition_method"]
        self.assertEqual(method["id"], "atl-04-7d2bebc94d76")
        self.assertEqual(method["parameters"]["figure_relation"], "沿斜向前进")
        self.assertIn("人物", method["carrier"])
        self.assertIn(method["instruction"], row["prompt"])
        self.assertNotIn("楼梯", row["prompt"])
        self.assertTrue(require_coordination(compile_scene(scene, delivery=True))["ok"])
        requirements = frame_review_plan(scene)["requirements"]
        self.assertTrue(any(c["required"] and c["kind"]=="shot_method_evidence"
                            and "斜向动势" in c["label"] for c in requirements))

    def test_authored_walking_action_retained(self):
        row = create_portraits("女生在古镇，迈步，全身，对角线构图")["options"][0]
        self.assertEqual(row["scene"]["fields"]["subjects.a.action"]["value"], "迈步")
        self.assertEqual(row["scene"]["fields"]["subjects.a.action"]["source"], "intent:literal")
        self.assertEqual(row["policy"]["composition_method"]["parameters"]["figure_relation"], "沿斜向前进")
        row = create_portraits("女生在古镇，姿势：迈步，全身，对角线构图")["options"][0]
        self.assertEqual(row["scene"]["fields"]["subjects.a.pose"]["value"], "迈步")
        self.assertNotIn("subjects.a.action", row["scene"]["fields"])

    def test_incompatible_explicit_pose_and_visibility_still_block(self):
        for extra in ("，坐着", "，不要迈步", "，双脚不入画", "，背对镜头", "，站立不动", "，禁止动作",
                      "，不要动", "，不要走", "，不走", "，不站立"):
            with self.subTest(extra=extra):
                with self.assertRaises(ValueError):
                    create_portraits("女生在古镇，全身，对角线构图"+extra)
        # An independent restriction on running/hair motion is not a ban on walking.
        for extra in ("不要跑步", "不要头发飘动"):
            with self.subTest(extra=extra):
                row = create_portraits("女生在古镇，全身，对角线构图，"+extra)["options"][0]
                self.assertEqual(row["scene"]["fields"]["subjects.a.action"]["value"], "迈步")

    def test_body_axis_witness_revalidates_actual_motion_and_frame(self):
        scene = create_portraits("女生在古镇，全身，对角线构图")["options"][0]["scene"]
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
        self.assertFalse(compile_scene(edited, delivery=True)["ok"])


    def test_generated_action_retired_with_composition_or_scene_change(self):
        scene = create_portraits("女生在古镇，全身，对角线构图")["options"][0]["scene"]
        changed = revise_scene(scene, {"composition":"人物居中",
                                      "goal":"女生在古镇，全身，人物居中"})
        self.assertNotIn("subjects.a.action", changed["fields"])
        self.assertTrue(compile_scene(changed, delivery=True)["ok"])
        changed = revise_scene(scene, {"scene":"在图书馆",
                                      "goal":"女生在图书馆，全身，对角线构图"})
        self.assertNotIn("subjects.a.action", changed["fields"])
        self.assertFalse(compile_scene(changed, delivery=True)["ok"])

    def test_same_value_action_claim_preserves_author_on_method_change(self):
        scene = create_portraits("女生在古镇，全身，对角线构图")["options"][0]["scene"]
        changed = revise_scene(scene, {"subjects.a.action":"迈步"})
        self.assertNotIn("source", changed["fields"]["subjects.a.action"])
        changed = revise_scene(changed, {"composition":"人物居中",
                                        "goal":"女生在古镇，迈步，全身，人物居中"})
        self.assertEqual(changed["fields"]["subjects.a.action"]["value"], "迈步")
        self.assertTrue(compile_scene(changed, delivery=True)["ok"])


    def test_merged_method_retires_unchanged_inherited_proposal(self):
        scene = create_portraits("女生在古镇，全身，对角线构图")["options"][0]["scene"]
        changed = merge_scenes(scene, {"goal":"女生在古镇，全身，人物居中",
                                       "fields":{"composition":{"status":"specified","value":"人物居中"}}},
                               replace_goal=True)
        self.assertNotIn("subjects.a.action", changed["fields"])
        self.assertTrue(compile_scene(changed, delivery=True)["ok"])
