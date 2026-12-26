import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.frame_review import frame_review_plan
from ds.workflow import WorkflowError

TEXT="女生站在教堂和钟楼之间，远景，横幅16:9"

class MultiLandmarkGeometryTests(unittest.TestCase):
    def test_two_declared_landmarks_separate_visible_regions(self):
        row=create_portraits(TEXT,count=3)["options"][0]
        layout=row["scene"]["fields"]["layout"]["value"]
        self.assertEqual([a["label"] for a in layout["anchors"] if a["role"]=="地标完整可辨"], ["教堂","钟楼"])
        self.assertEqual(len(layout["relations"]),3)
        self.assertTrue(all(r["kind"]=="no_overlap" for r in layout["relations"]))
        self.assertIn("教堂：画面偏左",row["prompt"])
        self.assertIn("钟楼：画面偏右",row["prompt"])
        self.assertEqual(row["prompt"].count("地标完整轮廓"),2)
        for relation in layout["relations"]:
            labels={a["id"]:a["label"] for a in layout["anchors"]}
            self.assertIn(f'{labels[relation["a"]]}和{labels[relation["b"]]}轮廓不重叠',row["prompt"])
        self.assertIn("landmark-2",row["policy"]["review_measurements"]["anchors"])
        ids={r["id"] for r in frame_review_plan(row["scene"])["requirements"]}
        self.assertIn("shot.landmark:landmark",ids);self.assertIn("shot.landmark:landmark-2",ids)

    def test_infeasible_tall_canvas_refuses_instead_of_dropping_landmark(self):
        narrow=create_portraits(TEXT.replace("横幅16:9","竖幅9:16"),count=3)
        # The smaller-body high-right option admits both; no silent dropping.
        self.assertTrue(all(len(r["scene"]["fields"]["layout"]["value"]["anchors"])==3 for r in narrow["options"]))
        with self.assertRaises(WorkflowError) as e:
            create_portraits(TEXT.replace("横幅16:9","竖幅1:3"),count=3)
        self.assertIn("shot_landmark_space",{x["reason"] for x in e.exception.details["excluded"]})

    def test_three_types_require_explicit_redesign(self):
        with self.assertRaises(WorkflowError) as e:
            create_portraits("女生站在教堂、钟楼和城堡之间，远景，横幅16:9",count=3)
        self.assertIn("shot_landmark_space",{x["reason"] for x in e.exception.details["excluded"]})

    def test_change_carrier_does_not_leave_stale_joint_plan(self):
        scene=create_portraits(TEXT)["options"][0]["scene"]
        scene["fields"]["scene"]["value"]=scene["fields"]["scene"]["value"].replace("钟楼","城堡")
        bad=compile_scene(scene,delivery=True)
        self.assertIn("SHOT_LANDMARK_CARRIER_CHANGED",{i["code"] for i in bad["issues"]})

if __name__=="__main__":unittest.main()
