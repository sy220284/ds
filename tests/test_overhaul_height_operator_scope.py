"""The quantifier binds to the figure's frame-height relation, not its word order."""
import unittest
from fractions import Fraction
from copy import deepcopy

from ds.goal_claims import figure_height_claims
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.goal_semantics import goal_literal_issues
from ds.figure_scale import full_figure


class HeightOperatorScopeTests(unittest.TestCase):
    def test_bound_before_occupancy_is_same_typed_constraint(self):
        for phrase, op, lo, hi in (
            ('人物至少占画高六成五', 'gte', Fraction(13,20), None),
            ('身形最多占画面高度的八成', 'lte', None, Fraction(4,5)),
            ('人物全身至多占画高七成', 'lte', None, Fraction(7,10)),
            ('人物身形至少占画高70%', 'gte', Fraction(7,10), None),
        ):
            with self.subTest(phrase=phrase):
                goal='女生在花园，全身，'+phrase
                rows=figure_height_claims({'goal':goal})
                self.assertEqual(len(rows),1)
                row=rows[0]
                self.assertEqual((row.constraint.operator,row.constraint.lower,row.constraint.upper),(op,lo,hi))
                self.assertIsNone(row.height)
                self.assertEqual(goal[row.start:row.end],phrase)

    def test_design_and_strict_replay_use_same_bound(self):
        phrase='身形至少占画高六成五'
        report=create_portraits('女生在山城台阶，全身，'+phrase,count=3)
        self.assertEqual(report['delivery_status'],'ready',report['questions'])
        self.assertIsNone(report['policy']['exact_scale'])
        for option in report['options']:
            scene=option['scene']
            anchor=next(a for a in scene['fields']['layout']['value']['anchors'] if a.get('subject'))
            self.assertTrue(full_figure(anchor))
            self.assertGreaterEqual(anchor['box'][3],.65-1e-9)
            self.assertEqual(option['prompt'].count(phrase),1)
            self.assertTrue(compile_scene(scene,delivery=True)['ok'])
            edited=deepcopy(scene)
            next(a for a in edited['fields']['layout']['value']['anchors'] if a.get('subject'))['box']=[.3,.25,.3,.50]
            self.assertTrue(any(i['code']=='GOAL_LITERAL_CONFLICT' for i in goal_literal_issues(edited)))

    def test_owner_and_ambiguous_dual_operator_stay_conservative(self):
        for goal in ('女生在展馆，雕像至少占画高六成五','女生在展馆，墙上写着“人物至少占画高六成五”'):
            self.assertEqual(figure_height_claims({'goal':goal}),[])
        rows=figure_height_claims({'goal':'女生在花园，人物至少占画高最多七成'})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0].constraint.operator,'unresolved_bound')
        self.assertIsNone(rows[0].height)

class FigurePixelScaleTests(unittest.TestCase):
    def test_approximate_pixel_height_uses_explicit_canvas_only(self):
        phrase='人物约高1600像素'
        goal='女生在天台，全身，画布1080乘1920像素，'+phrase
        rows=figure_height_claims({'goal':goal})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0].constraint.operator,'approx')
        self.assertEqual(rows[0].constraint.lower,Fraction(5,6))
        self.assertIsNone(rows[0].height)
        self.assertEqual(goal[rows[0].start:rows[0].end],phrase)
        report=create_portraits(goal,count=2)
        self.assertEqual(report['delivery_status'],'ready',report['questions'])
        self.assertIsNone(report['policy']['exact_scale'])
        for option in report['options']:
            scene=option['scene']
            anchor=next(a for a in scene['fields']['layout']['value']['anchors'] if a.get('subject'))
            self.assertTrue(full_figure(anchor))
            self.assertAlmostEqual(anchor['box'][3],5/6)
            self.assertIn(phrase,option['prompt'])
            self.assertTrue(compile_scene(scene,delivery=True)['ok'])

    def test_pixel_target_never_borrows_default_or_object_dimensions(self):
        for goal in ('女生在天台，全身，人物约高1600像素',
                     '女生在天台，全身，海报尺寸1080乘1920像素，人物约高1600像素',
                     '女生在天台，全身，墙上写着“画布1080乘1920像素”，人物约高1600像素',
                     '女生在天台，全身，画布1080乘1920像素，画布1440乘2560像素，人物约高1600像素',
                     '女生在天台，全身，画布1080乘1920像素吗？人物约高1600像素'):
            with self.subTest(goal=goal):
                self.assertFalse(figure_height_claims({'goal':goal}))

    def test_exact_pixels_bind_to_delivery_and_current_full_figure(self):
        goal='女生在花园，全身，画布1080乘1920像素，人物高1440像素'
        rows=figure_height_claims({'goal':goal})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0].height,.75)
        report=create_portraits(goal,count=1)
        self.assertEqual(report['delivery_status'],'ready',report['questions'])
        scene=report['options'][0]['scene']
        self.assertTrue(compile_scene(scene,delivery=True)['ok'])
        changed=deepcopy(scene)
        changed['production']['delivery']['height_px']=2560
        changed['production']['delivery']['width_px']=1440
        self.assertFalse(compile_scene(changed,delivery=True)['ok'])

class DeliveryOrientationScopeTests(unittest.TestCase):
    def test_standalone_direction_with_canvas_is_a_bound_constraint(self):
        for goal in ('女生在天台，设定画布1080乘1920像素，竖图，人物约高1600像素',
                     '女生在天台，横图，画布1920乘1080像素，全身'):
            with self.subTest(goal=goal):
                r=create_portraits(goal,count=1)
                self.assertEqual(r['delivery_status'],'ready',r['questions'])
                self.assertTrue(compile_scene(r['options'][0]['scene'],delivery=True)['ok'])

    def test_canvas_and_standalone_direction_cannot_disagree(self):
        from ds.intent_planner import plan_intent
        for goal in ('女生在天台，画布1080乘1920像素，横图',
                     '女生在天台，竖图，画布1920乘1080像素'):
            with self.subTest(goal=goal):
                p=plan_intent(goal)
                self.assertTrue(any(r['path']=='aspect_ratio' for r in p['conflicts']))

    def test_strict_replay_checks_direction_against_current_ratio(self):
        scene=create_portraits('女生在天台，全身，画幅9:16',count=1)['options'][0]['scene']
        scene['goal']='女生在天台，全身，横图'
        self.assertTrue(any(i['code']=='GOAL_LITERAL_CONFLICT' for i in goal_literal_issues(scene)))

    def test_no_inference_from_quoted_direction_or_unbound_orientation(self):
        from ds.intent_planner import plan_intent
        p=plan_intent('女生在天台，画布1080乘1920像素，海报写着“横图”')
        self.assertFalse(any(r['path']=='aspect_ratio' for r in p['conflicts']))
        p=plan_intent('女生在天台，横图')
        self.assertTrue(p['questions'])
