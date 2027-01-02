"""Actual hierarchy, guide, balance, topology and negative-shape controls."""
import json
import math
import unittest

from ds.decision_engine import design, validate_report
from ds.design_geometry import physical_direction


def r(rid,role='support',**kw):return {'id':rid,'role':role,**kw}
def p(**kw):return r('P','primary',**kw)
def link(a,b,kind='leads-to',**kw):return {'from':a,'to':b,'kind':kind,**kw}


def render(identity,regions=(),links=(),scope='frame',constraints=None,aspect='1:1',**relations):
    brief={'aspect_ratio':aspect,'techniques':[{'id':identity,'scope':scope}],
           'relations':{'regions':list(regions),'links':list(links),**relations}}
    if constraints is not None:brief['constraints']=constraints
    out=design(brief)
    assert out['status'] in ('valid','conditional'),out
    plan=out['options'][0]
    assert plan['author_brief']==brief
    assert validate_report(json.loads(json.dumps(out,allow_nan=False)))['status']==out['status']
    return plan


def status(*a,**kw):return render(*a,**kw)['technique_receipts'][0]['status']


class LayoutQualityA(unittest.TestCase):
    def test_actual_hierarchy_not_fixed_role_ratio(self):
        for identity in ('single-focus','ranked-focus','environment-focus'):
            if identity=='environment-focus':
                regs=[p(weight=3,box=[0,0,1,1]),r('A',parent='P',anchor=[.2,.3],weight=2),r('Q','quiet',parent='P',anchor=[.7,.7],weight=1)]
            else:
                regs=[p(weight=3,anchor=[.2,.5]),r('A',weight=2,anchor=[.8,.5]),r('Q','quiet',weight=1)]
            self.assertEqual(status(identity,regs,read_order=['P','A','Q']),'bound')
            bad=[p(weight=.1,box=[.1,.1,.1,.1]),r('A',weight=5,box=[.2,.2,.7,.7]),r('Q','quiet',weight=1)]
            self.assertEqual(status(identity,bad,read_order=['A','P','Q']),'conditional')
            sparse=render(identity)
            self.assertEqual(sparse['technique_receipts'][0]['status'],'conditional')
            self.assertIn('priority',sparse['decisions']['hierarchy'])

    def test_single_focus_needs_unique_dominance_ranked_can_use_actual_sequence(self):
        regs=[p(weight=1),r('A',weight=1)]
        self.assertEqual(status('single-focus',regs,read_order=['P','A']),'conditional')
        self.assertEqual(status('ranked-focus',regs,read_order=['P','A']),'bound')
        self.assertEqual(status('ranked-focus',regs,read_order=['A','P']),'conditional')
        self.assertEqual(status('ranked-focus',regs),'conditional')

    def test_environment_priority_distinct_structural_overall_group(self):
        regs=[p(weight=3,box=[.1,.1,.4,.4]),r('A',weight=1,box=[.7,.2,.2,.2])]
        self.assertEqual(status('ranked-focus',regs,read_order=['P','A']),'bound')
        self.assertEqual(status('environment-focus',regs,read_order=['P','A']),'conditional')
        regs=[p(box=[0,0,1,1]),r('A',parent='P',anchor=[.3,.3]),r('B',parent='P',anchor=[.7,.7])]
        self.assertEqual(status('environment-focus',regs,read_order=['P','A','B']),'bound')

    def test_contrast_focus_checks_all_addressed_competitors(self):
        regs=[p(finish={'local_contrast':.5}),r('A',finish={'local_contrast':.2}),r('B',finish={'local_contrast':.9})]
        ls=[link('P','A','separates'),link('P','B','separates')]
        self.assertEqual(status('contrast-focus',regs[:2],ls[:1]),'bound')
        for order in (ls,ls[::-1]):self.assertEqual(status('contrast-focus',regs,order),'conditional')

    def test_dual_focus_cannot_borrow_unrelated_auxiliary_route(self):
        regs=[p(anchor=[.1,.3]),r('A',anchor=[.5,.5]),r('B',anchor=[.9,.4])]
        self.assertEqual(status('dual-focus',regs,[link('P','A')]),'bound')
        self.assertEqual(status('dual-focus',regs,[link('A','B')]),'conditional')
        self.assertEqual(status('dual-focus',regs,[link('A','B')],scope={'regions':['A','B']}),'bound')
        self.assertEqual(status('dual-focus',regs,[link('P','A',points=[[.1,.3],[.2,.9]])]),'conditional')
        self.assertEqual(status('dual-focus',regs,[link('P','A',points=[[.1,.3],[.5,.5],[.1,.3]])]),'bound')

    def test_four_guide_anchors_actual_alignment_despite_author_lock(self):
        for identity,x in (('centered',.5),('thirds',1/3),('golden-ratio',(3-math.sqrt(5))/2),('five-grid',.4)):
            with self.subTest(identity=identity):
                self.assertEqual(status(identity,[p(anchor=[x,.5])]),'bound')
                out=render(identity,[p(anchor=[.17,.5])])
                self.assertEqual(out['technique_receipts'][0]['status'],'conditional')
                self.assertEqual(out['relations']['geometry']['anchor'],[.17,.5])
                self.assertTrue(any(i['severity']=='warning' for i in out['validation']['issues']))
        self.assertEqual(status('thirds',[p(anchor=[.5,1/3])]),'bound')

    def test_local_guides_use_actual_nearest_known_domain(self):
        regs=[p(box=[0,0,1,1]),r('G',parent='P',box=[.2,.1,.6,.8]),r('A',parent='G',anchor=[.4,.5])]
        self.assertEqual(status('thirds',regs,scope={'region':'A'}),'bound')
        regs[2]['anchor']=[.3,.5]
        self.assertEqual(status('thirds',regs,scope={'region':'A'}),'conditional')

    def test_balance_separates_true_corner_from_other_asymmetry(self):
        corner=[p(box=[.03,.03,.1,.1],weight=1),r('B',box=[.55,.55,.4,.4],weight=1.8)]
        lateral=[p(box=[.03,.45,.1,.1],weight=1),r('B',box=[.55,.3,.4,.4],weight=1.8)]
        symmetry=[p(box=[.1,.4,.2,.2],weight=1),r('B',box=[.7,.4,.2,.2],weight=1)]
        edge=[link('P','B','balances')]
        for identity in ('asymmetric','corner-balance'):
            self.assertEqual(status(identity,corner,edge),'bound')
            self.assertEqual(status(identity,symmetry,edge),'conditional')
        self.assertEqual(status('asymmetric',lateral,edge),'bound')
        self.assertEqual(status('corner-balance',lateral,edge),'conditional')

    def test_explicit_balance_pair_can_use_same_group_with_unrelated_unknown(self):
        regs=[p(anchor=[.3,.5],weight=3),r('B',anchor=[.8,.5],weight=1),r('U')]
        self.assertEqual(status('asymmetric',regs,[link('P','B','balances')]),'bound')
        self.assertEqual(status('corner-balance',regs,[link('P','B','balances')]),'conditional')

    def test_diagonal_distinguishes_author_geometry_from_guide_only(self):
        regs=[p(anchor=[.5,.5]),r('A',anchor=[.1,.1])]
        self.assertEqual(status('diagonal',regs,[link('A','P')]),'bound')
        regs[1]['anchor']=[.1,.5]
        self.assertEqual(status('diagonal',regs,[link('A','P')]),'conditional')
        self.assertEqual(status('diagonal',[p(anchor=[.5,.5])]),'bound')

    def test_harmonic_armature_uses_actual_physical_perpendicular_feet(self):
        for aspect,a in (('1:1',1),('2:1',2),('9:16',9/16)):
            with self.subTest(aspect=aspect):
                out=render('harmonious-triangle',[p(anchor=[.5,.5])],aspect=aspect)
                lines=out['decisions']['composition']['geometry'][0]['line_segments']
                self.assertEqual(len(lines),3)
                expected={round(1/(a*a+1),10),round(a*a/(a*a+1),10)}
                feet={round(line[-1][0],10) for line in lines[1:]}
                self.assertEqual(feet,expected)
                d=physical_direction(*lines[0],a)
                for line in lines[1:]:
                    u=physical_direction(*line,a)
                    self.assertAlmostEqual(sum(x*y for x,y in zip(d,u)),0,places=8)

    def test_dynamic_symmetry_not_same_armature_union_in_non_square_frame(self):
        harmony=render('harmonious-triangle',[p(anchor=[.5,.5])],aspect='2:1')
        dynamic=render('dynamic-symmetry',[p(anchor=[.5,.5])],aspect='2:1')
        h=harmony['decisions']['composition']['geometry'][0]['line_segments']
        d=dynamic['decisions']['composition']['geometry'][0]['line_segments']
        self.assertGreater(len(d),len(h))
        self.assertIn([[0,0],[1,1]],d)
        self.assertIn([[0,1],[1,0]],d)
        self.assertTrue(any(abs(point[0]-.2)<1e-8 for line in d for point in line))

    def test_radial_requires_common_actual_target_not_two_different_box_points(self):
        regs=[p(box=[.3,.3,.4,.4]),r('A',anchor=[0,.4]),r('B',anchor=[.6,.9])]
        one=link('A','P',points=[[0,.4],[.5,.5]])
        two=link('B','P',points=[[.6,.9],[.5,.5]])
        self.assertEqual(status('radial',regs,[one,two]),'bound')
        self.assertEqual(status('radial',regs,[dict(one,points=[[0,.4],[.4,.4]]),dict(two,points=[[.6,.9],[.6,.6]])]),'conditional')

    def test_s_curve_not_confirmed_by_z_fold_even_with_added_samples(self):
        regs=[p(),r('A')]
        z=[[.1,.1],[.8,.1],[.1,.7],[.8,.7]]
        for points in (z,[[.1,.1],[.45,.1],[.8,.1],[.45,.4],[.1,.7],[.8,.7]]):
            self.assertEqual(status('z-path',regs,[link('A','P',points=points)]),'bound')
            self.assertEqual(status('s-curve',regs,[link('A','P',points=points)]),'conditional')
        self.assertEqual(status('s-curve',regs,[link('A','P',points=[[.1,.1],[.2,.4],[.4,.5],[.6,.5],[.8,.6]])]),'bound')

    def test_frame_within_uses_known_contour_not_requiring_duplicate_box(self):
        outer=[[.1,.1],[.9,.1],[.9,.9],[.1,.9],[.1,.1]]
        regs=[p(contour=[[.3,.3],[.4,.3],[.4,.4],[.3,.4],[.3,.3]]),r('F',contour=outer)]
        self.assertEqual(status('frame-within',regs,[link('F','P','frames')]),'bound')
        regs[0]['contour']=[[0,.3],[.05,.3],[.05,.4],[0,.4],[0,.3]]
        self.assertEqual(status('frame-within',regs,[link('F','P','frames')]),'conditional')
        self.assertEqual(status('frame-within',[p(anchor=[.5,.5]),r('F',anchor=[.5,.5])],[link('F','P','frames')]),'conditional')

    def test_negative_shape_duties_do_not_borrow_generic_margins(self):
        full=[p(box=[0,0,1,1])]
        for identity in ('negative-space','count-white','open-close'):
            self.assertEqual(status(identity,full),'conditional')
        regs=[p(box=[.1,.35,.2,.3]),r('Q','quiet',box=[.6,.2,.3,.6])]
        route=link('P','Q','directs',direction=[1,0],negative_shape='open')
        self.assertEqual(status('negative-space',regs,[route]),'bound')
        self.assertEqual(status('negative-space',regs,[dict(route,direction=[-1,0])]),'conditional')
        self.assertEqual(status('count-white',regs,[route]),'conditional')
        self.assertEqual(status('open-close',regs,[route]),'conditional')

    def test_explicit_clearance_and_weighted_quiet_shape(self):
        regs=[p(box=[.1,.3,.2,.4],weight=2),r('Q','quiet',box=[.6,.2,.3,.6],weight=1)]
        self.assertEqual(status('negative-space',regs,constraints={'negative_space':'right'}),'bound')
        self.assertEqual(status('negative-space',regs,constraints={'negative_space':'left'}),'conditional')
        self.assertEqual(status('count-white',regs,[link('P','Q','balances')]),'bound')
        self.assertEqual(status('negative-space',regs,scope={'region':'Q'}),'bound')
        self.assertEqual(status('count-white',[regs[0],r('Q','quiet',anchor=[.75,.5],weight=1)]),'conditional')

    def test_count_white_has_distinct_complementary_shape(self):
        a=[[.1,.1],[.5,.1],[.5,.9],[.1,.9],[.1,.1]]
        b=[[.5,.1],[.9,.1],[.9,.9],[.5,.9],[.5,.1]]
        regs=[p(contour=a,color={'hex':'#ffffff'}),r('Q','quiet',contour=b,color={'hex':'#000000'})]
        rel=link('P','Q','separates',edge_relation='complementary',negative_shape='closed')
        self.assertEqual(status('count-white',regs,[rel]),'bound')
        self.assertEqual(status('count-white',regs,[dict(rel,coverage=0)]),'conditional')
        self.assertEqual(status('negative-space',regs,[rel]),'conditional')

    def test_open_close_uses_actual_ordered_density_change(self):
        regs=[p(anchor=[.05,.5]),r('A',anchor=[.12,.5]),r('B',anchor=[.5,.5]),r('C',anchor=[.57,.5]),r('D',anchor=[.95,.5])]
        ls=[link(a,b,'repeats') for a,b in zip('PABC','ABCD')]
        self.assertEqual(status('open-close',regs,ls,read_order=list('PABCD')),'bound')
        for i,region in enumerate(regs):region['anchor']=[.1+.2*i,.5]
        self.assertEqual(status('open-close',regs,ls,read_order=list('PABCD')),'conditional')

    def test_repetition_and_read_loop_need_actual_visible_paths(self):
        regs=[p(anchor=[.2,.2]),r('A',anchor=[.5,.2]),r('B',anchor=[.8,.2])]
        ls=[link('P','A','repeats'),link('A','B','repeats')]
        self.assertEqual(status('rhythm',regs,ls),'bound')
        for region in regs:region['anchor']=[.2,.2]
        self.assertEqual(status('rhythm',regs,ls),'conditional')
        cyc=[link('P','A'),link('A','B'),link('B','P')]
        self.assertEqual(status('closed-loop',[p(),r('A'),r('B')],cyc),'conditional')
        self.assertEqual(status('closed-loop',[p(),r('A')],[link('P','A',points=[[.1,.1],[.3,.2]]),link('A','P',points=[[.7,.7],[.9,.8]])]),'conditional')
        self.assertEqual(status('closed-loop',[p(anchor=[.1,.1]),r('A',anchor=[.8,.1]),r('B',anchor=[.5,.8])],cyc),'bound')

    def test_repetition_same_contour_resampling_not_new_rhythm(self):
        original=[[.1,.1],[.3,.1],[.3,.3],[.1,.3],[.1,.1]]
        sampled=[[.1,.1],[.2,.1],[.3,.1],[.3,.3],[.1,.3],[.1,.1]]
        regs=[p(contour=original),r('A',contour=sampled)]
        self.assertEqual(status('rhythm',regs,[link('P','A','repeats')]),'conditional')
        regs[1]['contour']=[[.4,.1],[.6,.1],[.6,.3],[.4,.3],[.4,.1]]
        self.assertEqual(status('rhythm',regs,[link('P','A','repeats')]),'bound')

    def test_t_junction_uses_whole_stem_endpoint_not_sampled_x(self):
        regs=[p(),r('A'),r('B')]
        crossbar=link('A','P',points=[[.1,.5],[.9,.5]])
        stem=link('B','P',points=[[.5,.1],[.5,.5]])
        self.assertEqual(status('t-junction',regs,[crossbar,stem]),'bound')
        self.assertEqual(status('t-junction',regs,[dict(crossbar,points=[[.1,.5],[.5,.5],[.9,.5]]),stem]),'bound')
        self.assertEqual(status('t-junction',regs,[crossbar,dict(stem,points=[[.5,.1],[.5,.5],[.5,.9]])]),'conditional')
        self.assertEqual(status('t-junction',regs,[crossbar,dict(stem,points=[[.5,.5],[.5,.9],[.4,.9],[.5,.5]])]),'conditional')

    def test_complete_occlusion_hides_focal_leader_and_competitor(self):
        regs=[p(weight=3,anchor=[.3,.4]),r('A',weight=1,anchor=[.7,.4]),r('O',weight=.2)]
        for identity in ('single-focus','ranked-focus'):
            self.assertEqual(status(identity,regs,[link('O','P','occludes',coverage=1)],read_order=['P','A']),'conditional')
            self.assertEqual(status(identity,regs,[link('O','P','occludes',coverage=0)],read_order=['P','A']),'bound')
        regs=[p(finish={'local_contrast':.8}),r('A',finish={'local_contrast':.3}),
              r('B',finish={'local_contrast':1}),r('O')]
        links=[link('P','A','separates'),link('P','B','separates')]
        self.assertEqual(status('contrast-focus',regs,links+[link('O','B','occludes',coverage=1)]),'bound')
        self.assertEqual(status('contrast-focus',regs,links+[link('O','P','occludes',coverage=1)]),'conditional')
        self.assertEqual(status('contrast-focus',regs,links+[link('O','B','occludes',coverage=0)]),'conditional')

    def test_environment_and_count_white_cannot_use_hidden_authored_domain(self):
        regs=[p(box=[.1,.1,.8,.8]),r('A',parent='P',box=[.2,.2,.2,.2]),
              r('B',parent='P',box=[.6,.6,.2,.2]),r('O')]
        self.assertEqual(status('environment-focus',regs,[link('O','A','occludes',coverage=1),link('O','B','occludes',coverage=1)],read_order=['P','A','B']),'conditional')
        regs=[p(box=[.1,.2,.3,.6],weight=2),r('Q','quiet',box=[.6,.2,.3,.6],weight=1),r('O')]
        self.assertEqual(status('count-white',regs,[link('P','Q','balances'),link('O','Q','occludes',coverage=1)]),'conditional')
        self.assertEqual(status('negative-space',regs,[link('O','Q','occludes',coverage=1)],scope={'region':'Q'}),'conditional')
        regs=[p(anchor=[.5,.5]),r('O')]
        self.assertEqual(status('centered',regs,[link('O','P','occludes',coverage=1)]),'conditional')
        self.assertEqual(status('centered',constraints={'anchor':[.5,.5]}),'bound')
        self.assertEqual(status('five-grid',constraints={'anchor':[.4,.4]}),'bound')
        regs=[p(box=[.2,.2,.2,.2]),r('F',box=[.1,.1,.8,.8]),r('O')]
        self.assertEqual(status('frame-within',regs,[link('F','P','frames'),link('O','P','occludes',coverage=1)]),'conditional')

    def test_asymmetry_needs_actual_counterweight_not_a_cluster(self):
        regs=[p(weight=3,anchor=[.08,.08]),r('A',weight=1,anchor=[.18,.18])]
        out=render('asymmetric',regs)
        self.assertEqual(out['technique_receipts'][0]['status'],'conditional')
        self.assertIn('balance_center',out['relations']['precision']['layout'][0]['witness'])
        regs[1]['anchor']=[.82,.5]
        self.assertEqual(status('asymmetric',regs),'bound')

    def test_closed_loop_respects_authored_shape_even_without_anchor(self):
        regs=[p(contour=[[.1,.1],[.2,.1],[.2,.2],[.1,.2],[.1,.1]]),
              r('A',contour=[[.7,.1],[.8,.1],[.8,.2],[.7,.2],[.7,.1]])]
        self.assertEqual(status('closed-loop',regs,[link('P','A',points=[[.15,.15],[.75,.15],[.15,.15]])]),'bound')
        self.assertEqual(status('closed-loop',regs,[link('P','A',points=[[.2,.8],[.7,.8],[.5,.9],[.2,.8]])]),'conditional')

    def test_s_and_t_reject_actual_multi_fold_or_four_arms(self):
        regs=[p(),r('A'),r('B')]
        self.assertEqual(status('s-curve',regs,[link('A','P',points=[[.1,.1],[.3,.8],[.5,.1],[.7,.8],[.9,.1]])]),'conditional')
        self.assertEqual(status('t-junction',regs,[link('A','P',points=[[.1,.5],[.5,.5],[.9,.5]]),
                          link('B','P',points=[[.5,.1],[.5,.5],[.5,.9],[.5,.5]])]),'conditional')

    def test_claimed_leave_room_not_fully_occupied_by_stronger_known_form(self):
        regs=[p(box=[.1,.3,.2,.4],weight=2),r('Q','quiet',box=[.3,0,.7,1],
              contour=[[.3,0],[1,0],[1,1],[.3,1],[.3,0]],weight=1,
              color={'hex':'#333333','area':.7},finish={'local_contrast':0})]
        self.assertEqual(status('negative-space',regs,constraints={'negative_space':'right'}),'bound')
        regs[1].update(role='support',weight=10,finish={'local_contrast':1})
        self.assertEqual(status('negative-space',regs,constraints={'negative_space':'right'}),'conditional')


if __name__=='__main__':unittest.main()
