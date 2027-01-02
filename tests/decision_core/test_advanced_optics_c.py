"""Positive, opposed and unbound controls for the camera/focus extension."""
import math
import unittest
from ds.decision_engine import design, validate, validate_report


def region(id, role='support', position=None, **kw):
    return {'id':id,'role':role,**({'space':{'position_m':position}} if position is not None else {}),**kw}


def request(identity, regions=(), optics=None, scope=None, constraints=None, links=()):
    return {'techniques':[identity if scope is None else {'id':identity,'scope':scope}],
            'aspect_ratio':'3:2','constraints':constraints or {},
            'relations':{'regions':list(regions),'optics':optics or {},'links':list(links)}}


def view(origin, focal=50):
    return {'origin_m':origin,'forward':[0,0,1],'up':[0,1,0],
            'projection':'perspective','sensor_mm':[36,24],'focal_mm':focal}


class AdvancedOpticsC(unittest.TestCase):
    def result(self, req, status):
        r=design(req)
        self.assertNotEqual(r['status'],'invalid',r)
        p=r['options'][0]
        self.assertEqual(p['technique_receipts'][0]['status'],status,p['validation'])
        self.assertEqual(p['author_brief'],req)
        self.assertEqual(validate(p),p['validation'])
        self.assertEqual(validate_report(r)['status'],r['status'])
        return p['relations']['precision']

    def test_all_new_mechanisms_unknown_remain_conditional(self):
        for name in ('foreshortening','cylindrical-projection','equirectangular-projection',
                     'panini-projection','reverse-perspective','multi-viewpoint','refraction-view',
                     'radial-distortion','bokeh-structure','curved-focus','directional-focus'):
            with self.subTest(name=name):self.result(request(name),'conditional')

    def test_foreshortening_uses_actual_view_surface_orientation(self):
        req=request('foreshortening',[region('P','primary',[0,0,3],surface={'normal':[1,0,1]})],
                    scope={'region':'P'},constraints={'projection':'orthographic'})
        p=self.result(req,'bound')
        self.assertAlmostEqual(p['camera']['view_facts']['P']['orientation_cosine'],math.sqrt(.5))
        req['relations']['regions'][0]['surface']['normal']=[0,0,1]
        self.result(req,'conditional')
        req['relations']['regions'].append(region('R',position=[0,0,3],surface={'normal':[1,0,1]}))
        self.result(req,'conditional')

    def test_three_angular_projections_are_distinct_and_do_not_guess_fov(self):
        points={}
        for name,kind in [('cylindrical-projection','cylindrical'),('equirectangular-projection','equirectangular'),('panini-projection','panini')]:
            req=request(name,[region('P','primary',[1,1,2])],{'angular_span_deg':[120,100], 'panini_compression':1})
            p=self.result(req,'bound');camera=p['camera']
            self.assertEqual(camera['projection_geometry']['model'],kind)
            points[name]=camera['projection_geometry']['points']['P']['point']
            self.assertIsNone(camera['horizontal_fov_deg'])
            req['relations']['optics'].pop('angular_span_deg')
            self.result(req,'conditional')
        self.assertEqual(len({tuple(p) for p in points.values()}),3)
        phi=math.atan2(1,2);theta=math.atan2(1,math.hypot(1,2))
        self.assertAlmostEqual(points['cylindrical-projection'][0],.5+phi/math.radians(120))
        self.assertAlmostEqual(points['equirectangular-projection'][1],.5-theta/math.radians(100))

    def test_reverse_perspective_uses_parallel_spatial_edges(self):
        rows=[region('P','primary',[-1,0,2],anchor=[.4,.8]),region('A',position=[-1,0,4],anchor=[.2,.3]),
              region('B',position=[1,0,2],anchor=[.6,.8]),region('C',position=[1,0,4],anchor=[.8,.3])]
        links=[{'from':'P','to':'A','kind':'projection-edge'},{'from':'B','to':'C','kind':'projection-edge'}]
        req=request('reverse-perspective',rows,links=links)
        self.result(req,'bound')
        req['relations']['regions'][1]['anchor']=[.45,.3]
        req['relations']['regions'][3]['anchor']=[.55,.3]
        self.result(req,'conditional')
        req['relations']['links'][1]['coverage']=0
        self.result(req,'conditional')

    def test_multiple_viewpoints_have_distinct_actual_centers_and_local_bindings(self):
        rows=[region('P','primary',space={'position_m':[0,0,4],'view_id':'L'}),
              region('Q',space={'position_m':[0,0,4],'view_id':'R'})]
        req=request('multi-viewpoint',rows,{'views':{'L':view([-1,0,0]),'R':view([1,0,0])}},scope={'regions':['P','Q']})
        p=self.result(req,'bound');points=p['camera']['projection_geometry']['points']
        self.assertGreater(points['P']['point'][0],points['Q']['point'][0])
        req['relations']['optics']['views']['R']['origin_m']=[-1,0,0]
        self.result(req,'conditional')
        req['relations']['optics']['views']['R']['origin_m']=[1,0,0]
        req['techniques'][0]['scope']={'regions':['P']}
        self.result(req,'conditional')

    def test_refraction_requires_actual_compatible_bent_view_ray(self):
        x=2/(3*math.sqrt(5));z=math.sqrt(1-x*x)
        rows=[region('P','primary',[1,0,2],surface={'transmission':'transparent','transmission_factor':.8,'normal':[0,0,1],'refractive_index':1.5}),
              region('Q',position=[1+x,0,2+z])]
        links=[{'from':'P','to':'Q','kind':'refracts','incident_refractive_index':1}]
        req=request('refraction-view',rows,scope={'link':0},links=links)
        p=self.result(req,'bound');self.assertGreater(p['camera']['refractions'][0]['bend_deg'],0)
        req['relations']['regions'][0]['surface']['transmission_factor']=0
        self.result(req,'conditional')
        req['relations']['regions'][0]['surface']['transmission_factor']=.8
        req['relations']['regions'][1]['space']['position_m']=[2,0,3]
        self.result(req,'conditional')

    def test_radial_distortion_changes_known_off_axis_mapping(self):
        req=request('radial-distortion',[region('P','primary',[.5,0,2]),region('Q',position=[0,0,2])],
                    {'sensor_mm':[36,24],'focal_mm':50,'radial_coefficients':[.2]},scope={'region':'P'},constraints={'projection':'perspective'})
        p=self.result(req,'bound');point=p['camera']['projection_geometry']['points']['P']
        self.assertGreater(point['point'][0],point['undistorted_point'][0])
        req['techniques'][0]['scope']={'region':'Q'}
        self.result(req,'conditional')
        req['techniques'][0]['scope']={'region':'P'}
        req['relations']['optics']['radial_coefficients']=[0]
        self.result(req,'conditional')

    def test_bokeh_has_nonzero_local_optical_defocus(self):
        req=request('bokeh-structure',[region('P','primary',position=[0,0,3],focus_detail={'bokeh':'elliptical'})],
                    {'focal_mm':50,'focus_m':2,'f_number':2},scope={'region':'P'})
        self.result(req,'bound')
        req['relations']['optics']['focus_m']=3
        self.result(req,'conditional')
        req['relations']['optics'].pop('focus_m')
        self.result(req,'conditional')

    def test_curved_focus_uses_local_surface_not_flat_focal_distance(self):
        rows=[region('P','primary',[1,0,3.5]),region('Q',position=[0,0,3])]
        req=request('curved-focus',rows,{'focal_mm':50,'focus_m':3,'f_number':2,'focus_curvature_per_m':[.5,0]},scope={'region':'P'})
        p=self.result(req,'bound')
        self.assertEqual(p['focus']['P']['focus_distance_m'],3.5)
        self.assertEqual(p['focus']['P']['defocus_mm'],0)
        req['techniques'][0]['scope']={'region':'Q'}
        self.result(req,'conditional')
        req['techniques'][0]['scope']={'region':'P'}
        req['relations']['optics']['focus_curvature_per_m']=[0,0]
        self.result(req,'conditional')

    def test_directional_focus_requires_actual_unequal_axes_and_orientation(self):
        rows=[region('P','primary',[0,0,3],focus_detail={'blur_axes_mm':[.05,.1],'blur_angle_deg':35})]
        req=request('directional-focus',rows,scope={'region':'P'})
        self.result(req,'bound')
        req['relations']['regions'][0]['focus_detail']['blur_axes_mm']=[.05,.05]
        self.result(req,'conditional')
        req['relations']['regions'][0]['focus_detail']={'blur_axes_mm':[.05,.1]}
        self.result(req,'conditional')

    def test_actual_vanishing_lines_may_intersect_outside_canvas(self):
        rows=[region('P','primary',[-1,0,2],anchor=[.1,.9]),region('A',position=[-1,0,4],anchor=[.8,.5]),
              region('B',position=[1,0,2],anchor=[.4,.9]),region('C',position=[1,0,4],anchor=[.95,.5])]
        links=[{'from':'P','to':'A','kind':'projection-edge'},{'from':'B','to':'C','kind':'projection-edge'}]
        req=request('one-point',rows,links=links)
        p=self.result(req,'bound');g=p['camera']['vanishing_groups'][0]
        self.assertAlmostEqual(g['point'][0],1.5);self.assertAlmostEqual(g['point'][1],.1)
        req['relations']['regions'][3]['anchor']=[.9,.5]
        req['relations']['regions'][1]['anchor']=[.6,.5] # parallel image lines for known retreating directions
        self.result(req,'conditional')

    def test_shift_is_not_in_itself_vertical_correction(self):
        req=request('shift-corrected',[region('P','primary',[0,0,3])],{'sensor_mm':[36,24],'focal_mm':50,'shift_mm':[0,3]},
                    constraints={'projection':'perspective','pitch_deg':0,'roll_deg':0})
        p=self.result(req,'bound')
        self.assertEqual(p['camera']['projection_geometry']['points']['P']['point'],[.5,.375])
        req['constraints']['pitch_deg']=20
        self.result(req,'conditional')
        req['constraints']['pitch_deg']=0;req['relations']['optics']['shift_mm']=[3,0]
        self.result(req,'conditional')

    def test_telephoto_compression_requires_equal_primary_scale_comparison(self):
        rows=[region('P','primary',[0,0,10]),region('Q',position=[0,0,12])]
        req=request('telephoto',rows,{'sensor_mm':[36,24],'focal_mm':100,'views':{'near':view([0,0,5],50)}})
        p=self.result(req,'bound');pair=p['camera']['view_comparisons'][0]
        self.assertTrue(pair['primary_scale_equal'])
        self.assertTrue(pair['compression_in_base'])
        req['relations']['optics']['views']['near']['focal_mm']=100
        self.result(req,'conditional')

    def test_designated_view_retains_original_point_and_known_alternate(self):
        rows=[region('P','primary',space={'position_m':[0,0,4],'view_id':'L'},anchor=[.5+50/(4*36),.5]),
              region('Q',space={'position_m':[0,0,4],'view_id':'R'})]
        req=request('multi-viewpoint',rows,{'sensor_mm':[36,24],'focal_mm':50,
                    'views':{'L':view([-1,0,0]),'R':view([1,0,0])}})
        p=self.result(req,'bound');row=p['camera']['projection_geometry']['points']['P']
        self.assertEqual(row['base_projection_point'],[.5,.5])
        self.assertAlmostEqual(row['authored_anchor_delta'][0],0)

    def test_parallel_projection_and_fisheye_variants_have_actual_mapping(self):
        req=request('orthographic',[region('P','primary',[.5,.2,3])],{'parallel_extent_m':[3,2]})
        p=self.result(req,'bound')
        self.assertAlmostEqual(p['camera']['projection_geometry']['points']['P']['point'][0],.5+.5/3)
        req=request('oblique-projection',[region('P','primary',[0,0,2])],{'parallel_extent_m':[4,4],'oblique_depth_scale':.5,'oblique_angle_deg':0})
        p=self.result(req,'bound');self.assertEqual(p['camera']['projection_geometry']['points']['P']['point'],[.75,.5])
        req=request('fisheye',[region('P','primary',[1,1,2])],{'angular_span_deg':[180,180],'fisheye_mapping':'equidistant'})
        eq=self.result(req,'bound')['camera']['projection_geometry']['points']['P']['point']
        req['relations']['optics']['fisheye_mapping']='stereographic'
        st=self.result(req,'bound')['camera']['projection_geometry']['points']['P']['point']
        self.assertNotEqual(eq,st)
        req=request('isometric',[region('P','primary',[0,0,3])],{'views':{'iso':{'origin_m':[0,0,0],'projection':'isometric','forward':[1,1,1],'up':[0,1,0],'parallel_extent_m':[3,2]}}})
        scales=self.result(req,'bound')['camera']['parallel_axis_scales']['iso']
        self.assertAlmostEqual(scales[0],scales[1]);self.assertAlmostEqual(scales[1],scales[2])

    def test_ideal_depth_limits_and_diffraction_are_separate_optical_quantities(self):
        rows=[region('P','primary',[0,0,2]),region('Q',position=[0,0,4])]
        req=request('deep-focus',rows,{'focal_mm':50,'focus_m':3,'f_number':2,'circle_mm':.025,'wavelength_nm':550})
        p=self.result(req,'conditional');f=p['focus']['P'];cam=p['camera']
        self.assertAlmostEqual(cam['hyperfocal_m'],50.05)
        self.assertAlmostEqual(cam['diffraction_airy_diameter_mm'],.002684)
        self.assertEqual(f['defocus_side'],'near');self.assertEqual(p['focus']['Q']['defocus_side'],'far')
        self.assertGreater(f['depth_limits']['far_m']-3,3-f['depth_limits']['near_m'])
        req['relations']['optics']['focus_m']=50.05
        f=self.result(req,'conditional')['focus']['P'];self.assertTrue(f['depth_limits']['far_unbounded']);self.assertIsNone(f['depth_limits']['far_m'])
        req['relations']['optics'].pop('wavelength_nm')
        self.assertNotIn('diffraction_airy_diameter_mm',self.result(req,'conditional')['camera'])

    def test_soft_focus_core_and_halo_remain_distinct_authored_optical_targets(self):
        rows=[region('P','primary',[0,0,3],focus='soft',focus_detail={'blur_core_halo_mm':[.01,.1],'edge_transition':.3})]
        req=request('selective-focus',rows,{'focal_mm':50,'focus_m':3,'f_number':2,'circle_mm':.02})
        f=self.result(req,'bound')['focus']['P'];self.assertTrue(f['core_within_circle_target']);self.assertTrue(f['distinct_halo'])
        req['relations']['regions'][0]['focus_detail']['blur_core_halo_mm']=[.1,.1]
        f=self.result(req,'conditional')['focus']['P'];self.assertFalse(f['core_within_circle_target']);self.assertFalse(f['distinct_halo'])

    def test_mirror_virtual_image_distance_is_not_surface_distance(self):
        rows=[region('P','primary',[0,0,5],surface={'normal':[0,0,1],'reflectance':'mirror'},focus_detail={'optical_distance_m':8}),
              region('Q',position=[0,0,2])]
        req=request('reflection-view',rows,{'focal_mm':50,'focus_m':8,'f_number':2},scope={'link':0},links=[{'from':'P','to':'Q','kind':'mirror'}])
        p=self.result(req,'bound');v=p['camera']['reflected_views'][0]
        self.assertAlmostEqual(v['virtual_image_distance_m'],8)
        self.assertEqual(p['space']['P']['distance_m'],5);self.assertEqual(p['focus']['P']['distance_m'],8)
        req['relations']['regions'][0].pop('focus_detail')
        p=self.result(req,'bound');self.assertEqual(p['focus']['P']['distance_m'],5)

    def test_focus_stack_requires_authored_merge_intent_and_distinct_assigned_source_planes(self):
        rows=[region('P','primary',[0,0,2],focus_detail={'plane_index':0}),region('Q',position=[0,0,4],focus_detail={'plane_index':1})]
        req=request('deep-focus',rows,{'focal_mm':50,'f_number':2,'circle_mm':.025,'focus_planes_m':[2,4],'focus_composite':'stacked'})
        p=self.result(req,'bound');self.assertTrue(p['camera']['focus_stack_plan']['complete'])
        req['relations']['regions'][1]['focus_detail']['plane_index']=0
        self.assertFalse(self.result(req,'conditional')['camera']['focus_stack_plan']['complete'])

    def test_sensor_reference_does_not_compare_author_frame_without_native_fit(self):
        req=request('radial-distortion',[region('P','primary',[.5,0,2],anchor=[.4,.5])],
                    {'sensor_mm':[36,24],'focal_mm':50,'radial_coefficients':[.2]},constraints={'projection':'perspective'})
        req['aspect_ratio']='9:16'
        p=self.result(req,'conditional');point=p['camera']['projection_geometry']['points']['P']
        self.assertFalse(point['native_frame_compatible']);self.assertNotIn('authored_anchor_delta',point)

    def test_refracted_view_requires_nonzero_bend_not_equal_indices(self):
        rows=[region('P','primary',[1,0,2],surface={'transmission':'transparent','normal':[0,0,1],'refractive_index':1}),
              region('Q',position=[2,0,4])]
        req=request('refraction-view',rows,scope={'link':0},links=[{'from':'P','to':'Q','kind':'refracts','incident_refractive_index':1}])
        p=self.result(req,'conditional');self.assertEqual(p['camera']['refractions'][0]['bend_deg'],0)

    def test_duplicated_world_line_cannot_prove_reverse_view(self):
        rows=[region('P','primary',[-1,0,2],anchor=[.4,.8]),region('A',position=[-1,0,4],anchor=[.2,.3]),
              region('B',position=[-1,0,2],anchor=[.6,.8]),region('C',position=[-1,0,4],anchor=[.8,.3])]
        links=[{'from':'P','to':'A','kind':'projection-edge'},{'from':'B','to':'C','kind':'projection-edge'}]
        self.result(request('reverse-perspective',rows,links=links),'conditional')

    def test_focus_stack_duplicate_plane_indices_are_not_distinct_focus_distances(self):
        rows=[region('P','primary',[0,0,2],focus_detail={'plane_index':0}),region('Q',position=[0,0,2],focus_detail={'plane_index':1})]
        req=request('deep-focus',rows,{'focal_mm':50,'f_number':2,'circle_mm':.025,'focus_planes_m':[2,2],'focus_composite':'stacked'})
        self.assertFalse(self.result(req,'bound')['camera']['focus_stack_plan']['complete'])

    def test_panini_outside_mathematical_monotonic_domain_is_not_mapped(self):
        req=request('panini-projection',[region('P','primary',[1,1,2])],{'angular_span_deg':[360,100],'panini_compression':2})
        self.result(req,'conditional')

    def test_designated_view_edge_compares_same_points_to_authored_geometry(self):
        l=view([-1,0,0]);base={'sensor_mm':[36,24],'focal_mm':50,'views':{'L':l}}
        a=[.5+50/(4*36),.5];b=[.5+50/(4*36),.5-50*.5/(4*24)]
        rows=[region('P','primary',space={'position_m':[0,0,4],'view_id':'L'},anchor=a),
              region('Q',space={'position_m':[0,.5,4],'view_id':'L'},anchor=b)]
        req=request('normal-perspective',rows,base,links=[{'from':'P','to':'Q','kind':'projection-edge'}])
        p=self.result(req,'bound');edge=p['camera']['designated_view_edges'][0]
        self.assertTrue(edge['matches_designated_not_base'])
        req['relations']['regions'][0]['anchor']=[.5,.5]
        self.assertFalse(self.result(req,'bound')['camera']['designated_view_edges'][0]['matches_designated_not_base'])

    def test_refraction_uses_actual_parallel_or_central_projection_and_sensor_extent(self):
        x=2/(3*math.sqrt(5));z=math.sqrt(1-x*x)
        surf={'transmission':'transparent','normal':[0,0,1],'refractive_index':1.5}
        rows=[region('P','primary',[1,0,2],surface=surf),region('Q',position=[1+x,0,2+z])]
        links=[{'from':'P','to':'Q','kind':'refracts','incident_refractive_index':1}]
        req=request('refraction-view',rows,scope={'link':0},links=links,constraints={'projection':'orthographic'})
        self.result(req,'conditional');req['constraints']['projection']='perspective';self.result(req,'bound')
        req['relations']['regions'][0]['space']['view_id']='local'
        req['relations']['optics']['views']={'local':{'origin_m':[0,0,0],'forward':[0,0,1],'up':[0,1,0],'projection':'orthographic','parallel_extent_m':[4,4]}}
        self.result(req,'conditional')
        req['relations']['regions'][0]['space']={'position_m':[10,0,1]};req['relations']['optics']={'focal_mm':50,'sensor_mm':[36,24]}
        x=10/math.sqrt(101)/1.5;z=math.sqrt(1-x*x)
        req['relations']['regions'][1]['space']['position_m']=[10+x,0,1+z]
        self.result(req,'conditional')

    def test_known_opposite_side_mirror_is_not_a_reflected_view(self):
        rows=[region('P','primary',[0,0,5],surface={'normal':[0,0,1],'reflectance':'mirror'}),region('Q',position=[0,0,7])]
        req=request('reflection-view',rows,scope={'link':0},links=[{'from':'P','to':'Q','kind':'mirror'}])
        self.result(req,'conditional');req['relations']['regions'][1]['space']['position_m']=[0,0,2]
        p=self.result(req,'bound');self.assertEqual(p['camera']['reflected_views'][0]['virtual_image_distance_m'],8)

    def test_reverse_perspective_does_not_treat_crossed_edges_as_divergence(self):
        rows=[region('P','primary',[-1,0,2],anchor=[.4,.8]),region('A',position=[-1,0,4],anchor=[.8,.3]),
              region('B',position=[1,0,2],anchor=[.6,.8]),region('C',position=[1,0,4],anchor=[.2,.3])]
        links=[{'from':'P','to':'A','kind':'projection-edge'},{'from':'B','to':'C','kind':'projection-edge'}]
        req=request('reverse-perspective',rows,links=links);self.result(req,'conditional')
        rows[1]['anchor']=[.2,.3];rows[3]['anchor']=[.8,.3];self.result(req,'bound')

    def test_finite_vanishing_concurrency_is_scale_relative(self):
        for d in (1e-1,1e-200):
            rows=[region('P','primary',[-1,0,2],anchor=[4*d,2*d]),region('A',position=[-1,0,4],anchor=[2*d,d]),
                  region('B',position=[0,0,2],anchor=[2*d,4*d]),region('C',position=[0,0,4],anchor=[d,2*d]),
                  region('D',position=[1,0,2],anchor=[d,3*d]),region('E',position=[1,0,4],anchor=[4*d,3*d])]
            links=[{'from':a,'to':b,'kind':'projection-edge'} for a,b in [('P','A'),('B','C'),('D','E')]]
            req=request('one-point',rows,links=links);self.result(req,'conditional')
            rows[-1]['anchor']=[2*d,6*d];self.result(req,'bound')

    def test_panini_and_rectilinear_intermediate_scales_remain_finite(self):
        span=1e-18
        req=request('panini-projection',[region('P','primary',[math.tan(math.radians(span/4)),.1,1])],{'angular_span_deg':[span,100],'panini_compression':1e308})
        p=self.result(req,'bound');self.assertAlmostEqual(p['camera']['projection_geometry']['points']['P']['point'][0],.75)
        req=request('normal-perspective',[region('P','primary',[2.5e299,0,1e-300])],{'sensor_mm':[1e300,1e300],'focal_mm':1e-300})
        req['aspect_ratio']='1:1'
        out=design(req);self.assertTrue(out['options']);self.assertEqual(validate_report(out)['status'],out['status'])
        self.assertAlmostEqual(out['options'][0]['relations']['precision']['camera']['projection_geometry']['points']['P']['point'][0],.75)

    def test_diffraction_uses_aperture_ratio_and_wavelength_without_focal_length(self):
        req=request('deep-focus',[region('P','primary',[0,0,3])],{'f_number':16,'wavelength_nm':550})
        p=self.result(req,'bound');self.assertAlmostEqual(p['camera']['diffraction_airy_diameter_mm'],.021472)
        self.assertNotIn('hyperfocal_m',p['camera'])

    def test_known_infinite_world_direction_must_agree_with_screen_projection(self):
        rows=[region('P','primary',[-1,0,2],anchor=[.25,.5]),region('A',position=[-1,0,4],anchor=[.375,.5]),
              region('B',position=[1,1,2],anchor=[.75,.125]),region('C',position=[1,1,4],anchor=[.625,.3125]),
              region('D',position=[0,-1,3],anchor=[.2,.2]),region('E',position=[1,-1,3],anchor=[.2,.4]),
              region('F',position=[0,1,3],anchor=[.7,.2]),region('G',position=[1,1,3],anchor=[.7,.4])]
        links=[{'from':a,'to':b,'kind':'projection-edge'} for a,b in [('P','A'),('B','C'),('D','E'),('F','G')]]
        req=request('one-point',rows,{'focal_mm':18,'sensor_mm':[36,24]},links=links)
        self.result(req,'conditional');rows[5]['anchor']=[.4,.2];rows[7]['anchor']=[.9,.4];rows[6]['anchor']=[.7,.4]
        self.result(req,'bound')

    def test_two_point_requires_distinct_finite_projection_points(self):
        rows=[region('A','primary',[-1,0,2],anchor=[.1,.1]),region('B',position=[-1,0,4],anchor=[.3,.3]),
              region('C',position=[1,0,2],anchor=[.9,.1]),region('D',position=[1,0,4],anchor=[.7,.3]),
              region('E',position=[-1,-1,2],anchor=[.1,.9]),region('F',position=[-.5,-1,3],anchor=[.3,.7]),
              region('G',position=[1,1,2],anchor=[.9,.9]),region('H',position=[1.5,1,3],anchor=[.7,.7])]
        links=[{'from':a,'to':b,'kind':'projection-edge'} for a,b in [('A','B'),('C','D'),('E','F'),('G','H')]]
        req=request('two-point',rows,links=links);self.result(req,'conditional')
        rows[5]['anchor']=[.4,.7];rows[7]['anchor']=[.8,.7];self.result(req,'bound')

    def test_designated_view_link_cannot_replace_known_author_endpoints(self):
        l=view([-1,0,0]);base={'sensor_mm':[36,24],'focal_mm':50,'views':{'L':l}}
        a=[.5+50/(4*36),.5];b=[.5+50/(4*36),.5-50*.5/(4*24)]
        rows=[region('P','primary',space={'position_m':[0,0,4],'view_id':'L'},anchor=[.5,.5]),
              region('Q',space={'position_m':[0,.5,4],'view_id':'L'},anchor=[.5,b[1]])]
        req=request('normal-perspective',rows,base,links=[{'from':'P','to':'Q','kind':'projection-edge','points':[a,b]}])
        p=self.result(req,'bound');self.assertFalse(any(e['matches_designated_not_base'] for e in p['camera'].get('designated_view_edges',[])))
        rows[0]['anchor']=a;rows[1]['anchor']=b
        self.assertTrue(self.result(req,'bound')['camera']['designated_view_edges'][0]['matches_designated_not_base'])

    def test_curved_physical_focus_inside_actual_focal_distance_is_unconfirmed(self):
        req=request('curved-focus',[region('P','primary',[1,0,1])],{'focal_mm':50,'focus_m':1,'f_number':2,'focus_curvature_per_m':[-.99,0]})
        self.result(req,'conditional');req['relations']['optics']['focus_curvature_per_m']=[.1,0];self.result(req,'bound')

    def test_isometric_assigned_view_actual_axes_not_equal(self):
        v={'origin_m':[0,0,0],'forward':[0,0,1],'up':[0,1,0],'projection':'isometric','parallel_extent_m':[3,2]}
        req=request('isometric',[region('P','primary',space={'position_m':[0,0,3],'view_id':'iso'})],{'views':{'iso':v}})
        self.result(req,'conditional');v['forward']=[1,1,1];self.result(req,'bound')
