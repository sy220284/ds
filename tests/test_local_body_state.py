import unittest
from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.compiler import compile_scene


class LocalBodyState(unittest.TestCase):
    def test_arm_state_keeps_established_overall_pose(self):
        brief = "女生坐在河边长椅的右端，左脚着地，右脚搭在左脚脚踝上，手臂自然垂落。"
        plan = plan_intent(brief, _include_choices=False)
        self.assertFalse(plan["questions"], plan["questions"])
        self.assertFalse(plan["conflicts"], plan["conflicts"])
        result = create_portraits(brief, count=1)
        self.assertEqual(result["delivery_status"], "ready")
        scene = result["options"][0]["scene"]
        pose = scene["fields"]["subjects.a.pose"]["value"]
        self.assertIn("坐在河边长椅的右端", pose)
        self.assertIn("手臂自然垂落", pose)
        self.assertEqual(next(a["label"] for a in scene["fields"]["layout"]["value"]["anchors"] if a.get("subject")=="a"), "坐姿全身")
        self.assertTrue(compile_scene(scene, delivery=True)["ok"])

    def test_local_joint_and_balance_are_independent_complete_predicates(self):
        for raw, axis in (("双膝自然弯曲", "footwork"), ("左膝屈着", "footwork"),
                          ("左肩稍低", "body_balance"), ("右肩略微降低", "body_balance"),
                          ("身体重心向前", "body_balance"), ("重心向后", "body_balance")):
            with self.subTest(raw=raw):
                p=plan_intent("女生在公园，" + raw, _include_choices=False)
                self.assertFalse(p["questions"], p["questions"])
                self.assertTrue(any(r["text"]==raw and r["paths"]==["subjects.a."+axis] for r in p["fact_receipt"]["spans"]))

    def test_opposing_shoulder_or_weight_direction_not_silently_joined(self):
        for a,b in (("左肩稍低","右肩稍低"), ("重心向前","重心向后")):
            with self.subTest(a=a,b=b):
                p=plan_intent("女生在公园，" + a + "，" + b, _include_choices=False)
                self.assertTrue(any(a in row.get("values",[]) and b in row.get("values",[]) for row in p["conflicts"]), p["conflicts"])

    def test_unknown_or_representation_not_local_body_state(self):
        for raw in ("左肩可能稍低", "海报写着‘双膝自然弯曲’", "左膝不要弯曲", "重心方向不确定"):
            p=plan_intent("女生在公园，" + raw, _include_choices=False)
            self.assertFalse(any(r["text"]==raw and any(x.endswith((".pose",".footwork",".body_balance")) for x in r["paths"]) for r in p["fact_receipt"]["spans"]))
