"""Independent v3 compile/replay behavior, not an image quality prediction."""
from copy import deepcopy
import unittest

from ds.decision_engine import design, validate, validate_report

class V3EngineTest(unittest.TestCase):
    def plan(self, brief):
        result = design(brief)
        self.assertNotEqual(result['status'], 'invalid', result.get('issues'))
        self.assertEqual(result['schema_version'], 3)
        self.assertEqual(len(result['options']), 1)
        plan = result['options'][0]
        self.assertEqual(plan['author_brief'], brief)
        self.assertEqual(validate_report(result)['status'], result['status'])
        return plan

    def test_sparse_and_default(self):
        p = self.plan({'constraints': {'grain':'fine'}})
        d = p['decisions']
        self.assertEqual(len(d),10)
        self.assertEqual(d['composition']['aspect_ratio'],'9:16')
        self.assertIsNone(d['composition'].get('anchor'))
        self.assertIsNone(d['camera'].get('focal_mm'))
        self.assertIsNone(d['lighting'].get('key_azimuth_deg'))
        self.assertIsNone(d['color'].get('relationship'))
        self.assertEqual(d['finish']['grain'],'fine')

    def test_author_center_offset(self):
        brief = {'techniques':['centered'],'constraints':{'anchor':[.52,.49]}}
        p = self.plan(brief)
        self.assertEqual(p['decisions']['composition']['anchor'],[.52,.49])
        self.assertTrue(any(i['severity']=='warning' for i in p['validation']['issues']))

    def test_old_schema_not_replayed(self):
        self.assertEqual(validate({'schema_version':2})['status'],'invalid')

    def test_replay_tamper_detects_fields(self):
        p = self.plan({'aspect_ratio':'1:1'})
        altered = deepcopy(p)
        altered['decisions']['composition']['aspect_ratio']='4:3'
        self.assertEqual(validate(altered)['status'],'invalid')
        p['validation']={'status':'invalid','issues':[]}
        self.assertEqual(validate(p)['status'],'valid')

    def test_unicode_invalid(self):
        res=design({'techniques':['\ud800']})
        self.assertEqual(res['status'],'invalid')

    def test_distinct_scope_tonal_targets_and_global_conflict(self):
        locations={'regions':[{'id':'main','role':'primary'},{'id':'back','role':'support'}]}
        brief={'relations':locations,'techniques':[{'id':'low-key','scope':{'region':'main'}},
                                                 {'id':'high-key','scope':{'region':'back'}}]}
        p=self.plan(brief)
        self.assertIsNone(p['decisions']['finish'].get('tonal_curve'))
        self.assertEqual(len(p['decisions']['finish']['local_targets']),2)
        self.assertEqual(design({'techniques':['low-key','high-key']})['status'],'invalid')

    def test_carrier_denial_differs_from_unknown(self):
        self.assertEqual(design({'techniques':['s-curve']})['status'],'conditional')
        self.assertEqual(design({'techniques':['s-curve'],'available':{'curved_path':False}})['status'],'invalid')

    def test_s_curve_duplicate_waypoint_is_not_new_turn(self):
        relations={'regions':[{'id':'a','role':'primary'},{'id':'b','role':'support'}],
                   'links':[{'kind':'leads-to','from':'b','to':'a',
                             'points':[[.1,.2],[.25,.6],[.25,.6],[.6,.65],[.9,.95]]}]}
        p=self.plan({'techniques':[{'id':'s-curve','scope':{'link':0}}],'relations':relations})
        self.assertEqual(p['technique_receipts'][0]['status'],'bound')

    def test_light_scoped_shadow_does_not_require_diffuse_effect(self):
        regions=[{'id':'a','role':'primary'},{'id':'b','role':'support'}]
        relation={'regions':regions,'lights':[{'id':'l','role':'key','azimuth_deg':30,'elevation_deg':30,'quality':'hard','strength':1}],
                  'shadows':[{'light':'l','blocker':'a','receiver':'b','coverage':.5}]}
        p=self.plan({'techniques':[{'id':'hard-shadow','scope':{'light':'l'}}],'relations':relation})
        self.assertEqual(p['technique_receipts'][0]['status'],'bound')

    def test_material_difference_requires_comparable_fields(self):
        a={'id':'a','role':'primary','surface':{'reflectance':'matte'}}
        b={'id':'b','role':'support','surface':{'transmission':'opaque'}}
        brief={'techniques':[{'id':'material-contrast','scope':{'regions':['a','b']}}],
               'relations':{'regions':[a,b]}}
        p=self.plan(brief)
        self.assertEqual(p['technique_receipts'][0]['status'],'conditional')
        b['surface']['reflectance']='glossy'
        self.assertEqual(self.plan(brief)['technique_receipts'][0]['status'],'bound')

    def test_scale_depth_must_witness_decrease(self):
        a={'id':'a','role':'primary','layer':'near','box':[.1,.1,.1,.1]}
        b={'id':'b','role':'support','layer':'far','box':[.5,.5,.4,.4]}
        brief={'techniques':['scale-depth'],'relations':{'regions':[a,b]}}
        self.assertEqual(self.plan(brief)['technique_receipts'][0]['status'],'conditional')
        a['box']=[.05,.05,.4,.4]
        b['box']=[.7,.7,.1,.1]
        self.assertEqual(self.plan(brief)['technique_receipts'][0]['status'],'bound')

    def test_leading_path_points_to_known_target(self):
        a={'id':'a','role':'primary','box':[.6,.6,.2,.2]}
        b={'id':'b','role':'support','anchor':[.1,.1]}
        link={'kind':'leads-to','from':'b','to':'a','points':[[.1,.1],[0,.2]]}
        brief={'techniques':['leading-lines'],'relations':{'regions':[a,b],'links':[link]}}
        self.assertEqual(self.plan(brief)['technique_receipts'][0]['status'],'conditional')
        link['points']=[[.1,.1],[.7,.7]]
        self.assertEqual(self.plan(brief)['technique_receipts'][0]['status'],'bound')

    def test_freeze_closed_motion_path_is_not_static(self):
        brief={'techniques':['freeze'],'relations':{'exposure':{'duration_s':1},
               'regions':[{'id':'a','role':'primary','motion':{'path':[[.2,.2],[.8,.8],[.2,.2]],'interval_s':1}}]}}
        p=self.plan(brief)
        self.assertEqual(p['technique_receipts'][0]['status'],'conditional')
        self.assertEqual(p['relations']['precision']['motion']['a']['displacement'],[0,0])
        self.assertTrue(any(i['code']=='FREEZE_MOTION_NOTE' for i in p['validation']['issues']))

    def test_infer_raking_scope_ignores_explicitly_inactive_light(self):
        brief={'techniques':['raking-light'],'relations':{'regions':[{'id':'a','role':'primary','surface':{'normal':[0,0,1],'texture':True}}],
               'lights':[{'id':'rake','role':'key','azimuth_deg':80,'elevation_deg':0,'strength':1,'effects':[{'region':'a','kind':'diffuse','direct':True}]},
                         {'id':'unused','role':'fill','strength':0}]}}
        p=self.plan(brief)
        receipt=p['technique_receipts'][0]
        self.assertEqual(receipt['scope'],{'kind':'light','ids':['rake']})
        self.assertEqual(receipt['status'],'bound')

    def test_finish_composition(self):
        p=self.plan({'techniques':['low-key','film-grain']})
        self.assertEqual(p['decisions']['finish']['tonal_curve'],'low-key')
        self.assertIsNotNone(p['decisions']['finish'].get('grain'))
        self.assertIsNone(p['decisions']['finish'].get('medium'))

if __name__ == '__main__':
    unittest.main()
