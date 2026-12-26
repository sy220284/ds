"""Do not invent a physical lens from a 35mm-equivalent view intention."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.methods import render_method
from ds.method_application import apply_method
from ds.core.domain_errors import OperationError
from ds.optics import camera_report
from ds.compiler import compile_scene, validate_scene
from ds.intent_planner import plan_intent
from ds.goal_claims import goal_claims
from ds.workflow import revise_scene
from ds.adaptive_recommendations import recommend_parameters
from ds.create import create_portraits
from test_method_cli import run

ROOT=Path(__file__).resolve().parents[1]
EQ='camera.equivalent_focal_mm'
ACT='camera.lens_mm'
IDS=('atl-01-f2704a9ceb23','atl-01-94cae6be74d2','atl-01-3ebfb6c88887','atl-01-de52e9d01f4b','atl-01-61d1e85d673f')
STANDARD=IDS[2]

def f(value,**extra):
    return {'status':'specified','value':value,**extra}

def portrait():
    scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
    scene['goal']='单人自然肖像，窗边'
    for key in (ACT,EQ,'camera.sensor'):
        scene['fields'].pop(key,None)
    return scene


class EquivalentFocalContract(unittest.TestCase):
    def test_all_five_methods_emit_only_equivalent_focal_write(self):
        for identity in IDS:
            with self.subTest(id=identity):
                source=portrait();before=deepcopy(source)
                r=render_method(identity)
                self.assertEqual(r['writes'],{EQ:r['parameters']['focal_mm']})
                out=apply_method(source,r,subject=None,append=False)
                self.assertEqual(out['fields'][EQ]['value'],r['parameters']['focal_mm'])
                self.assertNotIn(ACT,out['fields'])
                self.assertEqual(source,before)
                self.assertEqual(camera_report(out['fields'])['focal_length_mm'],None)
                self.assertIsNone(camera_report(out['fields'])['estimated_actual_focal_length_mm'])

    def test_known_sensor_estimate_is_never_authored_actual_and_mismatch_fails_atomic(self):
        source=portrait();source['fields']['camera.sensor']=f({'width_mm':17.3,'height_mm':13})
        r=render_method(STANDARD)
        after=apply_method(source,r,subject=None,append=False)
        report=camera_report(after['fields'])
        self.assertIsNone(report['focal_length_mm'])
        self.assertAlmostEqual(report['estimated_actual_focal_length_mm'],25,delta=.02)
        self.assertEqual(report['actual_focal_estimate_source'],'equivalent_focal_and_declared_effective_sensor')
        self.assertNotIn(ACT,after['fields'])
        self.assertEqual(report['depth_of_field']['status'],'unavailable')
        source['fields'][ACT]=f(27.5,locked=True,source='user')
        advice=recommend_parameters(STANDARD,{'background_clue':'窗边'},scene=source)
        self.assertEqual(advice['status'],'ready',advice)
        self.assertEqual(advice['recommended']['parameters']['focal_mm'],55)
        self.assertEqual(advice['recommended']['sources']['focal_mm'],'scene_derived_equivalent')
        for focal,passes in ((25,True),(50,False)):
            source['fields'][ACT]=f(focal,locked=True,source='user')
            before=deepcopy(source)
            if passes:
                selected=apply_method(source,r,subject=None,append=False)
                self.assertEqual(selected['fields'][ACT],source['fields'][ACT])
                self.assertIsNotNone(camera_report(selected['fields'])['focal_length_35mm_eq'])
            else:
                with self.assertRaises(OperationError):
                    apply_method(source,r,subject=None,append=False)
                self.assertNotEqual(recommend_parameters(STANDARD,{'background_clue':'窗边'},scene=source)['status'],'ready')
            self.assertEqual(source,before)

    def test_unknown_sensor_does_not_claim_equivalence_or_change_explicit_actual(self):
        source=portrait();source['fields'][ACT]=f(25,locked=True,source='user')
        selected=apply_method(source,render_method(STANDARD),subject=None,append=False)
        self.assertEqual(selected['fields'][ACT],source['fields'][ACT])
        report=camera_report(selected['fields'])
        self.assertIsNone(report['focal_length_35mm_eq'])
        self.assertIsNone(report['estimated_actual_focal_length_mm'])
        self.assertEqual(report['equivalence_status'],'unverified_sensor')
        self.assertEqual(report['equivalent_focal_intent_mm'],50)

    def test_natural_literals_and_goal_revision_separate_focal_domains(self):
        for literal in ('全画幅等效50mm','等效焦距：50mm','50mm等效镜头','35mm等效50mm'):
            with self.subTest(literal=literal):
                goal='一位成年女性在窗边，半身竖幅4:5，自然摄影，'+literal
                plan=plan_intent(goal,_include_choices=False)
                scene=plan['candidates'][0]['scene']
                self.assertEqual(scene['fields'][EQ]['value'],50)
                self.assertNotIn(ACT,scene['fields'])
                self.assertEqual([c.path for c in goal_claims(scene) if 'lens' in c.path or 'focal' in c.path],[EQ])
                revised=revise_scene(scene,{EQ:85})
                self.assertIn('85mm',revised['goal'])
                self.assertNotIn(ACT,revised['fields'])
        plan=plan_intent('一位成年女性在窗边，半身竖幅4:5，50mm镜头',_include_choices=False)
        self.assertEqual(plan['candidates'][0]['scene']['fields'][ACT]['value'],50)
        self.assertNotIn(EQ,plan['candidates'][0]['scene']['fields'])

    def test_linked_method_prompt_projects_view_term_and_emits_exact_number_once(self):
        from ds.render_service import prepare_render_prompt
        s=apply_method(portrait(),render_method(STANDARD),subject=None,append=False)
        prompt=prepare_render_prompt(compile_scene(s,delivery=True),'compact',None)['prompt']
        self.assertIn('标准镜头视角（全画幅等效）',prompt)
        self.assertEqual(prompt.count('全画幅等效 50 mm'),1)
        self.assertNotIn('全画幅等效焦距50毫米',prompt)

    def test_cli_compiler_and_create_keep_equivalent_intent_without_dummy_physical_focal(self):
        source=portrait();source['fields'][EQ]=f(50,source='user',locked=True)
        rc,out=run('compile','-','--delivery','--json',data=json.dumps(source,ensure_ascii=False))
        self.assertEqual(rc,0,out)
        self.assertIn('等效',out['prompt'])
        self.assertNotIn('实际焦距50',out['prompt'].replace(' ',''))
        created=create_portraits('一位成年女性在窗边，半身竖幅4:5，自然摄影，全画幅等效50mm',count=1)
        scene=created['options'][0]['scene']
        self.assertEqual(scene['fields'][EQ]['value'],50)
        self.assertNotIn(ACT,scene['fields'])
