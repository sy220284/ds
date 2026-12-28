"""Billboard people do not become real cast or mis-own explicit self controls."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene

class BillboardIdentityTests(unittest.TestCase):
    def test_opposite_gender_depiction_and_explicit_self(self):
        b="女生在车站，广告牌上的男生站在右侧；她本人不要戴帽子，镜头平视。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        s=r["options"][0]["scene"]; f=s["fields"]
        self.assertIn("女生",f["subjects.a.appearance"]["value"])
        self.assertNotIn("男生",f["subjects.a.appearance"]["value"])
        self.assertIn("广告牌上的男生站在右侧",f["scene"]["value"])
        self.assertIn("不要戴帽子",f["negative"]["value"])
        changed=deepcopy(s)
        changed["fields"]["subjects.a.ornament"]={"status":"specified","value":"戴着棒球帽"}
        self.assertFalse(compile_scene(changed,strict=True)["ok"])
    def test_unqualified_or_same_gender_reference_not_guessed(self):
        for b in ("女生在车站，广告牌上的男生站在右侧，她不要戴帽子",
                  "女生在车站，广告牌上的女生站在右侧，她本人不要戴帽子"):
            p=plan_intent(b,_include_choices=False)
            self.assertTrue(p["questions"])
    def test_billboard_only_does_not_instantiate_live_actor(self):
        p=plan_intent("广告牌上的男生站在右侧",_include_choices=False)
        self.assertFalse(any(x["axis"]=="identity.gender" for x in p["semantic_facts"]["facts"]))
