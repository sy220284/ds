"""Solo motion, visible crops and strict delivery replay."""
import unittest
from copy import deepcopy

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.frame_coordination import require_coordination
from ds.frame_review import frame_review_plan, review_frame
from ds.intent_planner import plan_intent
from ds.render.render_service import prepare_render_prompt
from ds.workflow import WorkflowError


def make(s):
    return create_portraits("女生在天台，"+s)["options"][0]


def problems(scene):
    return {i["code"] for i in compile_scene(scene, delivery=True)["issues"] if i["severity"] == "error"}


class PortraitMotion(unittest.TestCase):
    def test_proportions_in_create_and_replay(self):
        for s in ("全身，人物占画高85%，面部占画高25%", "全身，人物占高85%，脸占画高22–28%",
                  "全身，七头身，人物占画高85%，头部占画高18%"):
            with self.assertRaisesRegex(WorkflowError, "比例|头身比"):
                make(s)
        scene = make("全身，人物占画高85%")["scene"]
        scene["goal"] += "，面部占画高25%"
        self.assertIn("PORTRAIT_PROPORTION", problems(scene))
        scene["goal"] = "女生在天台，全身，人物占画高85%，牌子写着“脸占画高25%”"
        self.assertNotIn("PORTRAIT_PROPORTION", problems(scene))

    def test_degree_lens_and_optical_review(self):
        for value in ("24mm低机位仰拍15度","低机位仰拍15度，24mm","焦距：24mm，机位：低机位仰拍15度"):
            row = make("全身，人物占画高85%，"+value)
            self.assertEqual(row["scene"]["fields"]["camera.angle"]["value"], "低机位仰拍15度")
            self.assertNotIn("平视", row["prompt"])
            self.assertTrue(row["policy"]["portrait_warnings"])
            self.assertTrue(any("不能确认镜头视角" in x for x in row["policy"]["portrait_warnings"]))
            scene = deepcopy(row["scene"])
            scene["fields"]["camera.angle"]["value"] = "平视"
            self.assertIn("GOAL_LITERAL_CONFLICT", problems(scene))

    def test_explicit_wide_equivalent_focal_warning(self):
        row = make("全身，人物占画高85%，等效焦距24mm，低机位仰拍15度")
        self.assertTrue(any("广角配合" in x for x in row["policy"]["portrait_warnings"]))
        self.assertFalse(any("不能确认镜头视角" in x for x in row["policy"]["portrait_warnings"]))

    def test_lower_body_and_phase(self):
        for s in ("倒退着走，一脚刚落地另一脚脚尖还没离地", "动作：向后退一步","系鞋带","跳起","奔跑"):
            row = make(s)
            self.assertIn("全身", row["prompt"])
            if "退" in s:
                self.assertIn("前脚掌先触地", row["prompt"])
                self.assertIn("重心向后", row["prompt"])
        row = make("半身，倒退着走")
        self.assertIn("倒退",row["prompt"])
        self.assertIn("半身",row["prompt"])
        self.assertNotIn("PORTRAIT_CROP",problems(row["scene"]))

    def test_face_and_local_hands(self):
        for s in ("面部特写，动作：打哈欠", "面部特写，眨眼"):
            self.assertIn("/face-", make(s)["id"])
        for s in ("半身，双手插兜", "半身，双手抱臂"):
            self.assertIn("/waist-", make(s)["id"])
        row=make("半身，双手触地")
        self.assertIn("双手触地",row["prompt"])
        self.assertIn("半身",row["prompt"])
        row = make("嘴唇张开，哈欠打到一半")
        self.assertIn("未张到最大", row["prompt"])
        self.assertNotIn("看向画外", row["prompt"])
        self.assertEqual(make("神情：哈欠打到一半，眼睛半闭")["prompt"].count("哈欠打到一半"), 1)

    def test_face_crop_and_distant_expression(self):
        row = make("面部特写，面部占画高55%")
        self.assertAlmostEqual(row["policy"]["planned_geometry"]["box"][3], .55)
        self.assertIn("面部占画高55%", row["prompt"])
        small = make("人物只占画高5%，微笑")
        self.assertIn("微笑", small["prompt"])
        self.assertTrue(small["policy"]["portrait_warnings"])

    def test_adaptive_envelopes_and_replay(self):
        for pose in ("侧躺", "仰卧", "蹲下", "坐在长椅上", "跳起"):
            for ratio in ("9:16", "16:9"):
                row = make(pose+"，"+ratio)
                x,y,w,h = row["policy"]["planned_geometry"]["box"]
                self.assertTrue(0 <= x < x+w <= 1 and 0 <= y < y+h <= 1)
                if pose in ("侧躺","仰卧"):
                    a,b = map(int,ratio.split(":"))
                    self.assertGreater(w*a/b, h)
                    self.assertIn("width_fraction",row["policy"]["review_measurements"]["anchors"]["figure"])
                self.assertNotIn("头顶和脚底",row["prompt"])
                compiled = require_coordination(compile_scene(row["scene"], delivery=True))
                self.assertTrue(compiled["ok"])
                self.assertEqual(prepare_render_prompt(compiled,"compact",None)["prompt"],row["prompt"])
        with self.assertRaisesRegex(WorkflowError,"横卧"):
            make("侧躺，人物只占画高85%")

    def test_pose_review(self):
        scene = make("侧卧")["scene"]
        plan = frame_review_plan(scene, measurements="figures")
        items = [{"id":"layout.measure:figure:"+k, "state":"pass","measured":v}
                 for k,v in (("height_fraction",.2),("center_y",.65))]
        review = review_frame(scene,{"plan_id":plan["plan_id"],"items":items}, measurements="figures")
        self.assertIn("姿态框",review["correction_prompt"])
        self.assertNotIn("脚底",review["correction_prompt"])

    def test_questions_do_not_select_a_pose(self):
        for text in ("侧躺？", "仰拍15度？", "七头身？"):
            plan = plan_intent({"text":"女生在天台，"+text})
            self.assertTrue(plan["questions"])
            fields = plan["candidates"][0]["scene"]["fields"]
            self.assertFalse(fields.get("subjects.a.pose",{}).get("value"))
            self.assertFalse(fields.get("camera.angle",{}).get("value"))
