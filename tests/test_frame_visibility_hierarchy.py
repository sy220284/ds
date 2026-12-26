"""Required/excluded body groups agree with explicitly scoped subparts."""
import json
import unittest

from test_frame_visibility import fixture, field
from test_method_cli import run


class FrameVisibilityHierarchyTests(unittest.TestCase):
    def cli(self, scene, *args):
        return run(*args, '--json', data=json.dumps(scene, ensure_ascii=False))

    def test_excluded_parent_rejects_visible_child_without_prompt(self):
        for parts, excluded in ((['left_hand'], 'hands'), (['left_eye'], 'face'),
                                (['left_cuff'], 'clothing'), (['right_foot'], 'feet')):
            for nested in (False, True):
                scene = fixture()
                framing = {'subject_visibility': {'a': {'mode': 'partial', 'parts': parts}}}
                exclusions = {'excluded': [f'subjects.a.{excluded}']}
                framing.update({'controls': exclusions} if nested else exclusions)
                scene['fields']['framing'] = field(framing)
                code, validated = self.cli(scene, 'validate', '-', '--strict')
                self.assertEqual(code, 2, validated)
                for style in ('full', 'compact', 'legacy'):
                    code, out = self.cli(scene, 'compile', '-', '--delivery', '--prompt-style', style)
                    self.assertEqual(code, 2, (parts, excluded, style, out))
                    self.assertIsNone(out['prompt'])
                    self.assertEqual(out['prompt_blocks'], [])
                    self.assertIn('FRAME_VISIBILITY_CONFLICT', {i['code'] for i in out['issues']})

    def test_required_group_is_satisfied_by_all_explicit_children(self):
        for parts, group in ((['left_hand', 'right_hand'], 'hands'),
                             (['left_eye', 'right_eye'], 'eyes'),
                             (['left_cuff', 'right_cuff'], 'cuffs'),
                             (['left_foot', 'right_foot'], 'feet')):
            for nested in (False, True):
                scene = fixture()
                framing = {'subject_visibility': {'a': {'mode': 'partial', 'parts': parts}}}
                visible = {'visible': [f'subjects.a.{group}']}
                framing.update({'controls': visible} if nested else visible)
                scene['fields']['framing'] = field(framing)
                for style in ('full', 'compact', 'legacy'):
                    code, out = self.cli(scene, 'compile', '-', '--delivery', '--prompt-style', style)
                    self.assertEqual(code, 0, (parts, group, style, out))
                    self.assertEqual(out['scene'], scene)
                    self.assertNotIn('全身衣装甲', out['prompt'])
                    self.assertNotIn('身份甲', out['prompt'])

    def test_partial_group_still_needs_every_required_child(self):
        scene = fixture()
        scene['fields']['framing'] = field({'subject_visibility': {
            'a': {'mode': 'partial', 'parts': ['left_hand']}}, 'visible': ['subjects.a.hands']})
        code, out = self.cli(scene, 'compile', '-', '--delivery')
        self.assertEqual(code, 2, out)
        self.assertIsNone(out['prompt'])

    def test_known_subparts_do_not_imply_the_entire_face_or_outfit(self):
        for parts, required in ((['cuffs'], 'clothing'),
                                (['eyes', 'brows', 'nose', 'mouth'], 'face')):
            scene = fixture()
            scene['fields']['framing'] = field({'subject_visibility': {
                'a': {'mode': 'partial', 'parts': parts}},
                'visible': [f'subjects.a.{required}']})
            code, out = self.cli(scene, 'compile', '-', '--delivery')
            self.assertEqual(code, 2, out)
            self.assertIsNone(out['prompt'])

    def test_excluded_sibling_does_not_hide_present_child(self):
        scene = fixture()
        scene['fields']['framing'] = field({'subject_visibility': {
            'a': {'mode': 'partial', 'parts': ['left_hand']}},
            'visible': ['subjects.a.left_hand'], 'excluded': ['subjects.a.right_hand']})
        code, out = self.cli(scene, 'compile', '-', '--delivery')
        self.assertEqual(code, 0, out)
        self.assertIn('自然肤色甲', out['prompt'])
        self.assertNotIn('身份甲', out['prompt'])

class FrameVisibilityGazeRelationTests(unittest.TestCase):
    def test_visible_eyes_keep_global_gaze_target_without_hidden_actor_action(self):
        from copy import deepcopy
        scene = fixture()
        for path, item in list(scene['fields'].items()):
            if path.startswith('subjects.a.'):
                scene['fields'][path.replace('subjects.a.', 'subjects.b.')] = deepcopy(item)
        scene['fields']['subjects.a.gaze'] = field({'description': '等待回应'})
        scene['fields']['subjects.b.gaze'] = field({'description': '听见声音后抬眼'})
        scene['fields']['interaction'] = field({
            'participants': ['a', 'b'],
            'gaze_targets': {'a': 'subject:b', 'b': 'subject:a'},
            'description': '两人牵手走过门廊',
        })
        scene['fields']['framing'] = field({'subject_visibility': {
            'a': {'mode': 'offscreen'}, 'b': {'mode': 'partial', 'parts': ['eyes']}}})
        original = deepcopy(scene)
        for style in ('full', 'compact', 'legacy'):
            code, out = run('compile', '-', '--delivery', '--prompt-style', style, '--json',
                            data=json.dumps(scene, ensure_ascii=False))
            self.assertEqual(code, 0, out)
            self.assertIn('主体 b 看向画外主体 a', out['prompt'])
            self.assertNotIn('主体 b 看向主体 a', out['prompt'])
            if style == 'full':
                canonical = out['prompt']
            else:
                self.assertEqual(out['prompt'], canonical)
            self.assertNotIn('主体 a 看向主体 b', out['prompt'])
            self.assertNotIn('两人牵手走过门廊', out['prompt'])
            self.assertNotIn('身份甲', out['prompt'])
            self.assertEqual(out['scene'], original)
            self.assertTrue(out['frame_projection']['omitted'])

    def test_gaze_targets_without_visible_eyes_are_not_sent(self):
        scene = fixture()
        scene['fields']['interaction'] = field({'gaze_targets': {'a': 'camera:lens'}})
        scene['fields']['framing'] = field({'subject_visibility': {
            'a': {'mode': 'partial', 'parts': ['hands']}}})
        for style in ('full', 'compact', 'legacy'):
            code, out = run('compile', '-', '--delivery', '--prompt-style', style, '--json',
                            data=json.dumps(scene, ensure_ascii=False))
            self.assertEqual(code, 0, out)
            self.assertNotIn('看向镜头', out['prompt'])


if __name__ == '__main__':
    unittest.main()
