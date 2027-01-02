"""Potential foreground warnings use actual rectangle intersections."""
import random
import unittest
from unittest.mock import patch

from ds.decision_engine import design
from ds import visual_relations


def warning_count(r):
    return sum(i['code']=='POTENTIAL_FOREGROUND_OCCLUSION'
               for i in r['options'][0]['validation']['issues'])


class ProtectedCandidates(unittest.TestCase):
    def test_disjoint_protected_regions_do_not_compare_every_rectangle(self):
        regions=[{'id':str(i),'role':'primary' if i==0 else 'support',
                  'layer':'near' if i%2 else 'far','protected':True,
                  'box':[i/160,.2,.4/160,.3]} for i in range(160)]
        with patch.object(visual_relations,'_overlaps',wraps=visual_relations._overlaps) as overlaps:
            r=design({'relations':{'regions':regions}})
        self.assertEqual(r['status'],'valid')
        self.assertEqual(warning_count(r),0)
        self.assertLess(overlaps.call_count,len(regions))

    def test_exact_warnings_match_pairwise_foreground_oracle(self):
        rng=random.Random(27)
        ranks={'near':0,'mid':1,'far':2}
        for _ in range(12):
            regions=[]
            for i in range(30):
                r={'id':str(i),'role':'primary' if i==0 else 'support',
                   'box':[rng.randrange(8)/10,rng.randrange(8)/10,.15,.15],
                   'protected':bool(rng.randrange(2))}
                if rng.randrange(4):r['layer']=rng.choice(tuple(ranks))
                if rng.randrange(2):r['space']={'distance_m':1+2*ranks[r['layer']] if 'layer' in r else rng.randrange(1,6)}
                regions.append(r)
            expected=0
            for b in regions:
                if not b['protected']:continue
                for a in regions:
                    if a is b:continue
                    od=a.get('space',{}).get('distance_m');d=b.get('space',{}).get('distance_m')
                    nearer=(od<d if od is not None and d is not None else
                            a.get('layer') in ranks and b.get('layer') in ranks
                            and ranks[a['layer']]<ranks[b['layer']])
                    a_box,b_box=a['box'],b['box']
                    intersection=all(min(a_box[i]+a_box[i+2],b_box[i]+b_box[i+2])>
                                     max(a_box[i],b_box[i]) for i in (0,1))
                    expected+=bool(nearer and intersection)
            result=design({'relations':{'regions':regions}})
            self.assertNotEqual(result['status'],'invalid',result)
            self.assertEqual(warning_count(result),expected)
