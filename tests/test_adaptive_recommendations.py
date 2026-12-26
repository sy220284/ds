"""Whole-scheme replay and evidence-ordered recommendations."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_adaptive_parameters import cli, fixture
from ds.adaptive_parameters import recommend_parameters
from ds.adaptive_recommendations import recommend_methods
from ds.cli import _compose_methods
from ds.methods import render_method

STANDARD='atl-01-3ebfb6c88887'
MACRO='atl-01-39129af7e1ef'
GRID='atl-04-82cdb3b49e65'


class AdaptiveRecommendationTests(unittest.TestCase):
    def test_authored_numeric_link_preferred_but_selected_wins(self):
        scene=fixture('00-portrait-single.json')
        scene['fields']['camera.equivalent_focal_mm']={'status':'specified','value':55}
        r=recommend_parameters(STANDARD,{'background_clue':'浅木桌'},scene=scene)
        self.assertEqual(r['recommended']['parameters']['focal_mm'],55)
        self.assertEqual(r['recommended']['sources']['focal_mm'],'scene_authored')
        self.assertEqual(r['catalog_baseline']['parameters']['focal_mm'],50)
        self.assertEqual(r['catalog_baseline']['status'],'ready')
        self.assertTrue(any(c['path']=='camera.equivalent_focal_mm' and c['after']['value']==50 for c in r['catalog_baseline']['preview']['changes']))
        selected=recommend_parameters(STANDARD,{'focal_mm':52,'background_clue':'浅木桌'},scene=scene)
        self.assertEqual(selected['recommended']['parameters']['focal_mm'],52)
        self.assertEqual(selected['catalog_baseline']['parameters']['focal_mm'],52)

    def test_ranking_is_deterministic_and_not_aesthetic_measurement(self):
        scene=fixture('00-portrait-single.json')
        scene['fields']['camera.equivalent_focal_mm']={'status':'specified','value':55}
        scene['fields']['layout']={'status':'specified','value':{'anchors':[
            {'id':'table','label':'浅木桌','role':'环境线索','layer':'background','box':[.1,.6,.4,.2]}]}}
        report=recommend_methods(scene,dimension='等效焦距')
        self.assertEqual(report,recommend_methods(scene,dimension='camera.equivalent_focal_mm',limit=6) | {'dimension':'等效焦距'})
        self.assertEqual(report['preferred']['id'],STANDARD)
        self.assertLessEqual(len(report['alternatives']),2)
        self.assertEqual(report['ranking']['actual_image'],'not_inspected')
        self.assertEqual(report['preferred']['preference']['aesthetic_evidence']['status'],'conditional')
        self.assertTrue(all(row['status']!='disabled' for row in report['results']))
        self.assertTrue(all(row['status']=='disabled' for row in report['disabled']))

    def test_whole_scheme_atomic_replay_cli_and_reject_overlap(self):
        scene=fixture('03-product.json');before=deepcopy(scene)
        with tempfile.TemporaryDirectory() as d:
            choices=Path(d)/'selections.json'
            choices.write_text(json.dumps({'selections':[{'id':MACRO},{'id':GRID}]}))
            rc,r=cli('recommend','-','--selections',choices,data=scene)
            self.assertEqual(rc,0,r);self.assertEqual(r['status'],'ready',r)
            witness=r['recommended']['selection']
            result=_compose_methods(scene,witness,render_method)
            out=Path(d)/'witness.json';out.write_text(json.dumps(witness))
            self.assertEqual(cli('method','compose','-','--selections',out,data=scene),(0,result))
            self.assertEqual(scene,before)
            choices.write_text(json.dumps({'selections':[{'id':MACRO},{'id':MACRO}]}))
            rc,r=cli('recommend','-','--selections',choices,data=scene)
            self.assertEqual(rc,0,r);self.assertEqual(r['status'],'disabled',r)
            self.assertIn('method_compose_overlap',{x['code'] for x in r['reasons']})
            self.assertIsNone(r['recommended'])
            choices.write_text(json.dumps({'selections':[{'id':MACRO}]}))
            rc,r=cli('recommend','-','--selections',choices,'--query','微距',data=scene)
            self.assertEqual(rc,0,r)
            self.assertTrue(any(x['id']==MACRO and x['status']=='disabled' for x in r['disabled']))
            self.assertFalse(r['applied'])

    def test_profiles_and_context_evidence_not_guessing_roles(self):
        from ds.adaptive_recommendations import recommend_scheme
        two=fixture('01-portrait.json')
        mid='atl-16-06aa60028f92'
        unknown=recommend_scheme(two,{'selections':[{'id':mid}]})
        self.assertEqual(unknown['status'],'conditional',unknown)
        bound=recommend_scheme(two,{'selections':[{'id':mid,'params':{'actor_a':'a','actor_b':'b'}}]})
        self.assertEqual(bound['status'],'ready',bound)
        self.assertEqual(bound['context']['actor_count'],2)
        one=fixture('00-portrait-single.json')
        blocked=recommend_scheme(one,{'selections':[{'id':mid}]})
        self.assertEqual(blocked['status'],'disabled',blocked)
        scene=fixture('02-scene.json')
        r=recommend_methods(scene,query='三分法')
        self.assertEqual(r['context']['profile'],'scene')
        self.assertEqual(r['context']['actor_count'],0)

    def test_catalog_examples_require_binding_not_inventing_people(self):
        product=fixture('03-product.json')
        triangle='atl-04-75612c4f7aa2'
        r=recommend_parameters(triangle,{},scene=product)
        self.assertEqual(r['status'],'conditional',r)
        self.assertIn('CATALOG_BINDING_REQUIRED',{x['code'] for x in r['reasons']})
        explicit={'vertex_subject':'陶杯杯把','opposite_pair':'杯沿左端与杯底右端'}
        ready=recommend_parameters(triangle,explicit,scene=product)
        self.assertEqual(ready['status'],'ready',ready)
        self.assertEqual(ready['recommended']['parameters']['vertex_subject'],explicit['vertex_subject'])
        code,search=cli('recommend','-','--dimension','构图',data=product)
        self.assertEqual(code,0,search)
        self.assertFalse(any(row['id']==triangle and row['status']=='ready' for row in search['results']))
        self.assertGreater(search['binding_coverage']['requires_confirmation'],0)

    def test_actor_enum_restricted_and_typed_object_options(self):
        product=fixture('03-product.json')
        product['fields']['layout']={'status':'specified','value':{'anchors':[
            {'id':'rim','label':'陶杯杯沿','role':'主物件','box':[.2,.2,.4,.12]},
            {'id':'handle','label':'杯把','role':'细节','box':[.6,.45,.2,.3]}]}}
        r=recommend_parameters('atl-04-75612c4f7aa2',{},scene=product)
        options=r['parameters']['vertex_subject']['binding_options']
        self.assertTrue(any(o['id']=='rim' and o['label']=='陶杯杯沿' and o['source'].startswith('fields.layout') for o in options))
        roll=recommend_parameters('atl-13-0682a44c0bc4',{},scene=product)
        self.assertEqual(roll['status'],'ready',roll)
        self.assertEqual(roll['recommended']['parameters']['anchor'],'主体物件中心')
        actor=next(c for c in roll['parameters']['anchor']['choices'] if c['value']=='人物头肩所在区域')
        self.assertEqual(actor['status'],'disabled')

    def test_capture_reference_outside_method_domain_proven_disabled(self):
        product=fixture('03-product.json')
        product['production']={'capture':{'shutter_seconds':1/800,'motion_intent':'motion_blur'}}
        r=recommend_parameters('atl-10-fea310b59005',{},scene=product)
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('CAPTURE_METHOD_CONFLICT',{x['code'] for x in r['reasons']})
        self.assertEqual(r['parameters']['speed']['range_status'],'disabled')
        product['production']['capture']['motion_intent']='freeze'
        r=recommend_parameters('atl-10-9da784553e1d',{'phase':'杯沿液滴脱离时','zone':'杯口上方','tip':'液滴边缘'},scene=product)
        self.assertEqual(r['recommended']['parameters']['speed'],800)
        self.assertEqual(r['status'],'ready')
