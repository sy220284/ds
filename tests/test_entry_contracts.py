"""Real CLI regressions for planning, goal edits, and variant search contracts."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.intent_planner import plan_intent, apply_plan, PlanError
from ds.workflow import variants, WorkflowError
from test_method_cli import run
from test_compiler import field

BASE=Path(__file__).resolve().parents[1]/'examples'/'00-portrait-single.json'

def base():
    return json.loads(BASE.read_text(encoding='utf-8'))


class PlanningEntryTests(unittest.TestCase):
    def test_dense_label_does_not_swallow_standalone_visual_controls(self):
        text='一位20岁女性，服装：鹅黄色针织衫搭配白裙，在天台，竖幅3:4，中景，自然光。'
        code,plan=run('plan','--text',text,'--json')
        self.assertEqual(code,0,plan)
        scene=plan['candidates'][0]['scene']; fields=scene['fields']
        self.assertEqual(fields['subjects.a.clothing']['value'],'鹅黄色针织衫搭配白裙')
        self.assertEqual(fields['scene']['value'],'在天台')
        self.assertEqual(fields['aspect_ratio']['value'],'3:4')
        self.assertEqual(fields['framing']['value'],'中景')
        self.assertEqual(fields['light']['value'],'自然光')
        self.assertEqual(scene['goal'],text)
        self.assertFalse(plan['questions'],plan['questions'])
        self.assertFalse(plan['candidates'][0]['ready'])
        self.assertFalse(any(command.startswith('ds compile') for command in plan['next_commands']))

    def test_natural_garment_stops_at_clear_rooftop_locative(self):
        text='20岁女生穿鹅黄色毛衣白色裙子在天台，竖幅3:4，中景，自然光'
        plan=plan_intent(text); fields=plan['candidates'][0]['scene']['fields']
        self.assertEqual(fields['subjects.a.clothing']['value'],'鹅黄色毛衣白色裙子')
        self.assertEqual(fields['scene']['value'],'在天台')
        self.assertEqual(fields['framing']['value'],'中景')
        self.assertEqual(fields['light']['value'],'自然光')
        self.assertEqual(plan_intent('在天台')['candidates'][0]['scene']['fields']['scene']['value'],'在天台')
        unknown=plan_intent('女生穿白色衬衫在陌生大厦')
        self.assertEqual(unknown['candidates'][0]['scene']['fields']['subjects.a.clothing']['value'],'白色衬衫')
        self.assertTrue(any('陌生大厦' in q['text'] for q in unknown['questions']))

    def test_labelled_garment_ends_at_explicit_lens_and_complete_location_controls(self):
        cases = [
            ('女生，服装：白色衬衫，使用50毫米镜头，竖幅3:4，中景，自然光', '白色衬衫', {'camera.lens_mm':50}),
            ('女生；服装：白衬衫，50mm平视，竖幅3:4', '白衬衫', {'camera.lens_mm':50,'camera.angle':'平视'}),
            ('女生，服装：白衬衫，在天台上，中景，自然光', '白衬衫', {'scene':'在天台上'}),
        ]
        for text,clothing,expected in cases:
            with self.subTest(text=text):
                code,plan=run('plan','--text',text,'--json')
                self.assertEqual(code,0,plan)
                self.assertFalse(plan['questions'],plan['questions'])
                fields=plan['candidates'][0]['scene']['fields']
                self.assertEqual(fields['subjects.a.clothing']['value'],clothing)
                for path,value in expected.items():
                    self.assertEqual(fields[path]['value'],value)

    def test_location_suffix_unknown_action_is_reported_not_a_garment_or_guessed_action(self):
        text='女生，服装：白衬衫，在天台晾衣，竖幅3:4，中景，自然光'
        plan=plan_intent(text); scene=plan['candidates'][0]['scene']; fields=scene['fields']
        self.assertEqual(fields['subjects.a.clothing']['value'],'白衬衫')
        self.assertEqual(fields['scene']['value'],'在天台')
        self.assertIsNone(fields.get('subjects.a.action',{}).get('value'))
        self.assertTrue(any('晾衣' in q['text'] for q in plan['questions']),plan['questions'])
        self.assertEqual(scene['goal'],text)

    def test_clothing_comma_details_are_not_fabricated_framing(self):
        p=plan_intent('女生；服装：蓝灰衬衫，白色半身裙，袖口收紧；光线：左侧柔光')
        fields=p['candidates'][0]['scene']['fields']
        self.assertEqual(fields['subjects.a.clothing']['value'],'蓝灰衬衫，白色半身裙，袖口收紧')
        self.assertIsNone(fields['framing']['value'])

    def test_explicit_label_spacing_and_empty_value_are_not_unstructured_guess(self):
        p=plan_intent('女生；焦距 ：50mm；画幅 ：9:16')
        self.assertEqual(p['candidates'][0]['scene']['fields']['camera.lens_mm']['value'],50)
        self.assertEqual(p['candidates'][0]['scene']['fields']['aspect_ratio']['value'],'9:16')
        self.assertFalse(p['questions'])
        p=plan_intent('女生；场景：')
        self.assertTrue(any(q['path']=='scene' and '填写' in q['message'] for q in p['questions']))

    def test_invalid_explicit_profile_and_subjects_are_not_treated_as_omitted(self):
        for req in ({'text':'女生','profile':[]},{'text':'女生','profile':''},{'text':'女生','subjects':None}):
            with self.subTest(req=req):
                code,result=run('plan','-','--json',data=json.dumps(req))
                self.assertEqual(code,2,result)
                self.assertIn(result['error']['code'],{'plan_invalid_profile','plan_invalid_subjects'})

    def test_existing_explicit_goal_not_silently_ignored_or_authorized(self):
        source=base(); request={'goal':'新的人像阅读主题','fields':{}}
        draft=plan_intent(request,scene=source)
        self.assertFalse(draft['candidates'][0]['ready'])
        self.assertTrue(any(row['path']=='goal' and row.get('code')=='goal_mode_required' for row in draft['questions']))
        self.assertFalse(any(cmd.startswith('ds apply-plan') for cmd in draft['next_commands']))
        with self.assertRaises(PlanError): apply_plan(draft,'literal',scene=source)
        explicit=plan_intent({**request,'goal_mode':'replace'},scene=source)
        candidate=explicit['candidates'][0]
        self.assertEqual(candidate['scene']['goal'],request['goal'])
        self.assertEqual(candidate['goal_change']['before'],source['goal'])
        self.assertEqual(candidate['goal_change']['authorization'],'explicit_replace')
        updated=apply_plan(explicit,'literal',scene=source)
        self.assertEqual(updated['provenance']['original_goal'],source['goal'])
        preserved=plan_intent({**request,'goal_mode':'preserve'},scene=source)
        self.assertEqual(apply_plan(preserved,'literal',scene=source)['goal'],source['goal'])

    def test_existing_goal_mode_cli_is_explicit_and_preserves_authored_fields(self):
        scene=base()
        with TemporaryDirectory() as folder:
            source=Path(folder)/'source.json';source.write_text(json.dumps(scene),encoding='utf-8')
            code,plan=run('plan','-','--scene',str(source),'--goal-mode','replace','--json',
                          data=json.dumps({'goal':'新的观察意图','fields':{}}))
        self.assertEqual(code,0,plan)
        chosen=plan['candidates'][0]
        self.assertEqual(chosen['scene']['fields'],scene['fields'])
        self.assertEqual(chosen['goal_change']['after'],'新的观察意图')
        self.assertEqual(chosen['change_status'],'changed')

    def test_unresolved_existing_text_cannot_apply_unchanged_old_scene(self):
        source=base(); p=plan_intent('未能明确的新的创意',scene=source)
        self.assertTrue(p['questions']);self.assertEqual(p['candidates'][0]['patch'],[])
        with TemporaryDirectory() as folder:
            s=Path(folder)/'source.json'; s.write_text(json.dumps(source),encoding='utf-8')
            destination=Path(folder)/'out.json'
            code,result=run('apply-plan','-','--candidate','literal','--scene',str(s),'--out',str(destination),'--json',data=json.dumps(p))
            self.assertEqual(code,2,result);self.assertEqual(result['error']['code'],'plan_questions')
            self.assertFalse(destination.exists())

    def test_two_stdin_inputs_rejected_with_actionable_error(self):
        code,result=run('plan','-','--scene','-','--json',data=json.dumps({'text':'女生'}))
        self.assertEqual(code,2,result);self.assertEqual(result['error']['code'],'ambiguous_stdin')


class GoalEditEntryTests(unittest.TestCase):
    def test_merge_explicit_goal_accepted_and_receipt_labels_transition(self):
        before=base()
        with TemporaryDirectory() as folder:
            overlay=Path(folder)/'overlay.json';overlay.write_text(json.dumps({'goal':'新目标','fields':{}}),encoding='utf-8')
            code,l=run('merge','-',str(overlay),'--replace-goal','--json',data=json.dumps(before))
            self.assertEqual(code,0,l);self.assertEqual(l['goal'],'新目标')
            code,report=run('merge','-',str(overlay),'--replace-goal','--receipt','--json',data=json.dumps(before))
            self.assertEqual(code,0,report);self.assertEqual(report['scene'],l)
            self.assertEqual(report['receipt']['goal']['authorization'],'explicit_overlay_goal')
            self.assertEqual(report['receipt']['goal']['before'],before['goal'])
            self.assertEqual(report['receipt']['goal']['after'],'新目标')
            code,result=run('merge','-',str(overlay),'--preserve-goal','--json',data=json.dumps(before))
            self.assertEqual(code,2,result);self.assertEqual(result['error']['code'],'goal_change_not_allowed')

    def test_revise_scene_context_requires_confirmation_if_goal_cannot_sync(self):
        before=base()
        with TemporaryDirectory() as folder:
            changes=Path(folder)/'changes.json';changes.write_text(json.dumps({'scene':'空旷海边'}),encoding='utf-8')
            code,err=run('revise','-','--changes',str(changes),'--json',data=json.dumps(before))
            self.assertEqual(code,2,err);self.assertEqual(err['error']['code'],'goal_context_review_required')
            changes.write_text(json.dumps({'scene':'空旷海边','goal':'在海边安静阅读'}),encoding='utf-8')
            code,report=run('revise','-','--changes',str(changes),'--receipt','--json',data=json.dumps(before))
            self.assertEqual(code,0,report);self.assertEqual(report['scene']['goal'],'在海边安静阅读')
            self.assertEqual(report['receipt']['goal']['authorization'],'explicit_goal_revision')

    def test_merge_preserve_goal_also_blocks_implicit_literal_synchronization(self):
        before=base();old=before['fields']['scene']['value'];before['goal']=old+'。'
        with TemporaryDirectory() as folder:
            overlay=Path(folder)/'overlay.json';overlay.write_text(json.dumps({'fields':{'scene':field('空旷海边')}}),encoding='utf-8')
            code,result=run('merge','-',str(overlay),'--preserve-goal','--json',data=json.dumps(before))
        self.assertEqual(code,2,result);self.assertEqual(result['error']['code'],'goal_change_not_allowed')

    def test_exact_scene_goal_sync_is_not_blanket_blocked(self):
        before=base();old=before['fields']['scene']['value'];before['goal']=old+'。'
        with TemporaryDirectory() as folder:
            changes=Path(folder)/'changes.json';changes.write_text(json.dumps({'scene':'空旷海边'}),encoding='utf-8')
            code,report=run('revise','-','--changes',str(changes),'--receipt','--json',data=json.dumps(before))
        self.assertEqual(code,0,report);self.assertEqual(report['scene']['goal'],'空旷海边。')
        self.assertEqual(report['receipt']['goal']['authorization'],'literal_field_synchronization')


class VariantEnvelopeTests(unittest.TestCase):
    def variants(self, options, *args):
        scene=base();scene['fields']['camera.lens_mm']['status']='variable'
        with TemporaryDirectory() as folder:
            path=Path(folder)/'options.json';path.write_text(json.dumps({'camera.lens_mm':options}),encoding='utf-8')
            return run('variants','-','--options',str(path),'--seed','7',*args,'--json',data=json.dumps(scene))

    def test_opt_in_success_has_stats_and_same_candidates_as_legacy(self):
        opts=[50,85,85,35];code,legacy=self.variants(opts,'--count','2')
        self.assertEqual(code,0,legacy);self.assertEqual(len(legacy),2)
        code,report=self.variants(opts,'--count','2','--report')
        self.assertEqual(code,0,report);self.assertTrue(report['ok'])
        self.assertEqual(report['variants'],legacy)
        self.assertEqual(report['stats']['requested'],2);self.assertEqual(report['stats']['available'],2)
        self.assertEqual(report['stats']['returned'],2);self.assertEqual(report['stats']['examined'],2)
        self.assertEqual(report['axes'][0]['distinct_options'],3)

    def test_empty_combo_and_invalid_candidate_have_nonzero_envelopes_with_cause(self):
        for opts,cause in (([50,50],'insufficient_variants'),([-1],'insufficient_valid_variants')):
            code,report=self.variants(opts,'--count','1','--report')
            self.assertEqual(code,2,report);self.assertFalse(report['ok'])
            self.assertEqual(report['error']['code'],cause);self.assertEqual(report['variants'],[])
            self.assertEqual(report['stats']['returned'],0);self.assertTrue(report['suggestions'])


class VariantGoalSafetyTests(unittest.TestCase):
    def run_variants(self, scene, options, count=1):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'options.json';path.write_text(json.dumps(options),encoding='utf-8')
            return run('variants','-','--options',str(path),'--count',str(count),'--seed','0','--report','--json',data=json.dumps(scene))

    def test_stale_scene_variant_never_emits_old_goal_with_new_setting(self):
        scene=base();scene['fields']['scene']['status']='variable'
        code,report=self.run_variants(scene,{'scene':['空旷海边']})
        self.assertEqual(code,2,report);self.assertEqual(report['variants'],[])
        self.assertIn('goal_context_review_required',{row['code'] for row in report['common_issues']})
        self.assertIn('use_series_plan_with_explicit_goal',report['suggestions'])
        with self.assertRaises(WorkflowError) as error:
            variants(scene,{'scene':['空旷海边']},1,0)
        self.assertEqual(error.exception.code,'insufficient_valid_variants')

    def test_unsafe_setting_draw_is_counted_and_refilled_with_safe_other_axis(self):
        scene=base();old=scene['fields']['scene']['value']
        scene['fields']['scene']['status']='variable';scene['fields']['camera.lens_mm']['status']='variable'
        options={'scene':[old,'空旷海边'],'camera.lens_mm':[85]}
        code,report=self.run_variants(scene,options)
        self.assertEqual(code,0,report); self.assertEqual(report['stats']['rejected'],1)
        self.assertEqual(report['stats']['examined'],2)
        self.assertIn('goal_context_review_required',{row['code'] for row in report['common_issues']})
        safe=report['variants'][0]
        self.assertEqual(safe['fields']['scene']['value'],old)
        self.assertEqual(safe['fields']['camera.lens_mm']['value'],85)
        self.assertEqual(safe['goal'],scene['goal'])
        self.assertEqual(self.run_variants(scene,options)[1],report)

    def test_exact_literal_setting_synchronization_still_generates_variant(self):
        scene=base();scene['goal']=scene['fields']['scene']['value']+'。';scene['fields']['scene']['status']='variable'
        code,report=self.run_variants(scene,{'scene':['空旷海边']})
        self.assertEqual(code,0,report);self.assertEqual(report['variants'][0]['goal'],'空旷海边。')
        self.assertEqual(report['stats']['rejected'],0)
