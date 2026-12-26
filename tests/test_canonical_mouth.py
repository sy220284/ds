"""Single visible mouth state, with aperture, smile, phase and side independent."""
from copy import deepcopy
import unittest
from ds.assets import load_asset_catalog, apply_asset
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.dimensions import ASSET_DIMENSIONS, resolve_dimension
from ds.facial_controls import face_value_problem
from ds.method_application import apply_method
from ds.methods import load_methods, render_method
from ds.render_service import prepare_render_prompt


def portrait():return create_portraits('成年女性在窗边，面部特写，竖幅4:5',count=1)['options'][0]['scene']

class CanonicalMouthTests(unittest.TestCase):
 def test_single_dimension_and_catalog_no_duplicate_smile_targets(self):
  self.assertNotIn('smile',ASSET_DIMENSIONS)
  self.assertEqual(resolve_dimension('笑容'),'mouth_expression')
  assets=load_asset_catalog()['assets'];self.assertFalse(any(a['target'].endswith('.smile') for a in assets))
  self.assertFalse(any(m['target'].endswith('.smile') for m in load_methods().values()))
  ids={a['id'] for a in assets};self.assertFalse(ids&{'smile-closed-small','smile-one-corner-up','smile-top-teeth-narrow','smile-broad-open','smile-fade','smile-gently-unfolding'})
  self.assertTrue({'mouth-motion-smile-emerging','mouth-motion-smile-fading'}<=ids)

 def test_aperture_and_smile_curve_independent(self):
  s=portrait();p=apply_asset(s,'mouth-motion-subtle-closed-smile',subject='a')
  state=p['fields']['subjects.a.mouth_expression']['value'];self.assertEqual(state['state'],'closed');self.assertEqual(state['smile_intensity'],'subtle');self.assertIs(state['teeth_visible'],False)
  self.assertIn('smile_intensity',state);self.assertIsNone(face_value_problem('mouth_expression',state))
  self.assertIsNotNone(face_value_problem('mouth_expression',{'state':'smile'}))
  self.assertIsNotNone(face_value_problem('mouth_expression',{'state':'closed','teeth_visible':True,'smile_intensity':'broad'}))
  for id,phase in [('mouth-motion-smile-emerging','emerging'),('mouth-motion-smile-fading','fading')]:
   r=apply_asset(s,id,subject='a');self.assertEqual(r['fields']['subjects.a.mouth_expression']['value']['smile_phase'],phase)

 def test_six_mouth_methods_write_typed_state_on_new_axis(self):
  cases={'atl-22-4c3aa88c57a1':'open','atl-22-6b0575d7e1d3':'closed','atl-22-7d426d13f623':'parted','atl-22-db2dfb383f33':'parted','atl-22-ec84764dcea0':'pressed','atl-22-f19818213657':'closed'}
  for id,state in cases.items():
   with self.subTest(id=id):
    r=apply_method(portrait(),render_method(id),subject='a',append=False);v=r['fields']['subjects.a.mouth_expression']['value']
    self.assertEqual(v['state'],state);self.assertIn('smile_intensity',v);self.assertTrue(compile_scene(r,delivery=True)['ok'])
    self.assertNotIn('subjects.a.smile',r['fields'])

 def test_same_typed_mouth_facts_are_projected_once_not_twice(self):
  base=portrait();base['fields']['subjects.a.expression']={'status':'specified','value':{'description':'眉眼舒展','mouth':'closed','teeth_visible':False}}
  selected=apply_asset(base,'mouth-motion-subtle-closed-smile',subject='a')
  compiled=compile_scene(selected,delivery=True);self.assertTrue(compiled['ok'],compiled['issues'])
  prompt=prepare_render_prompt(compiled,'compact',None)['prompt']
  self.assertEqual(prompt.count('嘴唇闭合'),1);self.assertEqual(prompt.count('不露齿'),1);self.assertIn('眉眼舒展',prompt)

 def test_old_duplicate_field_rejected_and_one_new_output(self):
  s=portrait();old=deepcopy(s);old['fields']['subjects.a.smile']={'status':'specified','value':'闭唇浅笑'}
  self.assertFalse(compile_scene(old,delivery=True)['ok'])
  r=apply_asset(s,'mouth-motion-subtle-closed-smile',subject='a');c=compile_scene(r,delivery=True);self.assertTrue(c['ok']);prompt=prepare_render_prompt(c,'compact',None)['prompt'];self.assertEqual(sum(line.startswith('嘴唇与嘴角状态：') for line in prompt.splitlines()),1);self.assertNotIn('神情：笑容：',prompt)
