"""Pipe the offline series planner into the independent audit command."""

import json
from pathlib import Path
import tempfile
import unittest

from test_method_cli import run

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "01-portrait.json"


class SeriesPipelineTests(unittest.TestCase):
    def test_audit_recomputes_a_series_plan_without_extracting_json(self):
        with tempfile.TemporaryDirectory() as folder:
            beats = Path(folder) / "beats.json"
            beats.write_text(json.dumps({"beats": [
                {"id": "one", "purpose": "先看手", "selections": []},
                {"id": "two", "purpose": "再看眼睛", "selections": []},
            ]}), encoding="utf-8")
            code, plan = run("series-plan", str(EXAMPLE), "--beats", str(beats), "--json")
        self.assertEqual(code, 0, plan)
        result = plan["audit"]
        plan["audit"] = {"summary": {"total_pairs": 999}}
        code, audited = run("audit-series", "-", "--baseline", str(EXAMPLE), "--json", data=json.dumps(plan))
        self.assertEqual(code, 0, audited)
        self.assertEqual(result, audited)
        self.assertEqual(audited["summary"]["exact"], 1)

    def test_audit_rejects_unknown_envelopes(self):
        code, result = run("audit-series", "-", "--json", data='{"scenes":[],"other":3}')
        self.assertEqual(code, 2)
        self.assertEqual(result["error"]["code"], "series_invalid")
