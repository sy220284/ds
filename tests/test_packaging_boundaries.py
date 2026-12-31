"""B3 module identity, dependency direction and real CLI behavior."""
import ast
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = json.loads((ROOT / "tests/packaging_alias_contract.json").read_text(encoding="utf-8"))

CORE = ("scene_contract", "json_values", "literal_text", "scene_types", "domain_errors")
VALIDATION = ("scene_schema", "scene_validation")
RENDER = ("scene_render", "compact_prompt", "handoff_receipt", "render_service")


class PackagingBoundaries(unittest.TestCase):
    def assert_alias_cluster(self, package, modules):
        for name in modules:
            with self.subTest(module=name):
                previous = importlib.import_module(f"ds.{name}")
                canonical = importlib.import_module(f"ds.{package}.{name}")
                expected = CONTRACT[name]
                for symbol in expected["names"]:
                    self.assertIs(getattr(previous, symbol), getattr(canonical, symbol), (name, symbol))
                namespace = {}
                exec(f"from ds.{name} import *", namespace)
                self.assertEqual([key for key in namespace if key != "__builtins__"], expected["public"])
                if expected["has_all"]:
                    self.assertEqual(previous.__all__, canonical.__all__)

    def test_core_facades_preserve_exact_objects_and_star_imports(self):
        self.assert_alias_cluster("core", CORE)

    def test_core_canonical_and_legacy_imports_do_not_load_domains(self):
        snippet = (
            "import sys; import ds.core.scene_contract, ds.core.json_values, ds.core.literal_text, "
            "ds.core.scene_types, ds.core.domain_errors; "
            "import ds.scene_contract, ds.json_values, ds.literal_text, ds.scene_types, ds.domain_errors; "
            "print(sorted(n for n in sys.modules if n == 'ds' or n.startswith('ds.')))"
        )
        result = subprocess.run([sys.executable, "-c", snippet], cwd=ROOT,
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = {"ds", "ds.core"} | {f"ds.{name}" for name in CORE} | {f"ds.core.{name}" for name in CORE}
        self.assertEqual(set(ast.literal_eval(result.stdout)), expected)

    def test_facades_use_current_canonical_module_after_import_cache_restoration(self):
        # Restoring sys.modules is common in isolated CLI test/plugin loads;
        # package attributes may still point to the prior module instance.
        snippet="""
import importlib, json, sys
from unittest.mock import patch
parent, legacy_name, canonical_name, names = sys.argv[1:]
importlib.import_module(parent)
with patch.dict(sys.modules, {}):
    importlib.import_module(canonical_name)
assert canonical_name not in sys.modules
legacy=importlib.import_module(legacy_name)
current=importlib.import_module(canonical_name)
for symbol in json.loads(names):
    assert getattr(legacy, symbol) is getattr(current, symbol), symbol
"""
        for package, modules in (("core", CORE), ("validation", VALIDATION), ("render", RENDER)):
            for name in modules:
                with self.subTest(module=name):
                    r=subprocess.run([sys.executable,"-c",snippet, f"ds.{package}", f"ds.{name}",
                                      f"ds.{package}.{name}", json.dumps(CONTRACT[name]["names"])],
                                     cwd=ROOT,capture_output=True,text=True)
                    self.assertEqual(r.returncode,0,r.stderr)

    def test_schema_validator_renderer_and_handoff_keep_alias_identity(self):
        self.assert_alias_cluster("validation", VALIDATION)
        self.assert_alias_cluster("render", RENDER)

    def test_canonical_services_execute_without_compiler_or_cli_facade(self):
        snippet = """
import importlib.abc, json, sys
class NoFacade(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in ("ds.compiler", "ds.cli", "ds.cli_workflows") or fullname.startswith("ds.cli."):
            raise ImportError(fullname)
sys.meta_path.insert(0, NoFacade())
from ds.validation.scene_schema import scene_schema
from ds.validation.scene_validation import validate_scene
from ds.render.scene_render import _sections, _prompt_blocks
from ds.render.render_service import prepare_render_prompt
from ds.render.handoff_receipt import handoff_receipt
s = json.load(open("examples/00-portrait-single.json", encoding="utf-8"))
v = validate_scene(s, delivery=True)
assert v["ok"] and scene_schema()["schema_version"] == 1
sections, model = _sections(s)
assert sections and _prompt_blocks(sections, model, s["fields"], scene_spec=s)
assert prepare_render_prompt({"ok":False}, "compact", None) == {"ok":False}
assert "ds.compiler" not in sys.modules and "ds.cli" not in sys.modules
"""
        result = subprocess.run([sys.executable, "-c", snippet], cwd=ROOT,
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_cli_package_retains_entry_and_domain_operation_aliases(self):
        from ds import cli, method_application, domain_errors, render_service, series_planning
        previous = importlib.import_module("ds.cli_workflows")
        canonical = importlib.import_module("ds.cli.workflows")
        self.assertTrue(Path(cli.__file__).as_posix().endswith("/ds/cli/__init__.py"))
        self.assertTrue(callable(cli.main))
        self.assertIs(cli._apply_method, method_application.apply_method)
        self.assertIs(cli._compose_methods, method_application.compose_methods)
        self.assertIs(cli._CommandError, domain_errors.OperationError)
        self.assertIs(cli._prepare_render_prompt, render_service.prepare_render_prompt)
        self.assertIs(cli._series_plan, series_planning.plan_series)
        for name in CONTRACT["cli_workflows"]["names"]:
            self.assertIs(getattr(previous, name), getattr(canonical, name), name)
        namespace = {}
        exec("from ds.cli_workflows import *", namespace)
        self.assertEqual([key for key in namespace if key != "__builtins__"], CONTRACT["cli_workflows"]["public"])

    def test_cli_help_error_and_version_byte_parity(self):
        fixture = json.loads((ROOT / "tests/packaging_cli_golden.json").read_text(encoding="utf-8"))
        env = os.environ.copy()
        env.pop("DS_CATALOG", None)
        env.update(PYTHONUTF8="1", PYTHONHASHSEED="0")
        for label, case in fixture["cases"].items():
            with self.subTest(case=label):
                raw = case["input"]
                result = subprocess.run([sys.executable, "-m", "ds", *case["args"]],
                                        cwd=ROOT, env=env, capture_output=True,
                                        input=raw.encode() if raw is not None else None,
                                        check=False)
                self.assertEqual(result.returncode, case["status"], result.stderr)
                self.assertEqual(hashlib.sha256(result.stdout).hexdigest(), case["stdout"])
                self.assertEqual(hashlib.sha256(result.stderr).hexdigest(), case["stderr"])


if __name__ == "__main__":
    unittest.main()
