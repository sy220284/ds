"""Offline A/B export is deterministic, single-leaf and honest about image QA."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from test_compiler import add_subject, field, make_scene

if importlib.util.find_spec("ds.compare"):
    from ds.compare import build_comparison, verify_comparison
else:
    build_comparison = verify_comparison = None


def scene():
    value = make_scene("portrait")
    add_subject(value, "a")
    value["goal"] = "合成人物在虚构工作室看木盒"
    value["fields"]["subjects.a.appearance"] = field("虚构成年人物；圆脸", locked=True)
    return value


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(build_comparison, "offline comparison helper is missing")

    def test_repeatable_single_factor_exports_complete_prompts_and_no_image_claim(self):
        original = scene()
        before = deepcopy(original)
        bundle = build_comparison(original, "camera.angle", "轻微俯拍")
        self.assertEqual(bundle, build_comparison(original, "camera.angle", "轻微俯拍"))
        self.assertEqual(original, before)
        self.assertTrue(verify_comparison(bundle)["ok"])
        self.assertEqual(bundle["budget"]["actual_generated_images"], 0)
        self.assertEqual(bundle["assessment"]["generator_compliance"], "not_tested")
        self.assertEqual(bundle["assessment"]["actual_image_quality"], "not_inspected")
        self.assertEqual(bundle["variants"]["a"]["scene"]["goal"], bundle["variants"]["b"]["scene"]["goal"])
        self.assertIn("轻微俯拍", bundle["variants"]["b"]["prompt"])
        self.assertEqual(bundle["variants"]["a"]["scene"]["fields"]["subjects.a.appearance"],
                         bundle["variants"]["b"]["scene"]["fields"]["subjects.a.appearance"])

    def test_nested_one_leaf_light_changes_preserve_every_other_light_parameter(self):
        bundle = build_comparison(scene(), "light", "硬光", pointer="/quality")
        first = bundle["variants"]["a"]["scene"]["fields"]["light"]["value"]
        second = bundle["variants"]["b"]["scene"]["fields"]["light"]["value"]
        self.assertEqual(second, {**first,"quality":"硬光"})
        self.assertTrue(verify_comparison(bundle)["ok"])

    def test_reject_identity_scene_locks_noop_and_compound_changes(self):
        original = scene()
        original["fields"]["style"]["locked"] = True
        for path, value, pointer in (
            ("subjects.a.appearance", "另一个人", ""), ("scene", "另一个地点", ""),
            ("style", "厚涂", ""), ("camera.angle", "与主体视线齐平", ""),
            ("light", {"direction":"窗右","quality":"硬光"}, ""),
            ("light", "硬光", "/missing"),
        ):
            with self.subTest(path=path, value=value):
                with self.assertRaises(ValueError):
                    build_comparison(original, path, value, pointer=pointer)

    def test_tampering_with_prompt_identity_budget_or_unrecorded_values_fails(self):
        clean = build_comparison(scene(), "camera.angle", "轻微俯拍")
        for mutation in ("prompt", "identity", "extra", "budget", "assessment"):
            bundle = deepcopy(clean)
            if mutation == "prompt":
                bundle["variants"]["b"]["prompt"] += "多加一个人"
            elif mutation == "identity":
                bundle["variants"]["b"]["scene"]["fields"]["subjects.a.appearance"]["value"] = "换人"
            elif mutation == "extra":
                bundle["variants"]["b"]["scene"]["fields"]["palette"] = field("黑白")
            elif mutation == "budget":
                bundle["budget"]["actual_generated_images"] = 2
            else:
                bundle["assessment"]["generator_compliance"] = "passed"
            with self.subTest(mutation=mutation):
                self.assertFalse(verify_comparison(bundle)["ok"])

    def test_cli_exports_verifies_and_returns_nonzero_for_tampered_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)/"base.json"
            out = Path(directory)/"ab.json"
            base.write_text(json.dumps(scene()), encoding="utf-8")
            run = subprocess.run([sys.executable,"-m","ds.compare","create",str(base),
                                  "--field","camera.angle","--value",'"轻微俯拍"',"--json"],
                                 text=True,capture_output=True)
            self.assertEqual(run.returncode,0,run.stderr)
            bundle=json.loads(run.stdout)
            out.write_text(json.dumps(bundle),encoding="utf-8")
            check = subprocess.run([sys.executable,"-m","ds.compare","verify",str(out),"--json"],text=True,capture_output=True)
            self.assertEqual(check.returncode,0,check.stderr)
            bundle["variants"]["b"]["prompt"]="wrong"
            out.write_text(json.dumps(bundle),encoding="utf-8")
            check = subprocess.run([sys.executable,"-m","ds.compare","verify",str(out),"--json"],text=True,capture_output=True)
            self.assertEqual(check.returncode,2)
            self.assertFalse(json.loads(check.stdout)["ok"])

class CompareBoundaries(unittest.TestCase):
    def test_invalid_inputs_and_invalid_candidate_are_reported(self):
        for bundle in (None, [], {}, {"kind":"ds-offline-one-factor","schema_version":1,"factor":[]},
                       {"kind":"ds-offline-one-factor","schema_version":1,"factor":{},"variants":None}):
            with self.subTest(bundle=bundle):
                self.assertFalse(verify_comparison(bundle)["ok"])
        for pointer in ("quality", "/~2", "/missing/leaf"):
            with self.subTest(pointer=pointer):
                with self.assertRaises(ValueError):
                    build_comparison(scene(), "light", "硬光", pointer=pointer)
        with self.assertRaises(ValueError):
            build_comparison(scene(), "camera.lens_mm", -1)
        with self.assertRaises(ValueError):
            build_comparison(scene(), "camera.lens_mm", float("nan"))

    def test_comparison_is_detached_and_single_list_leaf_supported(self):
        base=scene()
        bundle=build_comparison(base,"palette","暖橙",pointer="/0")
        self.assertEqual(bundle["variants"]["b"]["scene"]["fields"]["palette"]["value"],["暖橙","冷灰"])
        self.assertTrue(verify_comparison(bundle)["ok"])
        bundle["variants"]["b"]["scene"]["fields"]["subjects.a.appearance"]["value"]="换人"
        self.assertNotEqual(bundle["variants"]["b"]["scene"]["fields"]["subjects.a.appearance"],
                            bundle["variants"]["a"]["scene"]["fields"]["subjects.a.appearance"])
        self.assertEqual(base["fields"]["subjects.a.appearance"]["value"],"虚构成年人物；圆脸")
