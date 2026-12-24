"""An opt-in renderer gate for structured layout; assertions are not renders."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.render_preflight import backend_profile_schema, preflight_render

ROOT = Path(__file__).resolve().parents[1]
W, H = 2049, 1366


def scene(*, geometry=True, layout=True):
    data = json.loads((ROOT / 'examples/07-layout.json').read_text(encoding='utf-8'))
    data['production'] = {'delivery': {'count': 1, 'independent': True, 'resolution_preset': '2K'}}
    if not layout:
        data['fields'].pop('layout')
    elif geometry:
        data['fields']['layout']['value']['controls'] = {'geometry': [
            {'id': 'diagonals', 'kind': 'parallel_lines', 'box': [.10, .10, .80, .80],
             'count': 3, 'angle_deg': 28},
        ]}
    return data


def backend(*, evidence='declared', size_evidence='declared', features=None, w=W, h=H):
    data = {'name': 'synthetic fixture', 'evidence': size_evidence,
            'sizes': [{'width_px': w, 'height_px': h}]}
    if features is not None:
        data['layout_controls'] = {'evidence': evidence, 'features': features}
    return data


def check(data, profile, **policy):
    return preflight_render(data, profile, layout_policy=policy)


class LayoutEvidenceTests(unittest.TestCase):
    def test_hard_unknown_prompt_only_and_unsupported_never_pass_size_green(self):
        for mode in ('unknown', 'prompt_only', 'unsupported'):
            with self.subTest(mode=mode):
                profile = backend(features={} if mode == 'unknown' else {'geometry': mode})
                out = check(scene(), profile, geometry='required')
                self.assertFalse(out['ok'])
                self.assertEqual(out['status'], 'layout_blocked')
                layout = out['layout_preflight']
                self.assertEqual(layout['size_status'], 'declared_exact')
                self.assertEqual(layout['items']['geometry']['capability'], mode)
                self.assertIsNone(layout['handoff'])
                self.assertFalse(layout['backend_called'])
                self.assertEqual(layout['actual_image'], 'not_inspected')

    def test_soft_unavailable_keeps_size_gate_and_indicates_warning(self):
        for features in (None, {}, {'geometry': 'prompt_only'}, {'geometry': 'unsupported'}):
            with self.subTest(features=features):
                out = check(scene(), backend(features=features), geometry='preferred')
                self.assertTrue(out['ok'])
                self.assertEqual(out['status'], 'declared_exact')
                self.assertEqual(out['issues'][-1]['severity'], 'warning')
                self.assertIsNone(out['layout_preflight']['handoff'])

    def test_conditioned_handoff_only_reports_declared_or_observed_capability(self):
        for evidence in ('declared', 'observed'):
            with self.subTest(evidence=evidence):
                data = scene()
                profile = backend(evidence=evidence, features={'geometry': 'conditioned', 'regions': 'conditioned'})
                before = copy.deepcopy((data, profile))
                out = check(data, profile, geometry='required', regions='required')
                self.assertTrue(out['ok'])
                layout = out['layout_preflight']
                self.assertEqual(layout['items']['geometry']['evidence'], evidence)
                self.assertEqual(layout['items']['regions']['evidence'], evidence)
                self.assertEqual(layout['items']['geometry']['admission'], 'available')
                self.assertEqual(layout['actual_image'], 'not_inspected')
                self.assertFalse(layout['backend_called'])
                handoff = layout['handoff']
                self.assertEqual(handoff['frame_size'], {'width_px': W, 'height_px': H})
                self.assertEqual(handoff['purpose'], 'authored_conditioning_input')
                self.assertEqual(handoff['geometry'][0]['id'], 'diagonals')
                self.assertEqual(len(handoff['geometry'][0]['paths']), 3)
                self.assertIn('receiver-face', {row['id'] for row in handoff['regions']})
                handoff['geometry'][0]['paths'].clear()
                self.assertEqual((data, profile), before)

    def test_missing_authored_layout_does_not_become_conditioned_by_capability(self):
        profile = backend(features={'geometry': 'conditioned', 'regions': 'conditioned'})
        for data, feature in ((scene(geometry=False), 'geometry'), (scene(layout=False), 'regions')):
            with self.subTest(feature=feature):
                out = check(data, profile, **{feature: 'required'})
                self.assertFalse(out['ok'])
                row = out['layout_preflight']['items'][feature]
                self.assertEqual(row['capability'], 'conditioned')
                self.assertEqual(row['admission'], 'missing_authored_control')
                self.assertIsNone(out['layout_preflight']['handoff'])

    def test_invalid_authored_geometry_not_exported_even_with_positive_evidence(self):
        data = scene()
        data['fields']['layout']['value']['controls']['geometry'][0]['angle_deg'] = 181
        out = check(data, backend(features={'geometry': 'conditioned'}), geometry='required')
        self.assertFalse(out['ok'])
        self.assertIsNone(out['layout_preflight']['handoff'])
        issue = next(row for row in out['issues'] if row['code'] == 'BACKEND_LAYOUT_INVALID_SCENE')
        self.assertTrue(issue['details']['issues'])

    def test_requirements_do_not_convert_wrong_size_to_success(self):
        data = scene()
        profile = backend(features={'geometry': 'conditioned'}, w=1536, h=1024)
        out = check(data, profile, geometry='required')
        self.assertFalse(out['ok'])
        self.assertEqual(out['status'], 'declared_unavailable')
        self.assertEqual(out['layout_preflight']['items']['geometry']['admission'], 'available')
        self.assertIsNone(out['layout_preflight']['handoff'])

    def test_preferred_missing_feature_does_not_hide_available_other_payload(self):
        out = check(scene(), backend(features={'geometry': 'conditioned', 'regions': 'prompt_only'}),
                    geometry='required', regions='preferred')
        self.assertTrue(out['ok'])
        self.assertEqual(out['layout_preflight']['items']['regions']['admission'], 'not_conditioned')
        self.assertIn('geometry', out['layout_preflight']['handoff'])
        self.assertNotIn('regions', out['layout_preflight']['handoff'])

    def test_excluded_regions_do_not_enter_handoff(self):
        for typed in (False, True):
            data = scene(geometry=typed)
            spec = data['fields']['layout']['value']
            spec['anchors'].append({'id': 'omitted', 'label': '画外路牌', 'role': '道具',
                                    'box': [.1, .1, .04, .04], 'keep': False})
            data['fields']['framing']['value'] = {'shot': '双人中景',
                'excluded': [('anchor:' if typed else '') + 'omitted']}
            out = check(data, backend(features={'regions': 'conditioned'}), regions='required')
            self.assertTrue(out['ok'], out)
            self.assertNotIn('omitted', {row['id'] for row in out['layout_preflight']['handoff']['regions']})

    def test_legacy_layout_rejects_excluding_protected_regions_in_opt_in_handoff(self):
        profile = backend(features={'regions': 'conditioned'})
        for source, exclusion in (('keep', 'anchor:receiver-face'), ('keep', 'subject:a'),
                                  ('visible', 'subject:a'), ('attention', 'anchor:receiver-face')):
            with self.subTest(source=source, exclusion=exclusion):
                data = scene(geometry=False)
                layout = data['fields']['layout']['value']
                framing = {'shot': '双人中景', 'excluded': [exclusion]}
                data['fields']['framing']['value'] = framing
                if source != 'keep':
                    layout['anchors'][0]['keep'] = False
                if source == 'visible':
                    framing['visible'] = ['anchor:receiver-face']
                elif source == 'attention':
                    layout['attention'] = ['receiver-face']
                out = check(data, profile, regions='required')
                self.assertEqual(out['status'], 'layout_blocked')
                self.assertIsNone(out['layout_preflight']['handoff'])
                issue = next(row for row in out['issues'] if row['code'] == 'BACKEND_LAYOUT_INVALID_SCENE')
                conflict = issue['details']['issues'][0]
                self.assertEqual(conflict['code'], 'LAYOUT_CONTROL_VISIBILITY_CONFLICT')
                self.assertEqual(conflict['path'], 'fields.framing.value.excluded')

    def test_legacy_optional_subject_exclusion_can_still_export_other_regions(self):
        data = scene(geometry=False)
        data['fields']['layout']['value']['anchors'][0]['keep'] = False
        data['fields']['framing']['value'] = {'shot': '场景与人物', 'excluded': ['subject:a']}
        out = check(data, backend(features={'regions': 'conditioned'}), regions='required')
        self.assertTrue(out['ok'], out)
        ids = {row['id'] for row in out['layout_preflight']['handoff']['regions']}
        self.assertNotIn('receiver-face', ids)
        self.assertIn('giver-face', ids)

    def test_malformed_contract_returns_friendly_issues(self):
        for caps in (None, {'evidence': 'guess', 'features': {}}, {'evidence': 'declared', 'features': []},
                     {'evidence': 'declared', 'features': {'gaze': 'conditioned'}},
                     {'evidence': 'declared', 'features': {'geometry': {}}},
                     {'evidence': 'observed', 'features': {'geometry': 'maybe'}},
                     {'evidence': 'declared', 'features': {}, 'extra': 'bad'}):
            profile = backend()
            profile['layout_controls'] = caps
            with self.subTest(caps=caps):
                self.assertEqual(check(scene(), profile, geometry='required')['status'], 'invalid_backend')
        for policy in ('required', [], {'geometry': []}, {'bad': 'required'}):
            with self.subTest(policy=policy):
                self.assertEqual(preflight_render(scene(), backend(), layout_policy=policy)['status'],
                                 'invalid_layout_policy')

    def test_legacy_profile_schema_and_output_baseline_do_not_pick_up_layout_policy(self):
        data = scene()
        base = preflight_render(data, backend())
        self.assertEqual(set(base), {'ok', 'status', 'scope', 'automatic_resize', 'backend',
            'expected_size', 'nearest_same_ratio', 'issues', 'message', 'action'})
        self.assertEqual(base, preflight_render(data, backend(), layout_policy={}))
        self.assertEqual(base, preflight_render(data, backend(features={'geometry': 'conditioned'})))
        self.assertIn('layout_controls', backend_profile_schema()['optional_keys'])


class LayoutCapabilityCliTests(unittest.TestCase):
    def run_cli(self, *args, data=None):
        return subprocess.run([sys.executable, '-m', 'ds', *args], cwd=ROOT,
                              input=json.dumps(data, ensure_ascii=False), text=True, capture_output=True)

    def test_preflight_and_compile_admit_and_export_structured_data_or_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cap.json'
            for mode, code in (('prompt_only', 2), ('conditioned', 0)):
                path.write_text(json.dumps(backend(features={'geometry': mode})), encoding='utf-8')
                for command in ('preflight', 'compile'):
                    with self.subTest(command=command, mode=mode):
                        proc = self.run_cli(command, '-', '--backend', str(path), '--json',
                                            '--layout-control', 'geometry=required', data=scene())
                        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
                        out = json.loads(proc.stdout)
                        if command == 'compile' and code:
                            self.assertNotIn('prompt', out)
                            self.assertEqual(out['error']['code'], 'render_preflight_blocked')
                        elif command == 'compile':
                            self.assertTrue(out['prompt'])
                            self.assertIn('geometry', out['render_preflight']['layout_preflight']['handoff'])
                        else:
                            self.assertEqual(out['ok'], code == 0)

    def test_compile_never_drops_policy_on_plain_prompt_or_no_backend(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cap.json'
            path.write_text(json.dumps(backend(features={'geometry': 'conditioned'})), encoding='utf-8')
            args = ['compile', '-', '--layout-control', 'geometry=required']
            proc = self.run_cli(*args, '--backend', str(path), data=scene())
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, '')
            self.assertEqual(json.loads(proc.stderr)['error']['code'], 'layout_control_json_required')
            proc = self.run_cli(*args, '--json', data=scene())
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn('prompt', json.loads(proc.stdout))
            self.assertEqual(json.loads(proc.stdout)['error']['code'], 'layout_control_backend_required')
            proc = self.run_cli(*args, '--json', '--backend', '', data=scene())
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn('prompt', json.loads(proc.stdout))
            self.assertEqual(json.loads(proc.stdout)['error']['code'], 'layout_control_backend_required')

    def test_cli_rejects_compiled_prompt_when_keep_and_handoff_exclusion_conflict(self):
        data = scene(geometry=False)
        data['fields']['framing']['value'] = {'shot': '双人中景', 'excluded': ['anchor:receiver-face']}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cap.json'
            path.write_text(json.dumps(backend(features={'regions': 'conditioned'})), encoding='utf-8')
            for policy in ('required', 'preferred'):
                proc = self.run_cli('compile', '-', '--backend', str(path), '--json',
                                    '--layout-control', 'regions=' + policy, data=data)
                self.assertEqual(proc.returncode, 2)
                out = json.loads(proc.stdout)
                self.assertIsNone(out.get('prompt'))
                self.assertIn('LAYOUT_CONTROL_VISIBILITY_CONFLICT', {i['code'] for i in out['issues']})
                self.assertNotIn('render_preflight', out)

    def test_malformed_or_duplicate_flags_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cap.json'
            path.write_text(json.dumps(backend()), encoding='utf-8')
            for policies in (['geometry'], ['geometry=required', 'geometry=preferred'], ['video=required']):
                flags = [arg for policy in policies for arg in ('--layout-control', policy)]
                proc = self.run_cli('preflight', '-', '--backend', str(path), '--json', *flags, data=scene())
                self.assertEqual(proc.returncode, 2, proc.stdout)
                self.assertEqual(json.loads(proc.stdout)['error']['code'], 'invalid_layout_control')
