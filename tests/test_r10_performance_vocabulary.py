from copy import deepcopy
import unittest
from ds.assets import apply_asset, AssetError, load_asset_catalog
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.semantic_vocabulary import _ASSET_FACTS,_REVIEWED_ASSET_DIGESTS,_reviewed_asset_digests

def portrait():
    return create_portraits('成年女性在窗边，面部特写，竖幅4:5',count=1)['options'][0]['scene']

def excluded(text):
    s=portrait()
    s['fields']['negative']={'status':'specified','value':text}
    return s

class PerformanceVocabularyTests(unittest.TestCase):
    def test_composite_visible_claims_share_same_negative_gate(self):
        for phrase,identity in (
            ('微笑','emotion-tearful-smile'),('眼泪','emotion-tearful-smile'),
            ('皱眉','emotion-evaluating-neutral'),('抬眉','emotion-social-encouragement'),
            ('鼓腮','emotion-coax-smile-under'),('咬肌绷紧','emotion-social-feigned-calm'),
            ('锐利眼神','mature-gaze-sharp-alert'),
        ):
            with self.subTest(phrase=phrase,identity=identity):
                s=excluded(phrase); before=deepcopy(s)
                with self.assertRaises(AssetError):apply_asset(s,identity,subject='a')
                self.assertEqual(s,before)
        self.assertTrue(compile_scene(apply_asset(excluded('皱眉'),'emotion-gentle',subject='a'),delivery=True)['ok'])

    def test_merged_physiology_values_cannot_bypass_exclusion_by_losing_origin(self):
        s=apply_asset(portrait(),'phys-sweat-run-temples',subject='a')
        s=apply_asset(s,'phys-flush-cold-nose',subject='a')
        s['fields']['subjects.a.physiology'].pop('source')
        s['fields']['negative']={'status':'specified','value':'汗珠'}
        out=compile_scene(s,delivery=True)
        self.assertFalse(out['ok'])
        self.assertIn('GOAL_LITERAL_CONFLICT',{i['code'] for i in out['issues']})

    def test_every_performance_entry_reviewed_on_actual_content(self):
        axes={'expression','gaze_expression','eyelids','mouth_expression','brow_expression','cheek_expression','jaw_expression','physiology'}
        ids={a['id'] for a in load_asset_catalog()['assets'] if a['target'].rsplit('.',1)[-1] in axes}
        self.assertTrue(ids <= _ASSET_FACTS.keys())
        self.assertTrue(all(_reviewed_asset_digests()[i]==_REVIEWED_ASSET_DIGESTS[i] for i in ids))
