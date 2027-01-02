"""Independent color roles: data support, parameter intent and gray constraints."""
import json
import unittest
from ds.decision_engine import design, validate_report


def reg(rid,hex=None,**kwargs):
    r={'id':rid,'role':'primary' if rid=='P' else 'support',**kwargs}
    if hex is not None:r['color']={**r.get('color',{}),'hex':hex}
    return r


def local(identity,*ids):return {'id':identity,'scope':{'regions':list(ids)}}
def at(identity,rid):return {'id':identity,'scope':{'region':rid}}


def brief(techniques,regions,**kw):
    return {'techniques':techniques,'relations':{'regions':regions},**kw}


def plan(b,expected):
    out=design(b);assert out['status']==expected,out
    if expected=='invalid':return out
    p=out['options'][0];assert p['author_brief']==b
    assert validate_report(json.loads(json.dumps(out)))['status']==expected
    return p


def color(p,identity):return next(x for x in p['relations']['color_evidence'] if x['id']==identity)


class ColorQualityE(unittest.TestCase):
    def test_distinguishes_hue_neighborhood_from_predominantly_tonal_variation(self):
        rs=[reg('P','#FF0000'),reg('A','#BBFF00')]
        p=plan(brief([local('tone-on-tone','P','A')],rs),'conditional')
        q=color(p,'tone-on-tone');self.assertGreater(q['hue_variation_squared'],q['tonal_variation_squared'])
        p=plan(brief([local('analogous','P','A')],rs),'valid')
        self.assertEqual(color(p,'analogous')['adjacent_hue_chain_deg'],[0.,76.])
        rs[1]['color']['hex']='#880000'
        p=plan(brief([local('tone-on-tone','P','A')],rs),'valid')
        q=color(p,'tone-on-tone');self.assertGreater(q['tonal_variation_squared'],q['hue_variation_squared'])
        plan(brief([local('analogous','P','A')],rs),'conditional')

    def test_analogous_ordered_arc_crosses_zero_without_false_span(self):
        rs=[reg('P','#FF0022'),reg('A','#FF0000'),reg('B','#FF2200')]
        p=plan(brief([local('analogous','P','A','B')],rs),'valid')
        q=color(p,'analogous');self.assertEqual(q['adjacent_hue_chain_deg'],[352.,0.,8.]);self.assertEqual(q['adjacent_hue_gaps_deg'],[8.,8.])
        rs.append(reg('C'))
        p=plan(brief(['analogous'],rs),'valid');self.assertEqual(color(p,'analogous')['geometry_status'],'intent_only')
        self.assertEqual(color(p,'analogous')['known_geometry_status'],'supported')
        plan(brief([local('analogous','P','A','B','C')],rs),'conditional')

    def test_actual_gray_tonal_hierarchy_compatible_with_soft_and_hard_gray(self):
        rs=[reg('P','#555555'),reg('A','#AAAAAA')]
        for lock in ({},{'color_mode':'achromatic'},{'color_relationship':'achromatic'},{'saturation':0}):
            with self.subTest(lock=lock):
                p=plan(brief(['achromatic','tone-on-tone'],rs,constraints=lock),'valid')
                self.assertTrue(color(p,'tone-on-tone')['confirmed'])
                self.assertGreater(color(p,'tone-on-tone')['tonal_variation_squared'],0)
                self.assertEqual(color(p,'tone-on-tone')['hue_variation_squared'],0)
        p=plan(brief([at('achromatic','P'),at('achromatic','A'),local('tone-on-tone','P','A')],rs),'valid')
        self.assertTrue(color(p,'tone-on-tone')['confirmed'])
        plan(brief([local('tone-on-tone','P','A')],rs,constraints={'saturation':0}),'valid')

    def test_gray_tonal_intent_does_not_unlock_chromatic_author_targets(self):
        rs=[reg('P','#555555'),reg('A','#AAAAAA'),reg('B')]
        plan(brief([local('tone-on-tone','P','A','B')],rs,constraints={'saturation':0}),'conditional')
        rs[1]['color']['hex']='#FF0000'
        plan(brief([local('tone-on-tone','P','A')],rs,constraints={'saturation':0}),'invalid')
        # Explicit local chromatic tonal variation is allowed under a *soft*
        # gray frame design and must not recolor the unrelated gray region.
        rs[0]['color']['hex']='#888888';rs[2]['color']={'hex':'#AA0000'}
        p=plan(brief(['achromatic',local('tone-on-tone','A','B')],rs),'valid')
        self.assertEqual(p['decisions']['color']['mode'],'achromatic')
        self.assertEqual(p['decisions']['color']['local_targets'][0]['targets']['mode'],'color')
        self.assertEqual(p['relations']['palette']['P']['hex'],'#888888')

    def test_warm_cool_reference_is_stable_under_8bit_quantization(self):
        rs=[reg('P','#01FF00'),reg('A','#00FF01')]
        p=plan(brief([local('warm-cool','P','A')],rs),'conditional')
        q=color(p,'warm-cool');self.assertEqual(q['warm_regions'],[]);self.assertEqual(q['cool_regions'],[])
        self.assertEqual(q['transitional_regions'],['A','P'])
        rs[0]['color']['hex']='#80FF00';rs[1]['color']['hex']='#00FF80'
        p=plan(brief([local('warm-cool','P','A')],rs),'valid')
        q=color(p,'warm-cool');self.assertEqual(q['warm_regions'],['P']);self.assertEqual(q['cool_regions'],['A'])
        self.assertGreater(q['reference_strength_span'],0)
        plan(brief([local('complementary','P','A')],rs),'conditional')

    def test_value_bands_need_robust_ordered_levels_and_spatial_support(self):
        rs=[reg('P','#808080'),reg('A','#818181')]
        plan(brief(['value-bands'],rs),'conditional')
        rs[0]['color']={'hex':'#808080','area':.5};rs[1]['color']={'hex':'#818181','area':.5}
        p=plan(brief(['value-bands'],rs),'conditional')
        self.assertEqual(len(color(p,'value-bands')['groups'][0]['bands']),1)
        rs[0]['color']['hex']='#444444';rs[1]['color']['hex']='#CCCCCC'
        p=plan(brief(['value-bands'],rs),'valid');q=color(p,'value-bands')['groups'][0]
        self.assertEqual([b['regions'] for b in q['bands']],[['P'],['A']])
        self.assertEqual([b['authored_area'] for b in q['bands']],[.5,.5])
        del rs[0]['color']['area'];del rs[1]['color']['area'];plan(brief(['value-bands'],rs),'conditional')
        rs[0]['box']=[0,0,.5,1];rs[1]['box']=[.5,0,.5,1]
        p=plan(brief(['value-bands'],rs),'valid');q=color(p,'value-bands')['groups'][0]
        self.assertTrue(all(b['authored_area'] is None for b in q['bands']))

    def test_neighboring_quantized_gray_levels_share_exact_boundaries(self):
        from ds.color_math import luminance_interval
        for value in range(255):
            first='#'+f'{value:02X}'*3;second='#'+f'{value+1:02X}'*3
            self.assertEqual(luminance_interval(first)[1],luminance_interval(second)[0])
        # Actual band evidence must not split a quantized adjacent pair due
        # to floating addition and subtraction of half code units.
        rs=[reg('P','#202020',color={'area':.5}),reg('A','#212121',color={'area':.5})]
        plan(brief(['value-bands'],rs),'conditional')

    def test_value_bands_local_scope_and_zero_area_do_not_borrow_sibling_values(self):
        rs=[reg('P'),reg('G'),reg('A','#333333',parent='P',color={'area':.5}),reg('B','#AAAAAA',parent='P',color={'area':.5}),reg('X','#BBBBBB',parent='G',color={'area':1})]
        p=plan(brief([local('value-bands','A','B')],rs),'valid')
        self.assertEqual(color(p,'value-bands')['groups'][0]['parent'],'P')
        plan(brief([local('value-bands','A','X')],rs),'conditional')
        rs[3]['color']['area']=0;plan(brief([local('value-bands','A','B')],rs),'conditional')

    def test_parameter_preferences_report_actual_opposed_color_without_editing_author(self):
        for identity,target,rs in [('high-chroma',.8,[reg('P','#777777'),reg('A','#999999')]),
                                   ('neutral',.22,[reg('P','#FF0000'),reg('A','#00FFFF')])]:
            with self.subTest(identity=identity):
                p=plan(brief([identity],rs),'conditional')
                self.assertEqual(p['decisions']['color']['saturation'],target)
                ev=color(p,identity);self.assertEqual(ev['geometry_status'],'deviation')
                self.assertEqual(ev['requested_saturation'],target)
                self.assertEqual(len(ev['opposed_regions']),2)
                p=plan(brief([identity],[]),'valid');self.assertEqual(color(p,identity)['geometry_status'],'intent_only')

    def test_parameter_local_scope_soft_gray_and_hard_author_lock(self):
        rs=[reg('P','#888888'),reg('A','#FF0000'),reg('B','#999999')]
        p=plan(brief(['achromatic',at('high-chroma','A')],rs),'valid')
        self.assertEqual(p['decisions']['color']['mode'],'achromatic')
        self.assertEqual(p['decisions']['color']['local_targets'][0]['targets'],{'saturation':.8,'mode':'color'})
        plan(brief(['achromatic',at('high-chroma','A')],rs,constraints={'saturation':0}),'invalid')
        p=plan(brief([at('high-chroma','B')],rs),'conditional');q=color(p,'high-chroma');self.assertEqual(q['opposed_regions'],['B'])
        self.assertEqual(p['decisions']['color']['local_targets'][0]['targets'],{'saturation':.8})
        p=plan(brief(['high-chroma'],rs,constraints={'saturation':.22}),'conditional')
        self.assertEqual(p['decisions']['color']['saturation'],.22)

    def test_parameter_preference_compares_actual_author_saturation_lock(self):
        for identity,requested,other,matching_color in (
                ('high-chroma',.8,.22,'#FF0000'),('neutral',.22,.8,'#888888')):
            for rs in ([],[reg('P',matching_color)]):
                with self.subTest(identity=identity,regions=rs):
                    p=plan(brief([identity],rs,constraints={'saturation':other}),'conditional')
                    q=color(p,identity)
                    self.assertEqual(p['decisions']['color']['saturation'],other)
                    self.assertEqual(q['requested_saturation'],requested)
                    self.assertEqual(q['effective_saturation'],other)
                    self.assertEqual(q['geometry_status'],'deviation')
                    plan(brief([identity],rs,constraints={'saturation':requested}),'valid')
                    plan(brief([identity],rs,constraints={'saturation':.51}),'valid')
            # The explicit local preference is not the global parameter.
            p=plan(brief([at(identity,'P')],[reg('P',matching_color)],constraints={'saturation':other}),'valid')
            self.assertEqual(p['decisions']['color']['saturation'],other)
            self.assertEqual(color(p,identity)['effective_saturation'],requested)

    def test_neutral_prefers_low_saturation_without_forcing_gray_to_be_color(self):
        gray=[reg('P','#202020'),reg('A','#E0E0E0')]
        for lock in ({'color_mode':'achromatic'},{'color_relationship':'achromatic'},{'saturation':0}):
            for technique in ('neutral',at('neutral','P')):
                with self.subTest(lock=lock,technique=technique):
                    p=plan(brief([technique],gray,constraints=lock),'valid')
                    self.assertEqual(color(p,'neutral')['effective_saturation'],0)
                    if technique=='neutral':self.assertEqual(p['decisions']['color']['saturation'],0)
                    else:self.assertEqual(p['decisions']['color']['local_targets'][0]['targets'],{'saturation':0})
        p=plan(brief(['achromatic','neutral'],gray),'valid')
        self.assertEqual(p['decisions']['color']['saturation'],0)
        p=plan(brief(['achromatic',at('neutral','P')],gray),'valid')
        self.assertEqual(p['decisions']['color']['local_targets'][0]['targets'],{'saturation':0})
        p=plan(brief([at('achromatic','P'),at('neutral','P')],gray),'valid')
        self.assertEqual(color(p,'neutral')['effective_saturation'],0)
        chromatic=[reg('P','#AA8888'),reg('A','#E0E0E0')]
        p=plan(brief(['achromatic',at('neutral','P')],chromatic),'valid')
        self.assertEqual(p['decisions']['color']['local_targets'][0]['targets'],{'saturation':.22,'mode':'color'})
        for lock in ({'color_mode':'achromatic'},{'color_relationship':'achromatic'},{'saturation':0}):
            plan(brief([at('neutral','P')],chromatic,constraints=lock),'invalid')

    def test_gray_tonal_base_and_authored_chromatic_exception_have_distinct_scope(self):
        rs=[reg('P','#202020'),reg('B','#E0E0E0'),reg('A','#FF0000'),reg('C','#00FFFF')]
        selected=['achromatic','tone-on-tone',local('complementary','A','C')]
        p=plan(brief(selected,rs),'valid')
        ev=color(p,'tone-on-tone')
        self.assertEqual(ev['known_regions'],['B','P'])
        self.assertEqual(ev['hue_variation_squared'],0)
        self.assertTrue(color(p,'complementary')['confirmed'])
        # Without a gray base, these are part of the ordinary frame palette;
        # the local relation alone cannot shelter arbitrary chromatic drift.
        plan(brief(['tone-on-tone',local('complementary','A','C')],rs),'conditional')
        plan(brief(selected,rs,constraints={'saturation':0}),'invalid')
        rs[1]['color']['hex']='#202020'
        plan(brief(selected,rs),'conditional')

    def test_value_band_spatial_support_cannot_count_duplicate_absolute_domains(self):
        c=[[0,0],[.5,0],[.5,.5],[0,.5],[0,0]]
        for coincident in (c,list(reversed(c)),[[0,0],[.25,0],[.5,0],[.5,.5],[0,.5],[0,0]]):
            with self.subTest(contour=coincident):
                rs=[reg('P','#111111',contour=c),reg('A','#EEEEEE',contour=coincident)]
                plan(brief(['value-bands'],rs),'conditional')
                rs[0]['color']['area']=.125
                plan(brief(['value-bands'],rs),'conditional')
                rs[1]['color']['area']=.125
                p=plan(brief(['value-bands'],rs),'valid')
                self.assertEqual(color(p,'value-bands')['groups'][0]['supported_band_count'],2)
        rs=[reg('P','#111111',contour=c),reg('A','#EEEEEE',contour=[[.4,.4],[.9,.4],[.9,.9],[.4,.9],[.4,.4]])]
        plan(brief(['value-bands'],rs),'valid')
        rs=[reg('P','#111111',box=[0,0,.5,.5]),reg('A','#EEEEEE',contour=c)]
        plan(brief(['value-bands'],rs),'conditional')

    def test_optical_mix_known_macro_regions_do_not_interleave_at_declared_period(self):
        def marks(boxes,coverage=1,period=.02,aspect='1:1'):
            rs=[reg(rid,c,box=box,color={'area':area},finish={'mark':{'kind':'dot','period':period,'coverage':coverage}})
                for rid,c,box,area in zip(('P','A'),('#FF0000','#0000FF'),boxes,(.5,.5))]
            # Areas are normalized in the common parent, not pixel masks.
            return {'techniques':['optical-color-mixing'],'aspect_ratio':aspect,
                    'relations':{'regions':rs,'links':[{'from':'P','to':'A','kind':'color-mix'}]}}
        for coverage in (1,.4):
            plan(marks([[0,0,.5,1],[.5,0,.5,1]],coverage),'conditional')
            plan(marks([[0,0,1,.5],[0,.5,1,.5]],coverage),'conditional')
            p=plan(marks([[0,0,1,1],[0,0,1,1]],coverage),'valid')
            self.assertTrue(color(p,'optical-color-mixing')['confirmed'])
        b=marks([[0,0,1,1],[0,0,1,1]])
        b['techniques'].append('screen-tone')
        p=plan(b,'conditional')
        self.assertEqual({r['id']:r['status'] for r in p['technique_receipts']},
                         {'optical-color-mixing':'bound','screen-tone':'conditional'})
        # Two explicitly adjacent microscale strips and a shared full-domain
        # mosaic remain valid, including 1 coverage. No viewing threshold.
        b=marks([[.4,.1,.01,.8],[.41,.1,.01,.8]])
        for r in b['relations']['regions']:r['color']['area']=.008
        plan(b,'valid')
        b['relations']['regions'][1]['box'][0]=.7
        plan(b,'conditional')
        # Link semantics supply the mix relation if the envelopes are not
        # declared; known contradictory geometry is the only new exclusion.
        b=marks([[0,0,.5,1],[.5,0,.5,1]])
        for r in b['relations']['regions']:del r['box']
        plan(b,'valid')
        b['relations']['links']=[]
        plan(b,'conditional')


if __name__=='__main__':unittest.main()
