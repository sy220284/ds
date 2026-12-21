"""Reference edits share the authored single-frame visibility contract."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from test_frame_review import make_review_scene
from ds.compiler import compile_scene, validate_scene
from ds.reference_edit import validate_reference_edits


def scene_with_edit(target='anchor:umbrella', policy='remove'):
    scene = make_review_scene()
    layout = scene['fields']['layout']['value']
    layout['attention'] = ['face']
    layout['relations'] = []
    scene['fields']['framing']['value']['visible'] = ['face']
    scene['production']['blocking']['actors'] = {}
    scene['refs'] = [{'id': 'base', 'role': 'edit_base', 'path': 'synthetic.png'}]
    scene['production']['reference_edits'] = [
        {'ref_id': 'base', 'target': target, 'policy': policy, 'evidence': 'observed'}]
    return scene


def codes(scene):
    return {issue['code'] for issue in validate_reference_edits(scene)}


class ReferenceEditVisibilityTests(unittest.TestCase):
    def test_default_keep_cannot_be_removed_and_compile_fails(self):
        scene = scene_with_edit()
        before = deepcopy(scene)
        self.assertIn('REFERENCE_EDIT_VISIBILITY_CONFLICT', codes(scene))
        self.assertFalse(validate_scene(scene, strict=True)['ok'])
        self.assertFalse(compile_scene(scene)['ok'])
        self.assertEqual(scene, before)

    def test_explicitly_optional_unreferenced_anchor_may_be_removed(self):
        scene = scene_with_edit()
        scene['fields']['layout']['value']['anchors'][1]['keep'] = False
        self.assertEqual(codes(scene), set())
        self.assertTrue(validate_scene(scene, strict=True)['ok'])

    def test_attention_relation_gaze_clearance_crop_keep_and_crop_whitelist(self):
        for kind in ('attention', 'relation', 'gaze', 'clearance', 'crop_keep', 'crop_whitelist'):
            with self.subTest(kind=kind):
                scene = scene_with_edit()
                layout = scene['fields']['layout']['value']
                layout['anchors'][1]['keep'] = False
                if kind == 'attention': layout['attention'].append('umbrella')
                elif kind == 'relation': layout['relations'] = [{'kind':'left_of','a':'face','b':'umbrella'}]
                elif kind == 'gaze': layout['controls'] = {'bindings':{'umbrella':'object:umbrella'},'gaze':[{'actor':'a','origin':'face','target':'object:umbrella','anchor':'umbrella'}]}
                elif kind == 'clearance': layout['controls'] = {'outline_clearance':[{'a':'face','b':'umbrella','min_gap':.01}]}
                elif kind == 'crop_keep': layout['controls'] = {'crop':{'keep':['umbrella']}}
                else: layout['controls'] = {'crop':{'allow_crop':['shelf']}}
                self.assertIn('REFERENCE_EDIT_VISIBILITY_CONFLICT', codes(scene))

    def test_bound_object_and_anchor_visibility_are_resolved_both_directions(self):
        for target, visible in (('object:umbrella','anchor:umbrella'), ('anchor:umbrella','object:umbrella')):
            with self.subTest(target=target):
                scene = scene_with_edit(target)
                layout = scene['fields']['layout']['value']
                layout['anchors'][1]['keep'] = False
                layout['controls'] = {'bindings':{'umbrella':'object:umbrella'}}
                scene['fields']['framing']['value']['visible'].append(visible)
                self.assertIn('REFERENCE_EDIT_VISIBILITY_CONFLICT', codes(scene))

    def test_preserve_bound_anchor_conflicts_with_entity_exclusion(self):
        scene = scene_with_edit(policy='preserve')
        layout = scene['fields']['layout']['value']
        layout['anchors'][1]['keep'] = False
        layout['controls'] = {'bindings':{'umbrella':'object:umbrella'}}
        scene['fields']['framing']['value']['excluded'].append('object:umbrella')
        self.assertIn('REFERENCE_EDIT_VISIBILITY_CONFLICT', codes(scene))

    def test_required_object_binding_cannot_be_removed(self):
        scene = scene_with_edit('object:umbrella')
        scene['fields']['layout']['value']['controls'] = {'bindings':{'umbrella':'object:umbrella'}}
        self.assertIn('REFERENCE_EDIT_VISIBILITY_CONFLICT', codes(scene))

    def test_reflection_is_not_direct_object_visibility(self):
        scene = scene_with_edit('object:umbrella')
        scene['fields']['layout']['value']['controls'] = {'bindings':{'umbrella':'reflection:object:umbrella'}}
        self.assertEqual(codes(scene), set())

    def test_explicit_hand_and_support_require_actual_object(self):
        for actor in ({'hands':{'left':'object:umbrella'}}, {'support':{'target':'object:umbrella','weight':'both'}}):
            with self.subTest(actor=actor):
                scene = scene_with_edit('object:umbrella')
                scene['production']['blocking']['actors'] = {'a':actor}
                if 'support' in actor:
                    scene['production']['blocking']['objects']['umbrella']['kind'] = 'support'
                self.assertIn('REFERENCE_EDIT_REQUIRED_ENTITY_CONFLICT', codes(scene))

    def test_inventory_only_does_not_require_object(self):
        scene = scene_with_edit('object:backup')
        self.assertEqual(codes(scene), set())

    def test_plain_text_and_invalid_shapes_do_not_infer_or_crash(self):
        scene = scene_with_edit('object:backup')
        scene['fields']['scene']['value'] = '备用伞必须可见'
        scene['fields']['layout']['value']['controls'] = {'gaze':[None,{'origin':[]}], 'crop':{'keep':[{}]}}
        self.assertEqual(codes(scene), set())

class ReferenceEditIdentityPolicyTests(unittest.TestCase):
    def test_parent_identity_lock_protects_visual_leaf(self):
        scene = scene_with_edit('field:subjects.a.hair_color', 'change')
        scene['fields']['subjects.a.hair_color'] = {'status':'specified', 'value':'深棕'}
        scene['fields']['subjects.a.hair']['locked'] = True
        self.assertIn('REFERENCE_EDIT_LOCK_CONFLICT', codes(scene))

    def test_leaf_lock_protects_broad_edit(self):
        scene = scene_with_edit('field:subjects.a.hair', 'change')
        scene['fields']['subjects.a.hair_color'] = {'status':'specified', 'value':'深棕', 'locked':True}
        self.assertIn('REFERENCE_EDIT_LOCK_CONFLICT', codes(scene))

    def test_cast_policy_protects_face_but_approved_hair_remains_editable(self):
        scene = scene_with_edit('field:subjects.a.skin_tone', 'change')
        scene['fields']['subjects.a.skin_tone'] = {'status':'specified', 'value':'浅暖底色'}
        scene['production']['cast'] = {'a':{'id':'person-a', 'revision':1, 'face':'椭圆脸', 'hair':'深棕长发', 'fixed':['face'], 'approved_changes':['hair']}}
        self.assertIn('REFERENCE_EDIT_LOCK_CONFLICT', codes(scene))
        scene['production']['reference_edits'][0]['target'] = 'field:subjects.a.hair'
        self.assertNotIn('REFERENCE_EDIT_LOCK_CONFLICT', codes(scene))

class ReferenceEditPublicCliTests(unittest.TestCase):
    def assert_cli_policy(self, scene, *, blocked=False):
        result = subprocess.run([sys.executable, '-B', '-m', 'ds', 'validate', '-', '--strict', '--json'],
                                input=json.dumps(scene), text=True, capture_output=True,
                                cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(result.returncode, 2 if blocked else 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(blocked, 'REFERENCE_EDIT_LOCK_CONFLICT' in {i['code'] for i in report['issues']})

    def test_coherence_fixed_policy_is_preserved_through_strict_cli_boundary(self):
        scene = scene_with_edit('field:palette', 'change')
        scene['coherence'] = {'fixed': {'palette': deepcopy(scene['fields']['palette']['value'])}}
        self.assert_cli_policy(scene, blocked=True)

    def test_cast_fixed_features_protect_broad_reference_edit(self):
        for axis, feature, value in (('appearance', 'face', '椭圆脸'),
                                     ('appearance', 'body', '肩背匀称'),
                                     ('appearance', 'marks', '鼻梁雀斑'),
                                     ('hair', 'hair', '深棕长发')):
            for policy in ('change', 'remove', 'preserve'):
                with self.subTest(axis=axis, feature=feature, policy=policy):
                    scene = scene_with_edit(f'field:subjects.a.{axis}', policy)
                    scene['production']['cast'] = {
                        'a': {'id': 'person-a', 'revision': 1, feature: value, 'fixed': [feature]}}
                    self.assert_cli_policy(scene, blocked=policy != 'preserve')

    def test_broad_ref_edit_keeps_cast_approval_and_transient_axes_independent(self):
        for axis, blocked in (('appearance', True), ('hair', False), ('expression', False), ('physiology', False)):
            with self.subTest(axis=axis):
                scene = scene_with_edit(f'field:subjects.a.{axis}', 'change')
                scene['fields']['subjects.a.physiology'] = {'status': 'specified', 'value': '鼻翼轻张'}
                scene['production']['cast'] = {
                    'a': {'id': 'person-a', 'revision': 1, 'face': '椭圆脸', 'hair': '深棕长发',
                          'approved_changes': ['hair']}}
                self.assert_cli_policy(scene, blocked=blocked)
