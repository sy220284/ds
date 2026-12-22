"""Whole-CLI coverage inventory and scoped wardrobe field ownership."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from ds.appearance_controls import appearance_lock_owner
from ds.compiler import compile_scene
from ds.compact_prompt import layered_prompt
from ds.rounds import start_round

ROOT=Path(__file__).resolve().parents[1]


class PrecisionInventoryTests(unittest.TestCase):
    def test_coverage_shows_choice_distinct_from_parametric_and_manual(self):
        result = subprocess.run([sys.executable,"-m","ds","assets","coverage","--json"],
                                cwd=ROOT,text=True,capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report = json.loads(result.stdout)
        rows={r["dimension"]:r for r in report["dimensions"]}
        self.assertGreaterEqual(rows["face_shape"]["assets"],8)
        self.assertTrue(rows["camera.sensor"]["structured"])
        self.assertIn("scene",rows)
        self.assertEqual(report["scope"],"specification_only")

    def test_wardrobe_scoped_locks_in_both_directions_and_round(self):
        scene=json.loads((ROOT/"examples/01-portrait.json").read_text(encoding="utf-8"))
        self.assertEqual(appearance_lock_owner(scene, "subjects.a.garment_pattern"),"subjects.a.clothing")
        scene=start_round(scene, "同一构图内展示新的面料")
        self.assertIsNone(appearance_lock_owner(scene,"subjects.a.garment_pattern"))
        scene["fields"]["subjects.a.garment_pattern"]={"status":"specified","value":"窄条纹沿前襟纵向排列","locked":True}
        self.assertEqual(appearance_lock_owner(scene, "subjects.a.clothing"),"subjects.a.garment_pattern")
        self.assertIsNone(appearance_lock_owner(scene, "subjects.b.clothing"))
        self.assertIn("窄条纹",compile_scene(scene)["prompt"])

    def test_actor_palette_keeps_color_area_and_regions_separate_from_lighting(self):
        scene=json.loads((ROOT/"examples/01-portrait.json").read_text(encoding="utf-8"))
        scene["fields"]["subjects.a.garment_palette"]={"status":"specified","value":{"colors":[
            {"color":"松石绿","region":"外套","percent":70,"hex":"#507675","role":"dominant"},
            {"color":"暖杏","region":"内搭","percent":30,"hex":"#E1B98C","role":"secondary"},
        ]}}
        result=compile_scene(scene)
        self.assertTrue(result["ok"], result["issues"])
        self.assertIn("外套",result["prompt"])
        self.assertIn("70%",result["prompt"])
        self.assertIn("#507675",result["prompt"])
        self.assertEqual(result["scene"]["fields"]["light"],scene["fields"]["light"])
        scene["fields"]["subjects.a.garment_palette"]["value"]["colors"][0]["percent"]=80
        invalid=compile_scene(scene)
        self.assertFalse(invalid["ok"])
        self.assertIn("GARMENT_PALETTE_VALUE",{item["code"] for item in invalid["issues"]})

    def test_all_garment_palette_choices_compile_in_same_scope(self):
        from ds.assets import apply_asset, list_assets, load_asset_catalog
        scene=start_round(json.loads((ROOT/"examples/01-portrait.json").read_text(encoding="utf-8")),
                          "同一人物、同一场景只改变服装占比与颜色。")
        catalog=load_asset_catalog()
        palettes=list_assets(catalog,dimension="服装配色")
        self.assertEqual(len(palettes),10)
        for row in palettes:
            with self.subTest(asset=row["id"]):
                changed=apply_asset(scene,row["id"],subject="a",catalog=catalog)
                self.assertEqual({k:v for k,v in changed["fields"].items() if k!="subjects.a.garment_palette"},
                                 scene["fields"])
                self.assertTrue(compile_scene(changed)["ok"])

    def test_color_fabric_and_monochrome_are_distinct_controls(self):
        scene=json.loads((ROOT/"examples/01-portrait.json").read_text(encoding="utf-8"))
        scene["fields"]["style"]["value"]={"scope":"whole_frame","color_mode":"grayscale"}
        scene["fields"]["subjects.a.garment_palette"]={"status":"specified","value":{"colors":[
            {"color":"松石绿","region":"外套","hex":"#507675"},
        ]}}
        result=compile_scene(scene)
        self.assertTrue(result["ok"])
        self.assertIn("成片保持整幅灰阶",result["prompt"])

    def test_typed_time_is_not_silently_shadowed_with_second_choice(self):
        from ds.assets import AssetError, apply_asset, list_assets, load_asset_catalog
        scene=json.loads((ROOT/"examples/01-portrait.json").read_text(encoding="utf-8"))
        scene["production"]={"look":{"environment":{"time":"深夜"}}}
        catalog=load_asset_catalog()
        option=list_assets(catalog,dimension="时段")[0]["id"]
        with self.assertRaises(AssetError) as denied:
            apply_asset(scene,option,catalog=catalog)
        self.assertEqual(denied.exception.code,"asset_conflict")
        self.assertEqual(denied.exception.details["owner"],"production.look.environment.time")
        self.assertNotIn("time_of_day",scene["fields"])

    def test_light_color_and_material_tone_references_compose_without_writing_light_or_palette(self):
        from ds.assets import apply_assets
        scene=json.loads((ROOT/"examples/01-portrait.json").read_text(encoding="utf-8"))
        result=apply_assets(scene,[
            {"id":"material-tone-matte-midtones"},
            {"id":"ambient-color-overcast-cool"},
        ])
        self.assertEqual(set(result["fields"])-set(scene["fields"]),
                         {"material_tone_reference","ambient_color_reference"})
        for axis in ("palette","light","material","subjects.a.clothing"):
            self.assertEqual(result["fields"][axis],scene["fields"][axis])
        for compact in (True,False):
            built=layered_prompt(compile_scene(result),compact=compact)
            self.assertIn("材质明暗参考",built["prompt"])
            self.assertIn("环境光色参考",built["prompt"])
