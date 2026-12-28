"""Current parser baseline must measure real evidence without inventing completeness."""
import json
import unittest
from pathlib import Path

from ds.intent_planner import plan_intent
from tools.quality_overhaul_baseline import legacy_observation, observe_case, performance_case
from tools.quality_semantic_gate import evaluate_case


class OverhaulBaselineTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "evaluation/overhaul/semantic-witnesses-dev.json"
        self.cases = {row["id"]: row for row in json.loads(path.read_text())["cases"]}

    def test_actual_camera_evidence_is_measured_without_axis_completeness(self):
        case = self.cases["S1-CAMERA-02"]
        plan = plan_intent({"text": case["brief"]}, _include_choices=False)
        obs = legacy_observation(case, plan, strict_admission="ready")
        self.assertEqual(obs["covered"], [])
        result = evaluate_case(case, obs)
        self.assertEqual(result["counts"], {"pass": 5, "fail": 0, "unmeasured": 2})

    def test_actual_create_admission_is_not_inferred_from_field_presence(self):
        row = observe_case(self.cases["S1-CONDITION-01"])
        self.assertIn(row["strict_admission"], ("confirmation", "blocked"))
        self.assertEqual(row["covered"], [])

    def test_partial_fact_view_never_warrants_forbidden_absence(self):
        case = self.cases["S1-GALLERY-01"]
        row = legacy_observation(case, {
            "constraints": {"subject_count": 1},
            "semantic_facts": {"schema_version": "ds-semantic-facts-v1",
                               "complete": False, "facts": []},
        }, strict_admission="blocked")
        result = evaluate_case(case, row)
        self.assertEqual(row["covered"], [])
        self.assertEqual(result["counts"], {"pass": 1, "fail": 3, "unmeasured": 2})

    def test_unresolved_roster_is_not_a_proven_zero_person_scene(self):
        brief = "照片里从左到右两位女性"
        plan = plan_intent(brief, _include_choices=False)
        row = legacy_observation({"id": "unknown", "brief": brief}, plan,
                                 strict_admission="confirmation")
        self.assertIsNone(row["live_subject_count"])

    def test_performance_record_has_real_candidates_and_calls(self):
        row = performance_case("女生在花园", count=1)
        self.assertEqual(row["candidate_count"], 1)
        self.assertGreater(row["serialized_bytes"], 0)
        self.assertGreater(row["call_counts"]["classify_scene"], 0)
        self.assertGreater(row["call_counts"]["project_frame"], 0)
        self.assertGreater(row["call_counts"]["_derive_clause_sources"], 0)
        self.assertGreater(row["call_counts"]["_clause_sources"], row["call_counts"]["_derive_clause_sources"])
        self.assertGreater(row["elapsed_ms"], 0)

if __name__ == "__main__":
    unittest.main()

class ActualExclusiveCoverageTests(unittest.TestCase):
    def test_verified_ready_camera_and_scale_can_prove_forbidden_alternative_absent(self):
        from tools.quality_overhaul_baseline import observe_case
        from tools.quality_semantic_gate import evaluate_case
        manifest=json.loads((Path(__file__).resolve().parents[1]/"evaluation/overhaul/semantic-witnesses-dev.json").read_text())
        cases={r["id"]:r for r in manifest["cases"]}
        for case_id in ("S1-CAMERA-01","S1-CAMERA-02","S1-RATIO-01","S1-RATIO-02"):
            with self.subTest(case=case_id):
                case=cases[case_id]
                row=observe_case(case)
                result=evaluate_case(case,row)
                self.assertEqual(result["counts"],{"pass":result["denominator"],"fail":0,"unmeasured":0})
                for proof in row["covered"]:
                    self.assertTrue(proof["evidence"])
                    self.assertIn(proof["basis"],("actual_exclusive_field","actual_full_figure_layout"))
        # A source-only pending branch is not an exclusive actual field.
        row=observe_case(cases["S1-CONDITION-01"])
        self.assertFalse(any(r["predicate"] in ("hand.hold","hands.state") for r in row["covered"]))

    def test_forged_complete_flag_without_actual_proof_does_not_pass(self):
        from tools.quality_semantic_gate import evaluate_case
        manifest=json.loads((Path(__file__).resolve().parents[1]/"evaluation/overhaul/semantic-witnesses-dev.json").read_text())
        case=next(r for r in manifest["cases"] if r["id"]=="S1-CAMERA-01")
        row=observe_case(case)
        for proof in row["covered"]:
            proof.pop("evidence",None)
        self.assertEqual(evaluate_case(case,row)["counts"]["unmeasured"],2)

    def test_forged_delivery_value_cannot_warrant_coverage(self):
        from tools.quality_semantic_gate import evaluate_case
        manifest=json.loads((Path(__file__).resolve().parents[1]/"evaluation/overhaul/semantic-witnesses-dev.json").read_text())
        case=next(r for r in manifest["cases"] if r["id"]=="S1-CAMERA-01")
        row=observe_case(case)
        for proof in row["covered"]:
            if proof["predicate"] in ("camera.height","camera.pitch"):
                proof["field"]={**proof["field"],"value":"眼高机位，仰拍"}
        self.assertEqual(evaluate_case(case,row)["counts"]["unmeasured"],2)
