"""Audit-derived exact catalog terms versus author exclusions."""
from copy import deepcopy
import unittest
from ds.assets import apply_asset, AssetError, load_asset_catalog
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent

BLOCKED = (
    ('不要马尾','hair-style-soft-high-ponytail','a'),
    ('不要短发','hair-style-short-textured','a'),
    ('不要长发','hair-style-long-center-straight','a'),
    ('不要蓝发','hair-color-cobalt','a'),
    ('不要正午','scene-time-midday',None),
    ('不要早晨','scene-time-early-morning',None),
    ('不要阴天','scene-weather-overcast',None),
    ('不要雾','scene-air-low-thin-mist',None),
    ('不要闭眼','eyelid-motion-gentle-closed','a'),
    ('不要看镜头','gaze-camera','a'),
)
ALLOWED = (
    ('不要下雨','scene-weather-after-rain',None),
    ('不要高马尾','hair-style-low-braided-knot','a'),
    ('不要红发','hair-color-cobalt','a'),
    ('不要深夜','scene-time-early-morning',None),
)

def create(text):return create_portraits('女生在海边，'+text,count=1)['options'][0]['scene']

class VocabularyRegistryTests(unittest.TestCase):
    def test_asset_selection_cannot_admit_excluded_fact(self):
        for text,asset,actor in BLOCKED:
            with self.subTest(text=text,asset=asset):
                original=create(text);before=deepcopy(original)
                try:scene=apply_asset(original,asset,subject=actor)
                except AssetError: pass
                else:self.assertFalse(compile_scene(scene,delivery=True)['ok'])
                self.assertEqual(original,before)

    def test_preview_application_rejects_incompatible_choice_before_delivery(self):
        for text,asset,actor in BLOCKED:
            with self.subTest(text=text,asset=asset):
                original=create(text);before=deepcopy(original)
                with self.assertRaises(AssetError):apply_asset(original,asset,subject=actor)
                self.assertEqual(original,before)

    def test_all_reviewed_asset_axes_have_explicit_entry_and_frozen_content(self):
        from ds.semantic_vocabulary import _ASSET_FACTS, _reviewed_asset_digests, _REVIEWED_ASSET_DIGESTS, _FIELD_AXIS
        records={a['id'] for a in load_asset_catalog()['assets'] if a['target'].rsplit('.',1)[-1] in _FIELD_AXIS and a['target'].rsplit('.',1)[-1] not in ('clothing','ornament','clothing_detail','expression')}
        self.assertEqual(records,set(_ASSET_FACTS))
        self.assertEqual(_reviewed_asset_digests(),_REVIEWED_ASSET_DIGESTS)

    def test_catalog_scope_does_not_reject_compatible_terms(self):
        for text,asset,actor in ALLOWED:
            with self.subTest(text=text,asset=asset):
                scene=apply_asset(create(text),asset,subject=actor)
                self.assertTrue(compile_scene(scene,delivery=True)['ok'])

    def test_literal_aliases_share_domain_semantics_at_planning(self):
        for text in ('钴蓝染发，不要蓝发','阴天，不要阴天','薄雾，不要雾',
                     '闭眼，不要闭目','看向镜头，不要注视镜头','正午，不要中午'):
            with self.subTest(text=text):
                self.assertTrue(plan_intent({'text':'女生在海边，'+text},_include_choices=False)['conflicts'])

    def test_negative_label_does_not_become_positive_identity_default(self):
        from ds.author_facts import scoped_matches
        for label in ('排除项','排除','负面提示'):
            with self.subTest(label=label):
                phrase='女生在海边，'+label+'：短发、马尾'
                spans=scoped_matches(phrase,r'短发|马尾',physical_owner=True)
                self.assertEqual([s.state for s in spans],['negated','negated'])
                result=plan_intent({'text':'女生在海边，'+label+'：短发'},_include_choices=False)
                self.assertFalse(result['conflicts'])
        self.assertEqual(scoped_matches('女生在海边，发型：短发',r'短发',physical_owner=True)[0].state,'affirmed')

    def test_same_catalog_value_without_origin_cannot_bypass_final_gate(self):
        original=create('不要马尾'); neutral=create('');asset=apply_asset(neutral,'hair-style-soft-high-ponytail',subject='a')
        original['fields']['subjects.a.hair_style']={'status':'specified','value':asset['fields']['subjects.a.hair_style']['value']}
        self.assertFalse(compile_scene(original,delivery=True)['ok'])
