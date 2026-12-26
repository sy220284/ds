"""Integration of bounded literal walking facts with motion/crop witnesses."""
import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.portrait_motion import motion_witness
from ds.workflow import WorkflowError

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
                self.assertIn("足部支撑关系",report["options"][0]["prompt"])
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])
    def test_general_walking_half_body_does_not_force_hidden_footfall(self):
        report=create_portraits("女生在鸟居长廊中漫步，半身，4:5",count=1)
        scene=report["options"][0]["scene"]
        self.assertEqual(scene["fields"]["subjects.a.action"]["value"],"漫步")
        self.assertIn("半身",scene["fields"]["framing"]["value"])
        self.assertNotIn("足部支撑关系",report["options"][0]["prompt"])
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])
    def test_physical_motion_needing_complete_body_remains_guarded(self):
        for action in ("奔跑","倒退着走","跨步"):
            with self.subTest(action=action):
                with self.assertRaises(WorkflowError):
                    create_portraits("女生在街道，"+action+"，半身，4:5",count=1)

if __name__=="__main__": unittest.main()
