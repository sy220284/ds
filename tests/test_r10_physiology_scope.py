from copy import deepcopy
import unittest
from ds.assets import apply_asset, AssetError, load_asset_catalog
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.frame_visibility import project_frame
from ds.physiology import physiology_value_problem

def portrait(goal=''):
    return create_portraits('成年女性在窗边，面部特写，竖幅4:5'+goal,count=1)['options'][0]['scene']

class PhysiologyScopeTests(unittest.TestCase):
    def test_catalog_all_local_cues_are_bound_to_actual_visible_parts(self):
        rows=[x for x in load_asset_catalog()['assets'] if x['target'].endswith('.physiology')]
        self.assertEqual(len(rows),44)
        for a in rows:
            self.assertIsNone(physiology_value_problem(a['value']))
            self.assertTrue(all('parts' in c for c in a['value']['channels'].values()),a['id'])
    def test_hidden_hands_block_palm_sweat_but_not_face_sweat(self):
        s=portrait();s['fields']['framing']['value']={'shot':'面部特写','excluded':['a.hands']}
        with self.assertRaises(AssetError):apply_asset(s,'phys-sweat-palm-film',subject='a')
        self.assertTrue(compile_scene(apply_asset(s,'phys-sweat-run-temples',subject='a'),delivery=True)['ok'])
    def test_visible_partial_scope_projects_independent_channels_and_preserves_source(self):
        s=apply_asset(portrait(),'phys-sweat-palm-film',subject='a')
        s=apply_asset(s,'phys-flush-cold-nose',subject='a')
        s['fields']['framing']['value']={'shot':'面部特写','subject_visibility':{'a':{'mode':'partial','parts':['face']}}}
        before=deepcopy(s);visible,trace=project_frame(s)
        self.assertEqual(s,before)
        self.assertEqual(set(visible['fields']['subjects.a.physiology']['value']['channels']),{'flushing'})
        self.assertTrue(any('sweat' in x['path'] for x in trace['omitted']))
    def test_explicit_no_sweat_blocks_stock_sweat_but_no_tear_track_allows_waterline(self):
        s=portrait('，不要汗珠')
        with self.assertRaises(AssetError):apply_asset(s,'phys-sweat-run-temples',subject='a')
        t=portrait('，不要泪痕')
        with self.assertRaises(AssetError):apply_asset(t,'phys-tear-single-track',subject='a')
        self.assertTrue(compile_scene(apply_asset(t,'phys-tear-wind-waterline',subject='a'),delivery=True)['ok'])
    def test_closed_eyes_block_pupil_but_allow_visible_tear_trace(self):
        s=portrait();s['fields']['subjects.a.gaze']={'status':'not_applicable','value':None}
        s['fields']['subjects.a.eyelids']={'status':'specified','value':{'state':'closed'}}
        with self.assertRaises(AssetError):apply_asset(s,'phys-pupil-mid-balanced',subject='a')
        self.assertTrue(compile_scene(apply_asset(s,'phys-tear-single-track',subject='a'),delivery=True)['ok'])
