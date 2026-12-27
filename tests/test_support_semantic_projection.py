from copy import deepcopy
import unittest

from ds.intent_planner import plan_intent
from ds.semantic_facts import candidate_value_matches, supports_fact
from tools.quality_semantic_facts import evaluate_plan
from tests.test_quality_semantic_facts import claim, sample, get


class SupportSemanticProjection(unittest.TestCase):
    def test_ground_and_limb_contact_use_distinct_exact_canonical_facts(self):
        brief = "女生在公园，左脚着地，右脚搭在左脚脚踝上。"
        plan = plan_intent(brief, _include_choices=False)
        facts = [f for f in plan["semantic_facts"]["facts"] if f["axis"] == "body_support"]
        self.assertEqual([(f["raw"], f["canonical"], f["owner"]) for f in facts],
                         [("左脚着地", {"foot": "left", "surface": "ground"}, "a"),
                          ("右脚搭在左脚脚踝上", {"foot": "right", "surface": "left_ankle"}, "a")])
        for f in facts:
            self.assertEqual(brief[slice(*f["span"])], f["raw"])
            self.assertEqual(f["path"], "subjects.a.footwork")
            self.assertTrue(supports_fact(f["owner"], f["axis"], f["canonical"], f["polarity"], f["modality"]))

    def test_surface_and_limb_side_not_invented_or_conflated(self):
        for raw, canonical in (
            ("双脚踏实地板", {"foot": "both", "surface": "floor"}),
            ("右脚稳稳踩在台阶上", {"foot": "right", "surface": "step"}),
            ("左脚靠在右脚踝上", {"foot": "left", "surface": "right_ankle"}),
            ("前脚刚落地", {"foot": "front", "surface": "ground"}),
        ):
            with self.subTest(raw=raw):
                p = plan_intent("女生在公园，" + raw, _include_choices=False)
                rows = [f for f in p["semantic_facts"]["facts"] if f["axis"] == "body_support"]
                self.assertEqual([f["canonical"] for f in rows], [canonical])

    def test_hand_knee_support_is_not_a_prop_or_unknown_side_inference(self):
        p = plan_intent("女生在公园，左手撑着左膝，右手放在膝上", _include_choices=False)
        rows = [f for f in p["semantic_facts"]["facts"] if f["axis"] == "hand_gesture"]
        self.assertEqual([f["canonical"] for f in rows],
                         [{"hand": "left", "object": "left_knee", "contact": "support"},
                          {"hand": "right", "object": "knee"}])
        self.assertTrue(all(supports_fact(f["owner"], f["axis"], f["canonical"], f["polarity"], f["modality"])
                            for f in rows))
        self.assertFalse(any(f["axis"] == "scene" and "膝" in str(f["canonical"]) for f in p["semantic_facts"]["facts"]))

    def test_support_witness_cannot_reuse_tampered_candidate_or_quote(self):
        brief = "女生在公园，左脚着地。"
        p = plan_intent(brief, _include_choices=False)
        fact = claim(brief, "左脚着地", axis="body_support")
        fact["canonical"] = {"foot": "left", "surface": "ground"}
        case = sample(brief, [fact])
        self.assertEqual(get(evaluate_plan(case, p), "semantic_fact")[0]["status"], "pass")
        wrong = deepcopy(p)
        wrong["candidates"][0]["scene"]["fields"]["subjects.a.footwork"]["value"] = "右脚着地"
        self.assertEqual(get(evaluate_plan(case, wrong), "semantic_fact")[0]["status"], "fail")
        for suffix in ("海报写着‘左脚着地’", "左脚不要着地", "左脚可能着地", "右脚搭在右脚踝上"):
            rows = plan_intent("女生在公园，" + suffix, _include_choices=False)["semantic_facts"]["facts"]
            self.assertFalse(any(f["axis"] == "body_support" for f in rows))
        self.assertFalse(candidate_value_matches(dict(fact, path="subjects.a.footwork"),
                                                {"value": "左脚在台阶上"}))
