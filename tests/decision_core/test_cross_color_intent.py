"""Scoped color expression may override a selected gray base, never author locks."""
import unittest
from ds.decision_engine import design, validate_report


def region(rid,hex,**color):return {'id':rid,'role':'primary' if rid=='P' else 'support','color':{'hex':hex,**color}}
def select(identity,scope):return {'id':identity,'scope':scope}
def brief(techniques,regions,links=(),constraints=None):
    out={'techniques':techniques,'relations':{'regions':regions,'links':list(links)}}
    if constraints is not None:out['constraints']=constraints
    return out


def assert_report(b,expected):
    out=design(b);assert out['status']==expected,out
    if not out['options']:return out
    p=out['options'][0];assert p['author_brief']==b
    assert validate_report(out)['status']==expected
    return p


def accent_case():
    return brief(['achromatic',select('muted-accent',{'regions':['B','A']})],
                 [region('P','#888888',role='dominant',area=.5),region('B','#777777',role='support',area=.4),region('A','#FF0000',role='accent',area=.1)])


def overlap_case():
    return brief(['achromatic',select('complementary',{'regions':['A','B']}),select('color-transparency',{'link':0})],
                 [region('P','#888888'),region('A','#FF0000'),region('B','#00FFFF'),region('C','#E18989')],
                 [{'kind':'color-overlap','from':'A','to':'B','color_overlap':'C'}])


class CrossColorIntent(unittest.TestCase):
    def test_local_chromatic_accent_overrides_soft_gray_base_only(self):
        p=assert_report(accent_case(),'valid')
        self.assertEqual(p['decisions']['color']['mode'],'achromatic')
        self.assertEqual(p['relations']['palette']['A']['hex'],'#FF0000')
        self.assertEqual({r['id']:r['status'] for r in p['technique_receipts']},{'achromatic':'bound','muted-accent':'bound'})
        local=next(x for x in p['decisions']['color']['local_targets'] if x['role']=='accent_distribution')
        self.assertEqual(local['targets']['mode'],'color')

    def test_pictorial_overlap_explicit_link_includes_its_third_region(self):
        b=overlap_case();p=assert_report(b,'valid')
        self.assertEqual(p['decisions']['color']['mode'],'achromatic')
        self.assertEqual(p['relations']['palette']['C']['hex'],'#E18989')
        self.assertTrue(all(r['status']=='bound' for r in p['technique_receipts']))
        # The exact same local colored result can be declared by a full region group.
        b['techniques'][2]['scope']={'regions':['A','B','C']};assert_report(b,'valid')

    def test_author_gray_locks_remain_global_and_strict(self):
        for maker in (accent_case,overlap_case):
            for lock in ({'color_mode':'achromatic'},{'color_relationship':'achromatic'},{'saturation':0}):
                with self.subTest(maker=maker.__name__,lock=lock):
                    b=maker();b['constraints']=lock;assert_report(b,'invalid')
        b=overlap_case();b['techniques']=['achromatic',select('color-transparency',{'link':0})]
        for r,h in zip(b['relations']['regions'],['#888888','#000000','#FFFFFF','#BCBCBC']):r['color']['hex']=h
        b['constraints']={'saturation':0};assert_report(b,'valid')

    def test_scoped_color_intent_does_not_permit_other_colored_regions(self):
        b=overlap_case();b['relations']['regions'].append(region('X','#00FF00'));assert_report(b,'invalid')
        b=overlap_case();b['techniques'][2]['scope']={'regions':['A','B']};assert_report(b,'invalid')
        # The same selected link under a different role does not address the
        # explicit intersection sample as that role's local color target.
        b=overlap_case();b['techniques'][2]=select('equiluminant',{'link':0});assert_report(b,'invalid')
        b=overlap_case();b['techniques'].append(select('achromatic',{'region':'C'}));assert_report(b,'invalid')
        b=accent_case();b['techniques']=['achromatic'];assert_report(b,'invalid')

    def test_other_color_roles_may_be_colored_or_gray_according_to_author_facts(self):
        b=brief(['achromatic',select('color-gradation',{'link':0})],
                [region('P','#888888'),dict(region('A','#FF0000'),anchor=[.2,.5]),dict(region('B','#0000FF'),anchor=[.8,.5])],
                [{'kind':'color-gradient','from':'A','to':'B'}])
        p=assert_report(b,'valid');self.assertEqual(p['decisions']['color']['local_targets'][0]['targets']['mode'],'color')
        b['relations']['regions'][1]['color']['area']=0
        b['relations']['regions'][2]['color']['hex']='#555555'
        p=assert_report(b,'conditional');self.assertNotIn('mode',p['decisions']['color']['local_targets'][0]['targets'])


if __name__=='__main__':unittest.main()
