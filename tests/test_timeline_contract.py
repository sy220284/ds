"""Authoritative cross-shot continuity without inferring visual events."""
from pathlib import Path
import unittest


def scene(timeline=None, *, explicit=True):
    doc = {"schema_version": 1, "fields": {
        "subjects.a.appearance": {"value": "角色甲", "status": "specified"},
        "subjects.b.appearance": {"value": "角色乙", "status": "specified"},
    }}
    if explicit:
        doc["production"] = {"timeline": timeline, "other_owner": {"kept": True}}
    return doc


def shot(step, holder="a", *, transitions=None, prop=True, **custom):
    timeline = {"mode": "sequence", "step": step, **custom}
    if prop:
        timeline["props"] = {"letter": {"holder": holder, "state": "封好"}}
    if transitions is not None:
        timeline["transitions"] = transitions
    return scene(timeline)


def transfer(before="a", after="b", prop="letter"):
    return {"type": "transfer", "prop": prop, "from": before, "to": after}


class TimelineContractTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((Path(__file__).resolve().parents[1] / "ds" / "timeline_contract.py").is_file(),
                        "timeline contract is not implemented")
        from ds.timeline_contract import audit_timeline, describe_timeline, validate_timeline
        self.audit, self.describe, self.validate = audit_timeline, describe_timeline, validate_timeline

    def codes(self, report):
        return {issue["code"] for issue in report["issues"]}

    def test_exact_transfer_with_correct_prior_and_current_holder(self):
        before = shot(1, actors={"a": {"phase": "开始递出"}})
        after = shot(2, "b", transitions=[transfer()], actors={"b": {"phase": "接稳"}})
        out = self.audit([before, after])
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["summary"]["transfers"], 1)
        self.assertEqual(out["shots"][1]["transfers"], [transfer()])
        self.assertEqual(out["shots"][1]["clock"], {"step": 2})
        self.assertEqual(before["production"]["timeline"]["props"]["letter"]["holder"], "a")

    def test_holder_never_changes_in_sequence_without_explicit_transition(self):
        out = self.audit([shot(1), shot(2, "b")])
        self.assertFalse(out["ok"])
        self.assertIn("TIMELINE_PROP_TRANSFER_REQUIRED", self.codes(out))
        self.assertEqual(out["summary"]["transfers"], 0)

    def test_wrong_prior_and_wrong_destination_are_distinct(self):
        out = self.audit([shot(1), shot(2, "b", transitions=[transfer(None, "b")])])
        self.assertIn("TIMELINE_TRANSFER_FROM_MISMATCH", self.codes(out))
        bad = shot(2, "b", transitions=[transfer("a", None)])
        self.assertIn("TIMELINE_TRANSFER_TO_MISMATCH", {i["code"] for i in self.validate(bad)})
        self.assertFalse(self.audit([shot(1), bad])["ok"])

    def test_tracked_props_cannot_disappear_but_new_props_are_only_authored_state(self):
        out = self.audit([shot(1), shot(2, prop=False)])
        self.assertIn("TIMELINE_PROP_MISSING", self.codes(out))
        after = shot(2)
        after["production"]["timeline"]["props"]["box"] = {"holder": None}
        out = self.audit([shot(1), after])
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["shots"][1]["introduced_props"], ["box"])
        self.assertEqual(out["summary"]["transfers"], 0)

    def test_sequence_requires_clock_start_and_matches_axis(self):
        self.assertIn("TIMELINE_CLOCK_REQUIRED", {i["code"] for i in self.validate(scene({"mode": "sequence"}))})
        cases = (
            ([shot(2)], "TIMELINE_SEQUENCE_START"),
            ([shot(1), shot(1)], "TIMELINE_CLOCK_NOT_FORWARD"),
            ([shot(1), shot(3)], "TIMELINE_STEP_GAP"),
            ([shot(1), scene({"mode": "sequence", "instant": 1})], "TIMELINE_CLOCK_AXIS"),
        )
        for frames, code in cases:
            with self.subTest(code=code):
                self.assertIn(code, self.codes(self.audit(frames)))
        shots = [scene({"mode": "sequence", "instant": instant}) for instant in (0, 0.25, 2.8)]
        self.assertTrue(self.audit(shots)["ok"])

    def test_independent_attempts_and_undeclared_timeline_never_carry_state(self):
        one = scene({"props": {"letter": {"holder": "a"}}})
        two = scene({"mode": "independent", "step": 4, "props": {"letter": {"holder": "b"}}})
        out = self.audit([one, scene(explicit=False), two])
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["summary"]["independent"], 3)
        self.assertEqual(out["summary"]["transfers"], 0)
        after = shot(1, "b")
        out = self.audit([shot(1), two, after])
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["summary"]["runs"], 2)
        self.assertIn("TIMELINE_SEQUENCE_START", self.codes(self.audit([shot(1), two, shot(2, "b")])))

    def test_baseline_can_anchor_a_later_first_shot_but_cannot_force_an_independent(self):
        baseline = shot(4)
        out = self.audit([shot(5, "b", transitions=[transfer()])], baseline=baseline)
        self.assertTrue(out["ok"], out)
        self.assertTrue(out["shots"][0]["continued_from_baseline"])
        self.assertEqual(out["summary"]["transfers"], 1)
        independent = scene({"mode":"independent", "props":{"letter":{"holder":"b"}}})
        self.assertTrue(self.audit([independent], baseline=baseline)["ok"])

    def test_no_invented_transfer_and_explicit_empty_holders_supported(self):
        orphan = shot(1, "b", transitions=[transfer()])
        self.assertIn("TIMELINE_TRANSITION_WITHOUT_PRIOR", self.codes(self.audit([orphan])))
        malformed = scene({"transitions": [transfer()]})
        self.assertIn("TIMELINE_INDEPENDENT_TRANSITION", {i["code"] for i in self.validate(malformed)})
        after = shot(2, None, transitions=[transfer("a", None)])
        self.assertTrue(self.audit([shot(1), after])["ok"])
        before = shot(1, prop=False)
        self.assertIn("TIMELINE_TRANSFER_PROP_NOT_TRACKED",
                      self.codes(self.audit([before, shot(2, "b", transitions=[transfer()])])))

    def test_exact_known_subject_ids_and_strict_numbers(self):
        bad = shot(True, "someone", actors={"vanished": {"phase": "过去"}})
        found = {i["code"] for i in self.validate(bad)}
        self.assertTrue({"TIMELINE_CLOCK_INVALID", "TIMELINE_UNKNOWN_ACTOR"} <= found)
        for timeline in (None, [], {"mode": [], "step": 1}, {"mode": "sequence", "instant": float("inf")},
                         {"mode": "sequence", "step": 1, "instant": 0}, {"actors": ["a"]},
                         {"props": {"letter": {"holder": False}}}):
            with self.subTest(timeline=timeline):
                self.assertTrue(self.validate(scene(timeline)))
        self.assertEqual(self.validate(scene(explicit=False)), [])

    def test_prompt_projection_uses_declared_cast_and_blocking_labels(self):
        raw = shot(2, "b", transitions=[transfer()], actors={"b": {"phase": "接稳"}})
        raw["production"]["blocking"] = {"objects": {"letter": {"kind": "prop", "label": "黄铜渡船牌"}}}
        raw["production"]["cast"] = {"a": {"label": "递牌人"}, "b": {"label": "接牌人"}}
        text = "；".join(self.describe(raw))
        for term in ("黄铜渡船牌", "递牌人", "接牌人", "接稳"):
            self.assertIn(term, text)
        self.assertNotIn("letter", text)
        self.assertNotIn("主体 a", text)
        self.assertNotIn("主体 b", text)
        out = self.audit([shot(1), raw])
        self.assertEqual(out["shots"][1]["transfers"], [transfer()])

    def test_description_uses_only_authored_state_and_labels(self):
        raw = shot(1, time="傍晚", lighting="户外柔光", actors={"b": {"phase": "还没接到"}})
        text = "；".join(self.describe(raw))
        for term in ("傍晚", "户外柔光", "letter", "封好", "还没接到"):
            self.assertIn(term, text)
        self.assertNotIn("转给", text)
        self.assertEqual(self.describe(scene(explicit=False)), [])


if __name__ == "__main__":
    unittest.main()
