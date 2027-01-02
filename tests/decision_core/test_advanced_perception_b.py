"""Independent authored evidence for perceptual relations and spatial grounding."""
from copy import deepcopy
import unittest
from ds.decision_engine import design, validate_report


def region(rid, box=None, **kwargs):
    row={'id':rid,'role':'primary' if rid=='P' else 'support',**kwargs}
    if box is not None:row['box']=box
    return row


def report(regions,links=(),techniques=(),**relations):
    return design({'techniques':list(techniques),'relations':{'regions':regions,'links':list(links),**relations}})


class PerceptionContract(unittest.TestCase):
    def test_author_contour_and_contact_are_shared_facts(self):
        contour=[[.2,.2],[.4,.2],[.4,.6],[.2,.6],[.2,.2]]
        p=region('P',[.2,.2,.2,.4],contour=contour)
        g=region('G',[0,.6,1,.4])
        link={'from':'P','to':'G','kind':'contacts','contact_point':[.3,.6]}
        result=report([p,g],[link])
        self.assertEqual(result['status'],'valid')
        graph=result['options'][0]['relations']
        self.assertEqual(graph['regions']['P']['contour'],contour)
        self.assertEqual(graph['links'][0]['contact_point'],[.3,.6])
        self.assertEqual(validate_report(result)['status'],'valid')
        from ds.perceptual_geometry import contact_witness
        from ds.visual_relations import bind_scene
        self.assertTrue(contact_witness(graph['links'][0],bind_scene(result['options'][0]['author_brief']),graph))
        # A known point outside the supporting area is not contact evidence.
        p=region('P',[.2,.2,.2,.4],contour=contour)
        result=report([p,g],[{**link,'contact_point':[.3,.2]}])
        graph=result['options'][0]['relations']
        self.assertFalse(contact_witness(graph['links'][0],bind_scene(result['options'][0]['author_brief']),graph))

    def test_invalid_contour_and_contact_coordinates(self):
        for contour in ([[0,0],[0,0]], [[0,0],[2,.1]], [[False,.2],[.2,.3]]):
            self.assertEqual(report([region('P',contour=contour)])['status'],'invalid')
        regions=[region('P'),region('G')]
        bad={'from':'P','to':'G','kind':'contacts','contact_point':[1.2,.5]}
        self.assertEqual(report(regions,[bad])['status'],'invalid')

    def test_shared_contour_segments_exact_partial_reverse_not_touch(self):
        from ds.perceptual_geometry import shared_contour_segments
        self.assertEqual(shared_contour_segments([[.2,.2],[.2,.8]],[[.2,.6],[.2,.4]]),
                         [[[.2,.4],[.2,.6]]])
        self.assertEqual(shared_contour_segments([[.2,.2],[.2,.8]],[[.2,.8],[.5,.8]]),[])
        self.assertEqual(shared_contour_segments([[.2,.2],[.2,.8]],[[.3,.2],[.3,.8]]),[])


def selection(identity, scope='frame'):
    return {'id':identity,'scope':scope}


def status(identity,regions,links=(),scope='frame',**relations):
    result=report(regions,links,[selection(identity,scope)],**relations)
    if result['status']=='invalid':
        raise AssertionError(result)
    receipt=result['options'][0]['technique_receipts'][0]
    assert validate_report(result)['status']==result['status']
    return receipt['status'],result['options'][0]['relations']


