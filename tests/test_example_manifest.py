"""Every example has its own executable or documented role; no blind SceneSpec loop."""
from copy import deepcopy
from itertools import product
import json
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from tools.example_contract import load_manifest, validate_manifest, execute_workflow

ROOT = Path(__file__).resolve().parents[1]


class ExampleManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = load_manifest(ROOT)

    def test_inventory_roles_and_workflows_are_complete(self):
        self.assertEqual(validate_manifest(ROOT, self.manifest), [])
        entries = self.manifest["entries"]
        self.assertEqual(len(entries), len(list(p for p in (ROOT / "examples").rglob("*") if p.is_file() and "__pycache__" not in p.parts)))
        self.assertTrue(all(entry["expected"] and entry["workflow"] for entry in entries))
        self.assertTrue(any(entry["kind"] == "scene-base" for entry in entries))
        self.assertTrue(any(entry["kind"] == "brief" for entry in entries))

    def test_missing_entry_and_misclassified_beats_are_rejected(self):
        draft = json.loads(json.dumps(self.manifest))
        draft["entries"] = draft["entries"][1:]
        self.assertTrue(validate_manifest(ROOT, draft))
        draft = json.loads(json.dumps(self.manifest))
        beats = next(item for item in draft["entries"] if item["kind"] == "series-beats")
        beats["kind"] = "scene-complete"
        self.assertTrue(validate_manifest(ROOT, draft))

    def test_declared_complete_scene_cannot_skip_its_delivery_gate(self):
        draft = json.loads(json.dumps(self.manifest))
        draft["workflows"]["scene-complete"]["steps"] = draft["workflows"]["scene-complete"]["steps"][:1]
        self.assertTrue(any("lacks strict and delivery" in error for error in validate_manifest(ROOT, draft)))

    def test_all_declared_workflows_use_real_cli(self):
        self.assertEqual(validate_manifest(ROOT, self.manifest), [])
        for name, workflow in self.manifest["workflows"].items():
            examples = ([entry["path"] for entry in self.manifest["entries"] if entry["workflow"] == name]
                        if workflow.get("for_each_entry") else [""])
            for example in examples:
                with self.subTest(workflow=name, example=example), tempfile.TemporaryDirectory() as directory:
                    errors = execute_workflow(ROOT, workflow, Path(directory), example=example)
                    self.assertEqual(errors, [])

    def _fixture(self, name):
        return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))

    def _run_with_mock(self, name, output, *, reject_validation=None):
        calls = []

        def fake_run(args, **kwargs):
            command = args[3]
            if command == "validate":
                candidate = json.loads(kwargs["input"]) if kwargs.get("input") else None
                calls.append(candidate)
                reject = reject_validation is not None and len(calls) == reject_validation
                return subprocess.CompletedProcess(args, 2 if reject else 0,
                                                   json.dumps({"ok": not reject}), "")
            return subprocess.CompletedProcess(args, 0, json.dumps(output), "")

        with tempfile.TemporaryDirectory() as directory, patch("tools.example_contract.subprocess.run", side_effect=fake_run):
            errors = execute_workflow(ROOT, self.manifest["workflows"][name], Path(directory))
        return errors, calls

    def _variants(self):
        base = self._fixture("01-portrait.json")
        options = self._fixture("04-series-options.json")
        candidates = []
        for values in product(*options.values()):
            if all(base["fields"][path]["value"] == value for path, value in zip(options, values)):
                continue
            candidate = deepcopy(base)
            for path, value in zip(options, values):
                candidate["fields"][path]["value"] = value
            candidates.append(candidate)
        return candidates[:4]

    def test_successful_but_unchanged_revise_and_merge_are_rejected(self):
        base = self._fixture("01-portrait.json")
        for command in ("revise", "merge"):
            with self.subTest(command=command):
                errors, _ = self._run_with_mock(command, base)
                self.assertTrue(errors, "unchanged source must not satisfy a promised edit")

    def test_repeated_or_nonselected_variant_tuple_is_rejected(self):
        candidates = self._variants()
        errors, _ = self._run_with_mock("variants", [candidates[0]] * 4)
        self.assertTrue(errors, "four copies are not four different variants")
        wrong = deepcopy(candidates)
        wrong[2]["fields"]["camera.angle"]["value"] = "未授权的另一机位"
        errors, _ = self._run_with_mock("variants", wrong)
        self.assertTrue(errors, "every candidate must use the explicitly supplied choices")
        wrong = deepcopy(candidates)
        wrong[2]["goal"] = "未授权的另一画面主题"
        errors, _ = self._run_with_mock("variants", wrong)
        self.assertTrue(errors, "this example only varies the requested field values")

    def test_each_variant_must_pass_real_strict_validation(self):
        candidates = self._variants()
        errors, calls = self._run_with_mock("variants", candidates)
        self.assertEqual(errors, [])
        self.assertEqual(calls, candidates)
        errors, calls = self._run_with_mock("variants", candidates, reject_validation=3)
        self.assertTrue(errors, "the third candidate was rejected by strict validation")
        self.assertEqual(calls[:3], candidates[:3])

    def test_series_counts_and_audit_do_not_excuse_unapplied_beats(self):
        base = self._fixture("01-portrait.json")
        base["goal"] = self._fixture("10-coherent-portrait-brief.json")["goal"]
        beats = self._fixture("11-coherent-portrait-beats.json")["beats"]
        fake_series = {
            "scenes": [deepcopy(base) for _ in beats],
            "shots": [{"id": beat["id"], "purpose": beat["purpose"], "prompt": "未修改的规格"}
                      for beat in beats],
        }

        def fake_run(args, **kwargs):
            output = {"draft": base, "series-plan": fake_series}.get(args[3], {"ok": True})
            return subprocess.CompletedProcess(args, 0, json.dumps(output), "")

        with tempfile.TemporaryDirectory() as directory, patch("tools.example_contract.subprocess.run", side_effect=fake_run):
            errors = execute_workflow(ROOT, self.manifest["workflows"]["coherent-series"], Path(directory))
        self.assertTrue(errors, "a successful audit cannot substitute for applying the beat changes")

    def test_preview_and_valid_scene_do_not_excuse_unapplied_composition_plan(self):
        base = self._fixture("16-layered-composition-scene.json")

        def fake_run(args, **kwargs):
            if args[3] == "composition-plan":
                output = {"required_moves": ["tpl-stair-person"]} if args[4] == "preview" else base
            else:
                output = {"ok": True, "coordination_status": "ready", "prompt": "未修改的规格"}
            return subprocess.CompletedProcess(args, 0, json.dumps(output), "")

        with tempfile.TemporaryDirectory() as directory, patch("tools.example_contract.subprocess.run", side_effect=fake_run):
            errors = execute_workflow(ROOT, self.manifest["workflows"]["layered-plan"], Path(directory))
        self.assertTrue(errors, "an unchanged valid source is not an applied composition plan")
