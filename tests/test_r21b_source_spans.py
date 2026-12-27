"""Source positions distinguish repeated words from independent author facts."""

import unittest

from ds.intent_planner import _clause_sources, _clauses, plan_intent


def _receipt(text):
    report = plan_intent(text, _include_choices=False)
    rows = report["fact_receipt"]["spans"]
    for row in rows:
        start, end = row["span"]
        if text[start:end] != row["text"]:
            raise AssertionError(f"source interval mismatch: {row}")
    return rows


def _at(rows, start, end):
    return [
        row for row in rows
        if row["span"][0] < end and start < row["span"][1]
    ]


class AuthorSourceSpanTests(unittest.TestCase):
    def assert_owned(self, rows, start, phrase, path):
        witnesses = _at(rows, start, start + len(phrase))
        self.assertTrue(witnesses)
        self.assertTrue(all(
            row["state"] == "structured" and path in row["paths"]
            for row in witnesses
        ), witnesses)

    def assert_not_owned(self, rows, start, phrase, path):
        self.assertFalse(any(
            path in row["paths"] for row in _at(rows, start, start + len(phrase))
        ), rows)

    def test_lexical_source_slices_keep_original_offsets_and_quotes(self):
        text = "  女生在古城门口，  50mm镜头 竖幅9:16，海报写着“微笑，微笑” "
        sources = _clause_sources(text)
        self.assertEqual([source.text for source in sources], _clauses(text))
        self.assertTrue(any(source.text == "海报写着“微笑，微笑”" for source in sources))
        for source in sources:
            self.assertEqual(
                tuple(range(source.offsets[0], source.offsets[-1] + 1)),
                tuple(source.offsets),
            )
            self.assertEqual(text[source.offsets[0]:source.offsets[-1] + 1], source.text)

    def test_identity_aggregated_across_clauses_retains_each_source(self):
        text = "女生在古城门口，二十岁，女生"
        rows = _receipt(text)
        for start, phrase in ((text.index("女生"),"女生"),(text.index("二十岁"),"二十岁"),
                              (text.rindex("女生"),"女生")):
            self.assert_owned(rows,start,phrase,"subjects.a.appearance")

    def test_real_smile_is_not_confused_with_identical_quoted_word(self):
        text = "女生在古城门口，微笑，海报写着“微笑”"
        rows = _receipt(text)
        self.assert_owned(rows, text.index("微笑"), "微笑", "subjects.a.expression")
        self.assert_not_owned(rows, text.rindex("微笑"), "微笑", "subjects.a.expression")

    def test_repeated_word_across_independent_fields_keeps_both_owners(self):
        text = "女生在古城门口，微笑，风格：微笑"
        rows = _receipt(text)
        self.assert_owned(rows, text.index("微笑"), "微笑", "subjects.a.expression")
        self.assert_owned(rows, text.rindex("微笑"), "微笑", "style")
        self.assert_not_owned(rows, text.rindex("微笑"), "微笑", "subjects.a.expression")

    def test_duplicate_negative_in_quote_does_not_erase_real_exclusion(self):
        text = "女生在古城门口，不要微笑，海报写着“不要微笑”"
        rows = _receipt(text)
        self.assert_owned(rows, text.index("不要微笑"), "不要微笑", "negative")
        self.assert_not_owned(rows, text.rindex("不要微笑"), "不要微笑", "negative")

    def test_negative_can_contain_same_word_as_explicit_scene(self):
        text = "一位女生，场景：有微笑的雕像；不要微笑"
        rows = _receipt(text)
        self.assert_owned(rows, text.index("微笑"), "微笑", "scene")
        self.assert_owned(rows, text.rindex("不要微笑"), "不要微笑", "negative")
        self.assert_not_owned(rows, text.index("微笑"), "微笑", "negative")

    def test_question_repeat_does_not_mark_prior_affirmative_as_uncertain(self):
        text = "女生在古城门口，微笑，微笑？"
        rows = _receipt(text)
        self.assert_owned(rows, text.index("微笑"), "微笑", "subjects.a.expression")
        self.assertTrue(all(
            row["state"] == "needs_review"
            for row in _at(rows, text.rindex("微笑"), text.rindex("微笑") + 2)
        ))
        self.assert_not_owned(rows, text.rindex("微笑"), "微笑", "subjects.a.expression")

    def test_repeated_independent_affirmatives_both_have_source_witness(self):
        text = "女生在古城门口，微笑，微笑"
        rows = _receipt(text)
        self.assert_owned(rows, text.index("微笑"), "微笑", "subjects.a.expression")
        self.assert_owned(rows, text.rindex("微笑"), "微笑", "subjects.a.expression")

    def test_ambiguous_repeat_without_proven_boundary_is_not_all_structured(self):
        text = "女生在古城门口，微笑的雕像微笑"
        rows = _receipt(text)
        self.assertTrue(all(
            row["state"] == "needs_review"
            for row in _at(rows, text.index("微笑"), len(text))
        ))
        self.assert_not_owned(rows, text.index("微笑"), "微笑", "subjects.a.expression")
        self.assert_not_owned(rows, text.rindex("微笑"), "微笑", "subjects.a.expression")

    def test_adjacent_tokens_with_proven_lexical_boundaries_are_both_owned(self):
        text = "女生在古城门口，微笑微笑"
        rows = _receipt(text)
        self.assert_owned(rows, text.index("微笑"), "微笑", "subjects.a.expression")
        self.assert_owned(rows, text.rindex("微笑"), "微笑", "subjects.a.expression")

    def test_noncontiguous_location_claim_requires_review_without_erasing_negative(self):
        # The old parser may propose concatenated location text after deleting
        # a negative predicate; that is not an exact original location span.
        text = "女生在不回头古城门口"
        plan = plan_intent(text, _include_choices=False)
        rows = plan["fact_receipt"]["spans"]
        self.assert_not_owned(rows, text.index("在"), "在", "scene")
        self.assert_not_owned(rows, text.index("古城门口"), "古城门口", "scene")
        self.assert_owned(rows, text.index("不回头"), "不回头", "negative")
        self.assertTrue(plan["questions"], rows)

    def test_conjunction_source_intervals_and_quoted_repeat(self):
        text = "一位女生在花房一边阅读书本一边微笑，海报写着“微笑”"
        rows = _receipt(text)
        self.assert_owned(rows,text.index("阅读书本"),"阅读书本","subjects.a.action")
        self.assert_owned(rows,text.index("微笑"),"微笑","subjects.a.expression")
        self.assert_not_owned(rows,text.rindex("微笑"),"微笑","subjects.a.expression")

    def test_modal_scope_span_stops_at_new_explicit_field(self):
        text = "一位35岁男士如果下雨就撑伞，晴天就把伞收起来，画幅：9:16"
        rows = _receipt(text)
        self.assert_owned(rows,text.index("一位35岁男士"),"一位35岁男士","subjects.a.appearance")
        condition = "如果下雨就撑伞，晴天就把伞收起来"
        checked = _at(rows,text.index(condition),text.index(condition)+len(condition))
        self.assertTrue(checked)
        self.assertTrue(all(r["state"]=="needs_review" and not r["paths"] for r in checked))
        self.assert_owned(rows,text.index("画幅"),"画幅：9:16","aspect_ratio")

    def test_numeric_goal_claims_use_real_source_after_conditional_and_quote(self):
        from ds.goal_claims import goal_claims, goal_pieces, figure_height_claims
        text = "一位女生在海边，海报写着“９：１６”，如果下雨就撑伞；画幅：９：１６，人物占画高百分之八十五"
        plan = plan_intent(text, _include_choices=False)
        scene = plan["candidates"][0]["scene"]
        scene["goal"] = text
        pieces = goal_pieces(scene)
        self.assertTrue(all(text[origin:origin+len(raw)] == raw for origin,raw in pieces))
        ratios = [claim for claim in goal_claims(scene) if claim.path == "aspect_ratio"]
        self.assertEqual(len(ratios), 1)
        self.assertEqual(ratios[0].value, "9:16")
        self.assertEqual(ratios[0].start, text.rindex("９：１６"))
        height = figure_height_claims(scene)
        self.assertEqual(len(height),1)
        self.assertAlmostEqual(height[0].height,.85)
        self.assertEqual(text[height[0].start:height[0].end],height[0].text)

    def test_removed_negation_does_not_shift_following_source_interval(self):
        text = "女生在便利店门口不撑透明伞回头"
        rows = _receipt(text)
        self.assert_owned(rows, text.index("不撑透明伞"), "不撑透明伞", "negative")
        self.assert_owned(rows, text.index("回头"), "回头", "subjects.a.head_pose")
        self.assert_not_owned(rows, text.index("不撑透明伞"), "不撑透明伞", "subjects.a.action")


if __name__ == "__main__":
    unittest.main()
