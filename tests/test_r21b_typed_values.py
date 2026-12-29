"""Numeric controls retain their unit, source scope, and exact typed value."""
import unittest
from copy import deepcopy
from fractions import Fraction

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.goal_claims import figure_height_claims, goal_claims
from ds.goal_semantics import goal_literal_issues
from ds.intent_planner import plan_intent
from ds.workflow import revise_scene, WorkflowError


class TypedValueTests(unittest.TestCase):
    def test_equivalent_full_figure_heights_remain_exact_and_keep_source_spans(self):
        for number in ("百分之八十五", "８５％", "８成５", "八成五", "85%", "8.5成"):
            with self.subTest(number=number):
                phrase = "人物占画高" + number
                text = "女生在公园，全身，" + phrase
                claims = figure_height_claims({"goal": text})
                self.assertEqual(len(claims), 1)
                claim = claims[0]
                self.assertEqual(claim.height, .85)
                self.assertEqual(text[claim.start:claim.end], phrase)
                report = create_portraits(text)
                self.assertEqual(report["delivery_status"], "ready")
                scene = report["options"][0]["scene"]
                self.assertEqual(scene["goal"], text)
                self.assertAlmostEqual(scene["fields"]["layout"]["value"]["anchors"][0]["box"][3], .85)
                self.assertTrue(compile_scene(scene, delivery=True)["ok"])

    def test_explicit_ratio_variants_reach_geometry_and_strict_compile(self):
        for clause, expected in (
            ("画幅３：４", "3:4"), ("画幅九比十六", "9:16"),
            ("画幅：九比十六", "9:16"), ("画幅0.9:1.6", "9:16"),
            ("画幅：0.9:1.6", "9:16"), ("画幅：３：４", "3:4"),
        ):
            with self.subTest(clause=clause):
                text = "女生在公园，全身，" + clause
                report = create_portraits(text)
                self.assertEqual(report["delivery_status"], "ready")
                scene = report["options"][0]["scene"]
                self.assertEqual(scene["goal"], text)
                self.assertEqual(scene["fields"]["aspect_ratio"]["value"], expected)
                claims = [c for c in goal_claims(scene) if c.path == "aspect_ratio"]
                self.assertEqual(len(claims), 1)
                self.assertEqual(claims[0].value, expected)
                self.assertEqual(text[claims[0].start:claims[0].end], claims[0].token)
                self.assertTrue(compile_scene(scene, delivery=True)["ok"])

    def test_negated_height_is_not_an_absent_person_or_positive_scale(self):
        for number in ("85%", "百分之八十五"):
            with self.subTest(number=number):
                text = "女生在公园，全身，不要人物占画高" + number
                claims = figure_height_claims({"goal": text})
                self.assertEqual(len(claims), 1)
                self.assertIsNone(claims[0].height)
                self.assertEqual(claims[0].excluded_height, .85)
                plan = plan_intent(text, _include_choices=False)
                self.assertEqual(plan["constraints"]["subject_count"], 1)
                report = create_portraits(text)
                self.assertEqual(report["delivery_status"], "ready")
                scene = report["options"][0]["scene"]
                self.assertIsNone(report["policy"]["exact_scale"])
                self.assertGreater(abs(scene["fields"]["layout"]["value"]["anchors"][0]["box"][3] - .85), .0050001)
                self.assertTrue(compile_scene(scene, delivery=True)["ok"])

    def test_quoted_numbers_and_other_numeric_domains_never_bind_figure_height(self):
        text = "女生在公园，画幅３：４；50mm镜头；旧牌写着“人物占画高８成５”"
        plan = plan_intent(text, _include_choices=False)
        scene = plan["candidates"][0]["scene"]
        self.assertEqual(scene["fields"]["aspect_ratio"]["value"], "3:4")
        self.assertEqual(scene["fields"]["camera.lens_mm"]["value"], 50)
        self.assertFalse(figure_height_claims(scene))
        edited = revise_scene(scene, {"aspect_ratio": "9:16"})
        self.assertIn("旧牌写着“人物占画高８成５”", edited["goal"])
        self.assertIn("50mm镜头", edited["goal"])
        self.assertIn("9:16", edited["goal"])

    def test_scale_constraints_preserve_intent_without_assigning_author_point(self):
        for expression, op, lo, hi in (
            ("80%-85%", "interval", Fraction(4,5), Fraction(17,20)),
            ("八到九成", "interval", Fraction(4,5), Fraction(9,10)),
            ("至少八成", "gte", Fraction(4,5), None),
            ("不超过80%", "lte", None, Fraction(4,5)),
            ("约85%", "approx", Fraction(17,20), Fraction(17,20)),
            ("八成五左右", "approx", Fraction(17,20), Fraction(17,20)),
        ):
            with self.subTest(expression=expression):
                text = "女生在公园，全身，人物占画高" + expression
                claims = figure_height_claims({"goal": text})
                self.assertEqual(len(claims), 1)
                claim = claims[0]
                self.assertEqual(claim.text, "人物占画高" + expression)
                self.assertIsNone(claim.height)
                self.assertIsNone(claim.excluded_height)
                self.assertEqual(claim.constraint.operator, op)
                self.assertEqual((claim.constraint.lower, claim.constraint.upper), (lo,hi))
                if op in ("interval","gte","lte"):
                    report=create_portraits(text)
                    self.assertEqual(report["delivery_status"],"ready")
                    self.assertIsNone(report["policy"]["exact_scale"])
                    scene=report["options"][0]["scene"]
                    h=scene["fields"]["layout"]["value"]["anchors"][0]["box"][3]
                    self.assertTrue(lo is None or h>=float(lo)-1e-9)
                    self.assertTrue(hi is None or h<=float(hi)+1e-9)
                    self.assertTrue(compile_scene(scene,delivery=True)["ok"])
                else:
                    report=create_portraits(text,count=1)
                    self.assertEqual(report["delivery_status"],"ready")
                    self.assertIsNone(report["policy"]["exact_scale"])
                    self.assertEqual(report["policy"]["height_domain_scope"],"nominal_design_point_not_author_interval")
                    scene=report["options"][0]["scene"]
                    anchor=scene["fields"]["layout"]["value"]["anchors"][0]
                    self.assertAlmostEqual(anchor["box"][3],float(lo))
                    from ds.planned_visual_geometry import author_height_bounds
                    self.assertIsNone(author_height_bounds(scene,anchor))
                    self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_fractional_height_projects_without_rounding_to_another_value(self):
        text = "女生在公园，全身，人物占画高三分之二"
        scene = create_portraits(text)["options"][0]["scene"]
        claim = figure_height_claims(scene)[0]
        self.assertEqual(claim.constraint.lower, Fraction(2,3))
        self.assertAlmostEqual(scene["fields"]["layout"]["value"]["anchors"][0]["box"][3], 2/3)
        self.assertTrue(compile_scene(scene, delivery=True)["ok"])

    def test_supplied_candidate_slice_cannot_authorize_a_quoted_numeric_claim(self):
        phrase = "人物占画高８５％"
        goal = f"女生在海边，旧牌写着“{phrase}”"
        self.assertFalse(figure_height_claims({"goal": goal}, pieces=[(goal.index(phrase), phrase)]))
        self.assertFalse(figure_height_claims({"goal": goal}, pieces=[(0, phrase)]))
        scene = create_portraits("女生在公园，全身，画幅３：４")["options"][0]["scene"]
        ratio_phrase = "画幅３：４"
        scene["goal"] = f"女生在公园，旧牌写着“{ratio_phrase}”"
        self.assertFalse(goal_claims(scene, pieces=[(scene["goal"].index(ratio_phrase), ratio_phrase)]))
        self.assertFalse(goal_claims(scene, pieces=[(0, ratio_phrase)]))

    def test_nominal_height_replay_requires_actual_nominal_and_rejects_unresolved(self):
        scene = create_portraits("女生在公园，全身，人物占画高85%")["options"][0]["scene"]
        for phrase in ("人物约占画高85%", "人物占画高90%-80%"):
            with self.subTest(phrase=phrase):
                revised = deepcopy(scene)
                revised["goal"] = "女生在公园，全身，" + phrase
                claim = figure_height_claims(revised)[0]
                self.assertIsNone(claim.height)
                self.assertIsNone(claim.excluded_height)
                if claim.constraint.operator=="approx":
                    self.assertTrue(compile_scene(revised,delivery=True)["ok"])
                    revised["fields"]["layout"]["value"]["anchors"][0]["box"][3]=.76
                    self.assertFalse(compile_scene(revised,delivery=True)["ok"])
                    self.assertIn("GOAL_LITERAL_CONFLICT",{i["code"] for i in goal_literal_issues(revised)})
                else:
                    self.assertFalse(compile_scene(revised, delivery=True)["ok"])
                    self.assertIn("GOAL_LITERAL_SCALE_CHOICE_REQUIRED",
                                  {i["code"] for i in goal_literal_issues(revised)})
        excluded=deepcopy(scene)
        excluded["goal"]="女生在公园，全身，不要人物占画高80%-85%"
        self.assertFalse(compile_scene(excluded,delivery=True)["ok"])
        self.assertIn("GOAL_LITERAL_CONFLICT",{i["code"] for i in goal_literal_issues(excluded)})


    def test_decimal_ratio_requires_explicit_aspect_grammar_and_invalid_ratio_fails(self):
        for phrase in ("0.9:1.6", "画幅0:4", "画幅99999:1"):
            with self.subTest(phrase=phrase):
                self.assertFalse(plan_intent("女生在公园，全身，" + phrase, _include_choices=False)["candidates"])
        plan = plan_intent("女生在公园，衣服图案九比十六", _include_choices=False)
        self.assertIsNone(plan["candidates"][0]["scene"]["fields"]["aspect_ratio"]["value"])

    def test_exact_ratio_remains_locked_against_different_candidates(self):
        scene = create_portraits("女生在公园，全身，画幅３：４")["options"][0]["scene"]
        changed = deepcopy(scene)
        changed["fields"]["aspect_ratio"]["value"] = "9:16"
        self.assertTrue(any(i["code"] == "GOAL_LITERAL_CONFLICT" and i.get("related_path") == "aspect_ratio"
                            for i in goal_literal_issues(changed)))
