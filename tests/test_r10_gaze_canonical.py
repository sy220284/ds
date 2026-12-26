"""Gaze tone is one sparse attention control, never a spatial target."""
from copy import deepcopy
import unittest
from ds.assets import apply_asset, AssetError, load_asset_catalog
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.facial_controls import face_value_problem, face_prompt_parts

def base():
    return create_portraits('成年女性在窗边，面部特写，竖幅4:5',count=1)['options'][0]['scene']

class GazeCanonicalTests(unittest.TestCase):
    def test_near_identical_stock_gaze_options_are_one_typed_state_each(self):
        rows=[a for a in load_asset_catalog()['assets'] if a['target'].endswith('.gaze_expression')]
        self.assertEqual(len(rows),5)
        self.assertEqual({x['value']['attention'] for x in rows},{'soft','focused','relaxed','sharp'})
        self.assertNotIn('gaze-tone-appreciative',{x['id'] for x in rows})
        self.assertNotIn('gaze-tone-quick-notice',{x['id'] for x in rows})
        s=base(); before=deepcopy(s)
        for a in rows:
            with self.subTest(asset=a['id']):
                edited=apply_asset(s,a['id'],subject='a')
                self.assertEqual(edited['fields'].get('subjects.a.gaze'),before['fields'].get('subjects.a.gaze'))
                out=compile_scene(edited,delivery=True)
                self.assertTrue(out['ok'],out['issues'])
                self.assertNotIn('attention:',out['prompt'])
                self.assertNotIn('phase:',out['prompt'])
        self.assertEqual(s,before)

    def test_attention_and_phase_independent_and_target_rejected(self):
        self.assertIsNone(face_value_problem('gaze_expression',{'attention':'focused','phase':'noticing'}))
        self.assertIsNotNone(face_value_problem('gaze_expression',{'attention':'focused','target':'camera:lens'}))
        self.assertIsNotNone(face_value_problem('gaze_expression',{'attention':'made-up'}))
        parts,rest=face_prompt_parts('gaze_expression',{'attention':'soft','phase':'settled'})
        self.assertEqual(rest,{})
        self.assertIn('视线从容停在已确定的落点','；'.join(parts))

    def test_closed_eyes_cannot_show_typed_attention_without_gaze_target(self):
        s=base()
        s['fields']['subjects.a.gaze']={'status':'not_applicable','value':None}
        s['fields']['subjects.a.eyelids']={'status':'specified','value':{'state':'closed'}}
        prior=deepcopy(s)
        with self.assertRaises(AssetError):
            apply_asset(s,'gaze-tone-assured',subject='a')
        self.assertEqual(s,prior)

    def test_author_exclusion_rejects_sharp_gaze_but_soft_allowed(self):
        s=create_portraits('成年女性在窗边，面部特写，不要锐利眼神',count=1)['options'][0]['scene']
        with self.assertRaises(AssetError):
            apply_asset(s,'mature-gaze-sharp-alert',subject='a')
        self.assertTrue(compile_scene(apply_asset(s,'gaze-tone-warm',subject='a'),delivery=True)['ok'])
