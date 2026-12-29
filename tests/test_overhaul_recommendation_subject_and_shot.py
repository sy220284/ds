"""The create → recommend → choose → compile chain preserves exact shot and owner facts."""
from pathlib import Path
import json
import tempfile
import unittest
from test_adaptive_parameters import cli, fixture
from ds.goal_claims import equivalent

POSE='atl-15-51dd05a9d11a'
LIGHT='atl-05-64180b8145da'

class RecommendationSubjectShotTests(unittest.TestCase):
    def assert_chain(self, brief, args, identity):
        rc,source=cli('create',brief,'--scene-only')
        self.assertEqual(rc,0,source)
        rc,initial=cli('compile','-','--delivery','--require-coordination',data=source)
        self.assertEqual(rc,0,initial)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder); src=path/'source.json'; saved=path/'report.json'
            src.write_text(json.dumps(source,ensure_ascii=False),encoding='utf-8')
            rc,summary=cli('recommend',src,*args,'--atlas','--out',saved)
            self.assertEqual(rc,0,summary)
            report=json.loads(saved.read_text())
            row=next(r for r in report['results'] if r['id']==identity)
            self.assertEqual(row['status'],'ready',row['reasons'])
            self.assertTrue(row.get('flow_replay'))
            self.assertEqual(row.get('subject'), 'a' if identity==POSE else None)
            rc,after=cli('choose',saved,'--id',identity,'--scene',src)
            self.assertEqual(rc,0,after)
            self.assertEqual(after['goal'],source['goal'])
            self.assertEqual(after['fields']['framing'],source['fields']['framing'])
            self.assertEqual(after['fields']['aspect_ratio'],source['fields']['aspect_ratio'])
            rc,compiled=cli('compile','-','--delivery','--require-coordination',data=after)
            self.assertEqual(rc,0,compiled)
            self.assertEqual(json.loads(src.read_text()),source)

    def test_full_body_alias_survives_unrelated_method_transaction(self):
        self.assert_chain('女生在海岸灯塔旁全身照，人物为主',('--method',LIGHT),LIGHT)

    def test_unique_declared_subject_binds_for_exact_and_broad_advice(self):
        self.assert_chain('女生在花园散步，全身',('--method',POSE),POSE)
        self.assert_chain('女生在花园散步，全身',('--dimension','pose'),POSE)

    def test_single_actor_scheme_preserves_resolved_owner_in_replay(self):
        rc,source=cli('create','女生在花园散步，全身','--scene-only')
        self.assertEqual(rc,0,source)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder); src=p/'scene.json'; src.write_text(json.dumps(source,ensure_ascii=False)); sel=p/'selection.json'; saved=p/'report.json'
            choices={'selections':[{'id':POSE}]}
            sel.write_text(json.dumps(choices))
            rc,summary=cli('recommend',src,'--selections',sel,'--atlas','--out',saved)
            self.assertEqual(rc,0,summary)
            full=json.loads(saved.read_text())
            self.assertEqual(full['selected'],choices)
            self.assertEqual(full['results'][0]['status'],'ready',full['reasons'])
            self.assertEqual(full['results'][0]['flow_replay']['selection']['selections'][0]['subject'],'a')
            rc,after=cli('choose',saved,'--number','1','--scene',src)
            self.assertEqual(rc,0,after)
            rc,compiled=cli('compile','-','--delivery','--require-coordination',data=after)
            self.assertEqual(rc,0,compiled)

    def test_no_guess_for_multiple_subjects_or_invalid_explicit_id(self):
        for scene,args in ((fixture('01-portrait.json'),()),(fixture('00-portrait-single.json'),('--subject','missing'))):
            rc,r=cli('recommend','-','--method',POSE,*args,'--atlas',data=scene)
            self.assertEqual(rc,0,r)
            self.assertNotEqual(r['results'][0]['status'],'ready',r)
            self.assertIn('method_subject_required' if not args else 'method_subject_not_found',
                          {x['code'] for x in r['results'][0]['reasons']})

    def test_ambiguous_actor_guidance_has_executable_subject_selection(self):
        s=fixture('01-portrait.json')
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder); source=path/'scene.json'; source.write_text(json.dumps(s,ensure_ascii=False))
            rc,summary=cli('recommend',source,'--method',POSE,'--atlas','--out',path/'report.json')
            self.assertEqual(rc,0,summary)
            row=summary['results'][0]
            self.assertEqual(row['status'],'conditional')
            reason=next(r for r in row['reasons'] if r['code']=='method_subject_required')
            self.assertEqual(reason['subjects'],['a','b'])
            command=row['next_command']
            self.assertIn('--subject',command)
            self.assertEqual(command[command.index('--subject')+1],'SUBJECT_ID')
            self.assertNotIn('--params',command)
            args=[str(path/'bound.json') if x=='bound-recommendation.json' else 'a' if x=='SUBJECT_ID' else x for x in command[1:] if x!='--json']
            rc,report=cli(*args)
            self.assertEqual(rc,0,report)
            self.assertNotIn('method_subject_required',{r['code'] for r in report['results'][0]['reasons']})
            self.assertEqual(report['results'][0]['subject'],'a')

    def test_exact_shot_equivalence_not_distance_or_body_collapse(self):
        for a,b in [('全身照','全身'),('全身人像','人物全身'),('膝盖以上','七分身'),('头肩特写','头肩近景'),('全身远景','远景全身')]:
            with self.subTest(a=a,b=b):self.assertTrue(equivalent('framing',a,b))
        for a,b in [('全身','半身'),('全身','全身远景'),('全身全景','全身远景'),('头肩近景','面部特写'),('双人全身','单人全身'),('全身环境全景','全身全景'),('人物全身','全身裙')]:
            with self.subTest(a=a,b=b):self.assertFalse(equivalent('framing',a,b))
