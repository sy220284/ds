"""Scene-aware recommendation checks the real apply and frame projection paths."""
from copy import deepcopy
import unittest

from test_adaptive_parameters import cli, fixture
from ds.adaptive_parameters import recommend_parameters
from ds.methods import method_schema, render_method
from ds.cli import _apply_method

MACRO='atl-01-39129af7e1ef'
PORTRAIT='atl-01-de52e9d01f4b'
LENS='atl-01-3ebfb6c88887'
EYES='ds-28-eye-shape'
PARALLEL='ds-spatial-parallel-projection'
OBLIQUE='ds-spatial-oblique-projection'
ZOOM='atl-10-9e6897e37d8e'


class AdaptiveContextTests(unittest.TestCase):
    def test_actorless_candidates_from_actual_cli(self):
        product=fixture('03-product.json')
        code,res=cli('recommend','-','--query','中长焦人像',data=product)
        self.assertEqual(code,0,res)
        self.assertFalse(res['results'])
        self.assertTrue(any(x['id']==PORTRAIT and x['status']=='disabled' for x in res['disabled']))
        code,res=cli('recommend','-','--query','微距',data=product)
        self.assertEqual(code,0,res)
        self.assertEqual(res['results'][0]['id'],MACRO)
        self.assertEqual(res['results'][0]['status'],'ready')
        self.assertFalse(res['applied'])

    def test_projection_scope_and_preview(self):
        product=fixture('03-product.json')
        product['fields']['style']['value']={'scope':'whole_frame','render_medium':'3d','description':'三维模型'}
        del product['fields']['camera.lens_mm']
        product=_apply_method(product,render_method(PARALLEL,{'carrier':'陶杯模型'}),subject=None,append=False)
        before=deepcopy(product)
        for mid,code in ((LENS,'ADAPTIVE_PROJECTION_LENS_UNSUITABLE'),(OBLIQUE,'SPATIAL_PROJECTION_CONFLICT')):
            r=recommend_parameters(mid,{},scene=product)
            self.assertEqual(r['status'],'disabled',r)
            self.assertIn(code,{x['code'] for x in r['reasons']})
        r=recommend_parameters(PARALLEL,{'carrier':'陶杯模型'},scene=product)
        self.assertEqual(r['status'],'ready',r)
        self.assertEqual(r['recommended']['preview']['validation'],'canonical_apply')
        self.assertEqual(product,before)
        scoped=fixture('03-product.json')
        scoped['fields']['style']['value']={'scope':'whole_frame','render_medium':'photography','description':'实拍'}
        r=recommend_parameters(OBLIQUE,{},scene=scoped)
        self.assertEqual(r['status'],'disabled')
        self.assertIn('SPATIAL_PROJECTION_MEDIUM_CONFLICT',{x['code'] for x in r['reasons']})

    def test_frame_visibility_and_sparse_lock_options(self):
        scene=fixture('00-portrait-single.json')
        value=method_schema(EYES)['params']['outline']['default']
        scene['fields']['framing']['value']={'subject_visibility':{'a':{'mode':'partial','parts':['hands']}}}
        before=deepcopy(scene)
        hidden=recommend_parameters(EYES,{'outline':value},scene=scene,subject='a')
        self.assertEqual(hidden['status'],'disabled',hidden)
        self.assertIn('ADAPTIVE_OUTSIDE_FRAME_SCOPE',{x['code'] for x in hidden['reasons']})
        no_op=recommend_parameters(EYES,{},scene=scene,subject='a')
        self.assertEqual(no_op['recommended']['parameters'],{})
        self.assertEqual(no_op['parameters']['outline']['available'],[])
        self.assertEqual(scene,before)
        scene['fields']['framing']['value']={'subject_visibility':{'a':{'mode':'partial','parts':['eyes']}}}
        visible=recommend_parameters(EYES,{'outline':value},scene=scene,subject='a')
        self.assertEqual(visible['status'],'ready',visible)
        self.assertIn('subjects.a.eye_shape',visible['recommended']['preview']['changed_fields'])
        scene['fields']['subjects.a.appearance']['locked']=True
        locked=recommend_parameters(EYES,{},scene=scene,subject='a')
        self.assertEqual(locked['recommended']['parameters'],{})
        self.assertEqual(locked['parameters']['outline']['available'],[])
        self.assertTrue(all(any(r['code']=='locked_field' and r['related_path']=='subjects.a.appearance' for r in x['reasons']) for x in locked['parameters']['outline']['choices']))

    def test_capture_uses_authored_value_and_explicit_conflict(self):
        base=fixture('03-product.json')
        base['fields']['motion']={'status':'specified','value':{'description':'中心辐射','controls':{'capture':{'shutter_seconds':0.37,'motion_intent':'motion_blur'}}}}
        original=deepcopy(base)
        r=recommend_parameters(ZOOM,{'anchor':'杯口中心亮点'},scene=base)
        self.assertEqual(r['status'],'ready',r)
        self.assertAlmostEqual(r['recommended']['parameters']['shutter'],0.37)
        self.assertEqual(r['recommended']['sources']['shutter'],'scene_authored')
        blocked=recommend_parameters(ZOOM,{'shutter':0.25},scene=base)
        self.assertEqual(blocked['status'],'disabled',blocked)
        self.assertIn('CAPTURE_METHOD_CONFLICT',{x['code'] for x in blocked['reasons']})
        self.assertEqual(blocked['selected'],{'shutter':0.25})
        self.assertEqual(base,original)

    def test_locked_numeric_row_retains_proof(self):
        base=fixture('03-product.json')
        base['fields']['camera.equivalent_focal_mm']={'status':'specified','value':50,'locked':True}
        r=recommend_parameters(LENS,{},scene=base)
        self.assertEqual(r['status'],'disabled')
        self.assertEqual(r['parameters']['distance_m']['range_status'],'disabled')
        self.assertIn('locked_field',{x['code'] for x in r['parameters']['distance_m']['reasons']})
