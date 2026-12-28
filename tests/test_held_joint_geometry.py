"""Finite explicitly held objects are geometric groups, not inferred boxes."""
import unittest

from ds.create import create_portraits
from ds.frame_review import frame_review_plan, review_frame, FrameReviewError
from test_joint_geometry import observations


RAIN="雨夜便利店门口，女生撑透明伞回头，霓虹反光，竖幅9:16"

class HeldJointGeometryTests(unittest.TestCase):
    def test_umbrella_budget_is_prospective_and_author_target_is_unchanged(self):
        auto=create_portraits(RAIN)["options"][0]
        explicit=create_portraits(RAIN+"，人物占画高84%")["options"][0]
        self.assertLessEqual(auto["policy"]["planned_geometry"]["box"][3],.8)
        self.assertAlmostEqual(explicit["policy"]["planned_geometry"]["box"][3],.84)
        for row in (auto,explicit):
            group=row["policy"]["joint_geometry"]
            self.assertEqual(group["status"],"conditional")
            self.assertEqual(group["subject"],"a")
            self.assertIsNone(group["group_box"])
            self.assertEqual(group["members"],["figure","撑透明伞"])
        self.assertNotIn("joint_geometry",create_portraits("女生在天台，全身")["options"][0]["policy"])

    def report(self, scene, height, cx, cy, group_box=None):
        p=frame_review_plan(scene,measurements="figures")
        receipt=observations(p,{"figure":{"height_fraction":height,"center_x":cx,"center_y":cy}})
        group=next((r for r in p["requirements"] if r["kind"]=="held_group"),None)
        self.assertIsNotNone(group)
        item=next(i for i in receipt["items"] if i["id"]==group["id"])
        if group_box is not None:
            item["group_box"]=group_box
        else:
            item["state"]="unknown"
        return review_frame(scene,receipt,measurements="figures"),receipt

    def test_rain_measured_group_cannot_follow_numerical_person_target(self):
        s=create_portraits(RAIN+"，人物占画高84%")["options"][0]["scene"]
        # Manually estimated real baseline body/umbrella bounds; no pixel inference.
        r,_=self.report(s,.7177,.48034,.5526,[.13,.067,.77,.846])
        self.assertFalse(r["production_ready"])
        self.assertIn("measurement_review",r)
        self.assertNotIn("correction_prompt",r)
        self.assertIn("figure",r["measurement_review"])
        # Hard authored height must not be rewritten.
        self.assertNotIn("group_replan",r)

    def test_soft_group_conflict_returns_prospective_feasible_bound(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        # A large actual canopy union and low body would make the automatic
        # target impossible at its proposed center. No change applied.
        r,_=self.report(s,.60,.5,.61,[.05,.05,.9,.9])
        self.assertIn("measurement_review",r)
        self.assertNotIn("correction_prompt",r)
        self.assertLess(r["group_replan"]["max_height_at_proposed_center"],.76)
        self.assertIn("not_applied",r["group_replan"]["scope"])

    def test_ranged_height_joint_replan_does_not_escape_author_domain(self):
        scene=create_portraits(RAIN+"，人物占画高70%-80%")["options"][0]["scene"]
        r,_=self.report(scene,.60,.50,.61,[.05,.05,.90,.90])
        self.assertFalse(r["production_ready"])
        self.assertIn("measurement_review",r)
        self.assertNotIn("correction_prompt",r)
        # Even optimally placed, the observed union cannot reach a body
        # height of .70. Report no candidate instead of shrinking to .66.
        self.assertNotIn("group_replan",r)

    def test_missing_group_requires_remeasure_not_unsafe_scale(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        r,_=self.report(s,.67,.5,.55)
        self.assertFalse(r["production_ready"])
        self.assertIn("measurement_review",r)
        self.assertNotIn("correction_prompt",r)

    def test_feasible_group_translation_remains_actionable(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        box=s["fields"]["layout"]["value"]["anchors"][0]["box"]
        target_y=box[1]+box[3]/2
        target_x=box[0]+box[2]/2
        r,_=self.report(s,box[3],target_x-.07,target_y,[.20,.10,.65,.85])
        self.assertIn("correction_prompt",r)
        self.assertNotIn("measurement_review",r)
        self.assertFalse(r["production_ready"])

    def test_group_observation_cannot_omit_measured_body(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        r,_=self.report(s,.7,.5,.55,[.4,.5,.2,.1])
        self.assertIn("measurement_review",r)
        self.assertFalse(r["production_ready"])
        self.assertNotIn("correction_prompt",r)

    def test_rounded_body_still_has_to_fit_inside_observed_union(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        plan=frame_review_plan(s,measurements="figures")
        metrics={r["expected"]["metric"]:(r["expected"]["target"],.0001)
                 for r in plan["requirements"] if r["kind"]=="anchor_measurement"}
        receipt=observations(plan,{"figure":metrics})
        group=next(i for i in receipt["items"] if i["id"]=="layout.held_group:figure")
        for box in ([.01,.01,.1,.1],[.36,.4,.3,.2]):
            with self.subTest(box=box):
                group["group_box"]=box
                result=review_frame(s,receipt,measurements="figures")
                self.assertFalse(result["production_ready"],result["counts"])
                self.assertNotIn("correction_prompt",result)
                row=next(r for r in result["results"] if r["kind"]=="held_group")
                self.assertEqual(row["state"],"fail")
                self.assertIn("未包含",row["geometry_evidence"])

    def test_rounded_union_compatibility_uses_possible_not_nominal_rectangle(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        plan=frame_review_plan(s,measurements="figures")
        targets={r["expected"]["metric"]:r["expected"]["target"]
                 for r in plan["requirements"] if r["kind"]=="anchor_measurement"}
        rounded={key:(value,.0001) for key,value in targets.items()}
        upper=targets["center_y"]-targets["height_fraction"]/2
        # This union begins just below the nominal top edge. Actual
        # independently rounded center and height have a feasible placement
        # within it; the exact measurement, unlike the rounded one, does not.
        edge_box=[.04,upper+.00002,.92,targets["height_fraction"]+.005]
        for box in ([.04,.02,.92,.95],edge_box):
            with self.subTest(box=box):
                receipt=observations(plan,{"figure":rounded})
                group=next(i for i in receipt["items"] if i["id"]=="layout.held_group:figure")
                group["group_box"]=box
                result=review_frame(s,receipt,measurements="figures")
                self.assertTrue(result["production_ready"],result.get("measurement_review"))
                self.assertNotIn("correction_prompt",result)
        exact=observations(plan,{"figure":targets})
        next(i for i in exact["items"] if i["id"]=="layout.held_group:figure")["group_box"]=edge_box
        self.assertFalse(review_frame(s,exact,measurements="figures")["production_ready"])

    def test_measured_height_does_not_require_center_for_union_size_check(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        config={"anchors":{"figure":{"height_fraction":.02}}}
        plan=frame_review_plan(s,measurements=config)
        target=next(r["expected"]["target"] for r in plan["requirements"] if r["kind"]=="anchor_measurement")
        for measurement in (target,(target,.0001)):
            receipt=observations(plan,{"figure":{"height_fraction":measurement}})
            group=next(i for i in receipt["items"] if i["id"]=="layout.held_group:figure")
            for box,ready in (([.2,.4,.6,.2],False),([.04,.03,.92,.94],True)):
                with self.subTest(measurement=measurement,box=box):
                    group["group_box"]=box
                    result=review_frame(s,receipt,measurements=config)
                    self.assertEqual(result["production_ready"],ready,result["counts"])
                    self.assertNotIn("correction_prompt",result)

    def test_measured_area_limits_union_even_with_missing_width_and_height(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        for metrics,box in (
            ({"area_fraction":.02},[.2,.4,.6,.2]),  # group area itself too small
            ({"area_fraction":.02,"center_x":.02},[.49,.02,.49,.96]),  # center near edge
        ):
            config={"anchors":{"figure":metrics}}
            plan=frame_review_plan(s,measurements=config)
            targets={r["expected"]["metric"]:r["expected"]["target"]
                     for r in plan["requirements"] if r["kind"]=="anchor_measurement"}
            for rounded in (False,True):
                observed={k:(v,.0001) if rounded else v for k,v in targets.items()}
                receipt=observations(plan,{"figure":observed})
                group=next(i for i in receipt["items"] if i["id"]=="layout.held_group:figure")
                for union,ready in ((box,False),([.04,.03,.92,.94],True)):
                    with self.subTest(metrics=metrics,rounded=rounded,union=union):
                        group["group_box"]=union
                        result=review_frame(s,receipt,measurements=config)
                        self.assertEqual(result["production_ready"],ready,result["counts"])
                        self.assertNotIn("correction_prompt",result)

    def test_group_box_format_strict(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        with self.assertRaises(FrameReviewError):
            self.report(s,.7,.5,.55,[.1,-.1,.8,1.1])

if __name__=="__main__":unittest.main()
