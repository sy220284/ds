"""Physiology is opted in, actor scoped, and composable by independent channels."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.assets import AssetError, apply_assets, normalize_asset_catalog
from ds.compiler import compile_scene, validate_scene
from ds.compact_prompt import layered_prompt

ROOT=Path(__file__).resolve().parents[1]

def base():
    return json.loads((ROOT/"examples/01-portrait.json").read_text(encoding="utf-8"))

def value(axis, cue, region="脸颊"):
    return {"channels": {axis: {"region":region,"cue":cue,"strength":"subtle"}}}

def entry(v, **more):
    return {"status":"specified","value":v,**more}

class PhysiologyIntegration(unittest.TestCase):
    def setUp(self):
        assets=[]
        for i,axis,text in (("pink","flushing","颊侧泛浅红"),("pale","flushing","耳侧微红"),
                            ("moist","sweat","额角数颗细汗珠"),("breath","breathing","鼻翼轻张")):
            assets.append({"id":i,"name":text,"target":"subjects.{subject}.physiology","value":value(axis,text)})
        self.catalog = normalize_asset_catalog({"schema_version":1,"assets":assets,"presets":[]})

    def test_old_profiles_opt_out_and_na_does_not_project(self):
        s=base()
        baseline=compile_scene(s)["prompt"]
        self.assertNotIn("生理状态",baseline)
        s["fields"]["subjects.a.physiology"]={"status":"not_applicable","value":None}
        self.assertEqual(compile_scene(s)["prompt"],baseline)

    def test_families_compose_without_moving_gaze_or_locks(self):
        s=base()
        original=deepcopy(s)
        applied=apply_assets(s,[{"id":"pink","subject":"a"},{"id":"moist","subject":"a"},
                               {"id":"breath","subject":"b"}],self.catalog)
        self.assertEqual(s,original)
        self.assertEqual(set(applied["fields"]["subjects.a.physiology"]["value"]["channels"]),{"flushing","sweat"})
        self.assertEqual(set(applied["fields"]["subjects.b.physiology"]["value"]["channels"]),{"breathing"})
        self.assertEqual({k:v for k,v in applied["fields"].items() if not k.endswith(".physiology")},s["fields"])
        self.assertTrue(applied["fields"]["subjects.a.appearance"]["locked"])
        self.assertFalse(applied["fields"]["subjects.a.physiology"].get("locked",False))
        raw=compile_scene(applied)
        for result in (raw,layered_prompt(raw,compact=False),layered_prompt(raw,compact=True)):
            self.assertTrue(result["ok"],result["issues"])
            for phrase in ("颊侧泛浅红","额角数颗细汗珠","鼻翼轻张"):
                self.assertIn(phrase,result["prompt"])
            self.assertNotIn("subtle",result["prompt"])

    def test_same_channel_atomic_and_explicit_separate_change(self):
        s=base()
        original=deepcopy(s)
        with self.assertRaises(AssetError) as denied:
            apply_assets(s,[{"id":"pink","subject":"a"},{"id":"pale","subject":"a"}],self.catalog)
        self.assertEqual(denied.exception.code,"asset_conflict")
        self.assertEqual(s,original)
        s["fields"]["subjects.a.physiology"]=entry(value("sweat","少量薄汗","锁骨"))
        a=apply_assets(s,[{"id":"pink","subject":"a"}],self.catalog)
        b=apply_assets(a,[{"id":"pale","subject":"a"}],self.catalog)
        self.assertEqual(b["fields"]["subjects.a.physiology"]["value"]["channels"]["sweat"],value("sweat","少量薄汗","锁骨")["channels"]["sweat"])
        self.assertEqual(b["fields"]["subjects.a.physiology"]["value"]["channels"]["flushing"]["cue"],"耳侧微红")
        s["fields"]["subjects.a.physiology"]=entry(value("sweat","少量薄汗","锁骨"),locked=True)
        with self.assertRaises(AssetError):
            apply_assets(s,[{"id":"pink","subject":"a"}],self.catalog)

    def test_authored_text_does_not_get_silently_replaced(self):
        s=base()
        s["fields"]["subjects.a.physiology"]=entry("肩颈的薄汗在冷风里渐干")
        self.assertIn("薄汗",compile_scene(s)["prompt"])
        with self.assertRaises(AssetError) as denied:
            apply_assets(s,[{"id":"pink","subject":"a"}],self.catalog)
        self.assertEqual(denied.exception.code,"asset_conflict")

    def test_invalid_schemas_reject_unknown_channels_and_global_strength(self):
        for invalid in ({"channels":{}},{"channels":{"arousal":{"region":"眼","cue":"睑边偏红","strength":"subtle"}}},
                        {"channels":{"sweat":{"region":"鬓边","cue":"两颗汗珠","strength":"maximum"}}},
                        {**value("tear_film","浅泪光"),"strength":"strong"}):
            s=base()
            s["fields"]["subjects.a.physiology"]=entry(invalid)
            report=validate_scene(s,strict=True)
            self.assertFalse(report["ok"])
            self.assertIn("PHYSIOLOGY_INVALID_VALUE",{i["code"] for i in report["issues"]})

    def test_real_mixed_mood_presets_combine_facial_and_physical_details(self):
        from ds.assets import load_asset_catalog
        from test_physiology_presets import CASES
        catalog = load_asset_catalog()
        presets = [{"id":k,"selections":v} for k,v in CASES.items() if "preset-phys-mixed-" in k]
        self.assertEqual(len(presets), 4)
        scene = base()
        for item in presets:
            with self.subTest(preset=item["id"]):
                source=scene
                if item["id"] in {"preset-phys-mixed-unsaid-and-warm","preset-phys-mixed-before-speaking"}:
                    # Explicit closed-lip smiling in this fixture cannot be
                    # overwritten by a no-smile or visibly open-mouth preset.
                    with self.assertRaises(AssetError):
                        apply_assets(scene,item["selections"],catalog)
                    source=deepcopy(scene)
                    source["fields"]["subjects.a.expression"]={"status":"specified","value":"面部自然放松"}
                picked = apply_assets(source, item["selections"], catalog)
                result = compile_scene(picked)
                self.assertTrue(result["ok"],result["issues"])
                self.assertEqual(picked["fields"]["subjects.a.gaze"],scene["fields"]["subjects.a.gaze"])
                self.assertEqual(picked["fields"]["subjects.a.appearance"],scene["fields"]["subjects.a.appearance"])
                self.assertIn("即时生理状态",result["prompt"])
                self.assertIn("嘴唇与嘴角状态",result["prompt"])
