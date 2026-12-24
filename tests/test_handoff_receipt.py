"""An opt-in compact receipt must not change renderer admission or prompt."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from test_cli import run_cli


def scene():
    def f(value, **meta):
        return {'status': 'specified', 'value': value, **meta}
    return {'schema_version': 1, 'profile': 'portrait', 'detail_level': 'core',
            'goal': '保留人物身份，安静的摄影棚肖像',
            'fields': {'scene': f('安静的摄影棚'), 'composition': f('人物在画面中央'),
                       'framing': f('全身'), 'aspect_ratio': f('3:4'), 'style': f('自然摄影'),
                       'subjects.a.appearance': f('成年女性', locked=True),
                       'subjects.a.hair': f('披肩散发'), 'negative': f('不出现水印'),
                       'layout': f({'anchors': [{'id': 'person', 'label': '人物全身', 'role': '人物',
                           'subject': 'a', 'box': [0.3, 0.1, 0.4, 0.8]}], 'attention': ['person']})},
            'refs': [{'id': 'portrait-reference', 'role': 'identity', 'subject': 'a', 'path': 'synthetic-face.png'}],
            'production': {
                'reference_bindings': [{'ref_id': 'portrait-reference', 'subject': 'a', 'parts': ['face'],
                                        'regions': {'face': [0.2, 0.1, 0.4, 0.5]}}],
                'reference_edits': [{'ref_id': 'portrait-reference', 'target': 'region:face',
                                     'policy': 'preserve', 'evidence': 'observed'}],
                'delivery': {'count': 1, 'independent': True, 'width_px': 1200, 'height_px': 1600,
                             'format': 'png', 'alpha': False}},
            'coherence': {'fixed': {'style': '自然摄影'}}}


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode('utf-8')).hexdigest()


def backend(mode='conditioned'):
    return {'name': 'synthetic-adapter', 'evidence': 'declared',
            'sizes': [{'width_px': 1200, 'height_px': 1600}],
            'layout_controls': {'evidence': 'declared', 'features': {'regions': mode}}}


class HandoffReceiptTests(unittest.TestCase):
    def compile(self, s, *args, handoff=True, style='compact'):
        p = run_cli('compile', '-', '--delivery', '--require-coordination', '--prompt-style', style,
                    '--json', *(['--handoff'] if handoff else []), *args, data=json.dumps(s, ensure_ascii=False))
        self.assertFalse(p.stderr, p.stderr)
        return p.returncode, json.loads(p.stdout)

    def test_opt_in_receipt_retains_prompt_constraints_refs_and_hash_without_full_trace(self):
        s = scene()
        code, original = self.compile(s, handoff=False)
        self.assertEqual(code, 0, original)
        code, receipt = self.compile(s)
        self.assertEqual(code, 0, receipt)
        self.assertEqual(receipt['handoff_version'], 1)
        self.assertEqual(receipt['status'], 'admitted')
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['prompt'], original['prompt'])
        self.assertEqual(receipt['coordination_status'], original['coordination_status'])
        self.assertEqual(receipt['issues'], original['issues'])
        self.assertEqual(receipt['source_scene_sha256'], digest(s))
        self.assertEqual(receipt['refs'], s['refs'])
        self.assertEqual(receipt['reference_bindings'], s['production']['reference_bindings'])
        self.assertEqual(receipt['reference_edits'], s['production']['reference_edits'])
        self.assertEqual(receipt['delivery'], s['production']['delivery'])
        self.assertEqual(receipt['author_constraints']['locked_fields']['subjects.a.appearance'], s['fields']['subjects.a.appearance'])
        self.assertEqual(receipt['author_constraints']['coherence'], s['coherence'])
        self.assertEqual(receipt['author_constraints']['negative'], s['fields']['negative'])
        self.assertEqual(receipt['prompt_projection']['omitted'], original['prompt_projection']['omitted'])
        self.assertNotIn('lines', receipt['prompt_projection'])
        self.assertFalse(receipt['backend_called'])
        self.assertEqual(receipt['actual_image'], 'not_inspected')
        for key in ('scene', 'sections', 'prompt_blocks'):
            self.assertNotIn(key, receipt)
            self.assertIn(key, original)
        self.assertNotIn('handoff_version', original)
        self.assertLess(len(json.dumps(receipt, ensure_ascii=False)), len(json.dumps(original, ensure_ascii=False)))

    def test_source_hash_tracks_raw_input_and_not_key_order_or_inserted_defaults(self):
        s = scene()
        s['fields'].pop('subjects.a.hair')
        _, receipt = self.compile(s)
        self.assertEqual(receipt['source_scene_sha256'], digest(s))
        reordered = dict(reversed(list(s.items())))
        _, same = self.compile(reordered)
        self.assertEqual(same['source_scene_sha256'], receipt['source_scene_sha256'])
        changed = deepcopy(s); changed['goal'] += '。'
        _, different = self.compile(changed)
        self.assertNotEqual(different['source_scene_sha256'], receipt['source_scene_sha256'])

    def test_conditioned_and_blocked_backend_keep_exact_preflight_diagnostics(self):
        s = scene()
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'backend.json'
            p.write_text(json.dumps(backend()), encoding='utf-8')
            args = ('--backend', str(p), '--layout-control', 'regions=required')
            code, full = self.compile(s, *args, handoff=False)
            self.assertEqual(code, 0, full)
            code, receipt = self.compile(s, *args)
            self.assertEqual(code, 0, receipt)
            self.assertEqual(receipt['render_preflight'], full['render_preflight'])
            self.assertEqual(receipt['render_preflight']['layout_preflight']['handoff']['regions'][0]['box'], [0.3, 0.1, 0.4, 0.8])
            p.write_text(json.dumps(backend('prompt_only')), encoding='utf-8')
            code, receipt = self.compile(s, *args)
            self.assertEqual(code, 2, receipt)
            self.assertFalse(receipt['ok'])
            self.assertFalse(receipt['prompt'])
            self.assertEqual(receipt['status'], 'blocked')
            self.assertEqual(receipt['error']['code'], 'render_preflight_blocked')
            self.assertEqual(receipt['render_preflight']['status'], 'layout_blocked')
            self.assertIsNone(receipt['render_preflight']['layout_preflight']['handoff'])
            self.assertEqual(receipt['source_scene_sha256'], digest(s))

    def test_coordination_and_prompt_budget_cannot_be_bypassed(self):
        s = scene()
        s['production']['blocking'] = {'objects': {'book': {'kind': 'prop', 'label': '旧书'},
            'cup': {'kind': 'prop', 'label': '杯子'}},
            'actors': {'a': {'hands': {'left': 'object:book', 'right': 'object:cup'}}}}
        code, receipt = self.compile(s)
        self.assertEqual(code, 2, receipt)
        self.assertFalse(receipt['ok'])
        self.assertFalse(receipt['prompt'])
        self.assertEqual(receipt['coordination_status'], 'needs_review')
        self.assertIn('COORDINATION_REVIEW_REQUIRED', {i['code'] for i in receipt['issues']})
        code, receipt = self.compile(scene(), '--max-chars', '1')
        self.assertEqual(code, 2, receipt)
        self.assertEqual(receipt['error']['code'], 'prompt_too_long')
        self.assertFalse(receipt['prompt'])

    def test_full_and_legacy_receipts_preserve_exact_style_prompt(self):
        for name in ('full', 'legacy'):
            with self.subTest(style=name):
                code, full = self.compile(scene(), handoff=False, style=name)
                self.assertEqual(code, 0, full)
                code, receipt = self.compile(scene(), style=name)
                self.assertEqual(code, 0, receipt)
                self.assertEqual(receipt['prompt'], full['prompt'])

    def test_start_and_plan_distinguish_final_receipt_from_draft_prompt(self):
        p = run_cli('start', '--json')
        guide = json.loads(p.stdout)
        commands = guide['steps'][2]['commands']
        self.assertTrue(any('--delivery --require-coordination' in c and '--handoff --json' in c for c in commands))
        self.assertTrue(any('prompt.txt' in c for c in commands))
        from ds.intent_planner import plan_intent, summarize_plan
        plan = plan_intent('无人庭院，构图：中央构图；景别：全景；画幅：3:2；风格：自然摄影')
        for view in (plan, summarize_plan(plan, saved_path='plan.json')):
            self.assertTrue(any('--delivery --require-coordination' in c and '--handoff --json' in c for c in view['next_commands']))

    def test_frame_visibility_trace_preserved_without_reintroducing_hidden_prompt(self):
        s = scene()
        s['goal'] = '摄影棚的静态场景'
        s['fields']['framing']['value'] = {'subject_visibility': {'a': {'mode': 'offscreen'}}}
        s['production'].pop('reference_edits')
        code, full = self.compile(s, handoff=False)
        self.assertEqual(code, 0, full)
        code, receipt = self.compile(s)
        self.assertEqual(code, 0, receipt)
        self.assertEqual(receipt['prompt'], full['prompt'])
        self.assertNotIn('成年女性', receipt['prompt'])
        self.assertEqual(receipt['frame_projection'], full['frame_projection'])
        self.assertEqual(receipt['author_constraints']['locked_fields']['subjects.a.appearance'], s['fields']['subjects.a.appearance'])

    def test_explicit_json_required_for_handoff(self):
        p = run_cli('compile', '-', '--handoff', data=json.dumps(scene()))
        self.assertEqual(p.returncode, 2)
        self.assertFalse(p.stdout)
        self.assertEqual(json.loads(p.stderr)['error']['code'], 'handoff_json_required')


if __name__ == '__main__':
    unittest.main()
