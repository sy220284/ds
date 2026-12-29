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


VALUE_AREAS = ("dark_pct", "mid_pct", "light_pct")


def override_groups(identity, method, key):
    """Probe meaningful alternatives without assuming every scalar is independent."""
    spec = method["params"][key]
    current = spec["default"]
    if identity == "ds-spatial-value-masses" and key in VALUE_AREAS:
        # Area fractions are a simplex: changing one requires an equal, opposite
        # change to another. Keep the third fixed so each parameter gets its own
        # explicit two-component test rather than skipping the invariant.
        partner = VALUE_AREAS[(VALUE_AREAS.index(key) + 1) % len(VALUE_AREAS)]
        partner_default = method["params"][partner]["default"]
        return [{key: current + delta, partner: partner_default - delta}
                for delta in (1, -1)]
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
        low, high = spec.get("min"), spec.get("max")
        if low is not None and high is not None:
            midpoints = [(low + high) / 2, (low + current) / 2, (current + high) / 2]
            choices.extend(int(x) if kind == "integer" else x for x in midpoints)
            if kind == "number":
                # Normalized geometry often has a valid interior but neither
                # endpoint nor a unit step fits a centered bounding box.
                span = high - low
                for fraction in (0.1, 0.01, 0.001):
                    choices.extend([current + span * fraction, current - span * fraction])
    return [{key: value} for value in choices]


class ExecutableRulesTests(unittest.TestCase):
    def test_each_method_renders_without_asset_data_and_has_an_effective_override(self):
        registry = load_methods()
        self.assertEqual(sum(int(m["category"]) <= 20 for m in registry.values()), 148)
        self.assertEqual({m["category"] for m in registry.values()}, {f"{i:02}" for i in range(1, 34)})
        self.assertEqual(len({m["template"] for m in registry.values()}), len(registry))
        self.assertEqual(len({render_method(i)["instruction"] for i in registry}), len(registry))
        overrides = 0
        expected_overrides = sum(len(m["params"]) for m in registry.values())
        for identity, method in registry.items():
            with self.subTest(method=identity):
                baseline = render_method(identity)
                self.assertTrue(baseline["instruction"].strip())
                self.assertNotIn("assets/", baseline["instruction"])
                self.assertGreaterEqual(len(method["params"]), 2)
            for key, spec in method["params"].items():
                with self.subTest(method=identity, parameter=key):
                    # Location/coverage/contrast only describe a mark explicitly enabled by its recipe.
                    mark_recipe = identity == "atl-24-c3831e358467"
                    context = {"pattern": "鼻翼一带的自然毛孔"} if mark_recipe and key != "pattern" else {}
                    active = render_method(identity, context)
                    for group in override_groups(identity, method, key):
                        alt = group[key]
                        if (alt == spec["default"]
                                or (mark_recipe and key == "pattern" and alt == "none")):
                            continue
                        try:
                            changed = render_method(identity, {**context, **group})
                        except MethodError:
                            continue
                        self.assertNotEqual(active["instruction"], changed["instruction"], key)
                        for changed_key, value in group.items():
                            self.assertNotEqual(value, method["params"][changed_key]["default"], changed_key)
                            self.assertEqual(changed["parameters"][changed_key], value, changed_key)
                        if identity == "ds-spatial-value-masses" and key in VALUE_AREAS:
                            # A changed partner alone must not satisfy the invariant: the full
                            # emitted text must contain BOTH new values, not just return them
                            # in metadata. The independent template expansion is this oracle.
                            expected_values = {k: v["default"] for k, v in method["params"].items()}
                            expected_values.update(group)
                            self.assertEqual(changed["parameters"], expected_values)
                            self.assertEqual(changed["instruction"], method["template"].format(**expected_values))
                            self.assertEqual(sum(changed["parameters"][k] for k in VALUE_AREAS), 100)
                        overrides += 1
                        break
                    else:
                        self.fail(f"{identity}: no effective valid override for {key}")
        # No newly added parameter may silently escape the invariant.
        self.assertEqual(overrides, expected_overrides)

    def test_conserved_value_areas_require_compensation_and_emit_every_change(self):
        identity = "ds-spatial-value-masses"
        method = load_methods()[identity]
        baseline = render_method(identity)
        for key in VALUE_AREAS:
            with self.subTest(parameter=key):
                current = method["params"][key]["default"]
                with self.assertRaises(MethodError):
                    render_method(identity, {key: current + 1})
                # Exercise each area in both directions, not just the first valid group.
                for group in override_groups(identity, method, key):
                    self.assertEqual(len(group), 2)
                    self.assertIn(key, group)
                    expected = dict(baseline["parameters"], **group)
                    actual = render_method(identity, group)
                    self.assertEqual(sum(expected[k] for k in VALUE_AREAS), 100)
                    self.assertEqual(actual["parameters"], expected)
                    self.assertEqual(actual["instruction"], method["template"].format(**expected))
                    self.assertNotEqual(actual["instruction"], baseline["instruction"])
                    for changed_key in group:
                        self.assertNotEqual(expected[changed_key], baseline["parameters"][changed_key])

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
        # The first subject recipe is inertia: establish its actual movement
        # phase instead of relying on an unrelated default template.
        before = json.loads(raw)
        before["fields"]["subjects.a.action"] = {"status":"specified","value":"回身末段伸出右手接伞"}
        raw = json.dumps(before)
        code, out = run("method", "apply", "-", method["id"], "--subject", "a", "--json", data=raw)
        self.assertEqual(code, 0, out)
        path = method["target"].replace("{subject}", "a")
        self.assertTrue(out["fields"][path]["source"].startswith("method:"))
        if path.startswith("subjects.a."):
            other = path.replace("subjects.a.", "subjects.b.")
            before = json.loads(raw)["fields"]
            self.assertEqual(out["fields"].get(other), before.get(other))
