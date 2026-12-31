"""Numeric camera rotation is the same optical evidence as an explicit view."""
from copy import deepcopy
import json
import subprocess
import sys
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.optics import declared_pitch, is_oblique_downward, is_overhead
from ds.scene_visual_effects import specific_light


def entry(value, *, locked=False):
    row = {"status": "specified", "value": value}
    if locked:
        row["locked"] = True
    return row


class CameraViewFusion(unittest.TestCase):
    @staticmethod
    def cli(*args, data=None):
        p = subprocess.run([sys.executable, "-m", "ds", *args, "--json"],
                           input=json.dumps(data, ensure_ascii=False) if data else None,
                           text=True, capture_output=True, check=False)
        return p.returncode, json.loads(p.stdout)

    def test_structured_numeric_pitch_does_not_exclude_every_shot_or_invent_camera_height(self):
        for pitch, view in ((-45, "down"), (25, "up"), (-90, "down"), (0, "level")):
            with self.subTest(pitch=pitch):
                brief = {"direction": "natural-snapshot", "profile": "portrait",
                         "goal": "女生在海边弧形石阶上，全身，人物为主", "fields": {
                    "scene": entry("海边弧形石阶"),
                    "subjects.a.appearance": entry("一位20岁女性"),
                    "aspect_ratio": entry("9:16"), "framing": entry("全身"),
                    "camera.orientation": entry({"pitch_deg": pitch, "yaw_deg": 12}, locked=True),
                }}
                code, report = self.cli("shot-options", "-", "--expand", data=brief)
                self.assertEqual(code, 0, report)
                self.assertTrue(report["options"], report)
                shot = report["options"][0]["id"]
                code, selected = self.cli("shot-options", "-", "--expand", "--select", shot, data=brief)
                self.assertEqual(code, 0, selected)
                fields = selected["fields"]
                self.assertEqual(fields["camera.orientation"], brief["fields"]["camera.orientation"])
                self.assertEqual(declared_pitch(fields["camera.angle"])[0], view)
                self.assertNotRegex(fields["camera.angle"]["value"], "高机位|低机位|眼高|腰高|距地")
                self.assertNotIn("camera.distance", fields)
                self.assertTrue(compile_scene(selected, delivery=True)["ok"])

    def test_same_oblique_rotation_preserves_near_stair_geometry_and_light(self):
        text = "女生在海边石质旋梯上，全身，人物为主，9:16，镜头向下俯拍45度"
        scene = create_portraits(text, count=1)["options"][0]["scene"]
        self.assertEqual(specific_light(scene)[0], "structure:coastal-near-stair")
        typed = deepcopy(scene)
        typed["fields"]["camera.angle"]["value"] = "高机位"
        typed["fields"]["camera.orientation"] = entry({"pitch_deg": -45})
        self.assertTrue(is_oblique_downward(typed["fields"]))
        self.assertEqual(specific_light(typed), specific_light(scene))
        self.assertEqual(typed["fields"]["layout"], scene["fields"]["layout"])
        result = compile_scene(typed, delivery=True)
        self.assertTrue(result["ok"], result["issues"])

    def test_explicit_low_or_torso_height_is_not_the_above_head_stair_design(self):
        base = "女生在海边石质旋梯上，全身，人物为主，9:16，镜头向下俯拍45度"
        original = create_portraits(base, count=1)["options"][0]["scene"]
        for height in ("低机位", "腰高机位", "胸高机位", "眼高机位"):
            with self.subTest(height=height):
                report = create_portraits(base + "，" + height, count=3)
                self.assertEqual(report["delivery_status"], "ready", report["questions"])
                for row in report["options"]:
                    self.assertFalse(row["id"].endswith("/high-right"), row["id"])
                    self.assertIn(height, row["scene"]["fields"]["camera.angle"]["value"])
                    self.assertTrue(compile_scene(row["scene"], delivery=True)["ok"])
                # Reusing the former high-stair light/depth after a lower
                # camera position must not be treated as an unchanged plan.
                stale = deepcopy(original)
                stale["fields"]["camera.angle"]["value"] = height+"俯拍45度"
                self.assertNotEqual(specific_light(stale), specific_light(original))
                self.assertFalse(compile_scene(stale, delivery=True)["ok"])

    def test_numeric_overhead_and_height_only_remain_distinct(self):
        from ds.visual_director import build_visual_director
        text = "女生在书店，全身，人物为主，9:16，垂直俯拍"
        original = create_portraits(text, count=1)["options"][0]["scene"]
        typed = deepcopy(original)
        typed["fields"]["camera.angle"]["value"] = "高机位"
        typed["fields"]["camera.orientation"] = entry({"pitch_deg": -90})
        self.assertTrue(is_overhead(typed["fields"]))
        self.assertFalse(is_oblique_downward(typed["fields"]))
        self.assertFalse(is_overhead({"camera.angle": entry("高机位")}))
        self.assertFalse(is_oblique_downward({"camera.angle": entry("低机位")}))
        director = build_visual_director(typed)
        relation = next(r for r in director["relations"] if r["id"] == "camera.overhead")
        self.assertIn("fields.camera.orientation.value", {e["path"] for e in relation["evidence"]})
        changed = deepcopy(typed)
        changed["fields"]["camera.angle"]["value"] = "平视"
        self.assertFalse(compile_scene(changed, delivery=True)["ok"])

    def test_numeric_rotation_reaches_body_proportion_and_review_without_pitch_words(self):
        from ds.portrait_motion import anatomy_plan, review_notes
        scene = create_portraits("25岁女性在花园，全身，人物为主，9:16", count=1)["options"][0]["scene"]
        fields = scene["fields"]
        fields["camera.angle"] = entry({"horizontal": "相机位于人物左前方"})
        fields["camera.orientation"] = entry({"pitch_deg": -45})
        fields["camera.equivalent_focal_mm"] = entry(24)
        self.assertEqual(anatomy_plan(scene, .84)["scope"], "perspective_adult_reference_not_rendered_measurement")
        self.assertTrue(any("广角配合大占幅" in note for note in review_notes(scene, .84, False)))
        fields["camera.orientation"] = entry({"yaw_deg": 30})
        self.assertEqual(anatomy_plan(scene, .84)["scope"], "standing_adult_reference_not_rendered_measurement")
        self.assertFalse(any("广角配合大占幅" in note for note in review_notes(scene, .84, False)))
