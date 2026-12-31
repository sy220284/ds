"""Integration of bounded literal walking facts with motion/crop witnesses."""
import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.portrait_motion import motion_witness
from ds.intent_planner import PlanError

class VisualCrossStageR1(unittest.TestCase):
    def test_r1_actor_predicate_walk_is_shared_with_visible_motion_witness(self):
        for text in ("女生在朱红色鸟居长廊中漫步，全身，竖幅4:5",
                     "混凝土建筑楼梯平台，女生走过平台，全身，竖幅4:5",
                     "女生，步行，全身，竖幅4:5，场景：街道"):
            with self.subTest(text=text):
                report=create_portraits(text,count=1)
                scene=report["options"][0]["scene"]
                path="subjects.a.action"
                witness=motion_witness(path,scene["fields"][path]["value"],scene)
                self.assertIsNotNone(witness)
                self.assertEqual(witness["phase"],"walking")
                self.assertEqual(set(witness["axes"]),{"footwork","body_balance"})
                self.assertIn("前脚刚踏实，后脚脚跟抬起、前脚掌仍贴地",witness["axes"]["footwork"])
                self.assertIn("重心正向前方支撑脚平稳转移",witness["axes"]["body_balance"])
                for axis_text in witness["axes"].values():
                    self.assertIn(axis_text,report["options"][0]["prompt"])
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])
    def test_general_walking_half_body_does_not_force_hidden_footfall(self):
        report=create_portraits("女生在鸟居长廊中漫步，半身，4:5",count=1)
        scene=report["options"][0]["scene"]
        self.assertEqual(scene["fields"]["subjects.a.action"]["value"],"漫步")
        self.assertIn("半身",scene["fields"]["framing"]["value"])
        for cue in ("足部支撑关系", "前脚刚踏实", "后脚脚跟抬起", "支撑脚平稳转移", "尚未腾空"):
            self.assertNotIn(cue, report["options"][0]["prompt"])
        self.assertIsNone(motion_witness("subjects.a.action", scene["fields"]["subjects.a.action"]["value"], scene))
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])
    def test_physical_motion_needing_complete_body_remains_guarded(self):
        for action in ("奔跑","倒退着走","跨步"):
            with self.subTest(action=action):
                brief="女生在街道，"+action+"，半身，4:5"
                row=create_portraits(brief,count=1)["options"][0]
                self.assertTrue(compile_scene(row["scene"],delivery=True)["ok"])
                with self.assertRaises(PlanError):
                    create_portraits(brief+"，双脚必须入画",count=1)

if __name__=="__main__": unittest.main()
