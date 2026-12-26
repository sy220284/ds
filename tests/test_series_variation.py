"""Opt-in variation budgets; old series defaults remain untouched."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from test_method_cli import run
from test_series_beats import load_base


def plan(base, beats, variation):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'beats.json'
        payload = {'beats': beats}
        if variation is not None:
            payload['variation'] = variation
        path.write_text(json.dumps(payload), encoding='utf-8')
        return run('series-plan', '-', '--beats', str(path), '--json', data=json.dumps(base))


def beat(ident='one', changes=None):
    return {'id': ident, 'purpose': '虚构场景测试', 'changes': changes or {}}


class SeriesVariationTests(unittest.TestCase):
    def policy(self, allow=None, **extra):
        return {'must_lock': ['style', 'palette', 'subjects.a.appearance'],
                'allow': allow or [], **extra}

    def test_opt_in_locks_authored_values_and_changes_only_declared_axes(self):
        base = load_base()
        before = deepcopy(base)
        code, out = plan(base, [beat(changes={'camera.angle': {'horizontal': '侧面'}})],
                         self.policy(['camera.angle'], max_changed_axes=1))
        self.assertEqual(code, 0, out)
        self.assertEqual(base, before)
        self.assertTrue(out['scenes'][0]['fields']['palette']['locked'])
        self.assertEqual(out['audit']['variation']['frames'][0]['changed_axes'], ['camera.angle'])
        self.assertEqual(out['audit']['variation']['frames'][0]['budget_used'], 1)
        self.assertTrue(out['audit']['variation']['ok'])

    def test_undeclared_edit_and_over_budget_are_atomic(self):
        for policy, edits, expected in [
            (self.policy(['camera.angle']), {'light': '右方柔光'}, 'undeclared_variation_axis'),
            (self.policy(['camera.angle', 'light'], max_changed_axes=1),
             {'camera.angle': {'horizontal': '侧面'}, 'light': '右方柔光'}, 'variation_budget_exceeded'),
        ]:
            code, out = plan(load_base(), [beat('one'), beat('two', edits)], policy)
            self.assertEqual(code, 2, out)
            self.assertEqual(out['error']['code'], expected)
            self.assertNotIn('shots', out)
            self.assertNotIn('scenes', out)

    def test_bad_policy_unknown_locked_or_overlapping_paths_fail(self):
        for policy in [
            {'must_lock': [], 'allow': ['camera']},
            {'must_lock': ['missing'], 'allow': []},
            {'must_lock': ['style'], 'allow': ['style']},
            {'must_lock': [], 'allow': ['production.cast']},
            {'must_lock': [], 'allow': [], 'max_changed_axes': True},
            {'must_lock': [], 'allow': [], 'wat': 1},
            {'must_lock': [], 'allow': ['camera.angle', 'camera.angle']},
        ]:
            code, out = plan(load_base(), [beat()], policy)
            self.assertEqual(code, 2, out)
            self.assertNotIn('shots', out)

    def test_repeat_is_intent_not_fake_geometry_or_identity_permission(self):
        policy = self.policy(repeats=[{'left': 0, 'right': 1, 'reason': '同机位呼应'}])
        code, out = plan(load_base(), [beat('one'), beat('two')], policy)
        self.assertEqual(code, 0, out)
        pair = out['audit']['variation']['pairs'][0]
        self.assertEqual(pair['intent'], 'intentional_repeat')
        self.assertFalse(pair['visual_distinction_established'])
        self.assertEqual(pair['warnings'], [])
        self.assertEqual(out['audit']['pairs'][0]['kind'], 'exact')
        code, out = plan(load_base(), [beat('one'), beat('two', {'subjects.a.appearance': '换人'})], policy)
        self.assertEqual(code, 2, out)
        self.assertNotIn('shots', out)

    def test_color_only_prose_only_and_structural_changes_are_separate(self):
        base = load_base()
        cases = [
            ({'palette': '冷蓝与暖橙'}, ['palette'], 'color_only'),
            ({'composition': '更有格调的斜线组织'}, ['composition'], 'prose_change_unconfirmed'),
            ({'camera.angle': {'horizontal': '侧面'}}, ['camera.angle'], 'structural_distinction'),
        ]
        for changes, allow, expected in cases:
            policy = {'must_lock': ['style'], 'allow': allow}
            code, out = plan(base, [beat('one'), beat('two', changes)], policy)
            self.assertEqual(code, 0, out)
            pair = out['audit']['variation']['pairs'][0]
            self.assertEqual(pair['classification'], expected)
            self.assertEqual(pair['visual_distinction_established'], expected == 'structural_distinction')

    def test_reaudit_recomputes_with_baseline_not_saved_audit(self):
        base = load_base()
        policy = self.policy(repeats=[{'left': 0, 'right': 1, 'reason': '呼应'}])
        code, out = plan(base, [beat('one'), beat('two')], policy)
        self.assertEqual(code, 0, out)
        expected = out['audit']
        out['audit'] = {'fabricated': True}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'base.json'
            path.write_text(json.dumps(base), encoding='utf-8')
            code, actual = run('audit-series', '-', '--baseline', str(path), '--json', data=json.dumps(out))
        self.assertEqual(code, 0, actual)
        self.assertEqual(actual, expected)
        code, actual = run('audit-series', '-', '--json', data=json.dumps(out))
        self.assertEqual(code, 0, actual)
        self.assertEqual(actual, expected)
        # Historical v1 packets did not store their baseline.
        old = {key: out[key] for key in ('scenes', 'shots', 'audit', 'variation')}
        code, actual = run('audit-series', '-', '--json', data=json.dumps(old))
        self.assertEqual(code, 2, actual)
        self.assertEqual(actual['error']['code'], 'variation_baseline_required')

    def test_versioned_no_variation_shape_and_no_new_locks(self):
        base = load_base()
        code, out = plan(base, [beat()], None)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['series_plan_version'], 3)
        self.assertEqual(out['baseline'], base)
        self.assertEqual(set(out), {'series_plan_version', 'policy', 'baseline', 'baseline_sha256',
                                    'scenes', 'shots', 'audit', 'coordination_status', 'delivery_status', 'prompt_scope'})
        self.assertNotIn('variation', out)
        self.assertNotIn('variation', out['audit'])
        self.assertEqual(out['scenes'][0]['fields'], base['fields'])

    def test_no_budget_for_source_active_status_or_goal_and_active_transition_counts(self):
        from ds.series import audit_series
        base = load_base()
        policy = {'must_lock': [], 'allow': []}
        after = deepcopy(base)
        after['goal'] = '不同的镜头目的'
        after['fields']['light']['source'] = 'manual:source-only'
        after['fields']['light']['status'] = 'inherited'
        report = audit_series([after], base, variation=policy)
        self.assertTrue(report['ok'], report)
        self.assertEqual(report['variation']['frames'][0]['budget_used'], 0)
        after['fields']['light'] = {'status': 'unknown'}
        report = audit_series([after], base, variation=policy)
        self.assertFalse(report['ok'])
        self.assertIn('light', report['variation']['frames'][0]['changed_axes'])

    def test_production_palette_cannot_bypass_lock_and_reference_is_immutable(self):
        from ds.series import audit_series
        base = load_base()
        base['production'] = {'look': {'palette': {
            'main': {'color': '青灰', 'role': 'dominant'}
        }, 'environment': {'time': '午后'}}}
        policy = self.policy(['production.look.palette.main.color'])
        code, out = plan(base, [beat()], policy)
        self.assertEqual(code, 2, out)
        self.assertEqual(out['error']['code'], 'variation_lock_conflict')
        policy = self.policy(['production.look.environment.time'])
        shot = beat()
        shot['production'] = {'look': deepcopy(base['production']['look'])}
        shot['production']['look']['environment']['time'] = '上午'
        code, out = plan(base, [shot], policy)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['audit']['variation']['frames'][0]['budget_used'], 1)
        tampered = deepcopy(base)
        tampered['production']['look']['palette']['main']['color'] = '红'
        report = audit_series([tampered], base, variation={'must_lock': ['palette'], 'allow': []})
        self.assertFalse(report['ok'])
        self.assertTrue(report['variation']['violations'])

    def test_external_identity_or_reference_changes_not_authorized_by_repeat(self):
        from ds.series import audit_series
        base = load_base()
        base['refs'] = [{'id': 'identity-a', 'role': 'identity', 'path': 'local:a.png'}]
        after = deepcopy(base)
        after['refs'][0]['path'] = 'local:b.png'
        report = audit_series([base, after], base, variation={
            'must_lock': [], 'allow': [],
            'repeats': [{'left': 0, 'right': 1, 'reason': '刻意呼应'}]
        })
        self.assertFalse(report['ok'])
        self.assertIn('refs', report['variation']['frames'][1]['changed_axes'])

    def test_malformed_opt_in_audit_returns_errors(self):
        from ds.series import audit_series
        for bad in [None, {}, {'fields': {}}, {'fields': {'light': {'status': []}}}]:
            result = audit_series([load_base()], bad, variation={'must_lock': [], 'allow': []})
            self.assertFalse(result['ok'])
            self.assertIn('error', result)
        result = audit_series([{'fields': {'light': {'status': []}}}], load_base(),
                              variation={'must_lock': [], 'allow': []})
        self.assertFalse(result['ok'])
        self.assertEqual(result['error']['code'], 'invalid_variation_scene')

    def test_repeat_indices_and_reasons_validated(self):
        for repeat in [
            {'left': 0, 'right': 0, 'reason': 'same'},
            {'left': 1, 'right': 0, 'reason': 'reverse'},
            {'left': 0, 'right': 2, 'reason': 'missing'},
            {'left': False, 'right': 1, 'reason': 'bool'},
            {'left': 0, 'right': 1, 'reason': ''},
        ]:
            code, out = plan(load_base(), [beat('one'), beat('two')], self.policy(repeats=[repeat]))
            self.assertEqual(code, 2, out)
            self.assertNotIn('shots', out)


if __name__ == '__main__':
    unittest.main()
