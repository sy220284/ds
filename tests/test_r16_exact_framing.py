"""R16 end-user framing: exact controls remain visible through delivery."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent, PlanError
from ds.compiler import compile_scene
from ds.workflow import WorkflowError

class ExactFramingTests(unittest.TestCase):
    def test_half_near(self):
        for brief in ("女生在便利店门口，半身近景", "女生在便利店门口，半身，近景"):
            report = create_portraits(brief)
            scene = report["options"][0]["scene"]
            self.assertEqual(scene["fields"]["framing"]["value"], "半身近景")
            self.assertEqual(scene["fields"]["layout"]["value"]["anchors"][0]["role"], "人物上半身")
    def test_actor_prefix(self):
        scene = create_portraits("女生在鸟居长廊，人物全身，4:5")["options"][0]["scene"]
        self.assertEqual(scene["fields"]["framing"]["value"], "人物全身")
        self.assertEqual(scene["fields"]["layout"]["value"]["anchors"][0]["role"], "人物全身")
    def test_environment_full(self):
        report = create_portraits("一名女生在石质旋梯上回头，环境全景")
        scene = report["options"][0]["scene"]
        self.assertEqual(scene["fields"]["framing"]["value"], "环境全景")
        self.assertLessEqual(scene["fields"]["layout"]["value"]["anchors"][0]["box"][3], .25)
    def test_conflicting_controls(self):
        for text in ("半身近景，全身", "半身，近景，远景"):
            self.assertTrue(plan_intent({"text": "女生在便利店门口，"+text})["conflicts"])
    def test_unknown_reading_is_actionable(self):
        report=create_portraits("女生在咖啡馆窗边阅读，半身，4:5")
        self.assertEqual(report["delivery_status"],"ready")
        scene=report["options"][0]["scene"]
        self.assertEqual(scene["fields"]["subjects.a.action"]["value"],"阅读")
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_delivery_rejects_lost_independent_axis(self):
        scene = create_portraits("女生在便利店门口，半身近景")["options"][0]["scene"]
        for wrong in ("半身", "近景", "半身，远景", "全身"):
            changed = deepcopy(scene)
            changed["fields"]["framing"]["value"] = wrong
            result = compile_scene(changed, delivery=True)
            self.assertFalse(result["ok"], wrong)
            self.assertIn("GOAL_LITERAL_CONFLICT", {i["code"] for i in result["issues"]})
        for right in ("半身，近景", {"shot":"half_body","controls":{"distance_class":"近景"}}):
            changed = deepcopy(scene)
            changed["fields"]["framing"]["value"] = right
            self.assertTrue(compile_scene(changed, delivery=True)["ok"], right)

    def test_delivery_rejects_dominant_figure_in_environment(self):
        env = create_portraits("女生在石质旋梯上，环境全景")["options"][0]["scene"]
        close = create_portraits("女生在石质旋梯上，全身")["options"][0]["scene"]
        for field, replacement in (("layout",close["fields"]["layout"]), ("framing",close["fields"]["framing"])):
            changed = deepcopy(env)
            changed["fields"][field] = replacement
            result = compile_scene(changed, delivery=True)
            self.assertFalse(result["ok"])
            self.assertIn("GOAL_LITERAL_CONFLICT", {i["code"] for i in result["issues"]})

    def test_quoted_and_negative_not_promoted(self):
        for text in ("海报上写着“半身近景”", "不要半身近景"):
            plan = plan_intent({"text":"女生在便利店门口，"+text})
            self.assertNotEqual(plan["candidates"][0]["scene"]["fields"].get("framing",{}).get("value"), "半身近景")

    def test_leg_visibility_still_required(self):
        report=create_portraits("女生在便利店门口，奔跑，半身近景")
        self.assertTrue(compile_scene(report["options"][0]["scene"],delivery=True)["ok"])
        with self.assertRaises(PlanError):
            create_portraits("女生在便利店门口，奔跑，半身近景，双脚必须入画")
        changed = deepcopy(create_portraits("女生在便利店门口，半身近景")["options"][0]["scene"])
        changed["fields"]["subjects.a.action"] = {"value":"奔跑","status":"specified","source":"user"}
        result = compile_scene(changed, delivery=True)
        self.assertTrue(result["ok"],result["issues"])

    def test_reading_with_book_is_not_a_hold(self):
        row = create_portraits("女生在咖啡馆，阅读书本，半身，4:5")["options"][0]
        self.assertIn("书本与阅读关系完整入画", row["prompt"])
        self.assertNotIn("持物手与物件完整入画", row["prompt"])

    def test_environment_full_body_combination(self):
        for text in ("环境全景，人物全身", "全身环境全景"):
            scene = create_portraits("女生在公园，"+text)["options"][0]["scene"]
            self.assertEqual(scene["fields"]["framing"]["value"], "全身环境全景")
            self.assertEqual(scene["fields"]["layout"]["value"]["anchors"][0]["role"], "人物全身")
            self.assertLessEqual(scene["fields"]["layout"]["value"]["anchors"][0]["box"][3], .25)
        with self.assertRaises(WorkflowError) as cm:
            create_portraits("女生在公园，环境全景，人物占画高85%")
        self.assertIn("冲突", str(cm.exception))
        self.assertTrue(plan_intent("女生在公园，环境全景，半身")["conflicts"])

    def test_near_medium_body_and_distance(self):
        for text,expected,role in (("半身中景","半身中景","人物上半身"),
                                    ("半身，中景","半身中景","人物上半身"),
                                    ("近景","近景","人物上半身"),
                                    ("中景","中景","人物大腿以上")):
            scene = create_portraits("女生在公园，"+text)["options"][0]["scene"]
            self.assertEqual(scene["fields"]["framing"]["value"],expected)
            self.assertEqual(scene["fields"]["layout"]["value"]["anchors"][0]["role"],role)
            changed = deepcopy(scene)
            changed["fields"]["framing"]["value"] = "全身"
            self.assertFalse(compile_scene(changed,delivery=True)["ok"])
            changed = deepcopy(scene)
            changed["fields"]["subjects.a.action"] = {"value":"奔跑","status":"specified","source":"user"}
            checked=compile_scene(changed,delivery=True)
            if "半身" in text:
                self.assertTrue(checked["ok"],checked["issues"])
            else:
                self.assertFalse(checked["ok"])
                self.assertIn("PORTRAIT_CROP",{i["code"] for i in checked["issues"]})

    def test_head_and_shoulders_requires_compatible_geometry(self):
        plan = plan_intent("女生在公园，头肩近景")
        self.assertEqual(plan["candidates"][0]["scene"]["fields"]["framing"]["value"],"头肩近景")
        row=create_portraits("女生在公园，头肩近景")["options"][0]
        self.assertEqual(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["role"],"人物头肩")
        self.assertIn("保留头顶、双肩及上胸",row["prompt"])
