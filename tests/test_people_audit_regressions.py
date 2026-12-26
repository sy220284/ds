"""Regression coverage for cross-layer person intent and visible facts."""
from copy import deepcopy
import json
import unittest

from ds.compiler import compile_scene
from ds.draft import build_draft
from ds.wardrobe_items import plan_wardrobe, WardrobeError
from test_compiler import field, make_scene, add_subject
from test_method_cli import run


def scene(alias=False):
    value = make_scene('portrait')
    add_subject(value, 'a')
    if alias:
        value['fields'] = {key.replace('subjects.a.', 'character.'): row
                           for key, row in value['fields'].items()}
    return value


class WardrobeOwnership(unittest.TestCase):
    def test_material_leaf_properties_respect_locks(self):
        for alias in (False, True):
            prefix, subject = ('character.', 'main') if alias else ('subjects.a.', 'a')
            for prop in ('material', 'fiber', 'weave', 'thickness', 'body', 'fold_response'):
                for protection in ('locked', 'not_applicable', 'fixed'):
                    with self.subTest(alias=alias, property=prop, protection=protection):
                        base = scene(alias)
                        path = prefix + 'garment_material'
                        base['fields'][path] = field('纯棉')
                        if protection == 'locked':
                            base['fields'][path]['locked'] = True
                        elif protection == 'not_applicable':
                            base['fields'][path] = field(None, 'not_applicable')
                        else:
                            base['coherence'] = {'fixed': {path: '纯棉'}}
                        request = {'subject': subject, 'items': [{'id':'shirt','region':'上身','kind':'garment', 'values':{prop:'全涤纶'}}]}
                        before = deepcopy(base)
                        with self.assertRaises(WardrobeError) as caught:
                            plan_wardrobe(base, request)
                        self.assertEqual(caught.exception.code, 'wardrobe_locked')
                        self.assertEqual(caught.exception.path, path)
                        self.assertEqual(base, before)

    def test_fixed_clothing_cannot_gain_items_but_other_actor_can(self):
        base = scene()
        add_subject(base, 'b')
        base['fields']['interaction'] = field('两人并排')
        path = 'subjects.a.clothing'
        base['coherence'] = {'fixed': {path: base['fields'][path]['value']}}
        request = {'subject':'a','items':[{'id':'shirt','kind':'garment','region':'上身','values':{'fiber':'全涤纶'}}]}
        with self.assertRaises(WardrobeError) as caught:
            plan_wardrobe(base,request)
        self.assertEqual(caught.exception.path,path)
        request['subject'] = 'b'
        self.assertIn('b', plan_wardrobe(base, request)['scene']['production']['look']['subjects'])

    def test_material_lock_does_not_block_unrelated_pattern(self):
        base = scene()
        base['fields']['subjects.a.garment_material'] = field('纯棉',locked=True)
        request = {'subject':'a','items':[{'id':'shirt','kind':'garment','region':'上身','values':{'pattern':'细条纹'}}]}
        self.assertTrue(plan_wardrobe(base,request)['ok'])


