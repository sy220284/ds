"""The same real hand must not be assigned two independent primary contacts."""
import unittest
from copy import deepcopy

from ds.intent_planner import plan_intent, PlanError
from ds.create import create_portraits
from ds.compiler import compile_scene


class HandCoordinationTests(unittest.TestCase):
    def test_same_hand_independent_primary_contacts_do_not_admit(self):
        for pair in ("右手扶墙，右手拿伞","右手拿伞，右手扶墙",
                     "右手扶墙面，右手拿雨伞","双手拿书，右手扶栏杆",
                     "右手托玻璃罐，右手拿咖啡杯"):
            with self.subTest(pair=pair):
                brief="女生在街边，全身，"+pair
                p=plan_intent(brief,_include_choices=False)
                self.assertTrue(any(c["path"]=="subjects.a.hand_gesture" for c in p["conflicts"]))
                self.assertFalse(any(c["can_apply"] for c in p["candidates"]))
                with self.assertRaises(PlanError):
                    create_portraits(brief)

    def test_two_hands_and_equivalent_same_target_stay_legal(self):
        for pair in ("右手扶墙，左手拿伞","右手拿雨伞，右手握住雨伞",
                     "左手扶栏杆，右手拿咖啡杯"):
            with self.subTest(pair=pair):
                brief="女生在街边，全身，"+pair
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["conflicts"])
                self.assertEqual(create_portraits(brief)["delivery_status"],"ready")

    def test_strict_compiler_cannot_bypass_conflict_by_mutating_field(self):
        scene=create_portraits("女生在街边，全身，右手扶墙，左手拿伞")["options"][0]["scene"]
        stale=deepcopy(scene)
        stale["fields"]["subjects.a.hand_gesture"]["value"]="右手扶墙；右手拿伞"
        self.assertFalse(compile_scene(stale,delivery=True)["ok"])

    def test_quote_condition_and_touch_do_not_become_primary_contact_conflicts(self):
        for brief in ("女生在街边，牌子写着‘右手扶墙’ ，右手拿伞。",
                      "女生在街边，若下雨则右手拿伞，否则右手扶墙。",
                      "女生在街边，右手拿伞，右手轻触栏杆。"):
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["conflicts"])
