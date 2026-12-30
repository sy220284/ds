"""Side-light mechanism and quality follow the actually visible receiver."""
import unittest
from copy import deepcopy

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.visual_director import build_visual_director


class VisibleLightReceiversTests(unittest.TestCase):
    def _scene(self, brief):
        result = create_portraits(brief, count=1)
        self.assertEqual('ready', result['delivery_status'], result['questions'])
        option = result['options'][0]
        self.assertTrue(compile_scene(option['scene'], delivery=True)['ok'])
        return option

    def _light_rows(self, scene):
        return [r for r in build_visual_director(scene)['relations']
                if r['status'] == 'ready' and r['id'].startswith('light.')]

    def test_profile_closeup_needs_face_shape_not_two_cheek_recipe(self):
        for mode in ('硬侧光', '左侧光和硬侧光', '右侧光与硬侧光'):
            with self.subTest(mode=mode):
                option = self._scene(f'女生在旧建筑走廊，面部特写，侧脸，{mode}')
                rows = self._light_rows(option['scene'])
                self.assertEqual(1, len(rows), rows)
                cue = rows[0]['cue']
                self.assertIn('可见侧脸', cue)
                self.assertIn('阴影边界清晰', cue)
                self.assertNotIn('两颊', cue)
                self.assertNotIn('三角亮面', cue)
                self.assertNotIn('肩线', cue)
                self.assertIn(cue, option['prompt'])
                self.assertIn(mode, option['prompt'])

    def test_profile_and_torso_share_one_light_direction_when_both_visible(self):
        option = self._scene('女生在陶艺工作室，半身，侧脸，眼睛看向陶杯，左侧光和硬侧光')
        rows = self._light_rows(option['scene'])
        self.assertEqual(1, len(rows), rows)
        cue = rows[0]['cue']
        for phrase in ('可见侧脸', '肩线', '同一光向', '阴影边界清晰'):
            self.assertIn(phrase, cue)
        self.assertEqual(1, cue.count('阴影边界清晰'))
        self.assertIn(cue, option['prompt'])

    def test_side_light_combination_reaches_visible_body_without_face(self):
        option = self._scene('女生在老建筑走廊，全身，背对镜头，左侧光和硬侧光')
        rows = self._light_rows(option['scene'])
        self.assertEqual(1, len(rows), rows)
        self.assertIn('肩线', rows[0]['cue'])
        self.assertIn('阴影边界清晰', rows[0]['cue'])
        self.assertNotIn('面部', rows[0]['cue'])
        self.assertIn(rows[0]['cue'], option['prompt'])

    def test_local_receiver_or_incompatible_recipe_does_not_borrow_profile(self):
        option = self._scene('女生在旧建筑走廊，面部特写，侧脸，硬侧光')
        scene = option['scene']
        for mode in ('伦勃朗光', '左侧光和右侧光', '硬侧光，主光只照墙面'):
            with self.subTest(mode=mode):
                edited = deepcopy(scene)
                edited['fields']['light']['value'] = mode
                self.assertFalse(self._light_rows(edited))

    def test_profile_keeps_independent_visible_rim_recipe(self):
        for mode in ('逆光轮廓', '左侧逆光'):
            with self.subTest(mode=mode):
                option = self._scene(f'女生在旧建筑走廊，半身，侧脸，{mode}')
                rows = self._light_rows(option['scene'])
                self.assertEqual(['light.rim'], [row['id'] for row in rows])
                self.assertIn('发梢和肩头', rows[0]['cue'])
