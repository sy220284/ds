"""Typed technique declarations must survive each public route."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.compiler import compile_scene, validate_scene
from ds.directions import apply_direction
from ds.optics import camera_report
from ds.scene_context import nonphotographic_medium
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]

def field(value, **extra):
    return {"status": "specified", "value": value, **extra}

def scene():
    s = json.loads((ROOT / "examples/00-portrait-single.json").read_text())
    for path, value in {
        "camera.lens_mm": 50, "camera.aperture": 4,
        "camera.sensor": {"width_mm": 36, "height_mm": 24},
        "camera.focus_distance_m": 2, "camera.circle_of_confusion_mm": .03,
    }.items():
        s["fields"][path] = field(value)
    return s

class TypedOpticsRoutes(unittest.TestCase):
    def apply(self, s, identity, *more):
        return run("method", "apply", "-", identity, *more, "--json", data=json.dumps(s))

    def test_special_focus_modes_disable_only_inapplicable_estimates(self):
        for method, mode in [
            ("atl-09-ac28d091ba5c", "split"),
            ("atl-09-f7da3ca3119d", "stacked"),
            ("atl-09-8184bf822c9c", "tilted"),
        ]:
            with self.subTest(method=method):
                rc, s = self.apply(scene(), method)
                self.assertEqual(rc, 0, s)
                self.assertEqual(s["fields"]["focus"]["value"]["controls"]["focal_plane"]["mode"], mode)
                report = camera_report(s["fields"])
                self.assertIsNotNone(report["fov_deg"])
                self.assertEqual(report["depth_of_field"]["status"], "unavailable")
                self.assertIsNone(report["depth_of_field"]["near_m"])
                plain = deepcopy(s)
                plain["fields"]["focus"] = field({"controls": {"focal_plane": {"mode": "normal"}}})
                self.assertEqual(camera_report(plain["fields"])["depth_of_field"]["status"], "finite")

    def test_ordinary_focus_method_preserves_typed_controls_and_primary(self):
        s = scene()
        original = {"primary": "陶瓷球", "controls": {"projection": {"model": "fisheye"},
                                                       "lens_character": {"bokeh": "polygonal"}}}
        s["fields"]["focus"] = field(original)
        for args in ((), ("--append",)):
            rc, result = self.apply(s, "atl-09-6af9411c6431", *args)
            self.assertEqual(rc, 0, result)
            focus = result["fields"]["focus"]["value"]
            self.assertEqual(focus["controls"], original["controls"])
            self.assertEqual(focus["primary"], original["primary"])
            self.assertIsNone(camera_report(result["fields"])["fov_deg"])
        s["fields"]["focus"]["locked"] = True
        rc, result = self.apply(s, "atl-09-6af9411c6431")
        self.assertNotEqual(rc, 0, result)

    def test_conflicting_capture_rejected_when_using_freeze_recipe(self):
        s = scene()
        s["production"] = {"capture": {"shutter_seconds": .5, "iso": 100, "motion_intent": "motion_blur"}}
        rc, result = self.apply(s, "atl-10-9da784553e1d")
        self.assertNotEqual(rc, 0, result)
        self.assertIn("CAPTURE_METHOD_CONFLICT", json.dumps(result))

    def test_compatible_capture_and_later_revision_checked(self):
        s = scene()
        s["production"] = {"capture": {"shutter_seconds": 1/1600, "iso": 100, "motion_intent": "freeze"}}
        rc, result = self.apply(s, "atl-10-9da784553e1d")
        self.assertEqual(rc, 0, result)
        self.assertEqual(result["production"]["capture"], s["production"]["capture"])
        self.assertTrue(compile_scene(result)["ok"])
        self.assertEqual(result["fields"]["motion"]["value"]["controls"]["capture"]["shutter_seconds"], 1/1600)
        result["production"]["capture"]["shutter_seconds"] = .5
        self.assertIn("CAPTURE_METHOD_CONFLICT", {i["code"] for i in validate_scene(result)["issues"]})

    def test_rear_curtain_long_exposure_and_final_freeze_allowed(self):
        s = scene()
        from ds.methods import render_method
        shutter = render_method("atl-10-ba97a56853b5")["parameters"]["shutter"]
        s["production"] = {"capture": {"shutter_seconds": shutter, "motion_intent": "motion_blur"}}
        rc, result = self.apply(s, "atl-10-ba97a56853b5")
        self.assertEqual(rc, 0, result)
        self.assertTrue(compile_scene(result)["ok"])
        self.assertEqual(result["fields"]["motion"]["value"]["controls"]["capture"]["shutter_seconds"], shutter)

    def test_projection_conflict_independent_of_method_source(self):
        s = scene()
        s["fields"]["style"] = field({"scope": "whole_frame", "render_medium": "photography"})
        for source in (None, "author", "method:ds-spatial-parallel-projection"):
            node = field({"controls": {"projection": {"model": "orthographic"}}})
            if source:
                node["source"] = source
            s["fields"]["focus"] = node
            self.assertIn("SPATIAL_PROJECTION_MEDIUM_CONFLICT", {i["code"] for i in validate_scene(s)["issues"]})
        s["fields"]["style"] = field({"scope": "local", "render_medium": "photography"})
        self.assertNotIn("SPATIAL_PROJECTION_MEDIUM_CONFLICT", {i["code"] for i in validate_scene(s)["issues"]})

    def test_all_flat_illustration_directions_use_explicit_medium(self):
        for direction in ("graphic-high-chroma", "eastern-ink-space", "flat-memphis",
                          "retro-screenprint-poster", "pixel-narrative", "vaporwave-dream"):
            with self.subTest(direction=direction):
                fields = apply_direction({"direction": direction})["fields"]
                self.assertIsInstance(fields["style"]["value"], dict)
                self.assertEqual(fields["style"]["value"]["render_medium"], "illustration")
                self.assertTrue(nonphotographic_medium(fields))
                self.assertTrue(nonphotographic_medium({p: {**v, "source": "author"} for p, v in fields.items()}))

    def test_isometric_projection_does_not_require_a_physical_focal_length(self):
        s = scene()
        del s["fields"]["camera.lens_mm"]
        s["fields"]["focus"] = field({"controls": {"projection": {"model": "orthographic"}}})
        s["fields"]["style"] = field({"scope": "whole_frame", "render_medium": "3d"})
        result = compile_scene(s)
        self.assertTrue(result["ok"], result["issues"])

    def test_replacement_typed_projection_not_invalidated_by_stale_source(self):
        s = scene()
        s["fields"]["focus"] = field({"controls": {"projection": {"model": "rectilinear"}}},
                                      source="method:ds-spatial-parallel-projection")
        self.assertTrue(validate_scene(s)["ok"])

    def test_inactive_legacy_style_does_not_waive_camera_requirements(self):
        self.assertFalse(nonphotographic_medium({"style": {"status": "unknown", "value":"水墨"}}))

    def test_isometric_direction_sets_projection_without_discarding_focus(self):
        value = {"primary": "微缩模型", "controls": {"lens_character": {"bokeh": "round"}}}
        fields = apply_direction({"direction": "isometric-diorama", "fields": {"focus": field(value)}})["fields"]
        self.assertEqual(fields["style"]["value"]["render_medium"], "3d")
        self.assertEqual(fields["focus"]["value"]["primary"], value["primary"])
        self.assertEqual(fields["focus"]["value"]["controls"]["projection"], {"model": "orthographic"})
        self.assertEqual(fields["focus"]["value"]["controls"]["lens_character"], value["controls"]["lens_character"])
        s = scene()
        s["fields"].update(fields)
        report = camera_report(s["fields"])
        self.assertIsNone(report["fov_deg"])
        self.assertEqual(report["depth_of_field"]["status"], "unavailable")
