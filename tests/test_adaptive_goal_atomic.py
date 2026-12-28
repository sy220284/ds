"""Adaptive schemes must preview the original atomic transaction, not its prefixes."""
from copy import deepcopy
import unittest

from test_goal_context_catalog import BALANCE, FRONT, THIRDS, field, scene, with_file
from ds.adaptive_parameters import recommend_parameters
from ds.adaptive_recommendations import recommend_methods, recommend_scheme
from ds.domain_errors import OperationError
from ds.flow_contract import seal_recommendations
from ds.method_application import apply_method, compose_methods
from ds.methods import render_method


def restoration():
    source = scene()
    params = {'mass': '右侧阅读人物', 'counter': '左侧浅木桌'}
    literal = render_method(BALANCE, params)['instruction']
    source['fields']['composition'] = field(literal)
    source['goal'] = '阅读人像。' + literal
    replace = {'id': THIRDS, 'params': {'subject_line': '右侧纵向三分线', 'minor_clue': '窗框'}}
    restore = {'id': BALANCE, 'params': params, 'append': True}
    return source, replace, restore


class AdaptiveGoalAtomicTests(unittest.TestCase):
    def test_atomic_restoration_can_be_recommended_and_replayed(self):
        source, replace, restore = restoration()
        choices = {'selections': [replace, restore]}
        before = deepcopy(source)
        result = compose_methods(source, choices, render_method)

        report = recommend_scheme(source, choices)
        self.assertEqual(report['status'], 'ready', report)
        self.assertEqual(report['steps'][0]['report']['status'], 'conditional')
        self.assertEqual(report['steps'][0]['report']['recommended']['status'], 'conditional')
        witness = report['recommended']['selection']
        self.assertEqual(compose_methods(source, witness, render_method), result)
        self.assertIn(source['fields']['composition']['value'], result['fields']['composition']['value'])
        rc, cli = with_file(('recommend', '-'), source, '--selections', choices)
        self.assertEqual(rc, 0, cli)
        self.assertEqual(cli, seal_recommendations(source, report, source_path="-"))
        self.assertEqual(with_file(('method', 'compose', '-'), source, '--selections', witness), (0, result))
        self.assertEqual(source, before)

    def test_disjoint_intermediate_step_cannot_forget_original_goal_literal(self):
        source, replace, restore = restoration()
        middle = {'id': FRONT, 'params': render_method(FRONT)['parameters']}
        choices = {'selections': [replace, middle, restore]}
        before = deepcopy(source)
        report = recommend_scheme(source, choices)
        self.assertEqual(report['status'], 'ready', report)
        self.assertEqual([s['report']['status'] for s in report['steps']], ['conditional', 'conditional', 'ready'])
        self.assertEqual(report['steps'][1]['report']['reasons'][0]['related_path'], 'composition')
        self.assertEqual(with_file(('recommend', '-'), source, '--selections', choices),
                         (0, seal_recommendations(source, report, source_path="-")))
        witness = report['recommended']['selection']
        self.assertEqual(compose_methods(source, witness, render_method), compose_methods(source, choices, render_method))
        self.assertEqual(source, before)

    def test_final_literal_removal_standalone_and_extension_stay_blocked(self):
        source, replace, _ = restoration()
        before = deepcopy(source)
        choices = {'selections': [replace]}
        report = recommend_scheme(source, choices)
        self.assertEqual(report['status'], 'conditional', report)
        self.assertIsNone(report['recommended'])
        self.assertIn('goal_context_review_required', {r['code'] for r in report['reasons']})
        self.assertEqual(report['steps'][0]['report']['status'], 'conditional')
        self.assertEqual(with_file(('recommend', '-'), source, '--selections', choices),
                         (0, seal_recommendations(source, report, source_path="-")))
        single = recommend_parameters(THIRDS, replace['params'], scene=source)
        self.assertNotEqual(single['status'], 'ready')
        self.assertIsNone(single['recommended'])
        self.assertIn('goal_context_review_required', {r['code'] for r in single['reasons']})
        rc, cli_single = with_file(('recommend', '-', '--method', THIRDS), source, '--params', replace['params'])
        self.assertEqual(rc, 0, cli_single)
        self.assertEqual({k: cli_single[k] for k in single}, single)
        self.assertNotIn('flow_replay', cli_single['results'][0])
        self.assertEqual(cli_single['recommendation_report_version'], 1)
        with self.assertRaises(OperationError) as ctx:
            apply_method(source, render_method(THIRDS, replace['params']), subject=None, append=False,
                         overrides=replace['params'])
        self.assertEqual(ctx.exception.data['error']['code'], 'goal_context_review_required')
        with self.assertRaises(OperationError):
            compose_methods(source, choices, render_method)
        rc, blocked = with_file(('method', 'compose', '-'), source, '--selections', choices)
        self.assertEqual(rc, 2, blocked)
        self.assertEqual(blocked['error']['code'], 'goal_context_review_required')

        extension = recommend_methods(source, query=FRONT, selections=choices)
        self.assertEqual(extension['status'], 'conditional', extension)
        self.assertEqual(extension['selected_scheme']['status'], 'conditional')
        self.assertIsNone(extension['selected_scheme']['recommended'])
        self.assertIsNone(extension.get('preferred'))
        self.assertTrue(all(r['status'] != 'ready' and 'whole_scheme' not in r for r in extension['results']))
        self.assertTrue(any(r['id'] == FRONT and r['status'] == 'conditional' for r in extension['results']), extension)
        rc, cli_extension = with_file(('recommend', '-', '--query', FRONT), source, '--selections', choices)
        self.assertEqual(rc, 0, cli_extension)
        self.assertEqual({k: cli_extension[k] for k in extension if k != 'results'},
                         {k: extension[k] for k in extension if k != 'results'})
        for before_row, after_row in zip(extension['results'], cli_extension['results'], strict=True):
            self.assertEqual({k: after_row[k] for k in before_row if k != 'next_command'},
                             {k: before_row[k] for k in before_row if k != 'next_command'})
            self.assertNotIn('flow_replay', after_row)
            self.assertIn('--selections', after_row['next_command'])
            self.assertNotIn('--method', after_row['next_command'])
        self.assertEqual(source, before)

    def test_pending_binding_lock_and_overlap_are_not_deferred(self):
        source, replace, restore = restoration()
        before = deepcopy(source)
        # Restoration without append is still an overlapping write, not a valid transaction.
        overlap = recommend_scheme(source, {'selections': [replace, {**restore, 'append': False}]})
        self.assertEqual(overlap['status'], 'disabled', overlap)
        self.assertIn('method_compose_overlap', {r['code'] for r in overlap['reasons']})
        self.assertIsNone(overlap['recommended'])
        # An unresolved binding is not evidence to continue a provisional prefix.
        unbound = recommend_scheme(source, {'selections': [{'id': THIRDS}, restore]})
        self.assertEqual(unbound['status'], 'conditional', unbound)
        self.assertEqual(len(unbound['steps']), 1)
        self.assertIsNone(unbound['recommended'])
        self.assertTrue(any(r['code'] == 'CATALOG_BINDING_REQUIRED' for r in unbound['reasons']))
        self.assertEqual(source, before)

        source['fields']['light']['locked'] = True
        before = deepcopy(source)
        lock = recommend_scheme(source, {'selections': [replace, {'id': FRONT}, restore]})
        self.assertNotEqual(lock['status'], 'ready', lock)
        self.assertIsNone(lock['recommended'])
        self.assertIn('locked_field', {r['code'] for r in lock['reasons']})
        self.assertEqual(source, before)

    def test_provisional_prefix_does_not_defer_structured_light_protection(self):
        source, replace, restore = restoration()
        source['fields']['light'] = field({'description': '窗光', 'lights': [
            {'id': 'key', 'role': 'key', 'target': {'kind': 'subject', 'id': 'a'},
             'azimuth_deg': 0, 'elevation_deg': 20}]})
        before = deepcopy(source)
        choices = {'selections': [replace, {'id': FRONT, 'params': render_method(FRONT)['parameters']}, restore]}
        report = recommend_scheme(source, choices)
        self.assertEqual(report['status'], 'disabled', report)
        self.assertIsNone(report['recommended'])
        self.assertEqual(len(report['steps']), 2)
        self.assertIn('method_structured_light', {r['code'] for r in report['reasons']})
        self.assertEqual(with_file(('recommend', '-'), source, '--selections', choices),
                         (0, seal_recommendations(source, report, source_path="-")))
        self.assertEqual(source, before)
