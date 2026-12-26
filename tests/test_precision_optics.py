"""Camera assets are opt-in one-axis values and preserve unrelated authored facts."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.assets import AssetError, apply_asset, apply_assets, load_asset_catalog
from ds.optics import camera_report
from test_compiler import add_subject, field, make_scene
from test_method_cli import run

PATH = Path(__file__).resolve().parents[1] / "ds" / "asset_data" / "precision_optics.json"


def fixture():
    spec = make_scene("portrait")
    add_subject(spec,"a")
    spec["fields"]["framing"] = field({"shot":"中景","visible":["mirror","glass-pane"],"excluded":["watermark"]})
    spec["production"] = {"capture":{"shutter_seconds":0.005,"iso":250,"motion_intent":"still"}}
    return spec


class PrecisionOpticsTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(PATH.is_file(), "precision optics catalog is missing")
        self.catalog = load_asset_catalog(PATH)
        self.assets = self.catalog["assets"]

    def test_only_atomic_selectable_catalog_entries_with_distinct_values(self):
        self.assertGreaterEqual(len(self.assets),16)
        self.assertLessEqual(len(self.assets),20)
        self.assertEqual(self.catalog["presets"],[])
        self.assertEqual(len({entry["id"] for entry in self.assets}),len(self.assets))
        self.assertEqual(len({(entry["target"],json.dumps(entry["value"],sort_keys=True)) for entry in self.assets}),len(self.assets))
        self.assertTrue({"framing","camera.angle","focus","post","camera.lens_mm","camera.aperture","camera.sensor",
                         "camera.focus_distance_m"}.issubset({entry["target"] for entry in self.assets}))
        self.assertTrue(all(not entry.get("patches") for entry in self.assets))
        self.assertFalse(any(entry["target"]=="camera.orientation" for entry in self.assets))
        self.assertFalse(any(entry["target"].startswith("production.capture") for entry in self.assets))

    def test_every_entry_apply_and_compile_cli_preserve_unrelated_values(self):
        for entry in self.assets:
            with self.subTest(asset=entry["id"]):
                base=fixture()
                target=entry["target"]
                if entry["id"] == "precision-frame-collar-construction":
                    # The generic outerwear fixture does not establish a
                    # collar. Require the real carrier before cropping.
                    code, rejected = run("assets","apply","-",entry["id"],"--catalog",str(PATH),
                                         "--json",data=json.dumps(base,ensure_ascii=False))
                    self.assertEqual(code,2,rejected)
                    self.assertEqual(rejected["error"]["details"]["required_carrier"],"garment_collar")
                    base["fields"]["subjects.a.clothing"] = field("灰色棉质翻领外套")
                text=json.dumps(base,ensure_ascii=False)
                code, applied=run("assets","apply","-",entry["id"],"--catalog",str(PATH),"--json",data=text)
                self.assertEqual(code,0,applied)
                self.assertEqual(applied["production"],base["production"])
                self.assertEqual(applied["fields"][target]["source"],f"asset:{entry['id']}")
                self.assertEqual({key:value for key,value in applied["fields"].items() if key!=target},
                                 {key:value for key,value in base["fields"].items() if key!=target})
                if target=="framing":
                    framing=applied["fields"][target]["value"]
                    self.assertTrue({"mirror","glass-pane"}<=set(framing["visible"]))
                    self.assertIn("watermark",framing["excluded"])
                code, compiled=run("compile","-","--delivery","--json",data=json.dumps(applied,ensure_ascii=False))
                self.assertEqual(code,0,compiled)
                self.assertTrue(compiled["prompt"])

    def test_physical_parameters_do_not_infer_sensor_crop_or_focus_distance(self):
        lens=next(entry for entry in self.assets if entry["target"]=="camera.lens_mm")
        aperture=next(entry for entry in self.assets if entry["target"]=="camera.aperture")
        sensor=next(entry for entry in self.assets if entry["target"]=="camera.sensor")
        base=fixture()
        base["fields"]["aspect_ratio"]=field("9:16")
        out=apply_assets(base,[{"id":lens["id"]},{"id":aperture["id"]}],catalog=self.catalog)
        report=camera_report(out["fields"])
        self.assertEqual(report["focal_length_mm"],lens["value"])
        self.assertIsNone(report["sensor"])
        self.assertIsNone(report["focal_length_35mm_eq"])
        self.assertIsNone(report["focus_distance_m"])
        self.assertEqual(report["depth_of_field"]["status"],"unavailable")
        out=apply_asset(out,sensor["id"],catalog=self.catalog)
        report=camera_report(out["fields"])
        self.assertEqual(report["sensor"]["width_mm"],sensor["value"]["width_mm"])
        self.assertTrue(any("未按输出画幅自动裁切" in line for line in report["visual_notes"]))
        self.assertEqual(report["depth_of_field"]["status"],"unavailable")
        self.assertNotIn("camera.distance",out["fields"])

    def test_mirror_focus_cannot_invent_or_resurrect_excluded_surface(self):
        spec=fixture()
        focus=next(entry for entry in self.assets if entry.get("requirements",{}).get("visible")==["mirror"])
        spec["fields"]["framing"]["value"]["visible"]=["glass-pane"]
        for excluded in ([],["mirror"]):
            spec["fields"]["framing"]["value"]["excluded"]=excluded
            before=deepcopy(spec)
            with self.assertRaises(AssetError) as caught:
                apply_asset(spec,focus["id"],catalog=self.catalog)
            self.assertEqual(caught.exception.code,"asset_requirement")
            self.assertEqual(spec,before)

    def test_lock_hold_and_explicit_vertical_intent_do_not_overwrite_existing_orientation(self):
        examples=[entry for entry in self.assets if entry["target"]=="camera.angle"]
        vertical=next(entry for entry in examples if entry["value"]=="垂直仰拍")
        candidate=fixture()
        candidate["fields"]["camera.orientation"]=field({"yaw_deg":12,"pitch_deg":0,"roll_deg":0})
        with self.assertRaises(AssetError) as caught:
            apply_asset(candidate,vertical["id"],catalog=self.catalog)
        self.assertIn("OPTICS_ANGLE_INTENT_CONFLICT",{row["code"] for row in caught.exception.details["issues"]})
        axis=field({"yaw_deg":12,"pitch_deg":90,"roll_deg":-5},locked=True,source="作者数值三轴")
        candidate["fields"]["camera.orientation"]=axis
        aligned=apply_asset(candidate,vertical["id"],catalog=self.catalog)
        self.assertEqual(aligned["fields"]["camera.orientation"],axis)
        self.assertEqual(aligned["fields"]["camera.angle"]["value"],"垂直仰拍")
        candidate["fields"].pop("camera.orientation")
        candidate["fields"]["camera.angle"]["locked"]=True
        with self.assertRaises(AssetError) as caught:
            apply_asset(candidate,vertical["id"],catalog=self.catalog)
        self.assertEqual(caught.exception.code,"asset_locked_field")

    def test_discoverable_built_in_and_independent_same_axis_selection_is_atomic(self):
        built_in=load_asset_catalog()
        ids={entry["id"] for entry in built_in["assets"]}
        self.assertTrue({entry["id"] for entry in self.assets}<=ids)
        lenses=[entry for entry in self.assets if entry["target"]=="camera.lens_mm"]
        spec=fixture()
        before=deepcopy(spec)
        with self.assertRaises(AssetError) as caught:
            apply_assets(spec,[{"id":entry["id"]} for entry in lenses],catalog=self.catalog)
        self.assertEqual(caught.exception.code,"asset_conflict")
        self.assertEqual(spec,before)
