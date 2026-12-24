"""All prompt modes must retain source identity and authored color reference."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]

def field(value, **extra):
    return {"status": "specified", "value": value, **extra}

def scene(labels=("左后狭缝灯", "右前窗口")):
    s = json.loads((ROOT / "examples/02-scene.json").read_text())
    s["fields"]["light"] = field({
        "lights": [
            {"id":"l07", "label":labels[0], "role":"key", "target":{"kind":"scene"},
             "azimuth_deg":-135, "elevation_deg":25, "relative_ev":0, "kelvin":2800, "size_m":1.2},
            {"id":"l09", "label":labels[1], "role":"key", "target":{"kind":"scene"},
             "azimuth_deg":35, "elevation_deg":10, "relative_ev":-2, "kelvin":9000, "distance_m":2.8},
        ],
        "reference_light":"l07", "ambient":{"kelvin":6000},
        "controls": {"zones":[{"region":"球面亮区","role":"lit","source_light":"l07"}]},
    })
    s["fields"]["scene"] = field({
        "description":"薄雾中的几何静物",
        "controls":{"light_interactions":[{
            "effect":"volumetric_shafts","source_light":"l07","medium":"mist",
            "medium_region":"陶瓷球后方薄雾","receiver":"台面上方雾体",
            "visible_pattern":"狭长光束","light_relation":"side_back",
        }]}
    })
    return s

def compile_cli(s, style):
    return run("compile", "-", "--prompt-style", style, "--json", data=json.dumps(s))

class LightPromptOwnership(unittest.TestCase):
    def test_ambient_kelvin_changes_compact_even_without_ambient_prose(self):
        a, b = scene(), scene()
        a["fields"]["light"]["value"]["ambient"] = {"kelvin":3200}
        b["fields"]["light"]["value"]["ambient"] = {"kelvin":7200}
        rc, first = compile_cli(a, "compact")
        self.assertEqual(rc, 0, first)
        rc, second = compile_cli(b, "compact")
        self.assertEqual(rc, 0, second)
        self.assertIn("环境光参考色温 3200 K", first["prompt"])
        self.assertIn("环境光参考色温 7200 K", second["prompt"])
        self.assertNotEqual(first["prompt"], second["prompt"])

    def test_same_role_lights_and_reference_survive_compact(self):
        rc, result = compile_cli(scene(), "compact")
        self.assertEqual(rc, 0, result)
        prompt = result["prompt"]
        self.assertIn("档位参照：主光 左后狭缝灯", prompt)
        self.assertIn("主光 左后狭缝灯：参考色温 2800 K，相对亮度 0 EV", prompt)
        self.assertIn("主光 右前窗口：参考色温 9000 K，相对亮度 -2 EV", prompt)
        omitted = {row["path"] for row in result["prompt_projection"]["omitted"]}
        self.assertNotIn("fields.light.value.lights", omitted)
        self.assertIn("fields.light.value.lights.0.size_m", omitted)
        self.assertIn("fields.light.value.lights.1.distance_m", omitted)

    def test_light_route_and_zone_resolve_same_declaration_in_all_prompt_styles(self):
        for style in ("full", "compact", "legacy"):
            with self.subTest(style=style):
                rc, result = compile_cli(scene(), style)
                self.assertEqual(rc, 0, result)
                self.assertIn("光源 主光 左后狭缝灯（侧逆光）", result["prompt"])
                self.assertIn("关联光源：主光 左后狭缝灯", result["prompt"])
                self.assertNotIn("l07", result["prompt"])

    def test_duplicate_labels_have_distinct_stable_readable_bindings(self):
        s = scene(("窗灯", "窗灯"))
        rig = s["fields"]["light"]["value"]
        # All rendering routes must use the same names, even if labels coincide.
        from ds.lighting import light_source_labels
        names = light_source_labels(rig)
        self.assertNotEqual(names["l07"], names["l09"])
        self.assertTrue(all("窗灯" in value for value in names.values()))
        self.assertEqual(light_source_labels(deepcopy(rig)), names)
        for style in ("full", "compact", "legacy"):
            rc, result = compile_cli(s, style)
            self.assertEqual(rc, 0, result)
            self.assertIn("光源 " + names["l07"] + "（侧逆光）", result["prompt"])
            self.assertIn(names["l07"] + "：", result["prompt"])
            self.assertIn(names["l09"] + "：", result["prompt"])

    def test_unlabeled_light_coordinates_used_in_name_are_not_reported_omitted(self):
        s = scene()
        del s["fields"]["light"]["value"]["lights"][0]["label"]
        rc, result = compile_cli(s, "compact")
        self.assertEqual(rc, 0, result)
        self.assertIn("主光（方位 -135°，仰角 25°）", result["prompt"])
        omitted = {row["path"] for row in result["prompt_projection"]["omitted"]}
        self.assertNotIn("fields.light.value.lights.0.azimuth_deg", omitted)
        self.assertNotIn("fields.light.value.lights.0.elevation_deg", omitted)
        self.assertIn("fields.light.value.lights.1.azimuth_deg", omitted)

    def test_locked_rig_keeps_numeric_setup_and_ambient_once(self):
        s = scene()
        s["fields"]["light"]["locked"] = True
        rc, result = compile_cli(s, "compact")
        self.assertEqual(rc, 0, result)
        self.assertIn("有效发光宽 1.2 m", result["prompt"])
        self.assertIn("距受照目标 2.8 m", result["prompt"])
        self.assertEqual(result["prompt"].count("环境光参考色温 6000 K"), 1)
