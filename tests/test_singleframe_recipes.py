"""Single-frame refinements are opt-in, parameterized and usable at the CLI."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.compiler import compile_scene
from ds.discovery import origin_for
from ds.methods import MethodError, load_methods, render_method

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "ds-singleframe-"
NAMES = {
    "edge-counterweight": ("边缘锚点与对侧配重", "edge_treatment"),
    "paired-negative-space": ("双侧负形与呼吸通道", "density_balance"),
    "cross-layer-echo": ("跨层形态呼应与主次", "depth_organization"),
    "near-far-juxtaposition": ("近物远人与尺度连接", "composition"),
    "narrow-light-band": ("窄亮带定向揭示", "visual_priority"),
    "warm-bokeh-dark-cloth": ("暖色散景与暗衣分离", "light"),
    "warm-island": ("冷环境中的共享暖色岛", "palette"),
    "circular-horizon": ("圆形内框与水平线分层", "framing"),
    "visual-return-loop": ("四节点回环读图", "secondary_read"),
}


def fixture():
    return json.loads((ROOT / "examples/07-layout.json").read_text(encoding="utf-8"))


def cli(*args, data=None, expected=0):
    cp = subprocess.run([sys.executable, "-B", "-m", "ds", *args], cwd=ROOT,
                        input=json.dumps(data, ensure_ascii=False) if data is not None else None,
                        capture_output=True, text=True)
    if cp.returncode != expected:
        raise AssertionError((cp.returncode, cp.stdout, cp.stderr))
    return json.loads(cp.stdout)


class SingleFrameRecipeTests(unittest.TestCase):
    def test_new_recipes_are_distinct_builtin_single_frame_methods(self):
        registry = load_methods()
        self.assertEqual(set(k.removeprefix(PREFIX) for k in registry if k.startswith(PREFIX)), set(NAMES))
        rendered = set()
        for slug, (name, target) in NAMES.items():
            identity = PREFIX + slug
            row = registry[identity]
            self.assertEqual((row["name"], row["target"]), (name, target))
            self.assertEqual(origin_for(identity), {"origin": "builtin", "source_method_id": None})
            result = render_method(identity)
            self.assertEqual(result["writes"], {})
            self.assertGreaterEqual(len(result["checks"]), 2)
            self.assertNotIn("{", result["instruction"])
            rendered.add(result["instruction"])
        self.assertEqual(len(rendered), len(NAMES))

    def test_every_parameter_changes_observable_instruction_and_is_typed(self):
        for slug in NAMES:
            identity = PREFIX + slug
            row = load_methods()[identity]
            baseline = render_method(identity)
            for key, spec in row["params"].items():
                with self.subTest(recipe=slug, parameter=key):
                    if spec["type"] == "enum":
                        choice = next(x for x in spec["choices"] if x != spec["default"])
                    elif spec["type"] in ("integer", "number"):
                        choice = spec["min"] if spec["default"] != spec["min"] else spec["max"]
                    else:
                        choice = "已声明的蓝色杯沿"
                    changed = render_method(identity, {key: choice})
                    self.assertNotEqual(changed["instruction"], baseline["instruction"])
                    with self.assertRaises(MethodError):
                        render_method(identity, {key: []})
                    if spec["type"] in ("integer", "number"):
                        from ds.methods import numeric_parameter_domain
                        low, high, _, closed = numeric_parameter_domain(key,spec,identity)
                        outside=spec["max"]+1
                        if high is not None and (outside>high or (outside==high and not closed)):
                            with self.assertRaises(MethodError):
                                render_method(identity,{key:outside})
                        else:
                            self.assertNotEqual(render_method(identity,{key:outside})["instruction"],baseline["instruction"])
                        if high is not None:
                            with self.assertRaises(MethodError):
                                render_method(identity,{key:high+1})
                    elif spec["type"] == "enum":
                        with self.assertRaises(MethodError):
                            render_method(identity, {key: "unsupported"})

    def test_cli_discover_apply_compile_both_forms_and_do_not_touch_other_axes(self):
        base = fixture()
        unchanged = copy.deepcopy(base)
        for slug, (name, target) in NAMES.items():
            identity = PREFIX + slug
            with self.subTest(recipe=slug):
                listed = cli("method", "list", "--query", name, "--json")
                self.assertEqual(listed[0]["id"], identity)
                expected = render_method(identity)["instruction"]
                scene = cli("method", "apply", "-", identity, "--json", data=base)
                self.assertEqual(scene["fields"][target]["value"], expected)
                self.assertEqual(scene["fields"][target]["source"], "method:" + identity)
                for path, value in base["fields"].items():
                    if path != target:
                        self.assertEqual(scene["fields"][path], value, path)
                for form in ("full", "compact"):
                    result = cli("compile", "-", "--prompt-style", form, "--json", data=scene)
                    self.assertTrue(result["ok"], result.get("issues"))
                    self.assertIn(expected, result["prompt"])
        self.assertEqual(base, unchanged)

    def test_selected_overrides_and_lock_fail_atomically(self):
        base = fixture()
        identity = PREFIX + "edge-counterweight"
        with tempfile.TemporaryDirectory() as folder:
            params = Path(folder) / "params.json"
            params.write_text(json.dumps({"edge": "下边缘", "margin_pct": 9}, ensure_ascii=False), encoding="utf-8")
            scene = cli("method", "apply", "-", identity, "--params", str(params), "--json", data=base)
        self.assertIn("下边缘", scene["fields"]["edge_treatment"]["value"])
        self.assertIn("9%", scene["fields"]["edge_treatment"]["value"])
        base["fields"]["edge_treatment"] = {"status": "specified", "value": "保留作者裁切", "locked": True}
        error = cli("method", "apply", "-", identity, "--json", data=base, expected=2)
        self.assertEqual(error["error"]["code"], "locked_field")
        self.assertNotIn("fields", error)

    def test_independent_recipes_compose_without_changing_subjects_or_layout(self):
        base = fixture()
        chosen = [PREFIX + s for s in ("edge-counterweight", "paired-negative-space", "cross-layer-echo")]
        with tempfile.TemporaryDirectory() as folder:
            selected = Path(folder) / "selections.json"
            selected.write_text(json.dumps({"selections": [{"id": i} for i in chosen]}), encoding="utf-8")
            result = cli("method", "compose", "-", "--selections", str(selected), "--json", data=base)
        self.assertEqual(result["fields"]["layout"], base["fields"]["layout"])
        for key, value in base["fields"].items():
            if key.startswith("subjects."):
                self.assertEqual(result["fields"][key], value)
        compiled = compile_scene(result, strict=True)
        self.assertTrue(compiled["ok"], compiled.get("issues"))
        for identity in chosen:
            self.assertIn(render_method(identity)["instruction"], compiled["prompt"])


if __name__ == "__main__":
    unittest.main()
