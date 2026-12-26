"""An author's face-height interval constrains, but does not replace, review tolerance."""
import unittest
from ds.create import create_portraits
from ds.frame_review import frame_review_plan, review_frame, FrameReviewError

class AuthorFaceMeasureBoundsTests(unittest.TestCase):
    def setUp(self):
        self.row=create_portraits("女生在窗边，面部特写，面部占画高55–60%")["options"][0]
        self.s=self.row["scene"]
        self.id="layout.measure:figure:height_fraction"

    def review(self, config, value, resolution=None):
        plan=frame_review_plan(self.s,measurements=config)
        item={"id":self.id,"state":"pass","measured":value}
        if resolution is not None:item["resolution"]=resolution
        result=review_frame(self.s,{"plan_id":plan["plan_id"],"items":[item]},measurements=config)
        return next(r for r in result["results"] if r["id"]==self.id)

    def test_candidate_hard_range_not_symmetric_zero_or_relaxed(self):
        config=self.row["policy"]["review_measurements"]
        self.assertEqual(config["anchors"]["figure"]["height_fraction"],{"tolerance":.05,"hard_bounds":[.55,.60]})
        self.assertEqual(self.review(config,.58)["state"],"pass")
        self.assertEqual(self.review(config,.6)["state"],"pass")
        self.assertEqual(self.review(config,.62)["state"],"fail")
        self.assertEqual(self.review(config,.60,.001)["state"],"unknown")

    def test_scalar_measure_policy_does_not_bypass_author_range(self):
        config={"anchors":{"figure":{"height_fraction":.2}}}
        self.assertEqual(self.review(config,.58)["state"],"pass")
        r=self.review(config,.62)
        self.assertEqual(r["state"],"fail")
        self.assertEqual(r["expected"]["hard_bounds"],[.55,.60])

    def test_report_cannot_forge_or_widen_author_range(self):
        for bounds in ([.4,.8],[.56,.60],[],[True,.60]):
            config={"anchors":{"figure":{"height_fraction":{"tolerance":.05,"hard_bounds":bounds}}}}
            with self.assertRaises(FrameReviewError):
                frame_review_plan(self.s,measurements=config)
        ordinary=create_portraits("女生在窗边，面部特写")["options"][0]["scene"]
        config={"anchors":{"figure":{"height_fraction":{"tolerance":.05,"hard_bounds":[.55,.65]}}}}
        with self.assertRaises(FrameReviewError):
            frame_review_plan(ordinary,measurements=config)

if __name__=="__main__":unittest.main()
