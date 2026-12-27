"""Regression: connectives and modal clauses never create false author facts."""
import unittest

from ds.author_facts import scoped_matches
from ds.intent_planner import _clauses, plan_intent


def parsed(text):
    plan = plan_intent(text, _include_choices=False)
    fields = plan["candidates"][0]["scene"]["fields"]
    return plan, {key: row.get("value") for key, row in fields.items()}


class ClauseScope(unittest.TestCase):
    def test_label_does_not_absorb_actor_and_negative_clause(self):
        text = "一位女生，场景：旧书店，她坐着看书且闭眼，不要笑容"
        plan, fields = parsed(text)
        self.assertEqual(fields.get("scene"), "旧书店")
        self.assertEqual(fields.get("negative"), "不要笑容")
        # The single-frame reading/closed-eyes relation requires a decision.
        # Do not certify an unparsed multi-action conjunction.
        self.assertTrue(plan["questions"])
        self.assertIn("她坐着看书且闭眼", str(plan["questions"]))
        self.assertEqual(_clauses(text), ["一位女生", "场景：旧书店",
                                         "她坐着看书且闭眼", "不要笑容"])

    def test_condition_never_becomes_unconditional_action_or_weather(self):
        for text in ("一位女生在公园，如果下雨就撑伞，晴天就把伞收起来",
                     "一位女生在公园，如果下雨，撑伞",
                     "一位女生，场景：旧书店，如果有窗光就用侧光"):
            with self.subTest(text=text):
                plan, fields = parsed(text)
                self.assertTrue(plan["questions"])
                for key in ("subjects.a.action", "atmosphere", "light"):
                    self.assertFalse(fields.get(key), (text, key, fields))
                self.assertNotIn("如果", fields.get("scene") or "")
                hits = scoped_matches(text, r"撑伞|侧光|晴天")
                self.assertFalse(any(hit.state == "affirmed" for hit in hits), hits)

    def test_epistemic_statement_is_not_negative(self):
        for text in ("不知道观众坐在哪里", "一位女生，不知道观众坐在哪里",
                     "一位女生，场景：早市，不知道观众坐在哪里"):
            with self.subTest(text=text):
                plan, fields = parsed(text)
                self.assertFalse(fields.get("negative"))
                self.assertTrue(plan["questions"])
                self.assertNotIn("不知道", fields.get("scene") or "")

    def test_pair_of_simultaneous_predicates_has_exact_boundary(self):
        text = "一位女生在花房一边阅读书本一边微笑"
        plan, fields = parsed(text)
        self.assertEqual(fields.get("scene"), "在花房")
        self.assertEqual(fields.get("subjects.a.action"), "阅读书本")
        self.assertEqual(fields.get("subjects.a.expression"), "微笑")
        self.assertFalse(plan["questions"])
        self.assertEqual(_clauses(text), ["一位女生在花房", "阅读书本", "微笑"])

    def test_contrast_keeps_polarity_local(self):
        text = "一位女生在公园，不回头但看向海面"
        plan, fields = parsed(text)
        self.assertEqual(fields.get("negative"), "不回头")
        self.assertEqual(fields.get("subjects.a.gaze"), "看向海面")
        self.assertFalse(fields.get("subjects.a.head_pose"))
        self.assertFalse(plan["questions"])
        self.assertEqual(_clauses(text), ["一位女生在公园", "不回头", "看向海面"])

    def test_quoted_visual_control_retains_literal_owner(self):
        text = "一位女生，场景：旧书店，海报写着“回头微笑”，不要笑容"
        plan, fields = parsed(text)
        self.assertEqual(fields.get("scene"), "旧书店，海报写着“回头微笑”")
        self.assertEqual(fields.get("negative"), "不要笑容")
        self.assertFalse(fields.get("subjects.a.head_pose"))
        self.assertFalse(fields.get("subjects.a.expression"))
        self.assertFalse(plan["questions"])

    def test_real_environment_comma_list_remains_labelled(self):
        text = "一位女生，场景：旧书店，书架和暖色墙面，木地板"
        plan, fields = parsed(text)
        self.assertEqual(fields.get("scene"), "旧书店，书架和暖色墙面，木地板")
        self.assertFalse(plan["questions"])

    def test_lexical_homographs_are_not_connectives(self):
        for text, place in (("一位女生在并州广场微笑", "在并州广场"),
                            ("一位女生在公园一边", "在公园一边"),
                            ("一位女生，场景：旧书店，主要是深色木质装修",
                             "旧书店，主要是深色木质装修")):
            with self.subTest(text=text):
                plan, fields = parsed(text)
                self.assertEqual(fields.get("scene"), place)
                self.assertFalse(plan["questions"])

    def test_owned_predicates_compose_after_location_and_identity(self):
        for text, expected in (
                ("一位女生在旧书店里手里有一朵花并看向窗外",
                 {"scene":"在旧书店里", "subjects.a.hand_gesture":"手里有一朵花",
                  "subjects.a.gaze":"看向窗外"}),
                ("一位女生在海边不回头但看向海面",
                 {"scene":"在海边", "negative":"不回头", "subjects.a.gaze":"看向海面"}),
                ("一位女生在公园，不回头也不看镜头",
                 {"scene":"在公园", "negative":"不回头；不看镜头"})):
            with self.subTest(text=text):
                plan, fields = parsed(text)
                for key, value in expected.items():
                    self.assertEqual(fields.get(key), value, (text, fields))
                self.assertFalse(plan["questions"], plan["questions"])

    def test_modal_scope_ends_at_explicit_field_or_sentence(self):
        plan, fields = parsed("一位女生，场景：旧书店，如果有窗光就用侧光，画幅：9:16")
        self.assertTrue(plan["questions"])
        self.assertEqual(fields.get("aspect_ratio"), "9:16")
        self.assertFalse(fields.get("light"))
        text = "一位女生在公园，如果下雨，撑伞；侧光"
        plan, fields = parsed(text)
        self.assertTrue(plan["questions"])
        self.assertFalse(fields.get("subjects.a.action"))
        self.assertEqual(fields.get("light"), "侧光")
        self.assertEqual([hit.state for hit in scoped_matches(text, r"撑伞|侧光")],
                         ["uncertain", "affirmed"])

    def test_quoted_condition_does_not_extend_scope(self):
        text = "一位女生，场景：旧书店，海报写着“如果下雨就撑伞”，侧光"
        plan, fields = parsed(text)
        self.assertFalse(plan["questions"])
        self.assertEqual(fields.get("scene"), "旧书店，海报写着“如果下雨就撑伞”")
        self.assertEqual(fields.get("light"), "侧光")
        self.assertFalse(fields.get("subjects.a.action"))
        self.assertEqual([hit.state for hit in scoped_matches(text, r"撑伞|侧光")],
                         ["affirmed"])

    def test_proved_identity_before_unresolved_condition_is_preserved(self):
        plan, fields = parsed("一位35岁男士如果下雨就撑伞")
        self.assertTrue(plan["questions"])
        self.assertIn("35岁", fields.get("subjects.a.appearance") or "")
        self.assertIn("男士", fields.get("subjects.a.appearance") or "")
        self.assertFalse(fields.get("subjects.a.action"))
