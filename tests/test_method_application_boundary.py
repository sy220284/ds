"""Canonical method application is a domain service, not a CLI dependency."""
from __future__ import annotations

import ast
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.methods import render_method
from test_adaptive_parameters import cli, fixture

ROOT = Path(__file__).resolve().parents[1]
GRID = "atl-04-82cdb3b49e65"
MACRO = "atl-01-39129af7e1ef"


class MethodApplicationBoundaryTests(unittest.TestCase):
    def test_adaptive_services_execute_without_importing_cli(self):
        # Lazy imports made a plain import smoke test pass before the extraction.
        # Exercise each entry point in a clean process with the CLI unavailable.
        script = """
import importlib.abc
import json
import sys

class NoCLI(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "ds.cli":
            raise ImportError("domain attempted to import ds.cli")

sys.meta_path.insert(0, NoCLI())
from ds.adaptive_parameters import recommend_parameters
from ds.adaptive_recommendations import recommend_methods, recommend_scheme

portrait = json.load(open("examples/00-portrait-single.json", encoding="utf-8"))
product = json.load(open("examples/03-product.json", encoding="utf-8"))
mode = sys.argv[1]
if mode == "parameter":
    report = recommend_parameters("ds-27-hair-style", {"length": "齐肩"},
                                  scene=portrait, subject="a")
    assert report["status"] == "ready", report["reasons"]
    assert report["recommended"]["parameters"] == {"length": "齐肩"}
elif mode == "dimension":
    report = recommend_methods(portrait, dimension="等效焦距")
    assert report["status"] == "matches"
    assert report["preferred"] is not None
elif mode == "scheme":
    report = recommend_scheme(product, {"selections": [
        {"id": "atl-01-39129af7e1ef"}, {"id": "atl-04-82cdb3b49e65"}]})
    assert report["status"] == "ready", report["reasons"]
    assert len(report["recommended"]["selection"]["selections"]) == 2
assert "ds.cli" not in sys.modules
"""
        for mode in ("parameter", "dimension", "scheme"):
            with self.subTest(mode=mode):
                proc = subprocess.run([sys.executable, "-c", script, mode],
                                      cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_adaptive_modules_have_no_explicit_cli_imports(self):
        # Check nested imports as well as eager ones. A1's broader dependency
        # graph covers the package; these two modules must have zero such edges.
        offenders = []
        for path in sorted((ROOT / "ds").glob("adaptive*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    bad = any(a.name == "ds.cli" or a.name.startswith("ds.cli.")
                              for a in node.names)
                elif isinstance(node, ast.ImportFrom):
                    bad = ((node.level == 1 and node.module == "cli")
                           or (node.level == 0 and node.module == "ds.cli")
                           or (node.module in (None, "ds") and
                               any(a.name == "cli" for a in node.names)))
                else:
                    continue
                if bad:
                    offenders.append(f"{path.name}:{node.lineno}")
        self.assertEqual(offenders, [])

    def test_legacy_cli_aliases_are_the_same_domain_objects(self):
        from ds import cli as legacy
        from ds.domain_errors import OperationError
        from ds.dimensions import resolve_method_dimension
        from ds.method_application import (apply_method, compose_methods,
                                           with_framing_text, _apply_gaze_method)
        from ds.scene_validation import checked_scene

        for old, new in (
            (legacy._CommandError, OperationError),
            (legacy._apply_method, apply_method),
            (legacy._compose_methods, compose_methods),
            (legacy._with_framing_text, with_framing_text),
            (legacy._apply_gaze_method, _apply_gaze_method),
            (legacy._checked_scene, checked_scene),
            (legacy._resolve_method_dimension, resolve_method_dimension),
        ):
            self.assertIs(old, new)
        error = OperationError("sample", "message", status=3, path="composition")
        self.assertEqual(str(error), "message")
        self.assertEqual(error.status, 3)
        self.assertEqual(error.data, {
            "ok": False, "error": {"code": "sample", "message": "message", "path": "composition"}})
        error.data["error"]["beat_index"] = 2
        self.assertEqual(error.data["error"]["beat_index"], 2)

    def test_apply_and_compose_match_cli_and_do_not_mutate_input(self):
        from ds.method_application import apply_method, compose_methods

        scene = fixture("03-product.json")
        before = deepcopy(scene)
        applied = apply_method(scene, render_method(GRID), subject=None, append=False)
        self.assertEqual(cli("method", "apply", "-", GRID, data=scene), (0, applied))
        self.assertEqual(applied["fields"]["composition"]["source"], f"method:{GRID}")

        selection = {"selections": [{"id": MACRO}, {"id": GRID}]}
        composed = compose_methods(scene, selection, render_method)
        with tempfile.TemporaryDirectory() as directory:
            choices = Path(directory) / "selections.json"
            choices.write_text(json.dumps(selection), encoding="utf-8")
            self.assertEqual(cli("method", "compose", "-", "--selections", choices,
                                 data=scene), (0, composed))
        self.assertEqual(scene, before)

    def test_application_lock_and_overlap_keep_error_payload_and_atomicity(self):
        from ds.domain_errors import OperationError
        from ds.method_application import apply_method, compose_methods

        scene = fixture("03-product.json")
        scene["fields"]["composition"]["locked"] = True
        before = deepcopy(scene)
        with self.assertRaises(OperationError) as caught:
            apply_method(scene, render_method(GRID), subject=None, append=False)
        self.assertEqual(caught.exception.status, 2)
        self.assertEqual(caught.exception.data, {
            "ok": False, "error": {
                "code": "locked_field", "message": "rule cannot change locked field composition",
                "path": "composition"}})
        self.assertEqual(cli("method", "apply", "-", GRID, data=scene),
                         (2, caught.exception.data))
        self.assertEqual(scene, before)

        scene["fields"]["composition"].pop("locked")
        before = deepcopy(scene)
        selection = {"selections": [{"id": GRID}, {"id": GRID}]}
        with self.assertRaises(OperationError) as caught:
            compose_methods(scene, selection, render_method)
        expected = {
            "ok": False, "error": {
                "code": "method_compose_overlap",
                "message": "more than one choice writes the same field",
                "paths": ["composition"], "selection_index": 2}}
        self.assertEqual(caught.exception.data, expected)
        with tempfile.TemporaryDirectory() as directory:
            choices = Path(directory) / "selections.json"
            choices.write_text(json.dumps(selection), encoding="utf-8")
            self.assertEqual(cli("method", "compose", "-", "--selections", choices,
                                 data=scene), (2, expected))
        self.assertEqual(scene, before)

    def test_checked_scene_preserves_diagnostics_and_only_defers_angle_errors(self):
        from ds.compiler import validate_scene
        from ds.domain_errors import OperationError
        from ds.scene_validation import checked_scene

        scene = fixture("00-portrait-single.json")
        scene["fields"]["camera.angle"] = {"value": "垂直俯拍", "status": "specified"}
        scene["fields"]["camera.orientation"] = {"value": {"pitch_deg": -5}, "status": "specified"}
        before = deepcopy(scene)
        validation = validate_scene(scene, strict=False)
        with self.assertRaises(OperationError) as caught:
            checked_scene(scene, "series-plan", candidate_index=3)
        self.assertEqual(caught.exception.data, {
            "ok": False, "error": {
                "code": "invalid_scene_output", "message": "series-plan candidate 3 would return an invalid scene",
                "candidate_index": 3}, "issues": validation["issues"], "coverage": validation["coverage"]})
        self.assertIs(checked_scene(scene, "series-plan", defer_angle_intent=True), scene)
        self.assertEqual(scene, before)
        scene["fields"]["aspect_ratio"]["value"] = "invalid"
        with self.assertRaises(OperationError):
            checked_scene(scene, "series-plan", defer_angle_intent=True)

    def test_dimension_resolution_keeps_cli_suggestions(self):
        from ds.dimensions import resolve_method_dimension
        from ds.domain_errors import OperationError

        self.assertEqual(resolve_method_dimension(" 镜头 ", set()), "camera.equivalent_focal_mm")
        with self.assertRaises(OperationError) as caught:
            resolve_method_dimension("视角", set())
        self.assertEqual(caught.exception.data["error"]["suggestions"], [
            {"dimension": "camera.angle", "label": "机位"},
            {"dimension": "camera.lens_mm", "label": "焦距"}])
        self.assertEqual(cli("method", "list", "--dimension", "视角"), (2, caught.exception.data))
