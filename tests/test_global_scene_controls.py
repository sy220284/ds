"""Optional single-frame controls retain both legacy and numeric owners."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.global_scene_controls import (
    format_global_scene, global_scene_controls_schema, optical_estimate_blockers,
    split_scene_controls, validate_global_scene,
)


def field(value, status="specified"):
    return {"value":value,"status":status}


class GlobalSceneControlsTests(unittest.TestCase):
    def test_opt_in_only_under_known_legacy_parent_and_preserves_original(self):
        sample = {"description":"窗外工作台", "controls":{"spatial_guides":[
            {"kind":"leading_line","carrier":"已有台面边线","cue":"沿斜边把视线带回工件"},
        ]}}
        raw = deepcopy(sample)
        base, controls = split_scene_controls("scene",sample)
        self.assertEqual(base,{"description":"窗外工作台"})
        self.assertEqual(controls,raw["controls"])
        self.assertEqual(sample,raw)
        self.assertEqual(split_scene_controls("style",sample),(sample,None))
        self.assertEqual(split_scene_controls("scene","旧版场景原文"),("旧版场景原文",None))
        self.assertEqual(format_global_scene("scene","旧版场景原文"),[])
        self.assertEqual(split_scene_controls("scene",{"controls":sample["controls"]}),(None,sample["controls"]))
        self.assertIn("台面边线",format_global_scene("scene",sample)[0])

    def test_scene_three_channels_are_independent_and_explicit(self):
        raw = {"controls":{
            "spatial_guides":[{"kind":"horizon","carrier":"已有江面远岸","cue":"远岸的横线仍然可读"}],
            "atmospheric_media":[{"medium":"mist","region":"远岸水面上方","density":"light","cue":"亮面边缘略柔"}],
            "event_beat":{"event":"信封交接","phase":"in_progress","evidence":"两手还在接触同一条边"},
        }}
        self.assertEqual(validate_global_scene({"scene":field(raw)}),[])
        lines = format_global_scene("scene",raw)
        self.assertEqual(len(lines),3)
        for expected,line in zip(("江面远岸","远岸水面上方","信封交接"),lines):
            self.assertIn(expected,line)
        self.assertNotIn("时间线","；".join(lines))
        self.assertEqual(len(format_global_scene("scene",{"controls":{"event_beat":raw["controls"]["event_beat"]}})),1)

    def test_rejects_empty_unknown_or_malformed_controls_without_rendering(self):
        invalid = (
            {"controls":None}, {"controls":{}}, {"controls":{"cinematic":True}},
            {"controls":{"spatial_guides":[]}},
            {"controls":{"spatial_guides":[{"kind":"leading_line","carrier":"路径边","cue":"读出引导","box":[0,0,1,1]}]}},
            {"controls":{"event_beat":{"event":"过门","phase":"next_shot"}}},
            {"controls":{"atmospheric_media":[{"medium":"mist","region":" ", "density":"light"}]}},
        )
        for value in invalid:
            with self.subTest(value=value):
                issues = validate_global_scene({"scene":field(value)})
                self.assertTrue(issues)
                self.assertTrue(all(row["severity"]=="error" for row in issues))
                self.assertEqual(format_global_scene("scene",value),[])
        self.assertEqual(validate_global_scene({"scene":field({"controls":None},"unknown")}),[])

    def test_projection_separates_sensor_focal_length_and_focus_distance(self):
        value = {"primary":"主体近侧眼","controls":{
            "projection":{"model":"anamorphic","squeeze":1.5},
            "lens_character":{"distortion":"barrel","bokeh":"oval"},
            "focal_plane":{"mode":"tilted","orientation":"清晰带从右下向左上"},
        }}
        fields = {
            "focus":field(value),"camera.sensor":field({"width_mm":36,"height_mm":24}),
            "camera.lens_mm":field(52),"camera.focus_distance_m":field(1.8),
            "camera.orientation":field({"pitch_deg":6}),
        }
        original = deepcopy(fields)
        self.assertEqual(validate_global_scene(fields),[])
        lines = format_global_scene("focus",value)
        self.assertEqual(len(lines),3)
        self.assertIn("1.5",lines[0])
        self.assertIn("桶形",lines[1])
        self.assertIn("右下向左上",lines[2])
        self.assertNotIn("52", "；".join(lines))
        self.assertEqual(fields,original)
        self.assertEqual(set(optical_estimate_blockers(fields)),{"field_of_view","depth_of_field"})

    def test_distinct_optical_blockers_only_suppress_unsupported_estimates(self):
        def query(controls):
            return optical_estimate_blockers({"focus":field({"controls":controls})})
        self.assertEqual(query({"focal_plane":{"mode":"split","zones":["前景手指","后景窗外"]}}).keys(),{"depth_of_field"})
        self.assertEqual(query({"projection":{"model":"rectilinear"},"focal_plane":{"mode":"normal"}}),{})
        for model in ("orthographic","fisheye","anamorphic"):
            self.assertEqual(query({"projection":{"model":model}}).keys(),{"field_of_view","depth_of_field"})
        self.assertEqual(optical_estimate_blockers({"focus":field({"controls":{"projection":{"model":"fisheye"}}},"unknown")}),{})
        self.assertEqual(query({"lens_character":{"distortion":"barrel"}}),{})

    def test_projection_controls_do_not_claim_camera_values_or_invalid_squeeze(self):
        controls = (
            {"projection":{"model":"rectilinear","squeeze":2}},
            {"projection":{"model":"anamorphic","squeeze":True}},
            {"projection":{"model":"anamorphic","squeeze":float("inf")}},
            {"focal_plane":{"mode":"tilted","pitch_deg":20}},
            {"lens_character":{"focal_mm":50}},
            {"focal_plane":{"mode":"normal","zones":["桌边","门后"]}},
        )
        for unsupported in controls:
            with self.subTest(controls=unsupported):
                self.assertTrue(validate_global_scene({"focus":field({"controls":unsupported})}))

    def test_camera_subject_environment_apparent_motion_are_not_cross_filled(self):
        focus = {"controls":{
            "camera_motion":{"effect":"pan","direction":"left_to_right"},
            "subject_motion":[{"subject":"a","effect":"freeze","region":"眼睛与眉梢"},
                              {"subject":"a","effect":"trace","region":"指尖","strength":"subtle"}],
            "environment_motion":[{"element":"窗纱","effect":"trace","direction":"down"}],
        }}
        fields = {"motion":field(focus),"subjects.a.appearance":field("虚构人物"),
                  "camera.aperture":field(2.8)}
        self.assertEqual(validate_global_scene(fields,{"a"}),[])
        lines = format_global_scene("motion",focus)
        self.assertEqual(len(lines),4)
        self.assertIn("镜头动感",lines[0])
        self.assertIn("眼睛与眉梢",lines[1])
        self.assertIn("指尖",lines[2])
        self.assertIn("窗纱",lines[3])
        self.assertNotIn("快门", "；".join(lines))
        self.assertEqual(len(format_global_scene("motion",{"controls":{"camera_motion":{"effect":"locked"}}})),1)

    def test_implicit_or_unknown_motion_subject_and_duplicate_exact_scope_fail(self):
        for rows in ([{"effect":"freeze"}],
                     [{"subject":"b","effect":"freeze"}],
                     [{"subject":"a","effect":"freeze","region":"手"},{"subject":"a","effect":"trace","region":"手"}]):
            with self.subTest(rows=rows):
                fields = {"motion":field({"controls":{"subject_motion":rows}}),
                          "subjects.a.appearance":field("虚构人物")}
                self.assertTrue(validate_global_scene(fields))
        self.assertEqual(validate_global_scene({
            "motion":field({"controls":{"subject_motion":[{"subject":"main","effect":"freeze"}]}}),
            "character.appearance":field("虚构人物"),
        }),[])

    def test_static_motion_does_not_accept_direction_but_can_preserve_cue(self):
        value = {"controls":{"camera_motion":{"effect":"locked","direction":"left_to_right"}}}
        self.assertTrue(validate_global_scene({"motion":field(value)}))
        value = {"controls":{"environment_motion":[{"element":"窗纱","effect":"still","cue":"原轮廓稳定"}]}}
        self.assertEqual(validate_global_scene({"motion":field(value)}),[])
        self.assertIn("原轮廓稳定",format_global_scene("motion",value)[0])

    def test_real_compilation_keeps_authored_settings_and_no_raw_control_keys(self):
        root = Path(__file__).resolve().parents[1]
        base = json.loads((root / "examples/01-portrait.json").read_text(encoding="utf-8"))
        base["fields"]["scene"]["value"] = {
            "description":"保留作者原有候车站",
            "controls":{"atmospheric_media":[{"medium":"mist","region":"沿远岸","density":"light"}]},
        }
        base["fields"]["focus"] = field({"controls":{"projection":{"model":"fisheye"}}})
        base["fields"]["motion"] = field({"controls":{"camera_motion":{"effect":"locked"},
                                         "subject_motion":[{"subject":"a","effect":"freeze"}]}})
        for style in ("full","compact"):
            cp = subprocess.run([sys.executable,"-B","-m","ds","compile","-","--prompt-style",style,"--json"],
                                input=json.dumps(base,ensure_ascii=False),text=True,capture_output=True,cwd=root)
            self.assertEqual(cp.returncode,0,cp.stdout or cp.stderr)
            out = json.loads(cp.stdout)
            self.assertEqual(out["scene"],base)
            for cue in ("保留作者原有候车站","沿远岸","鱼眼投影","镜头无可见运动痕迹","清晰定格"):
                self.assertIn(cue,out["prompt"])
            for handle in ("atmospheric_media","scene.controls","camera_motion","未指定；投影","未指定；镜头"):
                self.assertNotIn(handle,out["prompt"])

    def test_camera_report_preserves_real_parameters_when_estimates_are_not_supported(self):
        from ds.optics import camera_report

        fields = {
            "camera.lens_mm":field(52),"camera.aperture":field(3.5),
            "camera.sensor":field({"width_mm":36,"height_mm":24}),
            "camera.focus_distance_m":field(2.0),"camera.orientation":field({"yaw_deg":17}),
        }
        legacy = camera_report(fields)
        self.assertTrue(legacy["fov_deg"])
        for controls, allow_fov in (
            ({"projection":{"model":"fisheye"}},False),
            ({"focal_plane":{"mode":"tilted","orientation":"从近处向远处倾斜"}},True),
        ):
            with self.subTest(controls=controls):
                report = camera_report({**fields,"focus":field({"controls":controls})})
                self.assertTrue(report["ok"])
                self.assertEqual(bool(report["fov_deg"]),allow_fov)
                self.assertEqual(report["depth_of_field"]["status"],"unavailable")
                self.assertEqual(report["focal_length_mm"],52)
                self.assertEqual(report["aperture_f_number"],3.5)
                self.assertEqual(report["focus_distance_m"],2.0)
                self.assertEqual(report["orientation"],{"yaw_deg":17})

    def test_schema_is_detached_and_no_new_top_level_paths(self):
        manifest = global_scene_controls_schema()
        self.assertEqual(set(manifest["paths"]),{"scene","focus","motion"})
        self.assertEqual(manifest["defaults"],None)
        self.assertIsInstance(manifest["paths"]["scene"]["spatial_guides"],dict)
        manifest["paths"]["scene"].clear()
        self.assertTrue(global_scene_controls_schema()["paths"]["scene"])


if __name__=="__main__":
    unittest.main()
