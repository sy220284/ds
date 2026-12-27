"""Only unambiguous vertical camera directions constrain a declared pitch."""

from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from ds.cli import _apply_method, _CommandError, main
from ds.compiler import compile_scene, validate_scene
from ds.methods import render_method
from ds.optics import camera_report
from test_compiler import add_subject, field, make_scene

_CONFLICT = "OPTICS_ANGLE_INTENT_CONFLICT"
_PITCH = "camera.orientation.pitch_deg"
_TOP_DOWN = "从花房正上方垂直俯拍"


def shot(angle, orientation):
    scene = make_scene()
    scene["fields"]["camera.angle"] = field(angle)
    scene["fields"]["camera.orientation"] = field(orientation)
    return scene


class CameraIntentTests(unittest.TestCase):
    def assert_conflict(self, output):
        self.assertFalse(output.get("ok", True), output.get("issues"))
        conflicts = [issue for issue in output["issues"] if issue["code"] == _CONFLICT]
        self.assertEqual(len(conflicts), 1, output["issues"])
        self.assertEqual(conflicts[0]["path"], _PITCH)
        self.assertEqual(conflicts[0]["severity"], "error")

    def cli_json(self, args):
        stream = io.StringIO()
        with redirect_stdout(stream):
            status = main(args)
        return status, json.loads(stream.getvalue())

    def test_explicit_vertical_intent_blocks_shallow_pitch_in_all_validators(self):
        scene = shot(_TOP_DOWN, {"yaw_deg": 15, "pitch_deg": -5, "roll_deg": 0})
        for strict in (False, True):
            self.assert_conflict(validate_scene(scene, strict=strict))
            result = compile_scene(scene, strict=strict)
            self.assert_conflict(result)
            self.assertIsNone(result["prompt"])
        self.assert_conflict(camera_report(scene["fields"]))

    def test_explicit_looking_straight_up_respects_sign_and_one_degree_boundary(self):
        for pitch in (-90, 0, 5, 88.99):
            with self.subTest(pitch=pitch):
                self.assert_conflict(compile_scene(shot("镜头垂直向上拍摄。", {"pitch_deg": pitch})))
        for angle, pitch in [
            ("镜头垂直向上拍摄。", 89),
            ("垂直仰拍", 90),
            ("从花房正上方垂直俯拍", -90),
            ("正上方垂直向下拍摄", -89),
        ]:
            with self.subTest(angle=angle):
                result = compile_scene(shot(angle, {"pitch_deg": pitch}))
                self.assertTrue(result["ok"], result["issues"])

    def test_skips_text_without_an_absolute_single_view_and_does_not_infer_pitch(self):
        for angle in (
            "高机位俯拍，从肩后看见一小段桌面",
            "不是垂直俯拍",
            "不从花房正上方垂直俯拍",
            "避免从花房正上方垂直俯拍",
            "从花房正上方垂直俯拍或用斜高机位",
            "镜头正对倾斜的画板垂直俯拍",
            "上一个镜头垂直俯拍，这个镜头微俯",
            "主体正上方有窗，画内垂直线保持笔直",
            "光轴直指地面（约 90° 俯视）是备用角度",
        ):
            with self.subTest(angle=angle):
                result = compile_scene(shot(angle, {"pitch_deg": -5}))
                self.assertTrue(result["ok"], result["issues"])
        for orientation in (
            field({"yaw_deg": 15, "roll_deg": 3}),
            field(None, "not_applicable"),
            field(None, "unknown"),
        ):
            with self.subTest(orientation=orientation):
                scene = shot(_TOP_DOWN, {"pitch_deg": -5})
                scene["fields"]["camera.orientation"] = orientation
                self.assertTrue(compile_scene(scene)["ok"])
        scene = shot(_TOP_DOWN, {"pitch_deg": -5})
        scene["fields"]["camera.angle"] = field(None, "not_applicable")
        self.assertTrue(compile_scene(scene)["ok"])

    def test_revise_and_cli_report_allow_repair_without_changing_other_fields(self):
        initial = shot("窗侧微俯", {"pitch_deg": -5, "roll_deg": 2})
        with tempfile.TemporaryDirectory() as folder:
            scene_path = Path(folder) / "scene.json"
            edits_path = Path(folder) / "edits.json"
            scene_path.write_text(json.dumps(initial, ensure_ascii=False), encoding="utf-8")
            edits_path.write_text(json.dumps({"camera.angle": _TOP_DOWN}, ensure_ascii=False), encoding="utf-8")
            code, failed = self.cli_json(["revise", str(scene_path), "--changes", str(edits_path)])
            self.assertEqual(code, 2)
            self.assert_conflict(failed)

            broken = deepcopy(initial)
            broken["fields"]["camera.angle"] = field(_TOP_DOWN)
            scene_path.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
            code, failed_report = self.cli_json(["camera-report", str(scene_path)])
            self.assertEqual(code, 2)
            self.assert_conflict(failed_report)

            edits_path.write_text(json.dumps({"camera.orientation": {"pitch_deg": -90, "roll_deg": 2}}), encoding="utf-8")
            code, updated = self.cli_json(["revise", str(scene_path), "--changes", str(edits_path)])
            self.assertEqual(code, 0, updated)
            changed = [path for path in broken["fields"] if broken["fields"][path] != updated["fields"][path]]
            self.assertEqual(changed, ["camera.orientation"])
            scene_path.write_text(json.dumps(updated, ensure_ascii=False), encoding="utf-8")
            code, report = self.cli_json(["camera-report", str(scene_path)])
            self.assertEqual(code, 0, report)
            self.assertEqual(report["orientation"], {"pitch_deg": -90, "roll_deg": 2})

    def test_named_vertical_preset_does_not_overwrite_a_contradictory_pitch(self):
        vertical = render_method("atl-03-948d90b1b3b0", {"roll_deg": 18})
        scene = shot("窗侧微俯", {"pitch_deg": -5})
        snapshot = deepcopy(scene)
        with self.assertRaises(_CommandError) as caught:
            _apply_method(scene, vertical, subject=None, append=False)
        self.assert_conflict(caught.exception.data)
        self.assertEqual(scene, snapshot)

        scene["fields"]["camera.orientation"] = field({"pitch_deg": -90})
        applied = _apply_method(scene, vertical, subject=None, append=False)
        self.assertEqual(applied["fields"]["camera.orientation"]["value"], {"pitch_deg": -90})
        self.assertTrue(compile_scene(applied)["ok"])

        # From a scene without typed pitch, the original preset still works.
        del scene["fields"]["camera.orientation"]
        self.assertTrue(compile_scene(_apply_method(scene, vertical, subject=None, append=False))["ok"])
        # The exact high-angle catalogue recipe has its own explicit
        # 35-degree parameter. Do not guess pitch from arbitrary prose, but
        # do reject a stale independent typed pitch from a previous shot.
        current = shot("窗侧微俯", {"pitch_deg": -5})
        add_subject(current, "a")
        broad = render_method("atl-03-2797b6b61a18")
        with self.assertRaises(_CommandError) as caught:
            _apply_method(current, broad, subject=None, append=False)
        self.assert_conflict(caught.exception.data)
        current["fields"]["camera.orientation"] = field({"pitch_deg": -35})
        self.assertTrue(compile_scene(_apply_method(current, broad, subject=None, append=False))["ok"])


if __name__ == "__main__":
    unittest.main()
