"""R11 state transitions preserve author decisions across real CLI operations."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'examples/00-portrait-single.json'
PAIR = ROOT / 'examples/01-portrait.json'
HARD = '一位人物，20岁女性或40岁男性'
RESIDUAL = '雨后的街角，一个女生回头微笑，奇妙未解释的灵魂约定'
METHOD = 'atl-05-c808a8a8d8cf'


class IntentTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def cli(self, *args, code=0):
        cp = subprocess.run([sys.executable, '-m', 'ds', *map(str, args), '--json'],
                            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(cp.returncode, code, cp.stdout[:1200] + cp.stderr[:1200])
        self.assertNotIn('Traceback', cp.stderr)
        return json.loads(cp.stdout)

    def write(self, name, value):
        p = self.folder / name
        p.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        return p

    def assert_blocked(self, scene):
        path = self.write('scene.json', scene)
        compiled = self.cli('compile', path, '--delivery', '--require-coordination', '--handoff', code=2)
        self.assertEqual(compiled['prompt_scope'], 'blocked')
        self.assertIsNone(compiled['prompt'])

    def test_round_same_pending_goal_cannot_waive_confirmation(self):
        report = self.folder / 'report.json'
        scene = self.folder / 'selected.json'
        self.cli('create', RESIDUAL, '--count', 1, '--out', report)
        selected = self.cli('choose', report, '--number', 1, '--out', scene)
        self.assertEqual(selected['provenance']['intent_review']['state'], 'pending')
        self.assert_blocked(selected)
        result = self.cli('round', scene, '--goal', RESIDUAL)
        self.assertEqual(result.get('provenance', {}).get('intent_review', {}).get('state'), 'pending')
        self.assert_blocked(result)

    def test_round_same_goal_cannot_erase_stale_value_review(self):
        base = json.loads(BASE.read_text())
        base['goal'] = '强调旧的散文形象'
        base['provenance'] = {
            'original_goal': base['goal'],
            'goal_review': [{'path': 'aesthetics', 'previous_fragments': ['旧的散文形象']}],
        }
        path = self.write('stale-goal.json', base)
        strict = self.cli('compile', path, '--delivery', '--handoff', code=2)
        self.assertIn('GOAL_STALE_VALUE', [row['code'] for row in strict['issues']])
        blocked = self.cli('round', path, '--goal', base['goal'], code=2)
        self.assertIn('GOAL_STALE_VALUE', [row['code'] for row in blocked['issues']])
        new = self.cli('round', path, '--goal', '新的艺术画面')
        self.assertTrue(self.cli('compile', self.write('new-round.json', new), '--delivery')['ok'])

    def test_round_changed_punctuation_does_not_erase_stale_fragment(self):
        base = json.loads(BASE.read_text())
        base['goal'] = '强调旧的散文形象'
        base['provenance'] = {
            'original_goal': base['goal'],
            'goal_review': [{'path': 'aesthetics', 'previous_fragments': ['旧的散文形象']}],
        }
        path = self.write('stale-punctuation.json', base)
        for goal in ('强调旧的散文形象。', '新的艺术方向，但仍强调旧的散文形象'):
            with self.subTest(goal=goal):
                blocked = self.cli('round', path, '--goal', goal, code=2)
                self.assertIn('GOAL_STALE_VALUE', [row['code'] for row in blocked['issues']])
        for goal in ('新的艺术画面', '牌子上写着“旧的散文形象”'):
            with self.subTest(goal=goal):
                result = self.cli('round', path, '--goal', goal)
                self.assertTrue(self.cli('compile', self.write('new-round.json', result), '--delivery')['ok'])

    def test_round_restoring_the_owned_old_field_resolves_its_stale_review(self):
        base = json.loads(BASE.read_text())
        base['goal'] = '强调旧的散文形象'
        base['provenance'] = {
            'original_goal': base['goal'],
            'goal_review': [{'path': 'aesthetics', 'previous_fragments': ['旧的散文形象']}],
        }
        path = self.write('stale-restoration.json', base)
        changes = self.write('restored.json', {'aesthetics': '旧的散文形象'})
        restored = self.cli('round', path, '--goal', base['goal'], '--changes', changes)
        self.assertEqual(restored['fields']['aesthetics']['value'], '旧的散文形象')
        self.assertTrue(self.cli('compile', self.write('restored-round.json', restored), '--delivery')['ok'])

    def test_round_restoring_an_exact_typed_control_resolves_owned_review(self):
        base = json.loads(BASE.read_text())
        base['goal'] = '50mm镜头'
        base['fields']['camera.lens_mm']['value'] = 55
        base['provenance'] = {
            'original_goal': base['goal'],
            'goal_review': [{'path': 'camera.lens_mm', 'previous_fragments': ['50mm镜头']}],
        }
        path = self.write('stale-lens.json', base)
        changes = self.write('lens.json', {'camera.lens_mm': 50})
        restored = self.cli('round', path, '--goal', base['goal'], '--changes', changes)
        self.assertEqual(restored['fields']['camera.lens_mm']['value'], 50)
        self.assertTrue(self.cli('compile', self.write('restored-lens.json', restored), '--delivery')['ok'])

    def test_round_hard_goal_cannot_be_confirmed(self):
        result = self.cli('round', BASE, '--goal', HARD)
        self.assert_blocked(result)
        err = self.cli('confirm-intent', self.write('hard.json', result), '--accept-prose', code=2)
        self.assertEqual(err['error']['code'], 'intent_delivery_blocked')

    def test_relocate_hard_goal_cannot_be_confirmed(self):
        required = self.cli('relocate', BASE)['required']
        plan = {'goal': HARD, 'scene': '新的窗边，有一张浅木桌和一本翻开的书，背景无其他人物',
                'decisions': {row['path']: 'keep' for row in required}}
        result = self.cli('relocate', BASE, '--plan', self.write('relocate.json', plan))
        self.assert_blocked(result)
        err = self.cli('confirm-intent', self.write('hard.json', result), '--accept-prose', code=2)
        self.assertEqual(err['error']['code'], 'intent_delivery_blocked')

    def test_direct_delivery_without_receipt_rejects_single_actor_identity_alternative(self):
        base = json.loads(BASE.read_text())
        base['goal'] = HARD
        receipt = self.cli('compile', self.write('direct.json', base), '--delivery', '--handoff', code=2)
        self.assertEqual(receipt['prompt_scope'], 'blocked')
        self.assertIn('INTENT_HARD_CONFLICT', [row['code'] for row in receipt['issues']])

    def test_direct_hard_guard_is_limited_to_unquoted_single_actor_alternatives(self):
        for source, goal in ((BASE, '牌子写着“20岁女性或40岁男性”'),
                             (BASE, '奇妙未解释的灵魂约定'),
                             (PAIR, '人物分别为20岁女性或40岁男性')):
            with self.subTest(goal=goal):
                from ds.compiler import compile_scene
                base = json.loads(source.read_text())
                base['goal'] = goal
                result = compile_scene(base, delivery=True)
                self.assertTrue(result['ok'], result['issues'])
                self.assertNotIn('INTENT_HARD_CONFLICT', [row['code'] for row in result['issues']])

    def test_merge_preserves_real_method_source_through_inherited_status(self):
        from ds.method_parameter_receipts import trusted_method_parameter_sources
        scene = self.cli('method', 'apply', PAIR, METHOD)
        self.assertEqual(trusted_method_parameter_sources(scene, 'light')['azimuth_deg'], 'catalog_default')
        merged = self.cli('merge', self.write('method.json', scene),
                          self.write('overlay.json', {'fields': {}}))
        self.assertEqual(merged['fields']['light']['status'], 'inherited')
        self.assertEqual(trusted_method_parameter_sources(merged, 'light'), {
            'azimuth_deg': 'catalog_default', 'elevation_deg': 'catalog_default',
            'key_side': 'catalog_default', 'triangle_pct': 'catalog_default'})
        before = self.cli('compile', self.write('before.json', scene), '--delivery')
        after = self.cli('compile', self.write('after.json', merged), '--delivery')
        self.assertEqual(before['prompt'], after['prompt'])

    def test_round_preserves_current_method_sources_without_old_locks(self):
        from ds.method_parameter_receipts import trusted_method_parameter_sources
        scene = self.cli('method', 'apply', PAIR, METHOD)
        result = self.cli('round', self.write('recipe.json', scene), '--goal', '新画面')
        self.assertEqual(trusted_method_parameter_sources(result, 'light'),
                         trusted_method_parameter_sources(scene, 'light'))
        self.assertFalse(any(row.get('locked') for row in result['fields'].values()))

    def test_merge_never_reseals_a_stale_receipt(self):
        from ds.method_parameter_receipts import trusted_method_parameter_sources
        scene = self.cli('method', 'apply', PAIR, METHOD)
        scene['provenance']['method_parameter_receipts']['light']['entry_digest'] = '0' * 64
        merged = self.cli('merge', self.write('stale.json', scene),
                          self.write('overlay.json', {'fields': {}}))
        self.assertIsNone(trusted_method_parameter_sources(merged, 'light'))

    def test_plan_same_value_cannot_drop_an_existing_lock(self):
        base = json.loads(BASE.read_text())
        base['fields']['camera.lens_mm']['locked'] = True
        base_path = self.write('locked.json', base)
        request = {'goal': base['goal'], 'fields': {'camera.lens_mm': {
            **base['fields']['camera.lens_mm'], 'locked': False}}}
        result = self.cli('plan', self.write('request.json', request), '--scene', base_path)
        self.assertIn('locked_field', [row['code'] for row in result['conflicts']])
        self.assertFalse(any(c['can_apply'] for c in result['candidates']))

    def test_plan_same_value_new_lock_is_applied(self):
        base = json.loads(BASE.read_text())
        field = copy.deepcopy(base['fields']['camera.lens_mm'])
        field['locked'] = True
        request = {'goal': base['goal'], 'fields': {'camera.lens_mm': field}}
        preview = self.folder / 'plan.json'
        self.cli('plan', self.write('request.json', request), '--scene', BASE, '--out', preview)
        result = self.cli('apply-plan', preview, '--scene', BASE, '--candidate', 'literal')
        self.assertIs(result['fields']['camera.lens_mm'].get('locked'), True)

    def test_plan_same_value_malformed_metadata_is_rejected(self):
        base = json.loads(BASE.read_text())
        for invalid in ({'locked': 'yes'}, {'source': []}, {'extra': True}):
            with self.subTest(invalid=invalid):
                field = {**base['fields']['camera.lens_mm'], **invalid}
                request = {'goal': base['goal'], 'fields': {'camera.lens_mm': field}}
                result = self.cli('plan', self.write('request.json', request), '--scene', BASE)
                self.assertTrue(result['conflicts'])
                self.assertFalse(any(c['can_apply'] for c in result['candidates']))

    def test_revise_malformed_provenance_is_structured_error(self):
        base = json.loads(BASE.read_text())
        base['provenance'] = []
        result = self.cli('revise', self.write('bad.json', base),
                          '--changes', self.write('changes.json', {'camera.lens_mm': 55}), code=2)
        self.assertFalse(result['ok'])
        self.assertIn('error', result)


if __name__ == '__main__':
    unittest.main()
