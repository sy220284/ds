"""Regression: contextual intent, feasibility and local ownership are distinct."""
import unittest
from ds.decision_engine import design, validate


def option(req):
    report=design(req)
    if report['status']=='invalid':
        raise AssertionError(report)
    result=report['options'][0]
    assert validate(result)['status']==report['status']
    return result

class JointPlanning(unittest.TestCase):
    def test_unlocked_size_uses_enclosing_space_not_maximum_capacity(self):
        req={'aspect_ratio':'9:16','techniques':['centered','frame-within'],
             'relations':{'regions':[
                {'id':'frame','role':'support','box':[.22,.18,.56,.64]},
                {'id':'p','role':'primary','parent':'frame','shape_ratio':.42},
                {'id':'detail','role':'support','parent':'p','box':[.42,.2,.16,.09]}],
                'links':[{'from':'frame','to':'p','kind':'frames'}]}}
        r=option(req);b=r['relations']['geometry']['primary_box']
        self.assertLess(b[3],.64-1e-6)
        self.assertGreater(b[3],.45)
        self.assertLessEqual(b[1],.2+1e-8)
        self.assertGreaterEqual(b[1]+b[3],.29-1e-8)
        req['constraints']={'visible_height':.64}
        self.assertAlmostEqual(option(req)['decisions']['composition']['visible_height'],.64)
        req['constraints']={'visible_height':.65}
        self.assertEqual(design(req)['status'],'invalid')

    def test_framing_preference_is_relative_in_nested_context(self):
        req={'aspect_ratio':'1:1','techniques':['thirds'],'relations':{'regions':[
             {'id':'box','role':'support','box':[.05,.15,.4,.6]},
             {'id':'p','role':'primary','parent':'box','shape_ratio':.5}]}}
        req['framing']='full'
        full=option(req)['decisions']['composition']
        req['framing']='wide'
        wide=option(req)['decisions']['composition']
        self.assertGreater(full['visible_height'],wide['visible_height'])
        self.assertGreater(full['anchor'][0],.05)
        self.assertLess(full['anchor'][0],.45)

    def test_nested_layer_and_focus_inheritance_is_order_independent(self):
        req={'techniques':['selective-focus'],'relations':{'regions':[
             {'id':'part','role':'support','parent':'mid'},
             {'id':'mid','role':'support','parent':'p'},
             {'id':'p','role':'primary','layer':'mid','box':[.2,.2,.6,.6]},
             {'id':'background','role':'quiet','layer':'far'},
             {'id':'special','role':'support','parent':'p','focus':'soft'},
             {'id':'separate','role':'support','parent':'p','layer':'far'}]}}
        r=option(req)['relations']
        self.assertEqual(r['focus_targets']['part']['value'],'sharp')
        self.assertEqual(r['focus_targets']['mid']['value'],'sharp')
        self.assertEqual(r['focus_targets']['special'],{'value':'soft','source':'author'})
        self.assertNotEqual(r['focus_targets']['separate']['value'],'sharp')
        self.assertEqual(r['regions']['part']['layer'],'mid')
        self.assertIn('part',r['layers']['mid'])
        self.assertEqual(r['regions']['separate']['layer'],'far')

    def test_explicit_optics_can_override_local_inheritance(self):
        req={'techniques':['selective-focus'],'relations':{'regions':[
             {'id':'p','role':'primary','space':{'distance_m':2}},
             {'id':'detail','role':'support','parent':'p','focus_detail':{'optical_distance_m':4}},
             {'id':'same','role':'support','parent':'p','space':{'distance_m':2}}],
             'optics':{'focus_m':2,'focal_mm':50,'f_number':2,'circle_mm':.03}}}
        r=option(req)['relations']
        self.assertEqual(r['focus_targets']['same']['value'],'sharp')
        self.assertNotEqual(r['focus_targets']['detail']['value'],'sharp')
        self.assertFalse(r['precision']['focus']['detail']['within_circle_target'])

    def test_nested_siblings_compete_only_with_same_group(self):
        req={'techniques':['single-focus'],'relations':{'attention_mix':{'contrast':1},'regions':[
             {'id':'G','role':'support'},
             {'id':'P','role':'primary','parent':'G','weight':1,'attention':{'contrast':.1}},
             {'id':'S','role':'support','parent':'G','weight':2,'attention':{'contrast':.9}},
             {'id':'D','role':'support','parent':'P','weight':20,'attention':{'contrast':1}}]}}
        codes=[x['code'] for x in option(req)['validation']['issues']]
        self.assertEqual(codes.count('VISUAL_WEIGHT_COMPETITION'),1)
        self.assertNotIn('ATTENTION_MIX_COMPETITION',codes)

    def test_inherited_layer_used_for_protected_region_overlap(self):
        req={'techniques':['thirds'],'relations':{'regions':[
             {'id':'P','role':'primary','layer':'mid','box':[.2,.2,.6,.6]},
             {'id':'D','role':'support','parent':'P','box':[.3,.3,.2,.2],'protected':True},
             {'id':'F','role':'support','layer':'near','box':[.2,.2,.3,.3]}]}}
        self.assertIn('POTENTIAL_FOREGROUND_OCCLUSION',{x['code'] for x in option(req)['validation']['issues']})

    def test_fill_intent_respects_local_targets_and_zero_coverage(self):
        req={'constraints':{'fill':'none'},'relations':{'regions':[
             {'id':'P','role':'primary'},
             {'id':'D','role':'support','parent':'P'}],
             'lights':[{'id':'fill','role':'fill','effects':[{'region':'D','kind':'diffuse','strength':.3}]}]}}
        r=option(req)
        self.assertIn('LOCAL_FILL_NOTE',{x['code'] for x in r['validation']['issues']})
        req['relations']['lights'][0]['effects'][0]['region']='P'
        r=design(req)
        self.assertEqual(r['status'],'invalid')
        self.assertIn('FILL_ROLE_CONFLICT',{x['code'] for x in r['issues']})
        req['relations']['lights'][0]['effects'][0]['coverage']=0
        self.assertEqual(design(req)['status'],'valid')
        req['relations']['lights'][0]['effects'][0]['coverage']=1
        req['relations']['lights'][0]['role']='ambient'
        self.assertEqual(design(req)['status'],'valid')

    def test_anchor_only_does_not_reject_a_feasible_unlocked_height(self):
        req={'constraints':{'anchor':[.4,.2]}}
        r=option(req)
        self.assertEqual(r['decisions']['composition']['anchor'],[.4,.2])
        self.assertIsNone(r['decisions']['composition'].get('visible_height'))
        self.assertIsNone(r['decisions']['composition']['primary_box'])
        req['constraints']['visible_height']=.8
        self.assertEqual(design(req)['status'],'invalid')

    def test_explicit_center_with_directional_negative_space_keeps_center(self):
        req={'techniques':['centered','negative-space'],'constraints':{'negative_space':'left'}}
        comp=option(req)['decisions']['composition']
        self.assertEqual(comp['anchor'][0],.5)
        self.assertEqual(comp['negative_space'],'left')

    def test_frame_cover_is_not_pixel_occupancy(self):
        req={'techniques':['negative-space'],'constraints':{'primary_box':[0,0,1,1]}}
        r=option(req)
        note=next(i for i in r['validation']['issues'] if i['code']=='NEGATIVE_SPACE_CONFLICT')
        self.assertEqual(note['severity'],'warning')
        self.assertEqual(r['decisions']['composition']['primary_box'],[0,0,1,1])

    def test_light_bearing_uses_direction_not_raw_azimuth(self):
        req={'techniques':['rim-light'],'constraints':{'key_azimuth_deg':0,'key_elevation_deg':120}}
        d=option(req)['decisions']['lighting']
        self.assertLess(d['key_vector'][2],0)
        req={'techniques':['volume-light'],'available':{'scattering_medium':True},
             'constraints':{'key_azimuth_deg':0,'key_elevation_deg':20}}
        q=option(req);self.assertEqual(q['validation']['status'],'conditional')
        self.assertEqual(q['decisions']['lighting']['key_azimuth_deg'],0)
        self.assertEqual(q['decisions']['lighting']['key_elevation_deg'],20)

    def test_color_and_overlap_use_local_groups_without_area_underflow(self):
        req={'techniques':['muted-accent'],'relations':{'regions':[
             {'id':'P','role':'primary','box':[.2,.2,1e-200,1e-200]},
             {'id':'D','role':'support','parent':'P','box':[.2,.2,5e-201,5e-201],
              'color':{'hex':'#FFFFFF','role':'dominant','area':.1}},
             {'id':'A','role':'support','parent':'P','box':[.2,.2,5e-201,5e-201],
              'color':{'hex':'#E33F20','role':'accent','area':.2}}]}}
        codes={i['code'] for i in option(req)['validation']['issues']}
        self.assertIn('COLOR_ACCENT_WEIGHT_NOTE',codes)
        req={'techniques':['thirds'],'relations':{'regions':[
             {'id':'P','role':'primary','box':[.2,.2,1e-200,1e-200]},
             {'id':'F','role':'support','box':[.2,.2,1e-200,1e-200]}],
             'links':[{'kind':'occludes','from':'F','to':'P'}]}}
        out=design(req);self.assertEqual(out['status'],'conditional')
        self.assertIn('THIRDS_ALIGNMENT_NOTE',{i['code'] for i in out['options'][0]['validation']['issues']})

    def test_direct_frame_relation_is_a_preference_not_a_new_hard_parent(self):
        req={'aspect_ratio':'1:1','techniques':['centered','frame-within'],'relations':{
             'regions':[{'id':'P','role':'primary','shape_ratio':.5},
                        {'id':'F','role':'support','box':[.2,.15,.6,.7]}],
             'links':[{'from':'F','to':'P','kind':'frames'}]}}
        r=option(req);b=r['relations']['geometry']['primary_box']
        self.assertLess(b[3],.7)
        self.assertEqual(r['relations']['regions']['P']['parent'],None)
        req['relations']['regions'][1]['box']=[.05,.1,.2,.3]
        self.assertEqual(design(req)['status'],'valid')
        req['constraints']={'visible_height':.8}
        self.assertEqual(option(req)['decisions']['composition']['visible_height'],.8)

    def test_authored_group_weights_and_areas_supersede_nominal_distribution(self):
        req={'techniques':['contrast-focus','warm-cool'],'relations':{'regions':[
             {'id':'P','role':'primary','weight':3,'color':{'hex':'#AA7340','role':'dominant','area':.4}},
             {'id':'S','role':'support','weight':2,'color':{'hex':'#356387','role':'support','area':.35}},
             {'id':'Q','role':'quiet','weight':1}]}}
        r=option(req);d=r['decisions']
        self.assertAlmostEqual(d['hierarchy']['weight_targets']['primary'],.5)
        self.assertEqual(d['hierarchy']['weight_scope'],'author_sibling_group_not_measured_saliency')
        self.assertEqual(d['color']['weight_targets'],{'dominant':.4,'support':.35})
        self.assertEqual(d['color']['weight_scope'],'author_frame_area_targets_not_measured')
        self.assertEqual(r['relations']['color_areas'],d['color']['weight_targets'])
        del req['relations']['regions'][2]['weight']
        self.assertEqual(option(req)['decisions']['hierarchy']['weight_targets'],{})
        req['relations']['regions'][2]['weight']=1
        modified=option(req);modified['decisions']['color']['weight_targets']['accent']=.25
        self.assertEqual(validate(modified)['status'],'invalid')
