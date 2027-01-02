"""Scoped design evidence for space and material quality, distinct from intent."""
from copy import deepcopy
import json
import unittest
from ds.decision_engine import design, validate_report


def region(rid, **facts):
    return {'id':rid,'role':'primary' if rid=='P' else 'support',**facts}


def brief(identity,regions=(),scope='frame',**relations):
    return {'techniques':[{'id':identity,'scope':scope}],
            'relations':{'regions':list(regions),**relations}}


def select(identity,b):
    return {**deepcopy(b),'techniques':[{'id':identity,'scope':b['techniques'][0]['scope']}]}


def light(kind='diffuse',**kwargs):
    return {'id':'L','role':'key','strength':1,'azimuth_deg':0,'elevation_deg':0,
            'effects':[{'region':'P','kind':kind,'strength':1,'direct':True}],**kwargs}


class QualitySpaceTexture(unittest.TestCase):
    def state(self,b,expected):
        out=design(b)
        self.assertIn(out['status'],('valid','conditional'),out)
        p=out['options'][0]
        self.assertEqual(p['author_brief'],b)
        self.assertEqual(p['technique_receipts'][0]['status'],expected,p['technique_receipts'])
        json.dumps(out,allow_nan=False)
        self.assertEqual(validate_report(out)['status'],out['status'])
        return p

    def test_layered_requires_spatial_and_reading_difference_but_preserves_intent(self):
        p=region('P',layer='mid',space={'detail_retention':1})
        a=region('A',layer='far',space={'detail_retention':.3})
        self.state(brief('layered',[p,a]),'bound')
        a['space']['detail_retention']=1;p['space']['detail_retention']=.2
        self.state(brief('layered',[p,a]),'conditional')
        out=self.state(brief('layered',[p]),'conditional')
        self.assertEqual(out['decisions']['space']['depth'],'layered')
        self.state({'techniques':['layered']},'conditional')
        b=brief('layered',[p,a]);b['constraints']={'depth':'flat'}
        out=self.state(b,'conditional');self.assertEqual(out['decisions']['space']['depth'],'flat')

    def test_layered_can_use_authored_sharp_soft_targets_without_new_fields(self):
        p=region('P',layer='mid',focus='sharp')
        a=region('A',layer='far',focus='soft')
        self.state(brief('layered',[p,a]),'bound')
        a['focus']='sharp';p['focus']='soft'
        self.state(brief('layered',[p,a]),'conditional')

    def test_flat_space_requires_known_flat_structure_not_any_depth_target(self):
        p=region('P',layer='mid',box=[.1,.1,.2,.2],space={'contrast_retention':.6})
        a=region('A',layer='mid',box=[.55,.6,.2,.2],space={'contrast_retention':.6})
        self.state(brief('flat-space',[p,a]),'bound')
        a['layer']='far';a['box']=[.55,.6,.1,.1];a['space']['contrast_retention']=.1
        self.state(brief('flat-space',[p,a]),'conditional')
        self.state({'techniques':['flat-space']},'conditional')

    def test_flat_space_allows_known_flattened_projection_at_different_depth(self):
        p=region('P',layer='near',box=[.1,.1,.2,.2],space={'contrast_retention':.6})
        a=region('A',layer='far',box=[.55,.6,.2,.2],space={'contrast_retention':.6})
        b=brief('flat-space',[p,a]);b['constraints']={'projection':'orthographic'}
        self.state(b,'bound')
        a['space']['contrast_retention']=.5
        self.state(b,'conditional')

    def test_scale_depth_valid_group_and_reverse_pair(self):
        rs=[region('P',layer='near',box=[.1,.1,.3,.3]),
            region('A',layer='mid',box=[.55,.5,.2,.2]),
            region('B',layer='far',box=[.7,.8,.1,.1])]
        scope={'regions':['P','A','B']}
        self.state(brief('scale-depth',rs,scope),'bound')
        rs[2]['box']=[.4,.5,.5,.4]
        self.state(brief('scale-depth',rs,scope),'conditional')
        self.state(brief('scale-depth',rs,{'regions':['P','A']}),'bound')

    def test_high_distance_uses_actual_upward_reading_route(self):
        rs=[region('P',layer='near',anchor=[.5,.8]),region('A',layer='far',anchor=[.5,.2])]
        l={'from':'P','to':'A','kind':'leads-to'}
        self.state(brief('high-distance',rs,links=[l]),'bound')
        self.state(brief('high-distance',rs,links=[{**l,'from':'A','to':'P'}]),'conditional')
        self.state(brief('high-distance',rs,links=[{**l,'points':[[.5,.8],[.8,.1]]}]),'conditional')

    def test_level_distance_respects_known_depth_contrast_direction(self):
        rs=[region('P',layer='near',anchor=[.1,.5],space={'contrast_retention':1}),
            region('A',layer='far',anchor=[.9,.5],space={'contrast_retention':.2})]
        l={'from':'P','to':'A','kind':'leads-to'}
        self.state(brief('level-distance',rs,links=[l]),'bound')
        rs[0]['space']['contrast_retention']=0;rs[1]['space']['contrast_retention']=1
        self.state(brief('level-distance',rs,links=[l]),'conditional')

    def test_deep_distance_distinguishes_single_overlap_from_depth_progression(self):
        rs=[region('P',layer='near',box=[.1,.1,.4,.4]),region('A',layer='mid',box=[.2,.2,.4,.4])]
        l={'from':'P','to':'A','kind':'occludes','coverage':.3}
        b=brief('deep-distance',rs,links=[l])
        self.state(b,'conditional')
        self.state(select('overlap',b),'bound')
        rs.append(region('B',layer='far',box=[.3,.3,.4,.4]))
        self.state(brief('deep-distance',rs,links=[l,{'from':'A','to':'B','kind':'occludes','coverage':.3}]),'bound')
        # One relation plus independently known decreasing size is useful.
        rs[1]['box']=[.2,.2,.2,.2]
        self.state(brief('deep-distance',rs[:2],links=[l]),'bound')

    def test_near_far_actual_domain_tangent_is_not_distinct_depth_offset(self):
        p=region('P',layer='near',box=[.1,.2,.3,.3],contour=[[.1,.2],[.4,.2],[.4,.5],[.1,.5],[.1,.2]])
        a=region('A',layer='far',box=[.4,.2,.3,.3],contour=[[.4,.2],[.7,.2],[.7,.5],[.4,.5],[.4,.2]])
        self.state(brief('near-far',[p,a]),'conditional')
        a['box']=[.5,.2,.3,.3]
        a['contour']=[[.5,.2],[.8,.2],[.8,.5],[.5,.5],[.5,.2]]
        self.state(brief('near-far',[p,a]),'bound')

    def test_reveal_needs_positive_partial_coverage_not_generic_occlusion(self):
        rs=[region('P',layer='near',box=[.1,.1,.4,.4]),region('A',layer='far',box=[.2,.2,.4,.4])]
        l={'from':'P','to':'A','kind':'occludes','coverage':.3}
        b=brief('reveal',rs,scope={'link':0},links=[l])
        self.state(b,'bound')
        l['coverage']=1
        self.state(b,'conditional');self.state(select('overlap',b),'bound')
        del l['coverage']
        self.state(b,'conditional')

    def test_selective_detail_reads_material_detail_not_focus_label(self):
        p=region('P',surface={'texture_period_mm':.05,'texture_contrast':.8},focus_detail={'sharpness':.5})
        a=region('A',surface={'texture_period_mm':.05,'texture_contrast':.2},focus_detail={'sharpness':.5})
        self.state(brief('selective-detail',[p,a]),'bound')
        p['surface']['texture_contrast']=.1;a['surface']['texture_contrast']=.9
        self.state(brief('selective-detail',[p,a]),'conditional')
        q=self.state({'techniques':['selective-detail']},'conditional')
        self.assertEqual(q['decisions']['texture']['detail'],'selective')
        self.state(brief('selective-detail',[region('P',focus='sharp'),region('A',focus='soft')]),'conditional')

    def test_clean_edges_distinguishes_explicit_registered_channels_from_ghosting(self):
        p=region('P',focus_detail={'edge_transition':.2},
                 finish={'edge_softness':.2,'channel_offsets':{'r':[0,0],'g':[0,0]}})
        self.state(brief('clean-edges',[p]),'bound')
        p['finish']['channel_offsets']['g']=[.04,0]
        self.state(brief('clean-edges',[p]),'conditional')
        self.state(brief('clean-edges',[region('P',focus_detail={'edge_transition':0})]),'conditional')

    def test_clean_edges_accepts_intentional_soft_contour_without_extra_outline(self):
        p=region('P',contour=[[.2,.2],[.8,.2],[.8,.8],[.2,.8],[.2,.2]],
                 finish={'edge_softness':.8,'line_weight':0})
        self.state(brief('clean-edges',[p]),'bound')
        del p['finish']['line_weight']
        self.state(brief('clean-edges',[p]),'conditional')

    def test_micro_relief_requires_actual_positive_surface_relief(self):
        p=region('P',surface={'normal':[1,0,.1],'texture_period_mm':1,'texture_contrast':.5,'relief_height_mm':.1})
        b=brief('micro-relief',[p],{'region':'P'},lights=[light()])
        self.state(b,'bound')
        del p['surface']['relief_height_mm']
        self.state(b,'conditional')
        p['surface']['relief_height_mm']=0
        self.state(b,'conditional')
        p['surface']['relief_height_mm']=.1
        p['surface']['normal']=[0,0,1]
        self.state(b,'conditional')

    def test_material_contrast_ignores_dormant_coat_parameters(self):
        p=region('P',surface={'coat_strength':0,'coat_roughness':.1})
        a=region('A',surface={'coat_strength':0,'coat_roughness':.9})
        b=brief('material-contrast',[p,a],{'regions':['P','A']})
        self.state(b,'conditional')
        p['surface']['coat_strength']=a['surface']['coat_strength']=.7
        self.state(b,'bound')
        p['surface']['coat_strength']=a['surface']['coat_strength']=0
        p['surface']['optical_thickness_mm']=1;a['surface']['optical_thickness_mm']=5
        p['surface']['absorption_per_mm']=a['surface']['absorption_per_mm']=0
        self.state(b,'conditional')
        p['surface'].update(transmission='transparent',absorption_per_mm=.2)
        a['surface'].update(transmission='transparent',absorption_per_mm=.2)
        self.state(b,'bound')

    def test_translucency_needs_material_response_not_perfect_clear_pass_through(self):
        p=region('P',surface={'transmission':'transparent','transmission_factor':1})
        b=brief('translucency',[p],{'region':'P'},lights=[light('transmission')])
        self.state(b,'conditional')
        p['surface']['transmission_factor']=.7
        self.state(b,'bound')
        p['surface']['transmission_factor']=1
        p['surface']['transmission']='translucent'
        self.state(b,'bound')
        p['surface']['transmission_factor']=0
        self.state(b,'conditional')

    def test_directional_grain_needs_actual_visible_direction(self):
        p=region('P',surface={'texture_angle_deg':45,'texture_contrast':.5})
        b=brief('directional-grain',[p],{'region':'P'})
        self.state(b,'bound');p['surface']['texture_contrast']=0
        self.state(b,'conditional')

    def test_directional_grain_group_needs_connected_visible_directions(self):
        rs=[region(i,anchor=[.5,.5],surface={'texture_angle_deg':k*15,'texture_contrast':.5}) for k,i in enumerate(('P','A','B','C'))]
        links=[{'from':a,'to':b,'kind':'contacts','contact_point':[.5,.5]} for a,b in (('P','A'),('B','C'))]
        b=brief('directional-grain',rs,{'regions':['P','A','B','C']},links=links)
        self.state(b,'conditional')
        links.append({'from':'A','to':'B','kind':'contacts','contact_point':[.5,.5]})
        b=brief('directional-grain',rs,{'regions':['P','A','B','C']},links=links)
        self.state(b,'bound')
        rs[2]['surface']['texture_contrast']=0
        self.state(b,'conditional')

    def test_explicit_depth_group_does_not_confirm_unknown_third_member(self):
        p=region('P',layer='near',box=[.1,.1,.3,.3])
        a=region('A',layer='far',box=[.6,.6,.1,.1])
        u=region('U')
        scope={'regions':['P','A','U']}
        self.state(brief('scale-depth',[p,a,u],scope),'conditional')
        p['layer']=a['layer']='mid'
        self.state(brief('flat-space',[p,a,u],scope),'conditional')
        p['space']={'detail_retention':1};a['space']={'detail_retention':.5};a['layer']='far'
        self.state(brief('layered',[p,a,u],scope),'conditional')

    def test_all_explicit_texture_bands_zero_do_not_show_direction_or_detail(self):
        p=region('P',surface={'texture_angle_deg':45,'texture_bands':[{'period_mm':1,'contrast':0}]},space={'detail_retention':1})
        a=region('A',space={'detail_retention':.3})
        self.state(brief('directional-grain',[p],{'region':'P'}),'conditional')
        self.state(brief('selective-detail',[p,a]),'conditional')
        p['surface']['texture_bands'][0]['contrast']=.6
        self.state(brief('directional-grain',[p],{'region':'P'}),'bound')
        self.state(brief('selective-detail',[p,a]),'bound')

    def test_reveal_cannot_ignore_complete_occlusion_of_same_target(self):
        rs=[region('P',layer='near',box=[.1,.1,.4,.4]),region('A',layer='far',box=[.2,.2,.4,.4]),
            region('B',layer='near',box=[.2,.2,.4,.4])]
        links=[{'from':'P','to':'A','kind':'occludes','coverage':.3},
               {'from':'B','to':'A','kind':'occludes','coverage':1}]
        self.state(brief('reveal',rs,scope={'link':0},links=links),'conditional')
        links[1]['coverage']=0
        self.state(brief('reveal',rs,scope={'link':0},links=links),'bound')

    def test_flat_space_is_not_a_camera_projection_requirement(self):
        p=region('P',layer='near',box=[.1,.1,.2,.2],space={'contrast_retention':.5})
        a=region('A',layer='far',box=[.55,.6,.2,.2],space={'contrast_retention':.5})
        self.state(brief('flat-space',[p,a]),'bound')

    def test_fully_hidden_intermediate_region_does_not_prove_visible_depth_chain(self):
        rs=[region('P',layer='near',box=[.1,.1,.4,.4]),
            region('A',layer='mid',box=[.2,.2,.4,.4]),
            region('B',layer='far',box=[.3,.3,.4,.4])]
        links=[{'from':'P','to':'A','kind':'occludes','coverage':1},
               {'from':'A','to':'B','kind':'occludes','coverage':.3}]
        self.state(brief('deep-distance',rs,links=links),'conditional')
        links[0]['coverage']=.3
        self.state(brief('deep-distance',rs,links=links),'bound')

    def test_layered_cannot_hide_important_group_member_from_outside_scope(self):
        rs=[region('P',layer='mid',space={'detail_retention':.8}),
            region('A',layer='near',space={'detail_retention':.2}),
            region('B',layer='far',space={'detail_retention':.3}),
            region('O',layer='near'),region('Q',layer='far')]
        scope={'regions':['P','A','B']}
        l={'from':'O','to':'P','kind':'occludes','coverage':1}
        self.state(brief('layered',rs,scope,links=[l]),'conditional')
        l['to']='Q'
        self.state(brief('layered',rs,scope,links=[l]),'bound')

    def test_reveal_independent_continuation_does_not_suppress_valid_partial_reveal(self):
        rs=[region('P',layer='near',box=[.1,.1,.4,.4]),region('A',layer='far',box=[.2,.2,.4,.4]),
            region('U',contour=[[.7,.7],[.8,.7]]),region('V',contour=[[.8,.8],[.9,.8]])]
        ls=[{'from':'P','to':'A','kind':'occludes','coverage':.3},
            {'from':'U','to':'V','kind':'continues'}]
        self.state(brief('reveal',rs,links=ls),'bound')

    def test_texture_depth_all_declared_bands_zero_are_not_visible_period(self):
        rs=[region('P',layer='near',surface={'texture_period_frame':.08,'texture_bands':[{'period_mm':1,'contrast':0}]}),
            region('A',layer='far',surface={'texture_period_frame':.04,'texture_bands':[{'period_mm':1,'contrast':0}]})]
        scope={'regions':['P','A']}
        self.state(brief('texture-depth',rs,scope),'conditional')
        for r in rs:r['surface']['texture_bands'][0]['contrast']=.5
        self.state(brief('texture-depth',rs,scope),'bound')
        for r in rs:r['surface']['texture_contrast']=0
        self.state(brief('texture-depth',rs,scope),'conditional')

    def test_selective_detail_zero_retained_primary_does_not_show_material_detail(self):
        rs=[region('P',surface={'texture_period_frame':.02,'texture_contrast':.8},space={'detail_retention':0}),
            region('A',surface={'texture_period_frame':.02,'texture_contrast':.2},space={'detail_retention':0})]
        scope={'regions':['P','A']}
        self.state(brief('selective-detail',rs,scope),'conditional')
        rs[0]['space']['detail_retention']=1
        self.state(brief('selective-detail',rs,scope),'bound')

    def test_flat_geometry_same_coincident_domain_not_distinct_by_traversal_or_sampling(self):
        c=[[.2,.2],[.6,.2],[.6,.6],[.2,.6],[.2,.2]]
        rs=[region('P',layer='mid',anchor=[.4,.4],contour=c),
            region('A',layer='mid',anchor=[.4,.4],contour=list(reversed(c)))]
        scope={'regions':['P','A']}
        self.state(brief('flat-space',rs,scope),'conditional')
        rs[1]['contour']=[[.2,.2],[.4,.2],[.6,.2],[.6,.6],[.2,.6],[.2,.2]]
        self.state(brief('flat-space',rs,scope),'conditional')
        rs[1]['contour']=[[.25,.25],[.55,.25],[.55,.55],[.25,.55],[.25,.25]]
        self.state(brief('flat-space',rs,scope),'bound')
