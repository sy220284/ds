"""Conditions are source-grounded alternatives, not simultaneous facts."""
import unittest
from copy import deepcopy

from ds.intent_planner import plan_intent, apply_plan, PlanError
from ds.create import create_portraits


class ConditionalGraphTests(unittest.TestCase):
    def test_conditional_arms_preserve_source_and_do_not_become_current_fields(self):
        for brief in ("女生在海边，若下雨则撑伞，否则空手。",
                      "女生在海边，如果下雨就撑伞，否则双手空着。",
                      "女生在海边，如果下雨，就撑伞，否则空手。"):
            with self.subTest(brief=brief):
                plan=plan_intent(brief,_include_choices=False)
                graph=plan["semantic_facts"]
                rows=[r for r in graph["unprojected_facts"] if r["modality"]=="conditional"]
                self.assertEqual([(r["canonical"],r["relation"]["branch"]) for r in rows],
                                 [("umbrella","then"),("empty","else")])
                for r in rows:
                    self.assertEqual(r["owner"],"a")
                    self.assertEqual(r["binding"],"condition_pending")
                    self.assertEqual(brief[slice(*r["span"])],r["raw"])
                    rel=r["relation"]
                    self.assertEqual(brief[slice(*rel["condition_span"])],"下雨")
                    self.assertEqual(rel["condition_raw"],"下雨")
                self.assertFalse(any(r["axis"] in ("hand.hold","hands.state") for r in graph["facts"]))
                self.assertEqual(create_portraits(brief)["delivery_status"],"needs_confirmation")

    def test_no_condition_in_quoted_or_unbound_subject_material(self):
        for brief in ("女生在海边，标牌写着‘若下雨则撑伞，否则空手’。",
                      "两位女生在海边，若下雨则撑伞，否则空手。",
                      "女生在海边，若下雨则撑伞，否则空手？"):
            with self.subTest(brief=brief):
                g=plan_intent(brief,_include_choices=False)["semantic_facts"]
                self.assertFalse(any(r["modality"]=="conditional" for r in g["unprojected_facts"]))

    def test_source_graph_can_use_shared_wardrobe_and_pose_domains(self):
        brief="女生在街边，若下雨则穿墨绿色大衣，否则穿红裙。"
        g=plan_intent(brief,_include_choices=False)["semantic_facts"]
        rows=[r for r in g["unprojected_facts"] if r["modality"]=="conditional"]
        self.assertEqual({(r["axis"],r["canonical"],r["relation"]["branch"]) for r in rows},
                         {("wardrobe.color","dark_green","then"),("wardrobe.garment","coat","then"),
                          ("wardrobe.color","red","else"),("wardrobe.garment","skirt","else")})

    def test_replay_rejects_forged_condition_relation(self):
        brief="女生在海边，若下雨则撑伞，否则空手。"
        p=plan_intent(brief,_include_choices=False)
        tampered=deepcopy(p)
        rows=tampered["semantic_facts"]["unprojected_facts"]
        next(r for r in rows if r["modality"]=="conditional")["relation"]["branch"]="else"
        with self.assertRaises(PlanError):
            apply_plan(tampered,"literal")
