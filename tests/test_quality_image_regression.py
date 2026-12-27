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
