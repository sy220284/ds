"""A prohibition over disjunctive operations is not a choice of operation."""
import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.intent_planner import plan_intent


class ProhibitionScope(unittest.TestCase):
    def test_prohibition_is_not_an_unresolved_alternative(self):
        for phrase in ("不可裁切或拉伸","不能裁切或拉伸","不可以裁切或拉伸","禁止裁切或拉伸"):
            with self.subTest(phrase=phrase):
                brief="女生在公园，全身，9:16，人物占画面高度85%，"+phrase
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"],p["questions"])
                fields=p["candidates"][0]["scene"]["fields"]
                self.assertIn(phrase,fields["negative"]["value"])
                self.assertTrue(any(s["text"]==phrase and s["state"]=="structured" and "negative" in s["paths"]
                                    for s in p["fact_receipt"]["spans"]))
                result=create_portraits(brief,count=1)
                self.assertEqual("ready",result["delivery_status"],result["questions"])
                option=result["options"][0]
                self.assertIn(phrase,option["prompt"])
                s=option["scene"]
                self.assertEqual("9:16",s["fields"]["aspect_ratio"]["value"])
                figure=next(a for a in s["fields"]["layout"]["value"]["anchors"] if a.get("subject")=="a")
                self.assertEqual("人物全身",figure["label"])
                self.assertAlmostEqual(.85,figure["box"][3])
                self.assertTrue(compile_scene(s,delivery=True)["ok"])

    def test_epistemic_or_conditional_scope_does_not_become_prohibition(self):
        for clause in ("不能确定穿红衣或蓝衣","不可能确定穿红衣或蓝衣","如果缩图，不能裁切或拉伸","海报写着“不可裁切或拉伸”"):
            with self.subTest(clause=clause):
                p=plan_intent("女生在公园，"+clause,_include_choices=False)
                fields=p["candidates"][0]["scene"]["fields"]
                self.assertFalse(fields.get("negative",{}).get("value"),p)
                self.assertFalse(fields.get("subjects.a.clothing",{}).get("value"),p)
