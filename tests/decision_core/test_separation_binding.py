import unittest
from copy import deepcopy

from ds.decision_engine import design, validate_report


def region(rid,role,hex_color=None,focus=None):
    row={'id':rid,'role':role}
    if hex_color:row['color']={'hex':hex_color,'role':'dominant' if role=='primary' else 'support'}
    if focus:row['focus']=focus
    return row


def separate(a='P',b='B'):
    return {'from':a,'to':b,'kind':'separates'}


def rim(rid,coverage=1):
    return {'id':'L','role':'rim','azimuth_deg':180,'elevation_deg':0,'strength':1,
            'effects':[{'region':rid,'kind':'rim','coverage':coverage}]}


def run_case(identity,regions,links,scope='frame',lights=()):
    brief={'techniques':[{'id':identity,'scope':scope}],
           'relations':{'regions':regions,'links':links,'lights':list(lights)}}
    report=design(brief)
    assert report['options'],report
    plan=report['options'][0]
    assert plan['author_brief']==brief
    return report,plan['technique_receipts'][0]['status']


class LocalSeparation(unittest.TestCase):
    def test_silhouette_respects_region_and_link_orientation_without_a_lamp(self):
        regs=[region('P','primary','#eeeeee'),region('S','support','#222222')]
        for link in (separate('P','S'),separate('S','P')):
            _,local=run_case('silhouette',regs,[link],{'region':'S'})
            self.assertEqual(local,'bound')
            _,whole=run_case('silhouette',regs,[link],lights=[rim('S')])
            self.assertEqual(whole,'conditional')  # Global subject is P, not S.

    def test_unrelated_lit_region_cannot_certify_silhouette(self):
        regs=[region('P','primary','#111111'),region('B','quiet','#eeeeee'),region('Q','support')]
        _,status=run_case('silhouette',regs,[separate('B','Q')],lights=[rim('Q')])
        self.assertEqual(status,'conditional')

    def test_region_contrast_uses_own_neighbour_not_other_regions(self):
        regs=[region('P','primary','#000000'),region('B','quiet','#ffffff'),region('S','support','#777777')]
        _,status=run_case('contrast-focus',regs,[separate('B','P')],{'region':'P'})
        self.assertEqual(status,'bound')
        _,status=run_case('contrast-focus',regs,[separate('B','S')])
        self.assertEqual(status,'conditional')

    def test_a_named_edge_is_not_itself_visible_evidence(self):
        regs=[region('P','primary','#aabbcc','sharp'),region('B','quiet','#AABBCC','sharp')]
        self.assertEqual(run_case('figure-ground',regs,[separate()])[1],'conditional')
        regs[1]['focus']='soft'
        self.assertEqual(run_case('figure-ground',regs,[separate()])[1],'bound')

    def test_only_rim_targeted_to_one_of_the_two_regions_counts(self):
        regs=[region('P','primary'),region('B','quiet'),region('Q','support')]
        for rid,coverage,status in [('P',1,'bound'),('P',0,'conditional'),('Q',1,'conditional')]:
            with self.subTest(rid=rid,coverage=coverage):
                self.assertEqual(run_case('figure-ground',regs,[separate()],lights=[rim(rid,coverage)])[1],status)
        light=rim('P')
        light['effects'].append({'region':'B','kind':'rim','coverage':1})
        self.assertEqual(run_case('figure-ground',regs,[separate()],lights=[light])[1],'conditional')

    def test_signed_tonal_design_replays_and_does_not_conflate_color_with_value(self):
        regs=[region('P','primary','#000000'),region('B','quiet','#ffffff')]
        report,status=run_case('figure-ground',regs,[separate()])
        self.assertEqual(status,'bound')
        cue=report['options'][0]['relations']['links'][0].get('separation_cues',{})
        self.assertEqual(cue.get('from_minus_to_target_luminance'),-1)
        self.assertEqual(validate_report(report)['status'],'valid')
        damaged=deepcopy(report)
        damaged['options'][0]['relations']['links'][0]['separation_cues']['from_minus_to_target_luminance']=1
        self.assertEqual(validate_report(damaged)['status'],'invalid')
        # Two sRGB targets with equal relative luminance at the protocol's
        # native 5-decimal precision; different hues must remain legitimate.
        regs=[region('P','primary','#006341'),region('B','quiet','#7a00dc')]
        color,status=run_case('figure-ground',regs,[separate()])
        self.assertEqual(status,'bound')
        cues=color['options'][0]['relations']['links'][0].get('separation_cues',{})
        self.assertEqual(cues.get('from_minus_to_target_luminance'),0)
        self.assertIn('chromatic',cues.get('channels',[]))

    def test_declared_local_contrast_belongs_to_the_stronger_side(self):
        regs=[region('F','primary'),region('S','quiet')]
        for r,c in zip(regs,[.2,.8]):r['finish']={'local_contrast':c}
        edge=separate('F','S')
        self.assertEqual(run_case('contrast-focus',regs,[edge],{'region':'S'})[1],'bound')
        self.assertEqual(run_case('contrast-focus',regs,[edge],{'region':'F'})[1],'conditional')

    def test_global_figure_ground_can_use_nonprimary_edge_if_coverage_is_nonzero(self):
        regs=[region('P','primary','#111111'),region('B','quiet','#eeeeee'),region('Q','support','#222222')]
        edge=separate('B','Q')
        self.assertEqual(run_case('figure-ground',regs,[edge])[1],'bound')
        self.assertEqual(run_case('figure-ground',regs,[edge],{'link':0})[1],'bound')
        self.assertEqual(run_case('figure-ground',regs,[dict(edge,coverage=0)],{'link':0})[1],'conditional')

    def test_shared_edge_contrast_does_not_override_directional_local_contrast(self):
        regs=[region('P','primary','#777777'),region('B','quiet','#777778')]
        for row,level in zip(regs,[.1,.9]):row['finish']={'local_contrast':level}
        for edge in (separate(),separate('B','P')):
            self.assertEqual(run_case('contrast-focus',regs,[edge],{'region':'P'})[1],'conditional')
            self.assertEqual(run_case('contrast-focus',regs,[edge],'frame')[1],'conditional')
            self.assertEqual(run_case('contrast-focus',regs,[edge],{'region':'B'})[1],'bound')
            self.assertEqual(run_case('contrast-focus',regs,[edge],{'region':'P'},[rim('P')])[1],'bound')

    def test_identical_rim_targets_split_over_different_source_ids_are_not_contrast(self):
        regs=[region('P','primary','#777777'),region('B','quiet','#777777')]
        two_lights=[rim('P'),dict(rim('B'),id='duplicate-settings')]
        for identity in ('figure-ground','contrast-focus'):
            result,status=run_case(identity,regs,[separate()],lights=two_lights)
            self.assertEqual(status,'conditional')
            self.assertEqual(result['options'][0]['relations']['links'][0]['separation_cues']['differential_rim_sources'],{})

    def test_zero_color_area_preserves_targets_but_only_noncolor_cues_can_witness(self):
        for index in (0,1):
            regs=[region('P','primary','#000000'),region('B','quiet','#ffffff')]
            regs[index]['color']['area']=0
            for technique in ('figure-ground','silhouette','contrast-focus'):
                with self.subTest(index=index,technique=technique):
                    report,status=run_case(technique,regs,[separate()])
                    self.assertEqual(status,'conditional')
                    link=report['options'][0]['relations']['links'][0]
                    self.assertEqual(link['target_luminance_difference'],1)
                    self.assertEqual(link['separation_cues']['from_minus_to_target_luminance'],-1)
                    self.assertNotIn('value',link['separation_cues']['channels'])
            self.assertEqual(run_case('figure-ground',regs,[separate()],lights=[rim('P')])[1],'bound')
            self.assertEqual(run_case('contrast-focus',regs,[separate()],lights=[rim('P')])[1],'bound')
            regs[0]['focus']='sharp';regs[1]['focus']='soft'
            self.assertEqual(run_case('figure-ground',regs,[separate()])[1],'bound')