class IdentityOwnership(unittest.TestCase):
    def test_binding_and_direct_owner_defer_the_same_defaults(self):
        for alias in (False, True):
            prefix, subject = ('character.', 'main') if alias else ('subjects.a.', 'a')
            for binding in (False, True):
                with self.subTest(alias=alias,binding=binding):
                    base = scene(alias)
                    for axis in ('appearance','hair'):
                        base['fields'].pop(prefix+axis)
                    base['refs'] = [{'id':'portrait','role':'identity'}]
                    base['production'] = {'reference_bindings':[{'ref_id':'portrait','parts':['face','hair']}]}
                    (base['production']['reference_bindings'][0] if binding else base['refs'][0])['subject'] = subject
                    code, out = run('compile','-','--delivery','--json',data=json.dumps(base))
                    self.assertEqual(code,2,out)
                    self.assertTrue({prefix+'appearance',prefix+'hair'} <= set(out['coverage']['missing']))
                    self.assertIsNone(out['prompt'])

    def test_unified_identity_owner_hair_pending_even_after_appearance_resolved(self):
        for binding in (False, True):
            for missing in (True, False):
                with self.subTest(binding=binding, missing=missing):
                    base = scene()
                    base['detail_level'] = 'unified'
                    base['refs'] = [{'id': 'portrait', 'role': 'identity'}]
                    if binding:
                        base['production'] = {'reference_bindings': [
                            {'ref_id': 'portrait', 'subject': 'a', 'parts': ['face', 'hair']}]}
                    else:
                        base['refs'][0]['subject'] = 'a'
                    path = 'subjects.a.hair'
                    if missing:
                        del base['fields'][path]
                    else:
                        base['fields'][path] = field(None, 'unknown')
                    code, out = run('compile', '-', '--delivery', '--json', data=json.dumps(base))
                    self.assertEqual(code, 2, out)
                    self.assertIn(path, out['coverage']['missing'])
                    self.assertIsNone(out['prompt'])

    def test_only_bound_subject_stays_pending_in_draft(self):
        draft = build_draft({'profile':'portrait','goal':'棚拍','subjects':['a','b'],
                             'refs':[{'id':'ref','role':'identity'}], 'production':{'reference_bindings':[{'ref_id':'ref','subject':'a','parts':['face','hair']}]}})['scene']
        for axis,value in [('appearance','20岁女性'),('hair','披肩散发')]:
            self.assertEqual(draft['fields']['subjects.a.'+axis]['status'],'unknown')
            self.assertEqual(draft['fields']['subjects.b.'+axis]['value'],value)


    def test_unified_face_only_reference_does_not_force_unbound_hair(self):
        base = scene()
        base["detail_level"] = "unified"
        base["refs"] = [{"id":"portrait","role":"identity","subject":"a"}]
        base["production"] = {"reference_bindings":[{"ref_id":"portrait","subject":"a","parts":["face"]}]}
        base["fields"].pop("subjects.a.hair")
        code,out = run("compile","-","--delivery","--json",data=json.dumps(base))
        self.assertEqual(code,0,out)
        self.assertNotIn("subjects.a.hair",out["coverage"]["missing"])
        self.assertEqual(out["scene"]["fields"]["subjects.a.hair"]["source"],"default:person")

    def test_adding_reference_retires_only_unlocked_system_hair(self):
        base = build_draft({"profile":"portrait","goal":"棚拍","subjects":["a"]})["scene"]
        self.assertEqual(base["fields"]["subjects.a.hair"]["source"],"default:person")
        base["refs"] = [{"id":"portrait","role":"identity","subject":"a"}]
        from ds.compiler import validate_scene
        check = validate_scene(base,delivery=True)
        self.assertIn("subjects.a.hair",check["coverage"]["missing"])


class ActionContactFacts(unittest.TestCase):
    def staged(self, action, phase, **actor):
        base = scene()
        base['production'] = {'blocking': {'objects': {
            'prop': {'kind':'prop','label':'木托盘'},
            'left_handle': {'kind':'prop','label':'左把手','part_of':'object:prop'},
            'right_handle': {'kind':'prop','label':'右把手','part_of':'object:prop'},
            'other': {'kind':'prop','label':'陶杯'},
        }, 'actors': {'a': {'action_stage':{'action':action,'phase':phase,'target':'object:prop'},**actor}}}}
        return base

    def test_explicit_empty_hands_conflict_but_absent_hands_remain_unknown(self):
        for actor in ({'hands':{}}, {'contacts':[]}, {'hands':{},'contacts':[]}):
            with self.subTest(actor=actor):
                result = compile_scene(self.staged('prop_lift','held',**actor),delivery=True)
                self.assertFalse(result['ok'],result)
                self.assertIn('ACTION_STAGE_HAND_CONTACT_CONFLICT',{row['code'] for row in result['issues']})
        for actor in ({},{'contacts':[{'part':'left_knee','target':'object:other','mode':'touch'}]}):
            self.assertTrue(compile_scene(self.staged('prop_lift','held',**actor))['ok'])
        # A legacy hand and empty *new* contact list are not two conflicting claims.
        self.assertTrue(compile_scene(self.staged('prop_lift','held',hands={'left':'object:prop'},contacts=[]))['ok'])

    def test_hand_transfer_shared_requires_two_compatible_hands(self):
        for right in ('object:other','object:prop'):
            base = self.staged('hand_transfer','shared',contacts=[
                {'part':'left_hand','target':'object:prop','mode':'grip'},
                {'part':'right_hand','target':right,'mode':'grip'}])
            result = compile_scene(base,delivery=True)
            self.assertEqual(result['ok'],right=='object:prop',result)
            if right=='object:other':
                issue = next(row for row in result['issues'] if row['code']=='ACTION_STAGE_HAND_CONTACT_CONFLICT')
                self.assertIn('production.blocking.actors.a.contacts.1.target',issue['related_paths'])

    def test_attached_parts_are_hand_contacts_on_target(self):
        for action,phase in [('jar_open','twist'),('prop_lift','held')]:
            base = self.staged(action,phase,hands={'left':'object:prop','right':'object:right_handle'})
            self.assertTrue(compile_scene(base)['ok'])
        base = self.staged('prop_lift','held',contacts=[
            {'part':'left_hand','target':'object:left_handle','mode':'grip'},
            {'part':'right_hand','target':'object:right_handle','mode':'grip'}])
        base['production']['timeline'] = {'props':{'prop':{'holder':'a','state':'in_hand'}}}
        result = compile_scene(base)
        self.assertTrue(result['ok'],result['issues'])
        base['production']['blocking']['actors']['a'].pop('action_stage')
        result = compile_scene(base)
        self.assertTrue(result['ok'],result['issues'])

    def test_detached_lid_requires_distinct_body_and_lid_roles(self):
        for left, right, ok in [('object:prop','object:right_handle',True),('object:right_handle','object:right_handle',False)]:
            base=self.staged('jar_open','separated',hands={'left':left,'right':right})
            base['production']['blocking']['actors']['a']['action_stage']['part']='object:right_handle'
            self.assertEqual(compile_scene(base)['ok'],ok)

    def test_detached_part_is_not_a_timeline_hold_on_its_parent(self):
        base=self.staged('jar_open','separated',hands={'left':'object:right_handle','right':'object:right_handle'})
        blocking=base['production']['blocking']
        stage=blocking['actors']['a'].pop('action_stage')
        stage['part']='object:right_handle'
        add_subject(base,'b')
        base['fields']['interaction']=field('两人在同一场景内')
        base['fields']['subjects.b.action']=field({'action_stage':stage})
        base['production']['timeline']={'props':{'prop':{'holder':'a','state':'in_hand'}}}
        result=compile_scene(base)
        self.assertIn('PRODUCTION_HOLDER_CONTACT_CONFLICT',{row['code'] for row in result['issues']})

    def test_timeline_in_hand_conflicts_with_explicit_empty_hands(self):
        base=self.staged('prop_lift','held',hands={})
        base['production']['blocking']['actors']['a'].pop('action_stage')
        base['production']['timeline']={'props':{'prop':{'holder':'a','state':'in_hand'}}}
        result=compile_scene(base)
        self.assertIn('PRODUCTION_HOLDER_CONTACT_CONFLICT',{row['code'] for row in result['issues']})


