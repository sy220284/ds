"""Exact actor activity spans retain hand ownership and visible body language."""
import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent, PlanError
from ds.semantic_facts import candidate_value_matches


class LocalActorActionTests(unittest.TestCase):
    def test_grooming_does_not_drop_hand_owner_or_invent_a_held_prop(self):
        for groom in ("左手轻轻整理耳边发丝", "左手拨开脸侧发丝"):
            brief = f"一位女生站在旧唱片行门口，右手握住纸杯，{groom}，侧脸避开镜头。"
            with self.subTest(groom=groom):
                plan = plan_intent(brief, _include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"])
                r = create_portraits(brief, count=1)
                self.assertEqual(r["delivery_status"], "ready")
                option = r["options"][0]
                fields = option["scene"]["fields"]
                self.assertIn(groom, fields["subjects.a.hand_gesture"]["value"])
                self.assertIn("右手握住纸杯", fields["subjects.a.hand_gesture"]["value"])
                self.assertIn("侧脸", fields["subjects.a.head_pose"]["value"])
                self.assertIn("避开镜头", fields["negative"]["value"])
                self.assertIn(groom, option["prompt"])
                facts = plan["semantic_facts"]["facts"]
                row = next(x for x in facts if x["axis"] == "hand_gesture" and x["raw"] == groom)
                self.assertEqual(row["canonical"], {"hand": "left", "object": "发丝", "contact": "adjust"})
                self.assertTrue(candidate_value_matches(row, fields["subjects.a.hand_gesture"]))
                self.assertFalse(any(x["axis"] == "hold" and x["owner"] == "a.left_hand" for x in facts))

    def test_current_plant_care_action_does_not_absorb_or_replace_owned_hands(self):
        brief = "女生在玻璃温室，右手拿花剪，左手扶住花枝，正在修剪花朵"
        plan = plan_intent(brief, _include_choices=False)
        self.assertFalse(plan["questions"] or plan["conflicts"])
        r = create_portraits(brief, count=1)
        self.assertEqual(r["delivery_status"], "ready")
        option = r["options"][0]
        fields = option["scene"]["fields"]
        self.assertEqual(fields["subjects.a.action"]["value"], "正在修剪花朵")
        self.assertIn("右手拿花剪", fields["subjects.a.hand_gesture"]["value"])
        self.assertIn("左手扶住花枝", fields["subjects.a.hand_gesture"]["value"])
        self.assertIn("正在修剪花朵", option["prompt"])

    def test_grooming_requires_existing_hair_and_a_free_adjusting_hand(self):
        for brief in ("女生在窗边，光头，左手整理发丝",
                      "女生在咖啡馆，左手握住杯子，左手整理发丝"):
            with self.subTest(brief=brief):
                self.assertTrue(plan_intent(brief, _include_choices=False)["conflicts"])
                with self.assertRaises(PlanError):
                    create_portraits(brief, count=1)

    def test_quoted_or_negated_grooming_is_not_a_live_hand_action(self):
        for brief in ("女生在温室，海报写着‘左手整理发丝’，正在修剪花朵",
                      "女生在温室，左手不要整理发丝"):
            plan = plan_intent(brief, _include_choices=False)
            self.assertFalse(any(x["axis"] == "hand_gesture" and isinstance(x["canonical"], dict)
                                 and x["canonical"].get("contact") == "adjust"
                                 for x in plan["semantic_facts"]["facts"]))

    def test_strict_edit_cannot_reverse_camera_avoidance(self):
        from ds.compiler import compile_scene
        scene = create_portraits("女生在窗边，侧脸避开镜头", count=1)["options"][0]["scene"]
        scene["fields"]["subjects.a.gaze"] = {"value": "直视镜头", "status": "specified", "source": "intent:literal"}
        self.assertFalse(compile_scene(scene, delivery=True)["ok"])
