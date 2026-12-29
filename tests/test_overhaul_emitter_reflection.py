"""An explicit colored emitter and a visible reflection are distinct facts."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene

class EmitterReflectionTests(unittest.TestCase):
    def test_actual_emitter_ground_reflection_and_face_light(self):
        b="我想要一张照片：女生站在大雨后的便利店门口，右侧灯牌发出蓝光，蓝色倒影落在她身后的湿地，脸由门内暖光照亮，远处有行人。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        o=r["options"][0];s=o["scene"]
        for phrase in ("右侧灯牌发出蓝光","蓝色倒影落在她身后的湿地","脸由门内暖光照亮"):
            self.assertIn(phrase,s["fields"]["light"]["value"])
            self.assertIn(phrase,o["prompt"])
        facts=[x for x in p["semantic_facts"]["facts"] if x["axis"] in ("light.source","light.receiver")]
        self.assertIn({"source":"灯牌","direction":"right","color":"blue"},[x["canonical"] for x in facts])
        self.assertIn({"receiver":"湿地","color":"blue","relation":"behind_actor"},[x["canonical"] for x in facts])
        for changed in ("脸由门内暖光照亮",
                        "右侧灯牌发出蓝光；脸由门内暖光照亮",
                        "蓝色倒影落在她身后的湿地；脸由门内暖光照亮"):
            edited=deepcopy(s)
            edited["fields"]["light"]["value"]=changed
            self.assertFalse(compile_scene(edited,strict=True)["ok"])
    def test_unbound_reflection_does_not_invent_or_link_emitter(self):
        b="女生在街角，红色倒影落在湿润地面"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        f=p["candidates"][0]["scene"]["fields"]
        self.assertEqual(f["light"]["value"],"红色倒影落在湿润地面")
        self.assertFalse(any(x["axis"]=="light.source" for x in p["semantic_facts"]["facts"]))
    def test_quoted_fixture_and_uncertain_choice_not_asserted(self):
        for b in ("女生在街角，牌子写着『右侧灯牌发出蓝光』","女生在街角，是否应该右侧灯牌发出蓝光？"):
            p=plan_intent(b,_include_choices=False)
            self.assertFalse(any(x["axis"]=="light.source" and x["canonical"].get("source")=="灯牌" for x in p["semantic_facts"]["facts"]))
