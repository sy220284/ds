import json
import math
import unittest

from ds.optics import camera_report, format_camera, format_camera_field, validate_camera


def field(value, status="specified"):
    return {"value": value, "status": status}


def camera(values):
    return {path: field(value) for path, value in values.items()}


class OpticsTest(unittest.TestCase):
    def test_50mm_on_full_frame(self):
        fields = camera({
            "camera.lens_mm": 50,
            "camera.sensor": {"name": "全画幅", "width_mm": 36, "height_mm": 24},
        })
        out = camera_report(fields)
        self.assertTrue(out["ok"], out["issues"])
        self.assertAlmostEqual(out["fov_deg"]["horizontal"], 39.5977527, places=6)
        self.assertAlmostEqual(out["fov_deg"]["vertical"], 26.9914666, places=6)
        self.assertAlmostEqual(out["fov_deg"]["diagonal"], 46.7930033, places=6)
        self.assertAlmostEqual(out["focal_length_35mm_eq"], 50.0, places=7)
        self.assertAlmostEqual(out["sensor"]["aspect_ratio"], 1.5, places=7)
        self.assertEqual(out["sensor"]["name"], "全画幅")

    def test_actual_focal_is_not_equivalent_and_output_crop_is_not_inferred(self):
        fields = camera({
            "camera.lens_mm": 25,
            "camera.sensor": {"width_mm": 17.3, "height_mm": 13},
            "aspect_ratio": "9:16",
        })
        out = camera_report(fields)
        self.assertTrue(out["ok"])
        self.assertEqual(out["focal_length_mm"], 25)
        self.assertAlmostEqual(out["focal_length_35mm_eq"], 50, delta=0.06)
        self.assertAlmostEqual(out["fov_deg"]["horizontal"], 38.1746030, delta=0.02)
        self.assertAlmostEqual(out["sensor"]["aspect_ratio"], 17.3 / 13)
        self.assertIn("9:16", "".join(out["visual_notes"]))
        self.assertIn("未按", "".join(out["visual_notes"]))

    def test_thin_lens_finite_limits_match_geometric_solution(self):
        fields = camera({
            "camera.lens_mm": 50, "camera.aperture": 4,
            "camera.focus_distance_m": 2, "camera.circle_of_confusion_mm": 0.03,
        })
        out = camera_report(fields)
        dof = out["depth_of_field"]
        self.assertEqual(dof["status"], "finite")
        self.assertAlmostEqual(dof["near_m"], 1.82882223848, places=6)
        self.assertAlmostEqual(dof["far_m"], 2.20653133275, places=6)
        self.assertAlmostEqual(dof["hyperfocal_m"], 20.88333333333, places=6)
        self.assertEqual(dof["circle_of_confusion_source"], "explicit")
        self.assertIsNone(out["fov_deg"])

    def test_stopping_down_widens_range_under_fixed_inputs(self):
        fields = camera({
            "camera.lens_mm": 50,
            "camera.aperture": 2,
            "camera.focus_distance_m": 2,
            "camera.sensor": {"width_mm": 36, "height_mm": 24},
        })
        wide = camera_report(fields)["depth_of_field"]
        fields["camera.aperture"] = field(8)
        narrow = camera_report(fields)["depth_of_field"]
        self.assertEqual(narrow["circle_of_confusion_source"], "sensor_diagonal/1500")
        self.assertAlmostEqual(narrow["circle_of_confusion_mm"], math.hypot(36, 24) / 1500)
        self.assertLess(narrow["near_m"], wide["near_m"])
        self.assertGreater(narrow["far_m"], wide["far_m"])

    def test_beyond_hyperfocal_far_limit_uses_json_null_not_nonfinite_float(self):
        fields = camera({
            "camera.lens_mm": 50, "camera.aperture": 4,
            "camera.focus_distance_m": 21, "camera.circle_of_confusion_mm": 0.03,
        })
        out = camera_report(fields)
        dof = out["depth_of_field"]
        self.assertEqual(dof["status"], "infinite_far")
        self.assertGreater(dof["near_m"], 10)
        self.assertIsNone(dof["far_m"])
        json.dumps(out, allow_nan=False)

    def test_legacy_range_prose_does_not_supply_focus_or_sensor(self):
        fields = camera({
            "camera.lens_mm": 50, "camera.aperture": 4,
            "camera.distance": "二米远", "camera.angle": "平视",
        })
        out = camera_report(fields)
        self.assertTrue(out["ok"])
        self.assertIsNone(out["fov_deg"])
        self.assertIsNone(out["focal_length_35mm_eq"])
        self.assertEqual(out["depth_of_field"]["status"], "unavailable")
        self.assertIn("camera.focus_distance_m", out["depth_of_field"]["missing"])
        self.assertIn("camera.circle_of_confusion_mm", out["depth_of_field"]["missing"])
        fields["camera.sensor"] = field(None, status="not_applicable")
        self.assertFalse(validate_camera(fields))

    def test_typed_camera_angles_render_as_independent_directions(self):
        orientation = {"roll_deg": 4, "pitch_deg": -12, "yaw_deg": 20}
        fields = camera({"camera.orientation": orientation})
        self.assertFalse(validate_camera(fields))
        self.assertEqual(camera_report(fields)["orientation"], {"yaw_deg": 20, "pitch_deg": -12, "roll_deg": 4})
        text = format_camera_field("camera.orientation", orientation)
        for item in ("向右转 20°", "向下俯 12°", "顺时针转 4°"):
            self.assertIn(item, text)
        self.assertEqual(format_camera_field("camera.orientation", {"pitch_deg": 0}), "俯仰：保持水平")
        combined = format_camera(fields)
        self.assertIn(text, combined)
        self.assertNotIn("焦距", combined)

    def test_confusing_types_unknown_keys_and_angles_are_rejected(self):
        examples = [
            ("camera.sensor", "全画幅"),
            ("camera.sensor", {"width_mm": True, "height_mm": 24}),
            ("camera.sensor", {"width_mm": 36, "height_mm": 0}),
            ("camera.sensor", {"width_mm": 36, "height_mm": 24, "resolution": 100}),
            ("camera.focus_distance_m", float("inf")),
            ("camera.focus_distance_m", 0),
            ("camera.circle_of_confusion_mm", float("nan")),
            ("camera.circle_of_confusion_mm", "0.03"),
            ("camera.orientation", {}),
            ("camera.orientation", {"angle": 20}),
            ("camera.orientation", {"pitch_deg": float("inf")}),
            ("camera.orientation", {"yaw_deg": float("nan")}),
            ("camera.orientation", {"roll_deg": True}),
        ]
        for path, value in examples:
            with self.subTest(path=path, value=value):
                out = camera_report(camera({path: value}))
                self.assertFalse(out["ok"])
                self.assertTrue(any(issue["path"].startswith(path) for issue in out["issues"]))
                json.dumps(out, allow_nan=False)

    def test_focus_at_or_inside_focal_distance_is_impossible_in_thin_lens(self):
        for focus_distance in (0.05, 0.049):
            with self.subTest(focus_distance=focus_distance):
                fields = camera({
                    "camera.lens_mm": 50,
                    "camera.focus_distance_m": focus_distance,
                })
                errors = validate_camera(fields)
                self.assertEqual(errors[0]["code"], "OPTICS_FOCUS_INSIDE_FOCAL_LENGTH")
                self.assertEqual(errors[0]["path"], "camera.focus_distance_m")

    def test_illegal_sensor_and_axis_labels_do_not_poison_json_diagnostics(self):
        for path, value in [
            ("camera.sensor", {"width_mm": 36, "height_mm": 24, "\ud800": 1}),
            ("camera.orientation", {"pitch_deg": 10, "\ud800": 2}),
        ]:
            with self.subTest(path=path):
                out = camera_report(camera({path: value}))
                self.assertFalse(out["ok"])
                json.dumps(out, allow_nan=False, ensure_ascii=False).encode("utf-8")

    def test_explicit_coc_overrides_sensor_heuristic_at_hyperfocal_boundary(self):
        focal, aperture, coc = 50, 4, 0.02
        focus = (focal**2 / (aperture * coc) + focal) / 1000
        fields = camera({
            "camera.lens_mm": focal, "camera.aperture": aperture,
            "camera.focus_distance_m": focus, "camera.circle_of_confusion_mm": coc,
            "camera.sensor": {"width_mm": 36, "height_mm": 24},
        })
        dof = camera_report(fields)["depth_of_field"]
        self.assertEqual(dof["circle_of_confusion_source"], "explicit")
        self.assertEqual(dof["status"], "infinite_far")
        self.assertAlmostEqual(dof["near_m"], focus / 2)

    def test_extreme_declared_numbers_do_not_crash_or_produce_json_infinity(self):
        fields = camera({
            "camera.lens_mm": 10 ** 260,
            "camera.focus_distance_m": 10 ** 260,
            "camera.aperture": 4,
            "camera.circle_of_confusion_mm": 0.03,
            "camera.sensor": {"width_mm": 36, "height_mm": 24},
        })
        out = camera_report(fields)
        json.dumps(out, allow_nan=False)
        self.assertNotEqual(out["depth_of_field"]["status"], "finite")


if __name__ == "__main__":
    unittest.main()
