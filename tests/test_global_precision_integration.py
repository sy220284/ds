"""Exercise the compiled, user-facing single-frame controls."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.compiler import scene_schema

ROOT = Path(__file__).resolve().parents[1]


def cli(*args, scene=None):
    return subprocess.run(
        [sys.executable, "-m", "ds", *args], cwd=ROOT,
        input=json.dumps(scene, ensure_ascii=False) if scene else None,
        text=True, capture_output=True, check=False,
    )


class GlobalPrecisionIntegration(unittest.TestCase):
    def test_schema_keeps_dimensions_and_describes_opt_in_controls(self):
        contract = scene_schema()
        self.assertEqual(len(contract["dimensions"]), 42)
        self.assertIn("camera.equivalent_focal_mm",contract["dimensions"])
        self.assertEqual(contract["dimensions"]["mood"], "情绪基调")
        self.assertEqual(contract["dimensions"]["grading"], "影调与调色")
        self.assertEqual(set(contract["global_controls"]), {"layout", "look", "scene", "camera_look", "palette_relations"})
        self.assertIsNone(contract["global_controls"]["camera_look"]["defaults"])
        self.assertTrue(contract["global_controls"]["camera_look"]["optional"])
        self.assertEqual(contract["global_controls"]["camera_look"]["field"], "fields.grading.value.camera_look")
        self.assertEqual(contract["global_controls"]["palette_relations"]["scope"],"existing_palette_only")

    def test_invalid_controls_do_not_leak_into_model_prompt(self):
        scene = json.loads((ROOT / "examples" / "02-scene.json").read_text())
        scene["fields"]["motion"] = {"status": "specified", "value": {"controls": {"unsupported": "不要出现在模型词中"}}}
        result = cli("compile", "-", "--json", scene=scene)
        self.assertNotEqual(result.returncode, 0)
        rejected = json.loads(result.stdout)
        self.assertIsNone(rejected["prompt"])
        self.assertEqual(rejected["sections"], [])

    def test_look_controls_render_in_all_prompt_styles_without_raw_keys(self):
        s = json.loads((ROOT / "examples" / "02-scene.json").read_text())
        s["fields"]["material"]["value"] = {"controls": {"surfaces": [
            {"id": "cup", "region": "右侧杯口", "material": "薄玻璃", "roughness": 0.15}
        ]}}
        s["fields"]["material"]["status"] = "specified"
        s["fields"]["texture"] = {"status": "specified", "value": {"controls": {"surfaces": [
            {"surface_id": "cup", "pattern": "细斜纹", "direction": "沿杯口斜向延伸"}
        ]}}}
        for style in ("full", "compact", "legacy"):
            with self.subTest(style=style):
                result = cli("compile", "-", "--json", "--prompt-style", style, scene=s)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                p = json.loads(result.stdout)["prompt"]
                for text in ("薄玻璃", "细斜纹", "右侧杯口"):
                    self.assertIn(text, p)
                self.assertNotIn("controls", p)
                self.assertNotIn("surface_id", p)

    def test_inactive_layout_preserves_framing(self):
        s = json.loads((ROOT / "examples" / "02-scene.json").read_text())
        s["fields"]["layout"] = {"status": "not_applicable", "value": None}
        result = cli("compile", "-", "--json", scene=s)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIsNotNone(json.loads(result.stdout)["prompt"])

    def test_controlled_layout_reframes_through_cli_and_preserves_gaze(self):
        s = json.loads((ROOT / "examples" / "07-layout.json").read_text())
        s["fields"]["layout"]["value"]["controls"] = {
            "bindings": {"receiver-face": "subject:a", "giver-face": "subject:b"},
            "gaze": [{"actor": "a", "origin": "receiver-face",
                      "target": "subject:b", "anchor": "giver-face", "direction": "right"}],
            "crop": {"max_scale": 3, "keep": ["receiver-face", "giver-face"]},
        }
        s["fields"]["subjects.a.gaze"] = {"status": "specified", "value": {"target": "subject:b"}}
        s["fields"]["interaction"]["value"]["gaze_targets"]["a"] = "subject:b"
        mapped = cli("layout-map", "-", "--json", scene=s)
        self.assertEqual(mapped.returncode, 0, mapped.stdout + mapped.stderr)
        self.assertEqual(json.loads(mapped.stdout)["authored_controls"]["gaze"][0]["geometry"],
                         "supported_by_boxes")
        cropped = cli("reframe", "-", "--ratio", "9:16", "--plan", "--json", scene=s)
        self.assertEqual(cropped.returncode, 0, cropped.stdout + cropped.stderr)
        after = json.loads(cropped.stdout)["scene"]
        prompt = cli("compile", "-", "--json", "--prompt-style", "compact", scene=after)
        self.assertEqual(prompt.returncode, 0, prompt.stdout + prompt.stderr)
        self.assertIn("递伞者的脸", json.loads(prompt.stdout)["prompt"])
