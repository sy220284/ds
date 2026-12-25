import unittest
from ds.create import create_portraits
from ds.intent_planner import plan_intent


class FlowDeliveryTests(unittest.TestCase):
    def test_pending_intent_survives_scene_and_blocks_delivery(self):
        from ds.validation.scene_validation import validate_scene
        from ds.compiler import compile_scene
        report = create_portraits('女生在海边，嘴角凝住')
        self.assertEqual(report['delivery_status'], 'needs_confirmation')
        self.assertEqual(report['options'][0]['prompt_scope'], 'draft_preview')
        scene = report['options'][0]['scene']
        self.assertTrue(validate_scene(scene)['ok'])
        compiled = compile_scene(scene, delivery=True)
        self.assertFalse(compiled['ok'])
        self.assertIn('INTENT_CONFIRMATION_REQUIRED', [row['code'] for row in compiled['issues']])
        self.assertIn('嘴角凝住', report['options'][0]['prompt'])

    def test_accepted_prose_is_exact_and_does_not_waive_other_gates(self):
        from ds.flow_contract import confirm_intent
        from ds.compiler import compile_scene
        scene = create_portraits('女生在海边，嘴角凝住')['options'][0]['scene']
        approved = confirm_intent(scene)
        self.assertTrue(compile_scene(approved, delivery=True)['ok'])
        approved['goal'] += '，改变作者目标'
        self.assertFalse(compile_scene(approved, delivery=True)['ok'])

    def test_plan_apply_persists_unresolved_intent(self):
        from ds.intent_planner import apply_plan
        from ds.compiler import compile_scene
        plan = plan_intent({'text': '女生在海边，嘴角凝住，半身，4:5，自然摄影'})
        scene = apply_plan(plan, 'literal')
        self.assertIn('intent_review', scene['provenance'])
        self.assertIn('INTENT_CONFIRMATION_REQUIRED', [row['code'] for row in compile_scene(scene, delivery=True)['issues']])

    def test_pending_plan_shot_selection_stays_draft(self):
        from ds.intent_planner import apply_plan
        from ds.shot_options import shot_options
        from ds.compiler import compile_scene
        plan = plan_intent({'text': '女生在海边，嘴角凝住，4:5'})
        scene = apply_plan(plan, 'literal')
        selected = shot_options(scene, expand=True, explore=['natural-snapshot'],
                                select='natural-snapshot/waist-center')
        self.assertEqual(selected['provenance']['intent_review']['state'], 'pending')
        self.assertFalse(compile_scene(selected, delivery=True)['ok'])

    def test_malformed_review_never_disappears_during_shot_preview(self):
        from ds.shot_options import shot_options
        from ds.intent_planner import apply_plan
        from ds.workflow import WorkflowError
        scene = apply_plan(plan_intent({'text':'女生在海边，4:5'}),'literal')
        for invalid in ([], {'original_goal':scene['goal'],'intent_review':None},
                        {'intent_review':{'state':'pending','goal':scene['goal'],'questions':['?']}}):
            with self.subTest(invalid=invalid):
                broken={**scene,'provenance':invalid}
                with self.assertRaises(WorkflowError):
                    shot_options(broken,expand=True,explore=['natural-snapshot'])
