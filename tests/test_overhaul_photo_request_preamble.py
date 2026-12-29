"""A normal photo request introducer is syntax, not an unknown field."""
import unittest
from copy import deepcopy
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent

class PhotoRequestPreambleTests(unittest.TestCase):
    def test_bounded_preamble_preserves_physical_actor_and_place(self):
        for b in ("我想要一张照片：女生站在大雨后的便利店门口","请拍摄一张照片：一位女生在窗边","我需要一张人像：女生在街角"):
            with self.subTest(b=b):
                p=plan_intent(b,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"])
                r=create_portraits(b,count=1)
                self.assertEqual(r["delivery_status"],"ready")
                s=r["options"][0]["scene"]
                self.assertEqual(s["goal"],b)
                self.assertFalse(p["fact_receipt"]["discarded"])
                self.assertNotIn("我想要",s["fields"]["scene"]["value"])
    def test_background_crowd_not_primary_actor_or_opaque_object(self):
        b="我想要一张照片：女生站在便利店门口，远处有行人"
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        s=r["options"][0]["scene"]
        self.assertIn("远处有行人",s["fields"]["depth"]["value"])
        self.assertIn("远处有行人",r["options"][0]["prompt"])
        changed=deepcopy(s);changed["fields"].pop("depth")
        self.assertFalse(compile_scene(changed,strict=True)["ok"])
        self.assertEqual(len({k.split(".")[1] for k in s["fields"] if k.startswith("subjects.")}),1)
        from ds.semantic_domains import background_anchor
        self.assertIsNone(background_anchor("背景有红色树图案的海报"))
        self.assertEqual(background_anchor("背景有红色树"),"red_tree")
    def test_quoted_preamble_not_a_real_actor_or_setting(self):
        b="牌子上写着『我想要一张照片：女生在窗边』"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(any(x["axis"] in ("scene","identity.gender") for x in p["semantic_facts"]["facts"]))
