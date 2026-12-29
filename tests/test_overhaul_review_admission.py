"""Strict production review cannot succeed with only a pre-generation checklist."""
from pathlib import Path
import json
import subprocess
import sys
import unittest

from ds.series_planning import plan_series


class ReviewAdmissionTests(unittest.TestCase):
    @staticmethod
    def cli(command, data, *args):
        run=subprocess.run([sys.executable,"-m","ds",command,"-",*args,"--json"],
                           input=json.dumps(data),encoding="utf-8",capture_output=True,check=False)
        return run.returncode,json.loads(run.stdout)

    def test_strict_frame_review_requires_observations_not_preview(self):
        scene=json.loads(Path("examples/00-portrait-single.json").read_text(encoding="utf-8"))
        code,preview=self.cli("frame-review",scene)
        self.assertEqual(code,0)
        self.assertIn("observation_template",preview)
        code,result=self.cli("frame-review",scene,"--strict-production")
        self.assertEqual(code,2,result)
        self.assertEqual(result["error"]["code"],"production_review_evidence_required")
        self.assertIn("--observed",result["error"]["message"])

    def test_strict_series_review_requires_receipt_not_preview(self):
        scene=json.loads(Path("examples/00-portrait-single.json").read_text(encoding="utf-8"))
        series=plan_series(scene,{"beats":[{"id":"first","purpose":scene["goal"],"changes":{}}]},delivery=True)
        code,preview=self.cli("series-review",series)
        self.assertEqual(code,0)
        self.assertIn("shots",preview)
        code,result=self.cli("series-review",series,"--strict-production")
        self.assertEqual(code,2,result)
        self.assertEqual(result["error"]["code"],"production_review_evidence_required")
        self.assertIn("--receipt",result["error"]["message"])
