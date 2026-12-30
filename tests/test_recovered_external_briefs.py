"""External CLI replay cannot substitute prior results or weaken a contract."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
TOOL=ROOT/"tools/quality_explicit_brief_regression.py"

class ExternalBriefReplayTests(unittest.TestCase):
    def test_replay_and_previous_are_same_input_not_cached_results(self):
        with tempfile.TemporaryDirectory() as folder:
            briefs=Path(folder)/"briefs.json"
            briefs.write_text(json.dumps({"height_85":{"brief":"女生在车站，全身，人物画高八成五","count":1}},ensure_ascii=False))
            proc=subprocess.run([sys.executable,str(TOOL),"--briefs",str(briefs)],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stderr)
            report=json.loads(proc.stdout)
            self.assertEqual(report["met"],1)
            self.assertEqual(report["case_count"],1)
            report["records"]["height_85"]["met"]=False
            previous=Path(folder)/"previous.json";previous.write_text(json.dumps(report))
            proc=subprocess.run([sys.executable,str(TOOL),"--briefs",str(briefs),"--previous",str(previous)],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["previous_comparison"],{"height_85":"recovered"})
            briefs.write_text(json.dumps({"height_85":{"brief":"女生在车站，全身","count":1}}))
            proc=subprocess.run([sys.executable,str(TOOL),"--briefs",str(briefs),"--previous",str(previous)],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(proc.returncode,1,proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["previous_comparison"],{"height_85":"not_comparable"})
    def test_invalid_count_or_missing_peer_not_admitted(self):
        with tempfile.TemporaryDirectory() as folder:
            briefs=Path(folder)/"briefs.json"
            for rows in ({"lighthouse":{"brief":"女生在灯塔旁","count":1}},{"station":{"brief":"女生在车站","count":1}}):
                briefs.write_text(json.dumps(rows))
                proc=subprocess.run([sys.executable,str(TOOL),"--briefs",str(briefs)],cwd=ROOT,capture_output=True,text=True)
                self.assertEqual(proc.returncode,2)

    def test_ambiguous_external_brief_or_prior_report_cannot_be_replayed(self):
        with tempfile.TemporaryDirectory() as folder:
            briefs=Path(folder)/"briefs.json"
            previous=Path(folder)/"previous.json"
            valid={"height_85":{"brief":"女生在车站，全身，人物画高八成五","count":1}}
            briefs.write_text(json.dumps(valid,ensure_ascii=False),encoding="utf-8")
            initial=subprocess.run([sys.executable,str(TOOL),"--briefs",str(briefs)],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(initial.returncode,0,initial.stderr)
            # Two contradictory briefs under the same known key cannot select the last silently.
            briefs.write_text('{"height_85":{"brief":"女生在车站，全身","count":1},'+json.dumps(valid,ensure_ascii=False)[1:],encoding="utf-8")
            rejected=subprocess.run([sys.executable,str(TOOL),"--briefs",str(briefs)],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(rejected.returncode,2,rejected.stderr)
            self.assertIn("duplicate key",rejected.stderr)
            briefs.write_text(json.dumps(valid,ensure_ascii=False),encoding="utf-8")
            previous.write_text('{"records":{},'+initial.stdout.lstrip()[1:],encoding="utf-8")
            rejected=subprocess.run([sys.executable,str(TOOL),"--briefs",str(briefs),"--previous",str(previous)],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(rejected.returncode,2,rejected.stderr)
            self.assertIn("duplicate key",rejected.stderr)
