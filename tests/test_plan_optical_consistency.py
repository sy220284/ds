"""Plan-only projection and typed focus methods must respect optical owners."""
from copy import deepcopy
import unittest

from ds.compiler import compile_scene
from ds.composition_plan import CompositionPlanError, plan_composition
from ds.optics import camera_report
from test_composition_plan import scene as layout_scene
from test_typed_optics_routes import scene, field

def request(identity, *, scope="frame", params=None):
    layer = {"id": "optics", "role": "space", "method": identity, "scope": scope}
    if params is not None:
        layer["params"] = params
    return {"layers": [layer]}


class PlanOpticalConsistency(unittest.TestCase):
    def test_special_focus_plane_requires_explicit_typed_method_apply(self):
        for identity in ("atl-09-8184bf822c9c", "atl-09-ac28d091ba5c", "atl-09-f7da3ca3119d"):
            with self.subTest(identity=identity):
                original = scene()
                before = deepcopy(original)
                for apply in (False, True):
                    with self.assertRaises(CompositionPlanError) as caught:
                        plan_composition(original, request(identity), apply=apply)
                    self.assertEqual(caught.exception.code, "PLAN_TYPED_CONTROLS")
                self.assertEqual(original, before)
                original["fields"]["composition"] = field({"plan": request(identity)})
                compiled = compile_scene(original, delivery=True)
                self.assertFalse(compiled["ok"])
                self.assertIsNone(compiled["prompt"])
                self.assertIn("PLAN_TYPED_CONTROLS", {i["code"] for i in compiled["issues"]})

    def test_ordinary_focus_description_layer_remains_available(self):
        s = plan_composition(scene(), request("atl-09-6af9411c6431"))["scene"]
        self.assertTrue(compile_scene(s, delivery=True)["ok"])
        self.assertEqual(camera_report(s["fields"])["depth_of_field"]["status"], "finite")

    def test_global_parallel_plan_and_typed_projection_have_equivalent_lens_requirements(self):
        for identity, model in (
            ("ds-spatial-parallel-projection", "orthographic"),
            ("ds-spatial-isometric-projection", "orthographic"),
            ("ds-spatial-oblique-projection", "oblique"),
        ):
            with self.subTest(method=identity):
                base = scene()
                base["fields"]["style"] = field({"scope": "whole_frame", "render_medium": "3d"})
                plan_only = plan_composition(base, request(identity))["scene"]
                typed = deepcopy(base)
                typed["fields"]["focus"] = field({"controls": {"projection": {"model": model}}})
                for authored in (plan_only, typed):
                    del authored["fields"]["camera.lens_mm"]
                    result = compile_scene(authored, delivery=True)
                    self.assertTrue(result["ok"], result["issues"])
                    report = camera_report(authored["fields"])
                    self.assertEqual(report["model"], "authored_special_optics")
                    self.assertIsNone(report["fov_deg"])
                    self.assertEqual(report["depth_of_field"]["status"], "unavailable")
                    self.assertIn("field_of_view", report["estimate_blockers"])

    def test_local_parallel_layer_does_not_change_whole_image_optics(self):
        base = layout_scene()
        base["fields"]["style"] = field({"scope": "whole_frame", "render_medium": "3d"})
        local = plan_composition(base, request("ds-spatial-parallel-projection", scope="anchor:tpl-stair-upper"))["scene"]
        report = camera_report(local["fields"])
        self.assertEqual(report["model"], "rectilinear_thin_lens")
        del local["fields"]["camera.lens_mm"]
        result = compile_scene(local, delivery=True)
        self.assertIn(("MISSING_REQUIRED", "camera.lens_mm"),
                      {(i["code"], i["path"]) for i in result["issues"]})

    def test_invalid_projection_recipe_cannot_waive_lens_requirement(self):
        for raw in (
            request("ds-spatial-parallel-projection", params={"scale": 4}),
            {"version": 2, **request("ds-spatial-parallel-projection")},
            request("ds-spatial-parallel-projection", scope="anchor:missing"),
        ):
            with self.subTest(raw=raw):
                base = scene()
                base["fields"]["style"] = field({"scope": "whole_frame", "render_medium": "3d"})
                base["fields"]["composition"] = field({"plan": raw})
                del base["fields"]["camera.lens_mm"]
                result = compile_scene(base, delivery=True)
                self.assertFalse(result["ok"])
                self.assertIn("camera.lens_mm", result["coverage"]["missing"])
