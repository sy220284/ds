"""Actual A/B revealed finite local hand-held cues missed by one parser path."""
import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.frame_review import frame_review_plan


class VisualHeldObjectFollowup(unittest.TestCase):
    def test_same_finite_object_in_standalone_and_location_tail(self):
        for text, literal in (
            ('女生在深夜街道手里握着咖啡，竖幅4:5','手里握着咖啡'),
            ('女生在深夜街道，手里握着咖啡，竖幅4:5','手里握着咖啡'),
            ('女生站在海边台阶上，手里拿着一本书，竖幅4:5','手里拿着一本书'),
            ('女生在海边手中端着一杯咖啡，4:5','手中端着一杯咖啡'),
        ):
            with self.subTest(text=text):
                report=create_portraits(text,count=1)
                self.assertEqual(report['delivery_status'],'ready')
                scene=report['options'][0]['scene']
                self.assertEqual(scene['fields']['subjects.a.hand_gesture']['value'],literal)
                self.assertEqual(scene['fields']['subjects.a.hand_gesture']['source'],'intent:literal')
                self.assertTrue(compile_scene(scene,delivery=True)['ok'])
                rows=frame_review_plan(scene)['requirements']
                self.assertTrue(any(r.get('expected',{}).get('declared')==literal and r.get('required') for r in rows))
                self.assertNotIn('不持道具',report['options'][0]['prompt'])

    def test_unproven_or_quoted_held_object_does_not_become_author_gesture(self):
        for text in ('女生在海边不要手里握着咖啡，4:5','女生在海边手里握着咖啡吗？4:5','女生在海边海报“手里握着咖啡”，4:5'):
            with self.subTest(text=text):
                from ds.intent_planner import plan_intent, apply_plan
                scene=apply_plan(plan_intent({'text':text}),'literal')
                row=scene['fields'].get('subjects.a.hand_gesture',{})
                self.assertNotEqual(row.get('source'),'intent:literal')

    def test_local_phone_and_coffee_default_complete_body_and_explicit_half_preserved(self):
        from ds.figure_scale import full_figure
        for text in ('女生在海边玩手机','女生在深夜街道手里握着咖啡'):
            with self.subTest(text=text):
                for suffix, ratio in (('', '9:16'), ('，4:5', '4:5')):
                    report=create_portraits(text+suffix,count=5)
                    self.assertEqual(report['delivery_status'],'ready')
                    self.assertEqual(len(report['options']),5)
                    for option in report['options']:
                        scene=option['scene']
                        self.assertEqual(scene['fields']['aspect_ratio']['value'],ratio)
                        anchor=next(a for a in scene['fields']['layout']['value']['anchors'] if a.get('subject')=='a')
                        self.assertTrue(full_figure(anchor),option['id'])
                        self.assertNotIn('不持道具',option['prompt'])
                        self.assertNotIn('subjects.a.gaze',scene['fields'])
                        self.assertTrue(compile_scene(scene,delivery=True)['ok'])
                        if '玩手机' in text:
                            self.assertEqual(scene['fields']['subjects.a.action']['value'],'玩手机')
                            self.assertIn('玩手机',option['prompt'])
                        else:
                            self.assertEqual(scene['fields']['subjects.a.hand_gesture']['value'],'手里握着咖啡')
                            self.assertIn('完整保留持物手与所持物',option['prompt'])
                # Explicit half-body remains legal when the local contact
                # fits; bind the previous near-field semantics to this shot.
                report=create_portraits(text+'，半身，4:5',count=5)
                self.assertEqual(report['delivery_status'],'ready')
                self.assertGreaterEqual(len(report['options']),1)
                first=report['options'][0]
                self.assertTrue(all(o['scene']['fields']['framing']['value']=='半身' for o in report['options']))
                self.assertEqual(report['shortfall'],5-len(report['options']))
                self.assertNotIn('不持道具',first['prompt'])
                self.assertTrue(compile_scene(first['scene'],delivery=True)['ok'])
                if '玩手机' in text:
                    self.assertIn('手机与使用关系完整入画',first['prompt'])
                    self.assertNotIn('持物手',first['prompt'])
                    self.assertNotIn('joint_geometry',first['policy'])
                    self.assertNotIn('看向画外',first['prompt'])
                else:
                    self.assertIn('持物手与物件完整入画',first['prompt'])
                    self.assertIn('不直视镜头',first['prompt'])

    def test_explicit_full_and_large_prop_not_replaced_by_local_crop(self):
        for text in ('女生在海边玩手机，全身，4:5','雨夜便利店，一个女生撑透明伞回头，霓虹反光，9:16'):
            with self.subTest(text=text):
                r=create_portraits(text,count=1)
                self.assertIn('全身',r['options'][0]['scene']['fields']['framing']['value'])

    def test_capture_does_not_override_hidden_or_incompatible_contact_or_known_blocking(self):
        from copy import deepcopy
        from ds.portrait_motion import local_object_capture, crop_compatible
        scene=create_portraits('女生在海边玩手机，4:5',count=1)['options'][0]['scene']
        self.assertEqual(local_object_capture(scene,'a'),'玩手机')
        self.assertFalse(crop_compatible('玩手机','半身'))
        self.assertTrue(crop_compatible('玩手机','半身',local_object=True))
        self.assertFalse(crop_compatible('玩手机','面部特写',local_object=True))
        self.assertFalse(crop_compatible('撑透明伞','半身',local_object=True))
        self.assertFalse(crop_compatible('看书','半身',local_object=True))
        for mode in ('hidden_hand','whole_action','unknown_contact','blocked','unknown_scope'):
            with self.subTest(mode=mode):
                copy=deepcopy(scene)
                if mode=='hidden_hand':copy['goal']+='，不要双手入画'
                elif mode=='whole_action':copy['fields']['subjects.a.pose']={'status':'specified','value':'奔跑'}
                elif mode=='unknown_contact':copy['fields']['subjects.a.hand_gesture']={'status':'specified','value':'拿着不明物件'}
                elif mode=='blocked':copy.setdefault('production',{})['blocking']={'actors':{}}
                else:copy['fields']['framing']={'status':'specified','value':{'subject_visibility':{'a':{'mode':'offscreen'}}}}
                self.assertIsNone(local_object_capture(copy,'a'))

    def test_passive_hold_frees_gaze_but_attention_action_and_author_override_win(self):
        from ds.composition_policy import inapplicable_defaults
        coffee=create_portraits('女生在深夜街道手里握着咖啡，半身，4:5',count=1)['options'][0]['scene']
        gaze=coffee['fields']['subjects.a.gaze']
        self.assertEqual(gaze['source'],'default:atlas-quality-v1')
        self.assertTrue(gaze['value']['target'].startswith('offscreen:'))
        self.assertNotIn('subjects.a.gaze',inapplicable_defaults(coffee))
        phone=create_portraits('女生在海边玩手机，半身，4:5',count=1)['options'][0]['scene']
        self.assertNotIn('subjects.a.gaze',phone['fields'])
        # A later exact action change must retire stale offscreen gaze; it
        # cannot compete with the new hands/attention task.
        coffee['fields']['subjects.a.action']={'status':'specified','value':'玩手机','source':'intent:literal'}
        self.assertIn('subjects.a.gaze',inapplicable_defaults(coffee))
        explicit=create_portraits('女生在深夜街道手里握着咖啡，半身，眼睛看向镜头，4:5',count=1)['options'][0]['scene']
        self.assertEqual(explicit['fields']['subjects.a.gaze']['value']['target'],'camera:lens')
        self.assertEqual(explicit['fields']['subjects.a.gaze']['source'],'intent:literal')

    def test_visible_historical_and_action_grounded_defaults_get_real_review_rows(self):
        from ds.frame_review import review_frame
        for text,axes in (('女生在咖啡馆，4:5',('gaze','expression','pose','hair_style')),
                          ('女生在深夜街道手里握着咖啡，半身，4:5',('gaze',))):
            with self.subTest(text=text):
                scene=create_portraits(text,count=1)['options'][0]['scene']
                if "咖啡馆" in text:
                    # A saved old-default scene must still have complete
                    # review obligations, even though new sparse scenes no
                    # longer get these ungrounded acting fields.
                    from legacy_atlas_acting import historical_acting
                    historical_acting(scene)
                plan=frame_review_plan(scene)
                for axis in axes:
                    source='fields.subjects.a.'+axis
                    rows=[r for r in plan['requirements'] if r['source']==source]
                    self.assertEqual(len(rows),1)
                    self.assertTrue(rows[0]['required'] and rows[0]['evidence_required'])
                    self.assertNotIn(source,plan['coverage']['uncovered_authored_paths'])
                self.assertTrue(plan['coverage']['coverage_complete'])
                first=next(r['id'] for r in plan['requirements'] if r['source']=='fields.subjects.a.gaze')
                obs={'plan_id':plan['plan_id'],'items':[{'id':r['id'],'state':'pass','note':'合成测试观察，不代表看图'} for r in plan['requirements'] if r['id']!=first]}
                self.assertFalse(review_frame(scene,obs)['production_ready'])
                obs['items'].append({'id':first,'state':'pass','note':'合成测试观察，不代表看图'})
                outcome=review_frame(scene,obs)
                self.assertTrue(outcome['production_ready'])
                self.assertEqual(outcome['assessment']['actual_image_quality'],'not_inspected')