class DeliveryPersonValues(unittest.TestCase):
    def test_boolean_not_a_visible_description_for_motion_and_wardrobe(self):
        from ds.body_motion import BODY_MOTION_AXES
        from ds.wardrobe_controls import WARDROBE_AXES
        for axis in (*BODY_MOTION_AXES,*WARDROBE_AXES):
            if axis=='garment_palette':  # Own specialized schema already rejects bool.
                continue
            for value in (True,{'invalid':False}):
                with self.subTest(axis=axis,value=value):
                    base=scene()
                    base['fields']['subjects.a.'+axis]=field(value)
                    result=compile_scene(base,delivery=True)
                    self.assertFalse(result['ok'])
                    self.assertIn('DELIVERY_NONVISUAL_VALUE',{row['code'] for row in result['issues']})


class PersonFrameProjection(unittest.TestCase):
    def test_new_local_appearance_axes_retained_for_matching_body_part(self):
        for axis, part in [('hair_topology','hair'),('brow_detail','brows'),
                           ('nose_detail','nose'),('lip_detail','mouth'),
                           ('facial_placement','face'),('ear_structure','face'),
                           ('natural_asymmetry','face')]:
            with self.subTest(axis=axis):
                base=scene()
                base['fields']['subjects.a.'+axis]=field('明确局部细节甲')
                base['fields']['framing']=field({'subject_visibility':{'a':{'mode':'partial','parts':[part]}}})
                for style in ('full','compact','legacy'):
                    code,result=run('compile','-','--delivery','--prompt-style',style,'--json',data=json.dumps(base))
                    self.assertEqual(code,0,result)
                    self.assertIn('明确局部细节甲',result['prompt'])
                    self.assertEqual(result['scene']['fields']['subjects.a.'+axis]['value'],'明确局部细节甲')
                base['fields']['framing']['value']['subject_visibility']['a']['parts']=['hands']
                self.assertNotIn('明确局部细节甲',compile_scene(base)['prompt'])

    def test_facial_audit_warns_for_hidden_authored_performance(self):
        from ds.series import audit_series
        for mode in ({'mode':'offscreen'}, {'mode':'partial','parts':['hands']}):
            base=scene()
            base['fields']['framing']=field({'subject_visibility':{'a':mode}})
            base['fields']['subjects.a.eyelids']=field({'state':'open'})
            other=deepcopy(base)
            other['fields']['subjects.a.eyelids']=field({'state':'closed'})
            report=audit_series([base,other])['facial_performance']
            self.assertEqual(report['pairs'][0]['classification'],'confirmed_change')
            self.assertEqual(report['actual_image'],'not_inspected')
            for frame in report['frames']:
                self.assertIn('FACIAL_FACE_EXCLUDED',{w['code'] for w in frame['warnings']})
        base['fields']['framing']['value']['subject_visibility']['a']={'mode':'partial','parts':['mouth']}
        base['fields']['subjects.a.mouth_expression']=field({'state':'closed'})
        report=audit_series([base])['facial_performance']
        self.assertTrue(any(w['code']=='FACIAL_PARTIAL_SCOPE' and w['axes']==['eyelids'] for w in report['frames'][0]['warnings']))
