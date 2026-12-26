import unittest
from ds.dimensions import resolve_dimension
from ds.intent_planner import plan_intent, _LABELS

class CanonicalFieldLabels(unittest.TestCase):
 def test_every_admitted_input_label_resolves_to_the_same_discovery_axis(self):
  for label,path in _LABELS.items():
   with self.subTest(label=label):self.assertEqual(resolve_dimension(label),path)
 def test_discovery_alias_sources_do_not_have_shadowed_definitions(self):
  from ds.dimensions import _DIMENSION_FILTERS,_METHOD_FILTERS,_ASSET_ALIASES,ASSET_DIMENSIONS
  for aliases in (_DIMENSION_FILTERS,_METHOD_FILTERS,_ASSET_ALIASES):
   for word,axis in aliases.items():
    with self.subTest(word=word):
     self.assertIn(axis,ASSET_DIMENSIONS);self.assertEqual(resolve_dimension(word),axis)
 def test_new_mouth_and_lids_are_explicit_owner_fields(self):
  for label,axis,text in [('笑容','mouth_expression','闭唇浅笑'),('嘴部状态','mouth_expression','微张唇'),('眼睑','eyelids','自然睁眼')]:
   with self.subTest(label=label):
    p=plan_intent({'text':f'女生在海边，{label}：{text}'})
    self.assertFalse(p['conflicts']);self.assertFalse(p['questions']);self.assertEqual(resolve_dimension(label),axis)
    from ds.intent_planner import apply_plan
    s=apply_plan(p,'literal');self.assertEqual(s['fields']['subjects.a.'+axis]['value'],text)
