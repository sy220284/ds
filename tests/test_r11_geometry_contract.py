"""Regression tests for provable frame-local geometry, not image inference."""
import copy
import json
from pathlib import Path
import unittest

from ds.compiler import compile_scene
from ds.frame_coordination import require_coordination
from ds.art_routes import recommend_route

ROOT = Path(__file__).resolve().parents[1]

def fixture(name="00-portrait-single.json"):
    return json.loads((ROOT / "examples" / name).read_text())

def put(scene, path, value):
    scene["fields"][path] = {"status": "specified", "value": value}

def anchor(identity, label, role, box, subject=None):
    return dict(id=identity, label=label, role=role, box=box, **({"subject": subject} if subject else {}))

def admitted(scene):
    return require_coordination(compile_scene(scene, delivery=True))

class GeometryContracts(unittest.TestCase):
    def reject(self, scene, code):
        result = admitted(scene)
        self.assertFalse(result["ok"], result.get("prompt"))
        self.assertIn(code, {i["code"] for i in result["issues"]}, result["issues"])

    def test_full_figure_must_contain_same_actor_face(self):
        s = fixture()
        put(s, "framing", "全身")
        put(s, "layout", {"anchors": [
            anchor("figure", "全身", "人物全身", [.1,.1,.25,.8], "a"),
            anchor("face", "面部", "面部", [.7,.2,.2,.5], "a"),
        ]})
        self.reject(s, "FIGURE_ANCHOR_CONTAINMENT")
        s["fields"]["layout"]["value"]["anchors"][1]["box"] = [.17,.12,.1,.12]
        self.assertTrue(admitted(s)["ok"])

    def test_explicit_entity_binding_has_same_containment_contract(self):
        s = fixture()
        put(s, "framing", "全身")
        put(s, "layout", {"anchors":[
            anchor("figure", "全身", "人物全身", [.1,.1,.25,.8]),
            anchor("face", "面部", "面部", [.7,.2,.2,.5])],
            "controls":{"bindings":{"figure":"subject:a", "face":"subject:a"}}})
        self.reject(s, "FIGURE_ANCHOR_CONTAINMENT")
        s["fields"]["layout"]["value"]["controls"]["bindings"]["face"] = "reflection:subject:a"
        self.assertTrue(admitted(s)["ok"])

    def test_typed_global_distance_conflict(self):
        s = fixture("03-product.json")
        put(s, "framing", {"shot":"远景", "description":"近景"})
        self.reject(s, "FRAME_DISTANCE_CONFLICT")

    def test_full_body_long_distance_are_independent_axes(self):
        s = fixture()
        put(s, "framing", {"shot":"全身", "description":"远景"})
        self.assertTrue(admitted(s)["ok"])

    def test_multiple_actors_same_unscoped_crop_conflict(self):
        s = fixture("01-portrait.json")
        put(s, "framing", {"shot":"全身", "description":"半身"})
        self.reject(s, "FRAME_SHOT_SCALE_CONFLICT")

    def test_single_subject_all_frame_axes_are_checked(self):
        s = fixture()
        put(s, "framing", {"shot":"全身", "kind":"半身"})
        self.reject(s, "FRAME_SHOT_SCALE_CONFLICT")

    def test_horizontal_frame_cannot_have_vertical_ratio(self):
        s = fixture("09-camera-light.json")
        put(s, "aspect_ratio", "9:16")
        self.reject(s, "FRAME_ASPECT_DIRECTION_CONFLICT")

    def test_explicit_single_position_level_pitch_conflict(self):
        s = fixture()
        put(s, "camera.orientation", {"pitch_deg":89})
        self.reject(s, "OPTICS_ANGLE_INTENT_CONFLICT")

    def test_implicit_keep_requires_lower_endpoint(self):
        s = fixture()
        put(s, "framing", {"shot":"胸部以上"})
        put(s, "layout", {"anchors":[anchor("left_foot", "左脚", "动作细节", [.3,.8,.2,.1], "a")]})
        self.reject(s, "COHERENCE_CROP_VISIBILITY_CONFLICT")

    def test_gaze_origin_is_not_shoe(self):
        s = fixture()
        put(s, "subjects.a.gaze", {"target":"camera:lens"})
        put(s, "layout", {"anchors":[anchor("shoe", "左鞋", "鞋子", [.2,.8,.1,.1], "a")],
                          "controls":{"gaze":[{"actor":"a", "origin":"shoe", "target":"camera:lens"}]}})
        self.reject(s, "LAYOUT_CONTROL_GAZE_ORIGIN")

    def test_eye_id_alone_does_not_prove_region(self):
        s = fixture()
        put(s, "subjects.a.gaze", {"target":"camera:lens"})
        put(s, "layout", {"anchors":[anchor("face", "手腕的戒指", "主体", [.2,.3,.1,.1], "a")],
                          "controls":{"gaze":[{"actor":"a", "origin":"face", "target":"camera:lens"}]}})
        self.reject(s, "LAYOUT_CONTROL_GAZE_ORIGIN")

    def test_exact_eye_region_aliases_support_gaze(self):
        for label in ("眼部特写", "Eyes", "eye region", "left eye"):
            with self.subTest(label=label):
                s = fixture()
                put(s, "subjects.a.gaze", {"target":"camera:lens"})
                put(s, "layout", {"anchors":[anchor("eye-detail", label, "人物局部", [.2,.3,.1,.1], "a")],
                                  "controls":{"gaze":[{"actor":"a", "origin":"eye-detail", "target":"camera:lens"}]}})
                self.assertTrue(admitted(s)["ok"], admitted(s)["issues"])

    def test_eye_shaped_jewelry_does_not_prove_gaze_region(self):
        s = fixture()
        put(s, "subjects.a.gaze", {"target":"camera:lens"})
        put(s, "layout", {"anchors":[anchor("eye-detail", "眼形戒指", "饰品", [.2,.3,.1,.1], "a")],
                          "controls":{"gaze":[{"actor":"a", "origin":"eye-detail", "target":"camera:lens"}]}})
        self.reject(s, "LAYOUT_CONTROL_GAZE_ORIGIN")

    def test_english_hidden_left_eye_cannot_be_gaze_origin(self):
        s = fixture()
        put(s, "subjects.a.gaze", {"target":"camera:lens"})
        put(s, "framing", {"excluded":["subject:a.left_eye"]})
        put(s, "layout", {"anchors":[anchor("eye-detail", "left eye", "人物局部", [.2,.3,.1,.1], "a")],
                          "controls":{"gaze":[{"actor":"a", "origin":"eye-detail", "target":"camera:lens"}]}})
        self.reject(s, "LAYOUT_CONTROL_GAZE_ORIGIN")

    def test_hidden_left_eye_cannot_be_gaze_origin(self):
        s = fixture()
        put(s, "subjects.a.gaze", {"target":"camera:lens"})
        put(s, "framing", {"excluded":["subject:a.left_eye"]})
        put(s, "layout", {"anchors":[anchor("left-eye", "左眼", "左眼", [.2,.3,.1,.1], "a")],
                          "controls":{"gaze":[{"actor":"a", "origin":"left-eye", "target":"camera:lens"}]}})
        self.reject(s, "LAYOUT_CONTROL_GAZE_ORIGIN")

    def test_goal_primary_conflicts_with_manual_layout(self):
        s = fixture("02-scene.json")
        s["goal"] = "第一眼看玻璃窗。"
        put(s, "layout", {"anchors":[anchor("leaf","近景叶丛","遮挡物",[.1,.2,.2,.5]),
                                      anchor("window","玻璃窗","主体",[.35,.2,.4,.5])],
                          "attention":["leaf","window"]})
        self.reject(s, "HARMONY_PRIORITY_CONFLICT")

    def test_goal_primary_conflicts_with_anchor_duty_without_attention(self):
        s = fixture("02-scene.json")
        s["goal"] = "第一眼看玻璃窗。"
        put(s, "layout", {"anchors":[anchor("leaf","近景叶丛","遮挡物",[.1,.2,.2,.5]),
                                      anchor("window","玻璃窗","主体",[.35,.2,.4,.5])]})
        duty = {"anchor":"leaf","role":"primary","reason":"首读区域"}
        put(s, "scene", {"description":"温室","controls":{"element_duties":[duty]}})
        self.reject(s, "HARMONY_PRIORITY_CONFLICT")
        s["fields"]["scene"]["value"]["controls"]["element_duties"][0]["anchor"] = "window"
        self.assertTrue(admitted(s)["ok"])

    def test_goal_primary_conflicts_with_uniquely_bound_object_duty(self):
        s = fixture("02-scene.json")
        s["goal"] = "第一眼看玻璃窗。"
        put(s, "layout", {"anchors":[anchor("leaf","近景叶丛","遮挡物",[.1,.2,.2,.5]),
                                      anchor("window","玻璃窗","主体",[.35,.2,.4,.5])],
                          "controls":{"bindings":{"leaf":"object:plant","window":"object:window"}}})
        s["production"] = {"blocking":{"objects":{"plant":{"kind":"prop","label":"叶丛"},"window":{"kind":"prop","label":"玻璃窗"}},"actors":{}}}
        put(s, "scene", {"description":"温室","controls":{"element_duties":[{"object":"plant","role":"primary","reason":"首读区域"}]}})
        self.reject(s, "HARMONY_PRIORITY_CONFLICT")
        s["fields"]["scene"]["value"]["controls"]["element_duties"][0]["object"] = "window"
        self.assertTrue(admitted(s)["ok"])

    def test_object_duty_does_not_guess_between_two_bound_regions(self):
        s = fixture("02-scene.json")
        s["goal"] = "第一眼看玻璃窗。"
        put(s, "layout", {"anchors":[anchor("frame","木框","边缘",[.1,.2,.2,.5]),
                                      anchor("window","玻璃窗","主体",[.35,.2,.4,.5])],
                          "controls":{"bindings":{"frame":"object:window","window":"object:window"}}})
        s["production"] = {"blocking":{"objects":{"window":{"kind":"prop","label":"玻璃窗"}},"actors":{}}}
        put(s, "scene", {"description":"温室","controls":{"element_duties":[{"object":"window","role":"primary","reason":"首读区域"}]}})
        self.assertTrue(admitted(s)["ok"])

    def test_old_kept_face_anchor_cannot_survive_partial_hands_scope(self):
        s = fixture("07-layout.json")
        put(s, "framing", {"description":"手部局部", "subject_visibility":{"a":{"mode":"partial","parts":["hands"]},"b":{"mode":"offscreen"}}})
        self.reject(s, "FIGURE_SCOPE_CONFLICT")

    def test_route_eye_anchor_cannot_bind_hand(self):
        from test_art_routes import PORTRAIT, portrait_request, ref
        s = fixture()
        put(s, "layout", {"anchors":[anchor("hands","手与书","次读",[.25,.15,.24,.32],"a"),
                                      anchor("window","窗框","背景",[.82,.15,.1,.5])],
                          "attention":["hands","window"]})
        req = portrait_request("左侧纵向三分线",ref("anchor:window"),ref("anchor:hands"),ref("anchor:window"),ref("anchor:window"))
        req["bindings"]["eye_anchor"] = ref("anchor:hands")
        result = recommend_route(s, PORTRAIT, req)
        self.assertIn("ROUTE_EYE_BINDING_REQUIRED", {i["code"] for i in result["reasons"]})
        self.assertIsNone(result["recommended"])
