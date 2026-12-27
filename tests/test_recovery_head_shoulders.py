"""Actual near head/shoulder crop, never a renamed face box."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.goal_semantics import goal_literal_issues
from ds.frame_visibility import motion_part_visible


class RecoveryHeadShouldersTests(unittest.TestCase):
    def test_head_shoulders_fit_the_actual_canvas(self):
        heights={}
        for ratio in ("9:16","4:5","3:2"):
            row=create_portraits("女生在公园，头肩近景，"+ratio)["options"][0]
            scene=row["scene"]
            anchor=scene["fields"]["layout"]["value"]["anchors"][0]
            self.assertEqual(anchor["role"],"人物头肩")
            x,y,w,h=anchor["box"]
            heights[ratio]=h
            a,b=map(int,ratio.split(":"))
            self.assertAlmostEqual(w*a/b/h,.95)
            self.assertGreaterEqual(x,0)
            self.assertLessEqual(x+w,1)
            self.assertIn("保留头顶、双肩及上胸",row["prompt"])
            self.assertFalse(motion_part_visible(scene,"a","left_foot"))
            self.assertTrue(motion_part_visible(scene,"a","shoulders"))
        self.assertLess(heights["9:16"],heights["4:5"])

    def test_face_anchor_cannot_satisfy_head_shoulders_goal(self):
        row=create_portraits("女生在公园，头肩近景")["options"][0]
        scene=deepcopy(row["scene"])
        scene["fields"]["layout"]["value"]["anchors"][0]["role"]="面部"
        self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" and i.get("related_path")=="layout" for i in goal_literal_issues(scene)))
