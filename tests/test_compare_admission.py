"""The independent comparison CLI uses the same delivery and ingress contract."""
import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path

from ds.compare import build_comparison, verify_comparison
from ds.flow_contract import attach_intent_review
from test_compare import scene
from test_coherent_frame import rooftop

ROOT = Path(__file__).resolve().parents[1]


def run(module, *args, text=None):
    p = subprocess.run([sys.executable, "-m", module, *args], cwd=ROOT,
                       input=text, text=True, capture_output=True)
    return p.returncode, json.loads(p.stdout)


def create(source, *args):
    return run("ds.compare", "create", "-", "--field", "camera.angle",
               "--value", '"轻微俯拍"', *args, text=source)


class CompareAdmissionTests(unittest.TestCase):
    def test_pending_and_stale_acceptance_cannot_export_or_verify_legacy(self):
        old = json.loads((ROOT / "tests/fixtures/compare/legacy-v1.json").read_text())
        pending = attach_intent_review(old["variants"]["a"]["scene"], [{"message": "确认原文"}])
        for state in ("pending", "stale"):
            s = deepcopy(pending)
            if state == "stale":
                s["provenance"]["intent_review"]["state"] = "accepted"
                s["goal"] += " 已修改"
            rc, err = create(json.dumps(s))
            self.assertEqual(rc, 2)
            self.assertIn("INTENT_CONFIRMATION_REQUIRED", str(err))
            self.assertIn("confirm-intent", str(err))
            self.assertNotIn("variants", err)
            with self.assertRaisesRegex(ValueError, "INTENT_CONFIRMATION_REQUIRED"):
                build_comparison(s, "camera.angle", "轻微俯拍")
            stale = deepcopy(old)
            stale["variants"]["a"]["scene"] = s
            out = verify_comparison(stale)
            self.assertFalse(out["ok"])
            self.assertIn("INTENT_CONFIRMATION_REQUIRED", str(out))

    def test_b_only_delivery_failure_withholds_both_prompts(self):
        from ds.compiler import compile_scene
        s = scene()
        b = deepcopy(s)
        b["fields"]["camera.angle"]["value"] = 12
        self.assertTrue(compile_scene(s, delivery=True)["ok"])
        self.assertTrue(compile_scene(b)["ok"])
        self.assertFalse(compile_scene(b, delivery=True)["ok"])
        rc, err = run("ds.compare", "create", "-", "--field", "camera.angle", "--value", "12",
                      text=json.dumps(s))
        self.assertEqual(rc, 2)
        self.assertIn("B 规格未通过", str(err))
        self.assertIn("DELIVERY_NONVISUAL_VALUE", str(err))
        self.assertNotIn("variants", err)

    def test_actual_confirmation_produces_exportable_scene(self):
        s = attach_intent_review(scene(), [{"message": "确认"}])
        rc, accepted = run("ds", "confirm-intent", "-", "--accept-prose", "--json", text=json.dumps(s))
        self.assertEqual(rc, 0)
        rc, b = create(json.dumps(accepted))
        self.assertEqual(rc, 0)
        self.assertTrue(verify_comparison(b)["ok"])
        self.assertTrue(b["policy"]["delivery"])
        self.assertEqual(b["variants"]["a"]["scene"], accepted)

    def test_both_variants_match_actual_handoff_for_each_style(self):
        for style in ("legacy", "full", "compact"):
            rc, b = create(json.dumps(scene()), "--prompt-style", style)
            self.assertEqual(rc, 0, b)
            self.assertEqual(b["policy"], {"delivery": True, "require_coordination": False, "prompt_style": "unified"})
            self.assertEqual(b["schema_version"], 3)
            for v in b["variants"].values():
                rc, h = run("ds", "compile", "-", "--handoff", "--delivery", "--json",
                            "--prompt-style", style, text=json.dumps(v["scene"]))
                self.assertEqual(rc, 0, h)
                for field in ("prompt", "prompt_style", "source_scene_sha256", "source_hash_basis", "issues", "coordination_status"):
                    self.assertEqual(v[field], h[field], field)
            self.assertTrue(verify_comparison(b)["ok"])
            for field in ("prompt_style", "source_scene_sha256"):
                tampered = deepcopy(b)
                tampered["variants"]["b"][field] = "wrong"
                self.assertFalse(verify_comparison(tampered)["ok"])
            tampered = deepcopy(b)
            tampered["policy"]["delivery"] = False
            self.assertFalse(verify_comparison(tampered)["ok"])

    def test_required_coordination_applies_to_both_and_is_replayed(self):
        s = rooftop()
        rc, b = create(json.dumps(s))
        self.assertEqual(rc, 0, b)
        self.assertEqual(b["variants"]["a"]["coordination_status"], "needs_review")
        rc, err = create(json.dumps(s), "--require-coordination")
        self.assertEqual(rc, 2)
        self.assertIn("COORDINATION_REVIEW_REQUIRED", str(err))
        self.assertNotIn("variants", err)
        b["policy"]["require_coordination"] = True
        self.assertFalse(verify_comparison(b)["ok"])

    def test_legacy_v1_original_fixture_retains_exact_prompt_verification(self):
        path = ROOT / "tests/fixtures/compare/legacy-v1.json"
        old = json.loads(path.read_text())
        self.assertEqual(old["schema_version"], 1)
        rc, ok = run("ds.compare", "verify", str(path))
        self.assertEqual(rc, 0, ok)
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["schema_version"], 1)
        self.assertTrue(ok["policy"]["delivery"])
        old["variants"]["a"]["prompt"] += "tamper"
        self.assertFalse(verify_comparison(old)["ok"])

    def test_ingress_rejects_duplicates_nonfinite_and_surrogates_for_file_stdin_and_value(self):
        import tempfile
        raw = json.dumps(scene(), ensure_ascii=False)
        cases = (
            raw.replace('"goal":', '"goal":"duplicate","goal":', 1),
            raw.replace('"camera.angle":', '"camera.angle":null,"camera.angle":', 1),
            raw.replace('"goal":', '"other":1e999,"goal":', 1),
            raw.replace('"goal":', '"other":NaN,"goal":', 1),
            raw.replace('"goal":', '"other":"\\ud800","goal":', 1),
        )
        for bad in cases:
            with self.subTest(bad=bad[:100]), tempfile.TemporaryDirectory() as d:
                path = Path(d) / "scene.json"
                path.write_text(bad)
                main_code, main_err = run("ds", "validate", str(path), "--json")
                file_code, file_err = run("ds.compare", "create", str(path), "--field", "camera.angle",
                                          "--value", '"轻微俯拍"')
                std_code, std_err = create(bad)
                self.assertEqual((main_code, file_code, std_code), (2, 2, 2))
                self.assertEqual(main_err["error"]["code"], "invalid_json")
                for err in (file_err, std_err):
                    self.assertEqual(err["issues"][0]["code"], "invalid_json")
        for bad in ('{"value":"a","value":"b"}', "1e999", "NaN", '"\\ud800"'):
            rc, error = run("ds.compare", "create", "-", "--field", "camera.angle", "--value", bad, text=raw)
            self.assertEqual(rc, 2)
            self.assertEqual(error["issues"][0]["code"], "invalid_json")

    def test_verify_rejects_duplicate_nested_keys_and_bom_is_supported(self):
        import tempfile
        rc, b = create("\ufeff" + json.dumps(scene()))
        self.assertEqual(rc, 0, b)
        raw = json.dumps(b, ensure_ascii=False)
        bad = raw.replace('"goal":', '"goal":"duplicate","goal":', 1)
        rc, err = run("ds.compare", "verify", "-", text=bad)
        self.assertEqual(rc, 2)
        self.assertEqual(err["issues"][0]["code"], "invalid_json")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bundle.json"
            path.write_text("\ufeff" + bad)
            rc, err = run("ds.compare", "verify", str(path))
            self.assertEqual(rc, 2)
            self.assertEqual(err["issues"][0]["code"], "invalid_json")
            path.write_text("\ufeff" + raw)
            rc, ok = run("ds.compare", "verify", str(path))
            self.assertEqual(rc, 0, ok)
