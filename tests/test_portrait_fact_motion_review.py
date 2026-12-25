"""Regression cases from the live portrait A/B audit (synthetic briefs only)."""
import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent, apply_plan

BASE = "一位女生，场景：公园"


def option(text=BASE, **kwargs):
    return create_portraits(text, count=1, **kwargs)["options"][0]


class FactOwnershipTests(unittest.TestCase):
    def test_scene_boundary_for_compound_turn_expression(self):
        plan = plan_intent({"text": BASE + "，回头微笑"})
        scene = apply_plan(plan, "literal")
        self.assertEqual(scene["fields"]["scene"]["value"], "公园")
        self.assertIn("回头", scene["fields"]["subjects.a.head_pose"]["value"])
        self.assertEqual(scene["fields"]["subjects.a.expression"]["value"], "微笑")
        self.assertTrue(any(s["text"] == "微笑" and "subjects.a.expression" in s["paths"] for s in plan["fact_receipt"]["spans"]))

    def test_landing_is_actor_not_location(self):
        row = option(BASE + "，落地瞬间，全身")
        self.assertEqual(row["scene"]["fields"]["scene"]["value"], "公园")
        self.assertEqual(row["scene"]["fields"]["subjects.a.action"]["value"], "落地瞬间")
        self.assertIn("屈膝", row["prompt"])

    def test_empty_hands_and_explicit_skin_are_person_controls(self):
        scene = apply_plan(plan_intent({"text": BASE + "，双手空着，肤色均匀，半身"}), "literal")
        self.assertEqual(scene["fields"]["scene"]["value"], "公园")
        self.assertEqual(scene["fields"]["subjects.a.hand_gesture"]["value"], "双手空着")
        self.assertEqual(scene["fields"]["subjects.a.skin_finish"]["value"], "肤色均匀")

    def test_distinct_exclusions_have_distinct_source_receipts(self):
        text = BASE + "，不要背包，不要配饰，无雀斑，回头微笑"
        plan = plan_intent({"text": text})
        scene = apply_plan(plan, "literal")
        self.assertEqual(scene["fields"]["scene"]["value"], "公园")
        neg = scene["fields"]["negative"]["value"]
        for phrase in ("不要背包", "不要配饰", "无雀斑"):
            self.assertIn(phrase, neg)
            self.assertTrue(any(s["text"] == phrase and "negative" in s["paths"] for s in plan["fact_receipt"]["spans"]), phrase)

    def test_literal_environment_comma_list_is_preserved(self):
        scene = apply_plan(plan_intent({"text": BASE + "，石板路，灌木和长椅，回头微笑的雕像，全身"}), "literal")
        self.assertIn("石板路，灌木和长椅，回头微笑的雕像", scene["fields"]["scene"]["value"])
        self.assertNotIn("subjects.a.head_pose", scene["fields"])

    def test_semantic_receipt_distinguishes_expected_owner_from_literal_presence(self):
        from ds.intent_planner import _fact_receipt
        text = BASE + "，回头微笑"
        bogus = {"fields":{"scene":{"value":"公园，回头微笑"}},"evidence":[{"phrase":"场景：公园，回头微笑","path":"scene"}],"unresolved":[]}
        candidate = {"goal":text,"fields":bogus["fields"]}
        r = _fact_receipt(text,bogus,candidate)
        self.assertTrue(any(s["state"] == "needs_review" and "回头" in s["text"] for s in r["spans"]))
