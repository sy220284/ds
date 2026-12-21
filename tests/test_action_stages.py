"""Typed same-instant action checks; underlying prose remains authored."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


def stage(phase, target='umbrella', **extra):
    return {'action': 'umbrella_close', 'phase': phase, 'target': f'object:{target}', **extra}


def field(value, status='specified'):
    return {'value': value, 'status': status}


def base():
    scene = json.loads((ROOT / 'examples/01-portrait.json').read_text(encoding='utf-8'))
    scene['goal'] = '街市雨停后，捕捉明确的收伞瞬间。'
    scene['production'] = {'blocking': {'objects': {
        'umbrella': {'kind': 'prop', 'label': '雨伞'},
        'guest-umbrella': {'kind': 'prop', 'label': '客人的雨伞'},
    }, 'actors': {}}}
    return scene


def compile_(scene, *args):
    return run('compile', '-', *args, '--json', data=json.dumps(scene, ensure_ascii=False))


class ActionStages(unittest.TestCase):
    def test_explicit_frame_close_conflicts_with_already_closed_strap_action(self):
        scene = base()
        scene['production']['blocking']['frame_action'] = stage('collapse', subject='a')
        scene['fields']['subjects.a.action'] = field({
            'description': '另一只手把束带绕上已经合拢的伞。', 'action_stage': stage('fasten_strap')})
        code, result = compile_(scene)
        self.assertEqual(code, 2, result)
        self.assertIsNone(result['prompt'])
        self.assertFalse(result['ok'])
        conflicts = [x for x in result['issues'] if x['code'] == 'ACTION_STAGE_CONFLICT']
        self.assertEqual(len(conflicts), 1, result)
        self.assertEqual(set(conflicts[0]['related_paths']) | {conflicts[0]['path']}, {
            'production.blocking.frame_action', 'fields.subjects.a.action.value.action_stage'})

    def test_matching_scope_compiles_visible_stage_without_machine_spill(self):
        scene = base()
        scene['production']['blocking']['frame_action'] = stage('fasten_strap', subject='a')
        scene['production']['blocking']['actors']['a'] = {'phase': 'hold', 'action_stage': stage('fasten_strap')}
        scene['fields']['subjects.a.action'] = field({'description':'手正在绕上束带', 'action_stage':stage('fasten_strap')})
        before = deepcopy(scene)
        for mode in ('full', 'compact'):
            code, out = compile_(scene, '--prompt-style', mode)
            self.assertEqual(code, 0, out)
            self.assertIn('手正在绕上束带', out['prompt'])
            self.assertEqual(out['prompt'].count('伞面已合拢'), 1)
            for raw in ('frame_action', 'action_stage', 'umbrella_close', 'fasten_strap', 'object:umbrella'):
                self.assertNotIn(raw, out['prompt'])
            self.assertEqual(out['scene']['fields']['subjects.a.action']['value'], scene['fields']['subjects.a.action']['value'])
        self.assertEqual(scene, before)

    def test_two_actors_independent_props_and_shared_same_stage_can_coexist(self):
        scene = base()
        scene['fields']['subjects.a.pose'] = field({'description': '手托着伞柄', 'action_stage': stage('collapse')})
        scene['fields']['subjects.b.action'] = field({'action_stage': stage('fasten_strap','guest-umbrella')})
        code, out = compile_(scene)
        self.assertEqual(code, 0, out)
        self.assertIn('客人的雨伞', out['prompt'])
        scene['fields']['subjects.b.action']['value']['action_stage'] = stage('collapse')
        code, out = compile_(scene)
        self.assertEqual(code, 0, out)
        scene['fields']['subjects.b.action']['value']['action_stage'] = stage('fasten_strap')
        code, out = compile_(scene)
        self.assertEqual(code, 2, out)
        self.assertIn('ACTION_STAGE_CONFLICT', {x['code'] for x in out['issues']})

    def test_generic_phase_coexists_and_typed_pose_and_blocking_conflict(self):
        scene = base()
        scene['fields']['subjects.a.pose'] = field({'description': '手掌靠近束带', 'action_stage': stage('fasten_strap')})
        actor = scene['production']['blocking']['actors']['a'] = {'phase': 'reach'}
        code, out = compile_(scene)
        self.assertEqual(code, 0, out)
        actor['action_stage'] = stage('secured')
        code, out = compile_(scene)
        self.assertEqual(code, 2, out)
        self.assertIn('ACTION_STAGE_CONFLICT', {x['code'] for x in out['issues']})

    def test_later_stage_in_separate_beat_is_not_same_frame_conflict(self):
        scene = base()
        scene['fields']['subjects.a.action'] = field({'action_stage': stage('collapse')})
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'beats.json'
            file.write_text(json.dumps({'beats': [
                {'id':'close', 'purpose':'伞面正收拢', 'changes':{}},
                {'id':'strap', 'purpose':'准备系束带', 'changes':{
                    'subjects.a.action':{'action_stage':stage('fasten_strap')}}},
            ]}), encoding='utf-8')
            code, out = run('series-plan', '-', '--beats', str(file), '--json', data=json.dumps(scene))
        self.assertEqual(code, 0, out)
        self.assertIn('伞面仍部分张开', out['shots'][0]['prompt'])
        self.assertIn('伞面已合拢', out['shots'][1]['prompt'])

    def test_no_arbitrary_nlp_and_opt_in_shape_checks_are_clean(self):
        scene = base()
        scene['goal'] = '刚收伞，下一瞬想起忘扣束带。'
        scene['fields']['subjects.a.action'] = field('做出收伞动作，但不要扣束带。')
        code, out = compile_(scene)
        self.assertEqual(code, 0, out)
        for bad, expected in [
            ({'action':'unknown','phase':'collapse','target':'object:umbrella'}, 'ACTION_STAGE_UNKNOWN_ACTION'),
            (stage(['collapse']), 'ACTION_STAGE_UNKNOWN_PHASE'),
            (stage('collapse','undeclared'), 'ACTION_STAGE_UNKNOWN_TARGET'),
            ({**stage('collapse'), 'target':'subject:b'},'ACTION_STAGE_INVALID_TARGET'),
            (None, 'ACTION_STAGE_INVALID_DECLARATION'),
        ]:
            with self.subTest(bad=bad):
                scene['fields']['subjects.a.action'] = field({'description': '手触及伞柄', 'action_stage': bad})
                code, out = compile_(scene)
                self.assertEqual(code, 2, out)
                self.assertIn(expected, {x['code'] for x in out['issues']}, out)
        scene['fields']['subjects.a.action'] = field({'action_stage': stage('collapse')})
        del scene['production']
        code, out = compile_(scene)
        self.assertEqual(code, 2, out)
        self.assertIn('ACTION_STAGE_UNKNOWN_TARGET', {x['code'] for x in out['issues']})

    def test_field_stage_preserves_explicit_phase_even_beside_generic_prose(self):
        scene = base()
        scene['fields']['subjects.a.action'] = field({
            'description': '手握住伞柄', 'action_stage': stage('collapse')})
        code, out = compile_(scene)
        self.assertEqual(code, 0, out)
        self.assertIn('手握住伞柄', out['prompt'])
        self.assertIn('伞面仍部分张开', out['prompt'])
        self.assertNotIn('action_stage', out['prompt'])

    def test_alias_actor_and_malformed_frame_subject(self):
        scene = base()
        scene['fields'] = {
            ('character.' + path.split('.')[-1]) if path.startswith('subjects.a.') else path: value
            for path, value in scene['fields'].items() if not path.startswith('subjects.b.')
        }
        scene['fields']['character.action'] = field({'action_stage': stage('collapse')})
        scene['production']['blocking']['frame_action'] = stage('collapse', subject='main')
        code, out = compile_(scene)
        self.assertEqual(code, 0, out)
        scene['production']['blocking']['frame_action']['subject'] = []
        code, out = compile_(scene)
        self.assertEqual(code, 2, out)
        self.assertIn('ACTION_STAGE_UNKNOWN_SUBJECT', {x['code'] for x in out['issues']})

    def test_models_leave_optional_absent_stage_and_legacy_phase_unchanged(self):
        scene = base()
        scene['fields']['subjects.a.action'] = field({'phase': '接伞前', 'description': '手在伞柄旁'})
        scene['production']['blocking']['actors']['a'] = {'phase': 'reach'}
        code, out = compile_(scene)
        self.assertEqual(code, 0, out)
        self.assertNotIn('ACTION_STAGE_', str(out['issues']))
        self.assertIn('接伞前', out['prompt'])


if __name__ == '__main__':
    unittest.main()
