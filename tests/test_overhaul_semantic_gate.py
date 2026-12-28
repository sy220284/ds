"""Independent acceptance oracle: missing evidence cannot become success."""
import json
import unittest
from copy import deepcopy
from pathlib import Path

from tools.quality_semantic_gate import evaluate_case, evaluate_manifest, gate_exit_code


def expected_case():
    return {
        "id": "paint-depiction",
        "stage": "S1",
        "brief": "女生看着画中男子",
        "expected": {
            "live_subject_count": 1,
            "strict_admission": "ready",
            "required": [
                {"owner": "a", "predicate": "identity.gender", "value": "female",
                 "polarity": "affirmed", "raw": "女生", "span": [0, 2]},
                {"owner": "a", "predicate": "gaze.target", "value": "depicted_man",
                 "object_role": "depicted", "polarity": "affirmed",
                 "raw": "看着画中男子", "span": [2, 8]},
            ],
            "forbidden": [
                {"owner": "a", "predicate": "identity.gender", "value": "male"}
            ],
        },
    }


def proven_observed():
    return {
        "id": "paint-depiction",
        "brief": "女生看着画中男子",
        "live_subject_count": 1,
        "strict_admission": "ready",
        "facts": [
            {"owner": "a", "predicate": "identity.gender", "value": "female",
             "polarity": "affirmed", "modality": "asserted", "source_kind": "author",
             "raw": "女生", "span": [0, 2]},
            {"owner": "a", "predicate": "gaze.target", "value": "depicted_man",
             "object_role": "depicted", "polarity": "affirmed", "modality": "asserted",
             "source_kind": "author", "raw": "看着画中男子", "span": [2, 8]},
        ],
        "covered": [{"owner":"a","predicate":"identity.gender","complete":True,
                     "basis":"actual_exclusive_field","path":"subjects.a.appearance",
                     "field":{"value":"女生","status":"specified","source":"intent:literal"},
                     "value":"female","evidence":[{"raw":"女生","span":[0,2]}]}],
    }


class OverhaulSemanticGateTests(unittest.TestCase):
    def result(self, observed):
        return evaluate_case(expected_case(), observed)

    def test_only_all_fixed_assertions_can_pass(self):
        result = self.result(proven_observed())
        self.assertEqual(result["counts"], {"pass": 5, "fail": 0, "unmeasured": 0})
        self.assertEqual(gate_exit_code([result]), 0)

    def test_missing_positive_cannot_reduce_denominator(self):
        obs = proven_observed()
        obs["facts"].pop()
        result = self.result(obs)
        self.assertEqual(result["counts"], {"pass": 4, "fail": 1, "unmeasured": 0})
        self.assertNotEqual(gate_exit_code([result]), 0)

    def test_absence_without_explicit_coverage_is_unmeasured(self):
        obs = proven_observed()
        obs["covered"] = []
        result = self.result(obs)
        self.assertEqual(result["counts"], {"pass": 4, "fail": 0, "unmeasured": 1})
        self.assertNotEqual(gate_exit_code([result]), 0)

    def test_forbidden_assertion_fails_even_if_coverage_missing(self):
        obs = proven_observed()
        obs["covered"] = []
        obs["facts"].append({**obs["facts"][0], "value": "male"})
        result = self.result(obs)
        self.assertEqual(result["counts"], {"pass": 4, "fail": 1, "unmeasured": 0})
        self.assertNotEqual(gate_exit_code([result]), 0)

    def test_malformed_assertion_cannot_warrant_forbidden_absence(self):
        obs = proven_observed()
        obs["facts"].append({"owner": "a", "predicate": "identity.gender", "value": "male"})
        result = self.result(obs)
        self.assertEqual(result["counts"]["unmeasured"], 1)
        self.assertNotEqual(gate_exit_code([result]), 0)

    def test_gate_cannot_trust_fabricated_summary_without_checks(self):
        result = {"denominator": 5, "counts": {"pass": 5, "fail": 0, "unmeasured": 0}}
        self.assertNotEqual(gate_exit_code([result]), 0)

    def test_negated_or_conditional_forbidden_value_is_not_affirmed(self):
        obs = proven_observed()
        obs["facts"] += [
            {**obs["facts"][0], "value": "male", "polarity": "negative"},
            {**obs["facts"][0], "value": "male", "modality": "conditional"},
        ]
        self.assertEqual(self.result(obs)["counts"], {"pass": 5, "fail": 0, "unmeasured": 0})

    def test_wrong_span_or_non_author_evidence_fails(self):
        for change in ({"span": [1, 3]}, {"raw": "女"}, {"source_kind": "default"},
                       {"object_role": "live"}, {"modality": "conditional"}):
            with self.subTest(change=change):
                obs = proven_observed()
                obs["facts"][1].update(change)
                self.assertEqual(self.result(obs)["counts"]["fail"], 1)

    def test_valid_case_rejection_is_failure(self):
        obs = proven_observed()
        obs["strict_admission"] = "blocked"
        self.assertEqual(self.result(obs)["counts"]["fail"], 1)

    def test_invalid_case_requires_not_ready_but_retains_author_facts(self):
        exp = expected_case()
        exp["expected"]["strict_admission"] = "not_ready"
        obs = proven_observed()
        obs["strict_admission"] = "blocked"
        self.assertEqual(gate_exit_code([evaluate_case(exp, obs)]), 0)
        obs["strict_admission"] = "ready"
        self.assertNotEqual(gate_exit_code([evaluate_case(exp, obs)]), 0)
        obs["strict_admission"] = "blocked"
        obs["facts"] = []
        self.assertNotEqual(gate_exit_code([evaluate_case(exp, obs)]), 0)

    def test_missing_observation_retains_denominator(self):
        result = self.result(None)
        self.assertEqual(result["counts"], {"pass": 0, "fail": 2, "unmeasured": 3})
        self.assertNotEqual(gate_exit_code([result]), 0)

    def test_duplicate_or_missing_case_ids_cannot_silently_shrink_corpus(self):
        manifest = {"cases": [expected_case()]}
        obs = proven_observed()
        res = evaluate_manifest(manifest, [])
        self.assertEqual(res["denominator"], 5)
        self.assertNotEqual(res["exit_code"], 0)
        with self.assertRaises(ValueError):
            evaluate_manifest(manifest, [obs, deepcopy(obs)])
        with self.assertRaises(ValueError):
            evaluate_manifest(manifest, [{**obs, "id": "extra"}])

    def test_witness_author_source_drift_is_rejected(self):
        obs = proven_observed()
        obs["brief"] = "男生看着画中女子"
        self.assertNotEqual(gate_exit_code([self.result(obs)]), 0)

    def test_empty_gate_is_not_success(self):
        self.assertNotEqual(gate_exit_code([]), 0)
        with self.assertRaises(ValueError):
            evaluate_manifest({"cases": []}, [])

    def test_real_frozen_manifest_denominator(self):
        path = Path(__file__).resolve().parents[1] / "evaluation" / "overhaul" / "semantic-witnesses-dev.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        result = evaluate_manifest(manifest, [])
        self.assertEqual((result["case_count"], result["denominator"]), (16, 88))
        self.assertEqual(result["counts"]["pass"], 0)
        self.assertNotEqual(result["exit_code"], 0)


if __name__ == "__main__":
    unittest.main()
