"""Named foot contact and weight-bearing stay distinct during a backward step."""
import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent, PlanError
from ds.semantic_facts import candidate_value_matches


class SidedSupportTests(unittest.TestCase):
    def test_backward_step_preserves_side_contact_and_current_support(self):
        for direction, foot, load, expected in (
            ("向后倒退", "右脚脚尖刚触地", "左脚承重", "right_toe"),
            ("倒退着走", "左脚尖刚触地", "右脚仍承重", "left_toe"),
        ):
            with self.subTest(direction=direction, foot=foot):
                brief = f"女生在海边{direction}，{foot}，{load}"
                plan = plan_intent(brief, _include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"])
                r = create_portraits(brief, count=1)
                self.assertEqual(r["delivery_status"], "ready")
                option = r["options"][0]
                fields = option["scene"]["fields"]
                self.assertIn(direction, fields["subjects.a.action"]["value"])
                self.assertIn(foot, fields["subjects.a.footwork"]["value"])
                self.assertIn(load, fields["subjects.a.body_balance"]["value"])
                self.assertIn(foot, option["prompt"])
                self.assertIn(load, option["prompt"])
                self.assertNotIn("前方支撑脚全掌贴地", option["prompt"])
                rows = [x for x in plan["semantic_facts"]["facts"] if x["axis"] == "body_support"]
                self.assertEqual([r["canonical"] for r in rows], [{"foot": expected, "surface": "ground"}])
                self.assertTrue(candidate_value_matches(rows[0], fields["subjects.a.footwork"]))

    def test_sided_contact_cannot_be_combined_with_whole_body_airborne(self):
        for contact in ("右脚脚尖刚触地", "左脚承重"):
            brief = "女生在车站，腾空，" + contact
            plan = plan_intent(brief, _include_choices=False)
            self.assertTrue(plan["conflicts"], contact)
            with self.assertRaises(PlanError):
                create_portraits(brief, count=1)
