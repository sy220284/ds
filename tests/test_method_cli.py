"""Integration tests for executable rule data, including real CLI calls."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.methods import MethodError, load_methods, render_method

ROOT = Path(__file__).resolve().parents[1]


def run(*args, data=None):
    cp = subprocess.run([sys.executable, "-m", "ds", *args], input=data, text=True,
                        capture_output=True, cwd=ROOT, check=False)
    return cp.returncode, json.loads(cp.stdout)


class ExecutableRulesTests(unittest.TestCase):
    def test_each_method_renders_without_asset_data_and_has_an_effective_override(self):
        registry = load_methods()
        self.assertEqual(sum(int(m["category"]) <= 20 for m in registry.values()), 148)
        self.assertEqual({m["category"] for m in registry.values()}, {f"{i:02}" for i in range(1, 29)})
        self.assertEqual(len({m["template"] for m in registry.values()}), len(registry))
        self.assertEqual(len({render_method(i)["instruction"] for i in registry}), len(registry))
        overrides = 0
        for identity, method in registry.items():
            with self.subTest(method=identity):
                baseline = render_method(identity)
                self.assertTrue(baseline["instruction"].strip())
                self.assertNotIn("assets/", baseline["instruction"])
                self.assertGreaterEqual(len(method["params"]), 2)
                for key, spec in method["params"].items():
                    # Location/coverage/contrast only describe a mark explicitly enabled by its recipe.
                    mark_recipe = identity == "atl-24-c3831e358467"
                    context = {"pattern": "稀疏细小雀斑"} if mark_recipe and key != "pattern" else {}
                    active = render_method(identity, context)
                    current = spec["default"]
                    kind = spec["type"]
                    if kind == "enum":
                        choices = spec["choices"]
                    elif kind == "boolean":
                        choices = [not current]
                    elif kind == "string":
                        choices = ["取景变量"]
                    else:
                        choices = [spec["min"]] if "min" in spec else []
                        if "max" in spec:
                            choices.append(spec["max"])
                        choices.extend([current + 1, current - 1])
                    for alt in choices:
                        if alt == current or (mark_recipe and key == "pattern" and alt == "none"):
                            continue
                        try:
                            changed = render_method(identity, {**context, key: alt})
                        except MethodError:
                            continue
                        self.assertNotEqual(active["instruction"], changed["instruction"], key)
                        overrides += 1
                        break
                    else:
                        self.fail(f"{identity}: no independently effective valid override for {key}")
        self.assertGreaterEqual(overrides, 296)

    def test_method_schema_render_and_apply_keep_subject_and_locks(self):
        code, hits = run("method", "list", "--query", "三角构图", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(len(hits), 1)
        identity = hits[0]["id"]
        code, schema = run("--json", "method", "schema", identity)
        self.assertEqual(code, 0)
        self.assertIn("params", schema)
        code, rendered = run("method", "render", identity, "--json")
        self.assertEqual(code, 0)
        source = json.loads((ROOT / "examples/01-portrait.json").read_text(encoding="utf-8"))
        code, updated = run("method", "apply", "-", identity, "--json", data=json.dumps(source))
        self.assertEqual(code, 0, updated)
        self.assertEqual(updated["fields"]["composition"]["value"], rendered["instruction"])
        for path, old in source["fields"].items():
            if path != "composition":
                self.assertEqual(updated["fields"][path], old, path)
        source["fields"]["composition"]["locked"] = True
        source["fields"]["composition"]["status"] = "specified"
        code, err = run("method", "apply", "-", identity, "--json", data=json.dumps(source))
        self.assertEqual(code, 2)
        self.assertEqual(err["error"]["code"], "locked_field")

    def test_bad_override_is_structured_and_does_not_echo_prompt(self):
        identity = next(iter(load_methods()))
        code, err = run("method", "render", identity, "--params", "-", "--json",
                        data='{"not_available": true}')
        self.assertEqual(code, 2)
        self.assertFalse(err["ok"])
        self.assertNotIn("instruction", err)

    def test_subject_rule_requires_an_explicit_existing_subject(self):
        method = next(x for x in load_methods().values() if "{subject}" in x["target"])
        raw = (ROOT / "examples/01-portrait.json").read_text(encoding="utf-8")
        code, err = run("method", "apply", "-", method["id"], "--json", data=raw)
        self.assertEqual(code, 2)
        self.assertEqual(err["error"]["code"], "method_subject_required")
        code, out = run("method", "apply", "-", method["id"], "--subject", "a", "--json", data=raw)
        self.assertEqual(code, 0, out)
        path = method["target"].replace("{subject}", "a")
        self.assertTrue(out["fields"][path]["source"].startswith("method:"))
        if path.startswith("subjects.a."):
            other = path.replace("subjects.a.", "subjects.b.")
            before = json.loads(raw)["fields"]
            self.assertEqual(out["fields"].get(other), before.get(other))
