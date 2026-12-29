"""A creative brief can introduce one grammatical actor, not an external identity."""
import unittest
from copy import deepcopy

from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene

class InitialActorTests(unittest.TestCase):
    def test_initial_pronoun_with_real_place(self):
        for brief, gender in (("她在咖啡馆窗边，左手托书底，目光看向窗外", "女性"),
                              ("他在车站，右手握书，目光看向远处", "男性")):
            p=plan_intent(brief,_include_choices=False)
            self.assertFalse(p["questions"] or p["conflicts"],p["questions"])
            r=create_portraits(brief,count=1)
            self.assertEqual(r["delivery_status"],"ready")
            scene=r["options"][0]["scene"]; fields=scene["fields"]
            self.assertIn(gender,fields["subjects.a.appearance"]["value"])
            self.assertIn("20岁",fields["subjects.a.appearance"]["value"])
            self.assertIn("书",fields["subjects.a.hand_gesture"]["value"])
            self.assertTrue(any(f["axis"]=="identity.gender" and f["raw"]==brief[0]
                                and f["span"]==[0,1] for f in p["semantic_facts"]["facts"]))
            self.assertNotIn("她在",fields["scene"]["value"])
            self.assertNotIn("他在",fields["scene"]["value"])
            for key,new in (("subjects.a.appearance","30岁男性" if gender=="女性" else "30岁女性"),
                            ("scene","街口")):
                change=deepcopy(scene);change["fields"][key]={"status":"specified","value":new}
                self.assertFalse(compile_scene(change,strict=True)["ok"],key)

    def test_no_real_unique_subject_is_not_inferred(self):
        for brief in ("她右手握书", "她在海报上的咖啡馆", "她在咖啡馆窗边或者车站",
                      "她在咖啡馆窗边，海报上的女孩微笑，她看镜头",
                      "她在车站，朋友站在她旁边，她右手握书",
                      "她本人在车站，右手拿书", "她在车站，另一位女生走来"):
            p=plan_intent(brief,_include_choices=False)
            f=p["candidates"][0]["scene"]["fields"]
            self.assertTrue(p["questions"] or p["conflicts"],brief)
            self.assertFalse(any(row["raw"] in ("她","他") and row["axis"]=="identity.gender"
                                 for row in p["semantic_facts"]["facts"]),brief)

    def test_chair_book_contacts_and_complete_pose(self):
        brief="她在咖啡馆窗边，靠在椅背上翻书，左手托书底，右手只捏住翻起的一角。"
        r=create_portraits(brief,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        row=r["options"][0];scene=row["scene"]
        self.assertIn("坐姿全身",row["prompt"])
        self.assertIn("右手只捏住翻起的书页一角",row["prompt"])
        self.assertNotIn("补充画面要求：靠在椅背上翻书",row["prompt"])
        self.assertNotIn("右手只捏住翻起的一角",row["prompt"])
        for path,value in (("subjects.a.action","看手机"),("subjects.a.hand_gesture","左手托书底"),
                           ("subjects.a.pose","站着"),("negative","不要书本入画")):
            edit=deepcopy(scene);edit["fields"][path]={"status":"specified","value":value}
            self.assertFalse(compile_scene(edit,strict=True)["ok"],path)
        for extra in ("右手拿手机。","不要书本入画。","腾空。"):
            p=plan_intent(brief+extra,_include_choices=False)
            self.assertTrue(p["conflicts"],extra)
        p=plan_intent("女生在咖啡馆窗边，右手只捏住翻起的一角",_include_choices=False)
        self.assertTrue(p["questions"])
        self.assertNotIn("书页",str(p["candidates"][0]["scene"]["fields"].get("subjects.a.hand_gesture")))
        self.assertEqual(create_portraits("女生在咖啡馆窗边，翻书，右手只捏住翻起的一角",count=1)["delivery_status"],"ready")

    def test_existing_authored_identity_is_not_replaced(self):
        src=create_portraits("33岁女性在咖啡馆窗边",count=1)["options"][0]["scene"]
        p=plan_intent("她在车站",scene=src,_include_choices=False)
        for candidate in p["candidates"]:
            self.assertNotIn("20岁",str(candidate["scene"]["fields"].get("subjects.a.appearance")))
