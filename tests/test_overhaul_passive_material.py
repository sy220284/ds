"""Admit only source-owned material motion, garment and viewpoint."""
import unittest
from copy import deepcopy
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.semantic_facts import candidate_value_matches

class PassiveMaterialTests(unittest.TestCase):
    def test_short_hair_passive_direction_owned(self):
        brief="女生在窗边，半身，短发被风轻轻吹向左侧"
        plan=plan_intent(brief,_include_choices=False)
        self.assertFalse(plan["questions"] or plan["conflicts"])
        report=create_portraits(brief,count=1)
        self.assertEqual(report["delivery_status"],"ready")
        f=report["options"][0]["scene"]["fields"]
        self.assertEqual(f["subjects.a.hair"]["value"],"短发")
        self.assertIn("短发被风轻轻吹向左侧",f["motion"]["value"])
        fact=next(x for x in plan["semantic_facts"]["facts"] if x["axis"]=="hair_motion")
        self.assertEqual(fact["canonical"],"left")
        self.assertEqual(fact["raw"],"被风轻轻吹向左侧")
        self.assertTrue(candidate_value_matches(fact,f["motion"]))
        for wrong in ("裙摆被风轻轻吹向左侧","被风轻轻吹向左侧","短发被风轻轻吹向右侧"):
            self.assertFalse(candidate_value_matches(fact,{"status":"specified","value":wrong}))
    def test_passive_source_survives_strict_edit(self):
        b="女生在窗边，半身，短发被风轻轻吹向左侧"
        s=create_portraits(b,count=1)["options"][0]["scene"]
        for value in (None,"头发向左飘","裙摆被风轻轻吹向左侧"):
            changed=deepcopy(s)
            if value is None:
                changed["fields"].pop("motion")
            else:
                changed["fields"]["motion"]["value"]=value
            self.assertFalse(compile_scene(changed,strict=True)["ok"])
    def test_passive_wind_conflict_and_ownership(self):
        for brief in ("女生在窗边，光头，短发被风吹向左侧",
                      "女生在窗边，风从左吹向右，短发被风吹向左侧"):
            self.assertTrue(plan_intent(brief,_include_choices=False)["conflicts"])
        p=plan_intent("女生在窗边，半身，被风轻轻吹向左侧",_include_choices=False)
        self.assertTrue(p["questions"])
    def test_named_garment_must_end_at_garment_head(self):
        from ds.semantic_domains import named_garment
        self.assertIsNone(named_garment("红色上衣图案的海报"))
        self.assertIsNone(named_garment("黑色长款大衣的人像画"))
        self.assertEqual(named_garment("黑色长款大衣").kind,"coat")
        p=plan_intent("女生，场景：古镇石桥，石板路，红色上衣图案的海报，侧逆光",_include_choices=False)
        f=p["candidates"][0]["scene"]["fields"]
        self.assertIn("海报",f["scene"]["value"])
        self.assertNotIn("subjects.a.clothing",f)
    def test_coherent_bare_clothing_and_front_framing(self):
        brief="一位二十一岁女孩，窗前柔和逆光，短发被风轻轻吹向左侧，黑色长款大衣，正面半身，偏冷胶片风。"
        plan=plan_intent(brief,_include_choices=False)
        self.assertFalse(plan["questions"] or plan["conflicts"])
        result=create_portraits(brief,count=1)
        self.assertEqual(result["delivery_status"],"ready")
        f=result["options"][0]["scene"]["fields"]
        self.assertEqual(f["subjects.a.clothing"]["value"],"黑色长款大衣")
        self.assertEqual(f["framing"]["value"],"半身")
        self.assertEqual(f["scene"]["value"],"窗前")
        self.assertEqual(f["light"]["value"],"柔和逆光")
        self.assertTrue(any(x["axis"]=="scene" and x["raw"]=="窗前" for x in plan["semantic_facts"]["facts"]))
        self.assertIn("正面",f["subjects.a.body_orientation"]["value"])
        self.assertIn("偏冷胶片风",f["style"]["value"])
