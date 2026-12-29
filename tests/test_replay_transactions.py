"""Registered replay, accepted literal lifecycle and cross-domain beat transactions."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.compiler import compile_scene
from ds.domain_errors import OperationError
from ds.method_application import apply_method
from ds.methods import render_method
from ds.series_planning import plan_series
from ds.workflow import revise_scene

ROOT = Path(__file__).resolve().parents[1]
THIRDS = 'atl-04-cf9e3946d821'
TELE = 'atl-01-61d1e85d673f'
STANDARD = 'atl-01-3ebfb6c88887'
L50 = {'focal_mm': 50, 'distance_m': 2.0, 'background_clue': '窗边浅木桌'}


def portrait():
    return json.loads((ROOT/'examples/00-portrait-single.json').read_text())


def apply(scene, identity, params=None, append=False, subject=None):
    return apply_method(scene, render_method(identity, params), append=append, subject=subject)


class BeatTransactionTests(unittest.TestCase):
    def test_disjoint_depth_and_lens_repair_is_atomic(self):
        source = apply(portrait(), TELE, {'far_anchor':'原有窗外建筑边缘',
                       'overlap':'远景只叠在主体侧后方','focal_mm':180,'camera_distance_m':25})
        before = deepcopy(source)
        changes = {'depth':'前中后景层次清楚'}
        self.assertTrue(compile_scene(apply(revise_scene(source,changes),STANDARD,L50), delivery=True)['ok'])
        spec = {'beats':[{'id':'a','purpose':'阅读肖像','changes':changes,
                         'selections':[{'id':STANDARD,'params':L50}]}]}
        output = plan_series(source, spec, delivery=True)
        self.assertTrue(compile_scene(output['scenes'][0],delivery=True)['ok'])
        self.assertEqual(output['scenes'][0]['fields']['depth']['value'],changes['depth'])
        self.assertEqual(output['scenes'][0]['fields']['camera.equivalent_focal_mm']['value'],50)
        self.assertEqual(source,before)

    def test_unrepaired_linked_and_write_overlap_still_rejected(self):
        source = apply(portrait(), TELE, {'far_anchor':'原有窗外建筑边缘',
                       'overlap':'远景只叠在主体侧后方','focal_mm':180,'camera_distance_m':25})
        before = deepcopy(source)
        beat = {'id':'a','purpose':'阅读肖像','selections':[{'id':STANDARD,'params':L50}]}
        for changes, code in (({},'invalid_scene_output'),({'camera.equivalent_focal_mm':85},'beat_write_overlap')):
            with self.subTest(changes=changes), self.assertRaises(OperationError) as exc:
                plan_series(source, {'beats':[{**beat,'changes':changes}]}, delivery=True)
            self.assertEqual(exc.exception.data['error']['code'],code)
            self.assertEqual(source,before)


class IntentReplayTests(unittest.TestCase):
    def source(self):
        from ds.create import create_portraits
        from ds.flow_contract import confirm_intent
        scene = confirm_intent(create_portraits('女生在海边，嘴角凝住，侧逆光')['options'][0]['scene'])
        scene['fields']['light']['status'] = 'variable'
        return scene

    def test_only_proven_literal_synchronization_reuses_acceptance(self):
        from ds.workflow import variants
        scene = self.source()
        before = deepcopy(scene)
        result = variants(scene, {'light':['阴天漫反射']},1,1,
                          validator=lambda c:compile_scene(c,delivery=True),report=True)
        self.assertEqual(result['status'],'complete')
        selected = result['variants'][0]
        self.assertEqual(selected['provenance']['intent_review'],
                         {**scene['provenance']['intent_review'],'goal':selected['goal']})
        self.assertIn('嘴角凝住',selected['goal'])
        self.assertTrue(compile_scene(selected,delivery=True)['ok'])
        self.assertEqual(scene,before)

    def test_explicit_goal_change_gets_current_pending_review_not_old_acceptance(self):
        scene = self.source()
        updated = revise_scene(scene, {'goal':'女生在海边，嘴角凝住，新的神情','light':'阴天漫反射'})
        review = updated['provenance']['intent_review']
        self.assertEqual(review['state'],'pending')
        self.assertEqual(review['goal'],updated['goal'])
        self.assertFalse(compile_scene(updated,delivery=True)['ok'])

    def test_series_draft_then_explicit_current_purpose_acknowledgement(self):
        scene = self.source()
        before = deepcopy(scene)
        beat = {'id':'a','purpose':'海岸边的安静肖像','changes':{'light':'阴天漫反射'}}
        preview = plan_series(scene,{'beats':[beat]})
        review = preview['scenes'][0]['provenance']['intent_review']
        self.assertEqual(review['state'],'pending')
        self.assertEqual(review['goal'],beat['purpose'])
        self.assertEqual(preview['shots'][0]['prompt_scope'],'draft_preview')
        with self.assertRaises(OperationError) as exc:
            plan_series(scene,{'beats':[beat]},delivery=True)
        self.assertIn('accept_prose',str(exc.exception.data))
        with self.assertRaises(OperationError):
            plan_series(scene,{'beats':[{**beat,'accept_prose':'旧目的'}]},delivery=True)
        result = plan_series(scene,{'beats':[{**beat,'accept_prose':beat['purpose']}]},delivery=True)
        self.assertTrue(compile_scene(result['scenes'][0],delivery=True)['ok'])
        self.assertEqual(result['scenes'][0]['provenance']['intent_review']['goal'],beat['purpose'])
        self.assertEqual(scene,before)


class MethodReplayTests(unittest.TestCase):
    def test_exact_registered_append_retry_is_identity(self):
        source = portrait()
        before = deepcopy(source)
        first = apply(source,THIRDS,{'subject_line':'左侧纵向三分线'},append=True)
        self.assertEqual(first,apply(first,THIRDS,{'subject_line':'左侧纵向三分线'},append=True))
        self.assertEqual(source,before)
        self.assertTrue(compile_scene(first,delivery=True)['ok'])

    def test_incompatible_registered_thirds_rejected_even_with_other_parameter_change(self):
        first = apply(portrait(),THIRDS,{'subject_line':'左侧纵向三分线'},append=True)
        before = deepcopy(first)
        params = {'subject_line':'右侧纵向三分线','gaze_room_pct':40}
        with self.assertRaises(OperationError) as exc:
            apply(first,THIRDS,params,append=True)
        self.assertEqual(exc.exception.data['error']['code'],'method_append_conflict')
        self.assertEqual(first,before)
        from ds.adaptive_parameters import recommend_parameters
        recommendation = recommend_parameters(THIRDS,params,scene=first,append=True)
        self.assertNotEqual(recommendation["status"],"ready")
        # Explicit replacement is the supported way to switch a recipe.
        self.assertTrue(compile_scene(apply(first,THIRDS,params),delivery=True)['ok'])

    def test_author_literal_is_not_registered_application_evidence(self):
        source = portrait()
        instruction = render_method(THIRDS)['instruction']
        source['fields']['composition']['value'] = '原文；'+instruction
        result = apply(source,THIRDS,append=True)
        self.assertEqual(result['fields']['composition']['value'],source['fields']['composition']['value']+'；'+instruction)

    def test_six_core_presets_remain_identical_after_retry(self):
        from test_style_presets import CORE_CASES
        from ds.style_presets import apply_style_preset
        for identity, factory in CORE_CASES.items():
            with self.subTest(preset=identity):
                scene, request = factory()
                first = apply_style_preset(scene,identity,request)
                second = apply_style_preset(first['scene'],identity,request)
                self.assertEqual(first['scene'],second['scene'])
                self.assertEqual(first['prompt'],second['prompt'])


class CrossBoundaryReplayTests(unittest.TestCase):
    def test_asset_can_repair_temporary_linked_prefix(self):
        from ds.assets import apply_assets
        source = apply(portrait(), TELE, {'far_anchor':'原有窗外建筑边缘',
                       'overlap':'远景只叠在主体侧后方','focal_mm':180,'camera_distance_m':25})
        before = deepcopy(source)
        assets = [{'id':'depth-oblique-table-plane'}]
        self.assertTrue(compile_scene(apply(apply_assets(source,assets),STANDARD,L50),delivery=True)['ok'])
        result = plan_series(source,{'beats':[{'id':'a','purpose':'阅读肖像','assets':assets,
                   'selections':[{'id':STANDARD,'params':L50}]}]},delivery=True)
        self.assertTrue(compile_scene(result['scenes'][0],delivery=True)['ok'])
        self.assertEqual(source,before)

    def test_linked_append_replay_inside_compose(self):
        from ds.method_application import compose_methods
        source = portrait()
        params = {'far_anchor':'原有窗外建筑边缘','overlap':'远景只叠在主体侧后方',
                  'focal_mm':180,'camera_distance_m':25}
        step = {'id':TELE,'params':params,'append':True}
        first = compose_methods(source,{'selections':[step]},render_method)
        self.assertEqual(first,compose_methods(source,{'selections':[step,step]},render_method))

    def test_unconfirmed_residual_variants_report_executable_review_path(self):
        from ds.workflow import variants
        scene = IntentReplayTests().source()
        result = variants(scene,{'light':['阴天漫反射，未知碎语']},1,1,
                          validator=lambda c:compile_scene(c,delivery=True),report=True)
        self.assertEqual(result['variants'],[])
        self.assertIn('revise_and_confirm_intent',result['suggestions'])
        self.assertTrue(any(row['code']=='INTENT_CONFIRMATION_REQUIRED' for row in result['common_issues']))

    def test_existing_accepted_same_purpose_does_not_require_repeat_confirmation(self):
        scene = IntentReplayTests().source()
        result = plan_series(scene,{'beats':[{'id':'a','purpose':scene['goal'],'changes':{}}]},delivery=True)
        self.assertEqual(result['scenes'][0]['provenance']['intent_review'],scene['provenance']['intent_review'])
        self.assertEqual(result['shots'][0]['prompt_scope'],'delivery_admitted')
        self.assertEqual(result['prompt_scope'],'delivery_admitted')
        self.assertEqual(result['delivery_status'],'ready')
        self.assertNotIn('intent_review',result['shots'][0])
        self.assertNotIn('next_action',result['shots'][0])

    def test_current_purpose_acknowledgement_does_not_waive_other_gates(self):
        scene = IntentReplayTests().source()
        beat = {'id':'a','purpose':'全身远景，双脚和整件服装可见',
                'changes':{'framing':'面部特写'}}
        with self.assertRaises(OperationError):
            plan_series(scene,{'beats':[{**beat,'accept_prose':beat['purpose']}]},delivery=True)

    def test_actual_cli_per_beat_review_and_delivery(self):
        from test_goal_literal_admission import series_cli
        scene = IntentReplayTests().source()
        beat = {'id':'a','purpose':'海岸边的安静肖像','changes':{'light':'阴天漫反射'}}
        code, pending = series_cli(scene,[beat])
        self.assertEqual(code,0,pending)
        self.assertEqual(pending['shots'][0]['prompt_scope'],'draft_preview')
        code, blocked = series_cli(scene,[beat],'--delivery')
        self.assertEqual(code,2,blocked)
        self.assertNotIn('shots',blocked)
        self.assertEqual(blocked['next_action']['accept_prose'],beat['purpose'])
        code, result = series_cli(scene,[{**beat,'accept_prose':blocked['next_action']['accept_prose']}],'--delivery')
        self.assertEqual(code,0,result)
        self.assertTrue(compile_scene(result['scenes'][0],delivery=True)['ok'])

    def test_distinct_subjects_and_compatible_layers_can_append(self):
        source = json.loads((ROOT/'examples/01-portrait.json').read_text())
        pose = 'atl-15-51dd05a9d11a'
        # Each actor independently owns a real phase; appending a recipe to
        # one cannot provide missing phase evidence for the other.
        source['fields']['subjects.a.pose']['value']='回身末段伸手接伞'
        source['fields']['subjects.b.pose']['value']='回身末段伸手递伞'
        a = apply(source,pose,append=True,subject='a')
        both = apply(a,pose,append=True,subject='b')
        self.assertEqual(a['fields']['subjects.a.pose'],both['fields']['subjects.a.pose'])
        self.assertNotEqual(a['fields']['subjects.b.pose'],both['fields']['subjects.b.pose'])
        self.assertEqual(both,apply(both,pose,append=True,subject='b'))
        first = apply(portrait(),THIRDS,append=True)
        second = apply(first,'atl-23-725c9f8d4f6d',append=True)
        self.assertNotEqual(first['fields']['composition'],second['fields']['composition'])
        self.assertEqual(second,apply(second,THIRDS,append=True))

    def test_replay_never_bypasses_changed_structured_gaze_guard(self):
        from test_gaze_methods import scene, CAMERA, GAZE
        applied = apply(scene('camera:lens'),CAMERA,append=True,subject='a')
        self.assertEqual(applied,apply(applied,CAMERA,append=True,subject='a'))
        applied['fields'][GAZE]['value']['target'] = 'subject:b'
        applied['fields']['interaction']['value']['gaze_targets']['a'] = 'subject:b'
        before = deepcopy(applied)
        with self.assertRaises(OperationError) as exc:
            apply(applied,CAMERA,append=True,subject='a')
        self.assertEqual(exc.exception.data['error']['code'],'method_gaze_target_conflict')
        self.assertEqual(applied,before)

    def test_thirds_conflict_with_author_prefix_containing_other_recipe_text(self):
        source = portrait()
        right = {'subject_line':'右侧纵向三分线'}
        source['fields']['composition']['value'] = '作者引用；'+render_method(THIRDS,right)['instruction']
        first = apply(source,THIRDS,{'subject_line':'左侧纵向三分线'},append=True)
        with self.assertRaises(OperationError) as exc:
            apply(first,THIRDS,right,append=True)
        self.assertEqual(exc.exception.data['error']['code'],'method_append_conflict')

    def test_stale_source_receipt_becomes_current_pending_draft(self):
        scene = IntentReplayTests().source()
        scene['goal'] = '海边新肖像'
        beat = {'id':'a','purpose':scene['goal'],'changes':{}}
        result = plan_series(scene,{'beats':[beat]})
        review = result['scenes'][0]['provenance']['intent_review']
        self.assertEqual(review['state'],'pending')
        self.assertEqual(review['goal'],beat['purpose'])
        self.assertEqual(result['delivery_status'],'needs_confirmation')

    def test_repeated_identical_unresolved_span_is_new_unaccepted_residual(self):
        scene = IntentReplayTests().source()
        updated = revise_scene(scene,{'light':'阴天漫反射，嘴角凝住'})
        self.assertEqual(updated['goal'].count('嘴角凝住'),2)
        self.assertEqual(updated['provenance']['intent_review']['state'],'pending')
        self.assertFalse(compile_scene(updated,delivery=True)['ok'])


class ReviewReopenRegressionTests(unittest.TestCase):
    def ready(self):
        from ds.create import create_portraits
        source = create_portraits('女生在海边，侧逆光')['options'][0]['scene']
        self.assertNotIn('intent_review',source.get('provenance',{}))
        self.assertTrue(compile_scene(source,delivery=True)['ok'])
        return source

    def test_new_unresolved_goal_on_prior_ready_create_requires_intent_review(self):
        source = self.ready()
        goal = '女生在海边，嘴角凝住，侧逆光'
        updated = revise_scene(source,{'goal':goal})
        self.assertEqual(updated['provenance']['intent_review']['goal'],goal)
        self.assertEqual(updated['provenance']['intent_review']['state'],'pending')
        self.assertFalse(compile_scene(updated,delivery=True)['ok'])

    def test_new_unresolved_series_purpose_on_no_review_has_draft_then_ack(self):
        goal = '女生在海边，嘴角凝住，侧逆光'
        for source in (self.ready(),portrait()):
            with self.subTest(source=source['goal']):
                beat = {'id':'a','purpose':goal,'changes':{'scene':'在海边','light':'侧逆光'}}
                draft = plan_series(source,{'beats':[beat]})
                self.assertEqual(draft['shots'][0]['prompt_scope'],'draft_preview')
                self.assertFalse(compile_scene(draft['scenes'][0],delivery=True)['ok'])
                with self.assertRaises(OperationError):
                    plan_series(source,{'beats':[beat]},delivery=True)
                final = plan_series(source,{'beats':[{**beat,'accept_prose':goal}]},delivery=True)
                self.assertTrue(compile_scene(final['scenes'][0],delivery=True)['ok'])

    def test_confirmation_cannot_waive_intrinsic_request_conflict(self):
        from ds.flow_contract import confirm_intent
        source = IntentReplayTests().source()
        goal = '女生在海边，35岁男士或20岁女生'
        pending = revise_scene(source,{'goal':goal})
        with self.assertRaises(OperationError):
            confirm_intent(pending)
        beat = {'id':'a','purpose':goal,'changes':{}}
        with self.assertRaises(OperationError):
            plan_series(source,{'beats':[{**beat,'accept_prose':goal}]},delivery=True)

    def test_explicit_corrected_goal_and_appearance_can_be_confirmed(self):
        from ds.flow_contract import confirm_intent
        source = IntentReplayTests().source()
        goal = '一位35岁男士，在海边，嘴角凝住，侧逆光'
        revised = revise_scene(source,{'goal':goal,'subjects.a.appearance':'35岁男士'})
        self.assertTrue(compile_scene(confirm_intent(revised),delivery=True)['ok'])

    def test_same_registered_adjacent_parameter_recipe_before_later_layer_replays(self):
        recipe = 'east-lean-and-upright'
        first = apply(portrait(),recipe,append=True)
        second = apply(first,'atl-23-725c9f8d4f6d',append=True)
        self.assertEqual(second,apply(second,recipe,append=True))

    def test_quoted_opposite_thirds_recipe_is_not_registered_conflict_evidence(self):
        source = portrait()
        quoted = render_method(THIRDS,{'subject_line':'右侧纵向三分线'})['instruction']
        source['fields']['composition']['value'] = '作者引用：“原文；'+quoted+'；结束”'
        first = apply(source,THIRDS,{'subject_line':'左侧纵向三分线'},append=True)
        after = apply(first,THIRDS,{'subject_line':'左侧纵向三分线','minor_clue':'远处树影'},append=True)
        self.assertIn(quoted,after['fields']['composition']['value'])
        self.assertIn('远处树影',after['fields']['composition']['value'])

    def test_new_hard_purpose_even_without_parsed_scene_does_not_deliver(self):
        source = portrait()
        goal = '35岁男士，20岁女生'
        beat = {'id':'a','purpose':goal,'changes':{}}
        # A contradictory complete request cannot be accepted as mere prose
        # just because there is no prior review or no location in the text.
        with self.assertRaises(OperationError):
            plan_series(source,{'beats':[{**beat,'accept_prose':goal}]},delivery=True)

    def test_explicit_per_beat_ack_rechecks_even_legacy_accepted_conflict(self):
        source = IntentReplayTests().source()
        goal = '女生在海边，35岁男士或20岁女生'
        source['goal'] = goal
        source['provenance']['intent_review']['goal'] = goal
        source['provenance']['intent_review']['state'] = 'accepted'
        beat = {'id':'a','purpose':goal,'changes':{},'accept_prose':goal}
        with self.assertRaises(OperationError):
            plan_series(source,{'beats':[beat]},delivery=True)

    def test_single_actor_identity_alternative_must_be_resolved_not_acknowledged(self):
        from ds.flow_contract import confirm_intent
        source = IntentReplayTests().source()
        goal = '35岁男士或20岁女生'
        pending = revise_scene(source,{'goal':goal})
        with self.assertRaises(OperationError):
            confirm_intent(pending)
        beat = {'id':'a','purpose':goal,'changes':{},'accept_prose':goal}
        with self.assertRaises(OperationError):
            plan_series(source,{'beats':[beat]},delivery=True)

    def test_unresolved_physical_alternative_blocks_but_quoted_identity_does_not(self):
        from ds.flow_contract import confirm_intent
        source = IntentReplayTests().source()
        # An explicitly unchosen physical prop is not soft aesthetic prose:
        # accepting the paragraph must not silently select a branch. This
        # expectation supersedes the old identity-only admission gate.
        pending = revise_scene(source, {'goal': '女生在海边，嘴角凝住，手里的书或杯子'})
        with self.assertRaises(OperationError) as caught:
            confirm_intent(pending)
        self.assertEqual(caught.exception.data['error']['code'], 'intent_delivery_blocked')
        self.assertTrue(any(row['path']=='goal' for row in caught.exception.data['error']['details']['conflicts']))
        quoted = revise_scene(source, {'goal': '女生在海边，牌子写着“35岁男士或20岁女生”'})
        self.assertTrue(compile_scene(confirm_intent(quoted), delivery=True)['ok'])

    def test_exact_reviewer_phrase_refuses_both_cli_confirmation_paths(self):
        from tempfile import TemporaryDirectory
        from test_method_cli import run
        from test_goal_literal_admission import series_cli
        source = IntentReplayTests().source()
        goal = '女生在海边，35岁男士或20岁女生'
        with TemporaryDirectory() as directory:
            changes = Path(directory)/'changes.json'
            changes.write_text(json.dumps({'goal':goal},ensure_ascii=False))
            code, revised = run('revise','-','--changes',str(changes),'--json',
                                data=json.dumps(source,ensure_ascii=False))
        self.assertEqual(code,0,revised)
        self.assertEqual(revised['provenance']['intent_review']['state'],'pending')
        code, confirmed = run('confirm-intent','-','--accept-prose','--json',
                              data=json.dumps(revised,ensure_ascii=False))
        self.assertEqual((code,confirmed['error']['code']),(2,'intent_delivery_blocked'))
        self.assertTrue(any(x['code']=='request_conflict' and x['path']=='subjects.a.appearance'
                            for x in confirmed['error']['details']['conflicts']))
        code, series = series_cli(source,[{'id':'a','purpose':goal,'changes':{},'accept_prose':goal}],'--delivery')
        self.assertEqual((code,series['error']['code']),(2,'intent_delivery_blocked'))
        self.assertEqual(series['error']['beat_index'],1)
        self.assertNotIn('shots',series)


class LegacyIntentAdmissionTests(unittest.TestCase):
    def test_old_accepted_hard_conflict_is_blocked_by_shared_strict_gate(self):
        # Actual old 768b85b output: confirm(create(...)), revise goal,
        # confirm again using the pre-review acceptance implementation.
        source = json.loads((ROOT/'tests/fixtures/intent/legacy-accepted-hard-conflict.json').read_text())
        self.assertEqual(source['provenance']['intent_review']['goal'],source['goal'])
        self.assertEqual(source['provenance']['intent_review']['state'],'accepted')
        # The archived geometry also predates the lower-frame boundary
        # contract. It must not be quietly accepted as a valid new scene.
        preview=compile_scene(source)
        self.assertFalse(preview['ok'])
        self.assertIn('PORTRAIT_CROP',[i['code'] for i in preview['issues']])
        # Independently isolate the old hard-conflict gate: repair only the
        # geometry on a copy, retaining the original conflicting goal and
        # accepted review. A non-delivery preview may then compile.
        source=deepcopy(source)
        box=source['fields']['layout']['value']['anchors'][0]['box']
        box[1]=1.-box[3]
        self.assertTrue(compile_scene(source)['ok'])
        strict = compile_scene(source,delivery=True)
        self.assertFalse(strict['ok'])
        self.assertIn('INTENT_HARD_CONFLICT',[i['code'] for i in strict['issues']])
        from test_method_cli import run
        code, receipt = run('compile','-','--delivery','--handoff','--json',
                            data=json.dumps(source,ensure_ascii=False))
        self.assertEqual(code,2,receipt)
        self.assertIsNone(receipt['prompt'])
        self.assertIn('INTENT_HARD_CONFLICT',[i['code'] for i in receipt['issues']])
        spec = {'beats':[{'id':'a','purpose':source['goal'],'changes':{}}]}
        with self.assertRaises(OperationError) as exc:
            plan_series(source,spec,delivery=True)
        self.assertIn('INTENT_HARD_CONFLICT',str(exc.exception.data))
        self.assertNotIn('shots',exc.exception.data)
        self.assertNotIn('accept_prose',exc.exception.data.get('next_action',{}))

    def test_strict_gate_retains_ordinary_accepted_prose(self):
        source = IntentReplayTests().source()
        self.assertTrue(compile_scene(source,delivery=True)['ok'])
        spec = {'beats':[{'id':'a','purpose':source['goal'],'changes':{}}]}
        self.assertTrue(plan_series(source,spec,delivery=True)['shots'])
