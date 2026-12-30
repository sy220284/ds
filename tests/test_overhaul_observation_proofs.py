"""Keep absent assertions distinct from actual topology and explicit binding proof."""
from copy import deepcopy
import json
import unittest
from pathlib import Path

from tools.quality_overhaul_baseline import observe_case
from tools.quality_semantic_gate import evaluate_case

CASES = {row['id']: row for row in json.loads((Path(__file__).resolve().parents[1] /
         'evaluation/overhaul/semantic-witnesses-dev.json').read_text())['cases']}


class ActualObservationProofsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gallery = observe_case(CASES['S1-GALLERY-01'])
        cls.roster = observe_case(CASES['S1-GALLERY-03'])
        cls.correction = observe_case(CASES['S1-CORRECT-01'])

    def test_count_exclusion_is_measured_from_actual_topology(self):
        case = CASES['S1-GALLERY-01']
        result = evaluate_case(case, self.gallery)
        self.assertEqual(result['counts'], {'pass': result['denominator'], 'fail': 0, 'unmeasured': 0})
        forged = deepcopy(self.gallery)
        forged['subject_topology']['scene']['fields']['subjects.b.appearance'] = {
            'value': '男人', 'status': 'specified', 'source': 'intent:literal'}
        self.assertEqual(evaluate_case(case, forged)['counts']['unmeasured'], 1)
        same = deepcopy(case)
        same['expected']['forbidden'][1]['value'] = 1
        self.assertEqual(evaluate_case(same, self.gallery)['counts']['fail'], 1)

    def test_roster_is_grounded_only_after_explicit_binding(self):
        case = CASES['S1-GALLERY-03']
        self.assertEqual(self.roster['strict_admission'], 'plan_only')
        self.assertFalse(self.roster['facts'])
        self.assertEqual(set(self.roster['binding_probe']['request']['subject_bindings']), {'entity:4','entity:9'})
        result = evaluate_case(case, self.roster)
        self.assertEqual(result['counts'], {'pass': result['denominator'], 'fail': 0, 'unmeasured': 0})
        self.assertIn('explicit binding', result['checks'][0]['reason'])
        for mutation in ('field','source','binding','admission','source_roster'):
            with self.subTest(mutation=mutation):
                forged = deepcopy(self.roster)
                if mutation == 'field':
                    forged['binding_probe']['scene']['fields']['subjects.a.appearance']['value'] = '男人'
                elif mutation == 'source':
                    forged['binding_probe']['facts'][0]['entity']['span'] = [5,8]
                elif mutation == 'binding':
                    forged['binding_probe']['request']['subject_bindings'] = {'entity:4':'b','entity:9':'a'}
                elif mutation == 'admission':
                    forged['strict_admission'] = 'ready'
                else:
                    forged['unprojected_source_facts'].pop()
                self.assertEqual(evaluate_case(case, forged)['counts']['fail'], 2 + (mutation=='admission'))

    def test_corrected_garment_complete_author_field(self):
        case = CASES['S1-CORRECT-01']
        result = evaluate_case(case, self.correction)
        self.assertEqual(result['counts'], {'pass': result['denominator'], 'fail': 0, 'unmeasured': 0})
        forged = deepcopy(self.correction)
        for proof in forged['covered']:
            if proof['basis'] == 'actual_named_wardrobe_field':
                proof['field']['value'] += '，红色连衣裙'
        self.assertEqual(evaluate_case(case, forged)['counts']['unmeasured'], 2)

    def test_scoped_projection_proves_exact_exclusion_not_entire_axis(self):
        case=CASES['S1-SCOPE-01']
        observed=observe_case(case)
        result=evaluate_case(case,observed)
        self.assertEqual(result['counts'],{'pass':result['denominator'],'fail':0,'unmeasured':0})
        for field in ('negative','depth'):
            edited=deepcopy(observed)
            edited['scoped_projection']['fields'][field]['value']='背景不要绿树'
            self.assertGreater(evaluate_case(case,edited)['counts']['unmeasured'],0)
        altered=deepcopy(case)
        altered['expected']['forbidden'][1]['value']='red'
        self.assertEqual(evaluate_case(altered,observed)['counts']['unmeasured'],1)

    def test_pending_condition_excludes_only_verified_unconditional_branches(self):
        case=CASES['S1-CONDITION-01']
        observed=observe_case(case)
        result=evaluate_case(case,observed)
        self.assertEqual(observed['strict_admission'],'confirmation')
        self.assertFalse(observed['covered'])
        self.assertEqual(result['counts'],{'pass':result['denominator'],'fail':0,'unmeasured':0})
        for mutation in ('guard','field','review','admission'):
            forged=deepcopy(observed)
            if mutation=='guard':
                forged['unprojected_source_facts'][0]['relation']['condition_raw']='晴天'
            elif mutation=='field':
                forged['conditional_projection']['fields']['subjects.a.hand_gesture']={'status':'specified','value':'撑伞'}
            elif mutation=='review':
                forged['conditional_projection']['provenance']['intent_review']['state']='confirmed'
            else:
                forged['strict_admission']='ready'
            with self.subTest(mutation=mutation):
                self.assertEqual(evaluate_case(case,forged)['counts']['unmeasured'],2)

    def test_equivalent_roster_and_condition_paraphrases(self):
        from tools.quality_semantic_gate import _verified_roster_binding, _verified_conditional_absences
        for text in ('展厅里有一名女生和一名男人，两人一起看画。',
                     '展厅里有一个女生和一个男人，两人一起看画。',
                     '展厅中有一位女生与一位男人，两人一起看画。'):
            with self.subTest(text=text):
                row=observe_case({'id':'variant','brief':text})
                self.assertEqual(row['strict_admission'],'plan_only')
                self.assertFalse(row['facts'])
                bound,_=_verified_roster_binding(text,row)
                self.assertEqual({(r['owner'],r['value']) for r in bound},{('a','female'),('b','male')})
        for text in ('女生在海边，如果下雨就撑伞，否则双手空着。',
                     '女生在海边，如果下雨，就撑伞，否则空手。'):
            with self.subTest(text=text):
                row=observe_case({'id':'variant','brief':text})
                self.assertEqual(row['strict_admission'],'confirmation')
                self.assertEqual(_verified_conditional_absences(text,row),
                                 {('a','hand.hold','umbrella'),('a','hands.state','empty')})

    def test_composite_camera_and_wardrobe_actual_fields(self):
        text='女生在街边，机位放低，镜头水平，不是红裙，是墨绿色大衣。'
        row=observe_case({'id':'composition','brief':text})
        self.assertEqual(row['strict_admission'],'ready')
        self.assertEqual({(r['predicate'],r['value']) for r in row['facts']} & {
            ('camera.height','low'),('camera.pitch','level'),('wardrobe.color','dark_green'),('wardrobe.garment','coat')}, {
            ('camera.height','low'),('camera.pitch','level'),('wardrobe.color','dark_green'),('wardrobe.garment','coat')})
        from tools.quality_semantic_gate import _verified_scalar_coverage,_verified_named_wardrobe
        for proof in row['covered']:
            verifier = _verified_named_wardrobe if proof['basis']=='actual_named_wardrobe_field' else _verified_scalar_coverage
            args=[text,proof,row['facts']]+(['ready'] if verifier is _verified_named_wardrobe else [])
            self.assertTrue(verifier(*args),proof)

    def test_standalone_gate_uses_checkout_and_reports_incomplete_not_import_error(self):
        import os
        import subprocess
        import sys
        import tempfile
        from tools.quality_semantic_gate import FROZEN_SHA256
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/'observations.json'
            source.write_text(json.dumps({'manifest_sha256':FROZEN_SHA256,'observations':[self.gallery]},ensure_ascii=False))
            environment=dict(os.environ)
            environment.pop('PYTHONPATH',None)
            run=subprocess.run([sys.executable,str(root/'tools/quality_semantic_gate.py'),'--observations',str(source)],
                               cwd=directory,env=environment,text=True,capture_output=True)
            self.assertEqual(run.returncode,1)
            report=json.loads(run.stdout)
            self.assertEqual(report['denominator'],88)
            self.assertEqual(report['counts']['pass'],6)
            self.assertEqual(report['exit_code'],1)

    def test_standalone_gate_rejects_ambiguous_observation_json(self):
        import os
        import subprocess
        import sys
        import tempfile
        from tools.quality_semantic_gate import FROZEN_SHA256
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/'observations.json'
            payload=json.dumps({'manifest_sha256':FROZEN_SHA256,'observations':[self.gallery]},ensure_ascii=False)
            # Last-key-wins would silently discard the first observation array.
            source.write_text('{"observations":[],'+payload[1:],encoding='utf-8')
            environment=dict(os.environ)
            environment.pop('PYTHONPATH',None)
            run=subprocess.run([sys.executable,str(root/'tools/quality_semantic_gate.py'),'--observations',str(source)],
                               cwd=directory,env=environment,text=True,capture_output=True)
            self.assertEqual(run.returncode,2,run.stdout[:500]+run.stderr)
            self.assertIn("duplicate key",run.stderr)
