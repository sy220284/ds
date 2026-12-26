import unittest
from ds.dimensions import resolve_dimension
from ds.intent_planner import apply_plan, plan_intent, _LABELS
from ds.field_labels import DISCOVERY_LABEL_OVERRIDES

class CanonicalFieldLabels(unittest.TestCase):
 def test_intent_labels_resolve_to_canonical_or_documented_discovery_axis(self):
  self.assertEqual(DISCOVERY_LABEL_OVERRIDES, {'镜头':'camera.equivalent_focal_mm'})
  for label,path in _LABELS.items():
   with self.subTest(label=label):
    self.assertEqual(resolve_dimension(label),DISCOVERY_LABEL_OVERRIDES.get(label,path))
 def test_numeric_lens_declarations_do_not_become_discovery_equivalents(self):
  actual = 'camera.lens_mm'
  equivalent = 'camera.equivalent_focal_mm'
  self.assertEqual(resolve_dimension('镜头'),equivalent)
  self.assertEqual(resolve_dimension('实际焦距'),actual)
  self.assertEqual(resolve_dimension('等效焦距'),equivalent)
  for text,path in [('镜头：24mm',actual),('实际焦距：24mm',actual),('等效焦距：24mm',equivalent)]:
   with self.subTest(text=text):
    plan=plan_intent({'text':f'女生在海边，{text}'})
    self.assertFalse(plan['conflicts'])
    fields=apply_plan(plan,'literal')['fields']
    self.assertEqual(fields[path]['value'],24)
    other=equivalent if path==actual else actual
    self.assertNotEqual(fields.get(other,{}).get('value'),24)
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
    s=apply_plan(p,'literal');self.assertEqual(s['fields']['subjects.a.'+axis]['value'],text)
