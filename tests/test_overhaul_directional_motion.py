"""Walking phase and local material drift must not be treated as the same force."""
import unittest
from copy import deepcopy

from ds.create import create_portraits
from ds.intent_planner import plan_intent, PlanError
from ds.compiler import compile_scene


class DirectionalMotionTests(unittest.TestCase):
    def test_natural_gait_and_individual_material_motion_ready(self):
        rows=(("一个穿黑色长风衣的女生在石板巷缓缓前行，衣角向后扬起，右脚刚刚落地。", "缓缓前行", "衣角向后扬起"),
              ("女生在晨雾中的石径快走，前脚着地且还在向前迈步，重心向前，头发轻轻往后飘。", "快走", "头发轻轻往后飘"))
        for brief, gait, drift in rows:
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"])
                result=create_portraits(brief,count=1)
                self.assertEqual(result["delivery_status"],"ready")
                o=result["options"][0]
                f=o["scene"]["fields"]
                self.assertIn(gait,f["subjects.a.action"]["value"])
                self.assertIn(drift,f["motion"]["value"])
                self.assertIn(drift,o["prompt"])
                self.assertNotIn("裙摆同向稍滞后",o["prompt"])
                from ds.semantic_facts import candidate_value_matches
                graph=p["semantic_facts"]["facts"]
                action=next(r for r in graph if r["axis"]=="action" and r["raw"]==gait)
                self.assertEqual(action["canonical"],"fast_walk" if gait=="快走" else "walk_forward")
                motion=next(r for r in graph if r["axis"] in ("hair_motion","garment_motion") and r["raw"]==drift)
                self.assertEqual(motion["canonical"],"backward")
                self.assertEqual(motion["owner"],"a")
                self.assertTrue(candidate_value_matches(motion,f["motion"]))
                if "晨雾" in brief:
                    self.assertEqual(f["scene"]["value"], "石径")
                    self.assertEqual(f["atmosphere"]["value"], "晨雾")
                    facts=[x for x in p["semantic_facts"]["facts"] if x["axis"]=="scene"]
                    self.assertEqual(facts[0]["raw"],"石径")
                    self.assertEqual(facts[0]["canonical"],"石径")

    def test_single_hair_drift_is_not_full_body_skirt_requirement(self):
        brief="女生在窗边，半身，头发向右飘"
        result=create_portraits(brief,count=1)
        self.assertEqual(result["delivery_status"],"ready")
        self.assertIn("头发向右飘",result["options"][0]["prompt"])
        self.assertNotIn("裙摆同向",result["options"][0]["prompt"])

    def test_explicit_wind_and_same_target_opposition_rejected_not_other_axis(self):
        for brief in ("女生在海边，风从左吹向右，头发向左飘", "女生在海边，头发向左飘，头发向右飘"):
            with self.subTest(brief=brief):
                self.assertTrue(plan_intent(brief,_include_choices=False)["conflicts"])
                with self.assertRaises(PlanError):
                    create_portraits(brief,count=1)
        independent="女生在海边，风从左吹向右，衣角向后扬起"
        self.assertEqual(create_portraits(independent,count=1)["delivery_status"],"ready")

    def test_bald_cannot_have_hair_drift_but_can_have_garment_drift(self):
        self.assertTrue(plan_intent("女生在海边，光头，头发向右飘",_include_choices=False)["conflicts"])
        self.assertEqual(create_portraits("女生在海边，光头，衣角向后扬起",count=1)["delivery_status"],"ready")

    def test_simultaneous_forward_gait_and_turn_are_retained(self):
        brief="女生在海边木栈道，一边缓步向前一边回眸"
        plan=plan_intent(brief,_include_choices=False)
        self.assertFalse(plan["questions"] or plan["conflicts"])
        option=create_portraits(brief,count=1)["options"][0]
        self.assertIn("缓步向前",option["scene"]["fields"]["subjects.a.action"]["value"])
        self.assertIn("回眸",option["prompt"])

    def test_body_relative_garment_drift_keeps_its_own_target(self):
        brief="女生在寺院回廊，裙摆仍向身后摆动"
        result=create_portraits(brief,count=1)
        self.assertEqual(result["delivery_status"],"ready")
        self.assertIn("裙摆仍向身后摆动",result["options"][0]["scene"]["fields"]["motion"]["value"])

    def test_wardrobe_modified_actor_owns_both_simultaneous_actions(self):
        brief="海风吹过海边木栈道，一位穿米白长裙的女生一边缓步向前一边回眸，目光越过镜头看向远处海面。"
        plan=plan_intent(brief,_include_choices=False)
        self.assertFalse(plan["questions"] or plan["conflicts"])
        result=create_portraits(brief,count=1)
        self.assertEqual(result["delivery_status"],"ready")
        f=result["options"][0]["scene"]["fields"]
        self.assertEqual(f["scene"]["value"],"海边木栈道")
        self.assertEqual(f["weather"]["value"],"海风")
        self.assertIn("米白长裙",f["subjects.a.clothing"]["value"])
        self.assertIn("缓步向前",f["subjects.a.action"]["value"])
        self.assertIn("回眸",f["subjects.a.head_pose"]["value"])
