"""Exercise a two-person *single image* from authored spec to revision and round."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_frame_recipes import example, OTS
from test_compiler import field
from test_method_cli import run


def two_person_scene():
    scene, params = example(OTS)
    scene['goal'] = '两位成年旅人的单张独立场景'
    scene['fields']['composition'] = field('门边两人分别站稳，画面整体清晰')
    scene['fields']['framing'] = field('完整场景')
    scene['fields']['camera.angle'] = field('原有平视角度')
    block = scene['production']['blocking']
    block['objects'] = {
        'case': {'kind': 'prop', 'label': '木盒'},
        'left-handle': {'kind': 'prop', 'label': '木盒左把手', 'part_of': 'object:case'},
        'right-handle': {'kind': 'prop', 'label': '木盒右把手', 'part_of': 'object:case'},
    }
    block['actors'] = {'a': {'hands': {'left': 'object:left-handle'}},
                       'b': {'hands': {'right': 'object:right-handle'}}}
    block['shared_holds'] = [{'object': 'object:case', 'grips': [
        {'actor': 'a', 'hand': 'left', 'part': 'object:left-handle'},
        {'actor': 'b', 'hand': 'right', 'part': 'object:right-handle'},
    ]}]
    return scene, params


class PeopleSingleFrameJourneyTests(unittest.TestCase):
    def cli(self, scene, *args):
        code, out = run(*args, '--json', data=json.dumps(scene, ensure_ascii=False))
        self.assertEqual(code, 0, out)
        return out

    def compile_all(self, scene):
        self.cli(scene, 'validate', '-', '--strict')
        for style in ('full', 'compact', 'legacy'):
            out = self.cli(scene, 'compile', '-', '--delivery', '--prompt-style', style)
            self.assertNotIn('shots', out)
            self.assertNotIn('scenes', out)
            self.assertEqual(out['scene'], scene)
            yield out['prompt']

    def test_shared_hands_partial_and_offscreen_keep_correct_ownership(self):
        scene, _ = two_person_scene()
        original = deepcopy(scene)
        for prompt in self.compile_all(scene):
            self.assertIn('青衣旅人的左手握住木盒左把手', prompt)
            self.assertIn('灰衣向导的右手握住木盒右把手', prompt)
        hands = deepcopy(scene)
        hands['fields']['framing'] = field({'subject_visibility': {
            'a': {'mode': 'partial', 'parts': ['left_hand']},
            'b': {'mode': 'partial', 'parts': ['right_hand']}}})
        for prompt in self.compile_all(hands):
            self.assertIn('共同持稳', prompt)
            self.assertIn('木盒左把手', prompt)
            self.assertIn('木盒右把手', prompt)
            self.assertNotIn('FACE-', prompt)
            self.assertNotIn('全身衣裙鞋', prompt)
        hands['fields']['framing']['value']['subject_visibility']['a'] = {'mode': 'offscreen'}
        for prompt in self.compile_all(hands):
            self.assertNotIn('共同持稳', prompt)
            self.assertNotIn('木盒左把手', prompt)
            self.assertIn('木盒右把手', prompt)
        self.assertEqual(scene, original)

    def test_over_shoulder_revision_and_new_round_preserve_single_frame_contract(self):
        scene, params = two_person_scene()
        original = deepcopy(scene)
        with tempfile.TemporaryDirectory() as folder:
            param_file = Path(folder) / 'params.json'
            changes = Path(folder) / 'changes.json'
            param_file.write_text(json.dumps(params), encoding='utf-8')
            args = ('frame-recipe', 'apply', '-', OTS, '--params', str(param_file),
                    '--replace', 'composition', '--replace', 'framing', '--replace', 'camera.angle')
            framed = self.cli(scene, *args)
            for prompt in self.compile_all(framed):
                self.assertIn('FACE-B', prompt)
                self.assertNotIn('FACE-A', prompt)
                self.assertNotIn('全身衣裙鞋', prompt)
                self.assertNotIn('共同持稳', prompt)
                self.assertIn('A-SHOULDER', prompt)
                self.assertIn('B-SHOULDER', prompt)
            changes.write_text(json.dumps({'subjects.b.expression': '听懂后舒展眉眼，轻轻一笑'}), encoding='utf-8')
            revised = self.cli(framed, 'revise', '-', '--changes', str(changes))
            for key, value in framed['fields'].items():
                if key != 'subjects.b.expression':
                    self.assertEqual(revised['fields'][key], value)
            for prompt in self.compile_all(revised):
                self.assertIn('听懂后舒展眉眼', prompt)
                self.assertIn('FACE-B', prompt)
            changes.write_text(json.dumps({'subjects.b.appearance': '新一轮明确指定的成年人物外貌'}), encoding='utf-8')
            code, rejected = run('revise', '-', '--changes', str(changes), '--json', data=json.dumps(revised))
            self.assertEqual(code, 2, rejected)
            new_round = self.cli(revised, 'round', '-', '--goal', '新场景使用明确指定的新外貌', '--changes', str(changes))
            self.assertFalse(any(value.get('locked') for value in new_round['fields'].values()))
            self.assertEqual(new_round['production']['blocking'], original['production']['blocking'])
            for prompt in self.compile_all(new_round):
                self.assertIn('新一轮明确指定', prompt)
                self.assertNotIn('FACE-B', prompt)
                self.assertNotIn('FACE-A', prompt)
        self.assertEqual(scene, original)
