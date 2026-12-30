"""Regression journals preserve actual evidence and distinguish historical gaps."""
import json
import subprocess
import sys
from pathlib import Path
from unittest import TestCase

from tools.quality_image_regression import historical_records

ROOT = Path(__file__).resolve().parents[1]


class QualityImageRegressionTests(TestCase):
    def test_historical_join_does_not_invent_parameters_prompt_or_hard_pass(self):
        report = historical_records(ROOT / "evaluation/blind-review")
        self.assertEqual(len(report["records"]), 12)
        self.assertEqual(report["score_totals"], {"baseline": 137, "coordinated": 138})
        self.assertEqual(report["wins"], {"baseline": 2, "coordinated": 4, "tie": 0})
        self.assertEqual(report["conclusion"], "insufficient_for_stable_improvement")
        for row in report["records"]:
            self.assertIsNone(row["actual_prompt"])
            self.assertIsNone(row["artifact_sha256"])
            self.assertIsNone(row["compiler_commit"])
            self.assertEqual(row["hard_goals"], "unknown")
            self.assertTrue(row["compiled_prompt"])
            self.assertTrue(row["image_url"])
            self.assertTrue(row["observation"]["note"])

    def test_executable_historical_cli(self):
        proc = subprocess.run([sys.executable, "-m", "tools.quality_image_regression", "historical"],
                              cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(json.loads(proc.stdout)["records"]), 12)

    def test_record_cli_retains_unknown_with_actual_prompt_and_byte_binding(self):
        from hashlib import sha256
        from importlib.util import find_spec
        from tempfile import TemporaryDirectory
        from test_frame_admission_policy import scene
        from test_series_receipt import png
        if not find_spec("PIL"):
            self.skipTest("optional Pillow inspection required")
        with TemporaryDirectory() as directory:
            d = Path(directory)
            scene_path, handoff_path, image, observed, prompt = (
                d / name for name in ("scene.json", "handoff.json", "synthetic.png", "observed.json", "prompt.txt"))
            scene_path.write_text(json.dumps(scene()), encoding="utf-8")
            image.write_bytes(png(size=(9, 16)))

            def run(*args):
                return subprocess.run([sys.executable, "-m", *map(str, args)], cwd=ROOT,
                                      text=True, capture_output=True)

            handoff = run("ds", "compile", scene_path, "--delivery", "--require-coordination", "--handoff", "--json")
            self.assertEqual(handoff.returncode, 0, handoff.stdout)
            handoff_path.write_text(handoff.stdout, encoding="utf-8")
            prompt.write_bytes((json.loads(handoff.stdout)["prompt"] + " synthetic submission\r\n").encode("utf-8"))
            plan = run("ds", "frame-review", scene_path, "--handoff", handoff_path, "--artifact-image", image, "--json")
            self.assertEqual(plan.returncode, 0, plan.stdout)
            template = json.loads(plan.stdout)["observation_template"]
            self.assertEqual(template["artifact_sha256"], sha256(image.read_bytes()).hexdigest())
            observed.write_text(json.dumps(template), encoding="utf-8")
            flags = ("tools.quality_image_regression", "record", "--task", "synthetic", "--variant", "baseline",
                     "--attempt", "1", "--compiler-commit", "1" * 40, "--backend", "synthetic fixture",
                     "--reviewer", "synthetic test", "--scene", scene_path, "--handoff", handoff_path,
                     "--image", image, "--actual-prompt", prompt, "--observations", observed)
            recorded = run(*flags)
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
            report = json.loads(recorded.stdout)
            self.assertEqual(report["actual_prompt_sha256"], sha256(prompt.read_bytes()).hexdigest())
            self.assertFalse(report["actual_prompt_matches_handoff"])
            self.assertIsNone(report["backend_parameters"])
            self.assertEqual(report["artifact_sha256"], template["artifact_sha256"])
            self.assertEqual(report["review"]["assessment"]["hard_goals"], "incomplete")
            self.assertFalse(report["review"]["artifact_delivery_ready"])
            image.write_bytes(png((40, 50, 60), size=(9, 16)))
            self.assertEqual(run(*flags).returncode, 2)

    def _bound_fixture(self, folder, *, profiled):
        """Synthetic local bytes exercise the receipt, not image aesthetics."""
        from importlib.util import find_spec
        from test_frame_admission_policy import scene
        from test_render_layout_preflight import backend
        from test_series_receipt import png
        if not find_spec("PIL"):
            self.skipTest("optional Pillow inspection required")
        d = Path(folder)
        scene_path, handoff_path, image, observed, prompt, profile = (
            d / name for name in ("scene.json", "handoff.json", "synthetic.png", "observed.json", "prompt.txt", "profile.json"))
        source = scene()
        source["production"] = {"delivery": {"count": 1, "independent": True, "width_px": 900, "height_px": 1600}}
        scene_path.write_text(json.dumps(source), encoding="utf-8")
        profile.write_text(json.dumps(backend(w=900, h=1600)), encoding="utf-8")
        image.write_bytes(png(size=(900, 1600)))

        def run(*args):
            return subprocess.run([sys.executable, "-m", *map(str, args)], cwd=ROOT,
                                  text=True, capture_output=True)

        backend_flags = ("--backend", profile) if profiled else ()
        compiled = run("ds", "compile", scene_path, "--delivery", "--require-coordination",
                       "--handoff", *backend_flags, "--json")
        self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)
        handoff_path.write_text(compiled.stdout, encoding="utf-8")
        saved = json.loads(compiled.stdout)
        prompt.write_bytes(saved["prompt"].encode("utf-8"))
        review_flags = ("ds", "frame-review", scene_path, "--handoff", handoff_path,
                        "--artifact-image", image, "--json")
        plan = run(*review_flags, *backend_flags)
        self.assertEqual(plan.returncode, 0, plan.stdout + plan.stderr)
        template = json.loads(plan.stdout)["observation_template"]
        for item in template["items"]:
            item.update(state="pass", note="Synthetic fixture; no aesthetic claim")
        observed.write_text(json.dumps(template), encoding="utf-8")
        record_flags = ("tools.quality_image_regression", "record", "--task", "synthetic",
                        "--variant", "baseline", "--attempt", "1", "--compiler-commit", "1" * 40,
                        "--backend", "synthetic fixture", "--reviewer", "synthetic test",
                        "--scene", scene_path, "--handoff", handoff_path, "--image", image,
                        "--actual-prompt", prompt, "--observations", observed)
        return run, (*review_flags, "--observed", observed, "--strict-production"), record_flags, profile, observed, saved

    def test_record_profile_replay_matches_direct_review_without_weakening_gate(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            run, review_flags, record_flags, profile, _, saved = self._bound_fixture(directory, profiled=True)
            direct = run(*review_flags, "--backend", profile)
            self.assertEqual(direct.returncode, 0, direct.stdout + direct.stderr)
            expected = json.loads(direct.stdout)
            self.assertTrue(expected["production_ready"])
            self.assertTrue(expected["artifact_delivery_ready"])
            matched = run(*record_flags, "--backend-profile", profile)
            self.assertEqual(matched.returncode, 0, matched.stdout + matched.stderr)
            record = json.loads(matched.stdout)
            self.assertEqual(record["review"], expected)
            self.assertEqual(record["backend_profile_sha256"], saved["backend_profile_sha256"])
            self.assertEqual(record["generator"], "synthetic fixture")
            self.assertIsNone(record["backend_parameters"])
            self.assertTrue(record["actual_prompt_matches_handoff"])
            self.assertTrue(record["review"]["handoff_admission"]["preflight_replayed"])

            missing = run(*record_flags)
            self.assertEqual(missing.returncode, 0, missing.stdout + missing.stderr)
            unknown = json.loads(missing.stdout)
            self.assertIsNone(unknown["backend_profile_sha256"])
            self.assertFalse(unknown["review"]["production_ready"])
            self.assertFalse(unknown["review"]["artifact_delivery_ready"])
            self.assertIn("FRAME_REVIEW_HANDOFF_PREFLIGHT_UNVERIFIED",
                          {r["code"] for r in unknown["review"]["spec_issues"]})
            self.assertFalse(unknown["review"]["handoff_admission"]["preflight_replayed"])

            wrong = json.loads(profile.read_text(encoding="utf-8"))
            wrong["name"] = "different profile"
            profile.write_text(json.dumps(wrong), encoding="utf-8")
            mismatch = run(*review_flags, "--backend", profile)
            self.assertEqual(mismatch.returncode, 2, mismatch.stdout + mismatch.stderr)
            self.assertEqual(json.loads(mismatch.stdout)["error"]["code"], "FRAME_REVIEW_HANDOFF_BACKEND_MISMATCH")
            rejected = run(*record_flags, "--backend-profile", profile)
            self.assertEqual(rejected.returncode, 2, rejected.stdout + rejected.stderr)
            self.assertIn(json.loads(mismatch.stdout)["error"]["message"], rejected.stderr)

            # An explicitly provided invalid profile is not a missing profile.
            for malformed in ("null", "[]", '{"name":"x","name":"y"}'):
                with self.subTest(malformed=malformed):
                    profile.write_text(malformed, encoding="utf-8")
                    rejected = run(*record_flags, "--backend-profile", profile)
                    self.assertEqual(rejected.returncode, 2, rejected.stdout + rejected.stderr)

    def test_record_rejects_duplicate_observation_keys_like_direct_review(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            run, review_flags, record_flags, _, observed, _ = self._bound_fixture(directory, profiled=False)
            original = observed.read_text(encoding="utf-8")
            self.assertEqual(run(*review_flags).returncode, 0)
            self.assertEqual(run(*record_flags).returncode, 0)
            plan_id = json.loads(original)["plan_id"]
            observed.write_text('{"plan_id":' + json.dumps(plan_id) + "," + original[1:], encoding="utf-8")
            direct = run(*review_flags)
            self.assertEqual(direct.returncode, 2, direct.stdout + direct.stderr)
            journal = run(*record_flags)
            self.assertEqual(journal.returncode, 2, journal.stdout + journal.stderr)
            self.assertIn("duplicate key", journal.stderr)
