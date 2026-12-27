import json
import tempfile
import unittest
from pathlib import Path

from test_cli import run_cli

METHOD = 'atl-04-05aa77ec19ba'
PARAMS = {
    'line_feature': '便利店门框的霓虹边线',
    'edge_start': '左下边缘',
    'destination': '撑透明伞回头的女生',
    'intensity': '边缘清楚但不比主体亮',
}


class RecommendationFlowClosureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.source = self.path / 'scene.json'
        self.params = self.path / 'params.json'
        self.params.write_text(json.dumps(PARAMS, ensure_ascii=False))
        created = self.path / 'created.json'
        self.cli('create', '雨夜便利店，一个女生撑透明伞回头，霓虹反光，9:16',
                 '--count', '5', '--out', str(created))
        self.cli('choose', str(created), '--number', '1', '--out', str(self.source))

    def cli(self, *args, ok=True):
        p = run_cli(*args, '--json')
        if ok:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        else:
            self.assertNotEqual(p.returncode, 0, p.stdout)
        return json.loads(p.stdout)

    def test_direct_method_ready_report_can_be_chosen(self):
        report = self.cli('recommend', str(self.source), '--method', METHOD, '--params', str(self.params))
        self.assertEqual(report['status'], 'ready')
        self.assertEqual(report['selected'], PARAMS)
        saved = self.path / 'method.json'
        saved.write_text(json.dumps(report, ensure_ascii=False))
        after = self.cli('choose', str(saved), '--id', METHOD, '--scene', str(self.source))
        self.assertIn(PARAMS['destination'], after['fields']['composition']['value'])
        self.assertIn(PARAMS['line_feature'], after['fields']['composition']['value'])
        before = json.loads(self.source.read_text())
        self.assertEqual(before['fields']['layout'], after['fields']['layout'])
        self.assertEqual(before['goal'], after['goal'])

    def test_method_out_can_be_consumed_and_source_change_rejected(self):
        saved = self.path / 'method.json'
        result = self.cli('recommend', str(self.source), '--method', METHOD,
                          '--params', str(self.params), '--out', str(saved))
        self.assertTrue(result['results'][0]['replay_ready'])
        out = self.path / 'revised.json'
        after = self.cli('choose', str(saved), '--number', '1', '--scene', str(self.source), '--out', str(out))
        self.assertEqual(after, json.loads(out.read_text()))
        self.assertIn(PARAMS['line_feature'], after['fields']['composition']['value'])
        source = json.loads(self.source.read_text())
        source['fields']['camera.angle']['value'] = '略俯视'
        self.source.write_text(json.dumps(source, ensure_ascii=False))
        error = self.cli('choose', str(saved), '--id', METHOD, '--scene', str(self.source), ok=False)
        self.assertEqual(error['error']['code'], 'recommendation_stale')

    def test_conditional_recommendation_gives_actual_binding_command(self):
        saved = self.path / 'list.json'
        rec = self.cli('recommend', str(self.source), '--query', '引导线', '--atlas', '--out', str(saved))
        self.assertEqual(rec['results'][0]['status'], 'conditional')
        error = self.cli('choose', str(saved), '--id', METHOD, '--scene', str(self.source), ok=False)
        self.assertEqual(error['error']['code'], 'recommendation_not_ready')
        cmd = error['error']['next_command']
        self.assertEqual(cmd[:3], ['ds', 'recommend', str(self.source)])
        self.assertIn('--method', cmd)
        self.assertIn(METHOD, cmd)
        self.assertIn('--params', cmd)
        self.assertIn('--atlas', cmd)
        self.assertIn('--out', cmd)
        self.assertIn('line_feature', error['error']['binding_parameters'])
        self.assertIn('destination', error['error']['binding_parameters'])
        self.assertTrue(rec['results'][0]['next_command'])

    def test_wrong_binding_flag_points_to_params(self):
        err = self.cli('recommend', str(self.source), '--method', METHOD, '--bindings', str(self.params), ok=False)
        self.assertIn('--params', err['error']['next_command'])
        self.assertIn(str(self.params), err['error']['next_command'])

    def test_atlas_method_never_promotes_unbound_physical_carrier(self):
        saved = self.path / 'strict.json'
        result = self.cli('recommend', str(self.source), '--method', METHOD,
                          '--params', str(self.params), '--atlas', '--out', str(saved))
        self.assertFalse(result['results'][0]['replay_ready'])
        report = json.loads(saved.read_text())
        self.assertEqual(report['status'], 'conditional')
        self.assertTrue(any(x['code']=='ATLAS_VISIBLE_BINDING_REQUIRED' for x in report['reasons']))
        error = self.cli('choose', str(saved), '--number', '1', '--scene', str(self.source), ok=False)
        self.assertEqual(error['error']['code'], 'recommendation_not_ready')

    def test_autogenerated_composition_is_refinable_but_author_reclaim_is_not(self):
        from ds.atlas_recommendation import _author_guard
        from ds.workflow import revise_scene
        source = json.loads(self.source.read_text())
        # The first candidate is context-ranked, not necessarily centered.
        # Derive its expected automatic provenance from the actual saved
        # candidate identity rather than freezing an unrelated ranking choice.
        created = json.loads((self.path / 'created.json').read_text())
        selected_id = created['options'][0]['id']
        self.assertEqual(source['fields']['layout']['source'],
                         f"shot:{selected_id.rsplit('/', 1)[-1]}:auto")
        after = json.loads(json.dumps(source))
        after['fields']['composition'] = {'status':'specified','value':'新的真实构图设计','source':'method:'+METHOD}
        selection = {'selections':[{'id':METHOD,'params':PARAMS}]}
        reasons, _ = _author_guard(source, after, selection)
        self.assertFalse(any(x['code']=='ATLAS_AUTHOR_FIELD_REVIEW' for x in reasons))
        # Same-value explicit author choice must remove automatic ownership.
        claimed = revise_scene(source, {'composition': source['fields']['composition']['value']})
        reasons, _ = _author_guard(claimed, after, selection)
        self.assertTrue(any(x['code']=='ATLAS_AUTHOR_FIELD_REVIEW' for x in reasons))
        # An unrelated manually authored composition cannot pass merely from a shot source.
        forged = json.loads(json.dumps(source))
        forged['fields']['composition']['value'] = '明确人物靠右的设计'
        reasons, _ = _author_guard(forged, after, selection)
        self.assertTrue(any(x['code']=='ATLAS_AUTHOR_FIELD_REVIEW' for x in reasons))

    def test_user_declared_visible_carrier_closes_strict_quick_path(self):
        # An author actually confirms a physical edge. It is not invented by
        # the advisor. Adding its anchor does not claim the unrelated
        # generated composition field.
        source = json.loads(self.source.read_text())
        layout = source['fields']['layout']['value']
        layout['anchors'].append({'id':'doorline','label':PARAMS['line_feature'],
                                  'role':'引导线','layer':'foreground','box':[.04,.35,.1,.55]})
        changes = self.path / 'layout-changes.json'
        changes.write_text(json.dumps({'layout':layout}, ensure_ascii=False))
        declared = self.cli('revise', str(self.source), '--changes', str(changes))
        exact = self.path / 'declared.json'
        exact.write_text(json.dumps(declared, ensure_ascii=False))
        self.params.write_text(json.dumps({**PARAMS,'destination':'人物全身'},ensure_ascii=False))
        report = self.path / 'bound.json'
        summary = self.cli('recommend', str(exact), '--method', METHOD, '--params', str(self.params),
                           '--atlas','--out',str(report))
        self.assertTrue(summary['results'][0]['replay_ready'], summary)
        target = self.path / 'final.json'
        result = self.cli('choose', str(report), '--number', '1', '--scene', str(exact), '--out', str(target))
        self.assertEqual(result['fields']['layout'], declared['fields']['layout'])
        admission = self.cli('compile', str(target),'--delivery','--require-coordination','--prompt-style','compact','--handoff')
        self.assertEqual(admission['status'], 'admitted')
        self.assertIn(PARAMS['line_feature'], admission['prompt'])
        self.assertIn('透明伞', admission['prompt'])
        self.assertIn('回头', admission['prompt'])
        self.assertEqual(admission['aspect_ratio'], '9:16')

    def test_unsaved_summary_also_exposes_binding_command(self):
        report = self.cli('recommend', str(self.source), '--query', '引导线', '--atlas','--summary')
        self.assertEqual(report['results'][0]['status'], 'conditional')
        self.assertIn('--params', report['results'][0]['next_command'])

    def test_malformed_conditional_reason_does_not_crash_choose(self):
        saved = self.path / 'broken.json'
        self.cli('recommend',str(self.source),'--query','引导线','--atlas','--out',str(saved))
        report = json.loads(saved.read_text())
        for reasons in (['malformed'], [{'code': [], 'path':'params.line_feature'}],
                        [{'code': {}, 'path':'params.line_feature'}]):
            with self.subTest(reasons=reasons):
                report['results'][0]['reasons'] = reasons
                saved.write_text(json.dumps(report,ensure_ascii=False))
                result = self.cli('choose',str(saved),'--number','1','--scene',str(self.source),ok=False)
                self.assertIn(result['error']['code'], ('recommendation_report','recommendation_not_ready'))

    def test_malformed_shot_ownership_has_no_unhandled_exception(self):
        from ds.default_lifecycle import replaceable_shot_composition
        source = json.loads(self.source.read_text())
        source['fields']['layout']['value']['anchors'] = [{'id':'figure','box':'invalid'}]
        self.assertFalse(replaceable_shot_composition(source))

    def test_replay_rejects_nonobject_or_implicit_parameter_selection(self):
        from ds.flow_contract import scene_digest
        from ds.method_application import compose_methods
        from ds.methods import render_method
        source = json.loads(self.source.read_text())
        report = self.cli('recommend', str(self.source),'--method',METHOD,'--params',str(self.params))
        saved = self.path / 'tampered.json'
        for selection in (None, [], {'selections':[{'id':METHOD}]}):
            with self.subTest(selection=selection):
                altered = json.loads(json.dumps(report, ensure_ascii=False))
                altered['atlas'] = {}
                replay = altered['results'][0]['flow_replay']
                replay['selection'] = selection
                if isinstance(selection, dict):
                    replay['scene_sha256'] = scene_digest(compose_methods(source, selection, render_method))
                saved.write_text(json.dumps(altered, ensure_ascii=False))
                err = self.cli('choose',str(saved),'--number','1','--scene',str(self.source),ok=False)
                self.assertEqual(err['error']['code'],'recommendation_report')


