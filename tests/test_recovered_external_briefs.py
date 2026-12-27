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
