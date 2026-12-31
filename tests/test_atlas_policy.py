"""Scoped atlas policy: real CLI admission and explanation, not image scoring."""
from copy import deepcopy
import json
import unittest

from test_cli import run_cli

SOURCE='default:atlas-quality-v1'

def record(value,**extra):
    return {'status':'specified','value':value,**extra}

def make(text='女生在海边'):
    result=run_cli('create',text,'--json')
    assert result.returncode==0,result.stdout
    return json.loads(result.stdout)

class AtlasPolicyTests(unittest.TestCase):
    def test_classifier_respects_scoped_evidence_and_nonportrait(self):
        from ds.composition_policy import classify_scene,propose_defaults
        def scene(goal,fields=None,profile='portrait'):
            return {'schema_version':1,'goal':goal,'profile':profile,'detail_level':'core','fields':{'scene':record('海边'),'subjects.a.appearance':record('20岁女性'),**(fields or {})}}
        cases=(('女生在海边看着一块写有“全身”的牌子',{},'ordinary_portrait'),('女生在海边，不要全身',{},'ordinary_portrait'),
               ('女生在海边，人物只占画高5%',{},'environment_establishing'),('女生在海边，只拍双手',{},'detail_insert'),
               ('女生在海边',{'framing':record({'subject_visibility':{'a':{'mode':'offscreen'}}})},'environment_establishing'),
               ('女生在海边',{'style':record('水彩插画')},'nonphoto'))
        for goal,fields,role in cases:
            with self.subTest(goal=goal):self.assertEqual(classify_scene(scene(goal,fields))['role'],role)
        for profile in ('product','scene'):
            candidate=scene('海边',profile=profile);before=deepcopy(candidate)
            updates,delivery,receipt=propose_defaults(candidate,candidate_family='waist')
            self.assertFalse(updates); self.assertIsNone(delivery);self.assertEqual(candidate,before)
        candidate=scene('女生在海边',{'aspect_ratio':record('4:5'), 'subjects.a.eyelids':record({'state':'closed'},locked=True),'subjects.a.gaze':{'status':'not_applicable','value':None},'subjects.a.expression':{'status':'unknown','value':None}})
        before=deepcopy(candidate);updates,delivery,receipt=propose_defaults(candidate,candidate_family='waist')
        self.assertEqual(candidate,before)
        for path in ('subjects.a.gaze','subjects.a.expression','subjects.a.physiology','subjects.a.eyelids'):
            self.assertNotIn(path,updates)
        self.assertTrue(receipt['skipped'])

    def test_marker_is_only_for_unchanged_generated_size_and_text(self):
        from ds.delivery_contract import validate_delivery_manifest,expected_manifest,describe_delivery
        delivery={'count':1,'independent':True,'width_px':1024,'height_px':1280,'source':SOURCE,'text':{'mode':'none'}}
        scene={'fields':{'aspect_ratio':record('4:5')},'production':{'delivery':delivery}}
        self.assertFalse(validate_delivery_manifest(scene))
        self.assertNotIn('source',expected_manifest(scene)['delivery'])
        self.assertTrue(all(SOURCE not in line for line in describe_delivery(scene)))
        for changes in ({'width_px':2048,'height_px':2560},{'source':'unknown'},{'text':{'mode':'exact','content':'HELLO'}}):
            with self.subTest(changes=changes):
                candidate=deepcopy(scene);candidate['production']['delivery'].update(changes)
                self.assertIn('DELIVERY_SOURCE',{i['code'] for i in validate_delivery_manifest(candidate)})

    def test_question_negation_and_quote_are_not_affirmative(self):
        from ds.composition_policy import classify_scene
        from ds.intent_planner import plan_intent
        for text,key in (('女生在海边，闭眼？','eyes'),('女生在海边，人物只占画高5%？','exact_scale'),('女生在海边，不要全身','full'),('女生在海边，牌子写着“全身”','full')):
            with self.subTest(text=text):
                plan=plan_intent({'text':text}); candidate=plan['candidates'][0]['scene']
                policy=classify_scene(candidate)
                self.assertFalse(any(r['fact']==key and r['state']=='affirmed' for r in policy['evidence']))

    def test_typed_scope_and_weather_conflict_are_not_inferred_from_quote(self):
        from ds.composition_policy import classify_scene
        base={'schema_version':1,'profile':'portrait','detail_level':'core','goal':'女生在海边','fields':{'scene':record('海边'),'subjects.a.appearance':record('女性')}}
        candidate=deepcopy(base);candidate['fields']['weather']=record('正在下雨');candidate['fields']['light']=record('晴朗无云的烈日')
        self.assertNotIn('authored_weather_light_conflict',{b['reason'] for b in classify_scene(candidate)['blocked']})
        candidate['fields']['weather']=record('雨后');self.assertFalse(classify_scene(candidate)['blocked'])

    def test_lifecycle_gaze_target_invalidation_uses_affirmative_same_owner_only(self):
        from ds.composition_policy import inapplicable_defaults
        scene={'schema_version':1,'profile':'portrait','detail_level':'core','goal':'女生在海边','fields':{'scene':record('海边'),'subjects.a.appearance':record('女性'),'subjects.a.gaze':record({'target':'offscreen:left','description':'视线自然落在画外明确方向，不直视镜头。'},source=SOURCE)}}
        for text in ('女生在海边，直视镜头','女生在海边，目光看向画外右侧','女生在海边，看向右侧'):
            with self.subTest(text=text):
                candidate={**scene,'goal':text}
                self.assertEqual(inapplicable_defaults(candidate)['subjects.a.gaze'],'author_gaze_or_orientation')
        for text in ('女生在海边，不要直视镜头','女生在海边，直视镜头？','女生在海边，标牌写着“直视镜头”'):
            with self.subTest(text=text):
                self.assertNotIn('subjects.a.gaze',inapplicable_defaults({**scene,'goal':text}))
