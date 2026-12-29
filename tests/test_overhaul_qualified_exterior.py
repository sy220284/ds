"""A matched parenthetical spatial qualification is distinct from depicted prose."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene

class QualifiedExteriorTests(unittest.TestCase):
    def test_exterior_is_not_interior(self):
        b="女生站在展馆（玻璃墙外，不是展馆里面），全身。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        f=p["candidates"][0]["scene"]["fields"]
        self.assertIn("展馆",f["scene"]["value"])
        self.assertIn("玻璃墙外",f["scene"]["value"])
        self.assertIn("不是展馆里面",f["negative"]["value"])
        self.assertEqual(f["subjects.a.pose"]["value"],"站着")
        self.assertFalse(p["fact_receipt"]["discarded"])
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        for path,value in (("scene","展馆里面"),("scene","展馆；玻璃墙外；展馆里面"),("negative","不要其他人"),("subjects.a.pose","坐着")):
            changed=deepcopy(r["options"][0]["scene"])
            changed["fields"][path]={"status":"specified","value":value}
            self.assertFalse(compile_scene(changed,strict=True)["ok"],path)
    def test_exact_same_venue_and_real_person(self):
        for b in ("女生坐在图书馆（外墙外，不是图书馆里面），全身。",
                  "女生站在博物馆(玻璃墙外,不是博物馆内)，全身。"):
            p=plan_intent(b,_include_choices=False)
            self.assertFalse(p["questions"] or p["conflicts"])
        for b in ("女生站在展馆（玻璃墙外，不是博物馆里面），全身。",
                  "女生站在展馆（玻璃墙外或者里面），全身。",
                  "女生站在展馆（画中人物在玻璃墙外，不是展馆里面），全身。",
                  "海报写着『女生站在展馆（玻璃墙外，不是展馆里面）』"):
            p=plan_intent(b,_include_choices=False)
            self.assertTrue(p["questions"],b)
            self.assertFalse(p["candidates"][0]["scene"]["fields"].get("negative",{}).get("value"),b)
