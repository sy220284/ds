"""Source-first locatives, exact framing and strict edits share one boundary."""
from copy import deepcopy
import unittest
from ds.goal_claims import goal_claims
from ds.intent_planner import plan_intent
from test_adaptive_parameters import cli

class LocationFirstTests(unittest.TestCase):
    def test_open_place_before_actor_and_explicit_shot_have_precise_receipts(self):
        for text,place,shot,raw in (
            ('花店里女生半身人像','花店里','半身','半身人像'),
            ('在唱片店里女生全身照','在唱片店里','全身','全身照'),
            ('老印刷厂内女生回头，全身肖像','老印刷厂内','全身','全身肖像'),
            ('花店里的女生半身照','花店里','半身','半身照'),
            ('咖啡馆里女生半身肖像','咖啡馆里','半身','半身肖像'),
            ('女生在花店里，半身人像','在花店里','半身','半身人像'),
        ):
            with self.subTest(text=text):
                p=plan_intent(text);self.assertFalse(p['questions'],p['questions'])
                source=p['candidates'][0]['scene'];self.assertEqual(source['goal'],text)
                self.assertEqual(source['fields']['scene']['value'],place)
                self.assertEqual(source['fields']['framing']['value'],shot)
                receipt=p['fact_receipt'];self.assertFalse(receipt['discarded'])
                for expected,path in ((place,'scene'),(raw,'framing')):
                    row=next(r for r in receipt['spans'] if r['text']==expected)
                    self.assertEqual(row['state'],'structured');self.assertIn(path,row['paths'])
                    self.assertEqual(text[slice(*row['span'])],expected)
                self.assertTrue(any(c.path=='framing' and c.token==raw for c in goal_claims(source)))
                rc,scene=cli('create',text,'--scene-only');self.assertEqual(rc,0,scene)
                rc,compiled=cli('compile','-','--delivery','--require-coordination',data=scene);self.assertEqual(rc,0,compiled)

    def test_generic_reading_has_no_invented_book_or_unresolved_tail(self):
        text='临海步道的石阶上人物静静阅读'
        p=plan_intent(text);self.assertFalse(p['questions'],p['questions'])
        source=p['candidates'][0]['scene']
        self.assertEqual(source['fields']['scene']['value'],'临海步道的石阶上')
        self.assertEqual(source['fields']['subjects.a.action']['value'],'静静阅读')
        self.assertNotIn('书',str(source['fields'].get('subjects.a.action')))

    def test_front_location_and_actor_verb_do_not_merge(self):
        text='唱片店内女生看着唱片，半身'
        p=plan_intent(text);self.assertFalse(p['questions'],p['questions'])
        source=p['candidates'][0]['scene'];self.assertEqual(source['fields']['scene']['value'],'唱片店内')
        self.assertIn('唱片',str(source['fields']['subjects.a.gaze']['value']))
        self.assertEqual(source['fields']['framing']['value'],'半身')

    def test_ambiguous_and_depicted_prefixes_not_promoted_to_real_location(self):
        for text in ('墙上海报里女生半身人像','想象花店里女生半身人像','如果在花店里女生半身人像','女生穿着半身裙，在花店里'):
            with self.subTest(text=text):
                p=plan_intent(text)
                s=p['candidates'][0]['scene'] if p['candidates'] else {}
                if '半身裙' in text:
                    self.assertNotEqual(s['fields'].get('framing',{}).get('value'),'半身')
                else:
                    for path,row in s.get('fields',{}).items():
                        if path=='scene' and row.get('status')=='specified':
                            self.assertNotIn('花店',str(row.get('value')))
                    if '海报' in text:
                        self.assertFalse(any(k.startswith('subjects.') for k in s.get('fields',{})))

    def test_changed_open_location_and_shot_still_block_stale_state(self):
        rc,source=cli('create','花店里女生半身人像','--scene-only');self.assertEqual(rc,0,source)
        for goal,axis in [('唱片店里女生半身人像','scene'),('花店里女生全身照','framing')]:
            with self.subTest(goal=goal):
                edited=deepcopy(source);edited['goal']=goal;edited['provenance']={'original_goal':source['goal']}
                rc,result=cli('compile','-','--delivery','--require-coordination',data=edited);self.assertEqual(rc,2,result)
                self.assertTrue(any(r.get('related_path')==axis and r['code']=='INTENT_HARD_CONFLICT' for r in result['issues']),result['issues'])
