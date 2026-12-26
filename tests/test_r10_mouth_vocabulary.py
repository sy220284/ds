import unittest
from ds.assets import apply_asset, AssetError, load_asset_catalog
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.intent_planner import plan_intent
from ds.method_application import apply_method
from ds.methods import render_method
from ds.core.domain_errors import OperationError

def scene(text):return create_portraits('女生在窗边，面部特写，'+text,count=1)['options'][0]['scene']

class MouthVocabulary(unittest.TestCase):
 def test_registered_mouth_state_obeys_explicit_exclusion(self):
  for text,asset in [('不要露齿','mouth-motion-teeth-tiny'),('不要微笑','mouth-motion-subtle-closed-smile'),('不要张口','mouth-motion-part-small'),('不要大笑','mouth-motion-teeth-broad'),('不要单侧嘴角笑','mouth-motion-one-corner-flat'),('不要笑意刚起','mouth-motion-smile-emerging')]:
   with self.subTest(text=text,asset=asset):
    with self.assertRaises(AssetError):apply_asset(scene(text),asset,subject='a')
 def test_method_typed_facts_obey_same_gate(self):
  with self.assertRaises(OperationError):apply_method(scene('不要露齿'),render_method('atl-22-db2dfb383f33'),subject='a',append=False)
 def test_generic_negation_is_not_narrow_opposite(self):
  for text,asset in [('不要大笑','mouth-motion-subtle-closed-smile'),('不要露齿','mouth-motion-subtle-closed-smile'),('不要笑意刚起','mouth-motion-smile-fading')]:
   with self.subTest(text=text,asset=asset):
    self.assertTrue(compile_scene(apply_asset(scene(text),asset,subject='a'),delivery=True)['ok'])
 def test_positive_compound_entails_smile_and_closure(self):
  for text in ('闭唇浅笑，不要微笑','闭唇浅笑，露齿','左侧嘴角微笑，不要微笑','右侧嘴角微笑，不要微笑','单侧嘴角微笑，不要微笑'):
   with self.subTest(text=text):self.assertTrue(plan_intent({'text':'女生在海边，'+text},_include_choices=False)['conflicts'])
 def test_side_does_not_imply_smile_intensity(self):
  self.assertFalse(plan_intent({'text':'女生在海边，左侧嘴角笑，不要微笑'},_include_choices=False)['conflicts'])
 def test_registry_covers_current_canonical_mouth_options(self):
  from ds.semantic_vocabulary import _ASSET_FACTS,_reviewed_asset_digests,_REVIEWED_ASSET_DIGESTS
  ids={r['id'] for r in load_asset_catalog()['assets'] if r['target'].endswith('.mouth_expression')};self.assertEqual(len(ids),11);self.assertTrue(ids<=set(_ASSET_FACTS));self.assertEqual(_reviewed_asset_digests(),_REVIEWED_ASSET_DIGESTS)
