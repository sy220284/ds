"""Exercise the coordinate-and-deliver workflow through the installed CLI contract."""
import json
from pathlib import Path
import tempfile
import unittest

from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    return json.loads((ROOT / "examples" / f"{name}.json").read_text(encoding="utf-8"))


class ContractCLITests(unittest.TestCase):
    def test_fixed_style_survives_compile_and_refuses_revision(self):
        scene = load("01-portrait")
        scene["coherence"] = {"fixed": {"style": scene["fields"]["style"]["value"]}}
        code, compiled = run("compile", "-", "--json", data=json.dumps(scene))
        self.assertEqual(code, 0, compiled)
        self.assertEqual(compiled["scene"]["coherence"], scene["coherence"])
        self.assertNotIn("coherence.fixed", compiled["prompt"])
        with tempfile.TemporaryDirectory() as tmp:
            changes = Path(tmp) / "changes.json"
            changes.write_text(json.dumps({"style": "明艳动画"}), encoding="utf-8")
            code, rejected = run("revise", "-", "--changes", str(changes), "--json", data=json.dumps(scene))
        self.assertEqual(code, 2, rejected)
        self.assertTrue(rejected.get("issues"), rejected)
        self.assertNotIn("fields", rejected)

    def test_delivery_requires_product_identity_on_legacy_scenes(self):
        s = load("03-product")
        code, example = run("validate", "-", "--delivery", "--json", data=json.dumps(s))
        self.assertEqual(code, 0, example)

        # Construct the legacy case explicitly; the first-use example is complete.
        del s["fields"]["product"]
        s["goal"] = "柔和清冷"
        s["fields"]["scene"]["value"] = "素灰台面"
        code, old = run("validate", "-", "--strict", "--json", data=json.dumps(s))
        self.assertEqual(code, 0, old)
        code, report = run("validate", "-", "--delivery", "--json", data=json.dumps(s))
        self.assertEqual(code, 2, report)
        self.assertIn(
            ("DELIVERY_PRODUCT_IDENTITY_REQUIRED", "product"),
            [(row["code"], row["path"]) for row in report["issues"]],
        )
        s["fields"]["product"] = {"status": "specified", "value": "无牌墨绿色釉陶杯，短圆把"}
        code, out = run("compile", "-", "--delivery", "--json", data=json.dumps(s))
        self.assertEqual(code, 0, out)
        self.assertIn("无牌墨绿色釉陶杯", out["prompt"])

    def test_draft_scene_roundtrip_preserves_policies_without_inventing_values(self):
        brief = {
            "profile": "portrait", "goal": "先看在门口停住的手", "subjects": ["a"],
            "fields": {"style": {"status": "specified", "value": "自然纪实摄影"}},
            "coherence": {"fixed": {"style": "自然纪实摄影"}},
        }
        code, result = run("draft", "-", "--json", data=json.dumps(brief))
        self.assertEqual(code, 0, result)
        self.assertFalse(result["ready"])
        self.assertEqual(result["scene"]["fields"]["subjects.a.appearance"], {"status": "unknown", "value": None})
        self.assertEqual(result["scene"]["coherence"], brief["coherence"])
        code, raw = run("draft", "-", "--scene-only", "--json", data=json.dumps(brief))
        self.assertEqual(code, 0, raw)
        self.assertEqual(raw, result["scene"])
        code, check = run("compile", "-", "--delivery", "--json", data=json.dumps(raw))
        self.assertEqual(code, 2, check)
        self.assertFalse(check.get("prompt"))

    def test_machine_color_scope_renders_as_visible_language(self):
        s = load("02-scene")
        s["fields"]["palette"]["value"] = "用灰阶明暗区分叶片和石板"
        s["fields"]["style"]["value"] = {"color_mode":"black_and_white", "scope":"whole_frame",
                                           "description":"保留自然玻璃水滴和阴影细节"}
        code, result = run("compile", "-", "--json", data=json.dumps(s))
        self.assertEqual(code, 0, result)
        self.assertIn("全幅黑白", result["prompt"])
        self.assertIn("自然玻璃水滴", result["prompt"])
        self.assertNotIn("black_and_white", result["prompt"])
        self.assertEqual(result["scene"]["fields"]["style"], s["fields"]["style"])
