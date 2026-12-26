"""Rounded manual observations yield goals, never a computed transform."""
import unittest
from ds.create import create_portraits
from ds.frame_review import frame_review_plan, review_frame

class RoundedFeedback(unittest.TestCase):
    def make(self, *, values=None, scope=None, locked=False, fail_anchor=True):
        scene=create_portraits("女生在玻璃温室，回眸，全身，人物占画高84%，4:5",count=1)["options"][0]["scene"]
        if locked:
            scene["fields"]["layout"]["locked"]=True
        measurements={"anchors":{"figure":{"height_fraction":.02,"center_x":.03}}}
        plan=frame_review_plan(scene,measurements=measurements)
        items=[]
        for req in plan["requirements"]:
            if req["kind"]=="anchor_measurement":
                metric=req["expected"]["metric"]
                value=(values or {"height_fraction":.91,"center_x":.10})[metric]
                items.append({"id":req["id"],"state":"fail","measured":value,"resolution":.01})
            elif req["kind"]=="anchor" and fail_anchor:
                row={"id":req["id"],"state":"fail","note":"完整轮廓，但画面位置与尺寸偏离"}
                if scope: row["failure_scope"]=scope
                items.append(row)
        return review_frame(scene,{"plan_id":plan["plan_id"],"items":items},measurements=measurements)
    def test_proven_directions_and_numeric_only(self):
        for fail_anchor in (True,False):
            with self.subTest(fail_anchor=fail_anchor):
                result=self.make(fail_anchor=fail_anchor)
                prompt=result["portrait_correction"]["prompt"]
                self.assertIn("缩小画面相对占高",prompt)
                self.assertIn("84%",prompt)
                self.assertIn("横向中心向右",prompt)
                self.assertNotIn("correction_prompt",result)
                self.assertTrue(result["portrait_correction"]["geometry_recheck_required"])
                self.assertFalse(result["pixel_analysis"])
    def test_overlap_no_direction(self):
        result=self.make(values={"height_fraction":.86,"center_x":.50})
        prompt=result["portrait_correction"]["prompt"]
        self.assertNotIn("缩小画面相对占高",prompt)
    def test_visibility_or_layout_lock_no_direction(self):
        for kw in ({"scope":"visibility"},{"scope":"unknown"},{"locked":True}):
            with self.subTest(kw=kw):
                result=self.make(**kw)
                self.assertNotIn("缩小画面相对占高",result["portrait_correction"]["prompt"])

    def test_coupled_landmark_reports_goal_not_independent_move(self):
        scene=create_portraits("女生在灯塔海边，全身，人物占画高35%",count=1)["options"][0]["scene"]
        plan=frame_review_plan(scene,measurements="figures")
        items=[]
        for req in plan["requirements"]:
            if req["kind"]=="anchor_measurement":
                exp=req["expected"]
                if exp["metric"]=="height_fraction":
                    items.append({"id":req["id"],"state":"fail","measured":.5,"resolution":.01})
                elif exp["metric"]=="center_x":
                    items.append({"id":req["id"],"state":"pass","measured":exp["target"],"resolution":.001})
        result=review_frame(scene,{"plan_id":plan["plan_id"],"items":items},measurements="figures")
        prompt=result["portrait_correction"]["prompt"]
        self.assertIn("计划目标35%",prompt)
        self.assertIn("不独立缩放或移动锚点",prompt)
        self.assertIn("已达标，继续保持在原允许区间",prompt)
        self.assertNotIn("缩小画面相对占高",prompt)
        self.assertNotIn("correction_prompt",result)

    def test_held_group_without_measurement_blocks_direction(self):
        scene=create_portraits("雨夜便利店门口，女生撑透明伞回头，霓虹反光，竖幅9:16，人物占画高84%",count=1)["options"][0]["scene"]
        plan=frame_review_plan(scene,measurements="figures")
        self.assertTrue(any(r["kind"]=="held_group" for r in plan["requirements"]))
        items=[{"id":r["id"],"state":"fail","measured":.70,"resolution":.01}
               for r in plan["requirements"] if r["kind"]=="anchor_measurement" and r["expected"]["metric"]=="height_fraction"]
        result=review_frame(scene,{"plan_id":plan["plan_id"],"items":items},measurements="figures")
        self.assertNotIn("correction_prompt",result)
        self.assertNotIn("portrait_correction",result)
