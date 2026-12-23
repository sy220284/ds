"""Contacts are one fact source for asset gates and readable prompt projection."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.assets import apply_asset, AssetError
from ds.blocking_contract import describe_blocking
from ds.compiler import compile_scene
from ds.compact_prompt import compact_prompt, layered_prompt

ROOT=Path(__file__).resolve().parents[1]


def fixture():
    scene=json.loads((ROOT/'examples/single-frame/body-contacts.json').read_text())
    scene['fields']['framing']['value']={'shot':'中景','visible':['cup','a.left_hand','a.right_hand']}
    scene['production']['cast']={'a':{'id':'potter','revision':1,'label':'陶艺师'}}
    return scene


class ContactInteroperabilityTests(unittest.TestCase):
    def test_new_contacts_satisfy_legacy_asset_gate_without_duplicating_fields(self):
        scene=fixture();saved=deepcopy(scene)
        out=apply_asset(scene,'natural-gaze-held-object',subject='a',bindings={'prop':'cup'})
        self.assertEqual(out['fields']['subjects.a.gaze']['value']['target'],'object:cup')
        self.assertNotIn('hands',out['production']['blocking']['actors']['a'])
        self.assertEqual(out['production'],saved['production'])
        self.assertEqual(scene,saved)

    def test_legacy_hands_still_satisfy_gate(self):
        scene=fixture();actor=scene['production']['blocking']['actors']['a']
        actor.pop('contacts');actor['hands']={'right':'object:cup'}
        out=apply_asset(scene,'natural-gaze-held-object',subject='a',bindings={'prop':'cup'})
        self.assertNotIn('contacts',out['production']['blocking']['actors']['a'])

    def test_requirement_failure_explains_expected_actual_and_fix(self):
        scene=fixture()
        scene['production']['blocking']['actors']['a']['contacts'][-1]['target']='object:book'
        with self.assertRaises(AssetError) as caught:
            apply_asset(scene,'natural-gaze-held-object',subject='a',bindings={'prop':'cup'})
        err=caught.exception
        self.assertEqual(err.code,'asset_requirement')
        self.assertEqual(err.details['expected'],'object:cup')
        self.assertEqual(err.details['actual'],'object:book')
        self.assertIn('contacts',err.details['hint'])

    def test_whole_hand_requirements_use_contacts_and_do_not_infer_absence(self):
        from ds.assets import normalize_asset_catalog
        catalog=normalize_asset_catalog({'schema_version':1,'assets':[{
            'id':'empty-hands','name':'空手','target':'subjects.{subject}.action','value':'双手没有接触物件',
            'requirements':{'fields':{'production.blocking.actors.{subject}.hands':{}}}}]})
        scene=fixture();actor=scene['production']['blocking']['actors']['a']
        actor['hands']={}
        with self.assertRaises(AssetError):
            apply_asset(scene,'empty-hands',subject='a',catalog=catalog)
        actor.pop('hands');actor['contacts']=[]
        apply_asset(scene,'empty-hands',subject='a',catalog=catalog)
        actor['contacts']=[{'part':'hips','target':'object:chair','mode':'bear'}]
        with self.assertRaises(AssetError):
            apply_asset(scene,'empty-hands',subject='a',catalog=catalog)
        actor.pop('contacts')
        with self.assertRaises(AssetError):
            apply_asset(scene,'empty-hands',subject='a',catalog=catalog)

    def test_shared_holds_can_use_contacts_and_survive_visible_projection(self):
        from test_people_single_frame_journey import two_person_scene
        scene,_=two_person_scene()
        for actor in scene['production']['blocking']['actors'].values():
            actor['contacts']=[{'part':side+'_hand','target':target,'mode':'grip'}
                               for side,target in actor.pop('hands').items()]
        scene['fields']['framing']={'status':'specified','value':{'subject_visibility':{
            'a':{'mode':'partial','parts':['left_hand']},'b':{'mode':'partial','parts':['right_hand']}}}}
        result=compile_scene(scene)
        self.assertTrue(result['ok'],result['issues'])
        self.assertIn('共同持稳',result['prompt'])
        self.assertIn('木盒左把手',result['prompt'])

    def test_contact_hand_facts_reach_timeline_templates_and_review(self):
        from ds.production import _cross_contracts
        from ds.frame_review import frame_review_plan
        from ds.workflow import WorkflowError
        from test_red_relationship_templates import example, built
        scene=fixture()
        scene['production']['timeline']={'props':{'book':{'holder':'a','state':'in_hand'}}}
        scene['production']['blocking']['actors']['a']['contacts'][-1]['target']='object:cup'
        codes={issue['code'] for issue in _cross_contracts(scene['production'])}
        self.assertIn('PRODUCTION_HOLDER_CONTACT_CONFLICT',codes)
        scene['production'].pop('timeline')
        plan=frame_review_plan(scene)
        self.assertTrue(any(row['kind']=='contact' for row in plan['requirements']),plan)
        template=example()
        template['production']['blocking']['actors']['a']={'contacts':[
            {'part':'right_hand','target':'object:prop','mode':'grip'}]}
        with self.assertRaises(WorkflowError):
            built('palm-far-object-alignment',{'hand':'right'},template)

    def test_invalid_new_old_conflict_cannot_satisfy_gate(self):
        scene=fixture();saved=deepcopy(scene)
        scene['production']['blocking']['actors']['a']['hands']={'right':'object:book'}
        original=deepcopy(scene)
        with self.assertRaises(AssetError) as caught:
            apply_asset(scene,'natural-gaze-held-object',subject='a',bindings={'prop':'cup'})
        self.assertEqual(caught.exception.code,'asset_invalid_input')
        self.assertEqual(scene,original)

    def test_duplicate_legacy_contact_prose_is_rendered_once_with_cast_label(self):
        scene=fixture();actor=scene['production']['blocking']['actors']['a']
        actor['hands']={'left':'object:cup','right':'object:cup'}
        text=' '.join(describe_blocking(scene))
        self.assertIn('陶艺师：',text)
        self.assertIn('左手握持陶杯',text)
        self.assertNotIn('左手接触陶杯',text)
        self.assertNotIn('右手接触陶杯',text)
        self.assertIn('陶艺师的左膝',text)

    def test_body_ids_humanized_only_in_typed_lists_across_prompt_styles(self):
        scene=fixture();saved=deepcopy(scene)
        scene['fields']['framing']['value']['description']='保留衣服文字“a.left_hand”。'
        full=compile_scene(scene)
        self.assertTrue(full['ok'],full['issues'])
        for result in (full,layered_prompt(full),compact_prompt(full)):
            prompt=result['prompt']
            self.assertIn('陶艺师的左手',prompt)
            self.assertIn('陶艺师的右手',prompt)
            self.assertNotIn('a.left_hand、a.right_hand',prompt)
            self.assertIn('“a.left_hand”',prompt)
            self.assertEqual(result['scene'],scene)

    def test_unknown_actor_and_unknown_body_part_remain_literal(self):
        scene=fixture()
        scene['fields']['framing']['value']['visible']=['unknown.left_hand','a.unknown_part']
        full=compile_scene(scene)
        self.assertTrue(full['ok'],full['issues'])
        self.assertIn('unknown.left_hand',full['prompt'])
        self.assertIn('a.unknown_part',full['prompt'])


if __name__=='__main__':unittest.main()
