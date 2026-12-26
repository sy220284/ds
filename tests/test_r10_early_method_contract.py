"""Early Atlas recipes: semantic constraints, geometry and real CLI linkage."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.methods import MethodError, load_methods, render_method
from ds.method_application import apply_method
from ds.adaptive_recommendations import recommend_parameters
from ds.core.domain_errors import OperationError

ROOT = Path(__file__).resolve().parents[1]


class EarlyMethodContracts(unittest.TestCase):
    # Distinctness is an author binding constraint, not a claim that related
    # text can be identified from an image or arbitrary prose.
    DISTINCT_ROLES = [
        ('atl-01-0d5b8076f24c', 'near_element', 'far_element'),
        ('atl-04-75612c4f7aa2', 'vertex_subject', 'opposite_pair'),
        ('atl-06-5f3b9a77454d', 'warm_hue', 'cool_hue'),
        ('atl-06-ae49eeb600de', 'base_hues', 'accent_hue'),
        ('atl-08-af21624133c6', 'occluder', 'behind'),
        ('atl-08-b2bc0027c07e', 'near_object', 'far_object'),
        ('atl-08-b9848fbb764d', 'near_anchor', 'middle_anchor'),
        ('atl-08-b9848fbb764d', 'near_anchor', 'far_anchor'),
        ('atl-08-b9848fbb764d', 'middle_anchor', 'far_anchor'),
        ('atl-09-f7da3ca3119d', 'nearest', 'farthest'),
        ('atl-10-3282b86b994b', 'flow', 'fixed'),
        ('atl-10-41f985967b2d', 'fixed', 'moving'),
        ('atl-12-397b6433984f', 'raised', 'thin'),
    ]

    def test_exact_duplicate_roles_fail_at_render_even_without_scene(self):
        for identity, left, right in self.DISTINCT_ROLES:
            with self.subTest(identity=identity, left=left, right=right):
                with self.assertRaises(MethodError) as caught:
                    render_method(identity, {left: '同一对象', right: '同一对象'})
                self.assertEqual(caught.exception.code, 'CONSTRAINT_FAILED')
                self.assertTrue(render_method(identity)['instruction'])

    def test_fixed_and_choice_specific_actor_requirements(self):
        self.assertEqual(render_method('atl-03-d32307c01fe0')['requirements']['min_actors'], 2)
        self.assertEqual(render_method('atl-02-9f5579e35c8b',
            {'gesture_relation': '两人手势之间留出空隙'})['requirements']['min_actors'], 2)
        self.assertEqual(render_method('atl-02-9f5579e35c8b')['requirements']['min_actors'], 1)
        self.assertEqual(render_method('atl-04-cf9e3946d821')['requirements']['min_actors'], 1)

    def test_aperture_is_one_linked_fact_not_overlapping_focus_prose(self):
        for identity, aperture in [
            ('atl-09-0f28f84a423f', 8),
            ('atl-09-c0cf259a2251', 2),
            ('atl-09-dbcba200bb1b', 11),
        ]:
            with self.subTest(identity=identity):
                r = render_method(identity, {'aperture': aperture})
                self.assertEqual(r['writes'], {'camera.aperture': aperture})
                before = json.loads((ROOT / 'examples/03-product.json').read_text())
                snapshot = deepcopy(before)
                after = apply_method(before, r, subject=None, append=False)
                self.assertEqual(after['fields']['camera.aperture']['value'], aperture)
                self.assertEqual(before, snapshot)
                before['fields']['camera.aperture'] = {'status': 'specified', 'value': 3, 'locked': True}
                snapshot = deepcopy(before)
                with self.assertRaises(OperationError):
                    apply_method(before, r, subject=None, append=False)
                self.assertEqual(before, snapshot)

    def test_composite_smile_release_keeps_original_gaze_and_does_not_invent_object(self):
        identity = 'atl-17-e21e03f2006b'
        r = render_method(identity)
        self.assertNotIn('next_focus', r['parameters'])
        self.assertNotIn('杯沿', r['instruction'])
        self.assertNotIn('视线已经移到', r['instruction'])
        self.assertIn('面颊', r['instruction'])
        self.assertIn('下颌', r['instruction'])
        with self.assertRaises(MethodError) as e:
            render_method(identity, {'next_focus': '新物件'})
        self.assertEqual(e.exception.code, 'UNKNOWN_PARAMETER')
        before=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        gaze=deepcopy(before['fields']['subjects.a.gaze'])
        after=apply_method(before,r,subject='a',append=False)
        self.assertEqual(after['fields']['subjects.a.gaze'],gaze)
        self.assertNotIn('杯沿',after['fields']['subjects.a.expression']['value'])

    def test_retire_redundant_crop_and_mirror_choices_keep_distinct_values(self):
        cases = [
            ('atl-02-48403ac293d7', 'lower_boundary', '小腿中上段', '膝盖以下的胫骨上段'),
            ('atl-01-de52e9d01f4b', 'lower_crop', '锁骨以下少许', '肩部以下少许'),
            ('atl-03-67d11c1aeedb', 'mirror_boundary', '让反射与实体由镜缘分开', '保留窄镜边'),
            ('atl-04-82cdb3b49e65', 'balance', '重复形状相等、亮度只轻微不同', '形状、轮廓和明暗都接近'),
        ]
        catalog = load_methods()
        for identity, param, removed, canonical in cases:
            with self.subTest(identity=identity, param=param):
                self.assertNotIn(removed, catalog[identity]['params'][param]['choices'])
                self.assertIn(canonical, catalog[identity]['params'][param]['choices'])
                with self.assertRaises(MethodError) as caught:
                    render_method(identity, {param: removed})
                self.assertEqual(caught.exception.code, 'INVALID_PARAMETER_CHOICE')
                self.assertTrue(render_method(identity, {param: canonical})['instruction'])
        self.assertIn('镜缘', render_method('atl-03-67d11c1aeedb')['instruction'])


if __name__ == '__main__':
    unittest.main()
