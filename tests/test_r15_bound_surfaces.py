"""Additional selectable surface responses, with actual CLI delivery evidence."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_bound_content_assets import base
from test_art_routes import cli

PAIRS = (
    ("material-bound-frosted-glass", "texture-bound-frosted-glass-detail", "磨砂半透明玻璃", "磨砂半透明玻璃瓶", "轮廓模糊"),
    ("material-bound-unglazed-ceramic", "texture-bound-unglazed-ceramic-detail", "无釉哑光陶瓷", "无釉哑光陶瓷瓶", "宽缓"),
)


def scene_for(label):
    s = base()
    s["goal"] = f"一只虚构无字无牌的{label}，独立拍摄，表面和瓶底接触清楚。"
    for path, value in {
        "scene": f"无字深灰摄影台，一块黑石承载一只{label}",
        "product": f"无字无牌的{label}，只有一件商品",
        "composition": "瓶身略偏左，底部与石面接触清楚，右侧留空",
        "palette": "炭灰，保留瓶身固有色",
        "aesthetics": "克制、精确，以材料表面和轮廓丰富画面",
        "light": "左后条形柔光，正面弱补光",
        "focus": "瓶体前缘和表面清楚，后轮廓自然略柔",
        "camera.angle": "略俯视的三分之四正面",
        "framing": {"description": "方形近景，完整瓶身和底面接触", "visible": ["object:bottle"]},
    }.items():
        s["fields"][path]["value"] = value
    s["fields"]["layout"]["value"]["anchors"][0]["label"] = f"完整{label}"
    s["fields"]["layout"]["value"]["reserved"][0]["label"] = "瓶身外侧低纹理暗背景"
    s["production"]["blocking"]["objects"]["bottle"]["label"] = label
    return s


def compose(s, *ids, binding="bottle"):
    with tempfile.TemporaryDirectory() as folder:
        f = Path(folder) / "selections.json"
        f.write_text(json.dumps({"selections": [{"id": identity, "bindings": {"prop": binding}} for identity in ids]}))
        return cli("assets", "compose", "-", "--selections", f, data=s)


class BoundSurfacesR15(unittest.TestCase):
    def test_actual_discover_plan_apply_delivery_and_review(self):
        for material, texture, literal, label, cue in PAIRS:
            with self.subTest(material=material):
                s = scene_for(label)
                before = deepcopy(s)
                for identity, axis in ((material, "material"), (texture, "texture")):
                    rc, found = cli("discover", literal, "--kind", "asset", "--dimension", axis)
                    self.assertEqual(rc, 0, found)
                    self.assertTrue(found["candidate_only"])
                    self.assertIn(identity, {r["id"] for r in found["results"]})
                    rc, row = cli("assets", "show", identity)
                    self.assertEqual(rc, 0, row)
                    self.assertEqual(row["requirements"]["empty_fields"], [axis])
                    self.assertEqual(row["requirements"]["visible"], ["object:{prop}"])
                    if axis == "texture":
                        self.assertEqual(row["requirements"]["surface_materials"], {"{prop}": literal})
                common = "磨砂玻璃" if "frosted" in material else "无釉陶瓷"
                rc, found = cli("discover", common, "--kind", "asset", "--dimension", "material")
                self.assertEqual(rc, 0, found)
                self.assertIn(material, {r["id"] for r in found["results"]})
                with tempfile.TemporaryDirectory() as folder:
                    f = Path(folder) / "source.json"
                    f.write_text(json.dumps(s, ensure_ascii=False))
                    rc, preview = cli("plan", "--text", literal, "--scene", f, "--goal-mode", "preserve")
                self.assertEqual(rc, 0, preview)
                self.assertFalse(preview["applied"])
                choices = [r for r in preview["choices"] if r["id"] == material]
                self.assertTrue(choices, preview["choices"])
                self.assertFalse(choices[0]["eligible"])
                self.assertFalse(choices[0]["applied"])
                rc, after = compose(s, texture, material)
                self.assertEqual(rc, 0, after)
                self.assertEqual(s, before)
                self.assertEqual(after["production"], s["production"])
                self.assertEqual({k for k in after["fields"] if after["fields"][k] != s["fields"].get(k)}, {"material", "texture"})
                self.assertEqual(after["fields"]["material"]["value"]["controls"]["surfaces"][0]["material"], literal)
                self.assertEqual(after["fields"]["texture"]["value"]["controls"]["surfaces"][0]["surface_id"], "bottle")
                # The older clear-glass and two-zone ceramic recipes are not
                # executable replacements for an already explicit surface.
                existing = "atl-07-2d8e9bd44287" if "frosted" in material else "atl-24-6198e19ed75a"
                rc, advice = cli("recommend", "-", "--method", existing, data=after)
                self.assertEqual(rc, 0, advice)
                self.assertEqual(advice["status"], "disabled")
                self.assertFalse(advice["applied"])
                rc, receipt = cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", "--handoff", data=after)
                self.assertEqual(rc, 0, receipt)
                self.assertIn(literal, receipt["prompt"])
                self.assertIn(cue, receipt["prompt"])
                with tempfile.TemporaryDirectory() as folder:
                    f = Path(folder) / "handoff.json"
                    f.write_text(json.dumps(receipt, ensure_ascii=False))
                    rc, review = cli("frame-review", "-", "--handoff", f, data=after)
                self.assertEqual(rc, 0, review)
                self.assertFalse(review["media_read"])
                self.assertFalse(review["pixel_analysis"])
                checks = {r["kind"]: r for r in review["requirements"] if r["kind"] in {"bound_material", "bound_texture"}}
                self.assertEqual(set(checks), {"bound_material", "bound_texture"})
                self.assertEqual(checks["bound_material"]["expected"]["object"], "bottle")
                self.assertEqual(checks["bound_texture"]["expected"]["object"], "bottle")
                self.assertTrue(all(r["evidence_required"] for r in checks.values()))

    def test_reject_missing_wrong_hidden_and_ambiguous_surfaces_and_preserve_layers(self):
        for material, texture, literal, label, _ in PAIRS:
            with self.subTest(material=material):
                scene = scene_for(label)
                for bad in ("missing", "stone"):
                    rc, error = compose(scene, material, binding=bad)
                    self.assertEqual(rc, 2, error)
                rc, error = compose(scene, texture)
                self.assertEqual(rc, 2, error)
                hidden = deepcopy(scene)
                hidden["fields"]["framing"]["value"] = {"description": "侧面空台", "excluded": ["object:bottle"]}
                rc, error = compose(hidden, material)
                self.assertEqual(rc, 2, error)
                self.assertEqual(error["error"]["code"], "asset_requirement")
                rc, after = compose(scene, material)
                self.assertEqual(rc, 0, after)
                after["production"]["blocking"]["objects"]["cap"] = {"kind": "prop", "label": "单独的金属瓶盖"}
                after["fields"]["framing"]["value"]["visible"].append("object:cap")
                rc, error = cli("assets", "apply", "-", texture, data=after)
                self.assertEqual(rc, 2, error)
                self.assertEqual(error["error"]["code"], "asset_invalid_binding")
                field = after["fields"]["material"]
                field.pop("source")
                field["locked"] = True
                surfaces = field["value"]["controls"]["surfaces"]
                surfaces.append({"id": "cap", "region": "单独的瓶盖表面", "material": "金属"})
                before = deepcopy(field)
                rc, error = compose(after, texture, binding="cap")
                self.assertEqual(rc, 2, error)
                self.assertEqual(error["error"]["details"]["surface_id"], "cap")
                self.assertEqual(error["error"]["details"]["actual_material"], "金属")
                rc, preserved = compose(after, texture)
                self.assertEqual(rc, 0, preserved)
                self.assertEqual(preserved["fields"]["material"], before)
                rc, error = compose(after, material)
                self.assertEqual(rc, 2, error)
                for wrong in ("透明玻璃", "作者未明确材质"):
                    invalid = deepcopy(after)
                    invalid["fields"]["material"]["value"]["controls"]["surfaces"][0]["material"] = wrong
                    invalid["fields"]["material"]["value"]["controls"]["surfaces"][1]["material"] = literal
                    rc, error = compose(invalid, texture)
                    self.assertEqual(rc, 2, error)
                    self.assertEqual(error["error"]["details"]["surface_id"], "bottle")
                    self.assertEqual(error["error"]["details"]["actual_material"], wrong)
                invalid = deepcopy(after)
                invalid["fields"]["material"]["value"]["controls"]["surfaces"].append(deepcopy(surfaces[0]))
                rc, error = compose(invalid, texture)
                self.assertEqual(rc, 2, error)
                hidden = deepcopy(after)
                hidden["fields"]["framing"]["value"] = {"description": "侧面空台", "excluded": ["object:bottle"]}
                rc, error = compose(hidden, texture)
                self.assertEqual(rc, 2, error)


if __name__ == "__main__":
    unittest.main()
