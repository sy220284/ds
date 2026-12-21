"""Exercise resolution choices through the real CLI, not just the math helper."""
import json
from pathlib import Path
import tempfile
import unittest

from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


class ResolutionCLITests(unittest.TestCase):
    def test_previews_scale_by_ratio_not_landscape_templates(self):
        code, result = run("resolutions", "--ratio", "9:16", "--json")
        self.assertEqual(code, 0, result)
        self.assertEqual([(row["resolution_preset"], row["width_px"],row["height_px"]) for row in result],
                         [("2k",1152,2048),("4k",2160,3840),("8k",4320,7680)])

    def test_manifest_and_prompt_share_original_preset_at_exact_aspect(self):
        scene = json.loads((ROOT/"examples/07-layout.json").read_text(encoding="utf-8"))
        scene["production"] = {"delivery":{"count":1,"independent":True,"resolution_preset":"4K"}}
        data = json.dumps(scene)
        code, compiled = run("compile","-","--delivery","--json",data=data)
        self.assertEqual(code,0,compiled)
        self.assertIn("3840×2560",compiled["prompt"])
        self.assertNotIn("width_px",compiled["scene"]["production"]["delivery"])
        code, manifest = run("manifest","-","--json",data=data)
        self.assertEqual(code,0,manifest)
        self.assertEqual((manifest["delivery"]["width_px"],manifest["delivery"]["height_px"]),(3840,2560))
        self.assertEqual(manifest["delivery"]["resolution_preset"],"4k")
        with tempfile.TemporaryDirectory() as tmp:
            seen = Path(tmp)/"observed.json"
            seen.write_text(json.dumps({"assets":[{"id":"one","width_px":1920,"height_px":1280,
                                                    "frame_count":1,"independent":True}]}))
            code, rejected = run("manifest","-","--observed",str(seen),"--json",data=data)
        self.assertEqual(code,2,rejected)
        self.assertFalse(rejected["ok"])

    def test_reframe_recomputes_preset_without_silently_editing_source(self):
        scene = json.loads((ROOT/"examples/07-layout.json").read_text(encoding="utf-8"))
        scene["production"] = {"delivery":{"count":1,"independent":True,"resolution_preset":"8k"}}
        code, changed = run("reframe", "-", "--ratio", "9:16", "--framing", "双人近景", "--json", data=json.dumps(scene))
        self.assertEqual(code,0,changed)
        self.assertEqual(changed["production"]["delivery"],scene["production"]["delivery"])
        code, manifest = run("manifest","-","--json",data=json.dumps(changed))
        self.assertEqual(code,0,manifest)
        self.assertEqual((manifest["delivery"]["width_px"],manifest["delivery"]["height_px"]),(4320,7680))
