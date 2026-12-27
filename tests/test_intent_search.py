"""Offline discovery changes retrieval only; actual fields remain explicit."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.assets import load_asset_catalog, list_assets

ROOT = Path(__file__).resolve().parents[1]

def cli(*args):
    cp = subprocess.run([sys.executable, '-m', 'ds', *args, '--json'], cwd=ROOT,
                        capture_output=True, text=True)
    return cp, json.loads(cp.stdout)

class IntentSearchTests(unittest.TestCase):
    def test_head_turns_are_found_without_making_them_eye_direction(self):
        for query in ('回头', '回眸', '回望'):
            rows = list_assets(load_asset_catalog(), query=query)
            self.assertTrue(rows, query)
            head = next(r for r in rows if r['id'] == 'natural-head-turn')
            self.assertEqual(head['dimension'], 'head_pose')
            self.assertEqual(head['target'], 'subjects.{subject}.head_pose')
            self.assertIn('视线', head['match']['reason'])
            self.assertTrue(head['match']['candidate_only'])

    def test_field_filter_is_never_relaxed(self):
        self.assertEqual(list_assets(load_asset_catalog(), query='回头', dimension='gaze'), [])
        cp, data = cli('discover', '回头', '--dimension', '头部朝向')
        self.assertEqual(cp.returncode, 0, data)
        self.assertTrue(data['results'])
        self.assertTrue(all(r['dimension'] == 'head_pose' for r in data['results']))

    def test_eye_open_and_encounter_queries_find_relevant_options(self):
        for query in ('睁', '睁眼', '刚看见', '期待', '屏息'):
            cp, data = cli('discover', query, '--kind', 'asset')
            self.assertEqual(cp.returncode, 0, data)
            self.assertTrue(data['results'], query)
            self.assertTrue(all(r['match']['reason'] for r in data['results']))
            self.assertTrue(all(r['next_command'] for r in data['results']))

    def test_exact_id_beats_all_other_hits(self):
        rows = list_assets(load_asset_catalog(), query='gaze-camera')
        self.assertEqual(rows[0]['id'], 'gaze-camera')
        self.assertEqual(rows[0]['match']['kind'], 'id')

    def test_search_does_not_mutate_catalog_or_add_match_to_apply_data(self):
        catalog = load_asset_catalog()
        before = copy.deepcopy(catalog)
        rows = list_assets(catalog, query='回眸')
        self.assertTrue(rows)
        rows[0]['value'] = 'changed'
        self.assertEqual(catalog, before)
        self.assertTrue(all('match' not in r for r in list_assets(catalog)))

    def test_unknown_query_gives_concrete_next_steps_not_unrelated_hits(self):
        cp, data = cli('discover', '阿尔法熔岩电路')
        self.assertEqual(cp.returncode, 0)
        self.assertEqual(data['results'], [])
        self.assertEqual(data['status'], 'no_match')
        self.assertTrue(data['suggestions'])
        self.assertEqual(data['applied'], False)

    def test_negation_is_not_treated_as_positive_intent(self):
        for query in ('不要回头', '不是睁眼', '不期待', '不能屏息', '回头而不是看镜头'):
            cp, data = cli('discover', query)
            self.assertEqual(cp.returncode, 0)
            self.assertEqual(data['results'], [], query)
            self.assertTrue(data['suggestions'])

    def test_full_task_returns_components_not_a_claimed_single_solution(self):
        cp, data = cli('discover', '女生在螺旋楼梯上回眸')
        self.assertEqual(cp.returncode, 0, data)
        self.assertIn('spiral-stair-scale', [r['id'] for r in data['results']])
        self.assertIn('natural-head-turn', [r['id'] for r in data['results']])
        self.assertTrue(data['candidate_only'])
        self.assertFalse(data['applied'])
        self.assertTrue(data['notes'])

    def test_template_query_and_method_query_share_intent_terms(self):
        cp, rows = cli('template', 'list', '--query', '螺旋楼梯')
        self.assertEqual(cp.returncode, 0, rows)
        self.assertEqual(rows[0]['id'], 'open-curve-stair-close')
        cp, rows = cli('method', 'list', '--query', '回眸')
        self.assertEqual(cp.returncode, 0, rows)
        self.assertTrue(rows)
        self.assertEqual(rows[0]['id'], 'atl-17-593af56a534d')

    def test_value_text_search_preserves_explicit_source_path(self):
        rows = list_assets(load_asset_catalog(), query='肩线已经回转')
        self.assertEqual(rows[0]['id'], 'action-step-stop-turn')
        self.assertEqual(rows[0]['match']['kind'], 'value')

    def test_blank_is_invalid_not_an_accidental_full_catalog_dump(self):
        cp, data = cli('discover', '  ')
        self.assertEqual(cp.returncode, 2)
        self.assertEqual(data['error']['code'], 'invalid_query')

    def test_search_is_deterministic_and_cap_respected(self):
        _, a = cli('discover', '回眸', '--limit', '2')
        _, b = cli('discover', '回眸', '--limit', '2')
        self.assertEqual(a, b)
        self.assertLessEqual(len(a['results']), 2)


class DiscoveryBoundaryTests(unittest.TestCase):
    def test_plain_empty_search_points_to_cross_dimension_discovery(self):
        cp = subprocess.run([sys.executable, '-m', 'ds', 'assets', 'list', '--dimension', 'gaze',
                             '--query', '回头'], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(cp.returncode, 0)
        self.assertEqual(json.loads(cp.stdout), [])
        self.assertIn('ds discover', cp.stderr)
        self.assertIn('回头', cp.stderr)

    def test_json_empty_search_preserves_stdout_and_explains_no_match(self):
        cp, data = cli('assets', 'list', '--dimension', 'gaze', '--query', '回头')
        self.assertEqual(data, [])
        self.assertEqual(cp.stdout, '[]\n')
        self.assertEqual(len(cp.stderr.splitlines()), 1)
        self.assertIn('no_matching_assets', cp.stderr)
        self.assertIn('ds discover', cp.stderr)
        self.assertIn('回头', cp.stderr)

    def test_custom_catalog_identity_does_not_receive_false_builtin_alias(self):
        catalog = load_asset_catalog()
        row = next(r for r in catalog['assets'] if r['id'] == 'natural-head-turn')
        row['target'] = 'subjects.{subject}.gaze'
        row['name'] = 'User owned camera direction'
        row['value'] = '向相机看'
        row['tags'] = []
        row['description'] = '自定义视线内容'
        hits = list_assets(catalog, query='回头')
        self.assertNotIn(row['id'], [r['id'] for r in hits])

class RetrievalMeaningTests(unittest.TestCase):
    def test_eye_open_intent_prefers_neutral_dynamic_lids(self):
        rows = list_assets(load_asset_catalog(), query='睁眼')
        self.assertEqual(rows[0]['id'], 'eyelid-motion-natural-open')
        self.assertEqual(rows[0]['dimension'], 'eyelids')

    def test_value_clause_negation_is_not_a_positive_candidate(self):
        rows = list_assets(load_asset_catalog(), query='回头')
        self.assertNotIn('shot-back-view', [r['id'] for r in rows])

    def test_alias_index_does_not_reference_missing_catalog_entries(self):
        from ds.intent_search import _FAMILIES, _ASSET_TARGETS
        from ds.methods import load_methods
        from ds.scene_templates import list_scene_templates
        assets = {r['id']: r for r in list_assets(load_asset_catalog())}
        methods = load_methods()
        templates = {r['id'] for r in list_scene_templates()}
        for phrases, targets in _FAMILIES:
            for kind, candidates in targets.items():
                for identity, reason in candidates:
                    if kind == 'asset':
                        self.assertIn(identity, assets)
                        self.assertEqual(assets[identity]['dimension'], _ASSET_TARGETS[identity])
                    elif kind == 'method':
                        self.assertIn(identity, methods)
                    else:
                        self.assertIn(identity, templates)

class PublicDiscoveryAPITests(unittest.TestCase):
    def test_unified_discovery_preserves_neutral_eye_candidate_priority(self):
        from ds.intent_search import discover_choices
        result = discover_choices('睁眼', kind='asset')
        self.assertEqual(result['results'][0]['id'], 'eyelid-motion-natural-open')

    def test_direct_api_rejects_empty_query_and_invalid_filters(self):
        from ds.intent_search import discover_choices
        for query, kwargs in [('', {}), (' ', {}), (None, {}), ('回头', {'kind':'other'}),
                              ('回头', {'limit':0}), ('回头', {'limit':True})]:
            with self.subTest(query=query, kwargs=kwargs), self.assertRaises(ValueError):
                discover_choices(query, **kwargs)

if __name__ == '__main__':
    unittest.main()
