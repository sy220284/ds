"""Typed visibility remains binding even without optional layout controls."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.layout import LayoutError, reframe_plan

ROOT = Path(__file__).resolve().parents[1]


def scene():
    base = json.loads((ROOT / 'examples/02-scene.json').read_text(encoding='utf-8'))
    base['fields']['framing']['value'] = {
        'description': '窗框入画，侧面标牌出画',
        'visible': ['anchor:window'], 'excluded': ['anchor:sign'],
    }
    base['fields']['layout'] = {'status': 'specified', 'value': {'anchors': [
        {'id': 'window', 'label': '远端窗框', 'role': '主视觉', 'keep': False,
         'box': [.1, .2, .12, .5]},
        {'id': 'sign', 'label': '侧面标牌', 'role': '干扰元素', 'keep': False,
         'box': [.6, .3, .1, .2]},
    ]}}
    return base


class TypedVisibilityReframeTests(unittest.TestCase):
    def test_cli_crop_retains_typed_visible_anchor_and_removes_excluded_one(self):
        base = scene()
        result = subprocess.run(
            [sys.executable, '-m', 'ds', 'reframe', '-', '--ratio', '9:16', '--plan', '--json'],
            input=json.dumps(base), capture_output=True, text=True, cwd=ROOT,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        plan = json.loads(result.stdout)
        self.assertEqual(plan['dropped_anchor_ids'], ['sign'])
        self.assertEqual(plan['clipped_anchor_ids'], [])
        anchors = plan['scene']['fields']['layout']['value']['anchors']
        self.assertEqual([row['id'] for row in anchors], ['window'])
        self.assertFalse(any(path.startswith('subjects.') for path in plan['scene']['fields']))
        self.assertEqual(plan['scene']['fields']['framing'], base['fields']['framing'])

    def test_typed_exclusion_cannot_silently_override_keep(self):
        base = scene()
        base['fields']['layout']['value']['anchors'][1]['keep'] = True
        before = deepcopy(base)
        with self.assertRaises(LayoutError) as caught:
            reframe_plan(base, '9:16')
        self.assertEqual(caught.exception.code, 'REFRAME_VISIBILITY_CONFLICT')
        self.assertEqual(caught.exception.details['recommendation']['anchor_ids'], ['sign'])
        self.assertEqual(base, before)

    def test_typed_subject_binding_preserves_every_matching_anchor(self):
        base = scene()
        base['fields']['subjects.visitor.appearance'] = {'status': 'specified', 'value': '访客'}
        anchors = base['fields']['layout']['value']['anchors']
        anchors[0]['subject'] = 'visitor'
        anchors.append({'id': 'coat', 'label': '外套', 'role': '人物', 'keep': False,
                        'subject': 'visitor', 'box': [.12, .72, .13, .15]})
        base['fields']['framing']['value']['visible'] = ['subject:visitor']
        plan = reframe_plan(base, '9:16')
        self.assertEqual(plan['dropped_anchor_ids'], ['sign'])
        self.assertEqual(plan['clipped_anchor_ids'], [])
        self.assertEqual({row['id'] for row in plan['scene']['fields']['layout']['value']['anchors']},
                         {'window', 'coat'})

    def test_legacy_bare_anchor_names_keep_existing_behavior(self):
        base = scene()
        base['fields']['framing']['value'].update(visible=['window'], excluded=['sign'])
        plan = reframe_plan(base, '9:16')
        self.assertEqual(plan['dropped_anchor_ids'], ['sign'])
        self.assertEqual(plan['clipped_anchor_ids'], [])

    def test_identical_alias_does_not_rewrite_unconstrained_layout(self):
        base = scene()
        base['fields']['framing']['value'].pop('excluded')
        before = deepcopy(base)
        plan = reframe_plan(base, '32:18')
        self.assertEqual(plan['kind'], 'identity')
        self.assertEqual(plan['scene'], before)
        self.assertEqual(base, before)
