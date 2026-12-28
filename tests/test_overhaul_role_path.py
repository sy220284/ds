"""Physical actor nouns and path/gaze phase remain source-owned."""
import unittest
from copy import deepcopy
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent

class RolePathTests(unittest.TestCase):
    def test_role_and_path_phase(self):
        b="女游客在寺院回廊沿墙行走，走到转角时抬眼望向另一侧的廊柱，裙摆仍向身后摆动。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        f=r["options"][0]["scene"]["fields"]
        self.assertIn("女游客",f["subjects.a.appearance"]["value"])
        self.assertIn("寺院回廊",f["scene"]["value"])
        self.assertIn("沿墙行走",f["subjects.a.action"]["value"])
        self.assertIn("走到转角时抬眼",f["subjects.a.action"]["value"])
        self.assertIn("另一侧的廊柱",str(f["subjects.a.gaze"]["value"]))
        self.assertIn("裙摆仍向身后摆动",f["motion"]["value"])
        graph=p["semantic_facts"]["facts"]
        for axis,canonical in (("identity.gender","female"),("action","walk_along_wall"),("garment_motion","backward")):
            self.assertTrue(any(x["axis"]==axis and x["canonical"]==canonical and x["owner"]=="a" for x in graph),axis)
    def test_phase_and_target_cannot_be_silently_replaced(self):
        b="女游客在寺院回廊沿墙行走，走到转角时抬眼望向另一侧的廊柱，裙摆仍向身后摆动。"
        s=create_portraits(b,count=1)["options"][0]["scene"]
        for path,value in (("subjects.a.gaze","看向镜头"),("subjects.a.action","静止站立"),
                           ("subjects.a.action","走到转角时抬眼"),("subjects.a.gaze",None)):
            edited=deepcopy(s)
            if value is None:
                edited["fields"].pop(path)
            else:
                edited["fields"][path]["value"]=value
            result=compile_scene(edited,strict=True)
            self.assertFalse(result["ok"],path)
    def test_role_gender_not_defaulted_and_pronoun_bound(self):
        b="男游客在海边木栈道行走，他右手拿着手机"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(b,count=1)
        f=r["options"][0]["scene"]["fields"]
        self.assertIn("男游客",f["subjects.a.appearance"]["value"])
        self.assertNotIn("女性",f["subjects.a.appearance"]["value"])
        self.assertIn("手机",f["subjects.a.hand_gesture"]["value"])
    def test_represented_role_is_not_an_extra_live_actor(self):
        p=plan_intent("女生在窗边，墙上有一幅男游客的画像",_include_choices=False)
        self.assertFalse(any(x["axis"]=="identity.gender" and x["canonical"]=="male" for x in p["semantic_facts"]["facts"]))
