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

    def test_group_box_format_strict(self):
        s=create_portraits(RAIN)["options"][0]["scene"]
        with self.assertRaises(FrameReviewError):
            self.report(s,.7,.5,.55,[.1,-.1,.8,1.1])

if __name__=="__main__":unittest.main()
