"""Independent positive and negative physical evidence regressions."""
import unittest
from ds.decision_engine import design, validate


def region(id, role='support', **values):
    return {'id': id, 'role': role, **values}


def brief(technique, regions, scope=None, **relations):
    return {'techniques': [technique if scope is None else {'id':technique, 'scope':scope}],
            'relations': {'regions':regions, **relations}}


class PhysicalMechanismTest(unittest.TestCase):
    def result(self, request, receipt):
        report=design(request)
        self.assertNotEqual(report['status'],'invalid',report)
        plan=report['options'][0]
        self.assertEqual(plan['technique_receipts'][0]['status'],receipt,plan['validation'])
        self.assertEqual(validate(plan),plan['validation'])
        self.assertEqual(plan['author_brief'],request)
        return plan

    def test_l_shape_uses_physical_canvas_angles(self):
        for aspect,scale in [('9:16',9/16),('16:9',16/9)]:
            for perpendicular in (True,False):
                with self.subTest(aspect=aspect,perpendicular=perpendicular):
                    d=.1
                    h=d*(scale if perpendicular else 1)
                    req=brief('l-frame',[region('P','primary'),region('S')],
                        links=[{'from':'S','to':'P','kind':'leads-to',
                               'points':[[.1,.1],[.1+d,.1+h],[.1+2*d,.1]]}])
                    req['aspect_ratio']=aspect
                    self.result(req,'bound' if perpendicular else 'conditional')

    def test_t_shape_small_positive_coordinates_and_disjoint_stem(self):
        a=9/16
        for d in (0.1,1e-200):
            through=[[0,0],[2*d,2*d*a]]
            for stem,expected in (([[0,2*d*a],[d,d*a]],'bound'),
                                  ([[0,2*d],[d,d*a]],'conditional')):
                req=brief('t-junction',[region('P','primary'),region('A'),region('B')],
                    links=[{'from':'A','to':'P','kind':'leads-to','points':through},
                           {'from':'B','to':'P','kind':'leads-to','points':stem}])
                req['aspect_ratio']='9:16'
                self.result(req,expected)
            req=brief('t-junction',[region('P','primary'),region('A'),region('B')],
                links=[{'from':'A','to':'P','kind':'leads-to','points':[[0,0],[2*d,0]]},
                       {'from':'B','to':'P','kind':'leads-to','points':[[d,d*a],[d,2*d*a]]}])
            req['aspect_ratio']='9:16'
            self.result(req,'conditional')

    def test_actual_optics_cannot_silently_confirm_opposite_view_angle(self):
        req={'techniques':['wide-perspective'],'aspect_ratio':'3:2',
             'relations':{'optics':{'sensor_mm':[36,24],'focal_mm':200}}}
        p=self.result(req,'conditional')
        self.assertEqual(p['decisions']['camera']['focal_mm'],200)
        req['relations']['optics']['focal_mm']=24
        self.result(req,'bound')

    def test_spatial_layer_is_independent_from_optical_focus_distance(self):
        req=brief('selective-focus',[region('P','primary',layer='near',space={'distance_m':1}),
                  region('D',parent='P',space={'distance_m':10},focus_detail={'optical_distance_m':1})])
        p=self.result(req,'bound')['relations']
        self.assertIsNone(p['regions']['D']['layer'])
        req['relations']['regions'][1].update(space={'distance_m':1},focus_detail={'optical_distance_m':4})
        p=self.result(req,'bound')['relations']
        self.assertEqual(p['regions']['D']['layer'],'near')
        self.assertNotEqual(p['focus_targets']['D']['value'],'sharp')

    def test_texture_gradient_is_reduction_in_projected_period(self):
        req=brief('texture-depth',[region('N','primary',space={'distance_m':1},surface={'texture_period_mm':1}),
                  region('F',space={'distance_m':4},surface={'texture_period_mm':100})],
                  optics={'sensor_mm':[36,24],'focal_mm':50})
        self.result(req,'conditional')
        req['relations']['regions'][1]['surface']['texture_period_mm']=1
        self.result(req,'bound')

    def test_raking_accepts_authored_texture_period_without_redundant_flag(self):
        req=brief('raking-light',[region('P','primary',surface={'texture_period_mm':1,'normal':[0,0,1]})],
                  {'light':'L'},lights=[{'id':'L','role':'key','strength':1,'azimuth_deg':80,'elevation_deg':0,
                    'effects':[{'region':'P','kind':'diffuse','strength':1,'direct':True}]}])
        self.result(req,'bound')
        req['relations']['lights'][0]['strength']=0
        self.result(req,'conditional')

    def test_declared_texture_denial_conflicts_with_positive_direction(self):
        req=brief('directional-grain',[region('P','primary',surface={'texture':False,'texture_angle_deg':35})],{'region':'P'})
        r=design(req)
        self.assertEqual(r['status'],'invalid')
        self.assertIn('TEXTURE_FACT_CONFLICT',{i['code'] for i in r['issues']})
        req['relations']['regions'][0]['surface']['texture']=True
        self.result(req,'bound')

    def test_material_is_part_of_scoped_light_response(self):
        for technique,kind,good,bad in [('matte-finish','diffuse','matte','mirror'),
                                        ('specular-shape','specular','glossy','matte')]:
            req=brief(technique,[region('P','primary',surface={'reflectance':bad,'normal':[0,0,1]}),
                          region('unrelated',surface={'reflectance':good})],{'region':'P'},
                lights=[{'id':'L','role':'key','strength':1,'azimuth_deg':0,'elevation_deg':0,
                    'effects':[{'region':'P','kind':kind,'strength':1,'direct':True}]}])
            self.result(req,'conditional')
            req['relations']['regions'][0]['surface']['reflectance']=good
            self.result(req,'bound')

    def test_zero_material_transmission_disables_direct_light(self):
        req=brief('translucency',[region('P','primary',surface={'transmission':'transparent','transmission_factor':0})],
                  {'region':'P'},lights=[{'id':'L','role':'key','strength':1,'effects':[{'region':'P','kind':'transmission','strength':1}]}])
        p=self.result(req,'conditional')
        self.assertFalse(p['relations']['illumination']['P'][0]['active'])
        req['relations']['regions'][0]['surface']['transmission_factor']=.7
        self.assertTrue(self.result(req,'bound')['relations']['illumination']['P'][0]['active'])

    def test_zero_material_transmission_disables_indirect_light(self):
        req=brief('bounce',[region('P','primary'),region('G',surface={'transmission':'transparent','transmission_factor':0}),
                            region('R',surface={'reflectance':'mirror'})],{'light':'L'},
                 lights=[{'id':'L','role':'fill','strength':1,'effects':[{'region':'P','kind':'diffuse','strength':1,
                    'direct':False,'path':[{'region':'G','interaction':'transmission','factor':1},
                                          {'region':'R','interaction':'reflection','factor':1}]}]}])
        self.assertFalse(self.result(req,'conditional')['relations']['illumination']['P'][0]['active'])
        req['relations']['regions'][1]['surface']['transmission_factor']=.7
        self.assertTrue(self.result(req,'bound')['relations']['illumination']['P'][0]['active'])
        req['relations']['lights'][0]['effects'][0]['path'][0]['region']='unknown'
        req['relations']['lights'][0]['strength']=0
        self.assertEqual(design(req)['status'],'invalid')

    def test_zero_occlusion_is_structure_not_effect(self):
        req=brief('overlap',[region('P','primary',protected=True,box=[.2,.2,.5,.5],space={'distance_m':1}),
                 region('A',box=[.1,.1,.3,.3],space={'distance_m':5})],
                 links=[{'from':'A','to':'P','kind':'occludes','coverage':0}])
        self.result(req,'conditional')
        req['relations']['links'][0]['coverage']=.5
        self.assertEqual(design(req)['status'],'invalid')
        req['relations']['regions'][0].pop('protected')
        req['relations']['regions'][1]['space']['distance_m']=.5
        self.result(req,'bound')

    def test_actual_tilt_and_not_parallel_plane(self):
        req=brief('tilted-plane',[region('P','primary',space={'position_m':[1,0,3]})],
                  optics={'focal_mm':50,'focus_m':3,'f_number':2,'focus_plane_normal':[0,0,1]})
        self.result(req,'conditional')
        req['relations']['optics']['focus_plane_normal']=[.2,0,1]
        self.assertAlmostEqual(self.result(req,'bound')['relations']['precision']['focus']['P']['focus_distance_m'],2.8)
        req['relations']['regions'][0]['space']={'distance_m':3}
        p=self.result(req,'conditional')
        self.assertIsNone(p['relations']['precision']['focus']['P']['focus_distance_m'])

    def test_panning_must_reduce_subject_relative_motion(self):
        req=brief('panning',[region('P','primary',motion={'path':[[.2,.2],[.8,.2]],'interval_s':1}),
                  region('B',motion={'path':[[.5,.5],[.5,.5]],'interval_s':1})],
                  exposure={'duration_s':1,'interval_s':1,'camera_path':[[0,0],[0,0]]})
        self.result(req,'conditional')
        req['relations']['exposure']['camera_path']=[[0,0],[-.6,0]]
        self.result(req,'conditional')
        req['relations']['exposure']['camera_path']=[[0,0],[.3,0],[.6,0]]
        self.result(req,'bound')
        req['relations']['exposure']['duration_s']=.25
        req['relations']['exposure']['camera_path']=[[0,0],[0,0],[.6,0]]
        self.result(req,'conditional')

    def test_freeze_closed_path_compares_entire_relative_exposure(self):
        req=brief('freeze',[region('P','primary',motion={'path':[[.2,.2],[.8,.2],[.2,.2]],'interval_s':1})],
                  exposure={'duration_s':1})
        for camera,expected in ((None,True),([[0,0],[0,0]],True),([[0,0],[.6,0],[0,0]],False)):
            if camera is not None:req['relations']['exposure'].update(camera_path=camera,interval_s=1)
            p=self.result(req,'conditional' if expected else 'bound')
            self.assertEqual('FREEZE_MOTION_NOTE' in {i['code'] for i in p['validation']['issues']},expected)

    def test_motion_parallax_needs_real_observer_and_accepts_stationary_region(self):
        req=brief('motion-parallax',[region('N','primary',layer='near',motion={'path':[[.1,.1],[.7,.1]],'interval_s':1}),
                      region('F',layer='far',motion={'path':[[.1,.1],[.1,.1]],'interval_s':1})],
                  exposure={'duration_s':1,'interval_s':1,'camera_path':[[0,0],[0,0]]})
        self.result(req,'conditional')
        req['relations']['exposure']['camera_path']=[[0,0],[.1,0]]
        self.result(req,'bound')
        req['relations']['regions'][1]['motion']['interval_s']=2
        self.result(req,'conditional')

    def test_reflected_fill_scope_identifies_actual_path_carrier(self):
        req=brief('bounce',[region('P','primary'),region('R',surface={'reflectance':'mirror'}),region('B')],
                  {'region':'R'},links=[{'from':'B','to':'P','kind':'separates'},
                                       {'from':'R','to':'P','kind':'separates'}],
                  lights=[{'id':'L','role':'fill','strength':1,'effects':[{'region':'P','kind':'diffuse',
                    'direct':False,'path':[{'region':'R','interaction':'reflection','factor':.6}]}]}])
        self.result(req,'bound')
        req['techniques'][0]['scope']={'link':0}
        self.result(req,'conditional')
        req['techniques'][0]['scope']={'link':1}
        self.result(req,'bound')

    def test_zero_coverage_cannot_prove_path_mechanism(self):
        req=brief('l-frame',[region('P','primary'),region('A')],links=[
            {'from':'A','to':'P','kind':'leads-to','points':[[.1,.1],[.1,.5],[.5,.5]],'coverage':0}])
        self.result(req,'conditional')
        req['available']={'leading_line':False}
        # Explicit denial invalidates an expressly selected carrier-dependent
        # technique, not the inactive structural relation itself.
        self.assertEqual(design(req)['status'],'invalid')
        self.assertEqual(design({k:v for k,v in req.items() if k!='techniques'})['status'],'valid')
        req.pop('available')
        req['relations']['links'][0]['coverage']=1
        self.result(req,'bound')

    def test_explicit_independent_unresolved_focus_plane_is_not_inherited(self):
        req=brief('selective-focus',[region('P','primary',layer='near',space={'distance_m':1}),
                  region('D',parent='P',space={'distance_m':1},focus_detail={'plane_index':1})])
        p=self.result(req,'bound')['relations']
        self.assertEqual(p['regions']['D']['layer'],'near')
        self.assertNotEqual(p['focus_targets']['D']['value'],'sharp')

    def test_real_small_motion_is_not_floating_point_cancellation(self):
        req=brief('freeze',[region('P','primary',motion={'path':[[0,0],[1e-16,0]],'interval_s':1})],
                  exposure={'duration_s':1})
        p=self.result(req,'conditional')
        self.assertIn('FREEZE_MOTION_NOTE',{i['code'] for i in p['validation']['issues']})
        req['techniques']=['panning']
        req['relations']['regions'].append(region('B',motion={'path':[[0,.5],[0,.5]],'interval_s':1}))
        req['relations']['exposure'].update(interval_s=1,camera_path=[[0,0],[5e-17,0]])
        self.result(req,'bound')
