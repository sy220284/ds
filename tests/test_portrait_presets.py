"""Projection and optics regression against runnable synthetic portrait presets."""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "portrait-presets"
DATA = ROOT / "ds" / "asset_data" / "portrait_presets.json"
CASES=json.loads((ROOT/"tests/content_selection_cases.json").read_text())

def compose(scene, identity, *, partner="b"):
    rows=deepcopy(CASES[identity])
    if partner!="b":
        for row in rows:
            if row.get("subject")=="b":row["subject"]=partner
            if row.get("bindings",{}).get("partner")=="b":row["bindings"]["partner"]=partner
    with tempfile.TemporaryDirectory() as temp:
        f=Path(temp)/"selection.json"
        f.write_text(json.dumps({"selections":rows}),encoding="utf-8")
        return command("assets","compose","-","--selections",str(f),data=scene)


def command(*parts, data=None):
    proc = subprocess.run([sys.executable,"-m","ds",*parts,"--json"],cwd=ROOT,
                          input=json.dumps(data,ensure_ascii=False) if data is not None else None,
                          text=True,capture_output=True,env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"})
    return proc.returncode,json.loads(proc.stdout)


def base(name):
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


class PortraitPresetTests(unittest.TestCase):
    def test_bundle_contains_separate_projection_choices_and_no_undocumented_optics_defaults(self):
        registry=json.loads(DATA.read_text(encoding="utf-8"))
        self.assertEqual(registry["schema_version"],1)
        ids={x["id"] for x in registry["presets"]}
        self.assertTrue({
            "portrait-direct-selfie","portrait-front-selfie-reflected-phone",
            "portrait-mirror-selfie-visible-phone","portrait-mirror-selfie-cropped-phone",
            "portrait-two-person-handoff",
        }.isdisjoint(ids))
        for asset in registry["assets"]:
            scoped = {asset["target"],*asset.get("patches",{})}
            self.assertFalse(scoped & {"camera.lens_mm","camera.sensor","camera.distance",
                                       "camera.focus_distance_m","camera.aperture","light"}, asset["id"])

    def test_projections_reconstruct_visible_relationships_independently(self):
        a=base("01-single-base")
        cases={
            "portrait-direct-selfie":({"capture-phone","reflected-capture-phone"}, set(), "前置镜头"),
            "portrait-front-selfie-reflected-phone":({"capture-phone"},{"mirror","reflected-capture-phone"}, "次级反射"),
            "portrait-mirror-selfie-visible-phone":({"capture-phone"},{"mirror","reflected-capture-phone"}, "镜面反射"),
            "portrait-mirror-selfie-cropped-phone":({"capture-phone","reflected-capture-phone"},{"mirror"}, "镜面反射"),
        }
        for identity,(excluded,visible,signature) in cases.items():
            with self.subTest(id=identity):
                code,b=compose(a,identity)
                self.assertEqual(code,0,b)
                framing=b["fields"]["framing"]["value"]
                self.assertEqual(set(framing.get("excluded",[])),excluded)
                self.assertEqual(set(framing.get("visible",[])),visible)
                self.assertIn(signature,b["fields"]["camera.angle"]["value"])
                for path in ("scene","light","subjects.a.appearance","camera.lens_mm","camera.sensor",
                             "camera.focus_distance_m","aspect_ratio"):
                    self.assertEqual(b["fields"].get(path),a["fields"].get(path),path)
                code,prompt=command("compile","-",data=b)
                self.assertEqual(code,0,prompt)
                self.assertNotIn("26cm",prompt["prompt"])
                self.assertNotIn("26 厘米",prompt["prompt"])

    def test_impassable_crop_conflict_is_rejected_not_overwritten(self):
        a=base("01-single-base")
        a["fields"]["framing"]={"status":"specified","value":{"description":"手机保持在画外",
                                      "excluded":["reflected-capture-phone"]}}
        code,b=compose(a,"portrait-mirror-selfie-visible-phone")
        self.assertEqual(code,2,b)
        self.assertNotIn("fields",b)

    def test_handoff_binds_distinct_actors_and_one_named_prop_under_original_light(self):
        a=base("02-handoff-base")
        with tempfile.TemporaryDirectory() as temp:
            f=Path(temp)/"bindings.json"
            f.write_text(json.dumps({"partner":"b","prop":"folder"}),encoding="utf-8")
            ok,b=compose(a,"portrait-two-person-handoff")
            self.assertEqual(ok,0,b)
            for unchanged in ("light","camera.lens_mm","subjects.a.hair","subjects.b.appearance"):
                self.assertEqual(b["fields"][unchanged],a["fields"][unchanged])
            self.assertEqual(b["fields"]["interaction"]["value"]["participants"],["a","b"])
            self.assertIn("folder",b["fields"]["framing"]["value"]["visible"])
            code,full=command("compile","-",data=b)
            self.assertEqual(code,0,full)
            self.assertIn("同一主光",full["prompt"])
            self.assertIn("灰蓝纸夹",full["prompt"])
            f.write_text(json.dumps({"partner":"a","prop":"folder"}),encoding="utf-8")
            code,err=compose(a,"portrait-two-person-handoff",partner="a")
            self.assertEqual(code,2,err)
            self.assertNotIn("fields",err)

    def test_opt_in_equivalent_look_does_not_invent_or_replace_actual_optics(self):
        a=base("01-single-base")
        a["fields"].update({
            "camera.lens_mm":{"value":4.8,"status":"specified","locked":True},
            "camera.sensor":{"value":{"width_mm":6.4,"height_mm":4.8},"status":"specified","locked":True},
            "camera.focus_distance_m":{"value":.7,"status":"specified","locked":True},
        })
        code,out=compose(a,"portrait-direct-selfie-wide-look")
        self.assertEqual(code,0,out)
        for path in ("camera.lens_mm","camera.sensor","camera.focus_distance_m"):
            self.assertEqual(out["fields"][path],a["fields"][path])
        self.assertIn("等效 26mm",out["fields"]["camera.angle"]["value"])
        code,report=command("camera-report","-",data=out)
        self.assertEqual(code,0,report)
        self.assertEqual(report["focal_length_mm"],4.8)
        self.assertAlmostEqual(report["focal_length_35mm_eq"],26.0,places=1)
        self.assertEqual(report["focus_distance_m"],.7)

    def test_direct_camera_does_not_force_an_authored_background_mirror_out(self):
        a=base("01-single-base")
        a["fields"]["framing"]={"status":"specified","value":{"description":"身后已有一处旧镜面",
                                      "visible":["mirror"],"excluded":["stone-bench"]}}
        code,out=compose(a,"portrait-direct-selfie")
        self.assertEqual(code,0,out)
        result=out["fields"]["framing"]["value"]
        self.assertIn("mirror",result["visible"])
        self.assertIn("stone-bench",result["excluded"])
        self.assertIn("reflected-capture-phone",result["excluded"])
        self.assertNotIn("mirror",result["excluded"])

    def test_camera_selection_does_not_change_declared_cast(self):
        a=base("02-handoff-base")
        code,out=compose(a,"portrait-direct-selfie")
        self.assertEqual(code,0,out)
        from ds.actor_applicability import scene_actor_ids
        self.assertEqual(scene_actor_ids(out),scene_actor_ids(a))
        for path in ("subjects.a.appearance","subjects.b.appearance","light"):
            self.assertEqual(out["fields"][path],a["fields"][path])
