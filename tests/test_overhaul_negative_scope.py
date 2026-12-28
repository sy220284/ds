"""Local wardrobe exclusions must not consume the background color."""
import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent


class NegativeScopeTests(unittest.TestCase):
    def test_local_exclusion_and_independent_background_object(self):
        text = "女生在公园，衣服不要绿色，背景保留绿树。"
        plan = plan_intent(text, _include_choices=False)
        fields = plan["candidates"][0]["scene"]["fields"]
        self.assertIn("衣服不要绿色", fields["negative"]["value"])
        self.assertIn("绿树", str(fields["depth"]["value"]))
        self.assertFalse(plan["questions"])
        rows = plan["semantic_facts"]["facts"]
        self.assertTrue(any(r["owner"]=="a" and r["axis"]=="wardrobe.color"
                            and r["canonical"]=="green" and r["polarity"]=="negative" for r in rows))
        self.assertTrue(any(r["owner"]=="background" and r["axis"]=="object"
                            and r["canonical"]=="green_tree" and r["polarity"]=="affirmed" for r in rows))
        result = create_portraits(text, count=1)
        self.assertEqual(result["delivery_status"],"ready",result["questions"])
        self.assertIn("绿树",result["options"][0]["prompt"])
        self.assertIn("衣服不要绿色",result["options"][0]["prompt"])

    def test_same_garment_scope_conflict_blocks_in_both_orders(self):
        for brief in ("女生在公园，穿绿色上衣，衣服不要绿色",
                      "女生在公园，衣服不要绿色，穿绿色上衣",
                      "女生在公园，穿墨绿色大衣，衣服不要绿色"):
            with self.subTest(brief=brief):
                plan = plan_intent(brief, _include_choices=False)
                self.assertTrue(any(c["path"]=="subjects.a.clothing" for c in plan["conflicts"]))
                self.assertFalse(any(c["ready"] for c in plan["candidates"]))

    def test_quoted_and_conditional_exclusions_are_not_asserted(self):
        for suffix in ("海报写着‘衣服不要绿色’", "如果下雨，衣服不要绿色",
                       "不确定衣服要不要绿色"):
            with self.subTest(suffix=suffix):
                plan = plan_intent("女生在公园，"+suffix, _include_choices=False)
                rows = plan["semantic_facts"]["facts"]
                self.assertFalse(any(r["axis"]=="wardrobe.color" and r["polarity"]=="negative" for r in rows))

    def test_negated_background_does_not_become_positive_tree(self):
        plan = plan_intent("女生在公园，背景不要绿树", _include_choices=False)
        self.assertFalse(any(r["owner"]=="background" and r["canonical"]=="green_tree"
                             and r["polarity"]=="affirmed" for r in plan["semantic_facts"]["facts"]))
