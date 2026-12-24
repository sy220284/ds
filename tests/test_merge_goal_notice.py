"""Default CLI merge must not silently replace the authored goal."""
import json
import unittest
from pathlib import Path
from test_cli import run_cli

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'examples/01-portrait.json'


class MergeGoalNoticeTest(unittest.TestCase):
    def run_merge(self, overlay, *args):
        return run_cli('merge', str(BASE), '-', *args, data=json.dumps(overlay))

    def test_goal_change_warns_without_changing_success_json(self):
        overlay = {'goal':'全新的作者目标','fields':{}}
        for flags in (('--json',), ()):
            with self.subTest(flags=flags):
                r = self.run_merge(overlay,'--replace-goal',*flags)
                self.assertEqual(r.returncode,0)
                self.assertEqual(json.loads(r.stdout)['goal'],overlay['goal'])
                self.assertIn('goal_changed',r.stderr)
                self.assertIn('--receipt',r.stderr)
                self.assertIn('--preserve-goal',r.stderr)
                # The receipt gives an exact reversible comparison while the
                # default still returns the directly reusable SceneSpec.
                rec = self.run_merge(overlay,'--replace-goal','--receipt','--json')
                self.assertEqual(json.loads(rec.stdout)['scene'],json.loads(r.stdout))
                self.assertTrue(json.loads(rec.stdout)['receipt']['goal']['changed'])
                self.assertEqual(rec.stderr,'')

    def test_no_notice_when_goal_is_unchanged_or_merge_is_blocked(self):
        before=json.loads(BASE.read_text())
        for overlay in ({'fields':{}},{'fields':{},'goal':before['goal']}):
            r=self.run_merge(overlay,'--json')
            self.assertEqual(r.returncode,0)
            self.assertEqual(json.loads(r.stdout)['goal'],before['goal'])
            self.assertEqual(r.stderr,'')
        r=self.run_merge({'goal':'新目标','fields':{}},'--preserve-goal','--json')
        self.assertEqual(r.returncode,2)
        self.assertEqual(json.loads(r.stdout)['error']['code'],'goal_change_not_allowed')
        self.assertNotIn('goal_changed',r.stderr)

    def test_long_goal_does_not_amplify_warning(self):
        r = self.run_merge({'goal':'新目标'*40000,'fields':{}},'--replace-goal','--json')
        self.assertEqual(r.returncode,0)
        self.assertIn('goal_changed',r.stderr)
        self.assertLess(len(r.stderr.encode()),1024)

    def test_revise_raw_goal_change_warns_and_receipt_remains_structured(self):
        r = run_cli('revise',str(BASE),'--changes','-','--json',data=json.dumps({'goal':'新目标'}))
        self.assertEqual(r.returncode,0)
        self.assertEqual(json.loads(r.stdout)['goal'],'新目标')
        self.assertIn('goal_changed',r.stderr)
        receipt = run_cli('revise',str(BASE),'--changes','-','--receipt','--json',data=json.dumps({'goal':'新目标'}))
        self.assertEqual(receipt.stderr,'')
        self.assertTrue(json.loads(receipt.stdout)['receipt']['goal']['changed'])