class RecommendationMalformedSchemeTests(unittest.TestCase):
    def test_choose_rejects_malformed_saved_scheme_steps(self):
        source = Path(__file__).resolve().parents[1] / 'examples' / '00-portrait-single.json'
        original = source.read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            selections = path / 'selections.json'
            selections.write_text(json.dumps({'selections': [{'id': METHOD}]}), encoding='utf-8')
            saved = path / 'scheme.json'
            p = run_cli('recommend', str(source), '--selections', str(selections),
                        '--atlas', '--out', str(saved), '--json')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            report = json.loads(saved.read_text())
            self.assertEqual(report['report_kind'], 'scheme')
            self.assertEqual(report['results'][0]['status'], 'conditional')
            self.assertEqual(report['steps'][-1]['method_id'], METHOD)
            target = path / 'should-not-exist.json'
            args = ('choose', str(saved), '--number', '1', '--scene', str(source),
                    '--out', str(target), '--json')
            control = run_cli(*args)
            self.assertEqual(control.returncode, 2, control.stdout + control.stderr)
            self.assertEqual(control.stderr, '')
            error = json.loads(control.stdout)['error']
            self.assertEqual(error['code'], 'recommendation_not_ready')
            self.assertIn('--selections', error['next_command'])
            self.assertIn(METHOD, error['binding_schema_command'])
            self.assertFalse(target.exists())
            for steps in (True, 1, {'x': 1}, [None], ['not-a-step'],
                          [{}], [{'method_id': []}], [{'method_id': ''}]):
                with self.subTest(steps=steps):
                    saved.write_text(json.dumps({**report, 'steps': steps},
                                                ensure_ascii=False), encoding='utf-8')
                    p = run_cli(*args)
                    self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                    self.assertEqual(p.stderr, '')
                    self.assertEqual(json.loads(p.stdout)['error']['code'],
                                     'recommendation_report')
                    self.assertFalse(target.exists())
                    self.assertEqual(source.read_bytes(), original)
