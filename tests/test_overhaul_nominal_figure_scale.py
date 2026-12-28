"""Approximation is an authored target, never a fabricated tolerance."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.goal_claims import figure_height_claims
from ds.composition_policy import classify_scene
from ds.planned_visual_geometry import author_height_bounds
from ds.workflow import WorkflowError

class NominalFigureScaleTests(unittest.TestCase):
    def test_nominal_approximation_can_use_actual_feasible_box(self):
        brief="一位女生在海岸，镜头与地面平行，相机架在离地80厘米处，人物约占画面高八成半。"
        r=create_portraits(brief,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        o=r["options"][0]; s=o["scene"]
        claim=figure_height_claims(s)[0]
        self.assertIsNone(claim.height)
        self.assertEqual(claim.constraint.operator,"approx")
        a=s["fields"]["layout"]["value"]["anchors"][0]
        self.assertAlmostEqual(a["box"][3],.85)
        policy=classify_scene(s)
        self.assertIsNone(policy["exact_scale"])
        self.assertEqual(policy["height_domain_scope"],"nominal_design_point_not_author_interval")
        self.assertIsNone(author_height_bounds(s,a))
        self.assertIn("人物约占画面高八成半",o["prompt"])
        changed=deepcopy(s)
        changed["fields"]["layout"]["value"]["anchors"][0]["box"][3]=.75
        self.assertFalse(compile_scene(changed,strict=True)["ok"])
    def test_hard_range_stays_distinct_from_nominal_design(self):
        r=create_portraits("女生在公园，全身，人物约占画高85%，人物占画高80%-90%",count=1)
        self.assertEqual(r["delivery_status"],"ready")
        s=r["options"][0]["scene"]
        a=s["fields"]["layout"]["value"]["anchors"][0]
        self.assertAlmostEqual(a["box"][3],.85)
        self.assertEqual(author_height_bounds(s,a),[.8,.9])
    def test_ambiguous_and_physically_infeasible_remain_unadmitted(self):
        for b in ("女生在公园，全身，人物约占画高85%或90%",
                  "女生在公园，半身，人物约占画高85%",
                  "女生在公园，侧躺，全身，9:16，人物约占画高85%",
                  "女生在公园，全身，人物约占画高85%，人物占画高不超过60%"):
            with self.subTest(b=b):
                with self.assertRaises(WorkflowError):
                    create_portraits(b)
