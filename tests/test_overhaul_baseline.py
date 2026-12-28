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
        self.assertGreater(row["elapsed_ms"], 0)

if __name__ == "__main__":
    unittest.main()
