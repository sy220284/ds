"""Explicit portrait knobs never silently choose their sibling parameters."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from ds.cli import main
from ds.compiler import compile_scene
from ds.methods import MethodError, load_methods, render_method
from test_compiler import add_subject, field, make_scene

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = {
    "ds-27-iris-color": ("base_color", "灰绿", "虹膜主色"),
    "ds-27-skin-finish": ("moisture", "局部偏干", "表面润度"),
    "ds-27-skin-tone": ("depth", "中深", "肤色固有深浅"),
    "ds-27-hair-style": ("length", "及腰", "头发长度"),
    "ds-27-hair-color": ("base_color", "银灰", "头发基底颜色"),
}


def scene():
    value = make_scene("portrait")
    add_subject(value, "a")
    return value


class SparseAppearanceMethodTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def document(self, name, value):
        path = self.folder / (name + ".json")
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return str(path)

    def cli(self, *args, status=0):
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = main(args)
        payload = json.loads(stream.getvalue())
        self.assertEqual(code, status, payload)
        return payload

    def apply(self, value, identity, params=None, *, bundle=False, status=0):
        args = ["method", "apply", self.document("scene", value), identity, "--subject", "a"]
        if params is not None:
            args += ["--params", self.document("params", params)]
        if bundle:
            args += ["--bundle"]
        return self.cli(*args, "--json", status=status)

    def test_all_five_render_only_explicit_parameters(self):
        for identity, (parameter, value, label) in CONTROLS.items():
            with self.subTest(identity=identity):
                rendered = render_method(identity, {parameter: value})
                self.assertEqual(rendered["parameters"], {parameter: value})
                self.assertEqual(rendered["parameter_sources"], {parameter: "explicit"})
                self.assertEqual(rendered["parameter_mode"], "sparse")
                self.assertEqual(rendered["field_values"], {label: value})
                self.assertIn(value, rendered["instruction"])
                for key, spec in load_methods()[identity]["params"].items():
                    if key != parameter:
                        self.assertNotIn(spec["default"], rendered["instruction"])

    def test_empty_parameters_are_noop_not_a_preset_even_when_locked(self):
        base = scene()
        base["fields"]["subjects.a.hair"]["locked"] = True
        for identity in CONTROLS:
            with self.subTest(identity=identity):
                self.assertEqual(render_method(identity)["parameters"], {})
                self.assertEqual(self.apply(base, identity), base)
                self.assertEqual(self.apply(base, identity, {}), base)

    def test_bundle_is_explicit_and_traces_overrides_vs_defaults(self):
        for identity, (parameter, value, _) in CONTROLS.items():
            with self.subTest(identity=identity):
                rendered = render_method(identity, {parameter: value}, bundle=True)
                self.assertEqual(set(rendered["parameters"]), set(load_methods()[identity]["params"]))
                self.assertEqual(rendered["parameter_mode"], "bundle")
                for key in rendered["parameters"]:
                    self.assertEqual(rendered["parameter_sources"][key], "explicit" if key == parameter else "bundle_default")
                applied = self.apply(scene(), identity, {parameter: value}, bundle=True)
                entry = applied["fields"][rendered["target"].replace("{subject}", "a")]
                provenance = json.loads(entry["source"].split(";", 1)[1])
                self.assertEqual(provenance["mode"], "bundle")
                self.assertEqual(provenance["explicit"], [parameter])
                self.assertEqual(provenance["parameters"][parameter], "explicit")

    def test_sparse_updates_merge_structured_authored_values_and_remain_idempotent(self):
        base = scene()
        path = "subjects.a.hair_style"
        base["fields"][path] = field({"bangs": "薄刘海", "silhouette": "柔和大波浪", "发饰": "木簪"}, source="author-design")
        first = self.apply(base, "ds-27-hair-style", {"length": "及腰"})
        self.assertEqual(first["fields"][path]["value"], {
            "刘海或额前发束": "薄刘海", "发型外轮廓": "柔和大波浪", "头发长度": "及腰", "发饰": "木簪",
        })
        second = self.apply(first, "ds-27-hair-style", {"length": "过锁骨"})
        self.assertEqual(second["fields"][path]["value"]["刘海或额前发束"], "薄刘海")
        self.assertEqual(second["fields"][path]["value"]["发型外轮廓"], "柔和大波浪")
        self.assertEqual(second["fields"][path]["value"]["头发长度"], "过锁骨")
        third = self.apply(second, "ds-27-hair-style", {"length": "过锁骨"})
        self.assertEqual(third, second)
        provenance = json.loads(second["fields"][path]["source"].split(";", 1)[1])
        self.assertEqual(provenance["parameters"]["bangs"], "authored:author-design")
        self.assertEqual(provenance["parameters"]["silhouette"], "authored:author-design")
        for style in ("full", "compact", "legacy"):
            compiled = self.cli("compile", self.document("compiled", second), "--prompt-style", style, "--json")
            for term in ("过锁骨", "薄刘海", "柔和大波浪", "木簪"):
                self.assertIn(term, compiled["prompt"])
            for term in ("silhouette", "bundle_default", "author-design", "parameter_sources"):
                self.assertNotIn(term, compiled["prompt"])

    def test_other_controls_keep_unselected_authored_subfields(self):
        for identity, (parameter, value, _) in CONTROLS.items():
            method = load_methods()[identity]
            sibling = next(key for key in method["params"] if key != parameter)
            custom = "作者自定值，不在预设中"
            base = scene()
            path = method["target"].replace("{subject}", "a")
            base["fields"][path] = field({sibling: custom}, source="manual")
            updated = self.apply(base, identity, {parameter: value})
            self.assertEqual(updated["fields"][path]["value"][method["params"][sibling]["label"]], custom)

    def test_free_prose_is_not_destroyed_or_guessed(self):
        base = scene()
        path = "subjects.a.hair_style"
        base["fields"][path] = field("及肩卷发、帘式刘海、蓝色发夹", source="manual")
        before = deepcopy(base)
        failure = self.apply(base, "ds-27-hair-style", {"length": "及腰"}, status=2)
        self.assertEqual(failure["error"]["code"], "APPEARANCE_TEXT_REQUIRES_STRUCTURE")
        self.assertEqual(base, before)
        failure = self.apply(base, "ds-27-hair-style", bundle=True, status=2)
        self.assertEqual(failure["error"]["code"], "APPEARANCE_TEXT_REQUIRES_STRUCTURE")

    def test_exact_v09_method_text_migrates_without_redefaulting_siblings(self):
        identity = "ds-27-hair-style"
        base = scene()
        path = "subjects.a.hair_style"
        base["fields"][path] = field("发长：齐肩；额前：薄刘海；轮廓：柔和大波浪。长度、刘海和轮廓以这一组明确选项为准；不额外指定发色、挑染或光泽。", source="method:" + identity)
        updated = self.apply(base, identity, {"length": "及腰"})
        self.assertEqual(updated["fields"][path]["value"]["刘海或额前发束"], "薄刘海")
        self.assertEqual(updated["fields"][path]["value"]["发型外轮廓"], "柔和大波浪")
        self.assertIn("legacy_method", updated["fields"][path]["source"])

    def test_all_five_legacy_templates_migrate_exactly(self):
        for identity, (parameter, value, label) in CONTROLS.items():
            method = load_methods()[identity]
            old_values = {key:spec["choices"][-1] for key,spec in method["params"].items()}
            legacy_text = method["template"].format(**old_values)
            base = scene()
            path = method["target"].replace("{subject}", "a")
            base["fields"][path] = field(legacy_text, source="method:"+identity)
            updated = self.apply(base, identity, {parameter:value})
            expected = {method["params"][key]["label"]:old for key,old in old_values.items()}
            expected[label] = value
            self.assertEqual(updated["fields"][path]["value"], expected)
            base["fields"][path]["value"] += " 作者额外内容"
            self.assertEqual(self.apply(base, identity, {parameter:value}, status=2)["error"]["code"], "APPEARANCE_TEXT_REQUIRES_STRUCTURE")

    def test_sparse_check_contract_accepts_text_and_skips_unselected_tokens(self):
        identity = "ds-27-hair-style"
        record = load_methods()[identity]
        record["checks"] = "保持可见发束。"
        with patch("ds.methods._get", return_value=record):
            self.assertEqual(render_method(identity, {"length":"及腰"})["checks"], ["保持可见发束。"])
        record["checks"] = ["检查{length}。", "检查{bangs}。"]
        with patch("ds.methods._get", return_value=record):
            self.assertEqual(render_method(identity, {"length":"及腰"})["checks"], ["检查及腰。"])

    def test_locked_fields_and_invalid_values_still_fail(self):
        base = scene()
        base["fields"]["subjects.a.hair"]["locked"] = True
        self.assertEqual(self.apply(base, "ds-27-hair-style", {"length":"及腰"}, status=2)["error"]["code"], "locked_field")
        with self.assertRaises(MethodError):
            render_method("ds-27-hair-style", {"length": "不存在"})
        with self.assertRaises(MethodError):
            render_method("ds-27-hair-style", bundle="yes")

    def test_compose_and_series_bundle_opt_in(self):
        choices = [{"id":"ds-27-hair-style", "subject":"a", "bundle":True, "params":{"length":"及腰"}}]
        composed = self.cli("method", "compose", self.document("base", scene()), "--selections", self.document("selection", {"selections":choices}), "--json")
        self.assertIn("无刘海", json.dumps(composed, ensure_ascii=False))
        beats = {"beats":[{"id":"one", "purpose":"人物临窗阅读", "selections":choices}]}
        result = self.cli("series-plan", self.document("base", scene()), "--beats", self.document("beats", beats), "--json")
        self.assertIn("及腰", json.dumps(result, ensure_ascii=False))

    def test_noop_does_not_reserve_the_axis_in_compose(self):
        choices = [{"id":"ds-27-hair-style", "subject":"a"},
                   {"id":"ds-27-hair-style", "subject":"a", "params":{"length":"及腰"}}]
        result = self.cli("method", "compose", self.document("base", scene()), "--selections",
                          self.document("selection", {"selections":choices}), "--json")
        self.assertEqual(result["fields"]["subjects.a.hair_style"]["value"], {"头发长度":"及腰"})

    def test_subparameter_alias_conflict_is_atomic_and_extra_source_is_preserved(self):
        base = scene()
        path = "subjects.a.hair_style"
        base["fields"][path] = field({"length":"及腰", "头发长度":"齐肩"}, source="manual")
        result = self.apply(base, "ds-27-hair-style", {"bangs":"薄刘海"}, status=2)
        self.assertEqual(result["error"]["code"], "APPEARANCE_PARAMETER_ALIAS_CONFLICT")
        base["fields"][path] = field({"发饰":"木簪"}, source="manual")
        first = self.apply(base, "ds-27-hair-style", {"length":"及腰"})
        second = self.apply(first, "ds-27-hair-style", {"length":"过锁骨"})
        trace = json.loads(second["fields"][path]["source"].split(";", 1)[1])
        self.assertEqual(trace["retained_fields"], {"发饰":"authored:manual"})

    def test_real_cli_and_nonappearance_and_freckles_regressions(self):
        cp = subprocess.run([sys.executable,"-m","ds","method","render","ds-27-hair-style","--params","-","--json"], input='{"length":"及腰"}', cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertEqual(json.loads(cp.stdout)["parameters"], {"length":"及腰"})
        old = next(x for x in load_methods().values() if x["category"] == "01")
        normal = render_method(old["id"])
        self.assertEqual(normal["parameters"], {key:spec["default"] for key,spec in old["params"].items()})
        self.assertNotIn("parameter_mode", normal)
        freckles = render_method("atl-24-c3831e358467")
        self.assertEqual(freckles["parameters"]["pattern"], "无")
        self.assertIn("不新增", freckles["instruction"])
        self.assertNotIn("稀疏细小雀斑", freckles["instruction"])


if __name__ == "__main__":
    unittest.main()
