import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def cli(*args, scene=None):
    return subprocess.run([sys.executable,"-m","ds",*args],cwd=ROOT,input=json.dumps(scene),
                          text=True,capture_output=True,check=False)


class ReferenceReviewCLITests(unittest.TestCase):
    def test_plan_available_from_cli(self):
        r = cli("frame-review","examples/07-layout.json","--json")
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        p = json.loads(r.stdout)
        self.assertTrue(p["requirements"])
        self.assertFalse(p["media_read"])

    def test_ref_edit_visible_in_all_formats_but_not_carried_to_new_round(self):
        s = json.loads((ROOT / "examples/07-layout.json").read_text())
        s["refs"] = [{"id":"base","role":"edit_base","path":"do-not-read.png"}]
        s["production"] = {"reference_edits":[{"ref_id":"base","target":"anchor:receiver-face",
                                              "policy":"preserve","evidence":"observed","note":"private-test"}]}
        for mode in ("full","compact","legacy"):
            r = cli("compile","-","--prompt-style",mode,"--json",scene=s)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
            p = json.loads(r.stdout)["prompt"]
            self.assertIn("保留「接伞者的脸」",p)
            self.assertNotIn("do-not-read.png",p)
            self.assertNotIn("private-test",p)
        r = cli("round","-","--goal","another","--json",scene=s)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertNotIn("reference_edits",json.loads(r.stdout).get("production",{}))
