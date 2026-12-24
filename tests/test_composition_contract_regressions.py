"""Explicit composition facts agree across selection, geometry and delivery."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.compiler import validate_scene
from ds.composition_plan import CompositionPlanError, plan_composition
from ds.spatial import validate_spatial_relations
from test_compiler import field, make_scene
from test_layout import anchor
from test_render_layout_preflight import backend

ROOT = Path(__file__).resolve().parents[1]
THIRDS = 'atl-04-cf9e3946d821'
SYMMETRY = 'atl-04-82cdb3b49e65'
PARALLEL = 'ds-spatial-parallel-projection'
SCATTERED = 'east-scattered-viewpoints'
WANDERING = 'east-wandering-view'


def spec(*anchors):
    scene = make_scene()
    if anchors:
        scene['fields']['layout'] = field({'anchors': list(anchors)})
    return scene


def layer(identity, method, role='space', **kw):
    return {'id': identity, 'method': method, 'role': role, **kw}


def request(*layers):
    return {'layers': list(layers)}


def cli(*args, source=None):
    cp = subprocess.run([sys.executable, '-B', '-m', 'ds', *map(str, args), '--json'], cwd=ROOT,
                        input=None if source is None else json.dumps(source),
                        capture_output=True, text=True, check=False, timeout=20)
    if cp.stderr:
        raise AssertionError(cp.stderr)
    return cp.returncode, json.loads(cp.stdout)


class CompositionContractRegression(unittest.TestCase):
    def assert_blocked(self, source, plan, code):
        old = deepcopy(source)
        with self.assertRaises(CompositionPlanError) as caught:
            plan_composition(source, plan)
        self.assertIn(code, str(caught.exception.details) + caught.exception.code)
        self.assertEqual(source, old)
        authored = deepcopy(source)
        authored['fields']['composition']['value'] = {'description': '既有构图', 'plan': plan}
        rc, checked = cli('validate', '-', '--strict', '--require-coordination', source=authored)
        self.assertEqual(rc, 2, checked)
        self.assertIn(code, {row['code'] for row in checked['issues']})
        rc, compiled = cli('compile', '-', '--delivery', '--require-coordination', '--prompt-style', 'compact', source=authored)
        self.assertEqual(rc, 2, compiled)
        self.assertFalse(compiled.get('prompt'))

    def test_multiview_compatibility_across_plan_and_legacy_method_entrypoints(self):
        for projection in ('rectilinear', 'anamorphic', 'fisheye', 'orthographic', 'oblique'):
            with self.subTest(projection=projection):
                source = spec()
                source['fields']['focus'] = field({'controls': {'projection': {'model': projection}}})
                for identity, params in ((SCATTERED, {}), (WANDERING, {'projection_mode': '多视点连续空间'})):
                    if identity == SCATTERED:
                        rc, result = cli('method', 'apply', '-', identity, source=source)
                        self.assertEqual(rc, 2, result)
                        self.assertIn('EASTERN_PROJECTION_CONFLICT', json.dumps(result))
                    self.assert_blocked(source, request(layer('multi', identity, 'skeleton', params=params)), 'EASTERN_PROJECTION_CONFLICT')
                allowed = plan_composition(source, request(layer('wander', WANDERING, 'path')))
                self.assertTrue(validate_scene(allowed['scene'], strict=True)['ok'])

    def test_multiview_conflicts_with_another_overlapping_projection_layer(self):
        s = spec()
        self.assert_blocked(s, request(layer('multi', SCATTERED,'skeleton'), layer('ortho', PARALLEL)), 'EASTERN_PROJECTION_CONFLICT')
        rc, selected = cli('method','apply','-',SCATTERED, source=s)
        self.assertEqual(rc,0,selected)
        with self.assertRaises(CompositionPlanError) as caught:
            plan_composition(selected, request(layer('ortho', PARALLEL)))
        self.assertEqual(caught.exception.code, 'EASTERN_PROJECTION_CONFLICT')

    def test_distinct_local_multiview_and_fixed_projection_are_compatible(self):
        s = spec(anchor('left',[.05,.1,.3,.6]), anchor('right',[.65,.1,.3,.6]))
        planned = plan_composition(s, request(layer('multi',SCATTERED,'skeleton',scope='anchor:left'),
                                              layer('ortho',PARALLEL,scope='anchor:right')))
        self.assertTrue(validate_scene(planned['scene'])['ok'])

    def test_symmetry_cannot_move_one_anchor_but_name_another(self):
        s = spec(anchor('a',[.1,.4,.2,.2]),anchor('b',[.7,.4,.2,.2]))
        self.assert_blocked(s, request(layer('mirror',SYMMETRY,'skeleton',bindings={'subject':'anchor:a','anchor':'anchor:b'})), 'PLAN_BINDING_CONFLICT')
        self.assert_blocked(s, request(layer('mirror',SYMMETRY,'skeleton',params={'anchor':'b'},bindings={'subject':'anchor:a'})), 'PLAN_BINDING_CONFLICT')

    def test_symmetry_aliases_move_and_render_the_same_anchor(self):
        s = spec(anchor('a',[.1,.4,.2,.2]),anchor('b',[.7,.4,.2,.2]))
        for bindings in ({'subject':'anchor:a'}, {'anchor':'anchor:a'}, {'subject':['anchor:a'],'anchor':'anchor:a'}):
            with self.subTest(bindings=bindings):
                p = request(layer('mirror',SYMMETRY,'skeleton',bindings=bindings))
                preview = plan_composition(s,p)
                self.assertEqual(preview['required_moves'],['a'])
                self.assertIn('把a稳定放在轴线上',preview['layers'][0]['instruction'])
                applied = plan_composition(s,p,move=['a'],apply=True)
                self.assertEqual(applied,preview['scene'])
                self.assertEqual(applied['fields']['layout']['value']['anchors'][0]['box'],[.4,.4,.2,.2])
                self.assertTrue(validate_scene(applied,strict=True)['ok'])

    def test_stored_symmetry_subject_with_generic_legacy_default_still_validates(self):
        s=spec(anchor('a',[.4,.4,.2,.2]))
        s['fields']['composition']['value']={'description':'既有构图','plan':request(
            layer('old',SYMMETRY,'skeleton',params={'anchor':'画面最醒目的主体','axis':'垂直中轴',
                'balance':'形状、轮廓和明暗都接近'},bindings={'subject':'anchor:a'}))}
        rc,result=cli('compile','-','--delivery','--require-coordination','--prompt-style','compact',source=s)
        self.assertEqual(rc,0,result)
        self.assertIn('把a稳定放在轴线上',result['prompt'])

    def test_horizontal_symmetry_and_vertical_thirds_are_compatible(self):
        s = spec(anchor('subject',[1/3-.05,.4,.1,.2]))
        p = request(layer('horizontal',SYMMETRY,'skeleton',params={'axis':'水平中轴'},bindings={'anchor':'anchor:subject'}),
                    layer('thirds',THIRDS,'weight',bindings={'subject':'anchor:subject'}))
        preview = plan_composition(s,p)
        self.assertEqual(preview['required_moves'],[])
        self.assertTrue(validate_scene(preview['scene'],strict=True)['ok'])

    def test_local_center_and_global_thirds_can_resolve_to_the_same_coordinate(self):
        s=spec(anchor('region',[1/3-.15,.1,.3,.8]), anchor('subject',[1/3-.05,.4,.1,.2]))
        p=request(layer('thirds',THIRDS,'skeleton',bindings={'subject':'anchor:subject'}),
                  layer('local',SYMMETRY,'skeleton',scope='anchor:region',bindings={'anchor':'anchor:subject'}))
        self.assertEqual(plan_composition(s,p)['required_moves'],[])

    def test_distinct_bound_objects_may_use_different_position_rules(self):
        s = spec(anchor('facade',[.35,.1,.3,.8]),anchor('subject',[1/3-.05,.4,.1,.2]))
        p = request(layer('center',SYMMETRY,'skeleton',bindings={'anchor':'anchor:facade'}),
                    layer('thirds',THIRDS,'weight',bindings={'subject':'anchor:subject'}))
        self.assertEqual(plan_composition(s,p)['required_moves'],[])
        p['layers'][0]['bindings']['anchor']='anchor:subject'
        with self.assertRaises(CompositionPlanError) as e:
            plan_composition(s,p)
        self.assertIn('PLAN_POSITION_CONFLICT',str(e.exception.details))

    def test_orthographic_views_conflict_for_same_carrier(self):
        s = spec(anchor('building',[.2,.2,.6,.6]))
        p = request(layer('front',PARALLEL,params={'view':'正面'},bindings={'carrier':'anchor:building'}),
                    layer('top',PARALLEL,params={'view':'俯视'},bindings={'carrier':'anchor:building'}))
        self.assert_blocked(s,p,'PLAN_PROJECTION_CONFLICT')

    def test_orthographic_views_may_differ_across_nonoverlapping_local_regions(self):
        s = spec(anchor('a',[.05,.1,.3,.6]),anchor('b',[.65,.1,.3,.6]))
        p = request(layer('front',PARALLEL,params={'view':'正面'},scope='anchor:a',bindings={'carrier':'anchor:a'}),
                    layer('top',PARALLEL,params={'view':'俯视'},scope='anchor:b',bindings={'carrier':'anchor:b'}))
        self.assertTrue(validate_scene(plan_composition(s,p)['scene'])['ok'])

    def test_projection_carrier_aliases_bound_to_the_same_object_conflict(self):
        s=spec(anchor('wall',[.2,.2,.6,.6]),anchor('roof',[.3,.1,.4,.2]))
        s['fields']['layout']['value']['controls']={'bindings':{'wall':'object:building','roof':'object:building'}}
        p=request(layer('front',PARALLEL,params={'view':'正面'},bindings={'carrier':'anchor:wall'}),
                  layer('top',PARALLEL,params={'view':'俯视'},bindings={'carrier':'anchor:roof'}))
        self.assert_blocked(s,p,'PLAN_PROJECTION_CONFLICT')

    def test_singleton_geometry_alias_has_one_effective_instruction(self):
        s = spec(anchor('subject',[1/3-.05,.4,.1,.2]))
        p = request(layer('one',THIRDS,'skeleton',bindings={'subject':'anchor:subject'}),
                    layer('two',THIRDS,'weight',bindings={'subject':['anchor:subject']}))
        preview=plan_composition(s,p)
        self.assertIn('PLAN_REDUNDANT_LAYER',{i['code'] for i in preview['warnings']})
        self.assertEqual(len(preview['scene']['fields']['composition']['value']['plan']['layers']),2)
        rc,compiled=cli('compile','-','--delivery','--require-coordination','--prompt-style','compact',source=preview['scene'])
        self.assertEqual(rc,0,compiled)
        self.assertEqual(compiled['prompt'].count('把「subject」中心放在左侧纵向三分线'),1)

    def test_explicit_occlusion_union_does_not_hide_first_reading_point(self):
        face=anchor('face',[.4,.4,.2,.2],layer='background',keep=False)
        left=anchor('left',[.4,.4,.1,.2],layer='foreground',keep=False)
        right=anchor('right',[.5,.4,.1,.2],layer='foreground',keep=False)
        layout={'anchors':[face,left,right],'attention':['face'],
                'relations':[{'kind':'occludes','a':'left','b':'face'}, {'kind':'occludes','a':'right','b':'face'}]}
        s=spec();s['fields']['layout']=field(layout)
        rc,checked=cli('validate','-','--strict','--require-coordination',source=s)
        self.assertEqual(rc,2,checked)
        self.assertIn('SPATIAL_REQUIRED_BOX_COVERED',{row['code'] for row in checked['issues']})
        # Four pieces give the same coverage verdict; relation endpoints with
        # explicitly optional, non-attention targets retain their old semantics.
        quadrants=deepcopy(layout)
        quadrants.pop('attention')
        quadrants['anchors'][0]['keep']=True
        quadrants['anchors']=quadrants['anchors'][:1]+[
            anchor(name,[x,y,.1,.1],layer='foreground',keep=False)
            for name,x,y in [('q1',.4,.4),('q2',.5,.4),('q3',.4,.5),('q4',.5,.5)]]
        quadrants['relations']=[{'kind':'occludes','a':a['id'],'b':'face'} for a in quadrants['anchors'][1:]]
        self.assertIn('SPATIAL_REQUIRED_BOX_COVERED',{i['code'] for i in validate_spatial_relations(quadrants)})
        quadrants['anchors'][0]['keep']=False
        self.assertEqual(validate_spatial_relations(quadrants),[])
        # Overlapping coverage is not counted twice and a genuine opening remains.
        right['box']=[.45,.4,.1,.2]
        self.assertEqual(validate_spatial_relations(layout),[])
        # An undeclared occlusion must not be inferred from geometry alone.
        right['box']=[.5,.4,.1,.2];layout['relations'].pop()
        self.assertEqual(validate_spatial_relations(layout),[])
        # One full covering box and several adjacent boxes must behave identically.
        left['box']=[.4,.4,.2,.2]
        self.assertIn('SPATIAL_REQUIRED_BOX_COVERED',{i['code'] for i in validate_spatial_relations(layout)})

    def test_compact_does_not_allow_cropping_linked_anchors(self):
        s=spec(anchor('a',[.1,.4,.1,.2],keep=False),anchor('b',[.8,.4,.1,.2],keep=False),
               anchor('optional',[.45,.1,.1,.1],keep=False))
        s['production']={'delivery':{'count':1,'independent':True,'resolution_preset':'2K'}}
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'backend.json'
            p.write_text(json.dumps(backend(features={'regions':'conditioned'})))
            for linked in ({'attention':['a','b']}, {'relations':[{'kind':'no_overlap','a':'a','b':'b'}]}):
                with self.subTest(linked=linked):
                    value=deepcopy(s);value['fields']['layout']['value'].update(linked)
                    for style in ('full','compact'):
                        rc,result=cli('compile','-','--delivery','--require-coordination','--prompt-style',style,
                                      '--backend',p,'--layout-control','regions=required',source=value)
                        self.assertEqual(rc,0,result)
                        self.assertEqual(result['prompt'].count('可裁切'),1,result['prompt'])
                        handoff=result['render_preflight']['layout_preflight']['handoff']['regions']
                        self.assertEqual({row['id']:row['keep'] for row in handoff},{'a':True,'b':True,'optional':False})


if __name__ == '__main__':
    unittest.main()
