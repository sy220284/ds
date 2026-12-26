"""Planning, measurement and repair must agree on the represented boxes."""
import unittest

from ds.create import create_portraits
from ds.workflow import WorkflowError
from ds.frame_review import frame_review_plan, review_frame, FrameReviewError


def scene_for(text):
    return create_portraits(text)["options"][0]["scene"]


def observations(plan, measured):
    items = []
    for row in plan["requirements"]:
        item = {"id": row["id"], "state": "pass", "note": "synthetic scoped observation"}
        if row["kind"] == "anchor_measurement":
            exp = row["expected"]
            v = measured.get(exp["anchor"], {}).get(exp["metric"], exp["target"])
            if isinstance(v, tuple):
                item["measured"], item["resolution"] = v
            else:
                item["measured"] = v
        items.append(item)
    return {"plan_id": plan["plan_id"], "items": items}


class JointGeometryTests(unittest.TestCase):
    def test_declared_face_cannot_exceed_its_partial_parent(self):
        for crop in ("半身", "七分身"):
            with self.subTest(crop=crop):
                with self.assertRaises(WorkflowError) as err:
                    scene_for(f"女生在天台，{crop}，脸占画高90%，竖幅4:5")
                self.assertEqual(err.exception.code, "PORTRAIT_PROPORTION")
                self.assertIsNotNone(scene_for(f"女生在天台，{crop}，脸占画高20%，竖幅4:5"))

    def test_pure_anchor_failure_does_not_erase_numeric_correction(self):
        scene = scene_for("女生在天台，全身")
        plan = frame_review_plan(scene, measurements="figures")
        receipt = observations(plan, {"figure": {"height_fraction": .72, "center_y": .54}})
        for item in receipt["items"]:
            if item["id"] == "layout.anchor:figure":
                item["state"] = "fail"
                item["failure_scope"] = "geometry"
        review = review_frame(scene, receipt, measurements="figures")
        self.assertIn("correction_prompt", review)
        self.assertFalse(review.get("portrait_correction", {}).get("geometry_recheck_required"))
        self.assertFalse(review["production_ready"])
        anchor=next(i for i in receipt["items"] if i["id"]=="layout.anchor:figure")
        # A bare legacy failure has unknown scope, a missing endpoint or crop
        # cannot be assumed to be only a duplicate numerical position failure.
        for scope in (None,"visibility"):
            if scope is None: anchor.pop("failure_scope",None)
            else: anchor["failure_scope"]=scope
            separate=review_frame(scene,receipt,measurements="figures")
            self.assertNotIn("correction_prompt",separate)
            self.assertTrue(separate["portrait_correction"]["geometry_recheck_required"])

    def test_true_pose_failure_rechecks(self):
        scene = scene_for("女生在天台，全身，双手抱臂")
        plan = frame_review_plan(scene, measurements="figures")
        receipt = observations(plan, {"figure": {"height_fraction": .72, "center_y": .54}})
        for item in receipt["items"]:
            if item["id"].startswith(("portrait.motion:", "portrait.anatomy:")):
                item["state"] = "fail"
        review = review_frame(scene, receipt, measurements="figures")
        self.assertNotIn("correction_prompt", review)
        self.assertTrue(review["portrait_correction"]["geometry_recheck_required"])

    def test_explicit_rounding_interval_is_not_aesthetic_tolerance(self):
        scene = scene_for("女生在天台，全身，竖幅9:16")
        config = {"anchors": {"figure": {k: .1 for k in ("width_fraction", "height_fraction", "area_fraction")}}}
        plan = frame_review_plan(scene, measurements=config)
        r = observations(plan, {"figure": {"width_fraction": (.6272,.0001), "height_fraction": (.84,.0001), "area_fraction": (.5268,.0001)}})
        review = review_frame(scene, r, measurements=config)
        self.assertNotIn("measurement_review", review)
        for item in r["items"]:
            if item["id"].endswith(":area_fraction"):
                item["measured"] = .4
        bad = review_frame(scene, r, measurements=config)
        self.assertIn("measurement_review", bad)
        self.assertFalse(bad["production_ready"])

    def test_rounding_cannot_silently_widen_tolerance_or_apply_to_nonnumeric(self):
        scene = scene_for("女生在天台，全身")
        config = {"anchors":{"figure":{"height_fraction":.02}}}
        plan = frame_review_plan(scene,measurements=config)
        target=next(r["expected"]["target"] for r in plan["requirements"] if r["kind"]=="anchor_measurement")
        receipt=observations(plan,{"figure":{"height_fraction":(target+.02,.001)}})
        review=review_frame(scene,receipt,measurements=config)
        numeric=next(r for r in review["results"] if r["kind"]=="anchor_measurement")
        self.assertEqual(numeric["state"],"unknown")
        self.assertFalse(review["production_ready"])
        n=next(i for i in receipt["items"] if i["id"].startswith("layout.measure:"))
        for resolution in (0, .5, True):
            n["resolution"]=resolution
            with self.assertRaises(FrameReviewError):
                review_frame(scene,receipt,measurements=config)
        n["resolution"]=.001
        next(i for i in receipt["items"] if i["id"]=="layout.anchor:figure")["resolution"]=.001
        with self.assertRaises(FrameReviewError):
            review_frame(scene,receipt,measurements=config)

    def test_rounded_protected_axis_does_not_authorize_exact_edge_shift(self):
        scene=scene_for("女生在天台，全身")
        scene["fields"]["layout"]["value"]["anchors"][0]["box"][1]=0
        plan=frame_review_plan(scene,measurements="figures")
        receipt=observations(plan,{"figure":{"height_fraction":(.84,.001),"center_y":.51}})
        review=review_frame(scene,receipt,measurements="figures")
        self.assertIn("measurement_review",review)
        self.assertNotIn("correction_prompt",review)

    def test_rounded_pair_only_proven_overlap_fails(self):
        scene=scene_for("女生在天台，全身")
        layout=scene["fields"]["layout"]["value"]
        layout["anchors"] = [{"id":"figure","label":"人物全身","role":"人物全身","subject":"a","box":[.1,.1,.2,.7],"keep":True},
                             {"id":"prop","label":"柱子","role":"建筑结构","box":[.32,.1,.2,.7],"keep":True}]
        layout["relations"]=[{"kind":"no_overlap","a":"figure","b":"prop"}]
        config={"anchors":{k: {m:.03 for m in ("height_fraction","width_fraction","center_x","center_y")} for k in ("figure","prop")}}
        plan=frame_review_plan(scene,measurements=config)
        r=observations(plan,{"figure":{"center_x":(.22,.0001)},"prop":{"center_x":(.40,.0001)}})
        review=review_frame(scene,r,measurements=config)
        relation=lambda report:next(x for x in report["results"] if x["id"]=="layout.relation:no_overlap:figure:prop")
        self.assertEqual(relation(review)["state"],"fail")
        self.assertNotIn("joint_replan",review)
        # Near touching: the declared rounding intervals include a disjoint
        # situation as well; no proven contradiction with manual observation.
        r=observations(plan,{"figure":{"center_x":(.21,.001)},"prop":{"center_x":(.4099,.001)}})
        self.assertEqual(relation(review_frame(scene,r,measurements=config))["state"],"pass")

    def test_joint_observed_overlap_fails_even_if_each_axis_passes(self):
        scene = scene_for("女生在天台，全身")
        layout = scene["fields"]["layout"]["value"]
        layout["anchors"] = [{"id":"figure","label":"人物全身","role":"人物全身","subject":"a","box":[.1,.1,.2,.7],"keep":True},
                             {"id":"prop","label":"柱子","role":"建筑结构","box":[.32,.1,.2,.7],"keep":True}]
        layout["relations"] = [{"kind":"no_overlap","a":"figure","b":"prop"}]
        config = {"anchors": {k: {m:.03 for m in ("height_fraction","width_fraction","center_x","center_y")} for k in ("figure","prop")}}
        plan = frame_review_plan(scene, measurements=config)
        receipt = observations(plan, {"figure": {"center_x":.22}, "prop":{"center_x":.40}})
        review=review_frame(scene, receipt, measurements=config)
        rel = next(x for x in review["results"] if x["id"] == "layout.relation:no_overlap:figure:prop")
        self.assertEqual(rel["state"], "fail")
        self.assertFalse(review["production_ready"])
        replan=review["joint_replan"]
        self.assertEqual(replan["anchor"],"figure")
        self.assertAlmostEqual(replan["delta"][0],-.02)
        self.assertEqual(replan["delta"][1],0)
        self.assertEqual(replan["status"],"proposal_requires_acceptance_and_remeasurement")
        self.assertNotIn("correction_prompt",review)
        # A field lock cannot be overridden by a soft within-range proposal.
        scene["fields"]["layout"]["locked"]=True
        locked_plan=frame_review_plan(scene,measurements=config)
        locked_receipt=observations(locked_plan,{"figure":{"center_x":.22},"prop":{"center_x":.40}})
        locked=review_frame(scene,locked_receipt,measurements=config)
        self.assertNotIn("joint_replan",locked)
        self.assertFalse(locked["production_ready"])

    def test_correction_cannot_infringe_passed_non_overlap(self):
        scene = scene_for("女生在天台，全身")
        layout=scene["fields"]["layout"]["value"]
        layout["anchors"] = [{"id":"figure","label":"人物全身","role":"人物全身","subject":"a","box":[.1,.1,.2,.7],"keep":True},
                             {"id":"prop","label":"柱子","role":"建筑结构","box":[.32,.1,.2,.7],"keep":True}]
        layout["relations"]=[{"kind":"no_overlap","a":"figure","b":"prop"}]
        config={"anchors": {k: {m:.02 for m in ("height_fraction","width_fraction","center_x","center_y")} for k in ("figure","prop")}}
        plan=frame_review_plan(scene,measurements=config)
        receipt=observations(plan,{"figure":{"center_x":.11},"prop":{"center_x":.403}})
        # Observed figures are disjoint. Moving just figure center to its target
        # .20 brings its right edge up to .30, infringing the other
        # observed box's left edge .29, although its measured axes pass.
        for item in receipt["items"]:
            if item["id"]=="layout.measure:prop:width_fraction": item["measured"]=.22
            if item["id"]=="layout.measure:prop:center_x": item["measured"]=.40
        review=review_frame(scene,receipt,measurements=config)
        self.assertIn("measurement_review",review)
        self.assertNotIn("correction_prompt",review)

if __name__=="__main__":
    unittest.main()
