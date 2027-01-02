"""Advanced light/surface mechanisms require actual scoped author evidence."""
import copy
import unittest
from ds.decision_engine import design, validate_report
from ds.decision_catalog import catalog


def region(rid, **kw):
    return {'id':rid,'role':'primary' if rid=='P' else 'support',**kw}


def light(lid='L',**kw):
    return {'id':lid,'role':'key','strength':1,**kw}


def effect(rid='P',**kw):
    return {'region':rid,'kind':'diffuse','strength':1,**kw}


def shot(name,scope,regions,lights=(),shadows=(),links=()):
    return {'techniques':[{'id':name,'scope':scope}],
            'relations':{'regions':regions,'lights':list(lights),'shadows':list(shadows),'links':list(links)}}


def pos(x,y,z):
    return {'position_m':[x,y,z]}


class AdvancedLightSurfaceD(unittest.TestCase):
    def verify(self,brief,status='bound'):
        out=design(brief)
        self.assertIn(out['status'],('valid','conditional'),out)
        plan=out['options'][0]
        self.assertEqual(plan['technique_receipts'][0]['status'],status,plan['technique_receipts'])
        self.assertEqual(plan['author_brief'],brief)
        self.assertEqual(validate_report(out)['status'],out['status'])
        return plan['relations']

    def test_motivated_light(self):
        r=[region('P'),region('E',box=[.1,.1,.1,.1])]
        l={'id':'L','role':'practical','strength':1,'emitter':'E','effects':[effect()]}
        b=shot('motivated-light',{'light':'L'},r,[l])
        self.verify(b)
        b['relations']['lights'][0]['role']='key'
        self.verify(b)
        b['relations']['lights'][0]['effects'][0]['strength']=0
        self.verify(b,'conditional')
        b['relations']['lights'][0]['effects'][0]['strength']=1
        del b['relations']['lights'][0]['emitter']
        self.verify(b,'conditional')

    def test_transmitted_light(self):
        r=[region('P'),region('A',surface={'transmission':'transparent'})]
        l=light(effects=[effect(path=[{'region':'A','interaction':'transmission','factor':.8}])])
        b=shot('transmitted-light',{'light':'L'},r,[l])
        self.verify(b)
        l['effects'][0]['path'][0]['factor']=0
        self.verify(b,'conditional')
        l['effects'][0]['path'][0]['factor']=.8
        del r[1]['surface']
        self.verify(b,'conditional')

    def test_colored_shadow(self):
        r=[region('P'),region('A'),region('B')]
        l=[light(color_hex='#FF0000'),
           {'id':'B','role':'fill','strength':1,'color_hex':'#0000FF','effects':[effect(direct=True,coverage=1)]}]
        s=[{'light':'L','blocker':'A','receiver':'P','coverage':1}]
        b=shot('colored-shadow',{'region':'P'},r,l,s)
        self.verify(b)
        l[1]['color_hex']='#800000'
        self.verify(b,'conditional')
        l[1]['color_hex']='#0000FF'
        l[1]['effects'][0]['region']='B'
        self.verify(b,'conditional')
        l[1]['effects'][0]['region']='P'
        l[1]['effects'][0]['coverage']=.1;s[0]['coverage']=.2
        self.verify(b,'conditional')

    def test_ambient_occlusion_and_contact(self):
        r=[region('P',box=[.4,.4,.3,.3]),region('A',box=[.3,.3,.1,.1])]
        l=[{'id':'L','role':'ambient','strength':1,'quality':'diffuse'}]
        s=[{'light':'L','blocker':'A','receiver':'P','coverage':.3,'contact_point':[.4,.4]}]
        links=[{'from':'A','to':'P','kind':'contacts','contact_point':[.4,.4]}]
        b=shot('ambient-occlusion',{'region':'P'},r,l,s,links)
        self.verify(b)
        links[0]['contact_point']=[.9,.9]
        self.verify(b,'conditional')
        del s[0]['contact_point']
        self.verify(b)
        l[0]['role']='key'
        self.verify(b,'conditional')

    def test_contact_hardening(self):
        r=[region('P',anchor=[.5,.5],space=pos(0,0,5),surface={'normal':[0,0,1]}),
           region('A',anchor=[.5,.5],space=pos(0,0,5)),
           region('B',space=pos(0,0,4))]
        l=[light(azimuth_deg=0,elevation_deg=0,angular_size_deg=20)]
        s=[{'light':'L','blocker':'A','receiver':'P','coverage':.2,'edge_softness':.1,'contact_point':[.5,.5]},
           {'light':'L','blocker':'B','receiver':'P','coverage':.2,'edge_softness':.8}]
        links=[{'from':'A','to':'P','kind':'contacts','contact_point':[.5,.5],'point_m':[0,0,5]}]
        b=shot('contact-hardening',{'light':'L'},r,l,s,links)
        self.verify(b)
        s[1]['edge_softness']=.05
        self.verify(b,'conditional')
        s[1]['edge_softness']=.8;l[0]['angular_size_deg']=0
        self.verify(b,'conditional')

    def test_finite_area_wrap(self):
        r=[region('P',surface={'normal':[0,0,1]}),region('A',surface={'normal':[1,0,-.3]})]
        l=[light(azimuth_deg=0,elevation_deg=0,angular_size_deg=120,
                 effects=[effect(direct=True),effect('A',direct=True)])]
        b=shot('wrap-light',{'light':'L'},r,l)
        g=self.verify(b)
        self.assertLess(g['illumination']['A'][0]['incidence_cosine'],0)
        self.assertGreater(g['illumination']['A'][0]['angular_reach_cosine'],0)
        l[0]['effects'][1]['strength']=0
        self.verify(b,'conditional')
        l[0]['effects'][1]['strength']=1;l[0]['angular_size_deg']=1
        self.assertEqual(design(b)['status'],'invalid')

    def test_distance_falloff(self):
        r=[region('P',space=pos(0,0,3),surface={'normal':[0,0,1]}),
           region('A',space=pos(0,0,4),surface={'normal':[0,0,1]}),
           region('E',space=pos(0,0,2))]
        l=[light(geometry='isotropic-point',emitter='E',
                 effects=[effect(direct=True),effect('A',direct=True)])]
        b=shot('distance-falloff',{'light':'L'},r,l)
        g=self.verify(b)
        self.assertEqual(g['illumination']['P'][0]['point_distance_m'],1)
        self.assertAlmostEqual(g['illumination']['A'][0]['cosine_inverse_square'],.25)
        del l[0]['geometry']
        self.verify(b,'conditional')
        l[0]['geometry']='isotropic-point';r[1]['space']=pos(0,0,3)
        self.verify(b,'conditional')

    def test_caustics_requires_real_ray_convergence(self):
        r=[region('P'),region('A',surface={'transmission':'transparent'}),region('B',surface={'transmission':'transparent'})]
        def ray(rid,mid):
            return effect(path=[{'region':rid,'interaction':'transmission'}],
                          ray_points_m=[[0,0,1],mid,[0,0,3]])
        l=[light(effects=[ray('A',[-1,0,2]),ray('B',[1,0,2])])]
        b=shot('caustics',{'light':'L'},r,l)
        self.verify(b)
        l[0]['effects'][1]['ray_points_m'][-1]=[.5,0,3]
        self.verify(b,'conditional')
        del l[0]['effects'][1]['ray_points_m']
        self.verify(b,'conditional')

    def test_new_light_metadata_and_unknown_context(self):
        for name in ('motivated-light','transmitted-light','colored-shadow','ambient-occlusion',
                     'contact-hardening','wrap-light','distance-falloff','caustics'):
            rows=catalog(identity=name)
            self.assertEqual(len(rows),1)
            self.assertTrue(rows[0]['observable'] and rows[0]['boundary'])
        b=shot('transmitted-light',{'light':'L'},[region('P')],[light()])
        self.verify(b,'conditional')

    def surface_shot(self,name,surface,**kw):
        r=region('P',space=pos(0,0,3),surface={'normal':[.8,0,.6],'reflectance':'glossy',**surface})
        l=light(azimuth_deg=0,elevation_deg=0,effects=[effect(kind='specular',direct=True)])
        b=shot(name,{'region':'P'},[r],[l])
        b.update(kw)
        return b

    def test_anisotropic_specular(self):
        b=self.surface_shot('anisotropic-specular',{'anisotropy':.7,'texture_angle_deg':35})
        self.verify(b)
        s=b['relations']['regions'][0]['surface']
        s['anisotropy']=0;self.verify(b,'conditional')
        s['anisotropy']=.7;del s['texture_angle_deg'];self.verify(b,'conditional')

    def test_fresnel_grazing(self):
        b=self.surface_shot('fresnel-grazing',{'metallic':0,'refractive_index':1.5,'surrounding_refractive_index':1})
        g=self.verify(b)
        interface=g['precision']['texture']['P']['dielectric_interface']
        self.assertAlmostEqual(interface['normal_reflectance'],.04)
        self.assertGreater(interface['view_reflectance'],.04)
        s=b['relations']['regions'][0]['surface']
        s['refractive_index']=1;self.verify(b,'conditional')
        s['refractive_index']=1.5;del s['surrounding_refractive_index'];self.verify(b,'conditional')
        s['surrounding_refractive_index']=1;s['normal']=[0,0,1];self.verify(b,'conditional')

    def test_fiber_sheen(self):
        b=self.surface_shot('fiber-sheen',{'fiber_sheen':.6})
        self.verify(b)
        s=b['relations']['regions'][0]['surface'];s['fiber_sheen']=0;self.verify(b,'conditional')
        s['fiber_sheen']=.6
        b['relations']['lights'][0]['effects'][0]['strength']=0
        self.verify(b,'conditional')

    def test_dual_lobe_highlight(self):
        b=self.surface_shot('dual-lobe-highlight',{'roughness':.5,'coat_roughness':.1,'coat_strength':.6})
        self.verify(b)
        s=b['relations']['regions'][0]['surface'];s['coat_roughness']=.5;self.verify(b,'conditional')
        s['coat_roughness']=.1;s['coat_strength']=0;self.verify(b,'conditional')

    def test_angle_dependent_color(self):
        b=self.surface_shot('angle-dependent-color',{'angular_colors':[
            {'angle_deg':0,'hex':'#FF0000'},{'angle_deg':90,'hex':'#0000FF'}]})
        self.verify(b)
        s=b['relations']['regions'][0]['surface'];s['angular_colors'][1]['hex']='#800000'
        self.verify(b,'conditional')
        s['angular_colors'][1]['hex']='#0000FF';b['relations']['regions'][0].pop('space')
        self.verify(b,'conditional')

    def test_multiscale_texture(self):
        b=self.surface_shot('multiscale-texture',{'texture_bands':[{'period_mm':.2,'contrast':.5},{'period_mm':2,'contrast':.7}]})
        b['relations']['optics']={'focal_mm':50}
        g=self.verify(b)
        bands=g['precision']['texture']['P']['projected_texture_bands']
        self.assertEqual(len(bands),2)
        self.assertAlmostEqual(bands[1]['projected_period_mm']/bands[0]['projected_period_mm'],10)
        b['relations']['regions'][0]['surface']['texture_bands'][0]['contrast']=0
        self.verify(b,'conditional')

    def test_thickness_absorption(self):
        b=self.surface_shot('thickness-absorption',{'absorption_per_mm':.2,'optical_thickness_mm':5,'transmission':'translucent'})
        b['relations']['lights'][0]['effects'][0]['kind']='transmission'
        g=self.verify(b)
        self.assertAlmostEqual(g['illumination']['P'][0]['transport'][0]['absorption_transmittance'],.36787944117)
        s=b['relations']['regions'][0]['surface'];s['absorption_per_mm']=0;self.verify(b,'conditional')
        s['absorption_per_mm']=.2;del s['optical_thickness_mm'];self.verify(b,'conditional')

    def test_texture_metadata_and_unrelated_positive_carrier(self):
        for name in ('anisotropic-specular','fresnel-grazing','fiber-sheen','dual-lobe-highlight',
                     'angle-dependent-color','multiscale-texture','thickness-absorption'):
            rows=catalog(identity=name)
            self.assertEqual(len(rows),1)
            self.assertTrue(rows[0]['observable'] and rows[0]['boundary'])
        b=self.surface_shot('anisotropic-specular',{'anisotropy':.8,'texture_angle_deg':20})
        other=copy.deepcopy(b['relations']['regions'][0]);other.update(id='X',role='support')
        b['relations']['regions'].append(other)
        b['techniques'][0]['scope']={'region':'X'}
        self.verify(b,'conditional')

    def test_projected_pattern_without_shadow(self):
        r=[region('P'),region('A',surface={'texture':True})]
        l=light(azimuth_deg=0,elevation_deg=0,effects=[effect(coverage=.5,pattern_source='A')])
        b=shot('gobo',{'light':'L'},r,[l])
        b['available']={'shadow_carrier':False}
        self.verify(b)
        del r[1]['surface'];self.verify(b,'conditional')
        r[1]['surface']={'texture':True};l['effects'][0]['pattern_source']='P'
        self.verify(b,'conditional')

    def test_beam_and_emitter_shape_use_actual_receiver_geometry(self):
        r=[region('P',space=pos(0,0,3)),region('A',space=pos(1,0,3)),region('E',space=pos(0,0,2))]
        l=light(emitter='E',geometry='area',angular_span_deg=[40,10],
                beam_axis=[0,0,1],beam_profile=[{'angle_deg':0,'gain':1},{'angle_deg':90,'gain':0}],
                effects=[effect(direct=True),effect('A',direct=True)])
        b=shot('motivated-light',{'light':'L'},r,[l])
        r[-1]['anchor']=[.1,.1]
        g=self.verify(b)
        a=g['illumination']['A'][0]
        self.assertAlmostEqual(a['beam_off_axis_deg'],45)
        self.assertAlmostEqual(a['beam_gain_target'],.5)
        self.assertEqual(a['angular_aspect'],4)
        del r[1]['space']
        g=self.verify(b);self.assertNotIn('beam_gain_target',g['illumination']['A'][0])

    def test_partition_uses_authored_projected_extents_only(self):
        r=[region('P',parent='G',box=[.1,.1,.5,.5],surface={'normal':[1,0,0]}),
           region('A',parent='G',box=[.6,.2,.2,.2],surface={'normal':[-1,0,0]}),region('G')]
        l=light(azimuth_deg=90,elevation_deg=0,effects=[effect(direct=True),effect('A',direct=True)])
        l['effects'][1]['strength']=0
        b=shot('split-light',{'light':'L'},r,[l])
        g=self.verify(b);partition=g['precision']['lighting']['L'][0]['side_comparison'][0]
        self.assertEqual(partition['lit_region'],'P')
        self.assertEqual(partition['larger_projected_side'],'P')
        del r[1]['parent'];g=self.verify(b,'conditional')
        self.assertNotIn('side_comparison',g['precision']['lighting']['L'][0])
        r[1]['parent']='G'
        del r[1]['box']
        g=self.verify(b);self.assertNotIn('side_comparison',g['precision']['lighting']['L'][0])

    def test_filtered_path_and_actual_dispersion(self):
        r=[region('P'),region('A',surface={'transmission':'transparent','normal':[0,0,1],
                  'surrounding_refractive_index':1,'dispersion':[{'wavelength_nm':450,'refractive_index':1.6},
                  {'wavelength_nm':650,'refractive_index':1.5}]})]
        l=light(effects=[effect(path=[{'region':'A','interaction':'transmission','transfer_rgb':[1,.2,.1]}],
                              ray_points_m=[[0,0,1],[1,0,2],[1,0,3]])])
        b=shot('transmitted-light',{'light':'L'},r,[l])
        g=self.verify(b)
        e=g['illumination']['P'][0]
        self.assertEqual(e['relative_rgb_transfer'],[1,.2,.1])
        samples=e['transport'][0]['refraction_angles']
        self.assertLess(samples[0]['transmitted_angle_deg'],samples[1]['transmitted_angle_deg'])
        l['effects'][0]['path'][0]['transfer_rgb']=[0,0,0]
        self.verify(b,'conditional')

    def test_volume_scattering_actual_path_geometry(self):
        r=[region('P'),region('M',surface={'scattering_per_mm':.1,'absorption_per_mm':.1,'scattering_asymmetry':.5})]
        l=light(effects=[effect(path=[{'region':'M','interaction':'scattering','length_mm':5}],
                              ray_points_m=[[0,0,1],[0,0,2],[1,0,3]])])
        b=shot('volume-light',{'light':'L'},r,[l]);b['available']={'scattering_medium':True}
        g=self.verify(b)
        t=g['illumination']['P'][0]['transport'][0]
        self.assertAlmostEqual(t['unscattered_transmittance'],.36787944117)
        self.assertAlmostEqual(t['scattering_angle_deg'],45)
        self.assertGreater(t['phase_relative_to_isotropic'],0)

    def test_subsurface_return_and_micro_relief(self):
        r=[region('P',surface={'reflectance':'matte','subsurface':.6})]
        l=light(effects=[effect(path=[{'region':'P','interaction':'scattering'}])])
        b=shot('matte-finish',{'region':'P'},r,[l])
        self.verify(b)
        r[0]['surface']['subsurface']=0;self.verify(b,'conditional')
        q=self.surface_shot('micro-relief',{'texture_period_mm':1,'relief_height_mm':.1,
                       'texture_contrast':.5,'normal':[1,0,.1]})
        q['relations']['lights'][0]['effects'][0]['kind']='diffuse'
        g=self.verify(q);self.assertAlmostEqual(g['precision']['texture']['P']['relief_height_to_period'],.1)
        q['relations']['regions'][0]['surface']['relief_height_mm']=0
        self.verify(q,'conditional')

    def test_texture_connection_uses_actual_contact(self):
        r=[region('P',anchor=[.5,.5],surface={'texture_angle_deg':5}),
           region('A',anchor=[.5,.5],surface={'texture_angle_deg':175})]
        links=[{'from':'P','to':'A','kind':'contacts','contact_point':[.5,.5]}]
        b=shot('directional-grain',{'regions':['P','A']},r,links=links)
        g=self.verify(b)
        self.assertEqual(g['precision']['texture']['P']['direction_connections'][0]['angle_difference_deg'],10)
        links[0]['contact_point']=[.7,.7]
        self.verify(b,'conditional')

    def test_material_comparison_uses_same_known_new_property(self):
        r=[region('P',surface={'coat_strength':.2}),region('A',surface={'coat_strength':.8})]
        b=shot('material-contrast',{'regions':['P','A']},r)
        self.verify(b)
        r[1]['surface']={'fiber_sheen':.8};self.verify(b,'conditional')

    def test_cumulative_filter_zero_not_an_active_path(self):
        r=[region('P'),region('A',surface={'transmission':'transparent'}),
           region('B',surface={'transmission':'transparent'})]
        path=[{'region':'A','interaction':'transmission','transfer_rgb':[1,0,0]},
              {'region':'B','interaction':'transmission','transfer_rgb':[0,0,1]}]
        b=shot('transmitted-light',{'light':'L'},r,[light(effects=[effect(path=path)])])
        g=self.verify(b,'conditional')
        self.assertFalse(g['illumination']['P'][0]['active'])
        self.assertEqual(g['illumination']['P'][0]['relative_rgb_transfer'],[0,0,0])
        path[1]['transfer_rgb']=[.5,0,1]
        self.verify(b)

    def test_metallic_and_dielectric_response_is_not_color_prediction(self):
        b=self.surface_shot('specular-shape',{'metallic':1})
        g=self.verify(b);data=g['precision']['texture']['P']['material_reflectance']
        self.assertEqual(data['regime'],'metallic')
        self.assertEqual(data['active_specular_sources'],['L'])
        self.assertNotIn('dielectric_interface',g['precision']['texture']['P'])
        b['relations']['regions'][0]['surface']['metallic']=0
        g=self.verify(b);self.assertEqual(g['precision']['texture']['P']['material_reflectance']['regime'],'dielectric')

    def test_exact_angular_tangency_has_no_positive_geometric_support(self):
        r=[region('P',surface={'normal':[0,0,1]}),region('A',surface={'normal':[0,0,-1]})]
        l=[light(azimuth_deg=0,elevation_deg=0,angular_size_deg=180,effects=[effect(direct=True),effect('A',direct=True)])]
        b=shot('wrap-light',{'light':'L'},r,l)
        g=self.verify(b,'conditional')
        self.assertEqual(g['illumination']['A'][0]['angular_reach_cosine'],0)
        q=self.surface_shot('anisotropic-specular',{'normal':[1,0,0],'anisotropy':.8,'texture_angle_deg':0})
        q['relations']['lights'][0]['angular_size_deg']=0
        self.verify(q,'conditional')

    def test_zero_known_beam_gain_removes_actual_direct_contribution(self):
        r=[region('P',space=pos(0,0,3)),region('E',anchor=[.1,.1],space=pos(0,0,2))]
        l=light(emitter='E',beam_axis=[0,0,1],beam_profile=[{'angle_deg':0,'gain':0}],effects=[effect(direct=True)])
        b=shot('motivated-light',{'light':'L'},r,[l])
        g=self.verify(b,'conditional')
        self.assertFalse(g['illumination']['P'][0]['active'])
        l['beam_profile'][0]['gain']=1
        self.verify(b)
        l['effects'][0]['direct']=False
        g=self.verify(b)
        self.assertNotIn('beam_gain_target',g['illumination']['P'][0])

    def test_zero_scattering_coefficient_cannot_prove_volume_scattering(self):
        r=[region('P'),region('M',surface={'scattering_per_mm':0})]
        l=light(effects=[effect(path=[{'region':'M','interaction':'scattering','length_mm':5}],
                              ray_points_m=[[0,0,1],[0,0,2],[1,0,3]])])
        b=shot('volume-light',{'light':'L'},r,[l]);b['available']={'scattering_medium':True}
        self.verify(b,'conditional')
        r[1]['surface']['scattering_per_mm']=.1
        self.verify(b)

    def test_color_shadow_requires_positive_angular_support(self):
        r=[region('P',surface={'normal':[1,0,0]}),region('A')]
        lights=[light(color_hex='#FF0000'),
              {'id':'B','role':'fill','strength':1,'color_hex':'#0000FF','azimuth_deg':0,'elevation_deg':0,
               'effects':[effect(direct=True,coverage=1)]}]
        s=[{'light':'L','blocker':'A','receiver':'P','coverage':1}]
        b=shot('colored-shadow',{'region':'P'},r,lights,s)
        self.verify(b,'conditional')
        lights[1]['angular_size_deg']=30
        self.verify(b)

    def test_old_reflection_and_diffuse_consume_finite_angular_support(self):
        b=self.surface_shot('matte-finish',{'normal':[1,0,-.3],'reflectance':'matte'})
        b['relations']['lights'][0]['angular_size_deg']=120
        b['relations']['lights'][0]['effects'][0]['kind']='diffuse'
        self.verify(b)
        b['relations']['regions'][0]['surface']['reflectance']='glossy'
        b['relations']['lights'][0]['effects'][0]['kind']='specular'
        b['techniques'][0]['id']='specular-shape'
        self.verify(b)

    def test_shadow_gap_uses_known_slanted_receiver_plane(self):
        r=[region('P',space=pos(0,0,5),surface={'normal':[1,0,1]}),
           region('A',space=pos(2,0,4)),region('B',space=pos(-1,0,3))]
        l=[light(azimuth_deg=0,elevation_deg=0,angular_size_deg=20)]
        s=[{'light':'L','blocker':'A','receiver':'P','coverage':.2,'edge_softness':.1},
           {'light':'L','blocker':'B','receiver':'P','coverage':.2,'edge_softness':.8}]
        b=shot('contact-hardening',{'light':'L'},r,l,s)
        g=self.verify(b,'conditional')
        self.assertAlmostEqual(g['shadows'][0]['projection_gap_m'],3)
        self.assertAlmostEqual(g['shadows'][1]['projection_gap_m'],1)
        s[0]['edge_softness'],s[1]['edge_softness']=.8,.1
        self.verify(b)

    def test_all_declared_sample_wavelengths_tir_cannot_witness_transmission(self):
        r=[region('P'),region('A',surface={'transmission':'transparent','normal':[0,0,-1],
                  'surrounding_refractive_index':1,'dispersion':[{'wavelength_nm':450,'refractive_index':2},
                  {'wavelength_nm':650,'refractive_index':2}]})]
        # Incoming travel has z-away positive so the normal points along
        # travel: explicit exiting interface with total internal reflection.
        # In surface convention direction z toward camera is negative.
        l=light(effects=[effect(path=[{'region':'A','interaction':'transmission'}],
                              ray_points_m=[[0,0,1],[1,0,2],[1,0,3]])])
        b=shot('transmitted-light',{'light':'L'},r,[l])
        g=self.verify(b,'conditional')
        self.assertTrue(g['illumination']['P'][0]['active']) # samples do not prove a full spectrum zero
        self.assertTrue(all(s['total_internal_reflection'] for s in g['illumination']['P'][0]['transport'][0]['refraction_angles']))
