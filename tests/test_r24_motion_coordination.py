"""Cross-axis contact state and visible local motion; no image claims."""
from copy import deepcopy
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.workflow import WorkflowError

BASE = "女生在公园，"

def create(text):
    return create_portraits(BASE+text, count=1)["options"][0]


class MotionCoordination(unittest.TestCase):
    def test_current_phase_and_explicit_foot_contact_conflict_at_plan(self):
        for phase, foot in (("腾空","双脚贴地"),("跳起","左脚接地"),
                            ("准备起跳","双脚离地"),("落地瞬间","双脚离地")):
            with self.subTest(phase=phase,foot=foot):
                plan = plan_intent(BASE+f"动作：{phase}，脚步：{foot}",_include_choices=False)
                self.assertTrue(any(phase in r["values"] and foot in r["values"]
                                    for r in plan["conflicts"]), plan["conflicts"])

    def test_airborne_phase_conflicts_with_seat_support_not_just_raised_feet(self):
        for text, supported in (("动作：腾空，姿势：坐着","坐着"),
                                ("动作：腾空，重心：坐骨落在支撑面","坐骨落在支撑面"),
                                ("动作：腾空，姿势：坐在长椅上","坐在长椅上")):
            with self.subTest(text=text):
                plan=plan_intent(BASE+text,_include_choices=False)
                self.assertTrue(any("腾空" in r["values"] and supported in r["values"]
                                    for r in plan["conflicts"]),plan["conflicts"])
        plan=plan_intent(BASE+"姿势：坐着，脚步：双脚离地",_include_choices=False)
        self.assertFalse(plan["conflicts"],plan["conflicts"])

    def test_phase_conflicts_rechecked_after_edit_not_waived_by_author_field(self):
        row=create("动作：腾空，脚步：双脚离地")
        scene=deepcopy(row["scene"])
        scene["fields"]["subjects.a.footwork"]["value"]="双脚贴地"
        issues=compile_scene(scene,delivery=True)["issues"]
        self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" and "腾空" in i.get("values",[])
                           and "双脚贴地" in i.get("values",[]) for i in issues),issues)

    def test_compatible_and_noncommittal_contact_states_not_rejected(self):
        for text in ("动作：准备起跳，脚步：双脚贴地",
                     "动作：起跳，脚步：脚尖仍贴地",
                     "动作：跳跃，脚步：双脚贴地",
                     "动作：落地瞬间，脚步：左脚接地",
                     "动作：腾空，脚步：双脚离地",
                     "动作：腾空，背景海报写着‘双脚贴地’"):
            with self.subTest(text=text):
                p=plan_intent(BASE+text,_include_choices=False)
                self.assertFalse(p["conflicts"],p["conflicts"])

    def test_shade_hand_must_have_a_visible_hand_but_not_specific_side(self):
        with self.assertRaisesRegex(WorkflowError,"接触部位|动作"):
            create("动作：抬手遮阳，手不入画")
        row=create("动作：抬手遮阳，左手不入画")
        self.assertTrue(compile_scene(row["scene"],delivery=True)["ok"])

    def test_hidden_face_does_not_receive_generated_eye_shadow(self):
        row=create("动作：抬手遮阳，背对镜头，脸部不可见")
        self.assertNotIn("阴影落在眼周",row["prompt"])
        self.assertIn("抬手遮阳",row["prompt"])
        self.assertTrue(compile_scene(row["scene"],delivery=True)["ok"])
        full=create("动作：抬手遮阳")
        self.assertIn("阴影落在眼周",full["prompt"])

    def test_head_supported_side_lying_cue_does_not_pin_shoulder_plane(self):
        row=create("侧躺一手撑头听人说话")
        self.assertIn("侧躺一手撑头听人说话",row["prompt"])
        self.assertNotIn("肩胯贴合承托面",row["prompt"])
        self.assertIn("撑头手与头部接触",row["prompt"])
        self.assertTrue(compile_scene(row["scene"],delivery=True)["ok"])
        ordinary=create("侧躺")
        self.assertIn("肩胯贴合承托面",ordinary["prompt"])
