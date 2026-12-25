"""Shared action phase and pose-sensitive anatomy regression cases."""
import unittest

from ds.compiler import compile_scene
from ds.intent_planner import plan_intent, apply_plan
from ds.render.render_service import prepare_render_prompt
from test_portrait_fact_motion_review import BASE, option


class MotionWitnessTests(unittest.TestCase):
    def test_backstep_has_distinct_support_and_transfer_roles(self):
        row = option(BASE + "，倒退着走，全身")
        motion = row["policy"]["motion_plan"][0]
        self.assertEqual(motion["phase"], "backstep_contact")
        self.assertIn("footwork", motion["axes"])
        self.assertIn("body_balance", motion["axes"])
        self.assertIn("前方支撑脚", row["prompt"])
        self.assertIn("前脚掌先触地", row["prompt"])
        self.assertIn("重心向后", row["prompt"])
        self.assertNotIn("左脚", motion["prompt"])
        self.assertEqual(motion["actual_image"], "not_inspected")

    def test_author_body_axes_are_independent_and_not_overridden(self):
        text = BASE + "，倒退着走，脚步：以前脚掌轻触地面，重心：支撑脚承重，身体朝向：侧对镜头，全身"
        scene = apply_plan(plan_intent({"text":text}),"literal")
        fields = scene["fields"]
        self.assertEqual(fields["subjects.a.footwork"]["value"],"以前脚掌轻触地面")
        self.assertEqual(fields["subjects.a.body_balance"]["value"],"支撑脚承重")
        self.assertEqual(fields["subjects.a.body_orientation"]["value"],"侧对镜头")
        row = option(text)
        self.assertIn("以前脚掌轻触地面",row["prompt"])
        self.assertIn("支撑脚承重",row["prompt"])
        self.assertNotIn("前方支撑脚全掌",row["prompt"])
        self.assertNotIn("重心向后转移",row["prompt"])

    def test_authored_double_contact_does_not_invent_flat_support_foot(self):
        row = option(BASE+"，倒退着走，一脚刚落地另一脚脚尖还没离地，全身")
        self.assertIn("一脚刚落地另一脚脚尖还没离地",row["prompt"])
        self.assertNotIn("前方支撑脚全掌",row["prompt"])
        self.assertIn("前脚掌先触地",row["prompt"])

    def test_phase_disambiguation_and_compact_full_consistency(self):
        for text,phase,cue in [("跳起","airborne","双脚离地"),("准备起跳","jump_prepare","尚未离地"),("起跳","takeoff","脚掌蹬地"),("落地瞬间","landing","屈膝")]:
            with self.subTest(text=text):
                row = option(BASE+"，"+text+"，全身")
                self.assertEqual(row["policy"]["motion_plan"][0]["phase"],phase)
                self.assertIn(cue,row["prompt"])
                compiled=compile_scene(row["scene"],delivery=True)
                self.assertTrue(compiled["ok"])
                self.assertIn(cue,prepare_render_prompt(compiled,"full",None)["prompt"])
        yawn=option(BASE+"，哈欠打到一半")
        self.assertIn("未张到最大",yawn["prompt"])
        self.assertIn("上下唇",yawn["prompt"])
        self.assertIn("双唇分开但未张到最大",yawn["prompt"])
        self.assertIn("开口纵向小于嘴唇横向宽度",yawn["prompt"])

    def test_dynamic_anatomy_not_based_on_standing_silhouette(self):
        row=option(BASE+"，倒退着走，全身，7.5头身")
        ref=row["policy"]["anatomy_plan"]
        self.assertEqual(ref["scope"],"dynamic_adult_reference_not_rendered_measurement")
        self.assertIn("7.5头身",row["prompt"])
        self.assertIn("人体比例",row["prompt"])
        self.assertNotIn("反推",row["prompt"])
        self.assertEqual(ref["head_count_range"],[7.5,7.5])
        row=option(BASE+"，蹲下，全身")
        ref=row["policy"]["anatomy_plan"]
        self.assertNotIn("head_count_range",ref)
        self.assertNotIn("头身比",row["prompt"])
        self.assertIn("关节",row["prompt"])
        row=option(BASE+"，全身")
        self.assertEqual(row["policy"]["anatomy_plan"]["head_count_range"],[7,8])

    def test_authored_optics_and_stylized_body_are_not_normalized(self):
        row=option(BASE+"，全身，24mm低机位仰拍15度")
        self.assertNotIn("head_count_range",row["policy"]["anatomy_plan"])
        self.assertIn("透视",row["prompt"])
        row=option(BASE+"，全身",direction="eastern-ink-space")
        self.assertNotIn("anatomy_plan",row["policy"])

    def test_half_seated_does_not_project_hidden_leg_geometry(self):
        row=option(BASE+"，坐着，半身")
        self.assertIn("坐着",row["prompt"])
        self.assertNotIn("髋膝自然弯曲",row["prompt"])
        self.assertNotIn("坐骨落在",row["prompt"])
