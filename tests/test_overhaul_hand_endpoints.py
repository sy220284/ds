"""Hand relation facts survive source parsing, actual scene binding and strict admission."""
import unittest
from copy import deepcopy
import json
from pathlib import Path

from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.semantic_facts import candidate_value_matches
from tools.quality_overhaul_baseline import observe_case
from tools.quality_semantic_gate import evaluate_case

CASES={r["id"]:r for r in json.loads((Path(__file__).resolve().parents[1]/"evaluation/overhaul/semantic-witnesses-dev.json").read_text())["cases"]}


class EndpointTests(unittest.TestCase):
    def test_explicit_side_target_and_role_match_delivered_field_in_both_orders(self):
        for key in ("S2-HAND-01","S2-HAND-03"):
            brief=CASES[key]["brief"]
            p=plan_intent(brief,_include_choices=False)
            rows=[r for r in p["semantic_facts"]["facts"] if r["axis"] in ("contact.support","hold")]
            self.assertEqual({(r["owner"],r["axis"],r["canonical"],r["relation"]["object_role"]) for r in rows},
                             {("a.right_hand","contact.support","wall","surface"),
                              ("a.left_hand","hold","umbrella_handle","object")})
            scene=create_portraits(brief)["options"][0]["scene"]
            field=scene["fields"]["subjects.a.hand_gesture"]
            for r in rows:
                self.assertEqual(brief[slice(*r["span"])],r["raw"])
                self.assertEqual(brief[slice(*r["relation"]["object_span"])],r["relation"]["object_raw"])
                self.assertTrue(candidate_value_matches(r,field))
                forged=deepcopy(r); forged["owner"]="a.left_hand" if r["owner"]=="a.right_hand" else "a.right_hand"
                self.assertFalse(candidate_value_matches(forged,field))
            obs=observe_case(CASES[key])
            score=evaluate_case(CASES[key],obs)
            self.assertEqual(score["counts"]["fail"],0)
            self.assertEqual(score["counts"]["unmeasured"],0)
            self.assertEqual(score["counts"]["pass"],score["denominator"])

    def test_conflicting_source_endpoint_assertions_are_not_scene_admitted(self):
        case=CASES["S2-HAND-02"]
        p=plan_intent(case["brief"],_include_choices=False)
        self.assertTrue(p["conflicts"])
        graph=p["semantic_facts"]
        self.assertFalse(any(r["axis"] in ("contact.support","hold") for r in graph["facts"]))
        rows=[r for r in graph["unprojected_facts"] if r["axis"] in ("contact.support","hold")]
        self.assertEqual({(r["owner"],r["axis"],r["canonical"]) for r in rows},
                         {("a.right_hand","contact.support","wall"),("a.right_hand","hold","umbrella_handle")})
        self.assertTrue(all(r["binding"]=="projection_unavailable" for r in rows))
        obs=observe_case(case)
        self.assertEqual(obs["strict_admission"],"blocked")
        self.assertEqual(evaluate_case(case,obs)["counts"],{"pass":5,"fail":0,"unmeasured":0})
        # A source-only observation must never satisfy a ready-case oracle.
        forged=deepcopy(case);forged["expected"]["strict_admission"]="ready"
        obs["strict_admission"]="ready"
        self.assertEqual(evaluate_case(forged,obs)["counts"]["fail"],2)

    def test_represented_or_conditional_hand_not_asserted(self):
        for brief in ("女生在展厅，海报写着‘右手用整个掌面撑墙’，左手握住伞柄。",
                      "女生在展厅，若下雨则右手撑墙，否则左手握住伞柄。"):
            graph=plan_intent(brief,_include_choices=False)["semantic_facts"]
            self.assertFalse(any(r["axis"]=="contact.support" and r["modality"]=="asserted"
                                 for k in ("facts","unprojected_facts") for r in graph[k]))

    def test_forged_contact_coverage_and_source_role_do_not_count(self):
        case=CASES["S2-HAND-01"]
        obs=observe_case(case)
        for proof in obs["covered"]:
            if proof.get("basis")=="actual_primary_contact_field":
                proof["field"]={**proof["field"],"value":"右手用整个掌面撑墙；右手握住伞柄"}
        self.assertEqual(evaluate_case(case,obs)["counts"]["unmeasured"],2)
        blocked=CASES["S2-HAND-02"]
        obs=observe_case(blocked)
        obs["source_assertions"][0]["object_role"]="depicted"
        self.assertEqual(evaluate_case(blocked,obs)["counts"]["fail"],1)

    def test_blocked_absence_requires_strict_rejection_and_exact_conflict_evidence(self):
        case = CASES["S2-HAND-02"]
        obs = observe_case(case)
        for key, value in (("plan_candidate_count", 1), ("create_error", None),
                           ("reported_conflicts", []), ("reported_questions", [{"text": "左手也拿着它"}])):
            forged = deepcopy(obs)
            forged[key] = value
            self.assertEqual(evaluate_case(case, forged)["counts"]["unmeasured"], 1)
        forged = deepcopy(obs)
        forged["source_assertions"][1]["owner"] = "a.left_hand"
        self.assertEqual(evaluate_case(case, forged)["counts"]["unmeasured"], 1)
        changed = deepcopy(case)
        changed["brief"] = case["brief"].replace("，同时保持。", "，左手也拿着它，同时保持。")
        self.assertEqual(evaluate_case(changed, observe_case(changed))["counts"]["unmeasured"], 1)
