"""Source-bound entity facts must come from the admitted actor decision."""
from copy import deepcopy
import unittest

from ds.intent_planner import plan_intent, apply_plan, PlanError
from ds.semantic_facts import candidate_value_matches
from tools.quality_overhaul_baseline import observe_case


def facts(text):
    return plan_intent(text, _include_choices=False)["semantic_facts"]["facts"]


class TypedEntityTests(unittest.TestCase):
    def test_live_gender_and_depicted_gaze_are_separate_source_atoms(self):
        text = "展厅中唯一的真人是一位女生，她望向画中男子。"
        rows = facts(text)
        identity = [r for r in rows if r["axis"] == "identity.gender"]
        self.assertEqual([(r["owner"], r["canonical"], r["raw"]) for r in identity],
                         [("a", "female", "女生")])
        gaze = [r for r in rows if r["axis"] == "gaze.target"]
        self.assertEqual([(r["owner"], r["canonical"], r["raw"]) for r in gaze],
                         [("a", "depicted_man", "望向画中男子")])
        self.assertEqual(gaze[0]["relation"]["object_role"], "depicted")
        target = gaze[0]["relation"]["object_span"]
        self.assertEqual(text[slice(*target)], "画中男子")
        for row in identity + gaze:
            self.assertEqual(text[slice(*row["span"])], row["raw"])

    def test_direct_and_inline_targets_keep_same_canonical_relation(self):
        for text in ("一位女生站在画廊，看着一幅画里的男人",
                     "一位女生站在画廊看着画中的男人"):
            with self.subTest(text=text):
                row = next(r for r in facts(text) if r["axis"] == "gaze.target")
                self.assertEqual(row["canonical"], "depicted_man")
                self.assertEqual(row["relation"]["object_role"], "depicted")

    def test_default_or_quoted_identity_is_not_authored(self):
        for text in ("一位人物在车站", "人物在车站，海报写着“女性”"):
            with self.subTest(text=text):
                self.assertFalse(any(r["axis"] == "identity.gender" for r in facts(text)))

    def test_unbound_or_ambiguous_target_is_not_asserted(self):
        for text in ("女生在展厅，他望向画中男子",
                     "女生在展厅，她望向画中男子回头",
                     "女生在展厅，画中男子看着一位女士",
                     "两个女生在展厅，她望向画中男子"):
            with self.subTest(text=text):
                self.assertFalse(any(r["axis"] == "gaze.target" for r in facts(text)))

    def test_label_with_exact_identity_is_an_author_fact(self):
        rows = facts("人物：一位35岁男性；场景：展厅")
        self.assertEqual([(r["canonical"], r["raw"]) for r in rows if r["axis"] == "identity.gender"],
                         [("male", "男性")])

    def test_replay_rejects_tampered_relation(self):
        p = plan_intent("女生在展厅，望向画中男子", _include_choices=False)
        changed = deepcopy(p)
        row = next(r for r in changed["semantic_facts"]["facts"] if r["axis"] == "gaze.target")
        row["relation"]["object_role"] = "physical"
        with self.assertRaises(PlanError):
            apply_plan(changed, "literal")

    def test_candidate_check_rejects_wrong_field_and_relation_span(self):
        p = plan_intent("女生在展厅，望向画中男子", _include_choices=False)
        field = p["candidates"][0]["scene"]["fields"]["subjects.a.gaze"]
        row = next(r for r in p["semantic_facts"]["facts"] if r["axis"] == "gaze.target")
        self.assertTrue(candidate_value_matches(row, field))
        self.assertFalse(candidate_value_matches(row, {**field, "value": "直视镜头"}))
        for key, value in (("object_role", "physical"), ("object_span", [0,2]),
                           ("object_raw", "画中女子")):
            with self.subTest(key=key):
                altered = deepcopy(row)
                altered["relation"][key] = value
                self.assertFalse(candidate_value_matches(altered, field))

    def test_actual_gate_observes_relation_without_invented_completeness(self):
        brief = "展厅中唯一的真人是一位女生，她望向画中男子。"
        row = observe_case({"id": "typed-entity", "brief": brief})
        self.assertTrue(any(f["predicate"] == "gaze.target" and f["object_role"] == "depicted"
                            for f in row["facts"]))
        # The newer delivery probe can prove one exclusive identity field.
        # It still cannot declare an unmeasured gaze or relation complete.
        self.assertEqual([(r["owner"],r["predicate"],r["value"]) for r in row["covered"]],
                         [("a","identity.gender","female")])
        proof=row["covered"][0]
        self.assertEqual(proof["basis"],"actual_exclusive_field")
        self.assertEqual(brief[slice(*proof["evidence"][0]["span"])],"女生")
