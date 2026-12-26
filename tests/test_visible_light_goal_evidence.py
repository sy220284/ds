"""Bounded accepted lighting prose: visible witness, not physical light proof."""
import unittest

from ds.frame_review import frame_review_plan, review_frame
from test_audit_frame_evidence import accepted, create, observations


TORII = "女生在朱红色鸟居长廊中漫步，斜射阳光穿过立柱，竖幅4:5"
MONO = "混凝土建筑楼梯平台，女生走过平台，斜射阳光，远景，横幅16:9"


def lighting_rows(plan):
    return [r for r in plan["requirements"] if r["kind"] == "accepted_goal_visual"
            and r["expected"].get("declared", "").startswith("斜射阳光")]


def field(value):
    return {"status": "specified", "value": value, "source": "user"}


class VisibleLightGoalEvidenceTests(unittest.TestCase):
    def test_declared_carrier_is_required_manually_and_not_physical_proof(self):
        s = accepted(TORII)
        p = frame_review_plan(s)
        rows = lighting_rows(p)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["source"], "goal")
        self.assertEqual(row["expected"]["declared"], "斜射阳光穿过立柱")
        self.assertIn("立柱", row["label"])
        self.assertIn("亮暗交界", row["label"])
        self.assertIn("不证明物理光源", row["label"])
        self.assertTrue(row["required"])
        self.assertTrue(row["evidence_required"])
        self.assertTrue(p["coverage"]["coverage_complete"], p["coverage"])
        for receipt in (observations(p, omit=[row["id"]]), observations(p, no_note=[row["id"]]),
                        observations(p, states={row["id"]:"unknown"})):
            result = review_frame(s, receipt)
            self.assertFalse(result["production_ready"])
            self.assertEqual(next(x for x in result["results"] if x["id"] == row["id"])["state"], "unknown")
        result = review_frame(s, observations(p))
        self.assertTrue(result["production_ready"])
        self.assertFalse(result["media_read"])
        self.assertEqual(result["assessment"]["actual_image_quality"], "not_inspected")

    def test_source_without_declared_carrier_does_not_invent_one(self):
        p = frame_review_plan(accepted(MONO))
        row, = lighting_rows(p)
        self.assertEqual(row["expected"]["declared"], "斜射阳光")
        self.assertIn("斜向", row["label"])
        self.assertIn("亮暗交界", row["label"])
        for invented in ("立柱", "窗户", "窗框"):
            self.assertNotIn(invented, row["label"])
        self.assertTrue(p["coverage"]["coverage_complete"], p["coverage"])

    def test_pending_and_ambiguous_or_negated_mixed_clause_remain_uncovered(self):
        p = frame_review_plan(create(TORII))
        self.assertFalse(p["spec_ready"])
        self.assertFalse(lighting_rows(p))
        for text in ("女生在海边，斜射阳光中的不明手势", "女生在海边，斜射阳光穿过不明装置"):
            with self.subTest(text=text):
                p = frame_review_plan(accepted(text))
                self.assertFalse(lighting_rows(p))
                self.assertFalse(p["coverage"]["coverage_complete"], p["coverage"])
        self.assertFalse(lighting_rows(frame_review_plan(create("女生在海边，不要斜射阳光"))))

    def test_explicit_carrier_exclusion_does_not_require_showing_hidden_object(self):
        s = accepted(TORII)
        s["production"] = {"blocking":{"objects":{"pillar":{"kind":"prop","label":"立柱"}},
                                         "actors":{"a":{"gaze":{"head_direction":"left"}}}}}
        s["fields"]["framing"] = field({"description":"全身","excluded":["object:pillar"]})
        p = frame_review_plan(s)
        self.assertFalse(lighting_rows(p))
        self.assertIn("goal", p["coverage"]["uncovered_authored_paths"])
        self.assertFalse(review_frame(s, observations(p))["production_ready"])

    def test_explicit_negative_light_or_carrier_keeps_source_uncovered(self):
        for text, negative in ((TORII,"不出现立柱"), (TORII,"不要出现立柱"), (MONO,"不出现阳光")):
            with self.subTest(negative=negative):
                s = accepted(text)
                s["fields"]["negative"] = field(negative)
                p = frame_review_plan(s)
                self.assertFalse(lighting_rows(p))
                self.assertIn("goal", p["coverage"]["uncovered_authored_paths"])

    def test_unknown_carrier_and_other_detail_are_not_upgraded(self):
        s=accepted("女生在海边，斜射阳光穿过不明装置")
        p=frame_review_plan(s)
        self.assertFalse(lighting_rows(p))
        self.assertIn("goal", p["coverage"]["uncovered_authored_paths"])