class AdvancedPerception(unittest.TestCase):
    def assert_bound(self,identity,regions,links=(),scope='frame',**relations):
        state,graph=status(identity,regions,links,scope,**relations)
        self.assertEqual(state,'bound',identity)
        return graph

    def assert_conditional(self,identity,regions,links=(),scope='frame',**relations):
        state,_=status(identity,regions,links,scope,**relations)
        self.assertEqual(state,'conditional',identity)

    def test_proximity_groups_comparative_distance_and_scope(self):
        regions=[region('P',anchor=[.1,.2],parent='G'),
                 region('A',anchor=[.2,.2],parent='G'),
                 region('B',anchor=[.8,.2],parent='H'),
                 region('C',anchor=[.9,.2],parent='H'),region('G'),region('H')]
        self.assert_bound('proximity-grouping',regions)
        self.assert_conditional('proximity-grouping',regions,scope={'regions':['P','A']})
        bad=deepcopy(regions);bad[1]['anchor']=[.9,.2];bad[2]['anchor']=[.2,.2];bad[3]['anchor']=[.8,.2]
        self.assert_conditional('proximity-grouping',bad)
        self.assert_conditional('proximity-grouping',[region('P'),region('Q')])

    def test_similarity_groups_need_known_trait(self):
        regions=[region('P',parent='G',color={'hex':'#FF0000'}),
                 region('A',parent='G',color={'hex':'#ff0000'}),
                 region('B',parent='H',color={'hex':'#0000ff'}),
                 region('G'),region('H')]
        self.assert_bound('similarity-grouping',regions)
        self.assert_bound('similarity-grouping',regions,scope={'regions':['P','A']})
        self.assert_conditional('similarity-grouping',regions,scope={'regions':['P','B']})
        bad=deepcopy(regions);bad[1]['color']={'hex':'#00FF00'}
        self.assert_conditional('similarity-grouping',bad)
        bad=deepcopy(regions);bad[1]['color']['area']=0
        self.assert_conditional('similarity-grouping',bad)

    def test_common_region_needs_two_inside_same_declared_boundary(self):
        rs=[region('P',[.2,.2,.1,.1]),region('A',[.4,.4,.1,.1]),region('F',[.1,.1,.5,.5])]
        ls=[{'from':'F','to':i,'kind':'frames','coverage':1} for i in ('P','A')]
        self.assert_bound('common-region',rs,ls)
        self.assert_conditional('common-region',rs,ls[:1])
        self.assert_conditional('common-region',rs,ls,scope={'regions':['P','A']})
        rs[1]['box']=[.7,.7,.1,.1]
        self.assert_conditional('common-region',rs,ls)

    def test_connectedness_actual_connection_not_anchor_proximity(self):
        rs=[region('P',[.1,.1,.1,.1]),region('A',[.7,.7,.1,.1])]
        l={'from':'P','to':'A','kind':'connects','points':[[.15,.15],[.75,.75]]}
        self.assert_bound('connectedness',rs,[l],scope={'link':0})
        self.assert_conditional('connectedness',rs,[{**l,'points':[[.15,.15],[.2,.3]]}])
        self.assert_conditional('connectedness',rs,[{**l,'coverage':0}])
        self.assert_conditional('connectedness',rs)

    def test_good_continuation_gap_and_direction(self):
        rs=[region('P',contour=[[.1,.4],[.3,.4]]),region('A',contour=[[.5,.4],[.8,.4]])]
        l={'from':'P','to':'A','kind':'continues'}
        g=self.assert_bound('good-continuation',rs,[l],scope={'link':0})
        self.assertTrue(g['precision']['composition'][0]['geometry']['continuation_aligned'])
        rs[1]['contour']=[[.5,.4],[.5,.8]]
        self.assert_conditional('good-continuation',rs,[l])
        self.assert_conditional('good-continuation',rs,[{**l,'coverage':0}])

    def test_perceptual_closure_explicit_open_fragments(self):
        rs=[region('P',contour=[[.2,.1],[.8,.1]]),region('R',contour=[[.9,.2],[.9,.8]]),
            region('B',contour=[[.8,.9],[.2,.9]]),region('L',contour=[[.1,.8],[.1,.2]])]
        ls=[{'from':a,'to':b,'kind':'continues'} for a,b in [('P','R'),('R','B'),('B','L'),('L','P')]]
        self.assert_bound('perceptual-closure',rs,ls)
        self.assert_conditional('perceptual-closure',rs,ls[:3])
        self.assert_conditional('perceptual-closure',rs,[*ls[:3],{**ls[3],'coverage':0}])
        self.assert_conditional('perceptual-closure',rs,ls,scope={'regions':['P','R','B']})

    def boundary_pair(self):
        rs=[region('P',contour=[[.1,.1],[.5,.1],[.5,.9],[.1,.9],[.1,.1]],color={'hex':'#FFFFFF'}),
            region('A',contour=[[.5,.1],[.9,.1],[.9,.9],[.5,.9],[.5,.1]],color={'hex':'#000000'})]
        return rs,{'from':'P','to':'A','kind':'separates'}

    def test_figure_ground_reversal_shared_distinct_boundary_and_intent(self):
        rs,l=self.boundary_pair()
        self.assert_bound('figure-ground-reversal',rs,[{**l,'edge_relation':'reversible'}],scope={'link':0})
        self.assert_conditional('figure-ground-reversal',rs,[l])
        bad=deepcopy(rs);bad[1]['contour']=[[.5,.9],[.9,.9],[.9,1],[.5,1],[.5,.9]]
        self.assert_conditional('figure-ground-reversal',bad,[{**l,'edge_relation':'reversible'}])
        bad=deepcopy(rs);bad[1]['contour']=deepcopy(rs[0]['contour'])
        self.assert_conditional('figure-ground-reversal',bad,[{**l,'edge_relation':'reversible'}])

    def test_common_fate_synchronized_same_direction_nonzero(self):
        rs=[region('P',motion={'path':[[.1,.1],[.3,.1]],'interval_s':1}),
            region('A',motion={'path':[[.1,.5],[.3,.5]],'interval_s':1})]
        self.assert_bound('common-fate',rs,scope={'regions':['P','A']})
        bad=deepcopy(rs);bad[1]['motion']['interval_s']=2
        self.assert_conditional('common-fate',bad)
        bad=deepcopy(rs);bad[1]['motion']['path'].reverse()
        self.assert_conditional('common-fate',bad)
        self.assert_conditional('common-fate',rs,exposure={'camera_path':[[0,0],[.2,0]],'interval_s':1})

    def test_off_frame_extension_visible_open_boundary_not_cropping(self):
        rs=[region('P',contour=[[.7,.5],[1,.5]])]
        g=self.assert_bound('off-frame-extension',rs,scope={'region':'P'})
        self.assertEqual(g['regions']['P']['contour'],rs[0]['contour'])
        self.assert_conditional('off-frame-extension',[region('P',contour=[[.7,.5],[.9,.5]])])
        self.assert_conditional('off-frame-extension',[region('P',contour=[[1,.3],[1,.6]])])
        self.assert_conditional('off-frame-extension',[region('P',contour=[[.7,.5],[1,.5],[.7,.8],[.7,.5]])])

    def test_interweaving_alternates_two_actual_crossings(self):
        rs=[region('P',contour=[[.1,.5],[.9,.5]]),
            region('A',contour=[[.2,.2],[.4,.8],[.8,.2]])]
        ls=[{'from':'P','to':'A','kind':'occludes','crossing_point':[.3,.5]},
            {'from':'A','to':'P','kind':'occludes','crossing_point':[.6,.5]}]
        self.assert_bound('interweaving',rs,ls)
        self.assert_conditional('interweaving',rs,ls[:1])
        self.assert_conditional('interweaving',rs,[ls[0],{**ls[1],'crossing_point':[.3,.5]}])
        self.assert_conditional('interweaving',rs,[ls[0],{**ls[1],'coverage':0}])

    def test_implied_direction_has_no_invented_line(self):
        rs=[region('P',anchor=[.2,.5]),region('A',[.7,.4,.1,.2])]
        l={'from':'P','to':'A','kind':'directs','direction':[1,0]}
        g=self.assert_bound('implied-leading-direction',rs,[l],scope={'link':0})
        self.assertNotIn('points',g['links'][0])
        self.assert_conditional('implied-leading-direction',rs,[{**l,'direction':[-1,0]}])
        self.assert_conditional('implied-leading-direction',rs,[{**l,'direction':[0,1]}])
        self.assert_conditional('implied-leading-direction',rs,[{k:v for k,v in l.items() if k!='direction'}])

    def contacts(self):
        rs=[region('P',[.15,.3,.2,.5],space={'distance_m':2}),
            region('A',[.65,.35,.1,.2],space={'distance_m':4}),
            region('G',[0,.4,1,.6])]
        ls=[{'from':'P','to':'G','kind':'contacts','contact_point':[.25,.8]},
            {'from':'A','to':'G','kind':'contacts','contact_point':[.70,.55]}]
        return rs,ls

    def test_contact_support_explicit_common_contact_not_overlapping_boxes(self):
        rs,ls=self.contacts()
        self.assert_bound('contact-support',rs,ls,scope={'link':0})
        self.assert_conditional('contact-support',rs,[{**ls[0],'contact_point':[.9,.8]}])
        self.assert_conditional('contact-support',rs,ls,scope={'regions':['P','A']})
        self.assert_conditional('contact-support',rs,[{**ls[0],'coverage':0}])

    def test_shadow_grounding_matches_contact_and_actual_shadow(self):
        rs,ls=self.contacts();lights=[{'id':'L','role':'key','azimuth_deg':20,'elevation_deg':40,'strength':1}]
        shadow={'light':'L','blocker':'P','receiver':'G','contact_point':[.25,.8]}
        self.assert_bound('shadow-grounding',rs,ls,scope={'link':0},lights=lights,shadows=[shadow])
        self.assert_conditional('shadow-grounding',rs,ls,lights=lights,shadows=[{**shadow,'contact_point':[.25,.7]}])
        self.assert_conditional('shadow-grounding',rs,ls,lights=lights,shadows=[{**shadow,'coverage':0}])
        self.assert_conditional('shadow-grounding',rs,ls,lights=lights)

    def test_horizon_distance_same_plane_and_ordered_depth(self):
        rs,ls=self.contacts()
        opt={'horizon_line':[[0,.4],[1,.4]]}
        g=self.assert_bound('horizon-distance',rs,ls,optics=opt)
        d=[r['geometry']['horizon_distance_frame_widths'] for r in g['precision']['composition']]
        self.assertGreater(d[0],d[1])
        self.assert_conditional('horizon-distance',rs,ls)
        self.assert_conditional('horizon-distance',rs,ls,scope={'regions':['P','A']},optics=opt)
        bad=deepcopy(rs);bad[1]['space']['distance_m']=1
        self.assert_conditional('horizon-distance',bad,ls,optics=opt)

    def test_directional_negative_shape_evidence(self):
        rs=[region('P',[.1,.3,.2,.3]),region('Q',[.6,.2,.3,.6])];rs[1]['role']='quiet'
        l={'from':'P','to':'Q','kind':'directs','direction':[1,0],'negative_shape':'open'}
        g=self.assert_bound('negative-space',rs,[l])
        self.assertGreater(g['precision']['composition'][0]['geometry']['directional_gap_frame_widths'],0)
        g=status('negative-space',rs,[{**l,'direction':[-1,0]}])[1]
        self.assertNotIn('directional_gap_frame_widths',g['precision']['composition'][0].get('geometry',{}))

    def test_complementary_negative_shape_and_merged_edge_separate_evidence(self):
        rs,l=self.boundary_pair();rs[1]['role']='quiet'
        g=self.assert_bound('count-white',rs,[{**l,'edge_relation':'complementary','negative_shape':'closed'}])
        self.assertTrue(g['precision']['composition'][0]['geometry']['complementary_negative_shape'])
        rs[1]['color']=deepcopy(rs[0]['color'])
        rs[0]['finish']={'edge_softness':.4};rs[1]['finish']={'edge_softness':.4}
        state,g=status('figure-ground',rs,[{**l,'edge_relation':'merged'}])
        self.assertEqual(state,'conditional') # merge must not masquerade as separation
        self.assertTrue(g['precision']['composition'][0]['geometry']['merged_edge'])

    def test_occlusion_continuation_uses_actual_gap_through_blocker(self):
        rs=[region('P',contour=[[.1,.5],[.3,.5]],parent='Whole'),
            region('A',contour=[[.7,.5],[.9,.5]],parent='Whole'),
            region('Whole'),region('O',[.3,.3,.4,.4])]
        ls=[{'from':'P','to':'A','kind':'continues'},
            {'from':'O','to':'P','kind':'occludes','coverage':.3}]
        g=self.assert_bound('reveal',rs,ls)
        self.assertEqual(g['precision']['composition'][0]['geometry']['continuation_blockers'],['O'])
        rs[3]['box']=[.3,.1,.4,.1]
        g=status('reveal',rs,ls)[1]
        self.assertNotIn('continuation_blockers',g['precision']['composition'][0].get('geometry',{}))

    def test_forced_perspective_uses_actual_size_and_projection(self):
        rs=[region('P',[.1,.1,.2,.2],space={'distance_m':2,'extent_m':1}),
            region('A',[.7,.3,.2,.2],space={'distance_m':4,'extent_m':2})]
        g=self.assert_bound('near-far',rs,optics={'focal_mm':50,'sensor_mm':[36,24]})
        self.assertTrue(g['space_evidence']['scale_compensation'])
        g=status('near-far',rs)[1]
        self.assertNotIn('scale_compensation',g['space_evidence'])

    def test_texture_gradient_without_camera_and_inconsistent_air_channels(self):
        rs=[region('P',layer='near',surface={'texture_period_frame':.08}),
            region('A',layer='far',surface={'texture_period_frame':.04})]
        g=self.assert_bound('texture-depth',rs)
        self.assertEqual(g['precision']['texture']['A']['texture_period_frame'],.04)
        bad=deepcopy(rs);bad[1]['surface']['texture_period_frame']=.1
        self.assert_conditional('texture-depth',bad)
        rs=[region('P',layer='near',space={'contrast_retention':1,'saturation_retention':1}),
            region('A',layer='far',space={'contrast_retention':.4,'saturation_retention':.5})]
        self.assert_bound('air-perspective',rs)
        rs[0]['space']['saturation_retention']=.3
        self.assert_conditional('air-perspective',rs)

    def test_common_region_does_not_accept_only_corners_across_concave_notch(self):
        frame=[[0,0],[1,0],[1,.3],[.4,.3],[.4,.7],[1,.7],[1,1],[0,1],[0,0]]
        rs=[region('P',[.1,.1,.1,.1]),region('A',[.75,.2,.1,.6]),region('F',contour=frame)]
        ls=[{'from':'F','to':i,'kind':'frames'} for i in ('P','A')]
        self.assert_conditional('common-region',rs,ls)
        rs[1]['box']=[.1,.4,.1,.5]
        self.assert_bound('common-region',rs,ls)

    def test_similarity_of_translated_scaled_actual_contours(self):
        rs=[region('P',contour=[[.1,.1],[.2,.1],[.1,.2],[.1,.1]]),
            region('A',contour=[[.8,.8],[.6,.8],[.6,.6],[.8,.8]])]
        # A normalized shape still distinguishes the direction of its sloping side.
        self.assert_conditional('similarity-grouping',rs,scope={'regions':['P','A']})
        rs[1]['contour']=[[.6,.6],[.6,.8],[.8,.6],[.6,.6]]
        self.assert_bound('similarity-grouping',rs,scope={'regions':['P','A']})
        rs[1]['contour']=[[.6,.6],[.6,.8],[.8,.6]]
        self.assert_conditional('similarity-grouping',rs,scope={'regions':['P','A']})

    def test_directional_clearance_needs_actual_envelope_not_one_edge(self):
        rs=[region('P',anchor=[.2,.4],contour=[[.3,.2],[.3,.6]]),region('Q',[.6,.2,.3,.6])]
        rs[1]['role']='quiet'
        l={'from':'P','to':'Q','kind':'directs','direction':[1,0],'negative_shape':'open'}
        state,g=status('negative-space',rs,[l])
        self.assertEqual(state,'conditional')
        self.assertTrue(g['precision']['composition'][0]['geometry']['direction_target_intersected'])
        self.assertNotIn('directional_gap_frame_widths',g['precision']['composition'][0]['geometry'])

    def test_horizon_order_does_not_ignore_a_contradicting_known_contact(self):
        rs,ls=self.contacts()
        rs.append(region('B',[.45,.6,.1,.3],space={'distance_m':6}))
        ls.append({'from':'B','to':'G','kind':'contacts','contact_point':[.5,.9]})
        self.assert_conditional('horizon-distance',rs,ls,optics={'horizon_line':[[0,.4],[1,.4]]})

    def test_authored_apparent_texture_period_not_replaced_by_model(self):
        rs=[region('P',space={'distance_m':1},surface={'texture_period_mm':1,'texture_period_frame':.08}),
            region('A',space={'distance_m':4},surface={'texture_period_mm':1})]
        self.assert_conditional('texture-depth',rs,optics={'focal_mm':50,'sensor_mm':[36,24]})
        rs[1]['surface']['texture_period_frame']=.05
        self.assert_bound('texture-depth',rs,optics={'focal_mm':50,'sensor_mm':[36,24]})

    def test_contact_route_visible_in_spatial_evidence_without_inventing_depth(self):
        rs,ls=self.contacts()
        g=self.assert_bound('contact-support',rs,ls,scope={'link':0})
        self.assertEqual(g['space_evidence']['relations'][0]['contact_point'],[.25,.8])
        self.assertNotIn('distance_ratio',g['space_evidence']['relations'][0])

    def test_common_fate_synchronizes_different_authored_sample_counts(self):
        rs=[region('P',motion={'path':[[.1,.1],[.5,.1]],'interval_s':1}),
            region('A',motion={'path':[[.1,.5],[.3,.5],[.5,.5]],'interval_s':1})]
        self.assert_bound('common-fate',rs,scope={'regions':['P','A']})
        rs[1]['motion']['path'][1]=[.4,.6]
        self.assert_conditional('common-fate',rs,scope={'regions':['P','A']})

    def test_known_contour_bounds_constrain_planning_and_ancestors(self):
        contour=[[.75,.2],[.9,.2],[.9,.5],[.75,.5],[.75,.2]]
        r=region('P',contour=contour,shape_ratio=.28125)
        d=design({'techniques':['centered'],'framing':'medium','relations':{'regions':[r]}})
        self.assertNotEqual(d['status'],'invalid')
        graph=d['options'][0]['relations'];box=graph['regions']['P']['box']
        self.assertTrue(all(box[0]-1e-9<=x<=box[0]+box[2]+1e-9 and box[1]-1e-9<=y<=box[1]+box[3]+1e-9 for x,y in contour))
        self.assertEqual(graph['regions']['P']['contour'],contour)
        d=design({'constraints':{'primary_box':[0,0,.4,.4]},
                  'relations':{'regions':[region('P',contour=contour)]}})
        self.assertEqual(d['status'],'invalid')
        d=report([region('P',[0,0,.4,.4]),region('A',contour=contour,parent='P')])
        self.assertEqual(d['status'],'invalid')

    def test_contact_point_m_uses_explicit_receiving_plane(self):
        rs,ls=self.contacts()
        rs[2]['space']={'position_m':[0,0,6]}
        rs[2]['surface']={'normal':[0,1,0]}
        self.assert_bound('contact-support',rs,[{**ls[0],'point_m':[1,0,3]}])
        self.assert_conditional('contact-support',rs,[{**ls[0],'point_m':[1,.5,3]}])

    def test_similarity_uses_relative_known_color_without_fixed_threshold(self):
        rs=[region('P',parent='G',color={'hex':'#E00000'}),
            region('A',parent='G',color={'hex':'#FF2000'}),
            region('B',parent='H',color={'hex':'#0000FF'}),region('G'),region('H')]
        self.assert_bound('similarity-grouping',rs)
        self.assert_conditional('similarity-grouping',rs,scope={'regions':['P','A']})

    def test_horizon_uses_actual_contact_depth_not_representative_centers(self):
        rs,ls=self.contacts()
        rs[2]['space']={'position_m':[0,0,4]}
        rs[2]['surface']={'normal':[0,1,0]}
        opt={'horizon_line':[[0,.4],[1,.4]]}
        ls[0]['point_m']=[0,0,5]
        ls[1]['point_m']=[1,0,3]
        self.assert_conditional('horizon-distance',rs,ls,optics=opt)
        ls[0]['point_m'],ls[1]['point_m']=ls[1]['point_m'],ls[0]['point_m']
        self.assert_bound('horizon-distance',rs,ls,optics=opt)

    def test_horizon_never_mixes_contact_and_representative_depth(self):
        rs,ls=self.contacts()
        opt={'horizon_line':[[0,.4],[1,.4]]}
        ls[0]['point_m']=[0,0,2]
        self.assert_conditional('horizon-distance',rs,ls,optics=opt)
        del ls[0]['point_m']
        self.assert_bound('horizon-distance',rs,ls,optics=opt)

    def test_zero_contrast_texture_is_not_visible_depth_evidence(self):
        rs=[region('P',layer='near',surface={'texture_period_frame':.08,'texture_contrast':0}),
            region('A',layer='far',surface={'texture_period_frame':.04,'texture_contrast':0})]
        self.assert_conditional('texture-depth',rs)
        rs[0]['surface']['texture_contrast']=.5
        self.assert_conditional('texture-depth',rs)
        rs[1]['surface']['texture_contrast']=.5
        self.assert_bound('texture-depth',rs)

    def test_zero_contrast_texture_is_not_visible_orientation_evidence(self):
        rs=[region('P',surface={'texture_angle_deg':45,'texture_contrast':0}),
            region('A',surface={'texture_angle_deg':45,'texture_contrast':0})]
        scope={'regions':['P','A']}
        self.assert_conditional('similarity-grouping',rs,scope=scope)
        rs[0]['surface']['texture_contrast']=.5
        self.assert_conditional('similarity-grouping',rs,scope=scope)
        rs[1]['surface']['texture_contrast']=.5
        self.assert_bound('similarity-grouping',rs,scope=scope)

    def test_contour_similarity_is_invariant_to_collinear_resampling(self):
        rs=[region('P',contour=[[.1,.1],[.3,.1],[.3,.3],[.1,.3],[.1,.1]]),
            region('A',contour=[[.6,.5],[.7,.5],[.7,.7],[.5,.7],[.5,.5],[.6,.5]])]
        scope={'regions':['P','A']}
        # Same segment union, with a different sample count and start point.
        self.assert_bound('similarity-grouping',rs,scope=scope)
        rs[1]['contour']=rs[1]['contour'][::-1]
        self.assert_bound('similarity-grouping',rs,scope=scope)
        rs[1]['contour']=[[.6,.5],[.7,.5],[.7,.7],[.5,.7],[.5,.5]]
        self.assert_conditional('similarity-grouping',rs,scope=scope)
        rs[1]['contour']=[[.6,.55],[.7,.5],[.7,.7],[.5,.7],[.5,.5],[.6,.55]]
        self.assert_conditional('similarity-grouping',rs,scope=scope)
