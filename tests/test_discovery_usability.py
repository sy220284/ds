"""User words reach existing choices without inventing new scene state."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from ds.intent_search import discover_choices, search_templates

ROOT = Path(__file__).resolve().parents[1]


class DiscoveryUsabilityTests(unittest.TestCase):
    def test_holding_words_reach_actual_template_not_swallowing(self):
        for word in ('捧杯', '捧', '双手持物', '双手捧着杯子', '捧住杯子'):
            data = discover_choices(word)
            self.assertIn('two-hand-prop-support', [r['id'] for r in data['results']], word)
            self.assertFalse(any(r.get('dimension') in ('gaze', 'expression', 'physiology')
                                 for r in data['results']), word)
            self.assertFalse(data['applied'])
        self.assertEqual(search_templates('捧杯')[0]['id'], 'two-hand-prop-support')

    def test_bare_cup_is_not_a_swallowing_intention(self):
        data = discover_choices('杯子')
        self.assertEqual(data['results'], [])
        self.assertIn('捧杯', ''.join(data['suggestions']))

    def test_single_hand_request_does_not_offer_two_hand_template(self):
        data = discover_choices('单手捧杯')
        self.assertNotIn('two-hand-prop-support', [r['id'] for r in data['results']])
        self.assertIn('单手', ''.join(data['suggestions']))

    def test_earring_retrieval_offers_existing_distinct_fastening_choices(self):
        data = discover_choices('耳环')
        self.assertEqual({r['id'] for r in data['results']},
                         {'ornament-ear-clip', 'ornament-ear-drop'})
        self.assertTrue(all(r['catalog_kind'] == 'wardrobe' for r in data['results']))
        self.assertTrue(all(r['next_command'] for r in data['results']))
        filtered = discover_choices('耳环', kind='asset')
        self.assertEqual(filtered['results'], [])

    def test_direct_wardrobe_list_uses_same_aliases_and_kind_filter(self):
        for kind, expected in [('accessory', {'ornament-ear-clip', 'ornament-ear-drop'}),
                               ('garment', set())]:
            cp = subprocess.run([sys.executable, '-m', 'ds', 'wardrobe', 'list', '--query', '耳环',
                                 '--kind', kind, '--json'], cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
            self.assertEqual({r['id'] for r in json.loads(cp.stdout)}, expected)

    def test_generic_framing_does_not_propose_an_unrequested_corridor(self):
        data = discover_choices('全身')
        self.assertNotIn('off-center-corridor', [r['id'] for r in data['results']])
        self.assertEqual(discover_choices('off-center-corridor')['results'][0]['id'],
                         'off-center-corridor')
        self.assertTrue(search_templates('全身'))  # Literal catalog browsing stays available.

    def test_generic_close_shot_does_not_add_a_collar_to_product(self):
        data = discover_choices('近景', profile='product')
        self.assertNotIn('precision-frame-collar-construction', [r['id'] for r in data['results']])
        # This recipe only describes head/face/eye crops; it does not fit an actorless product.
        self.assertNotIn('atl-02-d75a4d2a92ee', [r['id'] for r in data['results']])
        detail = discover_choices('微距', profile='product')
        self.assertIn('atl-01-39129af7e1ef', [r['id'] for r in detail['results']])
        exact = discover_choices('precision-frame-collar-construction', profile='product')
        self.assertEqual(exact['results'][0]['id'], 'precision-frame-collar-construction')

    def test_explicit_filter_retained_with_separate_cross_dimension_suggestions(self):
        data = discover_choices('前景', kind='method', dimension='构图')
        self.assertEqual(data['results'], [])
        hints = data.get('related_searches', [])
        self.assertTrue(any(x['dimension'] == 'occlusion' for x in hints), hints)
        self.assertTrue(any(x['dimension'] == 'focus' for x in hints), hints)
        self.assertEqual(data['dimension_suggestions'], [])

    def test_compact_cli_has_details_escape_hatch_and_same_choices(self):
        def run(*extra):
            cp = subprocess.run([sys.executable, '-m', 'ds', 'discover', '回眸', '--json', *extra],
                                cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
            return json.loads(cp.stdout), len(cp.stdout)
        short, short_size = run()
        full, full_size = run('--details')
        self.assertEqual([r['id'] for r in short['results']], [r['id'] for r in full['results']])
        self.assertLess(short_size, full_size)
        self.assertTrue(all('value' not in r for r in short['results']))
        self.assertTrue(all(r['usage']['required'] is False for r in short['results']))
        self.assertTrue(any('value' in r for r in full['results']))

    def test_specialized_usage_is_optional_and_not_an_aesthetic_score(self):
        item = discover_choices('ds-spatial-isometric-projection')['results'][0]
        self.assertEqual(item['usage']['tier'], 'special')
        self.assertFalse(item['usage']['required'])
        self.assertNotIn('score', item['usage'])

    def test_profile_is_optional_context_not_a_ban_on_explicit_ids(self):
        self.assertTrue(discover_choices('回头')['results'])
        self.assertEqual(discover_choices('回头', profile='product')['results'], [])
        exact = discover_choices('gaze-camera', profile='product')['results']
        self.assertEqual(exact[0]['id'], 'gaze-camera')
        self.assertIn('context_note', exact[0])
        self.assertNotIn('light-diffuse-window', [r['id'] for r in discover_choices(
            '柔光', profile='product')['results']])

    def test_empty_plain_method_filter_reports_actual_related_axes(self):
        cp = subprocess.run([sys.executable, '-m', 'ds', 'method', 'list',
                             '--dimension', '构图', '--query', '前景'],
                            cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertEqual(json.loads(cp.stdout), [])
        self.assertIn('occlusion', cp.stderr)
        self.assertIn('focus', cp.stderr)

    def test_negated_new_aliases_never_offer_positive_actions(self):
        for phrase in ('不要捧杯', '没有耳环', '不是双手持物'):
            self.assertEqual(discover_choices(phrase)['results'], [], phrase)

    def test_search_dedup_only_exact_effect_and_keeps_other_ids_discoverable(self):
        from ds.intent_search import collapse_equivalent_choices
        row = {'catalog_kind': 'asset', 'id': 'alpha', 'name': 'one', 'target': 'subjects.{subject}.pose',
               'value': '双脚站稳', 'provenance': {'kind': 'synthetic'}, 'requires': {'min_actors': 1}}
        other = {**copy.deepcopy(row), 'id': 'beta', 'name': 'two'}
        constrained = {**copy.deepcopy(row), 'id': 'gamma', 'requires': {'min_actors': 2}}
        before = copy.deepcopy([row, other, constrained])
        result = collapse_equivalent_choices([row, other, constrained])
        self.assertEqual([r['id'] for r in result], ['alpha', 'gamma'])
        self.assertEqual(result[0]['equivalent_ids'], ['beta'])
        self.assertEqual([row, other, constrained], before)

    def test_builtin_wardrobe_index_is_loaded_once_without_leaking_mutation(self):
        from ds import intent_search
        from ds.wardrobe_items import wardrobe_options
        cache = getattr(intent_search, '_wardrobe_rows', None)
        if cache:
            cache.cache_clear()
        with patch('ds.wardrobe_items.wardrobe_options', wraps=wardrobe_options) as load:
            first = intent_search.search_wardrobe('耳环')
            first[0]['values']['label'] = 'not the catalog'
            second = intent_search.search_wardrobe('耳环')
            self.assertEqual(load.call_count, 1)
            self.assertNotEqual(second[0]['values']['label'], 'not the catalog')

    def test_wardrobe_category_search_still_uses_existing_property_groups(self):
        from ds.intent_search import search_wardrobe
        from ds.wardrobe_items import wardrobe_options
        for q in ('面料', '袖型', 'collar', '工艺'):
            self.assertEqual({r['id'] for r in search_wardrobe(q)},
                             {r['id'] for r in wardrobe_options(q)})


if __name__ == '__main__':
    unittest.main()
