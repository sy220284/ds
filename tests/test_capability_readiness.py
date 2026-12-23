"""Prompt coverage and optional report capabilities are distinct contracts."""
import json
from copy import deepcopy
import unittest

from ds.compiler import validate_scene
from test_cli import capture_main, run_cli
from test_compiler import field, make_scene


def core():
    scene = make_scene()
    scene['detail_level'] = 'core'
    scene['fields'] = {key: value for key, value in scene['fields'].items()
                       if key in ('scene', 'composition', 'framing', 'aspect_ratio', 'style')}
    return scene


class CapabilityReadinessTests(unittest.TestCase):
    def test_core_prompt_ready_without_optional_rig_or_boxes(self):
        scene = core()
        scene['fields']['light'] = field('左侧自然柔光')
        original = deepcopy(scene)
        report = validate_scene(scene, strict=True, delivery=True)
        self.assertTrue(report['ok'], report['issues'])
        self.assertEqual(report['issues'], [])
        self.assertEqual(scene, original)
        capabilities = report.get('capabilities', {})
        self.assertTrue(capabilities.get('prompt', {}).get('ready'), capabilities)
        for name, path in [('lighting-report', 'fields.light.value.lights'),
                           ('layout-map', 'fields.layout.value.anchors')]:
            with self.subTest(capability=name):
                self.assertFalse(capabilities[name]['ready'])
                issue = capabilities[name]['issues'][0]
                self.assertEqual(issue['path'], path)
                self.assertTrue(issue['fix'])
                self.assertTrue(issue['example'])

    def test_missing_prompt_coverage_does_not_block_independent_rig_report(self):
        scene = core()
        del scene['fields']['composition']
        scene['fields']['light'] = field({'lights': [{'id': 'key', 'role': 'key',
            'target': {'kind': 'scene'}, 'azimuth_deg': -30, 'elevation_deg': 25}]})
        report = validate_scene(scene)
        self.assertTrue(report['ok'])  # legacy non-strict semantics unchanged
        capabilities = report.get('capabilities', {})
        self.assertFalse(capabilities.get('prompt', {}).get('ready', True), capabilities)
        self.assertTrue(capabilities['lighting-report']['ready'])
        strict = validate_scene(scene, strict=True)
        self.assertFalse(strict['ok'])
        self.assertEqual(strict['capabilities']['lighting-report'], capabilities['lighting-report'])

    def test_inactive_fields_do_not_claim_report_readiness(self):
        for status in ('unknown', 'not_applicable'):
            scene = core()
            scene['fields']['light'] = field(None, status)
            scene['fields']['layout'] = field(None, status)
            report = validate_scene(scene)
            capabilities = report.get('capabilities', {})
            self.assertFalse(capabilities.get('lighting-report', {}).get('ready', True), report)
            self.assertFalse(capabilities['layout-map']['ready'])

    def test_invalid_scene_never_claims_capability_ready(self):
        for scene in (None, {'schema_version': 1, 'fields': []}):
            report = validate_scene(scene)
            capabilities = report.get('capabilities', {})
            self.assertEqual(set(capabilities), {'prompt', 'lighting-report', 'layout-map', 'camera-report'})
            self.assertTrue(all(not value['ready'] for value in capabilities.values()))

    def test_invalid_opt_in_rig_is_not_report_ready(self):
        scene = core()
        scene['fields']['light'] = field({'lights': []})
        report = validate_scene(scene)
        self.assertFalse(report['ok'])
        self.assertFalse(report['capabilities']['lighting-report']['ready'])
        self.assertTrue(report['capabilities']['lighting-report']['issues'])

    def test_report_error_preserves_code_and_provides_valid_opt_in_example(self):
        for name, path, old_code in [('lighting-report', 'light', 'light_rig_required'),
                                     ('layout-map', 'layout', 'layout_required')]:
            scene = core()
            rc, text = capture_main(name, '-', '--json', stdin=json.dumps(scene))
            error = json.loads(text)['error']
            self.assertEqual(rc, 2)
            self.assertEqual(error['code'], old_code)
            self.assertTrue(error.get('fix'), error)
            scene['fields'][path] = error['example']
            self.assertTrue(validate_scene(scene, strict=True)['ok'])
            rc, text = capture_main(name, '-', '--json', stdin=json.dumps(scene))
            self.assertEqual(rc, 0, text)
            self.assertTrue(validate_scene(scene)['capabilities'][name]['ready'])

    def test_real_validate_cli_exposes_additive_capabilities(self):
        result = run_cli('validate', '-', '--strict', '--json', data=json.dumps(core()))
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertIn('capabilities', report)
        self.assertTrue(report['capabilities']['prompt']['ready'])
        self.assertIn('coverage', report)

    def test_camera_report_availability_is_not_estimate_completeness(self):
        scene = core()
        caps = validate_scene(scene).get('capabilities', {})
        self.assertIn('camera-report', caps)
        camera = caps['camera-report']
        self.assertTrue(camera['ready'])
        self.assertFalse(camera['estimates']['field_of_view']['ready'])
        self.assertFalse(camera['estimates']['depth_of_field']['ready'])
        self.assertTrue(camera['estimates']['depth_of_field']['issues'][0]['fix'])
        rc, output = capture_main('camera-report', '-', '--json', stdin=json.dumps(scene))
        self.assertEqual(rc, 0, output)
        scene['fields'].update({
            'camera.sensor': field({'width_mm': 36, 'height_mm': 24}),
            'camera.lens_mm': field(50), 'camera.aperture': field(4),
            'camera.focus_distance_m': field(2),
        })
        camera = validate_scene(scene)['capabilities']['camera-report']
        self.assertTrue(camera['estimates']['field_of_view']['ready'])
        self.assertTrue(camera['estimates']['depth_of_field']['ready'])

    def test_declared_rig_and_layout_readiness_agree_with_real_report_commands(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        for filename, command in [('09-camera-light.json', 'lighting-report'),
                                   ('07-layout.json', 'layout-map')]:
            scene = json.loads((root / 'examples' / filename).read_text())
            report = validate_scene(scene, strict=True)
            self.assertTrue(report['capabilities'][command]['ready'], report)
            rc, output = capture_main(command, '-', '--json', stdin=json.dumps(scene))
            self.assertEqual(rc, 0, output)
