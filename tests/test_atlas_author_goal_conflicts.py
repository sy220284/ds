"""Do not resolve contradictory author-owned visible eye/hand facts silently."""
import json
from copy import deepcopy
import unittest
from test_cli import run_cli

class AuthorGoalConflicts(unittest.TestCase):
    def setUp(self):
        result=run_cli('create','女生在海边','--scene-only','--json')
        self.assertEqual(result.returncode,0,result.stdout)
        self.scene=json.loads(result.stdout)
    def compile(self,scope,goal,value):
        scene=deepcopy(self.scene);scene['goal']=goal
        scene['fields']['subjects.a.'+scope]={'status':'specified','value':value,'locked':True,'source':'user'}
        result=run_cli('compile','-','--delivery','--require-coordination','--prompt-style','compact','--json',data=json.dumps(scene,ensure_ascii=False))
        return result.returncode,json.loads(result.stdout)
    def test_closed_eyes_cannot_simultaneously_look_at_target(self):
        for text in ('女生在海边，双目紧闭','女生在海边，合上双眼'):
            with self.subTest(text=text):
                code,out=self.compile('gaze',text,{'target':'camera:lens'})
                self.assertEqual(code,2,out.get('prompt'))
                self.assertTrue(any(i.get('related_path')=='subjects.a.gaze' for i in out['issues']))
        for text in ('女生在海边，不要双目紧闭','女生在海边，牌子写着“双目紧闭”','女生在海边，双目紧闭？','女生在海边，眼睛睁开'):
            with self.subTest(text=text):
                code,out=self.compile('gaze',text,{'target':'camera:lens'})
                self.assertEqual(code,0,out.get('issues'))
    def test_both_empty_and_hold_conflict_only_for_affirmative_contact(self):
        empty='入画的手自然放松、空着，不持额外道具；不为手势改变裁切。'
        for text in ('女生在海边，右手提着花篮','女生在海边，左手握住雨伞伞柄'):
            with self.subTest(text=text):
                code,out=self.compile('hand_gesture',text,empty)
                self.assertEqual(code,2,out.get('prompt'))
                self.assertTrue(any(i.get('related_path')=='subjects.a.hand_gesture' for i in out['issues']))
        for text in ('女生在海边，左手微微抬起','女生在海边，不要右手提着花篮','女生在海边，牌子写着“右手提着花篮”','女生在海边，右手提着花篮？'):
            with self.subTest(text=text):
                code,out=self.compile('hand_gesture',text,empty)
                self.assertEqual(code,0,out.get('issues'))
        code,out=self.compile('hand_gesture','女生在海边，右手提着花篮','左手自然空着。')
        self.assertEqual(code,0,out.get('issues'))

    def test_author_target_opposite_does_not_release_claim_or_lock(self):
        for text in ('女生在海边，目光看向画外右侧','女生在海边，直视镜头'):
            with self.subTest(text=text):
                code,out=self.compile('gaze',text,{'target':'offscreen:left'})
                self.assertEqual(code,2,out.get('prompt'))
                self.assertTrue(any(i['code']=='GOAL_LITERAL_CONFLICT' and i.get('related_path')=='subjects.a.gaze' for i in out['issues']))
        for text in ('女生在海边，目光看向画外左侧','女生在海边，牌子写着“直视镜头”','女生在海边，直视镜头？'):
            with self.subTest(text=text):
                code,out=self.compile('gaze',text,{'target':'offscreen:left'})
                self.assertEqual(code,0,out.get('issues'))
