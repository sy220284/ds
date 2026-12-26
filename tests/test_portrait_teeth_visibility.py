"""Single-portrait facial selections must produce one coherent visible smile."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.assets import AssetError, apply_assets
from ds.compiler import validate_scene
from ds.face_guards import validate_face_guards

ROOT = Path(__file__).resolve().parents[1]
CODE = "FACE_TEETH_VISIBILITY_CONFLICT"


def portrait():
    return json.loads((ROOT / 'examples/00-portrait-single.json').read_text(encoding='utf-8'))


def entry(value, status='specified'):
    return {'status': status, 'value': value}


class PortraitTeethVisibility(unittest.TestCase):
    def test_opposite_explicit_teeth_visibility_is_a_same_actor_conflict(self):
        for first, second in (('expression', 'mouth_expression'), ('mouth_expression', 'expression')):
            with self.subTest(first=first, second=second):
                scene = portrait()
                scene['fields']['subjects.a.' + first] = entry({'teeth_visible': False})
                scene['fields']['subjects.a.' + second] = entry({'teeth_visible': True})
                before = deepcopy(scene)
                report = validate_scene(scene, strict=True)
                self.assertFalse(report['ok'])
                issues = [r for r in report['issues'] if r['code'] == CODE]
                self.assertEqual(len(issues), 1)
                self.assertEqual({issues[0]['path'], *issues[0]['related_paths']}, {
                    'subjects.a.' + first + '.teeth_visible', 'subjects.a.' + second + '.teeth_visible',
                })
                self.assertEqual(scene, before)

    def test_real_positive_expression_and_mouth_assets_fail_atomically(self):
        scene = portrait()
        before = deepcopy(scene)
        with self.assertRaises(AssetError) as caught:
            apply_assets(scene, [
                {'id': 'emotion-beat-anticipation-answer', 'subject': 'a'},
                {'id': 'mouth-motion-teeth-tiny', 'subject': 'a'},
            ])
        self.assertEqual(caught.exception.code, 'asset_invalid_output')
        self.assertIn(CODE, [i['code'] for i in caught.exception.details['issues']])
        self.assertEqual(scene, before)

    def test_absent_inactive_and_different_actor_values_are_not_conflicts(self):
        scene = portrait()
        scene['fields']['subjects.a.expression'] = entry({'teeth_visible': False})
        scene['fields']['subjects.b.mouth_expression'] = entry({'teeth_visible': True})
        self.assertEqual(validate_face_guards(scene['fields']), [])
        for status in ('unknown', 'not_applicable'):
            scene['fields']['subjects.a.mouth_expression'] = entry({'teeth_visible': True}, status)
            self.assertEqual(validate_face_guards(scene['fields']), [])
        scene['fields']['subjects.a.mouth_expression'] = entry({'state': 'parted'})
        self.assertEqual(validate_face_guards(scene['fields']), [])
        scene['fields']['subjects.a.mouth_expression'] = entry({'teeth_visible': False})
        self.assertEqual(validate_face_guards(scene['fields']), [])

    def test_character_alias_uses_same_visibility_rule(self):
        scene = portrait()
        scene['fields'] = {p.replace('subjects.a.', 'character.'): v for p, v in scene['fields'].items()}
        scene['fields']['character.expression'] = entry({'teeth_visible': False})
        scene['fields']['character.mouth_expression'] = entry({'teeth_visible': True})
        self.assertIn(CODE, [i['code'] for i in validate_face_guards(scene['fields'])])

    def test_compile_styles_emit_no_partial_prompt_for_conflicting_teeth(self):
        scene = portrait()
        scene['fields']['subjects.a.expression'] = entry({'mouth': 'smile', 'teeth_visible': False})
        scene['fields']['subjects.a.mouth_expression'] = entry({'state': 'parted', 'teeth_visible': True})
        for style in ('full', 'compact', 'legacy'):
            with self.subTest(style=style):
                run = subprocess.run([sys.executable, '-m', 'ds', 'compile', '-',
                                      '--prompt-style', style, '--json'], input=json.dumps(scene),
                                     text=True, capture_output=True, cwd=ROOT)
                result = json.loads(run.stdout)
                self.assertEqual(run.returncode, 2, result)
                self.assertIsNone(result['prompt'])
                self.assertIn(CODE, [i['code'] for i in result['issues']])

    def test_typed_smile_projects_readable_visible_facts(self):
        scene = portrait()
        scene['fields']['subjects.a.mouth_expression'] = entry({
            'description': '笑容自然展开', 'smile_intensity': 'subtle', 'smile_phase': 'emerging', 'teeth_visible': False,
        })
        for style in ('full', 'compact', 'legacy'):
            with self.subTest(style=style):
                run = subprocess.run([sys.executable, '-m', 'ds', 'compile', '-',
                                      '--prompt-style', style, '--json'], input=json.dumps(scene),
                                     text=True, capture_output=True, cwd=ROOT)
                result = json.loads(run.stdout)
                self.assertEqual(run.returncode, 0, result)
                self.assertIn('笑容自然展开', result['prompt'])
                self.assertIn('浅笑', result['prompt'])
                self.assertIn('不露齿', result['prompt'])
                self.assertNotIn('teeth_visible', result['prompt'])

    def test_invalid_typed_smile_bool_or_enum_is_rejected(self):
        for value in ({'teeth_visible': 'false'}, {'state': 'unknown'}, {'smile_intensity': 'unknown'}):
            with self.subTest(value=value):
                scene = portrait()
                scene['fields']['subjects.a.mouth_expression'] = entry(value)
                result = validate_scene(scene)
                self.assertFalse(result['ok'])
                self.assertIn('FACE_INVALID_VALUE', [i['code'] for i in result['issues']])


if __name__ == '__main__':
    unittest.main()
