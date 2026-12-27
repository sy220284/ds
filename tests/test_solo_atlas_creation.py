"""Synthetic inputs for the single-person atlas and strict delivery."""
import unittest

from ds.create import create_portraits
from ds.goal_claims import figure_height_claims
from ds.goal_semantics import goal_literal_issues
from ds.compiler import compile_scene


def first(text):
    return create_portraits("一个女生在" + text)["options"][0]


def height(row):
    return row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3]


class SoloAtlasCreationTests(unittest.TestCase):
    def test_landmark_and_explicit_scale(self):
        person = first("海边灯塔旁，全身，人物为主")
        balanced = first("海边灯塔旁，环境人像")
        distant = first("海边灯塔旁，大远景，人物很小，环境为主")
        self.assertGreaterEqual(height(person), .8)
        self.assertGreater(height(person), height(balanced))
        self.assertLessEqual(height(distant), .25)
        self.assertEqual(person["scene"]["fields"]["layout"]["value"]["attention"][0], "figure")
        for phrase in ("人物占画面高度的85%", "人物占画面高度85％"):
            row = first("海边灯塔旁，全身，" + phrase)
            self.assertAlmostEqual(height(row), .85)
            self.assertTrue(compile_scene(row["scene"], delivery=True)["ok"])

    def test_scale_limits_and_question_scope(self):
        for goal in ("人物占画面高度的85%还是70％", "人物占画面高度的85%吗？"):
            self.assertIsNone(figure_height_claims({"goal":goal})[0].height)
        negative=figure_height_claims({"goal":"不要人物占画面高度的85%"})[0]
        self.assertIsNone(negative.height)
        self.assertEqual(negative.excluded_height,.85)
        self.assertFalse(figure_height_claims({"goal":"标牌写着“人物占画面高度的85%”"}))

    def test_old_prose_conflicts_fail_late_validation(self):
        scene = first("车站，半身")["scene"]
        for text in ("头肩近景", "特写", "人物占画面高度的85%"):
            scene["goal"] = "一个女生在车站，" + text
            self.assertIn("GOAL_LITERAL_CONFLICT", {i["code"] for i in goal_literal_issues(scene)})
            self.assertFalse(compile_scene(scene, delivery=True)["ok"])
        scene["goal"] = "一个女生在车站，垂直俯拍"
        scene["fields"]["camera.angle"]["value"] = "从远处略高的位置俯看"
        self.assertTrue(goal_literal_issues(scene))

    def test_top_down_not_distant_and_no_invented_eye_contact(self):
        for token in ("垂直顶拍", "垂直俯拍", "顶视"):
            row = first("车站，" + token)
            self.assertEqual(row["scene"]["fields"]["camera.angle"]["value"], token)
            self.assertGreater(height(row), .6)
            self.assertNotIn("视线：", row["prompt"])
            self.assertIn("视轴垂直向下", row["prompt"])

    def test_crops_location_and_side(self):
        row = first("花园，头肩近景")
        self.assertIn("头肩近景", row["prompt"])
        self.assertNotIn("腰部", row["prompt"])
        row = first("湖边，近景，左手轻轻拨开发丝")
        self.assertIn("左手轻轻拨开发丝", row["prompt"])
        row = first("长廊下，右侧大面积留白")
        x, _, width, _ = row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"]
        self.assertLessEqual(x + width, 2/3)
        self.assertGreater(height(row), .5)

    def test_local_light_and_focus(self):
        full = first("窗边，百叶窗硬光投影，光带避开眼睛")
        self.assertIn("全身", full["scene"]["fields"]["framing"]["value"])
        self.assertIn("百叶窗硬光投影；光带避开眼睛", full["prompt"])
        self.assertNotIn("窗缝亮带随面颊起伏", full["prompt"])
        row = first("窗边，半身，百叶窗硬光投影，光带避开眼睛")
        self.assertIn("窗缝亮带", row["prompt"])
        self.assertNotIn("窗缝亮带", first("窗边，半身，柔光")["prompt"])
        row = first("车站，剪影")
        self.assertIn("主体暗面", row["prompt"])
        self.assertGreater(height(row), .5)
        row = first("车站，近景，手里的钥匙清晰，脸在后面虚化")
        self.assertIn("持物手", row["prompt"])
        self.assertIn("后方脸部柔化", row["prompt"])
        self.assertNotIn("不持道具", row["prompt"])
