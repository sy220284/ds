"""Explicit locks apply to resolved visual facts, not just their storage path."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.compiler import compile_scene
from ds.identity_contract import audit_identity
from ds.production import apply_production_patch, production_series_audit
from ds.reference_edit import validate_reference_edits
from ds.workflow import WorkflowError
from test_method_cli import run

BASE = Path(__file__).resolve().parents[1] / 'examples' / '00-portrait-single.json'

def spec():
    return json.loads(BASE.read_text(encoding='utf-8'))


def wardrobe():
    scene = spec()
    scene['fields']['subjects.a.clothing']['locked'] = True
    scene['production'] = {'look': {
        'palette': {'shirt-blue': {'color': '蓝灰色', 'role': 'dominant'},
                    'background': {'color': '绿', 'role': 'accent'}},
        'subjects': {'a': {'garments': [{'id': 'shirt', 'region': '上身',
                       'cut': '衬衣', 'colors': {'衣身': 'shirt-blue'}}]}}}}
    return scene


def identity(role='identity'):
    scene = spec()
    scene['fields']['subjects.a.appearance']['locked'] = True
    scene['refs'] = [{'id': 'face-ref', 'role': role, 'subject': 'a', 'path': 'synthetic.png'}]
    scene['production'] = {
        'cast': {'a': {'id': 'person-a', 'revision': 1, 'face': '椭圆脸', 'fixed': ['face']}},
        'reference_bindings': [{'ref_id': 'face-ref', 'parts': ['face'],
                                'regions': {'face': [.1, .1, .4, .4]}}],
    }
    return scene


def crop_patch(scene):
    patch = {'reference_bindings': deepcopy(scene['production']['reference_bindings'])}
    patch['reference_bindings'][0]['regions']['face'] = [.5, .5, .4, .4]
    return patch


def cli_series(base, beat, variation=None):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'beats.json'
        data = {'beats': [dict(id='one', purpose='同一角色', **beat)]}
        if variation is not None:
            data['variation'] = variation
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return run('series-plan', '-', '--beats', str(path), '--json', data=json.dumps(base))


class ResolvedWardrobeLockTests(unittest.TestCase):
    def test_referenced_color_change_is_rejected_by_production_revision_and_series_audit(self):
        base = wardrobe()
        change = deepcopy(base)
        change['production']['look']['palette']['shirt-blue']['color'] = '鲜红色'
        patch = {'look': change['production']['look']}
        self.assertTrue(compile_scene(change)['ok'])  # Each isolated scene is valid.
        with self.assertRaises(WorkflowError):
            apply_production_patch(base, patch)
        self.assertFalse(production_series_audit([change], baseline=base)['ok'])

    def test_variation_allow_cannot_authorize_recoloring_a_locked_garment(self):
        base = wardrobe()
        look = deepcopy(base['production']['look'])
        look['palette']['shirt-blue']['color'] = '鲜红色'
        code, result = cli_series(base, {'production': {'look': look}},
            {'must_lock': ['subjects.a.clothing'],
             'allow': ['production.look.palette.shirt-blue.color'], 'max_changed_axes': 1})
        self.assertEqual(code, 2, result)
        self.assertEqual(result['error']['code'], 'variation_lock_conflict')
        self.assertNotIn('shots', result)

    def test_background_color_and_garment_motion_do_not_change_locked_wardrobe(self):
        base = wardrobe()
        look = deepcopy(base['production']['look'])
        look['palette']['background']['color'] = '暖灰'
        look['subjects']['a']['garments'][0]['motion'] = '抬手时衣袖形成褶'
        self.assertEqual(apply_production_patch(base, {'look':look})['production']['look'], look)
        code, result = cli_series(base, {'production': {'look': look}})
        self.assertEqual(code, 0, result)


class ResolvedReferenceLockTests(unittest.TestCase):
    def test_cli_revision_rejects_protected_crop(self):
        base = identity('edit_base')
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'patch.json'
            path.write_text(json.dumps(crop_patch(base)), encoding='utf-8')
            code, result = run('revise', '-', '--production', str(path), '--json', data=json.dumps(base))
        self.assertEqual(code, 2, result)
        self.assertEqual(result['error']['code'], 'locked_production_identity')

    def test_fixed_face_region_change_or_removal_is_not_a_separate_permission(self):
        for role in ('identity', 'edit_base', 'other'):
            base = identity(role)
            for policy in ('change', 'remove', 'preserve'):
                with self.subTest(role=role, policy=policy):
                    scene = deepcopy(base)
                    scene['production']['reference_edits'] = [{
                        'ref_id': 'face-ref', 'target': 'region:face', 'policy':policy, 'evidence':'observed'}]
                    codes = {i['code'] for i in validate_reference_edits(scene)}
                    self.assertEqual('REFERENCE_EDIT_LOCK_CONFLICT' in codes, policy != 'preserve')
                    code, result = run('compile', '-', '--json', data=json.dumps(scene))
                    self.assertEqual(code, 0 if policy == 'preserve' else 2, result)

    def test_fixed_reference_crop_is_protected_in_same_round_revision_and_series_regardless_of_container_role(self):
        for role in ('identity', 'edit_base', 'other'):
            with self.subTest(role=role):
                base = identity(role)
                patch = crop_patch(base)
                after = deepcopy(base); after['production'].update(patch)
                self.assertIn('IDENTITY_REFERENCE_DRIFT', {i['code'] for i in audit_identity(base,[after])})
                with self.assertRaises(WorkflowError):
                    apply_production_patch(base, patch)
                code, result = cli_series(base, {'production':patch})
                self.assertEqual(code, 2, result)
                self.assertNotIn('shots', result)

    def test_edit_base_background_crop_can_change_without_losing_fixed_face_crop(self):
        base = identity('edit_base')
        binding = base['production']['reference_bindings'][0]
        binding['parts'].append('background'); binding['regions']['background'] = [0,0,1,1]
        patch = {'reference_bindings':deepcopy([binding])}
        patch['reference_bindings'][0]['regions']['background'] = [.1,.1,.8,.8]
        updated = apply_production_patch(base, patch)
        self.assertEqual(audit_identity(base,[updated]), [])
        updated['production']['reference_edits'] = [{'ref_id':'face-ref','target':'region:background',
                                    'policy':'change','evidence':'observed'}]
        self.assertTrue(compile_scene(updated)['ok'])

    def test_expression_reference_does_not_lock_a_transient_expression_crop(self):
        base = identity()
        base['refs'].append({'id':'expr-ref','role':'expression','subject':'a'})
        base['production']['reference_bindings'].append({'ref_id':'expr-ref','parts':['mouth'],
                'regions':{'mouth':[.1,.1,.2,.2]}})
        patch = {'reference_bindings':deepcopy(base['production']['reference_bindings'])}
        patch['reference_bindings'][1]['regions']['mouth'] = [.4,.4,.2,.2]
        after = apply_production_patch(base,patch)
        self.assertEqual(audit_identity(base,[after]), [])
        after['production']['reference_edits'] = [{'ref_id':'expr-ref','target':'region:mouth',
                'policy':'change','evidence':'observed'}]
        self.assertTrue(compile_scene(after)['ok'])

    def test_field_only_appearance_lock_also_protects_explicit_face_reference(self):
        base = identity('edit_base'); base['production'].pop('cast')
        after = deepcopy(base); after['production'].update(crop_patch(base))
        self.assertIn('IDENTITY_REFERENCE_DRIFT', {i['code'] for i in audit_identity(base,[after])})
