"""Advisories use authored relations; no image-quality prediction."""
import unittest
from ds.decision_engine import design, validate
from ds.decision_catalog import catalog


class JointDiagnostics(unittest.TestCase):
    def check(self, req):
        out=design(req)
        self.assertIn(out['status'],{'valid','conditional'},out)
        plan=out['options'][0]
        self.assertEqual(validate(plan),plan['validation'])
        self.assertEqual(plan['author_brief'],req)
        return plan['validation']['issues']

    def test_author_mix_diagnoses_only_comparable_explicit_dominant_targets(self):
        req={'techniques':['single-focus'],'relations':{
            'attention_mix':{'contrast':2,'sharpness':1},
            'regions':[
                {'id':'main','role':'primary','attention':{'contrast':.4,'sharpness':.6}},
                {'id':'secondary','role':'support','attention':{'contrast':.8,'sharpness':.9}},
                {'id':'small','role':'support','parent':'main','attention':{'contrast':1,'sharpness':1}},
                {'id':'unknown','role':'quiet','attention':{'contrast':1}}]}}
        items=[x for x in self.check(req) if x['code']=='ATTENTION_MIX_COMPETITION']
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['severity'],'warning')
        self.assertIn('secondary',items[0]['message'])
        self.assertIn('main',items[0]['message'])
        self.assertNotIn('small',items[0]['message'])
        req['techniques']=['dual-focus']
        self.assertNotIn('ATTENTION_MIX_COMPETITION',{x['code'] for x in self.check(req)})
        req['techniques']=['single-focus']
        del req['relations']['attention_mix']
        self.assertNotIn('ATTENTION_MIX_COMPETITION',{x['code'] for x in self.check(req)})

    def test_existing_weight_warning_is_not_duplicated(self):
        req={'techniques':['single-focus'],'relations':{
            'attention_mix':{'contrast':1},'regions':[
                {'id':'P','role':'primary','weight':1,'attention':{'contrast':.2}},
                {'id':'B','role':'support','weight':2,'attention':{'contrast':.8}}]}}
        codes={x['code'] for x in self.check(req)}
        self.assertIn('VISUAL_WEIGHT_COMPETITION',codes)
        self.assertNotIn('ATTENTION_MIX_COMPETITION',codes)

    def test_explicit_sharp_target_uses_known_defocus_without_numeric_alias(self):
        req={'techniques':['selective-focus'],'relations':{
            'optics':{'focal_mm':50,'focus_m':1,'f_number':2,'circle_mm':.03},
            'regions':[{'id':'P','role':'primary','focus':'sharp','space':{'distance_m':5}}]}}
        x=[i for i in self.check(req) if i['code']=='FOCUS_TARGET_NOTE']
        self.assertEqual(len(x),1)
        self.assertEqual(x[0]['severity'],'warning')
        self.assertEqual(x[0]['path'],'relations.regions.P.focus')
        req['relations']['regions'][0]['focus']='soft'
        self.assertNotIn('FOCUS_TARGET_NOTE',{x['code'] for x in self.check(req)})
        del req['relations']['optics']['circle_mm']
        req['relations']['regions'][0]['focus']='sharp'
        self.assertNotIn('FOCUS_TARGET_NOTE',{x['code'] for x in self.check(req)})

    def test_explicit_microtexture_can_be_smaller_than_defocus(self):
        req={'techniques':['selective-focus'],'relations':{
            'optics':{'focal_mm':50,'focus_m':1,'f_number':2,'circle_mm':2},
            'regions':[{'id':'P','role':'primary','focus':'sharp','space':{'distance_m':5},
                        'surface':{'texture':True,'texture_period_mm':.2,'texture_contrast':.9}}]}}
        items=[x for x in self.check(req) if x['code']=='TEXTURE_FOCUS_NOTE']
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['severity'],'warning')
        # Artistic soft focus, absent visible contrast, or unavailable optics
        # cannot establish this advisory.
        req['relations']['regions'][0]['focus']='soft'
        self.assertNotIn('TEXTURE_FOCUS_NOTE',{x['code'] for x in self.check(req)})
        req['relations']['regions'][0]['focus']='sharp'
        req['relations']['regions'][0]['surface']['texture_contrast']=0
        self.assertNotIn('TEXTURE_FOCUS_NOTE',{x['code'] for x in self.check(req)})
        req['relations']['regions'][0]['surface']['texture_contrast']=.9
        req['constraints']={'projection':'orthographic'}
        self.assertNotIn('TEXTURE_FOCUS_NOTE',{x['code'] for x in self.check(req)})

    def test_texture_diagnostics_skip_incomparable_distance_or_existing_defocus_warning(self):
        req={'techniques':['selective-focus'],'relations':{
            'optics':{'focal_mm':50,'focus_m':1,'f_number':2,'circle_mm':2},
            'regions':[{'id':'P','role':'primary','focus':'sharp','space':{'distance_m':5},
                        'focus_detail':{'optical_distance_m':6},
                        'surface':{'texture':True,'texture_period_mm':.2,'texture_contrast':.9}}]}}
        self.assertNotIn('TEXTURE_FOCUS_NOTE',{x['code'] for x in self.check(req)})
        del req['relations']['regions'][0]['focus_detail']
        req['relations']['optics']['circle_mm']=.03
        codes={x['code'] for x in self.check(req)}
        self.assertIn('FOCUS_TARGET_NOTE',codes)
        self.assertNotIn('TEXTURE_FOCUS_NOTE',codes)

    def test_path_warning_points_to_specific_link(self):
        req={'techniques':['leading-lines'],'relations':{'regions':[
            {'id':'main','role':'primary','box':[.4,.4,.3,.3]},
            {'id':'entry','role':'support','box':[0,0,.2,.2]}],
            'links':[{'from':'entry','to':'main','kind':'leads-to','points':[[.1,.1],[.2,.2]]}]}}
        item=next(x for x in self.check(req) if x['code']=='PATH_ENDPOINT_NOTE')
        self.assertEqual(item['path'],'relations.links.0')
        self.assertIn('entry',item['message'])
        self.assertIn('main',item['message'])

    def test_catalog_composition_responsibilities_distinguish_roles(self):
        rows=catalog('composition')
        roles={u['role'] for r in rows for u in r['uses']}
        self.assertTrue({'anchor','balance','space','path','skeleton','frame','separation','rhythm'}<=roles)
        self.assertEqual(catalog(identity='leading-lines')[0]['uses'][0]['role'],'path')
        self.assertEqual(catalog(identity='side-light')[0]['uses'][0]['role'],'key_direction')
