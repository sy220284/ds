"""Recommendation quality is planned fit, not points for auto authorship."""
import unittest
from ds.create import create_portraits


class CandidateRankingConvergenceTests(unittest.TestCase):
    def test_authored_window_light_does_not_lose_rank_points(self):
        text='女生在窗边，半身，4:5'
        auto=create_portraits(text,count=3)['options']
        self.assertEqual(len(auto),3)
        expected={r['id']:r['ranking']['score'] for r in auto}
        for light in ('伦勃朗光','蝴蝶光','左侧光','负补光'):
            with self.subTest(light=light):
                rows=create_portraits(text+'，光线：'+light,count=3)['options']
                self.assertEqual({r['id']:r['ranking']['score'] for r in rows},expected)
                for r in rows:
                    self.assertEqual(r['scene']['fields']['light']['value'],light)
                    self.assertEqual(r['ranking']['axes']['light_color']['reason'],'author_light_preserved_not_scored')
                    self.assertIsNone(r['ranking']['axes']['light_color']['score'])
                    self.assertIsNone(r['ranking']['axes']['hierarchy']['score'])

    def test_person_first_landmark_does_not_promote_environment_for_novelty(self):
        report=create_portraits('女生在灯塔海边，全身，竖幅9:16，人物为主',count=5)
        self.assertTrue(report['options'])
        for row in report['options']:
            layout=row['scene']['fields']['layout']['value']
            figure=next(a for a in layout['anchors'] if a.get('subject'))
            landmark=next(a for a in layout['anchors'] if a['id']=='landmark')
            self.assertEqual(layout['attention'][0],figure['id'])
            from ds.atlas_scene_plan import landmark_figure_height
            minimum=round(landmark_figure_height('envfull',9/16,landmark['label']),4)
            self.assertGreaterEqual(figure['box'][3],minimum)
            self.assertGreater(figure['box'][3],.32)
            self.assertEqual(row['ranking']['decision']['primary_read'],'subject')
        self.assertEqual(report['shortfall'],5-len(report['options']))
        self.assertEqual(report['options'][0]['id'],create_portraits('女生在灯塔海边，全身，竖幅9:16，人物为主')['options'][0]['id'])

    def test_diversity_does_not_change_intrinsic_candidate_score(self):
        from ds.composition_policy import rank_candidates
        from ds.intent_planner import plan_intent,apply_plan
        from ds.shot_options import shot_options
        scene=apply_plan(plan_intent({'text':'女生在天台'}),'literal')
        scene['fields']['aspect_ratio']={'status':'specified','value':'4:5'}
        pool=shot_options(scene,expand=True,explore=['natural-snapshot'],atlas_implicit_direction=True,defer_focal=True)['options']
        all_rows=dict((row['id'],rank) for row,rank in rank_candidates(pool,len(pool),scene,contextual=True))
        for row in pool:
            alone=rank_candidates([row],1,scene,contextual=True)[0][1]
            self.assertEqual(all_rows[row['id']]['axes']['light_color'],alone['axes']['light_color'])

    def test_person_first_rank_gate_rejects_unfit_mixed_pool_with_reason(self):
        from copy import deepcopy
        from ds.composition_policy import rank_candidates
        from ds.intent_planner import plan_intent,apply_plan
        from ds.shot_options import shot_options
        goal='女生在灯塔海边，全身，画幅9:16，人物为主'
        scene=apply_plan(plan_intent({'text':goal}),'literal')
        scene['fields']['aspect_ratio']={'status':'specified','value':'9:16'}
        candidates=shot_options(scene,expand=True,explore=['natural-snapshot'],atlas_implicit_direction=True,defer_focal=True)['options']
        good=next(r for r in candidates if r.get('policy',{}).get('landmark_plan'))
        small=deepcopy(good)
        small['id']='synthetic/landmark-right'
        small['box'][3]=.32
        small['policy']['landmark_plan']['anchors'][0]['box'][3]=.32
        wrong=deepcopy(good)
        wrong['id']='synthetic/landmark-left'
        wrong['policy']['landmark_plan']['primary']='landmark'
        excluded=[]
        out=rank_candidates([small,wrong,good],5,scene,contextual=True,excluded=excluded)
        self.assertEqual([r['id'] for r,_ in out],[good['id']])
        self.assertEqual({r['reason'] for r in excluded},{'shot_person_first_reader','shot_person_first_scale'})

    def test_exact_small_environment_figure_stays_legal(self):
        row=create_portraits('女生在灯塔海边，人物只占画高5%，环境为主')['options'][0]
        self.assertAlmostEqual(row['policy']['planned_geometry']['box'][3],.05)
        self.assertEqual(row['ranking']['decision']['primary_read'],'environment')
        distant=create_portraits('女生站在海边灯塔旁，横幅16:9，远景，第一眼看人物全身')['options'][0]
        self.assertEqual(distant['scene']['fields']['layout']['value']['attention'][0],'figure')
        self.assertEqual(distant['ranking']['decision']['primary_read'],'subject')
        tiny_person=create_portraits('女生在灯塔海边，人物只占画高5%，人物为主')['options'][0]
        self.assertAlmostEqual(tiny_person['policy']['planned_geometry']['box'][3],.05)
        self.assertEqual(tiny_person['scene']['fields']['layout']['value']['attention'][0],'figure')

    def test_explicit_first_reader_precedes_secondary_emphasis(self):
        text='女生在灯塔海边，全身，竖幅9:16，第一眼看灯塔，再突出人物'
        report=create_portraits(text,count=5)
        self.assertTrue(report['options'])
        for row in report['options']:
            self.assertEqual(row['scene']['fields']['layout']['value']['attention'][0],'landmark')
            self.assertEqual(row['ranking']['decision']['primary_read'],'environment')
            self.assertFalse(row['ranking']['decision']['person_first'])
        self.assertFalse(report['policy']['facts']['person_first'])
        standalone=create_portraits('女生在灯塔海边，全身，竖幅9:16，第一眼看灯塔，突出人物',count=2)
        self.assertTrue(standalone['options'])
        self.assertTrue(all(r['ranking']['decision']['primary_read']=='environment' and not r['ranking']['decision']['person_first'] for r in standalone['options']))

    def test_primary_cue_requires_whole_author_clause_not_background_or_depiction(self):
        for text in ('女生在海边，人物为主要背景',
                     '女生在海边，广告牌写着人物优先',
                     '女生在海边，海报上写着“人物优先”',
                     '女生在海边，不要人物优先',
                     '女生在海边，不应突出人物',
                     '女生在海边，不要过度突出人物',
                     '女生在海边，无需刻意突出人物',
                     '女生在海边，人物优先不是本镜要求'):
            with self.subTest(text=text):
                from ds.composition_policy import classify_scene
                from ds.intent_planner import plan_intent,apply_plan
                scene=apply_plan(plan_intent({'text':'女生在海边'}),'literal')
                scene['goal']=text
                policy=classify_scene(scene)
                self.assertFalse(policy['facts']['person_first'])
                if '背景' in text or '写着' in text:
                    report=create_portraits(text,count=2)
                    self.assertFalse(report['policy']['facts']['person_first'])
                    self.assertTrue(all(not r['ranking']['decision']['person_first'] for r in report['options']))

    def test_person_first_without_landmark_enters_readable_portrait_scale(self):
        for phrase in ('人物为主','以人物为主','人物优先','突出人物'):
            with self.subTest(phrase=phrase):
                report=create_portraits('女生在海边，'+phrase,count=5)
                self.assertTrue(report['policy']['facts']['person_first'])
                self.assertTrue(report['options'])
                for row in report['options']:
                    self.assertGreaterEqual(row['policy']['planned_geometry']['box'][3],.50)
                    self.assertIn(row['ranking']['decision']['primary_read'],('subject','face'))
                    self.assertEqual(row['scene']['fields']['layout']['value']['attention'][0],'figure')
                self.assertTrue(any(r['reason']=='shot_person_first_scale' for r in report['excluded']))

    def test_zero_admitted_pool_is_explicitly_unavailable(self):
        from unittest.mock import patch
        from ds.workflow import WorkflowError
        with patch('ds.create.rank_candidates',return_value=[]):
            with self.assertRaises(WorkflowError) as raised:
                create_portraits('女生在海边，人物为主',count=5)
        self.assertEqual(raised.exception.code,'shot_unavailable')
        self.assertEqual(raised.exception.details['requested_count'],5)
        self.assertIsInstance(raised.exception.details['excluded'],list)
