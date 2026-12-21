"""Independent composition/environment options preserve geometry and actor records."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.assets import AssetError, apply_asset, apply_assets, load_asset_catalog, show_asset
from ds.compiler import compile_scene

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "ds/asset_data/precision_composition.json"
AXES = {
    "visual_priority", "secondary_read", "edge_treatment", "density_balance", "depth_organization",
    "time_of_day", "weather", "atmosphere", "story_cue",
}


def fixture():
    scene = json.loads((ROOT / "examples/07-layout.json").read_text(encoding="utf-8"))
    scene["fields"]["layout"]["value"]["attention"] = ["giver-face", "umbrella-handoff", "receiver-face"]
    scene["production"] = {"blocking":{"actors":{}, "objects":{
        "umbrella-handoff":{"kind":"prop","label":"旧伞柄"},
        "missing-prop":{"kind":"prop","label":"未入画道具"},
    }}}
    return scene


def choice(asset):
    return {"id":asset["id"], **({"bindings":{"prop":"umbrella-handoff"}} if asset.get("bindings") else {})}


class PrecisionCompositionTests(unittest.TestCase):
    def test_each_atom_applies_and_compiles_as_only_its_named_axis(self):
        authored = fixture()
        before = copy.deepcopy(authored)
        pack = load_asset_catalog(PACK)
        assets = json.loads(PACK.read_text(encoding="utf-8"))["assets"]
        self.assertEqual(len(assets),24)
        self.assertEqual({row["target"] for row in assets},AXES)
        self.assertEqual(len({row["value"] for row in assets}),24)
        for asset in assets:
            with self.subTest(asset=asset["id"]):
                self.assertFalse(asset.get("patches"))
                picked = choice(asset)
                applied = apply_asset(authored,asset["id"],bindings=picked.get("bindings"),catalog=pack)
                self.assertEqual(set(applied["fields"]) - set(authored["fields"]),{asset["target"]})
                self.assertEqual(applied["production"],authored["production"])
                for path in authored["fields"]:
                    self.assertEqual(applied["fields"][path],authored["fields"][path])
                result = compile_scene(applied,strict=True)
                self.assertTrue(result["ok"],result["issues"])
                instruction = asset["value"].replace("{prop_label}","旧伞柄")
                self.assertIn(instruction,result["prompt"])
                self.assertEqual(applied["fields"][asset["target"]]["source"],"asset:"+asset["id"])
        self.assertEqual(authored,before)

    def test_all_nine_axes_compose_independently_and_keep_typed_attention(self):
        base = fixture()
        original = copy.deepcopy(base)
        pack = load_asset_catalog(PACK)
        picked = {}
        for row in json.loads(PACK.read_text(encoding="utf-8"))["assets"]:
            picked.setdefault(row["target"],choice(row))
        result = apply_assets(base,list(picked.values()),pack)
        reverse = apply_assets(base,list(reversed(picked.values())),pack)
        self.assertEqual(result,reverse)
        self.assertEqual(result["fields"]["layout"],original["fields"]["layout"])
        self.assertEqual(result["fields"]["framing"],original["fields"]["framing"])
        self.assertEqual(result["fields"]["aspect_ratio"],original["fields"]["aspect_ratio"])
        self.assertTrue(compile_scene(result)["ok"])
        self.assertEqual(base,original)

    def test_orchestrated_environment_keeps_authored_typed_weather_time_wind(self):
        pack = load_asset_catalog(PACK)
        for identity, field, environment in (
            ("scene-air-low-thin-mist","atmosphere",{"time":"日暮","weather":"无降雨","wind":{"state":"still"}}),
            ("scene-time-early-morning","time_of_day",{"weather":"阴天","wind":{"state":"still"}}),
            ("scene-weather-overcast","weather",{"time":"正午","wind":{"state":"still"}}),
        ):
            with self.subTest(asset=identity):
                base = fixture()
                base["production"]["look"] = {"environment":environment}
                snapshot = copy.deepcopy(base)
                result = apply_asset(base,identity,catalog=pack)
                self.assertEqual(result["production"],snapshot["production"])
                self.assertEqual(result["fields"]["light"],snapshot["fields"]["light"])
                self.assertEqual(set(result["fields"])-set(snapshot["fields"]),{field})
                compiled = compile_scene(result,strict=True)
                self.assertTrue(compiled["ok"],compiled["issues"])
                for key in ("time","weather"):
                    if key in environment:
                        self.assertIn(environment[key],compiled["prompt"])
                self.assertEqual(base,snapshot)

    def test_prop_cues_require_honest_bindings_and_the_bound_object_in_frame(self):
        base = fixture()
        original = copy.deepcopy(base)
        pack = load_asset_catalog(PACK)
        bound = [a for a in json.loads(PACK.read_text(encoding="utf-8"))["assets"] if a.get("bindings")]
        self.assertGreaterEqual(len(bound),2)
        for record in bound:
            identity = record["id"]
            with self.subTest(asset=identity):
                with self.assertRaises(AssetError):
                    apply_asset(base,identity,catalog=pack)
                with self.assertRaises(AssetError) as absent:
                    apply_asset(base,identity,bindings={"prop":"missing-prop"},catalog=pack)
                self.assertEqual(absent.exception.code,"asset_requirement")
                self.assertEqual(absent.exception.details["required_visible"],"missing-prop")
                excluded = copy.deepcopy(base)
                excluded["fields"]["framing"]["value"] = {"shot":"近景","excluded":["umbrella-handoff"]}
                # A kept layout anchor plus an explicit exclusion may already
                # conflict in the base. Either branch must refuse the asset.
                with self.assertRaises(AssetError) as offscreen:
                    apply_asset(excluded,identity,bindings={"prop":"umbrella-handoff"},catalog=pack)
                self.assertIn(offscreen.exception.code,{"asset_requirement","asset_invalid_input"})
        self.assertEqual(base,original)

    def test_default_discovery_real_cli_apply_and_full_compact_compile(self):
        assets = json.loads(PACK.read_text(encoding="utf-8"))["assets"]
        default_catalog = load_asset_catalog()
        for row in assets:
            self.assertEqual(show_asset(default_catalog,row["id"])["target"],row["target"])
        record = next(row for row in assets if row["target"]=="story_cue")
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            (p / "binding.json").write_text('{"prop":"umbrella-handoff"}',encoding="utf-8")
            cp = self.cli("assets","apply","-",record["id"],"--bindings",str(p / "binding.json"),"--json",
                          data=json.dumps(fixture(),ensure_ascii=False))
            result = json.loads(cp.stdout)
            for style in ("full","compact"):
                cp = self.cli("compile","-","--prompt-style",style,"--json",data=json.dumps(result,ensure_ascii=False))
                view = json.loads(cp.stdout)
                self.assertIn(record["value"].replace("{prop_label}","旧伞柄"),view["prompt"])
                self.assertIn("观画顺序：",view["prompt"])
                self.assertNotIn("{prop_label}",view["prompt"])

    def cli(self,*args,data):
        cp = subprocess.run([sys.executable,"-B","-m","ds",*args],cwd=ROOT,
                            input=data,capture_output=True,text=True)
        self.assertEqual(cp.returncode,0,cp.stdout or cp.stderr)
        return cp


if __name__ == "__main__":
    unittest.main()
