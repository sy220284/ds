import copy
import unittest
from ds.decision_engine import design, validate


def region(identity, role='support', **kw):
    return {'id':identity,'role':role,**kw}


def report(regions, links, technique, aspect='1:1'):
    brief={'aspect_ratio':aspect,'techniques':[technique],
           'relations':{'regions':regions,'links':links}}
    out=design(brief)
    assert out['status'] in {'valid','conditional'},out
    p=out['options'][0]
    assert p['author_brief']==brief
    assert validate(p)==p['validation']
    return p


class RelationMeasurement(unittest.TestCase):
    def test_frames_partial_disjoint_and_contained_target(self):
        for frame,expected in [([.2,.2,.6,.6],1),([.4,.4,.15,.2],.5),([0,0,.2,.2],0)]:
            p=report([region('P','primary',box=[.4,.4,.3,.2]),region('F',box=frame)],
                     [{'from':'F','to':'P','kind':'frames'}],'frame-within')
            g=p['relations']['precision']['composition'][0]['geometry']
            self.assertAlmostEqual(g['target_box_coverage'],expected)
            self.assertEqual(g['target_inside_source_box'],expected==1)
            codes={x['code'] for x in p['validation']['issues']}
            self.assertEqual('FRAME_RELATION_GEOMETRY_NOTE' in codes,expected==0)
            # Bounding-box enclosure is evidence, not proof of visible frame edges.
            self.assertEqual(p['validation']['image_quality'],'not_inspected')

    def test_balance_uses_explicit_weights_and_parent_center(self):
        regs=[region('P','primary',box=[.1,.1,.8,.8]),
              region('L',parent='P',anchor=[.2,.5],weight=1),
              region('R',parent='P',anchor=[.65,.5],weight=2)]
        p=report(regs,[{'from':'L','to':'R','kind':'balances'}],'asymmetric')
        g=p['relations']['precision']['composition'][0]['geometry']
        self.assertEqual(g['balance_center'],[.5,.5])
        self.assertEqual(g['balance_offset_frame_widths'],[0,0])
        regs[2]['anchor']=[.8,.5]
        p=report(regs,[{'from':'L','to':'R','kind':'balances'}],'asymmetric')
        self.assertEqual(p['relations']['precision']['composition'][0]['geometry']['balance_offset_frame_widths'],[.1,0])

    def test_repeat_pair_and_chain_distinguish_spacing_scale_and_alignment(self):
        regs=[region('A','primary',box=[.1,.1,.1,.1]),region('B',box=[.3,.1,.1,.1]),
              region('C',box=[.7,.1,.2,.1])]
        links=[{'from':'A','to':'B','kind':'repeats'},{'from':'B','to':'C','kind':'repeats'}]
        p=report(regs,links,'rhythm',aspect='2:1')
        a,b=[x['geometry'] for x in p['relations']['precision']['composition']]
        self.assertAlmostEqual(a['anchor_distance_frame_widths'],.2)
        self.assertEqual(a['extent_ratio'],[1,1])
        self.assertEqual(a['edge_alignment_error_frame_widths'],[.2,0])
        self.assertEqual(b['extent_ratio'],[2,1])
        self.assertAlmostEqual(b['previous_gap_ratio'],2.25)
        self.assertNotIn('previous_gap_ratio',a)
        # Validation re-derives the measurement instead of trusting edited receipts.
        tampered=copy.deepcopy(p)
        tampered['relations']['precision']['composition'][1]['geometry']['previous_gap_ratio']=1
        self.assertIn('RELATION_RESULT_DRIFT',{i['code'] for i in validate(tampered)['issues']})

    def test_partial_and_ambiguous_coordinates_do_not_invent_metrics(self):
        regs=[region('P','primary'),region('R',anchor=[.7,.5],weight=1)]
        p=report(regs,[{'from':'P','to':'R','kind':'balances'}],'asymmetric')
        self.assertNotIn('geometry',p['relations']['precision']['composition'][0])
        regs=[region('P','primary',anchor=[.1,.5]),region('A',anchor=[.3,.5]),region('B',anchor=[.6,.5]),region('C',anchor=[.7,.5])]
        links=[{'from':'P','to':'A','kind':'repeats'},{'from':'A','to':'B','kind':'repeats'},{'from':'A','to':'C','kind':'repeats'}]
        p=report(regs,links,'rhythm')
        for row in p['relations']['precision']['composition']:
            self.assertNotIn('previous_gap_ratio',row['geometry'])
        links=[{'from':'P','to':'A','kind':'repeats'},{'from':'A','to':'B','kind':'repeats'},{'from':'B','to':'P','kind':'repeats'}]
        p=report(regs,links,'rhythm')
        for row in p['relations']['precision']['composition']:
            self.assertNotIn('previous_gap_ratio',row['geometry'])


    def test_known_frame_range_matrix_and_unknown_geometry(self):
        import random
        rng=random.Random(20270102)
        for _ in range(60):
            x,y=rng.uniform(.12,.35),rng.uniform(.12,.35)
            w,h=rng.uniform(.08,.18),rng.uniform(.08,.18)
            regs=[region('P','primary',box=[x,y,w,h]),
                  region('F',box=[x+w*.25,y,w,h])]
            link=[{'from':'F','to':'P','kind':'frames'}]
            p=report(regs,link,'frame-within')
            self.assertAlmostEqual(p['relations']['precision']['composition'][0]['geometry']['target_box_coverage'],.75)
            regs[1]['box']=[x-w*.1,y-h*.1,w*1.2,h*1.2]
            p=report(regs,link,'frame-within')
            self.assertTrue(p['relations']['precision']['composition'][0]['geometry']['target_inside_source_box'])
            del regs[1]['box']
            p=report(regs,link,'frame-within')
            self.assertNotIn('geometry',p['relations']['precision']['composition'][0])

    def test_repeat_distance_respects_canvas_aspect_and_disjoint_parent_balance(self):
        regs=[region('P','primary',box=[.1,.1,.1,.1]),
              region('Q',box=[.1,.5,.1,.1])]
        p=report(regs,[{'from':'P','to':'Q','kind':'repeats'}],'rhythm',aspect='2:1')
        self.assertAlmostEqual(p['relations']['precision']['composition'][0]['geometry']['anchor_distance_frame_widths'],.2)
        regs=[region('P','primary',box=[.1,.1,.2,.2],weight=1),
              region('Q',parent='P',anchor=[.2,.2],weight=1)]
        p=report(regs,[{'from':'P','to':'Q','kind':'balances'}],'asymmetric')
        self.assertNotIn('geometry',p['relations']['precision']['composition'][0])
