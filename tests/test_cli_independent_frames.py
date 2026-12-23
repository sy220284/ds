"""CLI plans and reviews independent frames instead of composing image grids."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


REPO = Path(__file__).resolve().parents[1]


def run_cli(*args, input_data=None):
    return subprocess.run(
        [sys.executable, "-m", "ds", *args], cwd=REPO,
        input=input_data, text=True, capture_output=True, check=False,
    )


class IndependentFrameCLITests(unittest.TestCase):
    def test_help_exposes_independent_frame_commands_not_image_assembly(self):
        result = run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("contact-sheet", result.stdout)
        for command in ("compile", "series-plan", "series-review", "light-study"):
            self.assertIn(command, result.stdout)

    def test_former_contact_sheet_is_rejected_before_reading_or_writing_files(self):
        images = {shot: {"id": f"example-{shot}", "width_px": 1, "height_px": 1,
                         "independent": True, "frame_count": 1}
                  for shot in ("front-soft", "loop", "rembrandt", "split", "butterfly", "rim")}
        input_data = json.dumps(images)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / "never-created.png"
            modes = (
                (),
                ("--files", str(root / "never-read.json"), "--output", str(output)),
                ("--layout", "3x2", "--files", str(root / "never-read.json"), "--output", str(output)),
            )
            for mode in modes:
                with self.subTest(mode=mode):
                    result = run_cli("contact-sheet", "-", "--ratio", "1:1", "--json", *mode,
                                     input_data=input_data)
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertEqual(json.loads(result.stdout)["error"]["code"], "usage_error")
                    self.assertIn("invalid choice: 'contact-sheet'", result.stdout)
                    self.assertFalse(output.exists())
            self.assertEqual(list(root.iterdir()), [])

    def test_series_compiles_and_reviews_each_spec_without_image_work(self):
        result = run_cli("series-plan", "docs/lighthouse-series-base.json", "--beats",
                         "docs/lighthouse-series-beats.json", "--delivery", "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        series = json.loads(result.stdout)
        self.assertEqual(len(series["scenes"]), 6)
        authored = json.loads((REPO / "docs/lighthouse-series-beats.json").read_text())["beats"]
        self.assertEqual([scene["goal"] for scene in series["scenes"]],
                         [beat["purpose"] for beat in authored])
        self.assertEqual([shot["purpose"] for shot in series["shots"]],
                         [scene["goal"] for scene in series["scenes"]])
        self.assertEqual([shot["id"] for shot in series["shots"]], [
            "front-soft", "split", "rim", "right-profile-silhouette", "slatted-stripes", "lantern-uplight",
        ])
        self.assertTrue(all("不拼图、不做多格排版" in shot["prompt"] for shot in series["shots"]))
        review = run_cli("series-review", "-", "--json", input_data=result.stdout)
        self.assertEqual(review.returncode, 0, review.stdout + review.stderr)
        plan = json.loads(review.stdout)
        self.assertFalse(plan["media_read"])
        self.assertEqual([shot["shot_id"] for shot in plan["shots"]],
                         [shot["id"] for shot in series["shots"]])
