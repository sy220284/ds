"""A leaning pose may be supported by the torso, not the hands."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene

class LeaningSupportTests(unittest.TestCase):
    def test_real_lean_location_leg_balance_and_excluded_hands(self):
        b="女生靠在木屋外的栏杆上，重量主要由左腿承担，右腿放松微屈，双手未扶栏杆。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        s=r["options"][0]["scene"];f=s["fields"]
        prompt=r["options"][0]["prompt"]
        self.assertNotIn("从左右两侧边缘伸入",prompt)
        self.assertIn("木屋外的栏杆",f["scene"]["value"])
        self.assertEqual(f["subjects.a.pose"]["value"],"靠在木屋外的栏杆上")
        self.assertIn("重量主要由左腿承担",f["subjects.a.body_balance"]["value"])
        self.assertIn("右腿放松微屈",f["subjects.a.footwork"]["value"])
        self.assertIn("双手未扶栏杆",f["negative"]["value"])
        self.assertTrue(any(x["axis"]=="pose" and x["canonical"]=="leaning" for x in p["semantic_facts"]["facts"]))
        self.assertTrue(any(x["axis"]=="body_balance" and x["canonical"]=="left_leg" for x in p["semantic_facts"]["facts"]))
        self.assertTrue(any(x["axis"]=="body_support" and x["canonical"]=="right_leg_relaxed_bent" for x in p["semantic_facts"]["facts"]))
        changed=deepcopy(s)
        changed["fields"]["subjects.a.hand_gesture"]={"status":"specified","value":"右手扶着栏杆"}
        self.assertFalse(compile_scene(changed,strict=True)["ok"])
        for path,value in (("subjects.a.pose","站着"),("subjects.a.body_balance","重心居中"),
                           ("subjects.a.footwork","双腿自然"),("scene","车站")):
            changed=deepcopy(s)
            changed["fields"][path]["value"]=value
            self.assertFalse(compile_scene(changed,strict=True)["ok"],path)
    def test_existing_explicit_weight_on_leg_is_same_semantic_axis(self):
        b="一位女生在古城石阶，左脚在高一级台阶，右脚落在低一级台阶，重心落左腿。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        self.assertTrue(any(x["axis"]=="body_balance" and x["raw"]=="重心落左腿" and x["canonical"]=="left_leg"
                            for x in p["semantic_facts"]["facts"]))
    def test_two_conflicting_primary_support_legs_require_clarification(self):
        p=plan_intent("女生在街角，重量主要由左腿承担，重量主要由右腿承担",_include_choices=False)
        self.assertTrue(p["conflicts"])
    def test_no_bare_support_object_as_guessed_setting(self):
        p=plan_intent("女生靠在栏杆上",_include_choices=False)
        self.assertFalse(any(x["axis"]=="scene" for x in p["semantic_facts"]["facts"]))
