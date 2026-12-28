"""An authored outfit is an ordered set of garment relations, not one guess."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene

class LayeredWardrobeTests(unittest.TestCase):
    def test_layered_garments_preserve_roles_and_source(self):
        brief="一位女生身着浅米色高领毛衣，外面套深褐皮夹克，下身灰色长裙，脚踩黑色靴子，在天桥上站着。"
        p=plan_intent(brief,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(brief,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        f=r["options"][0]["scene"]["fields"]
        outfit=f["subjects.a.clothing"]["value"]
        for raw in ("浅米色高领毛衣","外面套深褐皮夹克","下身灰色长裙","脚踩黑色靴子"):
            self.assertIn(raw,outfit)
            self.assertIn(raw,r["options"][0]["prompt"])
        self.assertEqual(r["options"][0]["prompt"].count("浅米色高领毛衣"),1)
        self.assertEqual(r["options"][0]["scene"]["goal"],brief)
        for raw in ("浅米色高领毛衣","深褐皮夹克","灰色长裙"):
            self.assertTrue(any(x["axis"]=="clothing" and x["raw"]==raw and x["owner"]=="a" for x in p["semantic_facts"]["facts"]),raw)
    def test_layer_replacement_cannot_silently_erase(self):
        brief="女生在窗边，身着白色毛衣，外面套黑色夹克，下身灰色长裙，脚踩黑色靴子"
        r=create_portraits(brief,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        s=deepcopy(r["options"][0]["scene"])
        for value in ("白色毛衣","白色毛衣；外面套黑色夹克；下身灰色长裙"):
            s["fields"]["subjects.a.clothing"]["value"]=value
            self.assertFalse(compile_scene(s,strict=True)["ok"])
    def test_explicit_main_garment_noun_not_unsafe_prefix(self):
        b="女生在河岸散步，米白毛衣是主体服装"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        f=p["candidates"][0]["scene"]["fields"]
        self.assertEqual(f["subjects.a.clothing"]["value"],"米白毛衣是主体服装")
        self.assertTrue(any(x["axis"]=="clothing" and x["raw"]=="米白毛衣" for x in p["semantic_facts"]["facts"]))
    def test_duplicate_slot_requires_clarification(self):
        p=plan_intent("女生在窗边，身着白色毛衣，外面套黑色夹克，外面套红色大衣",_include_choices=False)
        self.assertTrue(p["conflicts"])
    def test_foot_support_not_clothing_and_quoted_layer_is_not_fact(self):
        b="女生在石径，脚踩石板，墙面写有“外面套黑色夹克”"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(any(x["axis"]=="clothing" for x in p["semantic_facts"]["facts"]))
