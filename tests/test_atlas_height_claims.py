"""Exact numeric goal admission must not select one half of a question."""
import json
from pathlib import Path
import unittest
from test_cli import run_cli

ROOT=Path(__file__).resolve().parents[1]

class HeightGoalAdmission(unittest.TestCase):
    def setUp(self):
        result=run_cli('shot-options',str(ROOT/'docs/bridge-shot-brief.json'),'--select','graphic-high-chroma/wide-left','--json')
        self.assertEqual(result.returncode,0,result.stdout)
        self.scene=json.loads(result.stdout)
        self.assertEqual(self.scene['fields']['layout']['value']['anchors'][0]['box'][3],.12)

    def compile(self,goal):
        scene={**self.scene,'goal':goal}
        result=run_cli('compile','-','--delivery','--require-coordination','--prompt-style','compact','--json',data=json.dumps(scene,ensure_ascii=False))
        return result.returncode,json.loads(result.stdout)

    def test_height_alternatives_and_question_are_unresolved_not_first_value_conflict(self):
        for goal in ('人物全身占画高5%，或8%。','人物只占画高5%，还是8%？','人物只占画高5%？','人物只占画高5%吗？','人物只占画高5%或8%'):
            with self.subTest(goal=goal):
                rc,out=self.compile(goal)
                self.assertEqual(rc,2,out)
                issues=[i for i in out['issues'] if i.get('code')=='GOAL_LITERAL_SCALE_CHOICE_REQUIRED']
                self.assertTrue(issues,out['issues'])
                self.assertFalse(any(i.get('code')=='GOAL_LITERAL_CONFLICT' for i in out['issues']),out['issues'])
                lo,hi=issues[0]['source_span']
                self.assertEqual(issues[0]['source_text'],goal[lo:hi])
                if '8%' in goal:self.assertIn('8%',issues[0]['source_text'])
                self.assertEqual(out.get('prompt'),None)

    def test_selected_numeric_scope_and_unrelated_questions_or_quotes(self):
        rc,blocked=self.compile('人物只占画高5%，背景是红还是蓝？')
        self.assertEqual(rc,2,blocked)
        self.assertTrue(any(i['code']=='GOAL_LITERAL_CONFLICT' and i.get('related_path')=='layout' for i in blocked['issues']))
        for goal in ('人物只占画高12%，背景是红还是蓝？','标牌写着“人物全身占画高5%，或8%”。','人物只占画高12%。'):
            with self.subTest(goal=goal):
                rc,out=self.compile(goal)
                self.assertEqual(rc,0,out)
                self.assertIsInstance(out['prompt'],str)
