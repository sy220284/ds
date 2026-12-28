"""Author scale bounds constrain a feasible design without inventing a point claim."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.goal_claims import figure_height_claims
from ds.goal_semantics import goal_literal_issues
from ds.figure_scale import full_figure
from ds.workflow import WorkflowError
from ds.planned_visual_geometry import anchor_metrics

class JointHeightRangeTests(unittest.TestCase):
    def create(self, brief):
        r=create_portraits(brief,count=3)
        self.assertEqual(r["delivery_status"],"ready",r.get("questions"))
        self.assertIsNone(r["policy"]["exact_scale"])
        for row in r["options"]:
            sc=row["scene"]
            self.assertEqual(sc["goal"],brief)
            layout=sc["fields"]["layout"]["value"]
            a=next(a for a in layout["anchors"] if a.get("subject"))
            self.assertTrue(full_figure(a))
            x,y,w,h=a["box"]
            self.assertGreaterEqual(x,-1e-9)
            self.assertGreaterEqual(y,.01-1e-9)
            self.assertLessEqual(x+w,1+1e-9)
            self.assertLessEqual(y+h,.99+1e-9)
            self.assertTrue(compile_scene(sc,delivery=True)["ok"])
            self.assertIn("height_constraint_solution",row["policy"])
            self.assertTrue(all(c.text in row["prompt"] for c in figure_height_claims(sc) if c.height is None))
            self.assertAlmostEqual(row["policy"]["height_constraint_solution"]["planned_height"],h)
        return r

    def test_author_interval_is_preserved_and_complete_geometry_fits(self):
        b="女生在公园，全身，人物占画高七成至八成"
        r=self.create(b)
        for row in r["options"]:
            self.assertTrue(.70-1e-9<=row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3]<=.80+1e-9)
            self.assertEqual(row["prompt"].count("人物占画高七成至八成"),1)
            a=row["scene"]["fields"]["layout"]["value"]["anchors"][0]
            bounds=anchor_metrics(a,row["scene"])["height_fraction"]["hard_bounds"]
            self.assertGreaterEqual(bounds[0],.70-1e-9)
            self.assertLessEqual(bounds[1],.80+1e-9)
        self.assertIsNone(figure_height_claims({"goal":b})[0].height)

    def test_review_uses_author_bound_and_rejects_measurement_outside(self):
        r=self.create("女生在公园，全身，人物占画高70%-80%")
        scene=r["options"][0]["scene"]
        a=scene["fields"]["layout"]["value"]["anchors"][0]
        from ds.frame_measurements import requirements,evaluate
        metrics=anchor_metrics(a,scene)
        req=next(x for x in requirements({"anchors":{a["id"]:metrics}},{a["id"]:a},scene=scene)
                 if x["expected"]["metric"]=="height_fraction")
        self.assertEqual(req["expected"]["hard_bounds"],[.70,.80])
        self.assertEqual(evaluate({"state":"pass","measured":.805},req)["state"],"fail")

    def test_footwear_edge_is_preserved_by_complete_scale_and_scope_guard(self):
        brief="海滩一位女游客，人物占画面高度七成到八成，保留鞋尖，4:5竖幅。"
        scene=self.create(brief)["options"][0]["scene"]
        changed=deepcopy(scene)
        changed["fields"]["framing"]["value"]="半身"
        self.assertTrue(any(i["code"]=="GOAL_LITERAL_SCOPE_CONFLICT" for i in goal_literal_issues(changed)))

    def test_joint_open_bounds_and_exclusions_stay_inside_author_domain(self):
        b="女生在公园，全身，人物占画高大于70%，人物占画高不超过85%，不要人物占画高80%-83%"
        r=self.create(b)
        self.assertTrue(all(.70<row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3]<=.85+1e-9 and not .80<=row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3]<=.83 for row in r["options"]))
        excluded=self.create("女生在公园，全身，人物占画高至少10%，不要人物占画高84%")
        self.assertTrue(all(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3]>=.5 and abs(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3]-.84)>.0050001 for row in excluded["options"]))

    def test_fit_wide_pose_chooses_smaller_feasible_height_inside_interval(self):
        r=self.create("女生在公园，侧躺，全身，9:16，人物占画高15%-40%")
        for row in r["options"]:
            x,y,w,h=row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"]
            self.assertTrue(.15<=h<=.4)
            self.assertAlmostEqual(w/h,2.4/(9/16))
        with self.assertRaises(WorkflowError):
            create_portraits("女生在公园，侧躺，全身，9:16，人物占画高40%-60%")

    def test_empty_intersection_crop_and_unsupported_approximation_reject(self):
        for brief in (
            "女生在公园，全身，人物占画高至少90%，人物占画高不超过80%",
            "女生在公园，全身，人物占画高85%，人物占画高60%-70%",
            "女生在公园，半身，人物占画高70%-80%",
            "女生在公园，全身，人物约占画高85%",
            "女生在公园，全身，人物占画高85%或90%",
        ):
            with self.subTest(brief=brief):
                with self.assertRaises(WorkflowError):
                    create_portraits(brief)

    def test_strict_replay_rejects_wrong_or_unwitnessed_height(self):
        scene=self.create("女生在公园，全身，人物占画高60%-80%")["options"][0]["scene"]
        for changed in ("wrong","partial","missing"):
            with self.subTest(changed=changed):
                sc=deepcopy(scene)
                if changed=="missing":
                    sc["fields"].pop("layout")
                elif changed=="partial":
                    sc["fields"]["layout"]["value"]["anchors"][0].update(role="人物上半身",label="人物上半身")
                else:
                    sc["fields"]["layout"]["value"]["anchors"][0]["box"]=[.3,.25,.3,.50]
                self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" for i in goal_literal_issues(sc)))

    def test_imported_scene_must_witness_joint_intersection_not_independent_tolerances(self):
        scene=create_portraits("女生在公园，全身，人物占画高84.9%")["options"][0]["scene"]
        scene["goal"]="女生在公园，全身，人物占画高85%，人物占画高不超过84.9%"
        self.assertFalse(compile_scene(scene,delivery=True)["ok"])
        self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" for i in goal_literal_issues(scene)))

    def test_explicit_small_constraint_authorizes_small_but_lower_bound_does_not(self):
        r=self.create("女生在公园，全身，人物占画高10%-20%")
        self.assertTrue(all(.10<=row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3]<=.20 for row in r["options"]))
        r=self.create("女生在公园，全身，人物占画高至少10%")
        self.assertTrue(all(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3]>=.5 for row in r["options"]))
        exact=create_portraits("女生在公园，全身，人物占画高85%")
        self.assertEqual(exact["policy"]["exact_scale"],.85)
        self.assertAlmostEqual(exact["options"][0]["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3],.85)

if __name__=="__main__":
    unittest.main()
