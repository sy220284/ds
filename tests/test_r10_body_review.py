"""R10 body families: visible mechanisms, scoped exclusions and explicit parameter bindings."""
import unittest
from copy import deepcopy

from ds.assets import AssetError, apply_asset, load_asset_catalog
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_search import discover_choices


def portrait(extra=''):
    return create_portraits('成年女性在窗边，半身，竖幅4:5'+extra,count=1)['options'][0]['scene']


class BodyEffectReview(unittest.TestCase):
    def test_turn_family_has_both_side_and_extent_parameters_without_duplicate_ids(self):
        catalog=load_asset_catalog()
        rows=[a for a in catalog['assets'] if a['id']=='natural-head-turn']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['bindings'],{'side':'side','extent':'head_turn_extent'})
        self.assertFalse({'natural-head-left-back','natural-head-right-back','bms-head-left-part-turn'}&{a['id'] for a in catalog['assets']})
        s=portrait();s["fields"]["subjects.a.gaze"]={"status":"specified","value":"看向窗外","locked":True};before=deepcopy(s)
        for side in ('left','right'):
            for extent in ('part','back'):
                result=apply_asset(s,'natural-head-turn',subject='a',bindings={'side':side,'extent':extent})
                value=result['fields']['subjects.a.head_pose']['value']
                self.assertIn('自身'+{'left':'左','right':'右'}[side],value)
                self.assertEqual(result['fields'].get('subjects.a.gaze'),before['fields'].get('subjects.a.gaze'))
                self.assertTrue(compile_scene(result,delivery=True)['ok'])
        self.assertEqual(s,before)
        with self.assertRaises(AssetError):apply_asset(s,'natural-head-turn',subject='a')
    def test_turn_discovery_hints_but_does_not_guess(self):
        for q,side in [('女生向右回眸','right'),('女生朝左侧回头','left'),('女生在画面右侧回眸',None)]:
            rows=discover_choices(q,dimension='head_pose')['results']
            row=next(r for r in rows if r['id']=='natural-head-turn')
            self.assertEqual(row['match'].get('binding_hints',{}).get('side'),side)
        self.assertFalse(discover_choices('女生向画面右侧回眸',dimension='head_pose')['results'])
    def test_no_kneeling_excludes_single_knee_without_blocking_squat(self):
        from test_body_motion_solo import base
        s,_=base('not-bound');s['goal']='成年女性，不要跪姿'
        with self.assertRaises(AssetError):apply_asset(s,'bms-pose-single-knee',subject='a')
        # lexical negative is not broadened to a different low pose
        self.assertEqual(apply_asset(s,'bms-pose-deep-squat-heels',subject='a')['fields']['subjects.a.pose']['source'],'asset:bms-pose-deep-squat-heels')
    def test_typed_hidden_hand_blocks_wrist_contact_but_not_head_turn(self):
        s=portrait(); old=s['fields']['framing']['value']
        s['fields']['framing']['value']={'shot':'半身','excluded':['a.left_hand']}
        with self.assertRaises(AssetError):
            apply_asset(s,'bms-hand-wrist-touch',subject='a')
        out=apply_asset(s,'natural-head-turn',subject='a',bindings={'side':'right','extent':'part'})
        self.assertTrue(compile_scene(out,delivery=True)['ok'])
        s['fields']['framing']['value']=old
        applied=apply_asset(s,'bms-hand-wrist-touch',subject='a')
        applied['fields']['framing']['value']={'shot':'半身','excluded':['a.left_hand']}
        self.assertFalse(compile_scene(applied,delivery=True)['ok'])
    def test_explicit_left_turn_exclusion_keeps_right_turn(self):
        s=portrait('，不要向左回头')
        with self.assertRaises(AssetError):apply_asset(s,'natural-head-turn',subject='a',bindings={'side':'left','extent':'back'})
        self.assertTrue(compile_scene(apply_asset(s,'natural-head-turn',subject='a',bindings={'side':'right','extent':'back'}),delivery=True)['ok'])

    def test_review_registry_and_body_silhouette_derive_actual_values_not_id(self):
        from ds.body_vocabulary import (BODY_FIELDS,BODY_ASSET_FACTS,BODY_REVIEWED_DIGESTS,
            BODY_CONTRACT_DIGESTS,digest,contract_digest)
        from ds.portrait_motion import actor_facts
        assets=[a for a in load_asset_catalog()['assets'] if a['target'].rsplit('.',1)[-1] in BODY_FIELDS]
        self.assertEqual({a['id'] for a in assets},set(BODY_ASSET_FACTS))
        self.assertEqual({a['id']:digest(a) for a in assets},BODY_REVIEWED_DIGESTS)
        self.assertEqual({a['id']:contract_digest(a) for a in assets},BODY_CONTRACT_DIGESTS)
        stock=next(a for a in assets if a['id']=='bms-pose-deep-squat-heels')
        self.assertIn('low',actor_facts({'subjects.a.pose':{'status':'specified','value':stock['value']}}))
        self.assertNotIn('low',actor_facts({'subjects.a.pose':{'status':'specified','value':'站立','source':'asset:bms-pose-deep-squat-heels'}}))
        run=next(a for a in assets if a['id']=='dynamic-pose-run')
        value=run['value'].replace('{floor_label}','石板路')
        self.assertIn('foot',actor_facts({'subjects.a.pose':{'status':'specified','value':value}}))

    def test_bound_hand_approach_is_one_family_with_explicit_visible_side(self):
        from test_body_motion_interaction import scene_for, choices
        catalog=load_asset_catalog()
        record=next(a for a in catalog['assets'] if a['id']=='body-interact-prop-reach-open-gap')
        self.assertEqual(record['bindings'],{'prop':'prop','side':'side'})
        self.assertNotIn('bms-action-reach-before-contact',{a['id'] for a in catalog['assets']})
        for side,chinese in [('left','左'),('right','右')]:
            s=scene_for(record)
            s['fields']['framing']['value']['visible']=['parcel','a.'+side+'_hand']
            out=apply_asset(s,record['id'],subject='a',bindings=choices(record,side=side))
            self.assertIn(chinese+'手朝',out['fields']['subjects.a.action']['value']['description'])
            self.assertEqual(out['production'],s['production'])
            self.assertTrue(compile_scene(out,delivery=True)['ok'])
        with self.assertRaises(AssetError):
            apply_asset(s,record['id'],subject='a',bindings=choices(record,side='camera-left'))

    def test_global_handoff_revalidation_preserves_existing_gaze_targets(self):
        from test_body_motion_interaction import scene_for, choices
        record=next(a for a in load_asset_catalog()['assets'] if a['id']=='body-interact-handoff-contact')
        s=scene_for(record)
        out=apply_asset(s,record['id'],subject='a',bindings=choices(record))
        self.assertIn('gaze_targets',out['fields']['interaction']['value'])
        out['fields']['framing']['value']['excluded']=['a.left_hand']
        issues=compile_scene(out,delivery=True)['issues']
        self.assertTrue(any(i['code']=='BODY_ASSET_VISIBILITY_CONFLICT' for i in issues),issues)

    def test_settled_stop_family_binds_surface_and_does_not_guess_next_step(self):
        from test_action_recovery import AllActionAssetsCLI
        catalog=load_asset_catalog()
        rows=[r for r in catalog['assets'] if r['id']=='natural-action-stop-on-support']
        self.assertEqual(len(rows),1)
        self.assertFalse({'natural-action-pause-response','natural-action-stair-stop'}&{r['id'] for r in catalog['assets']})
        case=AllActionAssetsCLI()
        s,bindings=case.fixture(rows[0])
        for label in ('石板路','台阶踏面'):
            s['production']['blocking']['objects']['support']['label']=label
            out=apply_asset(s,rows[0]['id'],subject='a',bindings=bindings)
            self.assertIn(label,out['fields']['subjects.a.action']['value'])
            self.assertTrue(compile_scene(out,delivery=True)['ok'])
