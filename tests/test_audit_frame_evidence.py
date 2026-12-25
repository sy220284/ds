"""Frame receipt covers visible author commitments, not inferred pixels."""
import json
from pathlib import Path
import tempfile
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.flow_contract import confirm_intent, intent_review
from ds.frame_review import frame_review_plan, review_frame
from test_cli import run_cli


ROOT = Path(__file__).resolve().parents[1]


def create(text="女生在海边，全身，4:5"):
    s = create_portraits(text)["options"][0]["scene"]
    s.setdefault("production", {})
    return s


def accepted(text):
    s=create(text)
    assert intent_review(s)
    return confirm_intent(s)


def observations(plan, *, omit=(), no_note=(), states=None):
    # Synthetic receipt to verify software behavior, not actual inspection.
    return {"plan_id":plan["plan_id"],"items":[
        {"id":r["id"],"state":(states or {}).get(r["id"],"pass"),
         **({} if r["id"] in no_note else {"note":"合成测试观察：只用于验证软件门禁"})}
        for r in plan["requirements"] if r["id"] not in omit]}


def plan_rows(s):
    p=frame_review_plan(s)
    return p,{x["id"]:x for x in p["requirements"]}


class AuditFrameEvidenceTests(unittest.TestCase):
    def assert_unobserved_blocks(self, s, identity):
        plan,rows=plan_rows(s)
        self.assertIn(identity,rows)
        row=rows[identity]
        self.assertTrue(row["required"])
        self.assertTrue(row["evidence_required"])
        for obs in (observations(plan,omit=[identity]),observations(plan,no_note=[identity]),
                    observations(plan,states={identity:"unknown"})):
            result=review_frame(s,obs)
            self.assertFalse(result["production_ready"])
            self.assertEqual(next(x for x in result["results"] if x["id"]==identity)["state"],"unknown")
        passed=review_frame(s,observations(plan))
        self.assertFalse(passed["media_read"])
        self.assertEqual(passed["assessment"]["actual_image_quality"],"not_inspected")
        return passed

    def test_accepted_mouth_prose_is_not_observation_and_scope_has_note(self):
        s=accepted("女生在海边，嘴角凝住")
        self.assertIn("嘴角凝住",compile_scene(s,delivery=True)["prompt"])
        plan,rows=plan_rows(s)
        selected=[r for r in rows.values() if r["kind"]=="accepted_goal_visual"]
        self.assertEqual(len(selected),1)
        self.assertEqual(selected[0]["expected"]["declared"],"嘴角凝住")
        self.assertEqual(selected[0]["source"],"goal")
        self.assertTrue(self.assert_unobserved_blocks(s,selected[0]["id"])["production_ready"])

    def test_abstract_accepted_prose_is_honestly_uncovered_not_imagined_visual_check(self):
        s=accepted("女生在海边，保持哲思")
        p,rows=plan_rows(s)
        self.assertFalse(any(r["kind"]=="accepted_goal_visual" for r in rows.values()))
        self.assertFalse(p["coverage"]["coverage_complete"])
        self.assertIn("goal",p["coverage"]["uncovered_authored_paths"])
        self.assertIn("保持哲思",str(p["coverage"].get("uncovered_evidence")))
        self.assertFalse(review_frame(s,observations(p))["production_ready"])

    def test_pending_prose_cannot_create_accepted_evidence(self):
        s=create("女生在海边，嘴角凝住")
        p,rows=plan_rows(s)
        self.assertFalse(p["spec_ready"])
        self.assertFalse(any(r["kind"]=="accepted_goal_visual" for r in rows.values()))
        self.assertFalse(review_frame(s,observations(p))["production_ready"])

    def test_explicitly_hidden_accepted_feature_cannot_be_a_visible_criterion(self):
        s=accepted("女生在海边，嘴角凝住")
        s["fields"]["framing"]={"status":"specified","value":{
            "description":"半身", "excluded":["subject:a.mouth"]}}
        p,rows=plan_rows(s)
        self.assertFalse(any(r["kind"]=="accepted_goal_visual" for r in rows.values()))
        self.assertIn("goal",p["coverage"]["uncovered_authored_paths"])
        self.assertFalse(review_frame(s,observations(p))["production_ready"])

    def test_support_is_required_explicit_evidence_not_just_all_other_passes(self):
        s=create()
        s["production"]["blocking"]={"objects":{
            "ground":{"kind":"support","label":"砂地"}},
            "actors":{"a":{"support":{"target":"object:ground","weight":"left"}}}}
        self.assertTrue(compile_scene(s,delivery=True)["ok"])
        p,rows=plan_rows(s)
        self.assertIn("blocking.support:a",rows)
        self.assertEqual(rows["blocking.support:a"]["expected"]["target"],"object:ground")
        self.assertEqual(rows["blocking.support:a"]["expected"]["weight"],"left")
        self.assertTrue(self.assert_unobserved_blocks(s,"blocking.support:a")["production_ready"])

    def test_body_contacts_and_detailed_hand_contact_not_collapsed_into_target_only(self):
        s=create();s["fields"].pop("subjects.a.hand_gesture",None)
        s["production"]["blocking"]={"objects":{
            "ground":{"kind":"support","label":"地面"}, "cup":{"kind":"prop","label":"带柄杯"}},
            "actors":{"a":{"contacts":[{"part":"left_foot","target":"object:ground","mode":"bear"},
            {"part":"right_hand","target":"object:cup","mode":"grip","grip":"handle_wrap","role":"carry"}]}}}
        p,rows=plan_rows(s)
        self.assertIn("blocking.contact:a:left_foot",rows)
        self.assertEqual(rows["blocking.contact:a:left_foot"]["expected"]["mode"],"bear")
        self.assertEqual(rows["blocking.hand:a:right"]["expected"]["grip"],"handle_wrap")
        self.assertEqual(rows["blocking.hand:a:right"]["expected"]["role"],"carry")
        self.assertTrue(self.assert_unobserved_blocks(s,"blocking.contact:a:left_foot")["production_ready"])
        self.assertTrue(self.assert_unobserved_blocks(s,"blocking.hand:a:right")["production_ready"])

    def test_declared_stage_all_three_routes_is_one_reviewed_visible_requirement(self):
        raw={"action":"jar_open","phase":"grip","target":"object:jar"}
        s=create();s["fields"].pop("subjects.a.hand_gesture",None)
        s["production"]["blocking"]={"objects":{"jar":{"kind":"prop","label":"罐子"}},
            "actors":{"a":{"action_stage":raw}},"frame_action":{**raw,"subject":"a"}}
        s["fields"]["subjects.a.action"]={"status":"specified","value":{"action_stage":raw}}
        p,rows=plan_rows(s)
        stages=[r for r in rows.values() if r["kind"]=="blocking_action_stage"]
        self.assertEqual(len(stages),1)
        self.assertEqual(stages[0]["expected"]["phase"],"grip")
        self.assertIn("罐",stages[0]["label"])
        self.assertTrue(self.assert_unobserved_blocks(s,stages[0]["id"])["production_ready"])

    def test_projection_removes_hidden_support_contact_and_stage_from_receipt(self):
        s=create();s["fields"].pop("subjects.a.hand_gesture",None)
        s["goal"]="人物局部手部"
        s["fields"].pop("layout",None)
        s["fields"]["framing"]={"status":"specified","value":{"description":"局部手",
            "subject_visibility":{"a":{"mode":"partial","parts":["right_hand"]}},
            "excluded":["object:ground"]}}
        s["production"]["blocking"]={"objects":{
            "ground":{"kind":"support","label":"地面"},"cup":{"kind":"prop","label":"杯子"},
            "jar":{"kind":"prop","label":"罐子"}},
            "actors":{"a":{"support":{"target":"object:ground","weight":"left"},
            "contacts":[{"part":"left_foot","target":"object:ground","mode":"bear"},{"part":"right_hand","target":"object:cup","mode":"grip"}]}}}
        self.assertTrue(compile_scene(s,delivery=True)["ok"])
        plan,rows=plan_rows(s)
        self.assertNotIn("blocking.support:a",rows)
        self.assertNotIn("blocking.contact:a:left_foot",rows)
        self.assertIn("blocking.hand:a:right",rows)

    def test_reference_edit_policies_are_visible_criteria_without_reading_paths(self):
        for policy in ("preserve","change","remove"):
            with self.subTest(policy=policy):
                s=create()
                s["refs"]=[{"id":"base","role":"edit_base","path":"do-not-read.png"}]
                target="field:subjects.a.hair"
                if policy=="remove":
                    target="object:unneeded"
                    s["production"]["blocking"]={"objects":{"unneeded":{"kind":"prop","label":"多余物件"}},"actors":{}}
                s["production"]["reference_edits"]=[{"ref_id":"base","target":target,"policy":policy,
                    "evidence":"observed","note":"author-only private note"}]
                p,rows=plan_rows(s)
                edits=[r for r in rows.values() if r["kind"]=="reference_edit"]
                self.assertEqual(len(edits),1)
                self.assertEqual(edits[0]["expected"]["policy"],policy)
                self.assertNotIn("do-not-read.png",str(edits))
                self.assertNotIn("author-only private note",str(edits))
                self.assertTrue(self.assert_unobserved_blocks(s,edits[0]["id"])["production_ready"])

    def test_shared_hold_requires_same_object_and_two_visible_grips(self):
        from tests.test_shared_holds import shared_scene
        s = shared_scene()
        p, rows = plan_rows(s)
        key = "blocking.shared_hold:object%3Acase"
        self.assertIn(key, rows)
        self.assertEqual(len(rows[key]["expected"]["grips"]), 2)
        self.assert_unobserved_blocks(s, key)

    def test_nonvisual_or_unknown_reference_evidence_blocks_coverage_without_fake_criterion(self):
        for target, evidence in (("field:camera.lens_mm","observed"), ("field:subjects.a.hair","unknown")):
            with self.subTest(target=target):
                s = create()
                s["fields"]["camera.lens_mm"] = {"status":"specified","value":50}
                s["refs"] = [{"id":"base","role":"edit_base","path":"do-not-read.png"}]
                s["production"]["reference_edits"] = [{"ref_id":"base","target":target,
                    "policy":"preserve","evidence":evidence}]
                p,rows = plan_rows(s)
                self.assertFalse(any(r["kind"]=="reference_edit" for r in rows.values()))
                self.assertIn("production.reference_edits[0]",p["coverage"]["uncovered_authored_paths"])
                self.assertFalse(review_frame(s,observations(p))["production_ready"])

    def test_cli_accepts_visible_support_plan_and_no_note_does_not_satisfy(self):
        s=create()
        s["production"]["blocking"]={"objects":{"ground":{"kind":"support","label":"地面"}},
            "actors":{"a":{"support":{"target":"object:ground","weight":"both"}}}}
        with tempfile.TemporaryDirectory() as folder:
            scene_path=Path(folder)/"scene.json"
            scene_path.write_text(json.dumps(s,ensure_ascii=False))
            result=run_cli("frame-review",str(scene_path),"--json")
            self.assertEqual(result.returncode,0,result.stdout)
            plan=json.loads(result.stdout)
            self.assertIn("blocking.support:a",[r["id"] for r in plan["requirements"]])
            obs_path=Path(folder)/"obs.json"
            obs_path.write_text(json.dumps(observations(plan,no_note=["blocking.support:a"]),ensure_ascii=False))
            result=run_cli("frame-review",str(scene_path),"--observed",str(obs_path),"--json")
            report=json.loads(result.stdout)
            self.assertFalse(report["production_ready"])
            self.assertEqual(result.returncode,2)
