"""Suggested commands preserve constraints and expose a compact inspection path."""
import json
import unittest
from test_cli import run_cli

class ActionableReplayTest(unittest.TestCase):
    def test_related_search_preserves_profile_kind_limit_and_details(self):
        p=run_cli('discover','逆光','--dimension','clothing','--profile','scene','--kind','method','--limit','2','--details','--json')
        self.assertEqual(p.returncode,0)
        report=json.loads(p.stdout)
        self.assertEqual(report['status'],'no_match')
        row=next(x for x in report['related_searches'] if x['dimension']=='light')
        command=row['next_command']
        for name, value in (('--profile','scene'),('--kind','method'),('--limit','2')):
            self.assertIn(name,command)
            self.assertEqual(command[command.index(name)+1],value)
        self.assertIn('--details',command)
        actual=run_cli(*command[1:])
        self.assertEqual(actual.returncode,0,actual.stderr)
        choices=json.loads(actual.stdout)
        self.assertTrue(choices['results'])
        self.assertNotIn('light-side-back-strand',[x['id'] for x in choices['results']])
        self.assertTrue(all(x['requirements'].get('min_actors',0)==0 for x in choices['results']))

    def test_actionable_small_inspection_next_steps(self):
        p=run_cli('discover','不存在的手法','--json')
        self.assertIn('ds assets coverage --summary --json',' '.join(json.loads(p.stdout)['suggestions']))
        p=run_cli('method','list','--dimension','景别裁','--json')
        self.assertEqual(p.returncode,2)
        next_cmd=json.loads(p.stdout)['error']['next_command']
        self.assertEqual(next_cmd,['ds','method','coverage','--summary','--json'])
        self.assertEqual(json.loads(run_cli(*next_cmd[1:]).stdout)['view'],'summary')
        p=run_cli('manifest','examples/02-scene.json','--json')
        cmds=json.loads(p.stdout)['reason']['next_commands']
        self.assertIn('ds schema --section production.delivery --json',cmds)
        report=run_cli('schema','--section','production.delivery','--json')
        self.assertEqual(report.returncode,0)
        self.assertEqual(json.loads(report.stdout)['section'],'production.delivery')
