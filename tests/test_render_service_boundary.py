"""Render preparation is available without importing the CLI adapter."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.compiler import compile_scene
from ds.domain_errors import OperationError
from test_method_cli import run
from test_render_layout_preflight import scene, backend

ROOT = Path(__file__).resolve().parents[1]


class RenderServiceBoundaryTests(unittest.TestCase):
    def test_render_service_runs_in_process_without_cli(self):
        code = """
import importlib.abc, json, sys
class NoCLI(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "ds.cli":
            raise ImportError("domain attempted to import ds.cli")
sys.meta_path.insert(0, NoCLI())
from ds.compiler import compile_scene
from ds.render_service import prepare_render_prompt
s = json.load(open("examples/03-product.json", encoding="utf-8"))
out = prepare_render_prompt(compile_scene(s), "compact", None)
assert out["ok"] and out["prompt"]
assert out["prompt_style"] == "unified"
assert "ds.cli" not in sys.modules
"""
        proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_legacy_alias_is_canonical(self):
        from ds.cli import _prepare_render_prompt
        from ds.render_service import prepare_render_prompt
        self.assertIs(_prepare_render_prompt, prepare_render_prompt)

    def test_real_cli_and_domain_render_preparation_match_all_styles(self):
        from ds.render_service import prepare_render_prompt
        authored = scene()
        profile = backend(features={"geometry": "conditioned"})
        before = deepcopy((authored, profile))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "backend.json"
            path.write_text(json.dumps(profile), encoding="utf-8")
            expected = None
            for style in ("unified", "full", "compact", "legacy"):
                with self.subTest(style=style):
                    domain = prepare_render_prompt(compile_scene(authored), style, profile,
                                                   layout_policy={"geometry": "required"})
                    status, actual = run("compile", "-", "--prompt-style", style, "--backend", str(path),
                                         "--layout-control", "geometry=required", "--json",
                                         data=json.dumps(authored))
                    self.assertEqual((status, actual), (0, domain))
                    self.assertEqual(actual["prompt_style"], "unified")
                    if expected is None:
                        expected = actual
                    else:
                        self.assertEqual(actual, expected)
                    preflight = actual["render_preflight"]
                    self.assertEqual(preflight["status"], "declared_exact")
                    self.assertFalse(preflight["layout_preflight"]["backend_called"])
                    self.assertEqual(preflight["layout_preflight"]["actual_image"], "not_inspected")
                    self.assertTrue(preflight["layout_preflight"]["handoff"]["geometry"])
        self.assertEqual((authored, profile), before)

    def test_blocked_preflight_has_no_prompt_and_retains_exact_position(self):
        from ds.render_service import prepare_render_prompt
        authored = scene()
        compiled = compile_scene(authored)
        before = deepcopy(compiled)
        for profile, policy, expected_status in (
            (backend(w=1536, h=1024), None, "declared_unavailable"),
            (backend(features={"geometry": "prompt_only"}), {"geometry": "required"}, "layout_blocked"),
        ):
            with self.subTest(status=expected_status):
                with self.assertRaises(OperationError) as caught:
                    prepare_render_prompt(compiled, "compact", profile, beat_index=4, layout_policy=policy)
                self.assertEqual(caught.exception.status, 2)
                self.assertEqual(caught.exception.data["error"]["beat_index"], 4)
                self.assertEqual(caught.exception.data["error"]["code"], "render_preflight_blocked")
                self.assertEqual(caught.exception.data["preflight"]["status"], expected_status)
                self.assertNotIn("prompt", caught.exception.data)
                self.assertEqual(compiled, before)
                with tempfile.TemporaryDirectory() as folder:
                    path = Path(folder) / "backend.json"
                    path.write_text(json.dumps(profile), encoding="utf-8")
                    flags = ("--layout-control", "geometry=required") if policy else ()
                    status, actual = run("compile", "-", "--prompt-style", "compact", "--backend", str(path),
                                         *flags, "--json", data=json.dumps(authored))
                expected = deepcopy(caught.exception.data)
                expected["error"].pop("beat_index")
                self.assertEqual((status, actual), (2, expected))

    def test_failed_compile_passes_through_without_rendering_or_preflight(self):
        from ds.render_service import prepare_render_prompt
        authored = scene()
        del authored["fields"]["scene"]
        failed = compile_scene(authored)
        self.assertFalse(failed["ok"])
        before = deepcopy(failed)
        self.assertIs(prepare_render_prompt(failed, "compact", {"invalid": True}), failed)
        self.assertEqual(failed, before)
