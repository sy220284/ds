"""Default portraits do not turn into distant scale markers for diversity."""
import unittest
from ds.create import create_portraits
from ds.figure_scale import full_figure

class DefaultPortraitSpacingTests(unittest.TestCase):
    def test_automatic_portrait_alternatives_keep_readable_people(self):
        for brief in ("女生在温室花园，4:5","女生在窗边，横幅3:2","女生在海边灯塔旁，9:16","女生在车站","女生在公园，坐姿","女生在广场，跳跃"):
            with self.subTest(brief=brief):
                report=create_portraits(brief,count=8)
                self.assertTrue(report["options"])
                for row in report["options"]:
                    figure=next(a for a in row["scene"]["fields"]["layout"]["value"]["anchors"] if a.get("subject"))
                    if full_figure(figure):
                        self.assertGreaterEqual(figure["box"][3],.50,row["id"])
    def test_explicit_distant_small_and_empty_space_remain_available(self):
        for brief in ("女生在海边灯塔旁，远景，4:5","女生在海边，人物占画面高度15%，4:5","女生在海边，构图：大面积留白，4:5"):
            with self.subTest(brief=brief):
                report=create_portraits(brief,count=3)
                self.assertTrue(report["options"])
                self.assertTrue(any(row["policy"]["planned_geometry"]["box"][3]<.50 for row in report["options"]))
