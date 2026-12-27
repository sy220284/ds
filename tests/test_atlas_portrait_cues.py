"""Synthetic briefs with independent position, rotation, lighting and motion."""
import unittest

from ds.create import create_portraits
from ds.goal_semantics import goal_literal_issues
from ds.intent_planner import _parse_text, PlanError
from ds.optics import declared_pitch, explicit_pitch_conflict
from ds.visual_director import build_visual_director


def first(brief):
    result = create_portraits("一个女生在" + brief)
    if result["delivery_status"] != "ready":
        raise AssertionError(result["questions"])
    return result["options"][0]


class PortraitCuesTests(unittest.TestCase):
    def test_camera_height_is_not_pitch(self):
        for height in ("低机位", "高机位", "机位与腰部等高", "胸高机位"):
            self.assertIsNone(declared_pitch({"status":"specified", "value":height}))
            for brief in (height + "，镜头水平", "镜头水平，" + height, height + "保持镜头水平"):
                fields = _parse_text(brief, ["a"])["fields"]
                self.assertEqual(declared_pitch(fields["camera.angle"]), ("level", 0., None))
                self.assertTrue(explicit_pitch_conflict(fields, 10))
                self.assertTrue(explicit_pitch_conflict(fields, -10))
                self.assertFalse(explicit_pitch_conflict(fields, 0))
        with self.assertRaises(PlanError):
            first("车站，低机位，仰拍，镜头水平")

    def test_height_and_level_are_preserved_on_delivery(self):
        row = first("车站，机位与腰部等高，镜头水平，全身")
        self.assertIn("腰高机位，镜头水平", row["prompt"])
        self.assertIn("垂直线平行", row["prompt"])
        row["scene"]["fields"]["camera.angle"]["value"] = "胸高机位，镜头水平"
        self.assertIn("GOAL_LITERAL_CONFLICT", {i["code"] for i in goal_literal_issues(row["scene"])})

    def test_named_lights_describe_the_face_not_the_room(self):
        for name, mark in (("伦勃朗光", "三角亮面"), ("蝴蝶光", "鼻下短影"), ("负补光", "暗侧环境反光"),
                           ("正面柔光", "两颊受光接近"), ("侧光分割", "沿鼻梁"), ("右侧逆光", "断续出现")):
            row = first("窗边，" + name + "，半身")
            self.assertEqual(row["scene"]["fields"]["light"]["value"], name)
            self.assertIn(mark, row["prompt"])
            self.assertNotIn("窗光从侧前方照入", row["prompt"])
            relations = build_visual_director(row["scene"])["relations"]
            self.assertTrue(any(mark in (r["cue"] or "") and r["observation"] for r in relations))
            self.assertFalse(any(r["observation"] in row["prompt"] for r in relations if r["observation"]))

    def test_light_scope(self):
        for phrase in ("不要蝴蝶光", "伦勃朗光？", "墙上写着“负补光”"):
            self.assertNotIn("light", _parse_text(phrase, ["a"])["fields"])
        with self.assertRaisesRegex(PlanError, "剪影"):
            first("窗边，伦勃朗光，人物剪影")
        self.assertNotIn("三角亮面", first("窗边，全身，伦勃朗光")["prompt"])
        self.assertNotIn("三角亮面", first("窗边，半身，正侧面，伦勃朗光")["prompt"])

    def test_profile_and_overhead(self):
        # Facial-profile cues require a readable facial crop, but asking for
        # head rotation alone must not silently change the new full-frame default.
        complete = first("海边，正侧面，侧光")
        self.assertIn("/portrait-", complete["id"])
        self.assertIn("头颈姿态：正侧面", complete["prompt"])
        self.assertIn("从头到脚入画", complete["prompt"])
        side = first("海边，正侧面，侧光，半身")
        self.assertIn("waist-", side["id"])
        self.assertIn("鼻尖前留出空隙", side["prompt"])
        top = first("车站，垂直俯拍，头顶朝向镜头，半身")
        self.assertIn("waist-", top["id"])
        self.assertNotIn("视线：", top["prompt"])
        self.assertIn("视轴垂直向下", top["prompt"])

    def test_ground_margin_survives_replay(self):
        row = first("玻璃车站，广角环境人像，全身，鞋底下留出地面")
        self.assertIn("头和脚避开画幅角落", row["prompt"])
        scene = row["scene"]
        box = scene["fields"]["layout"]["value"]["anchors"][0]["box"]
        self.assertLess(box[1] + box[3], 1)
        box[1] = 1 - box[3]
        self.assertIn("PORTRAIT_CROP", {i["code"] for i in goal_literal_issues(scene)})

    def test_crosswind_checked_on_creation_and_replay(self):
        row = first("海边，风从左吹向右，头发和裙摆向右飘")
        self.assertIn("细发梢先向右扬起，裙摆同向稍滞后", row["prompt"])
        scene = row["scene"]
        scene["fields"]["motion"]["value"] = "头发和裙摆向左飘"
        scene["goal"] = "一个女生在海边"
        self.assertIn("GOAL_LITERAL_CONFLICT", {i["code"] for i in goal_literal_issues(scene)})
        with self.assertRaisesRegex(PlanError, "风向"):
            first("海边，风从右吹向左，头发和裙摆向右飘")
        self.assertFalse(_parse_text("风从右吹向左，标语“头发和裙摆向右飘”", ["a"])["conflicts"])

    def test_pitch_is_visible_without_inventing_gaze(self):
        for view, cue in (("低机位仰拍，全身", "控制鼻底"), ("高机位俯拍，半身", "头顶与肩面")):
            row = first("车站，" + view)
            self.assertIn(cue, row["prompt"])
            self.assertNotIn("看向镜头", row["prompt"])

    def test_distant_environment_and_silhouette(self):
        scene = first("海边灯塔旁，大远景，人物很小，环境为主")["scene"]
        box = scene["fields"]["layout"]["value"]["anchors"][0]["box"]
        self.assertLessEqual(box[3], .25)
        box[3] = .4
        self.assertIn("PORTRAIT_CROP", {i["code"] for i in goal_literal_issues(scene)})
        row = first("海边灯塔旁，侧脸剪影，夕阳逆光，脸部没有细节")
        self.assertIn("脸部没有细节", row["prompt"])
        self.assertNotIn("视线附近", row["prompt"])

    def test_crop_and_motion_context(self):
        with self.assertRaisesRegex(PlanError, "裁切无法同时展示头发与裙摆"):
            first("海边，风从左吹向右，头发和裙摆向右飘，半身")
        for extra in ("正在转身", "阵风", "奔跑"):
            parsed = _parse_text("风从左吹向右，头发和裙摆向左飘，" + extra, ["a"])
            self.assertFalse(parsed["conflicts"])
        self.assertNotIn("light", _parse_text("脸部没有细节", ["a"])["fields"])
