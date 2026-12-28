"""Typed source-number controls extend existing independent axes, not prose guesses."""
import unittest
from fractions import Fraction
from ds.intent_planner import plan_intent, PlanError
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.goal_claims import goal_claims, figure_height_claims
from ds.shot_semantics import camera_axes, frame_axes
from ds.workflow import WorkflowError, revise_scene

class NumericControlP2Tests(unittest.TestCase):
    def assert_ready(self, brief):
        report=create_portraits(brief)
        self.assertEqual(report["delivery_status"],"ready",report.get("questions"))
        scene=report["options"][0]["scene"]
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])
        self.assertTrue(all(brief[c.start:c.end]==c.token for c in goal_claims(scene)))
        return scene

    def test_declared_aspect_expressions_use_same_exact_ratio(self):
        for phrase,ratio in (("3比4竖构图","3:4"),("竖版宽高比0.8","4:5"),
                             ("照片长边是短边的1.5倍，竖版","2:3"),
                             ("照片长边是短边的1.5倍，横版","3:2"),
                             ("画幅三比二，横构图","3:2")):
            with self.subTest(phrase=phrase):
                brief="女生在公园，全身，"+phrase
                scene=self.assert_ready(brief)
                self.assertEqual(scene["fields"]["aspect_ratio"]["value"],ratio)
                claim=next(c for c in goal_claims(scene) if c.path=="aspect_ratio")
                self.assertEqual(claim.token,phrase)
                self.assertEqual(claim.value,ratio)
                if phrase.startswith("照片长边") or "宽高比" in phrase:
                    # A draft may be revised directly; a generated layout
                    # remains protected by the existing reframe workflow.
                    draft=plan_intent(brief,_include_choices=False)["candidates"][0]["scene"]
                    edited=revise_scene(draft,{"aspect_ratio":"9:16"})
                    self.assertEqual(edited["fields"]["aspect_ratio"]["value"],"9:16")
                    self.assertEqual(next(c.value for c in goal_claims(edited) if c.path=="aspect_ratio"),"9:16")

    def test_unbound_ratio_and_wrong_direction_are_not_ready(self):
        for phrase in ("照片长边是短边的1.5倍", "竖版宽高比1.25", "3比4横构图"):
            with self.subTest(phrase=phrase):
                brief="女生在公园，全身，"+phrase
                try:
                    result=create_portraits(brief)
                except (WorkflowError, PlanError):
                    continue
                self.assertNotEqual(result["delivery_status"],"ready")

    def test_physical_and_equivalent_lens_units_are_independently_bound(self):
        brief="女生在公园，成像用实际焦距35毫米，等效焦距50毫米；机位平视，横幅16:9。"
        scene=self.assert_ready(brief)
        self.assertEqual(scene["fields"]["camera.lens_mm"]["value"],35)
        self.assertEqual(scene["fields"]["camera.equivalent_focal_mm"]["value"],50)
        for expression in ("镜头等效五十毫米","等效焦距５０ｍｍ","等效焦距５０毫米"):
            with self.subTest(expression=expression):
                other=self.assert_ready("女生在公园，全身，"+expression)
                self.assertEqual(other["fields"]["camera.equivalent_focal_mm"]["value"],50)
                self.assertNotIn("camera.lens_mm",other["fields"])

    def test_exact_figure_height_variants_and_context_owner(self):
        for phrase in ("身高所占画面高度的百分之七十五","占画面高度75％"):
            with self.subTest(phrase=phrase):
                brief="女生在公园，"+phrase+"，全身"
                claim=figure_height_claims({"goal":brief})[0]
                self.assertEqual(claim.constraint.lower,Fraction(3,4))
                self.assertEqual(claim.text,phrase)
                scene=self.assert_ready(brief)
                self.assertAlmostEqual(scene["fields"]["layout"]["value"]["anchors"][0]["box"][3],.75)
        self.assertFalse(figure_height_claims({"goal":"女生在公园，背景墙，占画面高度75％"}))
        self.assertFalse(figure_height_claims({"goal":"女生在公园，旧牌写着“占画面高度75％”"}))
        approximate=figure_height_claims({"goal":"女生在公园，人物约占画面高八成半"})[0]
        self.assertEqual(approximate.constraint.operator,"approx")
        self.assertEqual(approximate.constraint.lower,Fraction(17,20))
        self.assertIsNone(approximate.height)
        report=create_portraits("女生在公园，人物约占画面高八成半",count=1)
        self.assertEqual(report["delivery_status"],"ready")
        self.assertAlmostEqual(report["options"][0]["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3],.85)


    def test_camera_and_body_aliases_remain_exact_independent_axes(self):
        for phrase,height,direction,degrees,body in (
            ("全身照，相机与人物腰部齐高，镜头朝上拍","腰","up",None,"full"),
            ("全身人像，低角度，视轴向上","低","up",None,"full"),
            ("取膝盖以上，机位比眼睛略高，镜头向下倾斜十度","略高于眼","down",10,"three_quarter"),
        ):
            with self.subTest(phrase=phrase):
                scene=self.assert_ready("女生在公园，"+phrase)
                a=camera_axes(scene["fields"]["camera.angle"]["value"])
                self.assertEqual((a.height,a.direction,a.degrees),(height,direction,degrees))
                self.assertEqual(frame_axes(scene["fields"]["framing"]["value"]).body,body)

if __name__ == "__main__":
    unittest.main()
