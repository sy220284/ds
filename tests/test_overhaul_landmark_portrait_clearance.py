"""Joint single-landmark portrait keeps readability and comfortable side space."""
import unittest

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.atlas_scene_plan import landmark_figure_height

class LandmarkPortraitClearanceTests(unittest.TestCase):
    def test_implicit_landmark_column_moves_not_subject_height(self):
        for brief,landmark in (("女生在海边灯塔旁，全身，人物为主","灯塔"),
                               ("女生在钟楼旁，全身，人物为主","钟楼")):
            report=create_portraits(brief,count=5)
            self.assertEqual(report["delivery_status"],"ready")
            portraits=[o for o in report["options"] if "/portrait-" in o["id"]]
            self.assertEqual(len(portraits),2,brief)
            for row in portraits:
                scene=row["scene"];layout=scene["fields"]["layout"]["value"]
                person,tower=layout["anchors"]; x,y,w,h=person["box"]
                self.assertEqual(layout["attention"][0],"figure")
                self.assertGreaterEqual(min(x,1-x-w),.06-1e-8,brief)
                self.assertAlmostEqual(h,round(landmark_figure_height("portrait",9/16,landmark),4))
                self.assertTrue(person["keep"] and tower["keep"])
                self.assertGreaterEqual(tower["box"][3],.22)
                self.assertTrue(x+w<=tower["box"][0]+1e-8 or tower["box"][0]+tower["box"][2]<=x+1e-8)
                self.assertNotIn("肩臂与画边之间仅留极窄空隙",row["prompt"])
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_explicit_fixed_thirds_not_altered(self):
        r=create_portraits("女生在海边灯塔旁，全身，人物为主，三分构图",count=3)
        self.assertEqual(r["delivery_status"],"ready")
        for row in r["options"]:
            f=row["scene"]["fields"];x,y,w,h=f["layout"]["value"]["anchors"][0]["box"]
            self.assertLess(min(abs(x+w/2-1/3),abs(x+w/2-2/3)),1e-8)
            self.assertEqual(f["composition"]["value"],"三分构图")
