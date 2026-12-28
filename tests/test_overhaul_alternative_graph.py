"""Unchosen alternatives remain source evidence, never decisive scene facts."""
from copy import deepcopy
import unittest

from ds.author_facts import scoped_matches, clause_modality
from ds.held_geometry import held_members
from ds.intent_planner import plan_intent, apply_plan, PlanError
from test_adaptive_parameters import cli, fixture


CASES=(
    "女生在展厅，可撑伞或空手，不确定",
    "女生在展厅，可以撑伞或者空手",
    "女生在展厅，撑伞还是空手待定",
    "女生在展厅，撑伞或空手",
    "女生在展厅，撑伞，或者空手",
    "女生在展厅，可撑伞，也可空手",
    "女生在展厅，撑透明雨伞或双手空着",
)


class AlternativeGraphTests(unittest.TestCase):
    def test_real_plan_and_create_keep_both_options_pending_not_held(self):
        for brief in CASES:
            with self.subTest(brief=brief):
                rc,plan=cli("plan","-",data={"text":brief})
                self.assertEqual(rc,0,plan)
                graph=plan["semantic_facts"]
                rows=[r for r in graph["unprojected_facts"] if r["binding"]=="choice_pending"]
                self.assertEqual([(r["canonical"],r["relation"]["branch"]) for r in rows],
                                 [("umbrella","left"),("empty","right")])
                for row in rows:
                    self.assertEqual(row["owner"],"a")
                    self.assertEqual(row["modality"],"uncertain")
                    self.assertEqual(brief[slice(*row["span"])],row["raw"])
                    relation=row["relation"]
                    self.assertEqual(brief[slice(*relation["connector_span"])],relation["connector_raw"])
                    self.assertEqual(relation["kind"],"alternative")
                self.assertFalse(any(r["axis"] in ("hand.hold","hands.state") for r in graph["facts"]))
                self.assertTrue(plan["questions"])
                self.assertEqual({h.state for h in scoped_matches(brief,r"撑(?:透明雨)?伞|空手|双手空着")},{"uncertain"})
                rc,report=cli("create",brief,"--count","1")
                self.assertEqual(rc,0,report)
                self.assertEqual(report["delivery_status"],"needs_confirmation")
                chosen=report["options"][0]
                fields=chosen["scene"]["fields"]
                self.assertFalse(fields.get("subjects.a.action",{}).get("value"))
                self.assertFalse(fields.get("subjects.a.hand_gesture",{}).get("value"))
                self.assertEqual(held_members(chosen["scene"],"a"),[])
                self.assertNotIn("整把伞",chosen["prompt"])
                self.assertNotIn("动作与接触：撑伞",chosen["prompt"])
                self.assertEqual(fields["scene"]["value"],"在展厅")

    def test_accepting_prose_does_not_select_one_branch(self):
        brief=CASES[0]
        rc,report=cli("create",brief,"--count","1","--accept-prose")
        self.assertNotEqual(rc,0,report)
        self.assertEqual(report["error"]["code"],"intent_delivery_blocked")
        rc,draft=cli("create",brief,"--count","1")
        self.assertEqual(rc,0,draft)
        scene=draft["options"][0]["scene"]
        rc,confirmed=cli("confirm-intent","-","--accept-prose",data=scene)
        self.assertNotEqual(rc,0,confirmed)
        self.assertEqual(confirmed["error"]["code"],"intent_delivery_blocked")
        forged=deepcopy(scene)
        forged["provenance"]["intent_review"]["state"]="accepted"
        rc,compiled=cli("compile","-","--delivery",data=forged)
        self.assertNotEqual(rc,0,compiled)

    def test_definite_choice_and_ordinary_conjunction_stay_admitted(self):
        for text,field,value in (
            ("女生在展厅，撑伞，微笑","subjects.a.action","撑伞"),
            ("女生在展厅，安静站着并看向左侧","subjects.a.pose","安静站着"),
        ):
            rc,report=cli("create",text,"--count","1")
            self.assertEqual(rc,0,report)
            self.assertEqual(report["delivery_status"],"ready")
            self.assertEqual(report["options"][0]["scene"]["fields"][field]["value"],value)
        self.assertIsNone(clause_modality('标牌写着“撑伞或空手”'))

    def test_branch_evidence_not_forged_or_assigned_to_multiple_actors(self):
        p=plan_intent(CASES[0],_include_choices=False)
        tampered=deepcopy(p)
        row=next(r for r in tampered["semantic_facts"]["unprojected_facts"] if r["binding"]=="choice_pending")
        row["relation"]["branch"]="right"
        with self.assertRaises(PlanError):
            apply_plan(tampered,"literal")
        for brief in ("两位女生在展厅，可撑伞或空手",
                      "女生在展厅，标牌写着‘撑伞或空手’"):
            g=plan_intent(brief,_include_choices=False)["semantic_facts"]
            self.assertFalse(any(r.get("binding")=="choice_pending" for r in g["unprojected_facts"]))

    def test_existing_locked_action_not_replaced_by_an_alternative(self):
        base=fixture("00-portrait-single.json")
        base["fields"]["subjects.a.action"]={"status":"specified","value":"放下手臂","locked":True}
        original=deepcopy(base)
        p=plan_intent({"text":CASES[0],"goal_mode":"replace"},scene=base,_include_choices=False)
        self.assertTrue(p["questions"])
        self.assertEqual(base,original)
        for candidate in p["candidates"]:
            self.assertFalse(candidate["ready"])
            self.assertEqual(candidate["scene"]["fields"]["subjects.a.action"],original["fields"]["subjects.a.action"])

    def test_negative_disjunction_and_idiomatic_still_are_not_choice_branches(self):
        self.assertIsNone(clause_modality("不要出现人影或倒影中的人"))
        self.assertIsNone(clause_modality("负面提示：文字或水印"))
        self.assertIsNone(clause_modality("光线还是刚才指定的侧光"))
        plan=plan_intent("无人河岸，拍清楚一条木栈道，不要出现人影或倒影中的人。",_include_choices=False)
        self.assertFalse(any(r.get("binding")=="choice_pending"
                             for r in plan["semantic_facts"]["unprojected_facts"]))
        self.assertIn("不要出现人影或倒影中的人",
                      plan["candidates"][0]["scene"]["fields"]["negative"]["value"])

    def test_saved_pending_scene_and_manual_branch_edit_cannot_deliver(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            report,scene,edited=(root/"report.json",root/"scene.json",root/"edited.json")
            rc,summary=cli("create",CASES[0],"--count","1","--out",report)
            self.assertEqual(rc,0,summary)
            self.assertEqual(summary["delivery_status"],"needs_confirmation")
            rc,selected=cli("choose",report,"--number","1","--out",scene)
            self.assertEqual(rc,0,selected)
            rc,compiled=cli("compile",scene,"--delivery")
            self.assertEqual(rc,2,compiled)
            self.assertIn("INTENT_CONFIRMATION_REQUIRED",{i["code"] for i in compiled["issues"]})
            rc,accepted=cli("choose",report,"--number","1","--accept-prose")
            self.assertEqual(rc,2,accepted)
            self.assertEqual(accepted["error"]["code"],"intent_delivery_blocked")
            original=scene.read_bytes()
            manually=json.loads(original)
            manually["fields"]["subjects.a.action"]={"status":"specified","value":"撑伞"}
            edited.write_text(json.dumps(manually,ensure_ascii=False),encoding="utf-8")
            rc,confirmed=cli("confirm-intent",edited,"--accept-prose")
            self.assertEqual(rc,2,confirmed)
            self.assertEqual(confirmed["error"]["code"],"intent_delivery_blocked")
            rc,compiled=cli("compile",edited,"--delivery")
            self.assertEqual(rc,2,compiled)
            self.assertIn("INTENT_CONFIRMATION_REQUIRED",{i["code"] for i in compiled["issues"]})
            self.assertEqual(scene.read_bytes(),original)
