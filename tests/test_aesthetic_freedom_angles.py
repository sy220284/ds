import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.optics import validate_camera, format_camera_field
from ds.shot_semantics import camera_axes


class AestheticFreedomAngles(unittest.TestCase):
    def test_authored_beyond_vertical_survives_create_and_delivery(self):
        for degrees in (92, 120, 181, 450):
            with self.subTest(degrees=degrees):
                text = f"高机位，俯拍{degrees}度"
                self.assertFalse(camera_axes(text).conflict)
                brief = f"女生在公园，全身，{text}"
                result = create_portraits(brief, count=1)
                self.assertEqual(result["delivery_status"], "ready")
                candidate = result["options"][0]["scene"]
                self.assertTrue(compile_scene(candidate, delivery=True)["ok"])
                self.assertIn(str(degrees), candidate["goal"])

    def test_finite_rotation_does_not_have_an_arbitrary_axis_cap(self):
        v = {"pitch_deg": -92, "yaw_deg": 450, "roll_deg": -270}
        fields = {"camera.orientation": {"status": "specified", "value": v}}
        self.assertFalse(validate_camera(fields))
        self.assertIn("92°", format_camera_field("camera.orientation", v))

    def test_explicit_yaw_over_half_turn_is_not_invalid(self):
        report = create_portraits("女生在公园，全身，偏航：向右190度", count=1)
        self.assertEqual(report["delivery_status"], "ready")
        scene = report["options"][0]["scene"]
        self.assertEqual(scene["fields"]["camera.orientation"]["value"]["yaw_deg"], 190.)
        self.assertTrue(compile_scene(scene, delivery=True)["ok"])

    def test_actual_contradictions_and_nonfinite_values_are_rejected(self):
        for pitch in (float("inf"), float("nan")):
            self.assertTrue(validate_camera({
                "camera.orientation": {"status": "specified", "value": {"pitch_deg": pitch}}
            }))
        self.assertTrue(validate_camera({
            "camera.angle": {"status": "specified", "value": "垂直俯拍"},
            "camera.orientation": {"status": "specified", "value": {"pitch_deg": 30}},
        }))
