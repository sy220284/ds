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

    def test_explicit_both_hands_half_frame_support_and_handle_are_local(self):
        for pair in ("右手用整个掌面撑墙，左手握住伞柄","左手握住伞柄，右手用整个掌面撑墙"):
            brief="女生在展厅，半身，两手都入画；"+pair+"，同时保持。"
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["conflicts"] or p["questions"])
                self.assertEqual(create_portraits(brief)["delivery_status"],"ready")
                option=create_portraits(brief)["options"][0]
                self.assertIn("双手及各自接触点完整入画",option["prompt"])
                self.assertIn("半身",option["scene"]["fields"]["framing"]["value"])

    def test_explicit_palm_support_and_handle_on_same_hand_is_invalid(self):
        p=plan_intent("女生在展厅，半身，两手都入画；右手用整个掌面撑墙，右手握住伞柄，同时保持。",_include_choices=False)
        self.assertTrue(any(c["path"]=="subjects.a.hand_gesture" for c in p["conflicts"]))
        self.assertFalse(any(c["can_apply"] for c in p["candidates"]))

    def test_local_pair_visibility_contract_survives_strict_revalidation(self):
        scene=create_portraits("女生在展厅，半身，两手都入画；右手用整个掌面撑墙，左手握住伞柄，同时保持。")["options"][0]["scene"]
        for mutation in ("remove_visibility","exclude_hand","change_contact"):
            with self.subTest(mutation=mutation):
                edited=deepcopy(scene)
                if mutation=="remove_visibility":
                    edited["fields"].pop("occlusion")
                elif mutation=="exclude_hand":
                    edited["fields"]["negative"]={"status":"specified","value":"右手不入画"}
                else:
                    edited["fields"]["subjects.a.hand_gesture"]["value"]="左手握住伞柄"
                result=compile_scene(edited,delivery=True)
                self.assertFalse(result["ok"])
                self.assertTrue(any(i["code"]=="PORTRAIT_LOCAL_CAPTURE_CONFLICT" for i in result["issues"]))

    def test_fixed_gate_records_blocked_plan_instead_of_crashing(self):
        from tools.quality_overhaul_baseline import observe_case
        obs=observe_case({"id":"same-hand","brief":"女生在展厅，半身，两手都入画；右手用整个掌面撑墙，右手握住伞柄，同时保持。"})
        self.assertEqual(obs["strict_admission"],"blocked")
        self.assertEqual(obs["create_error"],"plan_conflicts")
