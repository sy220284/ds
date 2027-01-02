"""New layout mechanisms consume explicit comparable geometry and attention."""
import copy
import json
import unittest

from ds.decision_engine import design, validate_report


def reg(rid, role='support', **kw):
    return {'id':rid,'role':role,**kw}


def link(a,b,kind='leads-to',**kw):
    return {'from':a,'to':b,'kind':kind,**kw}


def report(identity,regs=(),links=(),scope=None,**extra):
    relations={'regions':list(regs),'links':list(links),**extra.pop('relations',{})}
    brief={'aspect_ratio':'1:1','techniques':[identity if scope is None else {'id':identity,'scope':scope}],
           'relations':relations,**extra}
    result=design(brief)
    assert result['status'] in {'conditional','valid'},result
    plan=result['options'][0]
    assert plan['author_brief']==brief
    assert validate_report(json.loads(json.dumps(result)))['status']==result['status']
    return plan


class AdvancedLayoutA(unittest.TestCase):
    def status(self,identity,regs=(),links=(),scope=None,**kw):
        return report(identity,regs,links,scope,**kw)['technique_receipts'][0]['status']

    def check_cases(self,identity,regs,links=(),bad_regs=None,bad_links=None,scope=None,**kw):
        result=report(identity,regs,links,scope,**kw)
        self.assertEqual(result['technique_receipts'][0]['status'],'bound',result)
        self.assertTrue(result['relations']['precision']['layout'])
        self.assertEqual(self.status(identity),'conditional')
        if scope is None and len(regs)>=2:
            self.assertEqual(self.status(identity,regs,links,scope={'regions':[r['id'] for r in regs]},**kw),'bound')
            self.assertEqual(self.status(identity,regs,links,scope={'regions':[regs[0]['id']]},**kw),'conditional')
        if bad_regs is not None:self.assertEqual(self.status(identity,bad_regs,links,scope,**kw),'conditional')
        if bad_links is not None:self.assertEqual(self.status(identity,regs,bad_links,scope,**kw),'conditional')
        return result

    def test_polycentric_uses_comparable_equal_attention_not_center_count(self):
        regs=[reg('P','primary',anchor=[.2,.5],weight=2),reg('A',anchor=[.8,.5],weight=2),
              reg('Q','quiet',anchor=[.5,.8],weight=1)]
        plan=self.check_cases('polycentric-focus',regs,bad_regs=[regs[0],dict(regs[1],weight=1),regs[2]])
        self.assertEqual(plan['decisions']['hierarchy']['priority'],'polycentric')
        self.assertEqual(self.status('polycentric-focus',regs,scope={'regions':['P','Q']}),'conditional')
        self.assertEqual(self.status('polycentric-focus',regs,scope={'regions':['P','A']}),'bound')

    def test_all_over_uses_explicit_complete_attention_density_not_default_ratio(self):
        regs=[reg('P','primary',box=[0,0,.25,1],weight=1,color={'area':.25}),
              reg('A',box=[.25,0,.75,1],weight=3,color={'area':.75})]
        plan=self.check_cases('all-over-focus',regs,bad_regs=[regs[0],dict(regs[1],weight=2)])
        self.assertEqual(plan['decisions']['hierarchy']['priority'],'distributed')
        self.assertEqual(self.status('all-over-focus',[regs[0],dict(regs[1],color={'area':.5})]),'conditional')
        self.assertEqual(self.status('all-over-focus',[reg('P','primary'),reg('A')]),'conditional')
        bare=report('all-over-focus')
        self.assertEqual(bare['decisions']['hierarchy']['weight_targets'],{})

    def test_branching_attention_uses_distinct_routes_and_primary(self):
        regs=[reg('P','primary',anchor=[.5,.1]),reg('A',anchor=[.2,.5]),reg('B',anchor=[.8,.5])]
        routes=[link('P','A'),link('P','B')]
        self.check_cases('branching-focus',regs,routes,bad_links=[routes[0],link('A','B')])
        self.assertEqual(self.status('branching-focus',regs,[routes[0],dict(routes[1],coverage=0)]),'conditional')
        self.assertEqual(self.status('branching-focus',regs,[link('A','P'),link('A','B')]),'conditional')

    def test_hieratic_scale_orders_sizes_by_authored_weight_without_perspective(self):
        regs=[reg('P','primary',box=[0,0,.4,.4],weight=3),
              reg('A',box=[.5,0,.25,.25],weight=2),reg('B',box=[.8,0,.1,.1],weight=1)]
        self.check_cases('hieratic-scale',regs,bad_regs=[regs[0],dict(regs[1],weight=4),regs[2]],constraints={'depth':'flat'})
        self.assertEqual(self.status('hieratic-scale',regs),'conditional')
        self.assertEqual(self.status('hieratic-scale',[dict(r,space={'distance_m':5}) for r in regs]),'bound')

    def test_axial_symmetry_checks_all_addressed_anchors_in_local_domain(self):
        regs=[reg('P','primary',anchor=[.2,.3]),reg('A',anchor=[.8,.3]),reg('B',anchor=[.5,.7])]
        self.check_cases('axial-symmetry',regs,bad_regs=[regs[0],dict(regs[1],anchor=[.8,.4]),regs[2]])
        child=[reg('P','primary',box=[.1,.2,.4,.6]),reg('L',parent='P',anchor=[.2,.4]),reg('R',parent='P',anchor=[.4,.4])]
        self.assertEqual(self.status('axial-symmetry',child,scope={'regions':['L','R']}),'bound')
        self.assertEqual(self.status('axial-symmetry',child),'conditional')

    def test_rotational_symmetry_uses_angle_and_radius(self):
        regs=[reg('P','primary',anchor=[.5,.2]),reg('A',anchor=[.8,.5]),reg('B',anchor=[.5,.8]),reg('C',anchor=[.2,.5])]
        self.check_cases('rotational-symmetry',regs,bad_regs=[*regs[:3],dict(regs[3],anchor=[.21,.5])])
        self.assertEqual(self.status('rotational-symmetry',regs[:3]),'conditional')

    def test_concentric_needs_nested_closed_routes_not_only_two_curves(self):
        regs=[reg('P','primary',anchor=[.5,.5]),reg('A'),reg('B')]
        inner=[[.4,.4],[.6,.4],[.6,.6],[.4,.6],[.4,.4]]
        outer=[[.2,.2],[.8,.2],[.8,.8],[.2,.8],[.2,.2]]
        routes=[link('A','P',points=inner),link('B','P',points=outer)]
        self.check_cases('concentric',regs,routes,bad_links=[routes[0],dict(routes[1],points=outer[:-1])])
        self.assertEqual(self.status('concentric',regs,[routes[0],dict(routes[1],points=inner)]),'conditional')

    def test_spiral_distinguishes_radial_progression_from_c_curve(self):
        regs=[reg('P','primary',anchor=[.5,.5]),reg('S',anchor=[.1,.5])]
        path=[[.1,.5],[.5,.2],[.7,.5],[.5,.6],[.5,.5]]
        circle=[[.1,.5],[.5,.1],[.9,.5],[.5,.9],[.5,.5]]
        self.check_cases('spiral',regs,[link('S','P',points=path)],
                         bad_links=[link('S','P',points=circle)])
        self.assertEqual(self.status('spiral',regs,[link('S','P',points=path,coverage=0)]),'conditional')

    def test_cross_needs_proper_interior_intersection_at_readpoint(self):
        regs=[reg('P','primary',anchor=[.5,.5]),reg('A',anchor=[.1,.1]),reg('B',anchor=[.9,.9]),
              reg('C',anchor=[.1,.9]),reg('D',anchor=[.9,.1])]
        routes=[link('A','B'),link('C','D')]
        self.check_cases('cross-path',regs,routes,bad_links=[link('A','P'),link('C','P')])
        self.assertEqual(self.status('cross-path',[dict(regs[0],anchor=[.5,.4]),*regs[1:]],routes),'conditional')

    def test_outward_radial_is_directional_not_inward_or_parallel(self):
        regs=[reg('P','primary',anchor=[.5,.5]),reg('A',anchor=[.2,.2]),reg('B',anchor=[.8,.2])]
        self.check_cases('outward-radial',regs,[link('P','A'),link('P','B')],bad_links=[link('A','P'),link('B','P')])
        self.assertEqual(self.status('outward-radial',regs,[link('P','A'),link('P','B',points=[[.5,.5],[.1,.1]])]),'conditional')

    def test_register_bands_have_separate_groups_not_grid_points(self):
        regs=[reg('P','primary',box=[0,.1,1,.3]),reg('A',box=[0,.6,1,.3]),
              reg('C',parent='P',anchor=[.2,.2]),reg('D',parent='A',anchor=[.8,.8])]
        self.check_cases('register-bands',regs,bad_regs=regs[:2])
        self.assertEqual(self.status('register-bands',regs,scope={'regions':['P','A']}),'bound')
        self.assertEqual(self.status('register-bands',regs,scope={'regions':['C','D']}),'conditional')

    def test_tessellation_requires_true_closed_boundaries_and_no_gaps(self):
        left=[[0,0],[.5,0],[.5,1],[0,1],[0,0]]
        right=[[.5,0],[1,0],[1,1],[.5,1],[.5,0]]
        regs=[reg('P','primary',box=[0,0,.5,1],contour=left),
              reg('A',box=[.5,0,.5,1],contour=right)]
        self.check_cases('tessellation',regs,bad_regs=[regs[0],dict(regs[1],contour=right[:-1])])
        self.assertEqual(self.status('tessellation',[{k:v for k,v in r.items() if k!='contour'} for r in regs]),'conditional')
        gap=[[.6,0],[1,0],[1,1],[.6,1],[.6,0]]
        self.assertEqual(self.status('tessellation',[regs[0],reg('A',contour=gap)]),'conditional')

    def test_recursive_similarity_requires_nested_repeated_structure(self):
        regs=[reg('P','primary',box=[0,0,1,1]),reg('I',parent='P',box=[.4,.7,.2,.2]),
              reg('A',parent='P',anchor=[.2,.2]),reg('B',parent='P',anchor=[.8,.2]),
              reg('X',parent='I',anchor=[.45,.74]),reg('Y',parent='I',anchor=[.55,.74]),reg('Z',parent='I',anchor=[.5,.84])]
        self.check_cases('recursive-similarity',regs,bad_regs=[*regs[:-1],dict(regs[-1],anchor=[.52,.84])])
        self.assertEqual(self.status('recursive-similarity',regs,scope={'regions':['P','I']}),'bound')
        self.assertEqual(self.status('recursive-similarity',regs,scope={'regions':['A','B']}),'conditional')

    def test_isolation_detects_spatial_and_color_outliers_in_actual_repeat_group(self):
        regs=[reg('P','primary',anchor=[.8,.5]),reg('A',anchor=[.1,.5]),reg('B',anchor=[.2,.5])]
        repeats=[link('A','B','repeats'),link('B','P','repeats')]
        for technique in ('isolation-focus','break-rhythm'):
            self.assertEqual(self.status(technique,regs,repeats),'bound')
            equal=[dict(r,anchor=[x,.5],color={'hex':c}) for r,x,c in
                   zip(regs,[.5,.1,.3],['#ff0000','#222222','#222222'])]
            self.assertEqual(self.status(technique,equal,repeats),'bound')
            self.assertEqual(self.status(technique,[dict(r,color={'hex':'#222222'}) for r in equal],repeats),'conditional')

    def test_modular_grid_supports_staggered_rows_not_arbitrary_anchor_sets(self):
        regs=[reg('P','primary',anchor=[.2,.2]),reg('A',anchor=[.6,.2]),
              reg('B',anchor=[.3,.6]),reg('C',anchor=[.7,.6])]
        self.assertEqual(self.status('grid',regs),'bound')
        self.assertEqual(self.status('grid',[*regs[:3],dict(regs[3],anchor=[.65,.7])]),'conditional')

    def test_ranked_explicit_read_order_and_attention_channel_leaders_are_observable(self):
        regs=[reg('P','primary',weight=3,attention={'contrast':.9,'sharpness':.8}),
              reg('A',weight=2,attention={'contrast':.4,'sharpness':.9}),
              reg('B',weight=1,attention={'contrast':.1,'sharpness':.1})]
        p=report('ranked-focus',regs,relations={'read_order':['P','A','B'],'attention_mix':{'contrast':1,'sharpness':1}})
        layouts=p['relations']['precision']['layout']
        self.assertTrue(any('read_tiers' in x['witness'] for x in layouts))
        self.assertTrue(any('channel_leaders' in x['witness'] for x in layouts))
        self.assertEqual(p['relations']['read_order'],['P','A','B'])

    def test_oblique_axis_and_known_counterpart_size(self):
        regs=[reg('P','primary',anchor=[.2,.3]),reg('A',anchor=[.3,.2]),reg('B',anchor=[.7,.7])]
        self.assertEqual(self.status('axial-symmetry',regs),'bound')
        regs=[reg('P','primary',box=[.1,.3,.2,.2]),reg('A',box=[.75,.35,.1,.1])]
        self.assertEqual(self.status('axial-symmetry',regs),'conditional')

    def test_small_spiral_uses_relative_geometry_not_minimum_scale(self):
        regs=[reg('P','primary',anchor=[0,0]),reg('S',anchor=[1e-310,0])]
        path=[[1e-310,0],[8e-311,1e-311],[5e-311,2e-311],[3e-311,2e-311],[0,0]]
        self.assertEqual(self.status('spiral',regs,[link('S','P',points=path)]),'bound')

    def test_cross_does_not_borrow_an_unrelated_backdrop(self):
        regs=[reg('P','primary',anchor=[.5,.4]),reg('A',anchor=[.1,.1]),reg('B',anchor=[.9,.9]),
              reg('C',anchor=[.1,.9]),reg('D',anchor=[.9,.1]),reg('G','quiet',box=[0,0,1,1])]
        self.assertEqual(self.status('cross-path',regs,[link('A','B'),link('C','D')]),'conditional')

    def test_repeat_group_scope_keeps_outlier_at_addressed_endpoint(self):
        regs=[reg('P','primary',anchor=[.8,.5]),reg('A',anchor=[.1,.5]),reg('B',anchor=[.2,.5])]
        repeats=[link('A','B','repeats'),link('B','P','repeats')]
        self.assertEqual(self.status('break-rhythm',regs,repeats,scope={'link':1}),'bound')
        self.assertEqual(self.status('break-rhythm',regs,repeats,scope={'link':0}),'conditional')
        regs.append(reg('X',anchor=[.9,.8]))
        self.assertEqual(self.status('isolation-focus',regs,[link('A','B','repeats'),link('P','X','repeats')]),'conditional')

    def test_modular_boxes_share_true_row_boundaries(self):
        regs=[reg('P','primary',box=[0,0,.2,.2]),reg('A',box=[.2,0,.3,.2]),
              reg('B',box=[.5,0,.5,.2]),reg('C',box=[0,.4,.5,.2]),reg('D',box=[.5,.4,.5,.2])]
        p=report('grid',regs)
        self.assertEqual(p['technique_receipts'][0]['status'],'bound')
        self.assertEqual(p['relations']['precision']['layout'][0]['witness']['structure'],'modular-rows')
        self.assertEqual(self.status('grid',[*regs[:4],dict(regs[4],box=[.5,.5,.5,.2])]),'conditional')

    def test_nested_ranked_groups_keep_authored_order_separate(self):
        regs=[reg('P','primary',box=[0,0,.4,1],weight=3),reg('A',box=[.6,0,.4,1],weight=1),
              reg('B',parent='A',weight=2),reg('C',parent='A',weight=1)]
        p=report('ranked-focus',regs)
        witness=p['relations']['precision']['layout'][0]['witness']
        self.assertEqual(witness['local_groups'][0]['read_tiers'],[['B'],['C']])
        self.assertNotIn('B',p['relations']['read_order'])
        local=report('ranked-focus',regs,scope={'regions':['B','C']})
        self.assertEqual(local['technique_receipts'][0]['status'],'bound')
        self.assertNotIn('priority',local['decisions']['hierarchy'])
        self.assertEqual(local['relations']['precision']['layout'][0]['witness']['read_tiers'],[['B'],['C']])

    def test_tessellation_supports_subdivided_outer_edges_but_not_overlap(self):
        top=[[0,0],[1,0],[1,.5],[0,.5],[0,0]]
        a=[[0,.5],[.5,.5],[.5,1],[0,1],[0,.5]]
        b=[[.5,.5],[1,.5],[1,1],[.5,1],[.5,.5]]
        regs=[reg('P','primary',contour=top),reg('A',contour=a),reg('B',contour=b)]
        self.assertEqual(self.status('tessellation',regs),'bound')
        self.assertEqual(self.status('tessellation',[regs[0],regs[1],dict(regs[2],contour=a)]),'conditional')

    def test_explicit_flat_technique_supplies_nonperspective_size_intent(self):
        regs=[reg('P','primary',box=[0,0,.4,.4],weight=2),reg('A',box=[.5,0,.25,.25],weight=1)]
        out=design({'techniques':['flat-space','hieratic-scale'],'relations':{'regions':regs}})
        self.assertEqual({r['id']:r['status'] for r in out['options'][0]['technique_receipts']}['hieratic-scale'],'bound')

    def test_repeat_progression_and_alternation_derive_only_scoped_chain(self):
        regs=[reg('P','primary',anchor=[.1,.5],color={'hex':'#ffffff'}),
              reg('A',anchor=[.2,.5],color={'hex':'#333333'}),
              reg('B',anchor=[.4,.5],color={'hex':'#ffffff'}),
              reg('C',anchor=[.7,.5],color={'hex':'#333333'})]
        edges=[link('P','A','repeats'),link('A','B','repeats'),link('B','C','repeats')]
        p=report('rhythm',regs,edges)
        pattern=p['relations']['precision']['layout'][0]['witness']['chains'][0]
        self.assertEqual(pattern['gap_trend'],'increasing')
        self.assertTrue(pattern['color_alternation'])
        p=report('rhythm',regs,edges,scope={'regions':['B','C']})
        witness=p['relations']['precision']['layout'][0]['witness']
        self.assertNotIn('chains',witness)
        self.assertEqual(witness['pairs'],[{'from':'B','to':'C','basis':'authored_spacing'}])

    def test_incomplete_author_weights_do_not_become_weighted_rank(self):
        regs=[reg('P','primary',weight=2,attention={'contrast':.7}),
              reg('A',attention={'contrast':.9}),reg('B',attention={'contrast':.4})]
        p=report('ranked-focus',regs,relations={'attention_mix':{'contrast':1}})
        witness=p['relations']['precision']['layout'][0]['witness']
        self.assertNotIn('read_tiers',witness)
        self.assertEqual(witness['channel_leaders'],{'contrast':['A']})

    def test_concentric_uses_author_closed_contours_without_redundant_read_line(self):
        a=[[.2,.2],[.8,.2],[.8,.8],[.2,.8],[.2,.2]]
        b=[[.4,.4],[.6,.4],[.6,.6],[.4,.6],[.4,.4]]
        self.assertEqual(self.status('concentric',[reg('P','primary',contour=a),reg('B',contour=b)]),'bound')

    def test_frame_polycentric_respects_nested_primary_ownership(self):
        regs=[reg('G',anchor=[.2,.5],weight=1),reg('P','primary',parent='G',anchor=[.2,.5]),
              reg('A',anchor=[.8,.5],weight=1)]
        self.assertEqual(self.status('polycentric-focus',regs),'bound')

    def test_tessellation_uses_known_nonrectangular_parent_boundary(self):
        parent=[[.1,.1],[.9,.1],[.5,.9],[.1,.1]]
        left=[[.1,.1],[.5,.1],[.5,.9],[.1,.1]]
        right=[[.5,.1],[.9,.1],[.5,.9],[.5,.1]]
        regs=[reg('P','primary',contour=parent),reg('A',parent='P',contour=left),reg('B',parent='P',contour=right)]
        self.assertEqual(self.status('tessellation',regs,scope={'regions':['A','B']}),'bound')

    def test_all_over_can_reuse_actual_complete_tile_coverage_without_color_area(self):
        regs=[reg('P','primary',box=[0,0,.25,1],weight=1,contour=[[0,0],[.25,0],[.25,1],[0,1],[0,0]]),
              reg('A',box=[.25,0,.75,1],weight=3,contour=[[.25,0],[1,0],[1,1],[.25,1],[.25,0]])]
        p=report('all-over-focus',regs)
        self.assertEqual(p['technique_receipts'][0]['status'],'bound')
        witness=p['relations']['precision']['layout'][0]['witness']
        self.assertEqual(witness['area_basis'],'closed_contour_partition')

    def test_recursive_similarity_accepts_reflected_nested_shape(self):
        regs=[reg('P','primary',box=[0,0,1,1]),reg('I',parent='P',box=[.4,.7,.2,.2]),
              reg('A',parent='P',anchor=[.2,.2]),reg('B',parent='P',anchor=[.7,.2]),
              reg('X',parent='I',anchor=[.45,.84]),reg('Y',parent='I',anchor=[.55,.84]),reg('Z',parent='I',anchor=[.51,.72])]
        self.assertEqual(self.status('recursive-similarity',regs),'bound')

    def test_cross_is_invariant_to_sampling_and_distinguishes_tangent_touch(self):
        regs=[reg('P','primary',anchor=[.5,.5]),reg('A',anchor=[.1,.1]),reg('B',anchor=[.9,.9]),
              reg('C',anchor=[.1,.9]),reg('D',anchor=[.9,.1])]
        x=link('A','B',points=[[.1,.1],[.5,.5],[.9,.9]])
        y=link('C','D',points=[[.1,.9],[.5,.5],[.9,.1]])
        self.assertEqual(self.status('cross-path',regs,[x,y]),'bound')
        self.assertEqual(self.status('cross-path',regs,[x,link('C','D')]),'bound')
        regs[-1]['anchor']=[.3,.7]
        tangent=link('C','D',points=[[.1,.9],[.5,.5],[.3,.7]])
        self.assertEqual(self.status('cross-path',regs,[x,tangent]),'conditional')

    def test_all_over_cannot_prove_impossible_area_capacity(self):
        regs=[reg('P','primary',box=[.1,.1,.1,.1],weight=1,color={'area':.5}),
              reg('A',box=[.8,.8,.1,.1],weight=1,color={'area':.5})]
        p=report('all-over-focus',regs)
        self.assertEqual(p['technique_receipts'][0]['status'],'conditional')
        self.assertIn('REGION_COLOR_AREA_NOTE',{i['code'] for i in p['validation']['issues']})

    def test_branching_requires_known_common_origin(self):
        regs=[reg('P','primary'),reg('A',anchor=[.2,.6]),reg('B',anchor=[.8,.6])]
        a=link('P','A',points=[[.1,.1],[.2,.6]])
        b=link('P','B',points=[[.9,.1],[.8,.6]])
        self.assertEqual(self.status('branching-focus',regs,[a,b]),'conditional')
        self.assertEqual(self.status('branching-focus',regs,[a,dict(b,points=[[.1,.1],[.8,.6]])]),'bound')

    def test_recursive_equal_size_translation_is_not_shrinking(self):
        regs=[reg('P','primary'),reg('I',parent='P',anchor=[.24,.42]),reg('A',parent='P',anchor=[.48,.11]),
              reg('B',parent='P',anchor=[.45,.22]),reg('X',parent='I',anchor=[.65,.39]),
              reg('Y',parent='I',anchor=[.44,.59]),reg('Z',parent='I',anchor=[.68,.28])]
        self.assertEqual(self.status('recursive-similarity',regs),'conditional')

    def test_zero_attention_quiet_region_does_not_block_polycentric_focus(self):
        regs=[reg('P','primary',anchor=[.2,.5],attention={'color':.7}),
              reg('A',anchor=[.8,.5],attention={'color':.7}),
              reg('Q','quiet',anchor=[.5,.9],attention={'color':0})]
        self.assertEqual(self.status('polycentric-focus',regs,relations={'attention_mix':{'color':1}}),'bound')

    def test_regular_box_centers_do_not_invent_spacing_outlier_from_float_roundoff(self):
        regs=[reg('P','primary',box=[.3,.3,.1,.1]),reg('A',box=[.1,.3,.1,.1]),reg('B',box=[.2,.3,.1,.1])]
        links=[link('A','B','repeats'),link('B','P','repeats')]
        self.assertEqual(self.status('isolation-focus',regs,links),'conditional')
        self.assertEqual(self.status('break-rhythm',regs,links),'conditional')

    def test_complete_tiny_contour_cannot_support_larger_declared_area(self):
        t=1e-300
        regs=[reg('P','primary',anchor=[t/2,t/2],weight=t,color={'area':t},
                  contour=[[0,0],[t,0],[0,t],[0,0]]),
              reg('A',anchor=[.5,.5],weight=1,color={'area':1},
                  contour=[[t,0],[1,0],[1,1],[0,1],[0,t],[t,0]])]
        self.assertEqual(self.status('tessellation',regs),'bound')
        self.assertEqual(self.status('all-over-focus',regs),'conditional')

    def test_measured_layout_witness_replay_rejects_tampering(self):
        p=report('axial-symmetry',[reg('P','primary',anchor=[.2,.5]),reg('A',anchor=[.8,.5])])
        tampered=copy.deepcopy(p)
        tampered['relations']['precision']['layout'][0]['witness']={}
        from ds.decision_engine import validate
        self.assertEqual(validate(tampered)['status'],'invalid')


if __name__=='__main__':unittest.main()
