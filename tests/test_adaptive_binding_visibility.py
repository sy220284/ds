"""Exact visible binding choices respect frame-local exclusions."""
import unittest

from ds.adaptive_parameters import recommend_parameters
from test_adaptive_parameters import cli,fixture

TRIANGLE='atl-04-75612c4f7aa2'


class AdaptiveBindingVisibilityTests(unittest.TestCase):
    def product(self):
        scene=fixture('03-product.json')
        scene['fields']['framing']['value']={'excluded':['object:umbrella']}
        scene['production']={'blocking':{'actors':{},'objects':{
            'umbrella':{'kind':'prop','label':'白色雨伞'},
            'cup':{'kind':'prop','label':'陶杯'}}}}
        return scene

    def test_actual_cli_filters_excluded_and_rejects_exact_hidden_binding(self):
        scene=self.product()
        rc,r=cli('recommend','-','--method',TRIANGLE,data=scene)
        self.assertEqual(rc,0,r)
        options=r['parameters']['vertex_subject']['binding_options']
        self.assertNotIn('umbrella',{o['id'] for o in options})
        self.assertIn('cup',{o['id'] for o in options})
        for token in ('白色雨伞','umbrella','object:umbrella'):
            r=recommend_parameters(TRIANGLE,{'vertex_subject':token,'opposite_pair':'杯沿两端'},scene=scene)
            self.assertEqual(r['status'],'disabled',r)
            self.assertTrue(any(x['code']=='ADAPTIVE_BINDING_OUTSIDE_FRAME' and x['path']=='params.vertex_subject' for x in r['reasons']))
        visible=recommend_parameters(TRIANGLE,{'vertex_subject':'陶杯','opposite_pair':'杯沿两端'},scene=scene)
        self.assertEqual(visible['status'],'ready',visible)
        unknown=recommend_parameters(TRIANGLE,{'vertex_subject':'杯把投影','opposite_pair':'杯沿两端'},scene=scene)
        self.assertEqual(unknown['status'],'ready',unknown)

    def test_visible_reflection_same_label_does_not_become_hidden(self):
        scene=self.product()
        scene['fields']['layout']={'status':'specified','value':{'anchors':[
            {'id':'umbrella-direct','label':'白色雨伞','role':'出画区域','keep':False,'box':[.02,.02,.1,.1]},
            {'id':'umbrella-reflection','label':'白色雨伞','role':'倒影','box':[.1,.4,.2,.3]},
            {'id':'cup','label':'陶杯','role':'主物件','box':[.4,.25,.3,.5]}],
            'controls':{'bindings':{'umbrella-direct':'object:umbrella','umbrella-reflection':'reflection:object:umbrella','cup':'object:cup'}}}}
        r=recommend_parameters(TRIANGLE,{},scene=scene)
        ids={o['id'] for o in r['parameters']['vertex_subject']['binding_options']}
        self.assertNotIn('umbrella',ids);self.assertNotIn('umbrella-direct',ids)
        self.assertIn('umbrella-reflection',ids)
        r=recommend_parameters(TRIANGLE,{'vertex_subject':'白色雨伞','opposite_pair':'杯沿两端'},scene=scene)
        self.assertEqual(r['status'],'ready',r)
        r=recommend_parameters(TRIANGLE,{'vertex_subject':'object:umbrella','opposite_pair':'杯沿两端'},scene=scene)
        self.assertEqual(r['status'],'disabled',r)

    def test_explicit_offscreen_subject_is_not_a_binding_option(self):
        scene=fixture('00-portrait-single.json')
        scene['fields']['framing']['value']={'subject_visibility':{'a':{'mode':'offscreen'}}}
        r=recommend_parameters(TRIANGLE,{'vertex_subject':'subject:a','opposite_pair':'窗框与书页'},scene=scene)
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ADAPTIVE_BINDING_OUTSIDE_FRAME',{x['code'] for x in r['reasons']})

    def test_anonymous_other_visible_face_not_satisfied_by_offscreen_cast(self):
        scene=fixture('01-portrait.json')
        scene['fields']['framing']['value']={'subject_visibility':{'b':{'mode':'offscreen'}}}
        mid='atl-02-1da560802298'
        params={'identity_hint':'雨衣袖口','linked_action':'递出薄册子'}
        r=recommend_parameters(mid,params,scene=scene)
        choice={x['value']:x for x in r['parameters']['remaining_face']['choices']}
        self.assertEqual(choice['只保留另一位主体可辨的表情']['status'],'disabled')
        self.assertEqual(choice['所有脸部都不入画']['status'],'ready')
        bad=recommend_parameters(mid,{**params,'remaining_face':'只保留另一位主体可辨的表情'},scene=scene)
        self.assertEqual(bad['status'],'disabled')
        scene['fields']['framing']['value']={'subject_visibility':{'a':{'mode':'partial','parts':['hands']},'b':{'mode':'partial','parts':['hands']}}}
        r=recommend_parameters(mid,{**params,'remaining_face':'只保留另一位主体可辨的表情'},scene=scene)
        self.assertEqual(r['status'],'disabled')
        scene['fields']['framing']['value']={'subject_visibility':{'a':{'mode':'partial','parts':['hands']},'b':{'mode':'partial','parts':['face']}}}
        r=recommend_parameters(mid,{**params,'remaining_face':'只保留另一位主体可辨的表情'},scene=scene)
        self.assertEqual(r['status'],'ready',r)

    def test_recommendation_prefix_limit_preserves_verified_scheme(self):
        from ds.adaptive_recommendations import recommend_methods
        scene=fixture('03-product.json')
        # Explicit append of the same plain composition method is legal under
        # legacy compose; the advisor's lower documented budget still applies.
        selections={'selections':[{'id':'atl-04-82cdb3b49e65','append':True} for _ in range(12)]}
        r=recommend_methods(scene,query='微距',selections=selections)
        self.assertEqual(r['status'],'no_available_match',r)
        self.assertEqual(len(r['selected_scheme']['recommended']['selection']['selections']),12)
        self.assertEqual(r['reasons'][0]['code'],'SCHEME_LIMIT')
        self.assertIsNone(r['preferred'])
