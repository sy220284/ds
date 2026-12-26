"""Actual appearance asset choices share the owner's explicit exclusion gate."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.assets import apply_asset, AssetError, load_asset_catalog
from ds.compiler import compile_scene

BLOCKED=(('不要圆脸','face-shape-round'),('不要薄唇','lip-shape-thin-even'),('不要蓝色虹膜','iris-slate-blue'),('不要酒窝','static-natural-asymmetry-4'),('不要编发','static-hair-topology-2'),('不要腿短','static-body-proportion-3'),('不要低山根','nose-shape-low-bridge-rounded'),('不要平眉','brow-shape-low-straight'),('不要长脸','face-shape-long-oval'),('不要短颈','static-body-proportion-2'),('不要浅肤色','tone-light-neutral'),('不要酒窝','marks-one-cheek-dimple'))
ALLOWED=(('不要圆脸','face-shape-diamond'),('不要蓝色虹膜','iris-deep-brown'),('不要长脸','face-shape-round'))

def scene(text):return create_portraits('女生在海边，全身，'+text,count=1)['options'][0]['scene']

class AppearanceVocabulary(unittest.TestCase):
 def test_excluded_asset_fails_before_delivery(self):
  for text,asset in BLOCKED:
   with self.subTest(text=text,asset=asset):
    s=scene(text);before=deepcopy(s)
    with self.assertRaises(AssetError) as caught:apply_asset(s,asset,subject='a')
    self.assertEqual(caught.exception.code,'asset_invalid_output');self.assertEqual(s,before)
 def test_other_shapes_and_colors_are_not_excluded(self):
  for text,asset in ALLOWED:
   with self.subTest(text=text,asset=asset):
    self.assertTrue(compile_scene(apply_asset(scene(text),asset,subject='a'),delivery=True)['ok'])
 def test_each_appearance_axis_asset_has_review_entry(self):
  from ds.appearance_vocabulary import APPEARANCE_ASSET_FACTS,APPEARANCE_REVIEW_AXES
  actual={a['id'] for a in load_asset_catalog()['assets'] if a['target'].rsplit('.',1)[-1] in APPEARANCE_REVIEW_AXES}
  self.assertEqual(actual,set(APPEARANCE_ASSET_FACTS))
 def test_cross_axis_and_literal_facts_are_not_false_positive(self):
  from ds.intent_planner import plan_intent
  for text in ('菱形脸，不要圆脸','深棕虹膜，不要蓝色虹膜','照片中有圆脸，不要圆脸'):
   self.assertFalse(plan_intent({'text':'女生在海边，'+text},_include_choices=False)['conflicts'])
  for text in ('短圆脸，不要圆脸','蓝灰虹膜，不要蓝色虹膜','短颈，不要颈部相对较短'):
   self.assertTrue(plan_intent({'text':'女生在海边，'+text},_include_choices=False)['conflicts'])
