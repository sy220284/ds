"""Single-frame composition should add intent, not contradictory or duplicate scaffolding."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.composition_plan import CompositionPlanError, plan_composition
from ds.compiler import compile_scene, validate_scene

ROOT = Path(__file__).resolve().parents[1]


def source():
    return json.loads((ROOT / 'examples/16-layered-composition-scene.json').read_text())


def layer(identity, method, role='space', **kw):
    return {'id':identity,'method':method,'role':role,'params':{},'scope':'frame','bindings':{},**kw}


def foreground_scene():
    s=source()
    s['fields']['layout']['value']['anchors'] += [
        {'id':'near-net','label':'近侧渔网边缘','box':[.01,.1,.05,.5],'layer':'foreground','role':'前景边缘'},
        {'id':'far-net','label':'较远的渔网边缘','box':[.08,.1,.05,.4],'layer':'foreground','role':'前景边缘'},
    ]
    return s


def foreground(*anchors, count=2):
    return {'layers':[layer('nets','ds-spatial-layered-foreground','frame',
        params={'layers':count},bindings={'carriers':['anchor:'+a for a in anchors]})]}


class CompositionUsabilityTests(unittest.TestCase):
    def test_public_example_compiles_staircase_without_previous_scene(self):
        s=source(); p=json.loads((ROOT/'examples/17-layered-composition-plan.json').read_text())
        result=plan_composition(s,p,apply=True,move=['tpl-stair-person'])
        prompt=compile_scene(result)['prompt']
        for stale in ('书页','停下阅读','木桌','窗外','纸页','前景层'):
            self.assertNotIn(stale,prompt)
        self.assertIn('石质旋梯',prompt)
        self.assertEqual(len(p['layers']),2)
        self.assertTrue(validate_scene(result,strict=True)['ok'])

    def test_foreground_cannot_relabel_mid_and_background(self):
        with self.assertRaises(CompositionPlanError) as cm:
            plan_composition(source(),foreground('tpl-stair-upper','tpl-stair-landing'))
        self.assertEqual(cm.exception.code,'PLAN_DEPTH_BINDING')
        self.assertGreaterEqual(len(cm.exception.details['conflicts']),2)

    def test_foreground_count_matches_distinct_bound_carriers(self):
        with self.assertRaises(CompositionPlanError) as cm:
            plan_composition(foreground_scene(),foreground('near-net','far-net',count=3))
        self.assertEqual(cm.exception.code,'PLAN_CARRIER_COUNT')

    def test_explicit_far_to_near_order_rejected_not_silently_reordered(self):
        s=foreground_scene(); before=deepcopy(s)
        with self.assertRaises(CompositionPlanError) as cm:
            plan_composition(s,foreground('tpl-stair-upper','tpl-stair-landing'))
        self.assertIn('PLAN_DEPTH_ORDER',[i['code'] for i in cm.exception.details['conflicts']])
        self.assertEqual(s,before)

    def test_foreground_order_can_be_valid_without_geometry_claims(self):
        result=plan_composition(foreground_scene(),foreground('near-net','far-net'))
        self.assertEqual(result['actual_image'],'not_inspected')
        self.assertFalse(any(i['code'].startswith('PLAN_DEPTH') for i in result.get('warnings',[])))

    def test_single_group_carrier_does_not_claim_verified_layer_count(self):
        p=foreground('near-net','far-net',count=3)
        p['layers'][0]['bindings']['carriers']='anchor:near-net'
        result=plan_composition(foreground_scene(),p)
        self.assertIn('PLAN_CARRIER_GROUP_REVIEW',[i['code'] for i in result['warnings']])

    def test_group_binding_still_cannot_turn_background_into_foreground(self):
        p=foreground('near-net','far-net',count=3)
        p['layers'][0]['bindings']['carriers']='anchor:tpl-stair-upper'
        with self.assertRaises(CompositionPlanError) as cm:plan_composition(source(),p)
        self.assertEqual(cm.exception.code,'PLAN_DEPTH_BINDING')

    def test_deep_space_binding_order_matches_explicit_layers(self):
        s=foreground_scene()
        p={'layers':[layer('depth','ds-spatial-deep-space',bindings={'carriers':[
            'anchor:tpl-stair-upper','anchor:tpl-stair-person','anchor:near-net']})]}
        with self.assertRaises(CompositionPlanError) as cm:plan_composition(s,p)
        self.assertEqual(cm.exception.code,'PLAN_DEPTH_BINDING')

    def test_unknown_carrier_depth_is_review_not_invented(self):
        s=foreground_scene()
        del s['fields']['layout']['value']['anchors'][-1]['layer']
        result=plan_composition(s,foreground('near-net','far-net'))
        self.assertIn('PLAN_DEPTH_UNSPECIFIED',[i['code'] for i in result['warnings']])
        self.assertNotIn('layer',s['fields']['layout']['value']['anchors'][-1])

    def test_all_independent_conflicts_are_reported(self):
        p={'layers':[
            layer('center','atl-04-82cdb3b49e65','skeleton'),
            layer('offset','pattern-off-axis','path'),
            layer('ortho','ds-spatial-parallel-projection'),
            layer('oblique','ds-spatial-oblique-projection'),
        ]}
        with self.assertRaises(CompositionPlanError) as cm:plan_composition(source(),p)
        self.assertEqual(cm.exception.code,'PLAN_ALIGNMENT_CONFLICT')
        codes={i['code'] for i in cm.exception.details['conflicts']}
        self.assertIn('PLAN_ALIGNMENT_CONFLICT',codes);self.assertIn('PLAN_PROJECTION_CONFLICT',codes)

    def test_validator_returns_all_authored_conflicts(self):
        s=source()
        s['fields']['composition']['value']['plan']={'layers':[
            layer('center','atl-04-82cdb3b49e65','skeleton'),layer('offset','pattern-off-axis','path'),
            layer('ortho','ds-spatial-parallel-projection'),layer('oblique','ds-spatial-oblique-projection')]}
        result=validate_scene(s)
        codes={i['code'] for i in result['issues']}
        self.assertIn('PLAN_ALIGNMENT_CONFLICT',codes);self.assertIn('PLAN_PROJECTION_CONFLICT',codes)

    def test_equivalent_instruction_keeps_records_but_compiles_once(self):
        p={'layers':[layer('air','atl-04-61232d8de576','weight'),layer('air-copy','atl-04-61232d8de576','path')]}
        result=plan_composition(source(),p)
        self.assertIn('PLAN_REDUNDANT_LAYER',[i['code'] for i in result['warnings']])
        self.assertEqual(len(result['scene']['fields']['composition']['value']['plan']['layers']),2)
        prompt=compile_scene(result['scene'])['prompt']
        self.assertEqual(prompt.count(result['layers'][0]['instruction']),1)

    def test_seaside_elder_two_complementary_layers_real_cli(self):
        s=source()
        s['goal']='一位65岁虚构老人坐在海边木凳修补渔网，左侧海面留白。'
        s.pop('production',None)
        values={
            'scene':'清晨海边的木凳、渔网与平静海面，单人',
            'aspect_ratio':'16:9','palette':'蓝灰海面与暖棕木凳','light':'清晨柔和侧光',
            'material':'木质凳、棉布衣物与渔网','texture':'木纹、织纹与网结',
            'camera.angle':'平视老人','camera.lens_mm':35,
            'subjects.a.appearance':'65岁银发老人，颧骨清楚，面部有自然纹理',
            'subjects.a.hair':'银灰短发','subjects.a.clothing':'浅灰棉布衬衣和深灰长裤',
            'subjects.a.pose':'坐在木凳上修补渔网，双手分工托网与补结',
            'subjects.a.expression':'微笑看着手中的网眼',
            'subjects.a.gaze':{'target':'手中网眼'},
            'composition':'右侧老人、左侧平静海面，前景少量渔网',
            'framing':'横幅完整人物与木凳，脚和网都可见',
            'layout':{'anchors':[
                {'id':'elder','label':'修网老人','box':[2/3-.1,.25,.2,.65],
                 'role':'主要人物','subject':'a','layer':'midground'},
                {'id':'net','label':'少量前景渔网','box':[.1,.8,.25,.15],
                 'role':'低对比前景','layer':'foreground'}]},
        }
        for key,value in values.items():s['fields'][key]={'status':'specified','value':value}
        p={'layers':[
            layer('main','atl-04-cf9e3946d821','skeleton',params={'subject_line':'右侧纵向三分线','minor_clue':'已有渔网'},bindings={'subject':'anchor:elder'}),
            layer('air','atl-04-61232d8de576','weight',params={'empty_surface':'低对比的水面','anchor_position':'画面右下','empty_share_pct':55}),
        ]}
        with tempfile.TemporaryDirectory() as d:
            scene_path=Path(d)/'scene.json';plan_path=Path(d)/'plan.json';out=Path(d)/'out.json'
            scene_path.write_text(json.dumps(s));plan_path.write_text(json.dumps(p))
            def cli(*args):
                proc=subprocess.run([sys.executable,'-m','ds',*args,'--json'],cwd=ROOT,capture_output=True,text=True)
                self.assertEqual(proc.returncode,0,proc.stdout)
                return json.loads(proc.stdout)
            preview=cli('composition-plan','preview',str(scene_path),'--plan',str(plan_path),'--summary')
            self.assertEqual(preview['required_moves'],[])
            applied=cli('composition-plan','apply',str(scene_path),'--plan',str(plan_path))
            out.write_text(json.dumps(applied))
            self.assertTrue(cli('validate',str(out),'--strict')['ok'])
            prompt=cli('compile',str(out))['prompt']
            for phrase in ('老人','修补渔网','蓝灰','右侧纵向三分线'):self.assertIn(phrase,prompt)
            for stale in ('旋梯','书页','窗外','tpl-stair'):self.assertNotIn(stale,prompt)
            self.assertEqual(s,json.loads(scene_path.read_text()))

    def test_product_soft_light_public_apply_and_compile(self):
        with tempfile.TemporaryDirectory() as d:
            proc=subprocess.run([sys.executable,'-m','ds','method','apply','examples/03-product.json',
                'atl-05-64180b8145da','--json'],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stdout)
            result=json.loads(proc.stdout)
            p=Path(d)/'product.json';p.write_text(json.dumps(result.get('scene',result)))
            proc=subprocess.run([sys.executable,'-m','ds','compile',str(p),'--json'],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stdout)
            prompt=json.loads(proc.stdout)['prompt']
            for word in ('眼球','脸颊','鼻翼','眼窝'):self.assertNotIn(word,prompt)

    def test_generic_soft_light_does_not_invent_person_features(self):
        from ds.methods import render_method
        result=render_method('atl-05-64180b8145da')
        text=json.dumps(result,ensure_ascii=False)
        for word in ('眼球','脸颊','鼻翼','眼窝','视线'):self.assertNotIn(word,text)
        self.assertIn('42°',result['instruction'])

    def test_summary_cli_exposes_every_move_and_warning_without_full_scene(self):
        proc=subprocess.run([sys.executable,'-m','ds','composition-plan','preview',
            'examples/16-layered-composition-scene.json','--plan','examples/17-layered-composition-plan.json',
            '--summary','--json'],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stdout)
        result=json.loads(proc.stdout)
        self.assertNotIn('scene',result)
        self.assertEqual(result['required_moves'],['tpl-stair-person'])
        self.assertTrue(result['changed_paths'])
        self.assertIn('warnings',result)
        self.assertEqual(result['actual_image'],'not_inspected')

if __name__=='__main__':unittest.main()
