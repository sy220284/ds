"""Scope belongs to actual carriers; artist intent and shared evidence stay distinct."""
import unittest

from ds.decision_engine import design, validate_report


def sel(identity, scope):
    return {'id':identity,'scope':scope}


def reg(rid,role='support',**kw):
    return {'id':rid,'role':role,**kw}


def color(hex,role='support',**kw):
    return {'hex':hex,'role':role,**kw}


def report(techniques,regions,links=(),**extra):
    brief={'techniques':techniques,'relations':{'regions':regions,'links':list(links)},**extra}
    out=design(brief)
    if out['options']:
        assert out['options'][0]['author_brief']==brief
        assert validate_report(out)['status']==out['status']
    return out


def receipts(out):
    return [r['status'] for r in out['options'][0]['technique_receipts']]


def codes(out):
    return {i['code'] for i in (out['issues'] if out['status']=='invalid' else out['options'][0]['validation']['issues'])}


class ScopeContext(unittest.TestCase):
    def test_palette_relationships_claim_whole_group_not_common_endpoint(self):
        regs=[reg('P','primary',color=color('#FF0000','dominant')),reg('B',color=color('#00FFFF')),reg('C',color=color('#FF6600','accent'))]
        ts=[sel('complementary',{'regions':['P','B']}),sel('analogous',{'regions':['P','C']})]
        out=report(ts,regs);self.assertEqual(out['status'],'valid')
        self.assertEqual(receipts(out),['bound','bound'])
        self.assertEqual(out['options'][0]['decisions']['color']['local_targets'],report(ts[::-1],regs)['options'][0]['decisions']['color']['local_targets'])
        ts[1]['scope']['regions']=['B','P']
        self.assertIn('COMPETING_DECISIONS',codes(report(ts,regs)))
        ts=[sel('low-key',{'regions':['P','B']}),sel('high-key',{'region':'P'})]
        self.assertIn('COMPETING_DECISIONS',codes(report(ts,regs))) # genuine overlapping scalar targets

    def test_tag_is_not_exclusive_across_axes(self):
        regs=[reg('P','primary',anchor=[.5,.5],layer='far'),reg('L',anchor=[.1,.9],layer='near'),reg('R',anchor=[.9,.9],layer='near')]
        links=[{'from':rid,'to':'P','kind':'leads-to','points':[regs[i]['anchor'],[.5,.5]]} for i,rid in ((1,'L'),(2,'R'))]
        ts=['leading-lines','one-point','dual-focus']
        plain=report(ts,regs,links)
        self.assertEqual(plain['status'],'valid')
        tagged=report(ts,regs,[dict(l,technique='leading-lines') for l in links])
        self.assertEqual(tagged['status'],'valid')
        self.assertEqual(receipts(plain),receipts(tagged))
        # A different specific composition label does not certify its shape.
        unrelated=report([sel('s-curve',{'link':0})],regs,[dict(links[0],technique='leading-lines'),links[1]])
        self.assertEqual(receipts(unrelated),['conditional'])

    def test_near_focus_uses_selected_near_and_comparable_context(self):
        regs=[reg('P','primary',layer='near'),reg('B',layer='far')]
        ts=[sel('near-focus',{'region':'P'})]
        out=report(ts,regs);self.assertEqual(receipts(out),['bound'])
        self.assertEqual(out['options'][0]['relations']['focus_targets']['P']['value'],'sharp')
        self.assertEqual(out['options'][0]['relations']['focus_targets']['B']['value'],'unspecified')
        self.assertEqual(receipts(report(ts,regs[:1])),['conditional'])
        self.assertEqual(receipts(report([sel('near-focus',{'region':'B'})],regs)),['conditional'])
        # A distant detail from a different ownership group is not automatically a peer.
        other=[reg('P','primary',layer='near'),reg('G'),reg('B',parent='G',layer='far')]
        self.assertEqual(receipts(report(ts,other)),['conditional'])

    def test_separation_link_scope_is_shared_only_when_selected_neighbor_matches(self):
        regs=[reg('P','primary',color=color('#FFFFFF','dominant')),reg('S',color=color('#111111')),reg('Q',color=color('#222222'))]
        edge={'from':'P','to':'S','kind':'separates','technique':'figure-ground'}
        out=report([sel('silhouette',{'region':'S'}),'figure-ground'],regs,[edge])
        self.assertEqual(receipts(out),['bound','bound'])
        self.assertEqual(receipts(report([sel('silhouette',{'region':'Q'})],regs,[edge])),['conditional'])
        self.assertEqual(receipts(report([sel('silhouette',{'region':'S'})],regs,[dict(edge,coverage=0)])),['conditional'])

    def test_local_center_uses_own_domain_preserves_intentional_offset(self):
        regs=[reg('P','primary',box=[.1,.1,.2,.2]),reg('G',box=[.5,.1,.4,.8]),reg('C',parent='G',anchor=[.7,.5])]
        ts=[sel('centered',{'region':'C'})]
        self.assertEqual(receipts(report(ts,regs)),['bound'])
        self.assertNotIn('COMPOSITION_ANCHOR_NOTE',codes(report(ts,regs)))
        regs[-1]['anchor']=[.8,.5]
        self.assertIn('COMPOSITION_ANCHOR_NOTE',codes(report(ts,regs)))
        del regs[-2]['box']
        self.assertEqual(receipts(report(ts,regs)),['conditional']) # root main box does not provide local container

    def test_balance_uses_selected_pair_not_primary_margins(self):
        regs=[reg('P','primary',anchor=[.4,.5],weight=3),reg('B',anchor=[.8,.5],weight=1),reg('U')]
        link={'from':'P','to':'B','kind':'balances'}
        self.assertEqual(receipts(report(['asymmetric'],regs,[link])),['bound'])
        self.assertEqual(receipts(report([sel('asymmetric',{'regions':['P','B']})],regs,[link])),['bound'])
        regs[0]['box']=[.3,.4,.2,.2]
        self.assertEqual(receipts(report([sel('asymmetric',{'regions':['B','U']})],regs,[link])),['conditional'])
        self.assertEqual(receipts(report([sel('negative-space',{'region':'U'})],regs,[link])),['conditional'])

    def test_direct_deep_focus_precedes_soft_parent_without_overriding_author(self):
        regs=[reg('P','primary',focus='soft'),reg('S',parent='P'),reg('L',parent='P',focus='soft')]
        for ts in (['deep-focus'],[sel('deep-focus',{'regions':['S','L']})]):
            out=report(ts,regs)
            focus=out['options'][0]['relations']['focus_targets']
            self.assertEqual(focus['P'],{'value':'soft','source':'author'})
            self.assertEqual(focus['S']['value'],'sharp')
            self.assertEqual(focus['L'],{'value':'soft','source':'author'})
            self.assertIn('FOCUS_EXPRESSION_NOTE',codes(out))

    def test_local_macro_preserves_explicit_soft_focus_and_reports_mismatch(self):
        regs=[reg('P','primary'),reg('D',focus='soft',surface={'texture':True})]
        ts=[sel('macro-detail',{'region':'D'})]
        out=report(ts,regs)
        self.assertEqual(out['options'][0]['relations']['focus_targets']['D'],{'value':'soft','source':'author'})
        self.assertIn('FOCUS_EXPRESSION_NOTE',codes(out))
        regs[-1]['focus']='sharp'
        self.assertNotIn('FOCUS_EXPRESSION_NOTE',codes(report(ts,regs)))

    def test_explicit_local_colored_exception_does_not_rewrite_gray_author_lock(self):
        regs=[reg('P','primary',color=color('#FF0000','dominant')),reg('B',color=color('#777777'))]
        ts=['achromatic',sel('high-chroma',{'region':'P'})]
        out=report(ts,regs);self.assertEqual(out['status'],'valid')
        target=out['options'][0]['decisions']['color']['local_targets'][0]['targets']
        self.assertEqual(target['saturation'],.8);self.assertEqual(target['mode'],'color')
        self.assertEqual(report(ts,regs,constraints={'color_mode':'achromatic'})['status'],'invalid')
        self.assertEqual(report([sel('achromatic',{'region':'P'}),ts[1]],regs)['status'],'invalid')
        self.assertEqual(report(['achromatic','warm-cool'],[reg('P','primary')])['status'],'invalid')

    def test_local_accent_diagnostic_preserves_author_area(self):
        regs=[reg('P','primary',color=color('#777777','dominant',area=.1)),reg('A',color=color('#FF0000','accent',area=.8)),reg('X',color=color('#666666','dominant',area=.1))]
        out=report([sel('muted-accent',{'regions':['P','A']})],regs)
        self.assertIn('COLOR_ACCENT_WEIGHT_NOTE',codes(out))
        self.assertEqual(out['options'][0]['relations']['palette']['A']['area'],.8)
        out=report([sel('muted-accent',{'regions':['P','X']})],regs)
        self.assertNotIn('COLOR_ACCENT_WEIGHT_NOTE',codes(out))

    def test_missing_frame_relation_does_not_plan_from_incidental_parent(self):
        regs=[reg('P','primary',parent='G',shape_ratio=.8),reg('G',box=[.2,.2,.6,.6])]
        missing=report(['frame-within'],regs)
        self.assertEqual(receipts(missing),['conditional'])
        self.assertIsNone(missing['options'][0]['relations']['geometry']['primary_box'])
        edge={'from':'G','to':'P','kind':'frames'}
        self.assertIsNotNone(report(['frame-within'],regs,[edge])['options'][0]['relations']['geometry']['primary_box'])
        self.assertIsNone(report(['frame-within'],regs,[dict(edge,coverage=0)])['options'][0]['relations']['geometry']['primary_box'])

    def test_guide_and_explicit_linework_are_supported_intents(self):
        out=report(['diagonal'],[reg('P','primary',anchor=[.5,.5])])
        self.assertEqual(receipts(out),['bound'])
        out=report(['linework'],[reg('P','primary',finish={'line_weight':.8}),reg('B',finish={'line_weight':.2})])
        self.assertEqual(receipts(out),['bound'])
        self.assertEqual(receipts(report(['linework'],[reg('P','primary')])),['conditional'])
        # Local group relation cannot span fewer than the needed color carriers.
        out=report([sel('triadic',{'regions':['P']})],[reg('P','primary')])
        self.assertEqual(receipts(out),['conditional'])

    def test_frame_link_can_use_explicit_height_without_inventing_parent_frame(self):
        regs=[reg('P','primary',shape_ratio=.8),reg('F',box=[.1,.1,.8,.8])]
        out=report(['frame-within'],regs,[{'from':'F','to':'P','kind':'frames'}],constraints={'visible_height':.2})
        self.assertEqual(receipts(out),['bound'])
        geometry=out['options'][0]['relations']['geometry']
        self.assertEqual(geometry['primary_box'][3],.2)

    def test_known_scoped_balance_does_not_require_duplicate_link(self):
        regs=[reg('P','primary',anchor=[.4,.5],weight=3),reg('B',anchor=[.8,.5],weight=1)]
        out=report([sel('asymmetric',{'regions':['P','B']})],regs)
        self.assertEqual(receipts(out),['bound'])
        del regs[1]['weight']
        self.assertEqual(receipts(report([sel('asymmetric',{'regions':['P','B']})],regs)),['conditional'])

    def test_zero_area_cannot_supply_missing_scoped_color_carrier(self):
        regs=[reg('P','primary'),reg('B',color={'area':0})]
        out=report([sel('complementary',{'regions':['P','B']})],regs)
        self.assertEqual(receipts(out),['conditional'])

    def test_closed_path_does_not_select_mirrored_composition_side(self):
        path=[[.32,.5],[.2,.3],[.1,.6],[.15,.4],[.32,.5]]
        regs=[reg('P','primary',shape_ratio=.18),reg('S',anchor=[.32,.5])]
        link={'from':'S','to':'P','kind':'leads-to','technique':'s-curve','points':path}
        out=report(['thirds','s-curve'],regs,[link],aspect_ratio='1:1',framing='medium')
        comp=out['options'][0]['decisions']['composition']
        self.assertAlmostEqual(comp['anchor'][0],2/3)
        self.assertNotIn('anchor_basis',comp)

    def test_local_gray_supports_two_other_chromatic_regions(self):
        regs=[reg('P','primary',color=color('#666666','dominant')),reg('B',color=color('#FF0000')),reg('C',color=color('#00FFFF'))]
        # The gray region is a neutral member; it doesn't eliminate the
        # distinct color carriers needed by the group relationship.
        ts=[sel('achromatic',{'region':'P'}),sel('complementary',{'regions':['P','B','C']})]
        self.assertEqual(report(ts,regs)['status'],'valid')

    def test_global_hue_goal_does_not_require_unknown_palette_but_uses_known_targets(self):
        regs=[reg('P','primary',color=color('#FF0000','dominant')),reg('B',color=color('#FF0000'))]
        self.assertEqual(receipts(report(['complementary'],regs)),['conditional'])
        del regs[1]['color']
        self.assertEqual(receipts(report(['complementary'],regs)),['bound'])
        self.assertEqual(report(['warm-cool'],regs,constraints={'color_mode':'achromatic'})['status'],'invalid')

    def test_gray_relationship_without_mode_is_still_a_final_color_lock(self):
        regs=[reg('P','primary',color=color('#FF0000','dominant'))]
        self.assertEqual(report([],regs,constraints={'color_relationship':'achromatic'})['status'],'invalid')

    def test_frame_preference_exactly_fits_locked_height(self):
        regs=[reg('P','primary',shape_ratio=1),reg('F',box=[.3,.3,.4,.4])]
        links=[{'from':'F','to':'P','kind':'frames'}]
        out=report(['frame-within'],regs,links,aspect_ratio='1:1',constraints={'visible_height':.4})
        self.assertEqual(receipts(out),['bound'])
        geometry=out['options'][0]['relations']['geometry']
        self.assertEqual(geometry['primary_box'][3],.4)
        for actual,expected in zip(geometry['primary_box'],[.3,.3,.4,.4]):
            self.assertAlmostEqual(actual,expected)
        # A truly oversized lock remains intact, and the optional frame
        # cannot invent a crop, resize, or placement that would alter it.
        out=report(['frame-within'],regs,links,aspect_ratio='1:1',constraints={'visible_height':.4001})
        self.assertEqual(receipts(out),['conditional'])
        geometry=out['options'][0]['relations']['geometry']
        self.assertIsNone(geometry['primary_box'])
        self.assertEqual(geometry['visible_height'],.4001)

    def test_gray_and_zero_area_are_not_independent_color_carriers(self):
        regs=[reg('P','primary'),reg('A',color={'area':0}),reg('B')]
        techniques=[sel('achromatic',{'region':'P'}),sel('complementary',{'regions':['P','A','B']})]
        conflict=report(techniques,regs)
        self.assertEqual(conflict['status'],'invalid')
        self.assertIn('ACHROMATIC_COLOR_CONFLICT',codes(conflict))
        # Neutral P need not have a hex target. The actual colored pair can
        # independently support the relation when it has sufficient area.
        regs[1]['color']=color('#FF0000',area=.2)
        regs[2]['color']=color('#00FFFF',area=.2)
        self.assertEqual(receipts(report(techniques,regs)),['bound','bound'])
        regs[2]['color']=color('#FF0000',area=.2)
        self.assertEqual(receipts(report(techniques,regs)),['bound','conditional'])
        # The final rendered color itself can declare a neutral member,
        # even without selecting the achromatic technique.
        regs=[reg('P','primary',color=color('#777777')),reg('A',color=color('#00FFFF',area=0)),reg('B')]
        self.assertEqual(receipts(report(techniques[1:],regs)),['conditional'])
        # An unknown local final color remains a possible carrier, not a
        # confirmed same-tone relationship. Two actual grays do support it.
        local=[sel('tone-on-tone',{'regions':['P','B']})]
        self.assertEqual(receipts(report(local,regs)),['conditional'])
        regs[2]['color']=color('#999999')
        self.assertEqual(receipts(report(local,regs)),['bound'])

    def test_dual_focus_requires_connected_distinct_authored_anchors(self):
        regs=[reg('P','primary',anchor=[.2,.2]),reg('A',anchor=[.2,.2]),reg('B',anchor=[.9,.9])]
        edge={'from':'P','to':'A','kind':'leads-to'}
        self.assertEqual(receipts(report(['dual-focus'],regs,[edge])),['conditional'])
        # An explicit nondegenerate route cannot make two identical anchors
        # into a second focus; unrelated B does not count.
        edge['points']=[[.2,.2],[.5,.5]]
        self.assertEqual(receipts(report(['dual-focus'],regs,[edge])),['conditional'])
        del edge['points']
        regs[1]['anchor']=[.6,.6]
        self.assertEqual(receipts(report(['dual-focus'],regs,[edge])),['bound'])
        self.assertEqual(receipts(report(['dual-focus'],regs,[dict(edge,coverage=0)])),['conditional'])
        # Genuine two-focus return path is still a nonzero route.
        edge['shape']='loop';edge['points']=[[.2,.2],[.6,.6],[.2,.2]]
        self.assertEqual(receipts(report(['dual-focus'],regs,[edge])),['bound'])
        edge['points']=[[.2,.2],[.2,.2]]
        self.assertEqual(receipts(report(['dual-focus'],regs,[edge])),['conditional'])
