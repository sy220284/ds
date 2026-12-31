"""The same explicit projection facts govern layered and direct method routes."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.compiler import validate_scene
from ds.composition_plan import CompositionPlanError, plan_composition
from ds.directions import apply_direction
from ds.methods import render_method
from test_compiler import field, make_scene
from test_layout import anchor

ROOT=Path(__file__).resolve().parents[1]
PARALLEL='ds-spatial-parallel-projection'
ISO='ds-spatial-isometric-projection'
OBLIQUE='ds-spatial-oblique-projection'


def cli(*args, source):
    cp=subprocess.run([sys.executable,'-B','-m','ds',*map(str,args),'--json'],cwd=ROOT,
                      input=json.dumps(source,ensure_ascii=False),text=True,capture_output=True,timeout=20)
    if cp.stderr:
        raise AssertionError(cp.stderr)
    return cp.returncode,json.loads(cp.stdout)


def scene():
    s=make_scene()
    s['fields']['focus']=field({'primary':'原主焦点','description':'原焦点描述','controls':{'focal_plane':{'mode':'normal'}}})
    s['fields']['layout']=field({'anchors':[anchor('building',[.1,.2,.3,.6]),anchor('annex',[.6,.2,.3,.6])]})
    return s


def view(method, **params):
    return {'method':method,'parameters':render_method(method,params)['parameters']}


def layer(identity, method, params=None, *, carrier='building', scope='frame'):
    return {'id':identity,'role':'space','method':method,'params':params or {},'scope':scope,
            'bindings':{'carrier':'anchor:'+carrier}}


class ProjectionViewContractTests(unittest.TestCase):
    def method(self,s,method,params,append=False):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'params.json';p.write_text(json.dumps(params,ensure_ascii=False),encoding='utf-8')
            return cli('method','apply','-',method,'--params',p,*(['--append'] if append else []),source=s)

    def compile(self,s):
        return cli('compile','-','--delivery','--require-coordination','--prompt-style','compact',source=s)

    def test_layered_same_carrier_view_parameters_cannot_compete(self):
        for first,second,p,q in ((PARALLEL,ISO,{'view':'正面'},{'rotation_deg':0}),
                                  (ISO,ISO,{'rotation_deg':0},{'rotation_deg':30}),
                                  (OBLIQUE,OBLIQUE,{'front':'正面'},{'front':'侧面'}),
                                  (OBLIQUE,OBLIQUE,{'recede_angle':35},{'recede_angle':45})):
            with self.subTest(first=first,second=second,p=p,q=q):
                s=scene();plan={'layers':[layer('one',first,p),layer('two',second,q)]}
                with self.assertRaises(CompositionPlanError) as caught:
                    plan_composition(s,plan)
                self.assertEqual(caught.exception.code,'PLAN_PROJECTION_CONFLICT')
                s['fields']['composition']['value']={'plan':plan,'description':'已有构图'}
                rc,compiled=self.compile(s)
                self.assertEqual(rc,2,compiled)
                self.assertFalse(compiled.get('prompt'))
                self.assertIn('PLAN_PROJECTION_CONFLICT',{i['code'] for i in compiled['issues']})

    def test_different_carriers_and_independent_local_views_remain_valid(self):
        s=scene()
        for params in (
            [layer('one',PARALLEL,{'view':'正面'}),layer('two',ISO,carrier='annex')],
            [layer('one',ISO,{'rotation_deg':0},scope='anchor:building'),layer('two',ISO,{'rotation_deg':30},scope='anchor:annex')],
            [layer('one',ISO,{'rotation_deg':-180}),layer('two',ISO,{'rotation_deg':180})],
        ):
            with self.subTest(layers=params):
                result=plan_composition(s,{'layers':params})['scene']
                self.assertTrue(validate_scene(result,strict=True)['ok'])

    def test_method_replace_replaces_previous_view_and_preserves_original_focus(self):
        s=scene();original=deepcopy(s)
        rc,front=self.method(s,PARALLEL,{'carrier':'同一建筑','view':'正面'})
        self.assertEqual(rc,0,front)
        self.assertEqual(s,original)
        rc,top=self.method(front,PARALLEL,{'carrier':'同一建筑','view':'俯视'})
        self.assertEqual(rc,0,top)
        focus=top['fields']['focus']['value']
        self.assertEqual(focus['primary'],'原主焦点')
        self.assertEqual(focus['description'],'原焦点描述')
        self.assertEqual(focus['controls']['focal_plane'],{'mode':'normal'})
        projection=focus['controls']['projection']
        self.assertEqual(projection['model'],'orthographic')
        self.assertEqual(projection['views'],[view(PARALLEL,carrier='同一建筑',view='俯视')])
        rc,compiled=self.compile(top)
        self.assertEqual(rc,0,compiled)
        self.assertIn('俯视正交平行投影',compiled['prompt'])
        self.assertNotIn('正面正交平行投影',compiled['prompt'])
        # Ordinary focus-method replacement may alter focus prose, not erase the typed view.
        rc,ordinary=self.method(top,'atl-09-6af9411c6431',{})
        self.assertEqual(rc,0,ordinary)
        self.assertEqual(ordinary['fields']['focus']['value']['controls']['projection'],projection)

    def test_append_rejects_competing_views_but_allows_distinct_carriers(self):
        rc,first=self.method(scene(),PARALLEL,{'carrier':'建筑甲','view':'正面'})
        self.assertEqual(rc,0,first)
        for method,params in ((PARALLEL,{'carrier':'建筑甲','view':'俯视'}),(ISO,{'carrier':'建筑甲'})):
            rc,blocked=self.method(first,method,params,append=True)
            self.assertEqual(rc,2,blocked)
            self.assertIn('SPATIAL_PROJECTION_VIEW_CONFLICT',json.dumps(blocked))
        rc,again=self.method(first,PARALLEL,{'carrier':'建筑甲','view':'正面'},append=True)
        self.assertEqual(rc,0,again)
        self.assertEqual(again['fields']['focus']['value'],first['fields']['focus']['value'])
        rc,second=self.method(first,ISO,{'carrier':'建筑乙'},append=True)
        self.assertEqual(rc,0,second)
        rc,compiled=self.compile(second)
        self.assertEqual(rc,0,compiled)
        self.assertIn('对建筑甲采用正面正交平行投影',compiled['prompt'])
        self.assertIn('对建筑乙采用等距轴测',compiled['prompt'])

    def test_typed_views_are_checked_after_direct_edits(self):
        for proj in ({'model':'orthographic','views':[view(PARALLEL,carrier='building'),view(ISO,carrier='building')]},
                     {'model':'orthographic','views':[view(ISO,rotation_deg=0),view(ISO,rotation_deg=15)]},
                     {'model':'rectilinear','views':[view(ISO)]},
                     {'model':'orthographic','views':[{'method':ISO,'parameters':{'rotation_deg':'invalid'}}]}):
            s=scene();s['fields']['focus']['value']['controls']['projection']=proj
            rc,checked=cli('validate','-','--strict','--require-coordination',source=s)
            self.assertEqual(rc,2,checked)
            self.assertTrue(any(row['code'].startswith('SPATIAL_PROJECTION') for row in checked['issues']),checked)

    def test_method_and_plan_conflicts_checked_in_both_orders(self):
        s=scene();rc,first=self.method(s,PARALLEL,{'carrier':'building','view':'正面'})
        self.assertEqual(rc,0,first)
        with self.assertRaises(CompositionPlanError) as caught:
            plan_composition(first,{'layers':[layer('iso',ISO)]})
        self.assertEqual(caught.exception.code,'PLAN_PROJECTION_CONFLICT')
        planned=plan_composition(s,{'layers':[layer('iso',ISO)]})['scene']
        rc,blocked=self.method(planned,PARALLEL,{'carrier':'building','view':'正面'})
        self.assertEqual(rc,2,blocked)
        self.assertIn('PLAN_PROJECTION_CONFLICT',json.dumps(blocked))
        rc,allowed=self.method(planned,PARALLEL,{'carrier':'annex','view':'正面'})
        self.assertEqual(rc,0,allowed)

    def test_legacy_method_description_is_not_guessed_or_silently_reapplied(self):
        s=scene()
        old=render_method(PARALLEL,{'carrier':'建筑甲','view':'正面'})['instruction']
        focus=s['fields']['focus'];focus['source']='method:'+PARALLEL
        focus['value']['description']='原焦点描述；'+old
        focus['value']['controls']['projection']={'model':'orthographic'}
        rc,compiled=self.compile(s)
        self.assertEqual(rc,0,compiled)
        self.assertIn(old,compiled['prompt'])
        rc,blocked=self.method(s,PARALLEL,{'carrier':'建筑甲','view':'俯视'})
        self.assertEqual(rc,2,blocked)
        self.assertIn('SPATIAL_PROJECTION_REVIEW_REQUIRED',json.dumps(blocked))

    def test_direction_with_same_model_does_not_discard_existing_typed_views(self):
        focus={'controls':{'projection':{'model':'orthographic','views':[view(ISO,carrier='building')]}}}
        fields=apply_direction({'direction':'isometric-diorama','fields':{'focus':field(focus)}})['fields']
        self.assertEqual(fields['focus']['value']['controls']['projection'],focus['controls']['projection'])


if __name__=='__main__':unittest.main()
