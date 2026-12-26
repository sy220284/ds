import unittest
from copy import deepcopy

from test_compiler import add_subject, field, make_scene

try:
    import ds.frame_review as fr
except ModuleNotFoundError as error:
    if error.name != 'ds.frame_review':
        raise
    fr = None


def make_review_scene():
    scene = make_scene('portrait')
    add_subject(scene, 'a')
    scene['fields'].update({
        'framing': field({'shot': '中景', 'visible': ['face', 'umbrella'], 'excluded': ['tag']}),
        'layout': field({
            'anchors': [
                {'id': 'face', 'label': '脸', 'role': '人像', 'box': [.1, .15, .18, .2], 'subject': 'a'},
                {'id': 'umbrella', 'label': '伞柄', 'role': '道具', 'box': [.55, .5, .2, .2]},
                {'id': 'shelf', 'label': '架子', 'role': '背景', 'box': [.8, .2, .1, .2], 'keep': False},
            ],
            'safe': {'left': .04},
            'reserved': [{'id': 'room', 'label': '左下留白', 'box': [.1, .65, .3, .2]}],
            'relations': [{'kind': 'left_of', 'a': 'face', 'b': 'umbrella'}],
            'attention': ['umbrella', 'face'],
        }),
    })
    scene['production'] = {
        'blocking': {
            'objects': {'umbrella': {'kind': 'prop', 'label': '伞'}, 'backup': {'kind': 'prop', 'label': '备用伞'}},
            'actors': {'a': {'hands': {'left': 'object:umbrella'}}},
        },
        'look': {
            'palette': {'blue': {'color': '#112844', 'role': 'accent'}},
            'subjects': {'a': {'garments': [{'id': 'coat', 'region': '上衣', 'colors': {'袖口': 'blue'}}]}},
        },
    }
    return scene


def receipt(plan, **updates):
    return {'plan_id': plan['plan_id'], 'items': [
        {'id': row['id'], 'state': updates.get(row['id'], 'pass'),
         **({'note': '合成测试观测：仅验证准入合同'} if row.get('evidence_required') else {})}
        for row in plan['requirements']
    ]}


class FrameReviewTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(fr, 'Expected ds.frame_review offline feature to exist')

    def test_plan_builds_stable_explicit_checks_not_prose_or_inventory(self):
        scene = make_review_scene()
        plan = fr.frame_review_plan(scene)
        rows = {row['id']: row for row in plan['requirements']}
        self.assertEqual(plan['scope'], 'manual_visual_observations')
        self.assertFalse(plan['media_read'])
        self.assertIn('framing.visible:umbrella', rows)
        self.assertIn('framing.excluded:tag', rows)
        self.assertIn('layout.anchor:face', rows)
        self.assertIn('layout.reserved:room', rows)
        self.assertIn('layout.safe:left', rows)
        self.assertIn('layout.attention', rows)
        self.assertIn('layout.relation:left_of:face:umbrella', rows)
        self.assertIn('blocking.hand:a:left', rows)
        self.assertTrue(any('袖口' in row['label'] and row['expected']['color'] == '#112844'
                            for row in rows.values() if row['kind'] == 'wardrobe_color'))
        self.assertFalse(rows['layout.anchor:shelf']['required'])
        self.assertTrue(rows['framing.visible:umbrella']['required'])
        self.assertNotIn('backup', str(rows))
        self.assertNotIn('雀斑', str(rows))
        reordered = deepcopy(scene)
        reordered['fields'] = dict(reversed(list(scene['fields'].items())))
        self.assertEqual(fr.frame_review_plan(reordered), plan)
        moved = deepcopy(scene)
        moved['fields']['layout']['value']['anchors'][0]['box'][0] = .2
        next_plan = fr.frame_review_plan(moved)
        self.assertNotEqual(next_plan['plan_id'], plan['plan_id'])
        self.assertEqual([r['id'] for r in next_plan['requirements']],
                         [r['id'] for r in plan['requirements']])
        plan['requirements'][0]['expected']['mutated'] = True
        self.assertNotIn('mutated', str(scene))

    def test_explicit_must_show_is_scope_bound_and_free_text_is_not(self):
        scene = make_review_scene()
        scene['fields']['subjects.a.action'] = field({'description': '拿伞', 'must_show': ['left-hand']})
        scene['fields']['subjects.a.pose'] = field('脚和路沿必须可见')
        plan = fr.frame_review_plan(scene)
        intent = [row for row in plan['requirements'] if row['kind'] == 'must_show']
        self.assertEqual(len(intent), 1)
        self.assertEqual(intent[0]['expected'], {'target': 'left-hand', 'subject': 'a'})
        self.assertTrue(intent[0]['required'])
        self.assertNotIn('路沿', str(plan['requirements']))

    def test_complete_manual_receipt_can_pass_without_media_check(self):
        scene = make_review_scene()
        plan = fr.frame_review_plan(scene)
        observations = receipt(plan)
        result = fr.review_frame(scene, observations)
        self.assertEqual(result['status'], 'passed')
        self.assertTrue(result['ok'])
        self.assertTrue(result['ready'])
        self.assertFalse(result['media_read'])
        self.assertEqual(result['counts']['pass'], len(plan['requirements']))
        self.assertEqual(result['counts']['unknown'], 0)

    def test_unknown_and_omitted_are_incomplete_and_fail_has_precedence(self):
        scene = make_review_scene()
        plan = fr.frame_review_plan(scene)
        observations = receipt(plan, **{'layout.anchor:face': 'unknown'})
        observations['items'] = [row for row in observations['items']
                                 if row['id'] != 'framing.excluded:tag']
        result = fr.review_frame(scene, observations)
        self.assertEqual(result['status'], 'incomplete')
        self.assertFalse(result['ready'])
        self.assertEqual(result['counts']['unknown'], 2)
        self.assertEqual(result['counts']['missing'], 1)
        observations['items'].append({'id': 'framing.excluded:tag', 'state': 'fail'})
        result = fr.review_frame(scene, observations)
        self.assertEqual(result['status'], 'failed')
        self.assertFalse(result['ready'])

    def test_explicit_not_applicable_only_for_optional_with_reason(self):
        scene = make_review_scene()
        plan = fr.frame_review_plan(scene)
        observations = receipt(plan, **{'layout.anchor:shelf': 'not_applicable'})
        shelf = next(row for row in observations['items'] if row['id'] == 'layout.anchor:shelf')
        with self.assertRaises(fr.FrameReviewError) as caught:
            fr.review_frame(scene, observations)
        self.assertEqual(caught.exception.code, 'FRAME_REVIEW_NA_REASON_REQUIRED')
        shelf['note'] = '任选架子在取景外'
        self.assertEqual(fr.review_frame(scene, observations)['status'], 'passed')
        face = next(row for row in observations['items'] if row['id'] == 'layout.anchor:face')
        face.update(state='not_applicable', note='却不出现')
        with self.assertRaises(fr.FrameReviewError) as caught:
            fr.review_frame(scene, observations)
        self.assertEqual(caught.exception.code, 'FRAME_REVIEW_REQUIRED_NA')

    def test_rejects_stale_plan_duplicate_id_unknown_id_and_invalid_states(self):
        scene = make_review_scene()
        plan = fr.frame_review_plan(scene)
        first = receipt(plan)
        stale = deepcopy(first)
        stale['plan_id'] = 'old'
        dup = deepcopy(first)
        dup['items'].append(dup['items'][0])
        unknown = deepcopy(first)
        unknown['items'][0]['id'] = 'unknown:id'
        invalid = deepcopy(first)
        invalid['items'][0]['state'] = True
        for observations, code in (
            (stale, 'FRAME_REVIEW_STALE_PLAN'), (dup, 'FRAME_REVIEW_DUPLICATE_ITEM'),
            (unknown, 'FRAME_REVIEW_UNKNOWN_ITEM'), (invalid, 'FRAME_REVIEW_INVALID_STATE'),
        ):
            with self.subTest(code=code), self.assertRaises(fr.FrameReviewError) as caught:
                fr.review_frame(scene, observations)
            self.assertEqual(caught.exception.code, code)

    def test_no_structured_requirements_does_not_vacuously_pass(self):
        scene = make_scene()
        plan = fr.frame_review_plan(scene)
        self.assertEqual(plan['requirements'], [])
        result = fr.review_frame(scene, {'plan_id': plan['plan_id'], 'items': []})
        self.assertFalse(result['ready'])
        self.assertEqual(result['status'], 'not_configured')

    def test_exact_screen_text_is_manual_and_manifest_sizes_are_not(self):
        scene = make_review_scene()
        scene["production"]["delivery"] = {
            "count": 1, "independent": True, "width_px": 1800, "height_px": 1200,
            "format": "png", "text": {"mode": "exact", "content": "雨后\n站台"},
        }
        plan = fr.frame_review_plan(scene)
        checks = {row["id"]: row for row in plan["requirements"]}
        self.assertEqual(checks["delivery.text"]["expected"], {"mode": "exact", "content": "雨后\n站台"})
        self.assertNotIn("width_px", str(checks))
        scene["production"]["delivery"]["text"] = {"mode": "unspecified"}
        self.assertNotIn("delivery.text", {row["id"] for row in fr.frame_review_plan(scene)["requirements"]})

    def test_schema_keeps_submission_and_status_separate(self):
        schema = fr.frame_review_schema()
        self.assertEqual(schema['states'], ['pass', 'fail', 'unknown', 'not_applicable'])
        self.assertFalse(schema['media_read'])


if __name__ == '__main__':
    unittest.main()
