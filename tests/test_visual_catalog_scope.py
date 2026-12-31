"""The bundled catalogue serves visual design, not author content."""
from copy import deepcopy
import unittest

from ds.assets import AssetError, apply_assets, load_asset_catalog, show_asset
from ds.compiler import compile_scene
from ds.create import create_from_spec


def field(value):
    return {"status":"specified","value":value,"source":"author"}


class VisualCatalogScope(unittest.TestCase):
    def test_bundled_catalog_has_no_person_or_scene_content_recipes(self):
        catalog=load_asset_catalog()
        self.assertEqual(catalog["presets"],[])
        forbidden={"scene","interaction","time_of_day","weather","story_cue"}
        for row in catalog["assets"]:
            with self.subTest(id=row["id"]):
                self.assertFalse(row["target"].startswith(("subjects.","character.")))
                self.assertNotIn(row["target"],forbidden)
        for identity in ("gaze-camera","emotion-gentle","face-shape-oval",
                         "scene-covered-arcade","bms-pose-stand-square",
                         "wardrobe-palette-analogous","pw-material-silk-satin"):
            with self.subTest(identity=identity),self.assertRaises(AssetError):
                show_asset(catalog,identity)
        self.assertTrue(any(r["target"]=="light" for r in catalog["assets"]))
        self.assertTrue(any(r["target"]=="camera.angle" for r in catalog["assets"]))

    def test_general_surface_controls_apply_without_creating_content(self):
        spec={"goal":"一位人物在修复铜质老物件","profile":"portrait","subjects":["a"],
              "fields":{"subjects.a.appearance":field("人物"),
                        "subjects.a.action":field("修复铜质老物件"),
                        "scene":field("工作台旁"),
                        "aspect_ratio":field("9:16")}}
        scene=create_from_spec(spec)["options"][0]["scene"]
        before=deepcopy(scene)
        changed=apply_assets(scene,[{"id":"surface-specular-shape"},{"id":"texture-selective-grain"}])
        self.assertEqual(scene,before)
        for key,row in before["fields"].items():
            if key not in ("material","texture"):
                self.assertEqual(changed["fields"][key],row)
        self.assertIn("已有光滑材质",changed["fields"]["material"]["value"])
        self.assertIn("已有细微纹理",changed["fields"]["texture"]["value"])
        result=compile_scene(changed,delivery=True)
        self.assertTrue(result["ok"],result["issues"])
        self.assertIn("修复铜质老物件",result["prompt"])
        self.assertNotIn("20岁",result["prompt"])
        self.assertNotIn("披肩散发",result["prompt"])

    def test_methods_remain_single_frame_visual_techniques(self):
        from ds.methods import load_methods
        methods=load_methods()
        for mid,row in methods.items():
            with self.subTest(method=mid):
                self.assertFalse(row["target"].startswith(("subjects.","character.")))
                self.assertNotIn(row["target"],{"scene","interaction","product","continuity"})
                self.assertFalse(mid.startswith("atl-13-"))
        for mid in ("atl-04-05aa77ec19ba","atl-04-cf9e3946d821","atl-05-8da5252e6c84",
                    "atl-10-9da784553e1d","atl-07-c35e294eeba2"):
            self.assertIn(mid,methods)
