"""Regression probes for specification consistency. No rendered image is implied."""
from copy import deepcopy
import json
import math
import unittest

from ds.compiler import compile_scene, validate_scene
from ds.compact_prompt import layered_prompt
from ds.composition_plan import CompositionPlanError, plan_composition
from ds.frame_review import frame_review_plan
from ds.layout_geometry import guides
from ds.light_study import LightStudyError, build_light_study
from ds.optics import camera_report
from ds.scene_templates import plan_scene_template
from ds.series import audit_series
from test_composition_plan import ROOT, THIRDS, FOREGROUND, scene, layer
from test_light_study import portrait
from test_reframe_typed_visibility import scene as window
from test_template_walkthrough import PARAMS, scene as visitor


def example(name):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def planned(source, *layers):
    return plan_composition(source, {"layers": list(layers)})["scene"]


def coordinated():
    return plan_composition(scene(), example("18-coordinated-composition-plan.json"))["scene"]


TONE = "ds-aesthetic-tonal-scale"


class CompositionConsistency(unittest.TestCase):
    def test_geometry_after_move_and_direct_strict_validation(self):
        for prop, value, code in (("safe", {"left": .2}, "SAFE_MARGIN"),
                                  ("reserved", [{"id": "text", "label": "标题", "box": [.1,.2,.1,.1]}],
                                   "RESERVED_CONFLICT")):
            s = window()
            s["fields"]["layout"]["value"][prop] = value
            self.assertIn("LAYOUT_CONTROL_" + code, {i["code"] for i in validate_scene(s, strict=True)["issues"]})
        s = window()
        s["fields"]["layout"]["value"]["reserved"] = [
            {"id": "text", "label": "标题", "box": [.31,.2,.1,.2]}]
        self.assertTrue(validate_scene(s, strict=True)["ok"])
        with self.assertRaises(CompositionPlanError) as caught:
            planned(s, layer("shift", THIRDS, "skeleton", bindings={"subject": "anchor:window"}))
        self.assertIn("LAYOUT_CONTROL_RESERVED_CONFLICT", str(caught.exception.details))

    def test_actorless_thirds_requires_an_explicit_geometry_anchor(self):
        base = window()
        result = planned(base, layer("shift", THIRDS, "skeleton", bindings={"subject": "anchor:window"}))
        rendered = compile_scene(result)
        self.assertTrue(rendered["ok"])
        self.assertIn("远端窗框」中心放在左侧纵向三分线", rendered["prompt"])
        self.assertNotIn("视线预留", rendered["prompt"])
        with self.assertRaises(CompositionPlanError) as caught:
            planned(base, layer("shift", THIRDS, "skeleton"))
        self.assertEqual(caught.exception.code, "PLAN_ACTOR_REQUIREMENT")

    def test_no_controls_excluded_anchor(self):
        s = window()
        self.assertNotIn("sign", [x["expected"]["anchor"] for x in frame_review_plan(s)["requirements"]
                                  if x["kind"] == "anchor"])
        s["fields"]["layout"]["value"]["anchors"][1]["keep"] = True
        self.assertIn("LAYOUT_CONTROL_VISIBILITY_CONFLICT", {i["code"] for i in validate_scene(s)["issues"]})

    def test_guide_cannot_silently_detach(self):
        name = "remote-anchor-negative-space"
        s = plan_scene_template(visitor(), name, {"actor": "visitor", **PARAMS[name]})["scene"]
        with self.assertRaises(CompositionPlanError) as caught:
            planned(s, layer("shift", THIRDS, "skeleton", params={"subject_line": "右侧纵向三分线"},
                             bindings={"subject": "anchor:tpl-remote-person"}))
        self.assertIn("TEMPLATE_GUIDE_DETACHED", str(caught.exception.details))

    def test_projection_and_key_side(self):
        s = example("09-camera-light.json")
        projected = planned(s, layer("parallel", "ds-spatial-parallel-projection"))
        report = camera_report(projected["fields"])
        self.assertIsNone(report["fov_deg"])
        self.assertEqual(report["depth_of_field"]["status"], "unavailable")
        light = s["fields"]["light"]["value"]
        light.pop("description")
        light["lights"][0]["azimuth_deg"] = 45
        shadow = layer("shadow", "atl-08-c4b660dbe054")
        self.assertIn("主光从画面右上照来", compile_scene(planned(s, shadow))["prompt"])
        shadow["params"]["key_side"] = "从画面左上照来"
        with self.assertRaises(CompositionPlanError) as caught:
            planned(s, shadow)
        self.assertEqual(caught.exception.code, "PLAN_KEY_DIRECTION")

    def test_tone_binding_conflict_and_study(self):
        tone = layer("tone", TONE, "look", bindings={"subject": "anchor:tpl-stair-upper"})
        s = planned(scene(), tone)
        self.assertIn("影调服务石质旋梯的远层弧边", compile_scene(s)["prompt"])
        with self.assertRaises(CompositionPlanError):
            planned(s, layer("other", TONE, "look", params={"scale": "低短调"}))
        base = planned(portrait(), layer("tone", TONE, "look"))
        base["fields"]["light"]["locked"] = True
        before = deepcopy(base)
        shots = build_light_study(base, mode="tonality")["shots"]
        self.assertEqual(base, before)
        for shot in shots:
            self.assertEqual(shot["scene"]["fields"]["light"], base["fields"]["light"])
            self.assertIn("整体采用" + shot["label"], shot["prompt"])
            self.assertEqual({x["label"] for x in shots if x["label"] in shot["prompt"]}, {shot["label"]})
        with self.assertRaises(LightStudyError):
            build_light_study(base)
        base["fields"]["composition"]["locked"] = True
        with self.assertRaises(LightStudyError):
            build_light_study(base, mode="tonality")

    def test_reading_order_review_and_series(self):
        s = coordinated()
        for compact in (False, True):
            text = layered_prompt(compile_scene(s), compact=compact)["prompt"]
            self.assertEqual(text.count("阅读顺序"), 1)
            self.assertNotIn("观画顺序", text)
            self.assertNotIn("眼位附近", text)
            self.assertNotIn("。。", text)
        checks = [x for x in frame_review_plan(s)["requirements"] if x["kind"] == "composition_check"]
        self.assertTrue(any(x["expected"]["method"] == THIRDS for x in checks))
        other = deepcopy(s)
        other["fields"]["layout"]["value"]["controls"]["geometry"][0]["clockwise"] = False
        self.assertEqual(audit_series([s, other])["pairs"][0]["kind"], "near")
        s["fields"]["visual_priority"] = {"status": "specified", "value": "anchor:tpl-stair-person"}
        self.assertIn("PLAN_PRIORITY_CONFLICT", {i["code"] for i in validate_scene(s)["issues"]})

    def test_carrier_warning_and_fractional_spiral(self):
        s = planned(scene(), layer("fg", FOREGROUND))
        self.assertIn("PLAN_CARRIERS_UNCONFIRMED", {i["code"] for i in validate_scene(s)["issues"]})
        row = {"kind": "golden_spiral", "id": "spiral", "turns": .26, "box": [0,0,1,1]}
        x, y = guides({"geometry": [row]}, {"aspect_ratio": {"status": "specified", "value": "1:1"}})[0]["paths"][0][-1]
        self.assertAlmostEqual(math.atan2(y-.5, x-.5), math.tau * .26)
