"""S1 physical vs represented entity ownership, tested at the public planner."""
import unittest

from ds.intent_planner import plan_intent


def literal(plan):
    return next((c["scene"] for c in plan["candidates"] if c["id"] == "literal"), None)


class EntityScopeOverhaulTests(unittest.TestCase):
    def test_depicted_man_is_not_the_live_womans_identity(self):
        text = "一位女生站在画廊，看着一幅画里的男人"
        result = plan_intent({"text": text}, _include_choices=False)
        self.assertEqual(result["constraints"]["subject_count"], 1)
        self.assertFalse(result["conflicts"])
        scene = literal(result)
        self.assertIsNotNone(scene)
        fields = scene["fields"]
        self.assertIn("女生", fields["subjects.a.appearance"]["value"])
        self.assertNotIn("男人", fields["subjects.a.appearance"]["value"])
        self.assertIn("画里的男人", str(fields["subjects.a.gaze"]["value"]))

    def test_explicit_single_live_subject_and_painted_gaze_target(self):
        for text in (
            "展厅里只有一位女生。她看着墙上画里的男人。",
            "展厅中唯一的真人是一位女生，她望向画中男子。",
        ):
            with self.subTest(text=text):
                plan = plan_intent({"text": text}, _include_choices=False)
                self.assertEqual(plan["constraints"]["subject_count"], 1)
                scene = literal(plan)
                self.assertIsNotNone(scene)
                self.assertIn("展厅", str(scene["fields"].get("scene", {}).get("value") or ""))
                self.assertIn("画", str(scene["fields"]["subjects.a.gaze"]["value"]))
                self.assertNotIn("男", scene["fields"]["subjects.a.appearance"]["value"])
                self.assertFalse(plan["conflicts"])

    def test_two_explicit_opposite_gender_real_actors_do_not_merge_identity(self):
        plan = plan_intent({"text": "一位女生在展厅，一位男人在她旁边"}, _include_choices=False)
        self.assertEqual(plan["constraints"]["subject_count"], 2)
        self.assertFalse(any(row.get("path", "").endswith(".appearance")
                             for row in plan["conflicts"]))
        # A known count does not by itself prove individual field ownership.

    def test_represented_only_cannot_create_default_live_actor(self):
        plan = plan_intent({"text": "墙上画中的女子回头微笑，现场无人"}, _include_choices=False)
        self.assertEqual(plan["constraints"]["subject_count"], 0)
        for candidate in plan["candidates"]:
            self.assertFalse(any(k.startswith("subjects.") for k in candidate["scene"]["fields"]))

    def test_known_ambiguous_represented_group_stays_unresolved(self):
        plan = plan_intent({"text": "照片里一位女性和一位男性"}, _include_choices=False)
        self.assertEqual(plan["constraints"]["subject_count"], 0)
        self.assertTrue(any(row["path"] == "subjects" for row in plan["questions"]))

    def test_existing_photo_and_real_actor_kept_separate(self):
        plan = plan_intent({"text": "一位35岁男性在海边看着照片里的两位女性"}, _include_choices=False)
        self.assertEqual(plan["constraints"]["subject_count"], 1)
        scene = literal(plan)
        self.assertIsNotNone(scene)
        self.assertIn("男性", scene["fields"]["subjects.a.appearance"]["value"])
        self.assertNotIn("女性", scene["fields"]["subjects.a.appearance"]["value"])
