import copy
import importlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.layout import LayoutError, reframe_plan


def active(value):
    return {"status": "specified", "value": value}


def anchor(name, label, box, **kwargs):
    return {"id": name, "label": label, "role": "关键区域", "box": box, **kwargs}


def scenario(*, gaze=None, crop=None, clearance=None):
    controls = {"bindings": {"eyes": "subject:a", "cup": "object:cup", "glass-cup": "reflection:object:cup"}}
    for name, value in (("gaze", gaze), ("crop", crop), ("outline_clearance", clearance)):
        if value is not None:
            controls[name] = value
    return {"schema_version": 1, "profile": "scene", "goal": "单帧观画布局", "fields": {
        "aspect_ratio": active("3:2"),
        "subjects.a.appearance": active("年轻成年访客"),
        "subjects.b.appearance": active("成年同伴"),
        "layout": active({"anchors": [
            anchor("eyes", "访客眉眼", [.44, .24, .08, .08], subject="a"),
            anchor("cup", "木桌右侧陶杯", [.67, .30, .12, .18], keep=False),
            anchor("glass-cup", "玻璃中映出的陶杯", [.17, .31, .06, .15], keep=False),
        ], "controls": controls}),
    }, "production": {"blocking": {"objects": {"cup": {"kind": "prop", "label": "陶杯"}}, "actors": {}}}}


def route(target, **kwargs):
    return {"actor": "a", "origin": "eyes", "target": target, **kwargs}


class GlobalLayoutControlsTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("ds.global_layout_controls"),
                             "Opt-in single-frame layout controls have not been implemented")
        self.controls = importlib.import_module("ds.global_layout_controls")

    def validate(self, scene):
        return {issue["code"] for issue in self.controls.validate_global_layout(scene)}

    def test_exact_direct_vs_reflection_visibility_and_label_projection(self):
        scene = scenario(gaze=[route("reflection:object:cup", anchor="glass-cup", direction="left")])
        scene["fields"]["framing"] = active({"visible": ["reflection:object:cup"], "excluded": ["object:cup"]})
        self.assertEqual(self.validate(scene), set())
        self.assertEqual(self.controls.project_global_framing(scene)["visible"], ["玻璃中映出的陶杯"])
        self.assertEqual(self.controls.project_global_framing(scene)["excluded"], ["木桌右侧陶杯"])
        self.assertEqual([item["id"] for item in self.controls.layout_for_global_prompt(scene)["anchors"]],
                         ["eyes", "glass-cup"])
        visual = self.controls.format_global_layout_controls(scene)
        self.assertIn("玻璃中映出的陶杯", visual)
        self.assertNotIn("reflection:", visual)
        scene["fields"]["framing"]["value"]["excluded"] = ["anchor:glass-cup"]
        self.assertIn("LAYOUT_CONTROL_VISIBILITY_CONFLICT", self.validate(scene))

    def test_no_visible_anchors_is_not_presented_as_a_visual_layout(self):
        scene = scenario()
        for item in scene["fields"]["layout"]["value"]["anchors"]:
            item["keep"] = False
        scene["fields"]["framing"] = active({"excluded": ["anchor:eyes", "object:cup", "reflection:object:cup"]})
        self.assertEqual(self.validate(scene), {"LAYOUT_CONTROL_NO_VISIBLE_ANCHORS"})

    def test_mirror_target_cannot_bind_direct_object_or_missing_actor(self):
        scene = scenario(gaze=[route("reflection:object:cup", anchor="cup")])
        self.assertIn("LAYOUT_CONTROL_GAZE_BINDING", self.validate(scene))
        scene["fields"]["layout"]["value"]["controls"]["gaze"] = [
            {"actor": "b", "origin": "eyes", "target": "camera:lens"}]
        self.assertIn("LAYOUT_CONTROL_GAZE_ORIGIN", self.validate(scene))

    def test_camera_has_no_canvas_endpoint_and_offscreen_requires_matching_side(self):
        for target, kwargs, expected in (
            ("camera:lens", {"anchor": "cup"}, "LAYOUT_CONTROL_GAZE_ENDPOINT"),
            ("camera:lens", {"direction": "left"}, "LAYOUT_CONTROL_GAZE_DIRECTION"),
            ("offscreen:left", {"direction": "right"}, "LAYOUT_CONTROL_GAZE_DIRECTION"),
            ("offscreen:left", {"direction": "up_left"}, None),
            ("camera:lens", {}, None),
        ):
            with self.subTest(target=target, kwargs=kwargs):
                scene = scenario(gaze=[route(target, **kwargs)])
                self.assertEqual(self.validate(scene), {expected} if expected else set())
                if expected is None:
                    self.assertEqual(self.controls.global_layout_report(scene)["gaze"][0]["geometry"], "not_assessed")

    def test_camera_gaze_requires_open_or_blinking_eyes_only_when_declared(self):
        scene = scenario(gaze=[route("camera:lens")])
        scene["fields"]["subjects.a.eyelids"] = active({"state": "closed", "description": "眼睑合上"})
        self.assertIn("LAYOUT_CONTROL_GAZE_EYELIDS_CONFLICT", self.validate(scene))
        scene["fields"]["subjects.a.eyelids"] = active({"state": "blinking", "description": "眼帘正掠过"})
        self.assertEqual(self.validate(scene), set())
        self.assertEqual(self.controls.layout_gaze_actor_ids(scene["fields"]), {"a"})

    def test_exact_unknown_anchor_reference_is_not_treated_as_a_free_text_label(self):
        scene = scenario()
        scene["fields"]["framing"] = active({"visible": ["anchor:missing", "杯口像一只半月"]})
        self.assertEqual(self.validate(scene), {"LAYOUT_CONTROL_UNKNOWN_ANCHOR"})
        scene["fields"]["framing"]["value"]["visible"].remove("anchor:missing")
        self.assertEqual(self.validate(scene), set())

    def test_geometry_checks_only_declared_boxes_and_separate_goal(self):
        scene = scenario(gaze=[route("object:cup", anchor="cup", direction="left")])
        self.assertIn("LAYOUT_CONTROL_GAZE_DIRECTION", self.validate(scene))
        scene["fields"]["layout"]["value"]["controls"]["gaze"][0]["direction"] = "right"
        self.assertEqual(self.controls.global_layout_report(scene)["gaze"][0]["geometry"], "supported_by_boxes")
        scene["fields"]["subjects.a.gaze"] = active({"target": "object:cup"})
        self.assertEqual(self.validate(scene), set())
        scene["fields"]["subjects.a.gaze"] = active({"target": "镜头"})
        self.assertIn("LAYOUT_CONTROL_GAZE_TARGET_CONFLICT", self.validate(scene))
        del scene["fields"]["subjects.a.gaze"]
        scene["fields"]["layout"]["value"]["anchors"][1]["box"] = [.47, .24, .12, .10]
        self.assertEqual(self.validate(scene), set())
        self.assertEqual(self.controls.global_layout_report(scene)["gaze"][0]["geometry"], "indeterminate_boxes")

    def test_unanchored_person_target_keeps_the_exact_actor_role(self):
        scene = scenario(gaze=[route("subject:b")])
        self.assertEqual(self.validate(scene), set())
        self.assertIn("视线指向主体 b", self.controls.format_global_layout_controls(scene))
        scene["production"]["cast"] = {"b": {"label": "窗边的同伴"}}
        self.assertIn("视线指向窗边的同伴", self.controls.format_global_layout_controls(scene))
        scene["fields"]["layout"]["value"]["controls"]["gaze"][0]["target"] = "reflection:subject:b"
        self.assertIn("视线指向窗边的同伴的倒影", self.controls.format_global_layout_controls(scene))

    def test_only_explicit_clearance_is_tested_no_generic_no_overlap(self):
        scene = scenario(clearance=[{"a": "eyes", "b": "cup", "min_gap": .16}])
        self.assertEqual(self.validate(scene), {"LAYOUT_CONTROL_OUTLINE_CLEARANCE"})
        scene["fields"]["layout"]["value"]["controls"]["outline_clearance"][0]["min_gap"] = .1
        self.assertEqual(self.validate(scene), set())
        self.assertIn("轮廓框至少间隔", self.controls.format_global_layout_controls(scene))
        scene["fields"]["layout"]["value"]["anchors"][1]["box"] = [.44, .24, .08, .08]
        del scene["fields"]["layout"]["value"]["controls"]["outline_clearance"]
        self.assertEqual(self.validate(scene), set())

    def test_reframe_honors_declared_target_exclusion_and_preserves_own_fields(self):
        scene = scenario(gaze=[route("object:cup", anchor="cup", direction="right")],
                         crop={"keep": ["cup"], "allow_crop": ["glass-cup"], "max_scale": 3})
        scene["fields"]["framing"] = active({"excluded": ["reflection:object:cup"]})
        original = copy.deepcopy(scene)
        plan = self.controls.reframe_global_layout(scene, "9:16", reframe_plan)
        layout = plan["scene"]["fields"]["layout"]["value"]
        self.assertEqual(scene, original)
        self.assertEqual(plan["dropped_anchor_ids"], ["glass-cup"])
        self.assertEqual([item["id"] for item in layout["anchors"]], ["eyes", "cup"])
        self.assertEqual(layout["controls"]["bindings"], {"eyes": "subject:a", "cup": "object:cup"})
        self.assertEqual(layout["controls"]["crop"]["allow_crop"], [])
        self.assertEqual(plan["scene"]["fields"]["framing"], original["fields"]["framing"])
        self.assertTrue(self.controls.global_layout_report(plan["scene"])["actual_image"] == "not_inspected")
        self.assertEqual(self.validate(plan["scene"]), set())

    def test_cropped_exact_anchor_remains_a_valid_exclusion_in_output(self):
        scene = scenario(gaze=[route("object:cup", anchor="cup", direction="right")])
        scene["fields"]["framing"] = active({"excluded": ["anchor:glass-cup"]})
        plan = self.controls.reframe_global_layout(scene, "9:16", reframe_plan)
        self.assertIn("glass-cup", plan["dropped_anchor_ids"])
        next_scene = plan["scene"]
        self.assertEqual(next_scene["fields"]["framing"]["value"]["excluded"], ["anchor:glass-cup"])
        self.assertEqual(self.validate(next_scene), set())
        self.assertNotIn("anchor:glass-cup", self.controls.project_global_framing(next_scene)["excluded"])

    def test_reframe_rejects_shift_or_magnification_outside_explicit_limits(self):
        for crop, code in (({"allow_shift": False}, "REFRAME_LAYOUT_SHIFT_FORBIDDEN"),
                           ({"max_scale": 2}, "REFRAME_LAYOUT_SCALE_EXCEEDED")):
            with self.subTest(crop=crop):
                scene = scenario(gaze=[route("object:cup", anchor="cup", direction="right")], crop=crop)
                with self.assertRaises(LayoutError) as caught:
                    self.controls.reframe_global_layout(scene, "9:16", reframe_plan)
                self.assertEqual(caught.exception.code, code)

    def test_crop_permissions_do_not_relax_layout_locks_or_linked_anchors(self):
        scene = scenario(crop={"allow_crop": ["eyes"]})
        self.assertEqual(self.validate(scene), {"LAYOUT_CONTROL_CROP_KEEP_CONFLICT"})
        scene = scenario(crop={"allow_crop": ["cup"]})
        scene["fields"]["layout"]["value"]["attention"] = ["cup"]
        self.assertEqual(self.validate(scene), {"LAYOUT_CONTROL_CROP_KEEP_CONFLICT"})
        scene = scenario(crop={"keep": ["cup"]})
        scene["fields"]["layout"]["locked"] = True
        with self.assertRaises(LayoutError) as caught:
            self.controls.reframe_global_layout(scene, "9:16", reframe_plan)
        self.assertEqual(caught.exception.code, "REFRAME_LOCKED_FIELD")

    def test_no_opt_in_does_not_change_old_crop_or_legacy_gaze(self):
        scene = scenario()
        del scene["fields"]["layout"]["value"]["controls"]
        self.assertEqual(self.validate(scene), set())
        self.assertEqual(self.controls.format_global_layout_controls(scene), "")
        self.assertEqual(self.controls.reframe_global_layout(scene, "9:16", reframe_plan),
                         reframe_plan(scene, "9:16"))

    def test_malformed_controls_gives_typed_errors_not_a_crash(self):
        scene = scenario(gaze=[route("camera:lens", direction=["left"])], crop={"allow_crop": ["unknown"], "max_scale": True})
        controls = scene["fields"]["layout"]["value"]["controls"]
        controls["bindings"]["cup"] = ["object:cup"]
        controls["bindings"]["phantom"] = "object:missing"
        self.assertTrue({"LAYOUT_CONTROL_BINDING_TARGET", "LAYOUT_CONTROL_UNKNOWN_ANCHOR", "LAYOUT_CONTROL_GAZE_DIRECTION",
                         "LAYOUT_CONTROL_CROP_SCALE"} <= self.validate(scene))
        self.assertIn("controls", self.controls.global_layout_controls_schema()["field"])

    def test_real_cli_validates_compiles_maps_and_reframes(self):
        payload = scenario(gaze=[route("object:cup", anchor="cup", direction="right")],
                           crop={"keep": ["cup"], "allow_crop": ["glass-cup"], "max_scale": 3})
        fixture = json.loads((Path(__file__).resolve().parents[1] / "examples" / "02-scene.json").read_text())
        payload["fields"] = {**fixture["fields"], **payload["fields"]}
        payload["fields"]["scene"] = active("安静的木屋，人物坐在桌边")
        payload["fields"]["framing"] = active({"description": "桌旁的访客半身构图", "excluded": ["reflection:object:cup"]})
        payload["fields"]["interaction"] = active("两位访客相邻而坐")
        for actor in ("a", "b"):
            payload["fields"].update({f"subjects.{actor}.{axis}": {"status": "not_applicable"}
                                      for axis in ("hair", "clothing", "pose", "expression", "gaze")})
        del payload["fields"]["subjects.a.gaze"]

        def cli(*args, result=0):
            completed = subprocess.run([sys.executable, "-m", "ds", *args, "--json"],
                                       input=json.dumps(payload, ensure_ascii=False), text=True, capture_output=True)
            self.assertEqual(completed.returncode, result, completed.stdout + completed.stderr)
            return json.loads(completed.stdout if completed.stdout else completed.stderr)

        self.assertTrue(cli("validate", "-", "--strict")["ok"])
        for style in ("full", "compact", "legacy"):
            prompt = cli("compile", "-", "--prompt-style", style)["prompt"]
            self.assertIn("访客眉眼的视线指向木桌右侧陶杯", prompt)
            self.assertNotIn("object:cup", prompt)
            self.assertEqual(prompt.count("玻璃中映出的陶杯"), 1, prompt)
        report = cli("layout-map", "-")["authored_controls"]
        self.assertEqual(report["gaze"][0]["geometry"], "supported_by_boxes")
        self.assertEqual(report["actual_image"], "not_inspected")
        plan = cli("reframe", "-", "--ratio", "9:16", "--plan")
        self.assertEqual(plan["dropped_anchor_ids"], ["glass-cup"])
        self.assertAlmostEqual(plan["layout_controls"]["magnification"], 8 / 3)



if __name__ == "__main__":
    unittest.main()
