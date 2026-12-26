"""Canonical mouth and literal gaze must survive natural text through handoff."""
from copy import deepcopy
import unittest

from ds.assets import apply_asset, AssetError
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.render.render_service import prepare_render_prompt
from ds.semantic_vocabulary import vocabulary_conflicts


class LiteralCanonicalControls(unittest.TestCase):
    def test_closed_smile_and_landing_gaze_are_whole_owned_fields(self):
        for text in (
            "成年女性在窗边，半身，竖幅4:5，闭唇浅笑，视线落在窗外",
            "窗边，女生闭唇浅笑，目光落向窗外，4:5",
            "女生在窗边闭唇浅笑，视线落在窗外，4:5",
            "女生在窗边，闭唇浅笑视线落在窗外，4:5",
        ):
            with self.subTest(text=text):
                plan = plan_intent(text,_include_choices=False)
                self.assertFalse(plan["questions"],plan["questions"])
                self.assertFalse(plan["conflicts"],plan["conflicts"])
                fields=plan["candidates"][0]["scene"]["fields"]
                self.assertEqual(fields["subjects.a.mouth_expression"]["value"],"闭唇浅笑")
                self.assertIn(fields["subjects.a.gaze"]["value"],("视线落在窗外","目光落向窗外"))
                self.assertNotIn("subjects.a.expression",fields)
                span=next(s for s in plan["fact_receipt"]["spans"] if s["text"]=="闭唇浅笑")
                self.assertEqual(span["state"],"structured")
                self.assertEqual(span["paths"],["subjects.a.mouth_expression"])
                option=create_portraits(text,count=1)["options"][0]
                c=compile_scene(option["scene"],delivery=True)
                self.assertTrue(c["ok"],c["issues"])
                p=prepare_render_prompt(c,"unified",None)["prompt"]
                self.assertEqual(p.count("闭唇浅笑"),1,p)
                self.assertEqual(p.count(fields["subjects.a.gaze"]["value"]),1,p)

    def test_no_affirmative_cue_from_negation_quote_or_question(self):
        for clause in ("不要闭唇浅笑","闭唇浅笑？","海报写着“闭唇浅笑”",
                       "不要视线落在窗外","视线落在窗外？","墙上标牌写着“视线落在窗外”"):
            with self.subTest(clause=clause):
                plan=plan_intent("一位女生在窗边，"+clause,_include_choices=False)
                fields=plan["candidates"][0]["scene"]["fields"]
                self.assertNotIn("subjects.a.mouth_expression",fields)
                self.assertNotIn("subjects.a.gaze",fields)
        plan=plan_intent("一位女生在窗边，不露齿闭唇笑",_include_choices=False)
        self.assertFalse(plan["questions"],plan["questions"])
        self.assertEqual(plan["candidates"][0]["scene"]["fields"]["subjects.a.mouth_expression"]["value"],"不露齿闭唇笑")
        self.assertFalse(plan["conflicts"])

    def test_true_gaze_synonym_cannot_bypass_confirmed_goal_admission(self):
        for phrase in ("视线落在窗外","目光落向远处","视线停在镜头","闭目视线落在窗外"):
            with self.subTest(phrase=phrase):
                text="女生在窗边，闭目，"+phrase if not phrase.startswith("闭目") else "女生在窗边，"+phrase
                plan=plan_intent(text,_include_choices=False)
                self.assertTrue(plan["conflicts"],plan)
        # Reproduce the old accepted residual: only eyes are stored, while
        # the direct gaze instruction remains in the source goal.
        scene=create_portraits("女生在窗边，闭目",count=1)["options"][0]["scene"]
        scene["goal"]="女生在窗边，闭目，视线落在窗外"
        scene["provenance"]={"original_goal":scene["goal"],"intent_review":{
            "goal":scene["goal"],"state":"accepted","questions":["视线落在窗外曾作为待确认残句。"]}}
        out=compile_scene(scene,delivery=True)
        self.assertFalse(out["ok"],out)
        self.assertIn("GOAL_LITERAL_CONFLICT",{i["code"] for i in out["issues"]})
        # Actual head orientation is not the same as gaze targeting.
        plan=plan_intent("女生在窗边，闭目，头部朝向右侧",_include_choices=False)
        self.assertFalse(plan["conflicts"],plan["conflicts"])

    def test_scoped_gaze_exclusion_and_mouth_literal_preservation(self):
        s=create_portraits("女生在窗边，闭唇浅笑，半身，竖幅4:5",count=1)["options"][0]["scene"]
        before=deepcopy(s)
        with self.assertRaises(AssetError):
            apply_asset(s,"mouth-motion-part-small",subject="a")
        self.assertEqual(s,before)
        self.assertTrue(vocabulary_conflicts({},"不要望向窗外，视线落在窗外",["subjects.a."]))
        self.assertFalse(vocabulary_conflicts({},"不要看向左侧，视线落在窗外",["subjects.a."]))
