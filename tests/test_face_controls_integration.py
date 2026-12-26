"""Facial morphology and momentary expression remain independent SceneSpec channels."""
import copy
import json
from pathlib import Path
import unittest

from ds.compiler import compile_scene, validate_scene
from ds.compact_prompt import layered_prompt
from ds.workflow import revise_scene

ROOT = Path(__file__).resolve().parents[1]


def base():
    return json.loads((ROOT / "examples/01-portrait.json").read_text(encoding="utf-8"))


def entry(value, **extra):
    return {"status": "specified", "value": value, **extra}


class FaceControlsIntegration(unittest.TestCase):
    def test_independent_features_and_active_expression_in_all_formats(self):
        scene = base()
        scene["fields"].update({
            "subjects.a.face_shape": entry("鹅蛋脸"),
            "subjects.a.lip_shape": entry("上薄下稍厚，唇峰柔和"),
            "subjects.a.brow_shape": entry("平直眉，眉尾较细"),
            "subjects.a.gaze_expression": entry("目光稳定，带一点亲近感"),
            "subjects.a.eyelids": entry({"state": "half_open", "description": "上睑自然回落"}),
            "subjects.a.brow_expression": entry("一侧眉尾轻抬"),
            "subjects.a.cheek_expression": entry("右侧面颊轻抬"),
            "subjects.a.mouth_expression": entry({"state": "closed", "smile_intensity": "subtle", "teeth_visible": False}),
            "subjects.a.jaw_expression": entry("下颌自然放松"),
        })
        for style in ("full", "compact", "legacy"):
            with self.subTest(style=style):
                result = compile_scene(scene, strict=True)
                if style != "legacy":
                    result = layered_prompt(result, compact=(style == "compact"))
                self.assertTrue(result["ok"], result["issues"])
                for visible in ("鹅蛋脸", "唇峰柔和", "眉尾较细", "眼睑半开", "右侧面颊轻抬",
                                "一侧眉尾轻抬", "下颌自然放松", "目光稳定", "不露齿"):
                    self.assertIn(visible, result["prompt"])
                self.assertNotIn("half_open", result["prompt"])
                self.assertNotIn("teeth_visible", result["prompt"])

    def test_dynamic_controls_do_not_change_static_face_or_second_subject(self):
        scene = base()
        scene["fields"]["subjects.a.face_shape"] = entry("鹅蛋脸", locked=True)
        scene["fields"]["subjects.a.lip_shape"] = entry("唇峰柔和", locked=True)
        scene["fields"]["subjects.a.gaze_expression"] = entry("注视稳定")
        prior = copy.deepcopy(scene)
        changed = revise_scene(scene, {"subjects.a.gaze_expression": "目光柔和，停留片刻"})
        self.assertEqual(scene, prior)
        self.assertEqual(set(changed["fields"]), set(scene["fields"]))
        for k in changed["fields"]:
            if k != "subjects.a.gaze_expression":
                self.assertEqual(changed["fields"][k], prior["fields"][k])
        result = compile_scene(changed, strict=True)
        self.assertTrue(result["ok"], result["issues"])
        self.assertNotIn("雀斑", result["prompt"])

    def test_typed_face_json_invalid_state_or_bool_rejected(self):
        for axis, value in (("eyelids", {"state": "mystery"}),
                            ("mouth_expression", {"state": "pressed", "teeth_visible": "false"}),
                            ("eyelids", {"state": "open", "surprise": None})):
            with self.subTest(axis=axis, value=value):
                scene = base()
                scene["fields"][f"subjects.a.{axis}"] = entry(value)
                report = validate_scene(scene)
                self.assertFalse(report["ok"])
                self.assertIn("FACE_INVALID_VALUE", {i["code"] for i in report["issues"]})

    def test_independent_face_axis_can_satisfy_missing_general_expression(self):
        scene = base()
        scene["fields"].pop("subjects.a.expression")
        scene["fields"]["subjects.a.eyelids"] = entry({"state": "half_open"})
        self.assertTrue(compile_scene(scene, strict=True)["ok"])
        scene["fields"]["subjects.a.expression"] = {"status": "unknown", "value": None}
        result = compile_scene(scene, strict=True)
        self.assertFalse(result["ok"])
        self.assertIn("subjects.a.expression", result["coverage"]["missing"])

    def test_coherence_fixed_broad_appearance_also_guards_new_facial_structure(self):
        from ds.assets import AssetError, apply_asset
        scene = base()
        record = scene["fields"]["subjects.a.appearance"]
        record.pop("locked")
        scene["coherence"] = {"fixed": {"subjects.a.appearance": record["value"]}}
        with self.assertRaises(AssetError) as denied:
            apply_asset(scene, "face-shape-oval", subject="a")
        self.assertEqual(denied.exception.code, "asset_locked_field")
        self.assertEqual(denied.exception.details["owner"], "subjects.a.appearance")
        changed = apply_asset(scene, "gaze-tone-warm", subject="a")
        self.assertEqual(changed["fields"]["subjects.a.appearance"], record)

    def test_body_channels_do_not_replace_pose_expression_or_identity(self):
        scene = base()
        fields = scene["fields"]
        channels = {
            "body_balance": "右脚承重，左脚轻点",
            "body_orientation": "肩线略向右，骨盆接近正面",
            "head_pose": "下巴回收一点",
            "hand_gesture": "空闲手食指和拇指轻搭",
            "footwork": "左脚跟刚抬起",
        }
        for axis, value in channels.items():
            fields["subjects.a." + axis] = entry(value)
        for compact in (True, False):
            result = layered_prompt(compile_scene(scene, strict=True), compact=compact)
            self.assertTrue(result["ok"], result["issues"])
            for value in channels.values():
                self.assertIn(value, result["prompt"])
            self.assertIn(fields["subjects.a.pose"]["value"], result["prompt"])
            self.assertIn(fields["subjects.a.expression"]["value"], result["prompt"])
            self.assertEqual(result["scene"]["fields"]["subjects.a.appearance"], fields["subjects.a.appearance"])
