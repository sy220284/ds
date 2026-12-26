"""Registered offline phrase retrieval preserves body-part and state direction."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.assets import list_assets, load_asset_catalog
from ds.intent_search import discover_choices, search_rows, registered_phrases

ROOT = Path(__file__).resolve().parents[1]


class PhrasePrecisionTests(unittest.TestCase):
    def test_whole_mountain_task_retrieves_existing_stop_and_distant_gaze(self):
        result = discover_choices('女生在春日山径停步看向远山')
        ids = {r['id'] for r in result['results']}
        self.assertIn('bms-action-brake-forward', ids)
        self.assertIn('atl-22-2a98fc6a4c07', ids)
        self.assertFalse(result['applied'])
        self.assertTrue(all(r['match']['term'] in ('停步', '看向远山') for r in result['results']))
        gaze = next(r for r in result['results'] if r['id'] == 'atl-22-2a98fc6a4c07')
        self.assertIn('近物', gaze['match']['reason'])

    def test_stationary_sentence_is_not_reduced_to_generic_body_tag(self):
        result = discover_choices('女生在春日山径停步看向远山', kind='asset', dimension='action')
        self.assertEqual([r['id'] for r in result['results']], ['bms-action-brake-forward'])

    def test_quiet_breathing_only_retrieves_quiet_state_not_other_phases(self):
        for query in ('呼吸平缓', '呼吸平稳', '呼吸均匀', '她停步后呼吸平缓地望着远处'):
            rows = list_assets(load_asset_catalog(), query=query, dimension='physiology')
            self.assertEqual([r['id'] for r in rows], ['phys-breath-even-rest'], query)
            self.assertNotIn('屏息', json.dumps(rows, ensure_ascii=False))

    def test_unfolding_smile_does_not_reverse_temporal_direction(self):
        for query in ('笑容渐渐展开', '笑意渐渐展开', '笑容展开', '她听到回答后笑容渐渐展开'):
            rows = list_assets(load_asset_catalog(), query=query)
            self.assertEqual([r['id'] for r in rows], ['mouth-motion-smile-emerging'], query)
            self.assertEqual(rows[0]['dimension'], 'mouth_expression')
        fading = list_assets(load_asset_catalog(), query='笑容消退')
        self.assertIn('mouth-motion-smile-fading', [r['id'] for r in fading])
        self.assertNotIn('mouth-motion-smile-emerging', [r['id'] for r in fading])

    def test_lower_lid_lift_does_not_become_upper_lid_blink(self):
        for query in ('下眼睑微微抬起', '下睑轻轻抬起', '人物下眼睑微微抬起'):
            rows = list_assets(load_asset_catalog(), query=query)
            self.assertEqual([r['id'] for r in rows], ['eyelid-motion-lower-subtle-lift'], query)
            self.assertEqual(rows[0]['dimension'], 'eyelids')

    def test_category_word_returns_dimension_guidance_not_specific_states(self):
        for query, dimension in [('呼吸', 'physiology'), ('笑容', 'mouth_expression'), ('眼睑', 'eyelids'),
                                 ('神情', 'expression'), ('动作', 'action')]:
            data = discover_choices(query)
            self.assertEqual(data['results'], [], query)
            self.assertEqual(data['status'], 'no_match')
            self.assertIn(dimension, [r['dimension'] for r in data.get('dimension_suggestions', [])])
            self.assertTrue(all('next_command' in r for r in data['dimension_suggestions']))
            self.assertEqual(list_assets(load_asset_catalog(), query=query), [])

    def test_unknown_state_under_known_category_does_not_invent_a_value(self):
        result = discover_choices('呼吸奇怪地闪烁')
        self.assertEqual(result['results'], [])
        self.assertIn('physiology', [r['dimension'] for r in result.get('dimension_suggestions', [])])

    def test_literal_catalog_notes_with_negation_remain_searchable_without_expansion(self):
        rows = [{'id': 'user-swatch', 'name': '测试色阶', 'dimension': 'palette',
                 'description': '补列仅有未配图的候选说明', 'value': '低饱和色块'}]
        hits = search_rows(rows, '补列仅有未配图', 'asset')
        self.assertEqual([r['id'] for r in hits], ['user-swatch'])
        self.assertEqual(hits[0]['match']['kind'], 'text')

    def test_dimension_filter_never_falls_back_or_suggests_another_dimension(self):
        result = discover_choices('呼吸平缓', dimension='expression')
        self.assertEqual(result['results'], [])
        self.assertEqual(result.get('dimension_suggestions', []), [])
        self.assertEqual(list_assets(load_asset_catalog(), query='下眼睑微微抬起', dimension='appearance'), [])

    def test_negated_state_is_not_mapped_to_positive_candidate(self):
        for query in ('不要呼吸平缓', '笑容不要展开', '不把下眼睑抬起', '不是停步看向远山',
                      '不要屏息但呼吸平缓', '未曾看向远山', '尚未笑容展开', '没有回头', '没回头'):
            result = discover_choices(query)
            self.assertEqual(result['results'], [], query)

    def test_registered_method_alias_is_detected_inside_complete_request(self):
        rows = discover_choices('女生在山径停步，画面使用三分法', kind='method')['results']
        self.assertIn('atl-04-cf9e3946d821', [r['id'] for r in rows])
        hit = next(r for r in rows if r['id'] == 'atl-04-cf9e3946d821')
        self.assertTrue(hit['match']['candidate_only'])
        self.assertEqual(hit['match']['term'], '三分法')

    def test_no_generic_tag_or_arbitrary_ngram_segmentation(self):
        rows = [{'id':'user-breath', 'name':'另一状态', 'dimension':'physiology',
                 'tags':['呼吸'], 'value':'上胸扩张', 'target':'subjects.{subject}.physiology'}]
        self.assertEqual(search_rows(rows, '呼吸平缓', 'asset'), [])
        self.assertEqual(search_rows(rows, '女生在春日山径停步看向远山', 'asset'), [])
        self.assertEqual(discover_choices('春日山径薄雾')['results'], [])

    def test_registered_longest_phrase_avoids_shorter_wrong_motion_stage(self):
        self.assertEqual(registered_phrases('女生停步回身看向远山', ['停步', '停步回身', '看向远山']),
                         ['停步回身', '看向远山'])
        rows = list_assets(load_asset_catalog(), query='女生停步回身看向远山', dimension='action')
        self.assertEqual([r['id'] for r in rows], ['action-step-stop-turn'])

    def test_real_cli_search_apply_compile_preserves_unrelated_fields(self):
        from test_compiler import make_scene, add_subject
        scene = make_scene('portrait')
        add_subject(scene, 'a')
        original_fields = copy.deepcopy(scene['fields'])
        for query, identity, dimension in (
            ('呼吸平缓', 'phys-breath-even-rest', 'physiology'),
            ('笑容渐渐展开', 'mouth-motion-smile-emerging', 'mouth_expression'),
            ('下眼睑微微抬起', 'eyelid-motion-lower-subtle-lift', 'eyelids'),
        ):
            cp = subprocess.run([sys.executable, '-m', 'ds', 'discover', query,
                                 '--kind', 'asset', '--json'], cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(cp.returncode, 0, cp.stderr)
            found = json.loads(cp.stdout)
            self.assertEqual(found['results'][0]['id'], identity)
            cp = subprocess.run([sys.executable, '-m', 'ds', 'assets', 'apply', '-', identity,
                                 '--subject', 'a', '--json'], input=json.dumps(scene),
                                cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
            scene = json.loads(cp.stdout)
            self.assertIn(identity, scene['fields']['subjects.a.' + dimension]['source'])
        self.assertEqual({k: scene['fields'][k] for k in original_fields}, original_fields)
        cp = subprocess.run([sys.executable, '-m', 'ds', 'compile', '-', '--json'],
                            input=json.dumps(scene), cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        compiled = json.loads(cp.stdout)
        self.assertIn('鼻翼维持自然静息开度', compiled['prompt'])
        self.assertIn('嘴角从静息小幅', compiled['prompt'])
        self.assertIn('下眼睑下缘轻轻向上托一点', compiled['prompt'])

    def test_search_preserves_catalog_and_old_list_shape(self):
        catalog = load_asset_catalog()
        before = copy.deepcopy(catalog)
        result = list_assets(catalog, query='下眼睑微微抬起')
        self.assertTrue(result)
        result[0]['value']['description'] = 'changed'
        self.assertEqual(catalog, before)
        cp = subprocess.run([sys.executable, '-m', 'ds', 'assets', 'list', '--query', '呼吸平缓', '--json'],
                            cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertIsInstance(json.loads(cp.stdout), list)
        self.assertEqual(cp.stderr, '')


if __name__ == '__main__':
    unittest.main()
