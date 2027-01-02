"""Camera convenience intents and focal goals must respect opposed known facts."""
import json
import unittest

from ds.decision_engine import design, validate_report


def region(rid, role='support', **facts):
    return {'id':rid,'role':role,**facts}


def brief(technique, regions=(), optics=None, constraints=None, scope=None, **relations):
    return {'techniques':[technique if scope is None else {'id':technique,'scope':scope}],
            'aspect_ratio':'3:2','constraints':constraints or {},
            'relations':{'regions':list(regions),'optics':optics or {},**relations}}


class CameraFocusQuality(unittest.TestCase):
    def result(self, req, expected):
        report=design(req)
        json.dumps(report,allow_nan=False)
        self.assertNotEqual(report['status'],'invalid',report)
        plan=report['options'][0]
        self.assertEqual(plan['author_brief'],req)
        self.assertEqual(validate_report(report)['status'],report['status'])
        self.assertEqual([r['status'] for r in plan['technique_receipts']],expected if isinstance(expected,list) else [expected])
        return plan

    def test_pose_shortcuts_confirm_compatible_angles_not_default_equality(self):
        for identity,compatible,opposed in (
            ('eye-level',{'camera_height':'eye-level','pitch_deg':35},{'camera_height':'low'}),
            ('low-angle',{'camera_height':'ground','pitch_deg':-20},{'camera_height':'high'}),
            ('high-angle',{'camera_height':'overhead','pitch_deg':20},{'camera_height':'low'}),
            ('overhead',{'camera_height':'overhead','pitch_deg':270},{'camera_height':'high','pitch_deg':0}),
            ('oblique',{'yaw_deg':-27},{'yaw_deg':0}),
            ('side-view',{'yaw_deg':-90},{'yaw_deg':0}),
            ('dutch',{'roll_deg':-5},{'roll_deg':0}),
        ):
            with self.subTest(identity=identity):
                self.result(brief(identity),'bound')
                self.result(brief(identity,constraints=compatible),'bound')
                p=self.result(brief(identity,constraints=opposed),'conditional')
                for k,v in opposed.items():
                    self.assertEqual(p['decisions']['camera']['height' if k=='camera_height' else k],v)

    def test_pose_distinguishes_front_side_rear_and_level_horizon(self):
        for identity,c in [('oblique',{'yaw_deg':90}),('oblique',{'yaw_deg':180}),
                           ('dutch',{'roll_deg':180}),('eye-level',{'camera_height':1.6})]:
            with self.subTest(identity=identity,c=c):
                self.result(brief(identity,constraints=c),'conditional')
        self.result(brief('oblique',constraints={'yaw_deg':145}),'bound')
        self.result(brief('dutch',constraints={'roll_deg':365}),'bound')

    def test_fisheye_known_invalid_mapping_domain_is_not_a_curve_witness(self):
        rows=[region('P','primary',space={'position_m':[1,1,2]})]
        for mapping in ('orthographic','stereographic'):
            q=brief('fisheye',rows,{'angular_span_deg':[180,180],'fisheye_mapping':mapping})
            self.result(q,'bound')
            q['relations']['optics']['angular_span_deg']=[360,180]
            p=self.result(q,'conditional')
            self.assertEqual(p['relations']['precision']['camera']['projection_geometry']['points'],{})
            q['relations']['regions']=[]
            self.result(q,'conditional')
        for mapping in ('equidistant','equisolid'):
            self.result(brief('fisheye',rows,{'angular_span_deg':[360,180],'fisheye_mapping':mapping}),'bound')
        self.result(brief('fisheye'),'bound') # target-only intent, unknown geometry

    def test_oblique_zero_depth_projection_is_not_oblique_effect(self):
        rows=[region('P','primary',space={'position_m':[0,0,2]})]
        q=brief('oblique-projection',rows,{'parallel_extent_m':[4,4],'oblique_angle_deg':45,'oblique_depth_scale':.5})
        p=self.result(q,'bound')
        self.assertNotEqual(p['relations']['precision']['camera']['projection_geometry']['points']['P']['point'],[.5,.5])
        q['relations']['optics']['oblique_depth_scale']=0
        p=self.result(q,'conditional')
        self.assertEqual(p['relations']['precision']['camera']['projection_geometry']['points']['P']['point'],[.5,.5])
        self.result(brief('oblique-projection'),'bound')

    def test_selective_focus_preserves_main_priority_and_local_independence(self):
        rows=[region('P','primary',focus='sharp'),region('B',focus='soft')]
        self.result(brief('selective-focus',rows),'bound')
        rows[0]['focus']='soft';rows[1]['focus']='sharp'
        self.result(brief('selective-focus',rows),'conditional')
        self.result(brief('selective-focus',rows,scope={'region':'B'}),'bound')
        self.result(brief('selective-focus',rows,scope={'region':'P'}),'conditional')
        # Relative numeric sharpness is meaningful without inventing a lens.
        rows=[region('P','primary',focus_detail={'sharpness':.3}),region('B',focus_detail={'sharpness':.9})]
        self.result(brief('selective-focus',rows),'conditional')
        self.result(brief('selective-focus'),'bound')

    def test_deep_focus_uses_actual_circle_or_author_goals_not_presence_of_target(self):
        rows=[region('P','primary',space={'distance_m':2}),region('B',space={'distance_m':8})]
        q=brief('deep-focus',rows,{'focal_mm':85,'f_number':1.8,'focus_m':2,'circle_mm':.025})
        p=self.result(q,'conditional')
        self.assertFalse(p['relations']['precision']['focus']['B']['within_circle_target'])
        q['relations']['regions'][1]['space']['distance_m']=2
        self.result(q,'bound')
        q['relations']['regions'][1]['focus']='soft'
        self.result(q,'conditional')
        self.result(brief('deep-focus',rows,scope={'regions':['P']}),'bound')
        self.result(brief('deep-focus'),'bound')

    def test_circle_boundary_uses_unrounded_optical_quantity(self):
        # f=50mm, N=2, S=2m, D=1m gives exactly 25/39 mm.
        blur=25/39
        q=brief('deep-focus',[region('P','primary',space={'distance_m':1})],
                {'focal_mm':50,'focus_m':2,'f_number':2,'circle_mm':blur-1e-11})
        p=self.result(q,'conditional')
        focus=p['relations']['precision']['focus']['P']
        self.assertFalse(focus['within_circle_target'])
        self.assertGreater(focus['defocus_mm'],q['relations']['optics']['circle_mm'])
        self.assertGreater(focus['depth_limits']['near_m'],1)
        q['relations']['optics']['circle_mm']=blur+1e-11
        p=self.result(q,'bound')
        self.assertTrue(p['relations']['precision']['focus']['P']['within_circle_target'])

    def test_deep_focus_respects_independent_local_goal(self):
        q=brief('deep-focus',[region('P','primary',focus='sharp'),region('A',focus='soft'),region('B',focus='sharp')])
        q['techniques'].append({'id':'selective-focus','scope':{'region':'B'}})
        self.result(q,['conditional','bound'])
        q['techniques'][1]={'id':'bokeh-structure','scope':{'region':'A'}}
        q['relations']['regions'][1]['focus_detail']={'bokeh':'round','blur_axes_mm':[.1,.1]}
        # A separately selected non-distribution technique doesn't silently
        # exempt the opposed deep-focus target.
        self.result(q,['bound','conditional'])

    def test_layered_focus_known_order_and_no_fabricated_local_rank(self):
        rows=[region('P','primary',focus_detail={'sharpness':.9}),region('M',focus_detail={'sharpness':.6}),
              region('B','quiet',focus_detail={'sharpness':.2})]
        self.result(brief('layered-focus',rows),'bound')
        rows[0]['focus_detail']['sharpness']=.2; rows[2]['focus_detail']['sharpness']=.9
        self.result(brief('layered-focus',rows),'conditional')
        for r in rows:r['focus_detail']['sharpness']=.5
        self.result(brief('layered-focus',rows),'conditional')
        rows[1]['focus_detail']['sharpness']=.8
        self.result(brief('layered-focus',rows,scope={'regions':['M','B']}),'bound')
        rows[1].pop('focus_detail');rows[2].pop('focus_detail')
        p=self.result(brief('layered-focus',rows,scope={'regions':['M','B']}),'bound')
        self.assertEqual(p['relations']['focus_targets']['M']['value'],'sharp')
        self.assertEqual(p['relations']['focus_targets']['B']['value'],'layered')
        rows[2]['role']='support'
        p=self.result(brief('layered-focus',rows,scope={'regions':['M','B']}),'conditional')
        self.assertEqual(p['relations']['focus_targets']['M']['value'],'layered')
        self.assertEqual(p['relations']['focus_targets']['B']['value'],'layered')

    def test_equal_clear_layers_do_not_confirm_relative_focus_distribution(self):
        rows=[region('P','primary',layer='near',focus='sharp'),region('B',layer='far',focus='sharp')]
        self.result(brief('selective-focus',rows),'conditional')
        self.result(brief('near-focus',rows),'conditional')
        self.result(brief('deep-focus',rows),'bound')
        rows[1].pop('focus')
        self.result(brief('selective-focus',rows),'bound')
        self.result(brief('near-focus',rows),'bound')

    def test_single_local_layer_has_no_layer_relation(self):
        self.result(brief('layered-focus',[region('P','primary')],scope={'regions':['P']}),'conditional')

    def test_layered_main_uses_readability_not_just_relative_blur(self):
        rows=[region('P','primary',space={'distance_m':3}),region('B',space={'distance_m':8})]
        q=brief('layered-focus',rows,{'focal_mm':85,'focus_m':2,'f_number':2,'circle_mm':.025})
        self.result(q,'conditional')
        q['relations']['optics']['focus_m']=3
        self.result(q,'bound')

    def test_tilted_plane_local_intersection_must_exceed_physical_focal_length(self):
        q=brief('tilted-plane',[region('P','primary',space={'position_m':[.99,0,1]})],
                {'focus_plane_normal':[1,0,1],'focus_m':1,'focal_mm':50,'f_number':2})
        p=self.result(q,'conditional')
        self.assertLess(p['relations']['precision']['focus']['P']['focus_distance_m'],.05)
        q['relations']['regions'][0]['space']['position_m']=[.5,0,1]
        self.result(q,'bound')
        q['relations']['regions'][0]['space']['position_m']=[.99,0,1]
        q['relations']['optics'].pop('focal_mm')
        self.result(q,'bound') # artistic focal surface, no known thin lens

    def test_split_focus_checks_scope_distinct_planes_and_actual_readability(self):
        rows=[region('P','primary',space={'distance_m':1},focus_detail={'plane_index':0}),
              region('B',space={'distance_m':2},focus_detail={'plane_index':1}),
              region('M',space={'distance_m':1.5},focus='soft')]
        q=brief('split-focus',rows,{'focus_planes_m':[1,2],'focal_mm':85,'f_number':1.8,'circle_mm':.025})
        self.result(q,'bound')
        q['relations']['optics']['focus_planes_m']=[10,20]
        self.result(q,'conditional')
        q['relations']['optics']['focus_planes_m']=[1,2]
        q['relations']['regions'][0]['focus']='soft'
        self.result(q,'conditional')
        q['relations']['regions'][0].pop('focus')
        q['relations']['regions'][1]['space']['distance_m']=1
        self.result(q,'conditional')
        q['relations']['regions'][1]['space']['distance_m']=2
        q['relations']['optics']={'focus_planes_m':[1,2]}
        self.result(q,'bound')
        self.result(brief('split-focus',rows,{'focus_planes_m':[1,2]},scope={'regions':['P','M']}),'conditional')

    def test_edge_focus_is_directed_clarity_not_any_edge_number(self):
        rows=[region('P','primary',focus_detail={'edge_transition':0}),region('B',focus_detail={'edge_transition':1})]
        self.result(brief('edge-focus',rows),'bound')
        rows[0]['focus_detail']['edge_transition']=1;rows[1]['focus_detail']['edge_transition']=0
        self.result(brief('edge-focus',rows),'conditional')
        self.result(brief('edge-focus',rows,scope={'region':'B'}),'bound')
        self.result(brief('edge-focus',[region('P','primary'),region('B',focus_detail={'edge_transition':0})]),'conditional')
        rows[0]['focus_detail']['edge_transition']=.2;rows[1]['focus_detail']['edge_transition']=.4
        self.result(brief('edge-focus',rows),'bound')

    def test_edge_focus_uses_directional_boundary_contrast_not_unlinked_finish(self):
        rows=[region('P','primary',finish={'local_contrast':.7}),region('B',finish={'local_contrast':.3})]
        q=brief('edge-focus',rows,links=[{'from':'P','to':'B','kind':'separates'}])
        self.result(q,'bound')
        q['relations']['links'][0]['coverage']=0
        self.result(q,'conditional')
        q['relations']['links'][0].pop('coverage')
        q['relations']['regions'][0]['finish']['local_contrast']=.1
        self.result(q,'conditional')

    def test_equal_crisp_edges_are_not_frame_priority(self):
        rows=[region('P','primary',focus_detail={'edge_transition':0}),region('B',focus_detail={'edge_transition':0})]
        self.result(brief('edge-focus',rows),'conditional')
        self.result(brief('edge-focus',rows,scope={'region':'P'}),'bound')

    def test_macro_detail_uses_visible_texture_and_same_plane_resolution(self):
        rows=[region('P','primary',space={'distance_m':2},surface={'texture_period_mm':.5,'texture_contrast':.7},
                     focus_detail={'sharpness':.9})]
        q=brief('macro-detail',rows,{'focal_mm':50,'focus_m':2,'f_number':2,'circle_mm':2},scope={'region':'P'})
        self.result(q,'bound')
        q['relations']['regions'][0]['surface']['texture_contrast']=0
        self.result(q,'conditional')
        q['relations']['regions'][0]['surface']['texture_contrast']=.7
        q['relations']['optics']['focus_m']=10
        p=self.result(q,'conditional')
        self.assertTrue(p['relations']['precision']['focus']['P']['within_circle_target'])
        q['relations']['optics']['focus_m']=2
        q['relations']['optics'].update(wavelength_nm=550,f_number=32)
        self.result(q,'conditional') # diffraction alone exceeds texture period
        q['relations']['optics']={}
        self.result(q,'bound')
        q['relations']['regions'][0]['focus_detail']['sharpness']=0
        self.result(q,'conditional')
        self.result(brief('macro-detail',[region('P','primary',surface={'texture':True})],scope={'region':'P'}),'bound')

    def test_macro_detail_resolves_actual_visible_bands(self):
        surface={'texture_bands':[{'period_mm':.5,'contrast':0},{'period_mm':2,'contrast':0}]}
        q=brief('macro-detail',[region('P','primary',space={'distance_m':2},surface=surface)],
                {'focal_mm':50,'focus_m':2,'f_number':2,'circle_mm':2},scope={'region':'P'})
        self.result(q,'conditional')
        band=q['relations']['regions'][0]['surface']['texture_bands'][0]
        band['contrast']=.5
        self.result(q,'bound')
        q['relations']['optics']['focus_m']=10
        self.result(q,'conditional')
        q['relations']['optics']['focus_m']=2
        q['relations']['regions'][0]['surface']['texture_contrast']=0
        self.result(q,'bound') # zero generic band does not negate a positive explicitly separate band

    def test_macro_frame_period_compares_only_known_matching_image_plane(self):
        q=brief('macro-detail',[region('P','primary',space={'distance_m':2},
                     surface={'texture_period_frame':.0001,'texture_contrast':.6})],
                {'focal_mm':50,'sensor_mm':[36,24],'focus_m':10,'f_number':2,'circle_mm':2},scope={'region':'P'})
        self.result(q,'conditional')
        q['aspect_ratio']='9:16'
        self.result(q,'bound') # mapping between sensor and design canvas unknown

    def test_near_focus_requires_readable_relative_near_and_preserves_scope(self):
        rows=[region('P','primary',layer='far',focus='soft'),region('N',layer='near',focus='sharp')]
        self.result(brief('near-focus',rows),'bound')
        rows[0]['focus']='sharp';rows[1]['focus']='soft'
        self.result(brief('near-focus',rows),'conditional')
        self.result(brief('near-focus',rows,scope={'region':'N'}),'conditional')
        rows=[region('P','primary',space={'distance_m':8}),region('N',space={'distance_m':1})]
        p=self.result(brief('near-focus',rows),'bound')
        self.assertEqual(p['relations']['focus_targets']['N']['value'],'sharp')
        self.assertEqual(p['relations']['focus_targets']['P']['value'],'soft')
        p=self.result(brief('near-focus',rows,scope={'region':'N'}),'bound')
        self.assertEqual(p['relations']['focus_targets']['N']['value'],'sharp')
        self.assertEqual(p['relations']['focus_targets']['P']['value'],'unspecified')
        self.result(brief('near-focus',rows,scope={'region':'P'}),'conditional')


if __name__=='__main__':
    unittest.main()
