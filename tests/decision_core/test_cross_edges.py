"""One effective channel target shared by texture and image-plane evidence."""
from copy import deepcopy
import unittest
from ds.decision_engine import design, validate_report


def region(rid='P',**facts):
    return {'id':rid,'role':'primary' if rid=='P' else 'support',**facts}


REGISTER={'r':[0,0],'g':[0,0]}
DISPLACE={'r':[.03,0],'g':[0,0]}


class CrossEdges(unittest.TestCase):
    def state(self,identity,regions,scope='frame',tone=None,expected='bound'):
        b={'techniques':[{'id':identity,'scope':scope}],
           'relations':{'regions':deepcopy(regions),'tone':{'channel_offsets':deepcopy(tone)} if tone is not None else {}}}
        out=design(b)
        self.assertIn(out['status'],('valid','conditional'),out)
        p=out['options'][0]
        self.assertEqual(p['author_brief'],b)
        self.assertEqual(validate_report(out)['status'],out['status'])
        self.assertEqual(p['technique_receipts'][0]['status'],expected,p['technique_receipts'])
        return p

    def check_pair(self,rs,scope,tone,clean,displaced):
        self.state('clean-edges',rs,scope,tone,clean)
        self.state('channel-displacement',rs,scope,tone,displaced)

    def test_local_registered_map_overrides_global_displacement(self):
        rs=[region(box=[.1,.1,.4,.5],focus_detail={'edge_transition':.2},finish={'channel_offsets':REGISTER})]
        self.check_pair(rs,{'region':'P'},DISPLACE,'bound','conditional')
        rs[0]['finish']['channel_offsets']=DISPLACE
        self.check_pair(rs,{'region':'P'},REGISTER,'conditional','bound')

    def test_global_map_inherits_only_known_local_geometry(self):
        rs=[region(box=[.1,.1,.4,.5],focus_detail={'edge_transition':.2})]
        self.check_pair(rs,{'region':'P'},DISPLACE,'conditional','bound')
        self.check_pair(rs,{'region':'P'},REGISTER,'bound','conditional')
        del rs[0]['box']
        self.state('channel-displacement',rs,{'region':'P'},DISPLACE,'conditional')

    def test_global_map_not_used_when_explicit_full_frame_local_override_exists(self):
        rs=[region(box=[0,0,1,1],focus_detail={'edge_transition':.2},finish={'channel_offsets':REGISTER})]
        self.check_pair(rs,'frame',DISPLACE,'bound','conditional')
        self.state('channel-displacement',[],tone=DISPLACE,expected='bound')
        rs[0]['box']=[0,0,.5,1]
        # An uncovered frame part can retain the author global map while
        # the known key edge remains registered by the local map.
        self.check_pair(rs,'frame',DISPLACE,'bound','bound')

    def test_local_complete_map_does_not_merge_missing_channel(self):
        rs=[region(box=[.1,.1,.4,.5],focus_detail={'edge_transition':.2},finish={'channel_offsets':REGISTER})]
        tone={'r':[.03,0],'g':[0,0],'b':[.08,0]}
        self.check_pair(rs,{'region':'P'},tone,'bound','conditional')

    def test_registered_but_entirely_off_frame_is_not_visible_clean_edge(self):
        rs=[region(box=[.1,.1,.4,.5],focus_detail={'edge_transition':.2},
                   finish={'channel_offsets':{'r':[3,0],'g':[3,0]},'line_weight':0})]
        self.check_pair(rs,{'region':'P'},REGISTER,'conditional','conditional')
        rs[0]['finish']['channel_offsets']={'r':[.1,0],'g':[.1,0]}
        self.check_pair(rs,{'region':'P'},REGISTER,'bound','conditional')

    def test_scope_known_contour_geometry_without_box(self):
        rs=[region(contour=[[.2,.2],[.4,.2],[.4,.4],[.2,.4],[.2,.2]],focus_detail={'edge_transition':.2})]
        self.check_pair(rs,{'region':'P'},DISPLACE,'conditional','bound')
        tone={'r':[.9,0],'g':[0,0]}
        self.check_pair(rs,{'region':'P'},tone,'conditional','conditional')

    def test_covered_frame_uses_union_not_sum_of_overlapping_boxes(self):
        rs=[region(box=[0,0,.5,1],focus_detail={'edge_transition':.2},finish={'channel_offsets':REGISTER}),
            region('A',box=[.5,0,.5,1],finish={'channel_offsets':REGISTER})]
        self.check_pair(rs,'frame',DISPLACE,'bound','conditional')
        rs[0]['box']=[0,0,.6,1]
        rs[1]['box']=[.3,0,.6,1]
        # Sum of box areas exceeds one, yet the right frame strip is not
        # covered and can still carry the explicit global target.
        self.check_pair(rs,'frame',DISPLACE,'bound','bound')
