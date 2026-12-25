"""Observable, same-frame portrait review; no fabricated image measurements."""
import unittest
from ds.frame_review import frame_review_plan, review_frame
from test_portrait_fact_motion_review import BASE, option


class PortraitReviewContract(unittest.TestCase):
    def test_backstep_plan_covers_every_visible_witness_axis_and_anatomy(self):
        row = option(BASE + "，倒退着走，全身")
        plan = frame_review_plan(row["scene"], measurements="figures")
        entries = [x for x in plan["requirements"] if x["kind"] == "portrait_motion"]
        expected = row["policy"]["motion_plan"][0]["axes"]
        self.assertEqual({e["expected"]["axis"] for e in entries if "phase" in e["expected"]},set(expected))
        for e in entries:
            self.assertTrue(e["evidence_required"])
        self.assertTrue(any(x["kind"]=="portrait_anatomy" for x in plan["requirements"]))
        self.assertFalse(plan["media_read"])
        self.assertNotIn("fields.subjects.a.action",plan["coverage"]["uncovered_authored_paths"])

    def test_pass_without_evidence_is_unknown_and_failed_item_repair_is_scoped(self):
        scene=option(BASE+"，倒退着走，全身")["scene"]
        plan=frame_review_plan(scene)
        motion=next(e for e in plan["requirements"] if e["kind"]=="portrait_motion" and e["expected"].get("axis")=="footwork")
        anchor=next(e for e in plan["requirements"] if e["kind"]=="anchor")
        items=[{"id":r["id"],"state":"pass"} for r in plan["requirements"]]
        report=review_frame(scene,{"plan_id":plan["plan_id"],"items":items})
        self.assertEqual(report["status"],"incomplete")
        items=[{"id":r["id"],"state":"pass","note":"人工观察依据：对应画面可见特征"} for r in plan["requirements"]]
        next(i for i in items if i["id"]==motion["id"]).update(state="fail",note="双脚都踮起，承重关系不清")
        report=review_frame(scene,{"plan_id":plan["plan_id"],"items":items})
        self.assertEqual(report["status"],"failed")
        correction=report["portrait_correction"]
        self.assertIn(motion["id"],[x["id"] for x in correction["failed"]])
        self.assertIn(anchor["id"],[x["id"] for x in correction["preserve"]])
        self.assertIn("双脚都踮起",correction["prompt"])
        self.assertIn(motion["expected"]["declared"],correction["prompt"])

    def test_face_crop_lighting_and_appearance_but_no_hidden_body(self):
        scene=option(BASE+"，面部特写，哈欠打到一半")["scene"]
        req=frame_review_plan(scene)["requirements"]
        self.assertTrue(any(r["kind"]=="portrait_motion" and r["expected"].get("axis")=="mouth_expression" for r in req))
        self.assertTrue(any(r["kind"]=="portrait_appearance" and r["expected"].get("axis")=="skin_finish" for r in req))
        self.assertTrue(any(r["kind"]=="portrait_lighting" for r in req))
        self.assertFalse(any(r["kind"]=="portrait_anatomy" or r["expected"].get("axis") in ("footwork","hand_gesture","ornament") for r in req))

    def test_far_frame_does_not_require_invisible_skin_and_face_detail(self):
        scene=option(BASE+"，人物占画高5%")["scene"]
        req=frame_review_plan(scene)["requirements"]
        self.assertFalse(any(r["kind"] in ("portrait_appearance","portrait_anatomy") for r in req))
        self.assertTrue(any(r["kind"]=="portrait_composition" for r in req))

    def test_explicit_typed_footwork_is_reviewed_even_without_default_witness(self):
        text=BASE+"，倒退着走，脚步：以前脚掌轻触地面，重心：支撑脚承重，身体朝向：侧对镜头，全身"
        scene=option(text)["scene"]
        req=frame_review_plan(scene)["requirements"]
        self.assertTrue(any(r["kind"]=="portrait_motion" and r["expected"].get("axis")=="footwork" and "以前脚掌轻触地面" in str(r["expected"]) for r in req))

    def test_mixed_motion_and_geometry_failure_pauses_conflicting_edits(self):
        scene=option(BASE+"，倒退着走，全身")["scene"]
        plan=frame_review_plan(scene, measurements="figures")
        items=[]
        for r in plan["requirements"]:
            item={"id":r["id"],"state":"pass","note":"人工观察可见依据"}
            if r["kind"]=="anchor_measurement":
                item["measured"]=r["expected"]["target"]
                if r["expected"]["metric"]=="center_x":
                    item["measured"]+=.1
            if r["kind"]=="portrait_motion" and r["expected"]["axis"]=="footwork":
                item.update(state="fail",note="后撤脚不清晰")
            items.append(item)
        report=review_frame(scene,{"plan_id":plan["plan_id"],"items":items},measurements="figures")
        self.assertTrue(report["portrait_correction"]["geometry_recheck_required"])
        self.assertNotIn("correction_prompt",report)
