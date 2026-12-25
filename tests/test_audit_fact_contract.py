import json
import unittest
from pathlib import Path

from ds.create import create_portraits
from ds.draft import build_draft
from ds.compiler import compile_scene


class FactContractTests(unittest.TestCase):
    def created(self, text):
        result = create_portraits(text, count=1)
        return result, result['options'][0]['scene']

    def test_same_clause_identity_is_not_erased_by_negative_behavior(self):
        base = json.loads((Path(__file__).resolve().parents[1]/'examples/00-portrait-single.json').read_text())
        fields = {k:v for k,v in base['fields'].items() if k not in ('subjects.a.appearance','subjects.a.hair')}
        for goal in ('35岁男士不看镜头','35岁男士不要摆拍，靠在窗边'):
            with self.subTest(goal=goal):
                result = build_draft({'profile':'portrait','goal':goal,'subjects':['a'],'fields':fields})
                appearance = result['scene']['fields']['subjects.a.appearance']['value']
                self.assertIn('35岁', appearance)
                self.assertIn('男士', appearance)
                self.assertNotIn('女性', appearance)
                self.assertTrue(compile_scene(result['scene'],delivery=True)['ok'])

    def test_location_action_and_gaze_are_not_swallowed(self):
        for tail, axis in [('玩手机','action'), ('握着咖啡','hand_gesture'), ('手里有一朵花','hand_gesture'), ('看书','action'), ('望向海面','gaze')]:
            with self.subTest(tail=tail):
                result, scene = self.created('女生在海边'+tail)
                self.assertEqual(scene['fields']['scene']['value'], '在海边')
                self.assertIn(tail, str(scene['fields'][f'subjects.a.{axis}']['value']))
                self.assertEqual(result['delivery_status'],'ready')
                if axis != 'gaze':
                    self.assertNotIn('不持道具', str(scene['fields'].get('subjects.a.hand_gesture',{}).get('value','')))
                if tail in ('玩手机','看书','望向海面'):
                    self.assertNotEqual(scene['fields'].get('subjects.a.gaze',{}).get('source'),'default:atlas-quality-v1')

    def test_unknown_location_tail_remains_pending(self):
        result, scene = self.created('女生在海边嘴角凝住')
        self.assertEqual(scene['fields']['scene']['value'], '在海边')
        self.assertEqual(result['delivery_status'],'needs_confirmation')
        self.assertFalse(compile_scene(scene,delivery=True)['ok'])

    def test_excluded_landmark_never_becomes_keep_anchor(self):
        result, scene = self.created('女生在灯塔海边，不要灯塔入画，远景16:9')
        self.assertEqual(result['delivery_status'],'ready')
        self.assertIn('灯塔海边',scene['fields']['scene']['value'])
        self.assertFalse(any(a.get('label')=='灯塔' for a in scene['fields']['layout']['value']['anchors']))
        self.assertNotIn('地标', str(scene['fields'].get('light',{}).get('value','')))
        self.assertTrue(compile_scene(scene,delivery=True)['ok'])

    def test_explicit_excluded_carriers_do_not_reappear_in_automatic_light_or_depth(self):
        for goal, forbidden in [('女生在雨后街角，不要地面反光，16:9',('地面反射','地面反光')),
                                ('女生在鸟居下，不要鸟居入画，4:5',('鸟居','建筑结构')),
                                ('女生在公园，不要树木入画，4:5',('枝叶','近远植被'))]:
            with self.subTest(goal=goal):
                _, scene = self.created(goal)
                evidence = ' '.join(str(scene['fields'].get(k,{}).get('value','')) for k in ('light','depth','composition'))
                self.assertFalse(any(word in evidence for word in forbidden), evidence)

    def test_night_cue_prevents_daytime_light(self):
        for goal in ('女生在深夜海边，16:9','女生在凌晨海边，16:9','女生在雨夜街角，16:9','女生在海边，夜里，16:9'):
            with self.subTest(goal=goal):
                _, scene = self.created(goal)
                light = scene['fields'].get('light',{}).get('value','')
                self.assertNotIn('侧向天光照亮', light)
                self.assertNotIn('开敞天光', light)
                self.assertNotIn('选择来自开敞方向的侧光', light)
                self.assertIn('夜间', light)

    def test_identity_negation_does_not_assert_the_excluded_default(self):
        from ds.person_defaults import preset_fields
        fields = preset_fields({}, ['subjects.a.'], {'goal':'人物，不是女性，不要披肩散发'})
        self.assertNotIn('女性', fields['subjects.a.appearance']['value'])
        self.assertNotIn('subjects.a.hair',fields)

    def test_window_exclusion_and_explicit_frame_method_block(self):
        from ds.workflow import WorkflowError
        with self.assertRaises(WorkflowError):
            create_portraits('女生在窗边，不要窗框入画，框中框，4:5',count=1)

    def test_standalone_night_time_is_literal_not_unresolved(self):
        result, scene = self.created('女生在海边，夜里，16:9')
        self.assertEqual(scene['fields']['time_of_day']['value'], '夜里')
        self.assertEqual(result['delivery_status'],'ready')

    def test_explicit_non_exclusion_does_not_hide_carrier(self):
        from ds.author_facts import excluded_carriers
        from ds.atlas_scene_plan import landmark_for
        fields = {'scene':{'status':'specified','value':'灯塔海边'},
                  'negative':{'status':'specified','value':'不要灯塔太亮'}}
        self.assertEqual(excluded_carriers(fields),frozenset())
        self.assertEqual(landmark_for(fields),'灯塔')
        fields['negative']['value'] = '画面中的文字“不要灯塔入画”'
        self.assertEqual(landmark_for(fields),'灯塔')

    def test_editing_exclusion_cannot_leave_stale_keep_anchor_admitted(self):
        _, scene = self.created('女生在灯塔海边，远景16:9')
        self.assertTrue(any(a.get('label')=='灯塔' for a in scene['fields']['layout']['value']['anchors']))
        # Raw authored overlay is checked at strict compile too, not only the
        # fresh create proposal function.
        scene['fields']['negative']={'status':'specified','value':'不要灯塔入画'}
        self.assertFalse(compile_scene(scene,delivery=True)['ok'])

    def test_explicit_light_is_preserved_in_night_context(self):
        _, scene = self.created('女生在雨夜街角，光线：霓虹侧逆光，16:9')
        self.assertEqual(scene['fields']['light']['value'],'霓虹侧逆光')
        self.assertEqual(scene['fields']['light']['source'],'intent:literal')

    def test_scope_not_infer_identity_from_quotes_or_question(self):
        from ds.author_facts import scoped_matches
        spans = scoped_matches('35岁男士不看镜头，海报“20岁女性”，是不是老年人？',r'\d+岁|男士|女性|老年',physical_owner=True)
        self.assertEqual([(x.text,x.state) for x in spans],
                         [('35岁','affirmed'),('男士','affirmed'),('老年','uncertain')])

    def test_seated_on_steps_still_owns_location(self):
        result, scene = self.created('女生在台阶上坐着')
        self.assertEqual(result['delivery_status'],'ready')
        self.assertEqual(scene['fields']['scene']['value'],'在台阶上')
        self.assertIn('坐着',scene['fields']['subjects.a.pose']['value'])

    def test_direct_goal_exclusion_blocks_stale_keep_anchor(self):
        _, scene = self.created('女生在灯塔海边，远景16:9')
        self.assertTrue(any(a.get('label')=='灯塔' for a in scene['fields']['layout']['value']['anchors']))
        scene['goal'] += '，不要灯塔入画'
        self.assertFalse(compile_scene(scene,delivery=True)['ok'])

    def test_explicit_negative_label_is_consumed(self):
        result,scene=self.created('女生在灯塔海边，排除项：不要灯塔入画，远景16:9')
        self.assertEqual(result['delivery_status'],'ready')
        self.assertIn('不要灯塔入画',scene['fields']['negative']['value'])
        self.assertFalse(any(a.get('label')=='灯塔' for a in scene['fields']['layout']['value']['anchors']))

    def test_literal_identity_completion_respects_negated_missing_axes(self):
        for text, forbidden in [('35岁人物，不要女性，海边','女性'),
                                ('女生，不要20岁，海边','20岁'),
                                ('人物，不是35岁男性，海边','男性')]:
            with self.subTest(text=text):
                _,scene=self.created(text)
                self.assertNotIn(forbidden,scene['fields']['subjects.a.appearance']['value'])

    def test_compound_identity_negation_does_not_assert_gender(self):
        from ds.person_defaults import preset_fields
        fields=preset_fields({},['subjects.a.'],{'goal':'不是35岁男士'})
        self.assertNotIn('男士',fields['subjects.a.appearance']['value'])
        self.assertNotIn('35岁',fields['subjects.a.appearance']['value'])

    def test_negative_action_about_photo_does_not_erase_physical_identity(self):
        from ds.person_defaults import preset_fields
        fields=preset_fields({}, ['subjects.a.'],{'goal':'35岁男士不拍照片，海边'})
        self.assertIn('35岁男士',fields['subjects.a.appearance']['value'])

    def test_represented_night_is_not_real_scene_time(self):
        from ds.author_facts import night_evidence
        self.assertIsNone(night_evidence({'goal':'女生在海边，照片里是夜景','fields':{}}))

    def test_coordinated_exclusion_list_blocks_each_visible_carrier(self):
        for goal in ('女生在灯塔海边，不要灯塔、教堂入画，远景16:9',
                     '女生在灯塔海边，不要灯塔和教堂入画，远景16:9'):
            with self.subTest(goal=goal):
                _,scene=self.created(goal)
                self.assertFalse(any(a.get('label')=='灯塔' for a in scene['fields']['layout']['value']['anchors']))

    def test_raw_goal_change_cannot_reuse_incompatible_auto_light_depth(self):
        for text,change in [('女生在雨后街角，16:9','不要地面反光'),
                            ('女生在公园，4:5','不要树木入画'),
                            ('女生在海边，16:9','深夜')]:
            with self.subTest(change=change):
                _,scene=self.created(text)
                scene['goal']+='，'+change
                self.assertFalse(compile_scene(scene,delivery=True)['ok'])
