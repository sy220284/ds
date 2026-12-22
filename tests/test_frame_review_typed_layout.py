import unittest

from ds.frame_review import frame_review_plan, review_frame
from test_compiler import field
from test_frame_review import make_review_scene, receipt


class TypedLayoutReviewTests(unittest.TestCase):
    def scene(self):
        scene = make_review_scene()
        layout = scene['fields']['layout']['value']
        scene['fields']['framing'] = field({
            'shot': '中景', 'visible': ['anchor:face'], 'excluded': ['anchor:shelf'],
        })
        layout['controls'] = {
            'bindings': {'umbrella': 'object:umbrella'},
            'gaze': [{'actor': 'a', 'origin': 'face', 'target': 'object:umbrella',
                      'anchor': 'umbrella', 'direction': 'down_right'}],
            'outline_clearance': [{'a': 'face', 'b': 'umbrella', 'min_gap': .12}],
        }
        return scene

    def test_excluded_anchor_not_requested_in_the_same_frame(self):
        rows = {row['id']: row for row in frame_review_plan(self.scene())['requirements']}
        self.assertIn('framing.excluded:anchor%3Ashelf', rows)
        self.assertNotIn('layout.anchor:shelf', rows)
        self.assertEqual(rows['framing.excluded:anchor%3Ashelf']['label'], '架子不入画')

    def test_typed_gaze_and_clearance_require_review(self):
        scene = self.scene()
        plan = frame_review_plan(scene)
        rows = {row['id']: row for row in plan['requirements']}
        self.assertEqual(rows['layout.gaze:a']['expected']['target'], 'object:umbrella')
        self.assertEqual(rows['layout.clearance:face:umbrella']['expected']['min_gap'], .12)
        observation = receipt(plan)
        observation['items'] = [row for row in observation['items'] if row['id'] != 'layout.gaze:a']
        self.assertEqual(review_frame(scene, observation)['status'], 'incomplete')

    def test_reference_locator_change_invalidates_prior_receipt_without_exporting_locator(self):
        scene = self.scene()
        scene['refs'] = [{'id': 'base', 'role': 'edit_base', 'path': 'fake-first.png', 'note': '内部描述'}]
        original = frame_review_plan(scene)
        self.assertNotIn('fake-first.png', str(original))
        scene['refs'][0]['note'] = '调整内部备注'
        self.assertEqual(frame_review_plan(scene)['plan_id'], original['plan_id'])
        scene['refs'][0]['path'] = 'fake-second.png'
        self.assertNotEqual(frame_review_plan(scene)['plan_id'], original['plan_id'])
