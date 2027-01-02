"""Scale, exposure and inert-carrier controls after cross-module integration."""
import copy
import unittest

from ds.decision_engine import design, validate_report


def reg(rid,role='support',**kw):
    return {'id':rid,'role':role,**kw}


def run(identity,regions,scope='frame',**relations):
    brief={'techniques':[{'id':identity,'scope':scope}],'relations':{'regions':regions,**relations}}
    out=design(brief)
    if out['options']:
        assert out['options'][0]['author_brief']==brief
        assert validate_report(out)['status']==out['status']
    return out


def receipt(out):
    assert out['options'],out
    return out['options'][0]['technique_receipts'][0]['status']


class PhysicsRecheck(unittest.TestCase):
    def test_three_point_geometry_is_scale_invariant_even_for_tiny_finite_inputs(self):
        for d in (.1,1e-200,1e-320):
            with self.subTest(scale=d):
                rs=[reg('P','primary',anchor=[3*d,3*d]),reg('A',anchor=[0,0]),reg('B',anchor=[0,3*d])]
                self.assertEqual(receipt(run('triangular',rs)),'bound')
                rs[-1]['anchor']=[d,d]
                self.assertEqual(receipt(run('triangular',rs)),'conditional')

    def test_curved_path_uses_real_turn_direction_even_at_small_scale(self):
        for d in (.1,1e-200,1e-320):
            rs=[reg('P','primary'),reg('A')]
            for identity,points in (('s-curve',[[0,0],[d,d],[2*d,.5*d],[3*d,3*d]]),
                                    ('c-curve',[[0,0],[d,0],[d,d],[0,d]])):
                with self.subTest(scale=d,identity=identity):
                    link={'from':'A','to':'P','kind':'leads-to','shape':identity,'points':points}
                    self.assertEqual(receipt(run(identity,rs,links=[link])),'bound')
                    link['points']=[[0,0],[d,d],[2*d,2*d],[3*d,3*d]]
                    self.assertEqual(receipt(run(identity,rs,links=[link])),'conditional')

    def test_motion_blur_requires_known_exposure_relative_movement_not_future_displacement(self):
        for identity in ('directional-blur','long-exposure'):
            with self.subTest(identity=identity):
                rs=[reg('P','primary',motion={'path':[[.2,.2],[.2,.2],[.8,.2]],'interval_s':1,'trail':'continuous'})]
                self.assertEqual(receipt(run(identity,rs,exposure={'duration_s':.25})),'conditional')
                self.assertEqual(receipt(run(identity,rs,exposure={'duration_s':.75})),'bound')
                self.assertEqual(receipt(run(identity,rs)),'conditional') # unknown exposure preserves target, not asserted physical effect
                self.assertEqual(receipt(run('freeze',rs,exposure={'duration_s':.25})),'bound')

    def test_motion_blur_uses_synchronized_camera_relative_track(self):
        for identity in ('directional-blur','long-exposure'):
            with self.subTest(identity=identity):
                rs=[reg('P','primary',motion={'path':[[.125,.25],[.625,.25]],'interval_s':1,'trail':'continuous'})]
                exp={'duration_s':1,'interval_s':1,'camera_path':[[0,0],[.5,0]]}
                self.assertEqual(receipt(run(identity,rs,exposure=exp)),'conditional')
                exp['camera_path']=[[0,0],[.25,0]]
                self.assertEqual(receipt(run(identity,rs,exposure=exp)),'bound')
                # A real exposure can move the projection even if the subject
                # itself is explicitly stationary.
                rs[0]['motion']['path']=[[.125,.25],[.125,.25]]
                self.assertEqual(receipt(run(identity,rs,exposure=exp)),'bound')
                exp['camera_path']=[[0,0],[0,0]]
                self.assertEqual(receipt(run(identity,rs,exposure=exp)),'conditional')

    def test_nonzero_tiny_motion_vector_is_not_rounded_to_zero(self):
        for d in (1e-16,1e-200,1e-320):
            rs=[reg('P','primary',motion={'path':[[0,0],[d,0]],'interval_s':1})]
            out=run('freeze',rs,exposure={'duration_s':1})
            p=out['options'][0]
            self.assertEqual(p['relations']['precision']['motion']['P']['relative_blur_vector'],[d,0])
            self.assertTrue(any(i['code']=='FREEZE_MOTION_NOTE' for i in p['validation']['issues']))

    def test_split_light_uses_positive_lit_face_and_explicit_dark_same_source(self):
        for zero in ('strength','coverage'):
            with self.subTest(zero=zero):
                rs=[reg('P','primary',surface={'normal':[1,0,0]}),reg('D',parent='P',surface={'normal':[-1,0,0]})]
                l={'id':'L','role':'key','azimuth_deg':90,'elevation_deg':0,'strength':1,'effects':[
                    {'region':'P','kind':'diffuse','direct':True,'strength':1},
                    {'region':'D','kind':'diffuse','direct':True,zero:0}]}
                self.assertEqual(receipt(run('split-light',rs,{'light':'L'},lights=[l])),'bound')
                rs[1]['surface']['normal']=[1,0,0]
                self.assertEqual(receipt(run('split-light',rs,{'light':'L'},lights=[l])),'conditional')
                rs[1]['surface']['normal']=[-1,0,0]
                l['effects'][0]['strength']=0
                self.assertEqual(receipt(run('split-light',rs,{'light':'L'},lights=[l])),'conditional')
                l['effects'][0]['strength']=1
                dark=copy.deepcopy(l['effects'].pop())
                other={**l,'id':'Other','role':'fill','effects':[dark]}
                self.assertEqual(receipt(run('split-light',rs,{'light':'L'},lights=[l,other])),'conditional')
                # Without explicit zero, the direct positive backface is a real
                # physical contradiction, not a dark-side exception.
                dark.pop(zero); l['effects'].append(dark)
                self.assertEqual(run('split-light',rs,{'light':'L'},lights=[l])['status'],'invalid')

    def test_zero_mirror_coverage_is_structure_not_physical_conflict(self):
        rs=[reg('P','primary',surface={'reflectance':'matte'}),reg('B')]
        edge={'from':'P','to':'B','kind':'mirror','coverage':0}
        self.assertEqual(receipt(run('reflection-view',rs,{'link':0},links=[edge])),'conditional')
        edge['coverage']=1
        self.assertEqual(run('reflection-view',rs,{'link':0},links=[edge])['status'],'invalid')
        rs[0]['surface']['reflectance']='mirror'
        self.assertEqual(receipt(run('reflection-view',rs,{'link':0},links=[edge])),'bound')
        edge['coverage']=0
        self.assertEqual(receipt(run('reflection-view',rs,{'link':0},links=[edge])),'conditional')
