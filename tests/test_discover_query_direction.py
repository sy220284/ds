"""Public retrieval contracts: equivalent entry points, bounded direction hints."""
import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path

from ds.assets import list_assets, load_asset_catalog, show_asset
from ds.cli import main
from ds.intent_search import discover_choices

ROOT = Path(__file__).resolve().parents[1]


def command(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([*args, '--json'])
    return code, json.loads(out.getvalue()), err.getvalue()


class QueryEntryTests(unittest.TestCase):
    def test_flag_and_positional_have_identical_real_cli_results(self):
        commands = [
            [sys.executable, '-B', '-m', 'ds', 'discover', '回眸', '--json'],
            [sys.executable, '-B', '-m', 'ds', 'discover', '--query', '回眸', '--json'],
        ]
        results = [subprocess.run(c, cwd=ROOT, capture_output=True, text=True) for c in commands]
        for result in results:
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(result.stderr, '')
        self.assertEqual(json.loads(results[0].stdout), json.loads(results[1].stdout))

    def test_flag_preserves_filters_limit_and_details(self):
        options = ['--kind', 'asset', '--dimension', '头部朝向', '--limit', '1',
                   '--details', '--profile', 'portrait']
        a = command('discover', '女生在螺旋楼梯上回眸', *options)
        b = command('discover', *options, '--query', '女生在螺旋楼梯上回眸')
        self.assertEqual(b[0], 0, b)
        self.assertEqual(a, b)
        self.assertEqual(len(b[1]['results']), 1)
        self.assertEqual(b[1]['results'][0]['dimension'], 'head_pose')
        self.assertIn('value', b[1]['results'][0])

    def test_two_entry_forms_are_rejected_even_when_equal(self):
        for args in [('回头', '--query', '回头'), ('回头', '--query', '睁眼'),
                     ('--query', '回头', '回头')]:
            with self.subTest(args=args):
                code, data, err = command('discover', *args)
                self.assertEqual(code, 2)
                self.assertEqual(data['error']['code'], 'usage_error')
                self.assertIn('--query', data['error']['message'])
                self.assertEqual(err, '')

    def test_missing_query_is_usage_error_and_blank_is_invalid_query(self):
        for args in [(), ('--query',)]:
            code, data, _ = command('discover', *args)
            self.assertEqual(code, 2)
            self.assertEqual(data['error']['code'], 'usage_error')
        for args in [(' ',), ('--query', ' ')]:
            code, data, _ = command('discover', *args)
            self.assertEqual(code, 2)
            self.assertEqual(data['error']['code'], 'invalid_query')


class DirectionRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_asset_catalog()

    def heads(self, query):
        return list_assets(self.catalog, query=query, dimension='head_pose')

    def test_complete_turn_request_offers_both_sides_not_left_default(self):
        for query in ['女生在螺旋楼梯上回眸', '女生坐在木椅上回头']:
            with self.subTest(query=query):
                ids = [r['id'] for r in self.heads(query)]
                self.assertIn('natural-head-left-back', ids)
                self.assertIn('natural-head-right-back', ids)
                self.assertTrue(all(r['match']['candidate_only'] for r in self.heads(query)))
        report = discover_choices('女生在螺旋楼梯上回眸', limit=6)
        self.assertIn('spiral-stair-scale', [r['id'] for r in report['results']])
        self.assertFalse(report['applied'])

    def test_explicit_body_relative_turn_excludes_opposite_side(self):
        for query, wanted, unwanted in [
            ('女生向右回眸', 'natural-head-right-back', {'natural-head-left-back', 'bms-head-left-part-turn'}),
            ('女生向右侧缓缓地回眸', 'natural-head-right-back', {'natural-head-left-back', 'bms-head-left-part-turn'}),
            ('女生向人物自身右后方转头', 'natural-head-right-back', {'natural-head-left-back', 'bms-head-left-part-turn'}),
            ('女生朝左侧轻轻回头', 'natural-head-left-back', {'natural-head-right-back'}),
        ]:
            with self.subTest(query=query):
                ids = {r['id'] for r in self.heads(query)}
                self.assertIn(wanted, ids)
                self.assertFalse(ids & unwanted, ids)

    def test_scene_position_and_gaze_target_do_not_choose_head_direction(self):
        for query in ['站在画面右侧的女生回眸', '女生回眸看向左侧的朋友']:
            with self.subTest(query=query):
                ids = {r['id'] for r in self.heads(query)}
                self.assertIn('natural-head-left-back', ids)
                self.assertIn('natural-head-right-back', ids)

    def test_screen_relative_or_multi_actor_directions_are_not_silently_converted(self):
        for query in ['女生向画面右侧回眸', '女生向镜头左侧转头',
                      '女生向画面右侧缓缓地回眸',
                      '一人向左回头，另一人向右回头']:
            with self.subTest(query=query):
                self.assertEqual(self.heads(query), [])
                result = discover_choices(query, dimension='head_pose')
                self.assertTrue(any('方向' in s for s in result['suggestions']))

    def test_supported_speed_and_person_qualifiers_keep_known_right_direction(self):
        for query in ['女生向右迅速回眸', '女生向人物右侧回眸']:
            with self.subTest(query=query):
                self.assertEqual([r['id'] for r in self.heads(query)], ['natural-head-right-back'])

    def test_unknown_modifiers_and_screen_coordinates_report_unresolved_direction(self):
        for query in ['女生向画面右侧迅速回眸', '女生向右后肩回眸',
                      '女生向右优雅地回眸']:
            with self.subTest(query=query):
                self.assertEqual(self.heads(query), [])
                result = discover_choices(query, dimension='head_pose')
                self.assertTrue(any('方向' in s for s in result['suggestions']))

    def test_gaze_or_body_facing_before_turn_is_not_a_head_direction(self):
        for query in ['女生看向右侧朋友后回头', '女生面朝右侧回眸']:
            with self.subTest(query=query):
                ids = {r['id'] for r in self.heads(query)}
                self.assertIn('natural-head-left-back', ids)
                self.assertIn('natural-head-right-back', ids)

    def test_non_action_compounds_do_not_expand_but_separate_turn_still_works(self):
        for query in ['回头客', '回头率', '店里的回头客', '这张照片回头率高']:
            with self.subTest(query=query):
                self.assertEqual(discover_choices(query)['results'], [])
        for query in ['回头客回头看菜单', '回头率高的女生在旋梯上回眸']:
            with self.subTest(query=query):
                ids = {r['id'] for r in self.heads(query)}
                self.assertIn('natural-head-left-back', ids)
                self.assertIn('natural-head-right-back', ids)

    def test_general_turn_does_not_assume_walking_or_stopping(self):
        rows = list_assets(self.catalog, query='女生坐在木椅上回头')
        self.assertNotIn('action-step-stop-turn', [r['id'] for r in rows])
        rows = list_assets(self.catalog, query='女生停步回头')
        self.assertIn('action-step-stop-turn', [r['id'] for r in rows])

    def test_direction_query_keeps_field_profile_and_negation_boundaries(self):
        self.assertEqual(list_assets(self.catalog, query='女生向右回头', dimension='gaze'), [])
        self.assertEqual(discover_choices('女生向右回头', profile='product')['results'], [])
        self.assertEqual(discover_choices('女生不要向右回头')['results'], [])
        rows = list_assets(self.catalog, query='natural-head-left-back')
        self.assertEqual(rows[0]['match']['kind'], 'id')


class EyelidRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_asset_catalog()

    def test_neutral_and_local_dynamic_lids_precede_legacy_expression(self):
        for query in ['睁眼', '女生自然睁开眼睛']:
            with self.subTest(query=query):
                rows = list_assets(self.catalog, query=query)
                self.assertEqual([r['id'] for r in rows[:2]],
                    ['eyelid-motion-natural-open', 'eyelid-motion-uneven-open'])
                self.assertEqual([r['dimension'] for r in rows[:2]], ['eyelids', 'eyelids'])
                self.assertIn('不猜左右', rows[1]['match']['reason'])

    def test_retired_expression_id_and_payload_not_discoverable(self):
        self.assertNotIn('lids-one-side-more-open',{row['id'] for row in self.catalog['assets']})
        row = show_asset(self.catalog,'eyelid-motion-uneven-open')
        self.assertEqual(row['target'],'subjects.{subject}.eyelids')
        self.assertEqual(row['value'],{'state':'open','asymmetry':'unspecified'})
        self.assertFalse(list_assets(self.catalog,query='lids-one-side-more-open'))

    def test_expression_filter_does_not_duplicate_component(self):
        rows = list_assets(self.catalog, query='睁眼', dimension='expression')
        self.assertTrue(all(r['dimension']=='expression' for r in rows))
        self.assertFalse(any(r['id']=='eyelid-motion-uneven-open' for r in rows))
        rows = list_assets(self.catalog, query='睁眼', dimension='eyelids')
        self.assertIn('eyelid-motion-uneven-open',[r['id'] for r in rows])


if __name__ == '__main__':
    unittest.main()
