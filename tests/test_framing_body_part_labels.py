"""Model-facing framing uses owned part labels; the typed source stays intact."""
from copy import deepcopy
import json
import unittest

from test_frame_visibility import fixture, field
from test_method_cli import run


class FramingBodyPartLabelTests(unittest.TestCase):
    def test_owned_parts_are_readable_with_or_without_layout_controls(self):
        for layout_controls in (False, True):
            for nested in (False, True):
                scene = fixture()
                scene['production'] = {'cast': {'a': {'id': 'traveler-a', 'revision': 1, 'label': '蓝衣旅人'}}}
                lists = {'visible': ['subjects.a.left_hand', 'subject:a.face'],
                         'excluded': ['subjects.a.right_hand']}
                scene['fields']['framing'] = field({'description': '当前镜头', **({'controls': lists} if nested else lists)})
                if layout_controls:
                    scene['fields']['layout'] = field({'anchors': [
                        {'id': 'figure', 'label': '既有角色', 'subject': 'a', 'role': '主体',
                         'box': [.2, .2, .5, .6]}], 'controls': {'bindings': {'figure': 'subject:a'}}})
                original = deepcopy(scene)
                for style in ('full', 'compact', 'legacy'):
                    code, out = run('compile', '-', '--delivery', '--prompt-style', style, '--json', data=json.dumps(scene))
                    self.assertEqual(code, 0, out)
                    self.assertEqual(out['scene'], original)
                    self.assertIn('蓝衣旅人的左手', out['prompt'])
                    self.assertIn('蓝衣旅人的右手', out['prompt'])
                    self.assertIn('蓝衣旅人的面部', out['prompt'])
                    for raw in ('subjects.a.left_hand', 'subjects.a.right_hand', 'subject:a.face'):
                        self.assertNotIn(raw, out['prompt'])

    def test_alias_fallback_names_are_owned_and_free_prose_remains_verbatim(self):
        scene = fixture()
        scene['fields'] = {key.replace('subjects.a.', 'character.'): value for key, value in scene['fields'].items()}
        sentence = '作者说明 subjects.a.left_hand 是另一个例子的字段，并非本镜限制'
        scene['fields']['framing'] = field({'description': sentence, 'visible': ['character.left_hand', 'subject:main.face', '已写好的窗沿']})
        for style in ('full', 'compact', 'legacy'):
            code, out = run('compile', '-', '--delivery', '--prompt-style', style, '--json', data=json.dumps(scene))
            self.assertEqual(code, 0, out)
            self.assertIn('人物 main的左手', out['prompt'])
            self.assertIn('人物 main的面部', out['prompt'])
            self.assertIn(sentence, out['prompt'])
            self.assertIn('已写好的窗沿', out['prompt'])
            self.assertEqual(out['scene'], scene)


if __name__ == '__main__':
    unittest.main()
