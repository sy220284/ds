"""Color relationships bind explicit local evidence without changing author targets."""
from copy import deepcopy
import unittest
from ds.decision_engine import design, validate_report
from ds.decision_catalog import catalog


def reg(rid, hex=None, **kw):
    r={'id':rid,'role':'primary' if rid=='A' else 'support',**kw}
    if hex is not None:r['color']={**r.get('color',{}),'hex':hex}
    return r


def link(a,b,kind,**kw):return {'from':a,'to':b,'kind':kind,**kw}


def brief(identity, regions, links=(), scope=None, **kw):
    return {'techniques':[{'id':identity,'scope':scope} if scope is not None else identity],
            'relations':{'regions':regions,'links':list(links)},**kw}


def test_report(b, expected):
    out=design(b)
    assert out['status']==expected, out
    if expected=='invalid':return out
    p=out['options'][0]
    assert p['author_brief']==b
    assert validate_report(out)['status']==expected
    return p


def evidence(p, identity):return next(x for x in p['relations']['color_evidence'] if x['id']==identity)


class AdvancedColor(unittest.TestCase):
    def test_obvious_hue_geometry_deviation_is_not_bound(self):
        for identity, hues in [('complementary',['#FF0000','#FF2200']),('analogous',['#FF0000','#00FFFF']),
                               ('triadic',['#FF0000','#FF2200','#FF4400']),('tone-on-tone',['#FF0000','#00FFFF']),
                               ('split-complement',['#FF0000','#FF2200','#FF4400']),('warm-cool',['#FF0000','#FF2200'])]:
            with self.subTest(identity=identity):
                rr=[reg(chr(65+i),h) for i,h in enumerate(hues)]
                b=brief(identity,rr,scope={'regions':[r['id'] for r in rr]})
                p=test_report(b,'conditional')
                e=evidence(p,identity);self.assertFalse(e['confirmed']);self.assertEqual(e['geometry_status'],'deviation')
                self.assertEqual(p['relations']['palette']['A']['hex'],hues[0])

    def test_hue_circle_wrap_and_artist_approximation(self):
        for identity, hues in [('complementary',['#FF0000','#00EEDD']),('analogous',['#FF0022','#FF2200']),
                               ('triadic',['#FF1000','#22FF00','#0022FF']),('tone-on-tone',['#FF1100','#AA0000']),
                               ('split-complement',['#FF0000','#00FFAA','#00AAFF']),('warm-cool',['#FF4400','#00AAFF'])]:
            with self.subTest(identity=identity):
                rr=[reg(chr(65+i),h) for i,h in enumerate(hues)]
                p=test_report(brief(identity,rr,scope={'regions':[r['id'] for r in rr]}),'valid')
                self.assertTrue(evidence(p,identity)['confirmed'])

    def test_hue_known_frame_intent_and_local_unknown_are_distinguished(self):
        rr=[reg('A','#F00000'),reg('B')]
        p=test_report(brief('complementary',rr),'valid')
        self.assertEqual(evidence(p,'complementary')['geometry_status'],'intent_only')
        p=test_report(brief('complementary',rr,scope={'regions':['A','B']}),'conditional')
        self.assertEqual(evidence(p,'complementary')['geometry_status'],'unconfirmed')

    def test_tetradic_group_full_four_distinct_hues_and_locks(self):
        rr=[reg('A','#FF0000'),reg('B','#00FFFF'),reg('C','#80FF00'),reg('D','#8000FF')]
        b=brief('tetradic',rr,scope={'regions':['A','B','C','D']})
        p=test_report(b,'valid');self.assertEqual(len(evidence(p,'tetradic')['hues_deg']),4)
        self.assertEqual(len(catalog(identity='tetradic')),1)
        b2=deepcopy(b);b2['relations']['regions'][3]['color']['area']=0
        test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['regions'][3]['color']['hex']='#00FFFF'
        test_report(b2,'conditional')
        b2=deepcopy(b);b2['techniques'].append({'id':'complementary','scope':{'regions':['D','C','B','A']}})
        test_report(b2,'invalid')
        b2=deepcopy(b);b2['constraints']={'color_mode':'achromatic'};test_report(b2,'invalid')

    def test_equiluminance_uses_real_relative_luminance_not_hsv_value(self):
        rr=[reg('A','#FF0000'),reg('B','#009400'),reg('X','#FFFFFF')]
        b=brief('equiluminant',rr,[link('A','B','separates')],scope={'regions':['A','B']})
        p=test_report(b,'valid');self.assertGreater(len(evidence(p,'equiluminant')['pairs']),0)
        b2=deepcopy(b);b2['relations']['regions'][1]['color']['hex']='#00FF00'
        test_report(b2,'conditional')
        b2=deepcopy(b);b2['techniques'][0]['scope']['regions']=['A','X'];test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['links'][0]['coverage']=0;test_report(b2,'conditional')

    def test_gradient_requires_actual_ordered_transition(self):
        rr=[reg('A','#FF0000',anchor=[.1,.5]),reg('B','#0000FF',anchor=[.9,.5]),reg('X','#00FF00')]
        b=brief('color-gradation',rr,[link('A','B','color-gradient')],scope={'regions':['A','B']})
        p=test_report(b,'valid');self.assertEqual(evidence(p,'color-gradation')['transitions'][0]['from'],'A')
        b2=deepcopy(b);b2['relations']['links'][0]['kind']='leads-to';test_report(b2,'conditional')
        b2=deepcopy(b);b2['techniques'][0]['scope']['regions']=['A','X'];test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['regions'][1].pop('anchor');test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['regions'][1]['color']['hex']='#FF0000';test_report(b2,'conditional')

    def test_simultaneous_induction_needs_same_target_different_grounds(self):
        rr=[reg('A','#939393'),reg('B','#939393'),reg('C','#FF8000'),reg('D','#0066FF')]
        b=brief('simultaneous-contrast',rr,[link('A','C','color-context'),link('B','D','color-context')],scope={'regions':['A','B','C','D']})
        p=test_report(b,'valid');e=evidence(p,'simultaneous-contrast');self.assertEqual(e['matching_targets'][0]['target_hex'],'#939393')
        b2=deepcopy(b);b2['relations']['links'][1]['coverage']=0;test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['regions'][1]['color']['hex']='#888888';test_report(b2,'conditional')
        b2=deepcopy(b);b2['techniques'][0]['scope']['regions']=['A','C'];test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['links'][0]['kind']='separates';test_report(b2,'conditional')

    def test_tonal_coloring_needs_different_input_values_and_colors(self):
        rr=[reg('A','#204080',finish={'input_value':.18}),reg('B','#DDA040',finish={'input_value':.8}),reg('X','#0080FF')]
        b=brief('tonal-color-mapping',rr,scope={'regions':['A','B']})
        p=test_report(b,'valid');self.assertEqual([r['input_value'] for r in evidence(p,'tonal-color-mapping')['samples']],[.18,.8])
        b2=deepcopy(b);b2['relations']['regions'][1]['finish']['input_value']=.18;test_report(b2,'conditional')
        b2=deepcopy(b);b2['techniques'][0]['scope']['regions']=['A','X'];test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['regions'][1]['color']['hex']='#204080';test_report(b2,'conditional')

    def test_pictorial_transparency_uses_authored_intersection_colors(self):
        rr=[reg('A','#FF0000'),reg('B','#0000FF'),reg('C','#BC00BC'),reg('X','#00FF00')]
        b=brief('color-transparency',rr,[link('A','B','color-overlap',color_overlap='C')],scope={'regions':['A','B','C']})
        p=test_report(b,'valid');self.assertEqual(evidence(p,'color-transparency')['overlaps'][0]['overlap'],'C')
        b2=deepcopy(b);b2['relations']['regions'][2]['color']['hex']='#00FF00';test_report(b2,'conditional')
        b2=deepcopy(b);b2['techniques'][0]['scope']['regions']=['A','B','X'];test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['links'][0]['coverage']=0;test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['links'][0]['color_overlap']='missing';test_report(b2,'invalid')

    def test_optical_mix_uses_same_patch_declared_marks_not_surface_texture(self):
        rr=[reg('A'),reg('B','#FF0000',parent='A',color={'area':.5},finish={'mark':{'kind':'dot','period':.01,'coverage':.5}}),
            reg('C','#00FF00',parent='A',color={'area':.5},finish={'mark':{'kind':'dot','period':.01,'coverage':.5}})]
        b=brief('optical-color-mixing',rr,[link('B','C','color-mix')],scope={'regions':['B','C']})
        p=test_report(b,'valid');self.assertEqual(evidence(p,'optical-color-mixing')['groups'][0]['linear_rgb_reference'],[.5,.5,0.0])
        b2=deepcopy(b);b2['relations']['regions'][1]['finish']={};b2['relations']['regions'][1]['surface']={'texture':True};test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['links'][0]['coverage']=0;test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['regions'][1]['color']['area']=0;test_report(b2,'conditional')

    def test_assimilation_needs_pattern_context_not_perceived_color_claim(self):
        rr=[reg('A','#939393',finish={'mark':{'kind':'line','period':.01,'coverage':.4}}),reg('B','#FF8000'),reg('C','#00AAFF')]
        b=brief('color-assimilation',rr,[link('A','B','color-context')],scope={'regions':['A','B']})
        p=test_report(b,'valid');e=evidence(p,'color-assimilation');self.assertEqual(e['scope_note'],'authored_spatial_color_relationship_not_perceived_color')
        b2=deepcopy(b);b2['relations']['regions'][0]['finish']['mark']['coverage']=0;test_report(b2,'conditional')
        b2=deepcopy(b);b2['relations']['links'][0]['kind']='separates';test_report(b2,'conditional')
        b2=deepcopy(b);b2['techniques'][0]['scope']['regions']=['A','C'];test_report(b2,'conditional')

    def test_area_chroma_and_color_reference_are_sparse_measured_targets(self):
        rr=[reg('A','#808080',color={'role':'dominant','area':.8,'intrinsic_hex':'#808080','illumination_hex':'#FFDD00'}),
            reg('B','#FF0000',color={'role':'accent','area':.1})]
        b=brief('muted-accent',rr,scope={'regions':['A','B']})
        p=test_report(b,'valid');self.assertEqual(evidence(p,'muted-accent')['comparisons'][0]['accent_area'],.1)
        self.assertEqual(p['relations']['precision']['color']['A']['intrinsic_target_oklab_distance'],0)
        b2=deepcopy(b);b2['relations']['regions'][1]['color']['hex']='#444444';test_report(b2,'conditional')

    def test_tetradic_frame_without_palette_is_conditional_and_has_no_nominal_area(self):
        p=test_report({'techniques':['tetradic']},'conditional')
        self.assertEqual(p['decisions']['color']['weight_targets'],{})

    def test_global_achromatic_lock_rejects_explicit_chromatic_mechanisms(self):
        for identity in ('equiluminant','optical-color-mixing','tonal-color-mapping','tetradic'):
            with self.subTest(identity=identity):
                test_report({'techniques':[identity], 'constraints':{'color_mode':'achromatic'}},'invalid')

    def test_color_overlap_is_declared_color_relation_not_bbox_overlap(self):
        rr=[reg('A','#FF0000',box=[.1,.1,.2,.2]),reg('B','#0000FF',box=[.5,.1,.2,.2]),reg('C','#BC00BC',box=[.3,.1,.2,.2])]
        b=brief('color-transparency',rr,[link('A','B','color-overlap',color_overlap='C')])
        p=test_report(b,'valid');self.assertEqual(evidence(p,'color-transparency')['overlaps'][0]['overlap'],'C')
        b['relations']['links']=[]
        b['relations']['regions'][1]['box']=[.1,.1,.2,.2];b['relations']['regions'][2]['box']=[.1,.1,.2,.2]
        test_report(b,'conditional')

    def test_tone_mapping_does_not_confirm_inconsistent_same_input_samples(self):
        rr=[reg('A','#204080',finish={'input_value':.2}),reg('B','#DDA040',finish={'input_value':.8}),reg('C','#DDA040',finish={'input_value':.2})]
        test_report(brief('tonal-color-mapping',rr),'conditional')
        test_report(brief('tonal-color-mapping',rr,scope={'regions':['A','B']}),'valid')

    def test_same_intrinsic_reference_compares_authored_targets_without_recoloring(self):
        rr=[reg('A','#A04040',color={'intrinsic_hex':'#804040','illumination_hex':'#FF0000'}),
            reg('B','#604040',color={'intrinsic_hex':'#804040','illumination_hex':'#0040FF'}),
            reg('C','#888888',color={'intrinsic_hex':'#804040','area':0})]
        p=test_report(brief('tone-on-tone',rr,scope={'regions':['A','B']}),'valid')
        q=p['relations']['color_reference_evidence'][0];self.assertEqual(q['regions'],['A','B'])
        self.assertGreater(q['target_oklab_span'],0);self.assertTrue(q['illumination_varied'])
        self.assertEqual(p['relations']['palette']['A']['hex'],'#A04040')

    def test_disjoint_hue_recurrence_does_not_depend_on_shape_repetition(self):
        rr=[reg('A','#F04040',anchor=[.1,.1]),reg('B','#A02020',anchor=[.8,.8]),reg('C','#F04020',anchor=[.5,.5])]
        p=test_report(brief('tone-on-tone',rr,scope={'regions':['A','B']}),'valid')
        self.assertEqual(evidence(p,'tone-on-tone')['color_recurrence_pairs'],[['A','B']])

    def test_tetradic_zero_unknown_and_unrelated_palette_do_not_complete_group(self):
        rr=[reg('A','#FF0000'),reg('B','#00FFFF'),reg('C','#80FF00'),reg('D'),reg('X','#8000FF')]
        b=brief('tetradic',rr,scope={'regions':['A','B','C','D']})
        test_report(b,'conditional')
        b['techniques'][0]['scope']['regions']=['A','B','C','X'];test_report(b,'valid')

    def test_new_color_links_are_discoverable_and_overlap_reference_is_not_optional(self):
        from ds.visual_relations import relation_catalog
        catalog=relation_catalog();self.assertTrue({'color-gradient','color-context','color-mix','color-overlap'}<=set(catalog['link_kinds']))
        self.assertIn('color_overlap',catalog['link_fields'])
        for item in (link('A','B','color-overlap'),link('A','B','color-overlap',color_overlap='A'),link('A','B','separates',color_overlap='C')):
            test_report(brief('color-transparency',[reg('A','#FF0000'),reg('B','#0000FF'),reg('C','#BC00BC')],[item]),'invalid')

    def test_link_scope_binds_explicit_overlap_reference_not_other_color_regions(self):
        rr=[reg('A','#FF0000'),reg('B','#0000FF'),reg('C','#BC00BC'),reg('X','#00FF00')]
        b=brief('color-transparency',rr,[link('A','B','color-overlap',color_overlap='C')],scope={'link':0})
        p=test_report(b,'valid');self.assertEqual(evidence(p,'color-transparency')['overlaps'][0]['overlap'],'C')
        b['relations']['regions'][2]['color']['area']=0;test_report(b,'conditional')

    def test_chromatic_link_local_exception_is_addressed_to_link_endpoints(self):
        rr=[reg('A','#FF0000'),reg('B','#009400'),reg('C','#808080')]
        b=brief('equiluminant',rr,[link('A','B','separates')],scope={'link':0})
        b['techniques'].append('achromatic')
        test_report(b,'valid')
        b['constraints']={'color_mode':'achromatic'};test_report(b,'invalid')

    def test_tetradic_four_hues_in_one_semicircle_are_not_two_opposing_pairs(self):
        # HSV hue angles 0,10,100,110 are all in one semicircle despite four distinct colors.
        rr=[reg('A','#FF0000'),reg('B','#FF2A00'),reg('C','#55FF00'),reg('D','#2AFF00')]
        test_report(brief('tetradic',rr,scope={'regions':['A','B','C','D']}),'conditional')

    def test_same_terminal_color_recurrence_is_not_tonal_hierarchy(self):
        rr=[reg('A','#FF0000',anchor=[.2,.5]),reg('B','#FF0000',anchor=[.8,.5])]
        p=test_report(brief('tone-on-tone',rr,scope={'regions':['A','B']}),'conditional')
        self.assertEqual(evidence(p,'tone-on-tone')['color_recurrence_pairs'],[['A','B']])
        rr[1]['color']['hex']='#AA0000';test_report(brief('tone-on-tone',rr,scope={'regions':['A','B']}),'valid')

    def test_unknown_third_group_member_cannot_borrow_known_pair_confirmation(self):
        rr=[reg('A','#FF0000'),reg('B','#00FFFF'),reg('C')]
        b=brief('complementary',rr,scope={'regions':['A','B','C']})
        p=test_report(b,'conditional');self.assertEqual(evidence(p,'complementary')['unknown_regions'],['C'])
        b['relations']['regions'][2]['color']={'hex':'#808080'};test_report(b,'valid')
        b['relations']['regions'][2]['color']={'area':0};test_report(b,'valid')

    def test_global_zero_saturation_author_lock_is_not_overridden_by_hue_technique(self):
        rr=[reg('A','#FF0000'),reg('B','#00FFFF')]
        for constraints in ({'saturation':0},{'saturation':0,'color_mode':'color'}):
            test_report(brief('complementary',rr,constraints=constraints),'invalid')
        test_report({'constraints':{'saturation':0,'color_mode':'color'},'relations':{'regions':[reg('A','#808080')]}},'valid')

    def test_transparency_requires_common_linear_interpolation_interval(self):
        for h in ('#FF00FF','#600060'):
            rr=[reg('A','#FF0000'),reg('B','#0000FF'),reg('C',h)]
            p=test_report(brief('color-transparency',rr,[link('A','B','color-overlap',color_overlap='C')]),'conditional')
            self.assertIsNone(evidence(p,'color-transparency')['overlaps'][0]['linear_rgb_common_quantized_t_interval'])
        rr=[reg('A','#000000'),reg('B','#FFFFFF'),reg('C','#FF0000')]
        test_report(brief('color-transparency',rr,[link('A','B','color-overlap',color_overlap='C')]),'conditional')
        rr=[reg('A','#FF0000'),reg('B','#0000FF'),reg('C','#BC00BC')]
        p=test_report(brief('color-transparency',rr,[link('A','B','color-overlap',color_overlap='C')]),'valid')
        lo,hi=evidence(p,'color-transparency')['overlaps'][0]['linear_rgb_common_quantized_t_interval'];self.assertLessEqual(lo,.5);self.assertGreaterEqual(hi,.5)

    def test_gradient_uses_explicit_primary_box_not_just_its_center(self):
        rr=[reg('A','#FF0000'),reg('B','#0000FF',anchor=[.9,.3])]
        b=brief('color-gradation',rr,[link('A','B','color-gradient',points=[[.45,.3],[.9,.3]])],constraints={'primary_box':[.1,.1,.4,.4]})
        test_report(b,'valid')
        b['relations']['links'][0]['points'][0]=[.65,.3];test_report(b,'conditional')

    def test_exact_rgb_hue_fractions_prevent_quantization_identity_collisions(self):
        rr=[reg('A','#F97C00'),reg('B','#FB7D00')]
        p=test_report(brief('analogous',rr,scope={'regions':['A','B']}),'valid')
        palette=p['relations']['palette'];self.assertNotEqual(palette['A']['target_hue_deg'],palette['B']['target_hue_deg'])
        self.assertGreater(abs(palette['A']['target_hue_deg']-palette['B']['target_hue_deg']),0)
        # Same ratios across distinct brightnesses still have exactly one hue.
        rr=[reg('A','#F08000'),reg('B','#784000')]
        p=test_report(brief('tone-on-tone',rr,scope={'regions':['A','B']}),'valid')
        self.assertEqual(p['relations']['palette']['A']['target_hue_deg'],p['relations']['palette']['B']['target_hue_deg'])

    def test_zero_area_color_is_not_an_active_gray_frame_conflict(self):
        rr=[reg('A','#808080'),reg('B','#FF0000',color={'area':0})]
        p=test_report(brief('achromatic',rr),'valid')
        self.assertEqual(p['relations']['palette']['B']['hex'],'#FF0000')
        rr[1]['color']['area']=.1;test_report(brief('achromatic',rr),'invalid')

    def test_simultaneous_comparison_cannot_select_one_link_as_complete_group(self):
        from ds.decision_catalog import uses_for
        self.assertNotIn('link',uses_for('simultaneous-contrast')[0].scope_kinds)
        rr=[reg('A','#939393'),reg('B','#FF0000')]
        b=brief('simultaneous-contrast',rr,[link('A','B','color-context')],scope={'regions':['A','B']})
        test_report(b,'conditional')

    def test_new_evidence_is_replay_verified(self):
        rr=[reg('A','#FF0000'),reg('B','#00FFFF')]
        b=brief('complementary',rr)
        report=design(b);report['options'][0]['relations']['color_evidence'][0]['confirmed']=False
        self.assertEqual(validate_report(report)['status'],'invalid')


if __name__=='__main__':unittest.main()
