import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.wardrobe_items import preview_wardrobe, WardrobeError
from ds.compiler import compile_scene
from ds.intent_planner import plan_intent
from ds.flow_contract import confirm_intent,intent_review

CASES=(('不要发饰','accessory','hair_back','ornament-hair-bow'),('不要耳饰','accessory','both_ears','ornament-ear-clip'),('不要项链','accessory','neck','ornament-necklace'),('不要配饰','accessory','left_wrist','ornament-watch'),('不要鞋','footwear','双脚','shoe-mary-jane'),('不要靴子','footwear','双脚','shoe-ankle-boot'),('不要袜子','hosiery','双脚','sock-ankle'),('不要泡泡袖','garment','上身','sleeve-puff'),('不要裙子','garment','下身','detail-pleated'),('不要针织','garment','上身','fabric-cable-knit'),('不穿棉','garment','上身','fabric-cotton-satin'))
ALLOWED=(('不要耳饰','accessory','hair_back','ornament-hair-bow'),('不要短靴','footwear','双脚','shoe-mary-jane'),('不要长袜','hosiery','双脚','sock-ankle'),('不要灯笼袖','garment','上身','sleeve-puff'),('背景不要针织品','garment','上身','fabric-cable-knit'))
def create(phrase):return create_portraits('女生在海边，全身，'+phrase,count=1)['options'][0]['scene']
def plan(kind,loc,opt):return {'subject':'a','items':[{'id':'item','kind':kind,('location' if kind=='accessory' else 'region'):loc,'options':[opt]}]}

class WardrobeVocabulary(unittest.TestCase):
 def test_excluded_wardrobe_option_rejected_at_preview(self):
  for phrase,kind,loc,opt in CASES:
   with self.subTest(phrase=phrase,opt=opt):
    s=create(phrase); before=deepcopy(s)
    with self.assertRaises(WardrobeError):preview_wardrobe(s,plan(kind,loc,opt))
    self.assertEqual(s,before)
 def test_local_category_and_scope_do_not_exclude_other_items(self):
  for phrase,kind,loc,opt in ALLOWED:
   with self.subTest(phrase=phrase,opt=opt):
    s=create(phrase);p=preview_wardrobe(s,plan(kind,loc,opt))['scene'];p=confirm_intent(p) if (intent_review(p) or {}).get('state')=='pending' else p;self.assertTrue(compile_scene(p,delivery=True)['ok'])
 def test_positive_qualified_garment_entails_type_without_widening_negative(self):
  for text in ('穿白衬衫，不要衬衫','穿蓝裙，不要裙子','穿黑色夹克，不要外套','穿针织上衣，不要针织'):
   with self.subTest(text=text):
    self.assertTrue(plan_intent({'text':'女生在海边，'+text},_include_choices=False)['conflicts'])
  for text in ('穿白衬衫，不要黑衬衫','穿蓝裙，不要黑裙','穿白衬衫，不要针织上衣','照片里的白衬衫，不要衬衫','背景陈列白衬衫，不要衬衫'):
   with self.subTest(text=text):
    self.assertFalse(plan_intent({'text':'女生在海边，'+text},_include_choices=False)['conflicts'])
 def test_all_wardrobe_options_have_frozen_review(self):
  from ds.wardrobe_options import OPTIONS
  from ds.wardrobe_vocabulary import _OPTION_FACTS, _REVIEWED_OPTION_DIGESTS, reviewed_option_digests
  self.assertEqual(set(_OPTION_FACTS),{r['id'] for r in OPTIONS})
  self.assertEqual(_REVIEWED_OPTION_DIGESTS,reviewed_option_digests())
 def test_tampered_historical_look_cannot_bypass_final(self):
  s=create('');p=preview_wardrobe(s,plan('accessory','hair_back','ornament-hair-bow'))['scene'];p['goal']='女生在海边，全身，不要发饰';p['fields']['negative']={'status':'specified','value':'不要发饰'}
  self.assertFalse(compile_scene(p,delivery=True)['ok'])
