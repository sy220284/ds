"""Group count + explicit actor heads must never collapse onto one actor."""
from copy import deepcopy
import unittest

from ds.intent_planner import plan_intent,apply_plan,PlanError
from ds.semantic_facts import candidate_value_matches

BRIEF='两人站在展厅，女孩看着男人，男人看向镜头。'


def plan(text=BRIEF, **kwargs):
    return plan_intent({'text':text,**kwargs},_include_choices=False)


def mapping(text, female, male):
    # IDs are explicit fixture decisions, never the parser's source-order claim.
    return {f'entity:{text.index(female)}':'b', f'entity:{text.rindex(male)}':'a'}


class TwoActorNaturalGazeTests(unittest.TestCase):
    def test_unbound_group_preserves_count_source_entities_and_gaze(self):
        p=plan()
        self.assertEqual(p['constraints']['subject_count'],2)
        self.assertFalse(p['conflicts'])
        self.assertTrue(any(q['path']=='subjects' and q['blocking'] and 'subject_bindings' in q['message'] for q in p['questions']))
        self.assertFalse(any(c['can_apply'] for c in p['candidates']))
        source=p['semantic_facts']['unprojected_facts']
        self.assertEqual({(r['owner'],r['canonical']) for r in source if r['axis']=='identity.gender'},
                         {('entity:7','female'),('entity:14','male')})
        self.assertEqual({(r['owner'],r['canonical']) for r in source if r['axis']=='gaze.target'},
                         {('entity:7','entity:14'),('entity:14','camera:lens')})
        self.assertFalse(any(r['owner'] in ('a','b') and r['axis'] in ('identity.gender','gaze.target') for r in p['semantic_facts']['facts']))
        for row in source:
            self.assertEqual(BRIEF[slice(*row['span'])],row['raw'])
        declared=plan(subjects=['a','b'])
        self.assertFalse(any(c['can_apply'] for c in declared['candidates']))
        for actor in ('a','b'):
            self.assertEqual(declared['candidates'][0]['scene']['fields'][f'subjects.{actor}.appearance']['status'],'unknown')

    def test_explicit_reverse_mapping_preserves_distinct_gaze_targets(self):
        for text,female,male in ((BRIEF,'女孩','男人'),('两个人在图书馆，女生望向男生，男生直视镜头。','女生','男生'),
                                ('两位人物在展厅，女生看向男生，男生看向镜头','女生','男生')):
            with self.subTest(text=text):
                p=plan(text,subjects=['a','b'],subject_bindings=mapping(text,female,male))
                self.assertFalse(p['conflicts'] or p['questions'])
                s=apply_plan(p,'literal');fields=s['fields']
                self.assertIn(female,fields['subjects.b.appearance']['value'])
                self.assertIn(male,fields['subjects.a.appearance']['value'])
                self.assertEqual(fields['subjects.b.gaze']['value']['target'],'subject:a')
                self.assertEqual(fields['subjects.a.gaze']['value']['target'],'camera:lens')
                rows=[r for r in p['semantic_facts']['facts'] if r['axis']=='gaze.target']
                self.assertEqual({(r['owner'],r['canonical']) for r in rows},{('b','subject:a'),('a','camera:lens')})
                for r in rows:
                    self.assertTrue(candidate_value_matches(r,fields[r['path']]))
                    changed=deepcopy(fields[r['path']]);changed['value']['target']='subject:b'
                    self.assertFalse(candidate_value_matches(r,changed))

    def test_represented_optional_and_ambiguous_subjects_do_not_authorize_mapping(self):
        for text in ('两人站在展厅，女孩看着男人，海报写着“男人看向镜头”。',
                     '两人站在展厅，女孩看着男人，如果下雨男人看向镜头。',
                     '两位女生站在展厅，女生看着女生，女生看镜头。'):
            with self.subTest(text=text):
                p=plan(text,subjects=['a','b'])
                self.assertFalse(any(r['axis']=='gaze.target' for group in ('facts','unprojected_facts') for r in p['semantic_facts'][group]))
                if text.startswith('两人'):
                    self.assertFalse(any(c['can_apply'] for c in p['candidates']))
                    for actor in ('a','b'):
                        self.assertEqual(p['candidates'][0]['scene']['fields'][f'subjects.{actor}.appearance']['status'],'unknown')

    def test_extra_actor_or_repeated_head_does_not_close_a_roster(self):
        for tail in ('另一个女生站在门口。','女孩看向镜头。'):
            p=plan(BRIEF.rstrip('。')+'，'+tail,subjects=['a','b'],subject_bindings={'entity:7':'b','entity:14':'a'})
            self.assertFalse(any(c['can_apply'] for c in p['candidates']))

    def test_public_cli_plan_and_apply(self):
        import json,subprocess,sys,tempfile
        from pathlib import Path
        request={'text':BRIEF,'subjects':['a','b'],'subject_bindings':{'entity:7':'b','entity:14':'a'}}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); req=root/'request.json'; saved=root/'plan.json'; out=root/'scene.json'
            req.write_text(json.dumps(request,ensure_ascii=False),encoding='utf-8')
            planned=subprocess.run([sys.executable,'-m','ds','plan',str(req),'--json'],capture_output=True,check=True)
            saved.write_bytes(planned.stdout)
            subprocess.run([sys.executable,'-m','ds','apply-plan',str(saved),'--candidate','literal','--out',str(out)],capture_output=True,check=True)
            fields=json.loads(out.read_text())['fields']
            self.assertEqual(fields['subjects.b.gaze']['value']['target'],'subject:a')
            self.assertEqual(fields['subjects.a.gaze']['value']['target'],'camera:lens')

    def test_partial_mapping_bad_owner_and_tampered_gaze_are_rejected(self):
        for m in ({'entity:7':'a'},{'entity:7':'a','entity:14':'a'},{'entity:7':'a','entity:10':'b'}):
            p=plan(subjects=['a','b'],subject_bindings=m)
            self.assertFalse(any(c['can_apply'] for c in p['candidates']))
        p=plan(subjects=['a','b'],subject_bindings={'entity:7':'b','entity:14':'a'})
        forged=deepcopy(p)
        row=next(r for r in forged['semantic_facts']['facts'] if r['axis']=='gaze.target' and r['owner']=='b')
        row['relation']['target_entity']['span']=[7,9]
        with self.assertRaises(PlanError):apply_plan(forged,'literal')

    def test_locked_gaze_and_single_actor_create_cannot_override_pair_scope(self):
        from ds.create import create_portraits
        from ds.workflow import WorkflowError
        binding={'entity:7':'b','entity:14':'a'}
        request={'text':BRIEF,'subjects':['a','b'],'subject_bindings':binding}
        before=apply_plan(plan(subjects=['a','b'],subject_bindings=binding),'literal')
        before['fields']['subjects.b.gaze']={'status':'specified','value':{'target':'camera:lens'},'locked':True}
        try:
            revised=plan_intent(request,scene=before,_include_choices=False)
        except PlanError:
            revised=None
        if revised is not None:
            self.assertFalse(any(c['can_apply'] for c in revised['candidates']))
        self.assertEqual(before['fields']['subjects.b.gaze']['value']['target'],'camera:lens')
        with self.assertRaises((WorkflowError,PlanError)):
            create_portraits(BRIEF,count=1)
