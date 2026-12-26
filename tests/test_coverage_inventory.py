"""Coverage counts options, capabilities and reviewed scopes separately."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.assets import asset_coverage, load_asset_catalog, normalize_asset_catalog
from ds.compiler import compile_scene, validate_scene
from ds.coverage_inventory import method_applicability
from ds.methods import load_methods, method_schema, render_method
from ds.scene_templates import plan_scene_template
from ds.workflow import WorkflowError

ROOT = Path(__file__).resolve().parents[1]
CONTINUITY = ('atl-11-7f4dbf3d3f64', 'atl-19-48605ced8bd8',
              'atl-19-71052e5e9766', 'atl-19-c77a69885b49')


class CoverageInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_asset_catalog()
        cls.report = asset_coverage(cls.catalog)
        cls.rows = {row['dimension']: row for row in cls.report['dimensions']}

    def test_primary_assets_and_presets_have_distinct_counting_contracts(self):
        self.assertEqual(self.report['counting']['assets'], 'primary_target_only')
        self.assertIn('0', self.report['interpretation'])
        self.assertEqual(self.report['catalog_assets'], len(self.catalog['assets']))
        self.assertEqual(self.rows['preset']['primary_assets'], 0)
        self.assertEqual(self.rows['preset']['preset_count'], len(self.catalog['presets']))
        # The legacy display field remains compatible, but is explicitly labelled.
        self.assertEqual(self.rows['preset']['assets'], len(self.catalog['presets']))
        self.assertEqual(self.report['target_balance']['subject_primary_assets'],
                         sum(a['target'].startswith('subjects.') for a in self.catalog['assets']))
        self.assertFalse(self.report['target_balance']['is_project_capability_share'])

    def test_three_zero_material_fields_expose_existing_routes(self):
        # 合流后 aesthetics 已有 20 条素材，不再是零素材字段；三零字段仍暴露现有路由。
        for axis in ('aspect_ratio', 'occlusion', 'continuity'):
            with self.subTest(axis=axis):
                row = self.rows[axis]
                self.assertEqual(row['primary_assets'], 0)
                self.assertTrue(row['capability_routes'])
                self.assertEqual(row['image_verification'], 'not_performed')
        self.assertEqual(self.rows['aesthetics']['primary_assets'], 20)
        self.assertIn('fields.layout.value.relations', self.rows['occlusion']['structured_paths'])
        self.assertIn('inside-container-viewpoint', self.rows['occlusion']['related_template_ids'])
        self.assertEqual(self.rows['aspect_ratio']['template_output_ids'], [])
        self.assertTrue(self.rows['aspect_ratio']['template_input_ids'])
        self.assertTrue(self.rows['aesthetics']['direction_ids'])

    def test_linked_writes_and_preset_coverage_are_not_primary_assets(self):
        catalog = normalize_asset_catalog({'schema_version': 1, 'assets': [
            {'id': 'fixture.scene', 'name': '场景', 'target': 'scene', 'value': '房间',
             'patches': {'aspect_ratio': '4:5'}},
        ], 'presets': [{'id': 'fixture.preset', 'name': '组合',
                        'selections': [{'id': 'fixture.scene'}]}]})
        report = asset_coverage(catalog)
        rows = {r['dimension']: r for r in report['dimensions']}
        self.assertEqual(rows['aspect_ratio']['primary_assets'], 0)
        self.assertEqual(rows['aspect_ratio']['linked_assets'], 1)
        self.assertEqual(rows['aspect_ratio']['preset_writes'], 1)
        self.assertEqual(rows['scene']['primary_assets'], 1)
        self.assertEqual(report['count_sources']['assets'], 'selected_catalog')
        self.assertEqual(report['count_sources']['methods'], 'bundled')

    def test_method_scopes_follow_template_text_not_names(self):
        for index, identity in enumerate(CONTINUITY):
            before = deepcopy(load_methods()[identity])
            schema = method_schema(identity)
            scope = schema['applicability']
            self.assertEqual(scope['scope'], 'single_frame' if index == 0 else 'cross_frame_reference')
            self.assertEqual(scope['single_frame'], index == 0)
            self.assertEqual(load_methods()[identity], before)
            self.assertTrue(render_method(identity)['instruction'])
        self.assertEqual(self.rows['continuity']['primary_methods'], 4)
        self.assertEqual(self.rows['continuity']['primary_methods_by_scope'],
                         {'single_frame': 1, 'cross_frame_reference': 3, 'unreviewed': 0})

    def test_method_coverage_annotations_preserve_existing_rows(self):
        from ds.coverage_inventory import annotate_method_coverage
        source = [{'dimension': 'continuity', 'primary_rules': 4, 'options': list(CONTINUITY)}]
        before = deepcopy(source)
        result = annotate_method_coverage(source)
        self.assertEqual(source, before)
        self.assertEqual(result[0]['primary_rules'], 4)
        self.assertEqual(result[0]['primary_rules_by_scope']['single_frame'], 1)
        self.assertEqual(result[0]['primary_rules_by_scope']['cross_frame_reference'], 3)
        self.assertIn('跨镜头', result[0]['scope_note'])

    def test_all_bundled_method_bodies_have_a_reviewed_scope(self):
        summary = self.report['method_scope_summary']
        self.assertEqual(summary['total'], 362)
        self.assertEqual(summary['reviewed'], 362)
        self.assertEqual(summary['counts']['unreviewed'], 0)
        self.assertEqual(summary['counts'], {
            'single_frame': 339, 'cross_frame_reference': 4, 'unreviewed': 0,
            'motion_design_still': 14, 'multi_capture_composite': 3,
            'multi_panel_composition': 2,
        })
        self.assertEqual(summary['batch_count'], 33)
        self.assertEqual(summary['unreviewed_ids'], [])
        methods = load_methods()
        self.assertEqual(method_applicability(methods['atl-09-f7da3ca3119d'])['scope'],
                         'multi_capture_composite')
        self.assertEqual(method_applicability(methods['atl-13-057d2a623c9e'])['scope'],
                         'motion_design_still')
        self.assertEqual(method_applicability(methods['atl-14-95d3f899058f'])['scope'],
                         'multi_panel_composition')

    def test_new_aesthetic_and_wardrobe_routes_are_not_reported_as_empty_capabilities(self):
        for axis in ('mood', 'grading', 'clothing'):
            with self.subTest(axis=axis):
                self.assertTrue(self.rows[axis]['capability_routes'])
                self.assertTrue(self.rows[axis]['structured_paths'])
        self.assertEqual(self.rows['mood']['primary_assets'], 17)
        self.assertTrue(any(row['id'] == 'mature-mood-melancholic-poised' and row['target'] == 'mood'
                            for row in self.catalog['assets']))
        self.assertEqual(self.rows['grading']['primary_assets'], 1)
        self.assertIn('ds wardrobe schema --json', self.rows['clothing']['capability_routes'][0]['commands'])

    def test_direction_counts_follow_actual_fields(self):
        from ds.directions import list_directions
        expected = sorted(d['id'] for d in list_directions() if 'aesthetics' in d['fields'])
        self.assertEqual(self.rows['aesthetics']['direction_ids'], expected)
        self.assertEqual(self.report['catalog_directions'], len(list_directions()))


class OcclusionEntryExampleTests(unittest.TestCase):
    def scene(self):
        return json.loads((ROOT / 'examples/single-frame/occlusion-container-scene.json').read_text())

    def params(self):
        return json.loads((ROOT / 'examples/single-frame/occlusion-container-params.json').read_text())

    def test_existing_template_binds_actual_object_and_protects_face(self):
        scene, params = self.scene(), self.params()
        before = deepcopy(scene)
        plan = plan_scene_template(scene, 'inside-container-viewpoint', params)
        self.assertEqual(scene, before)
        out = plan['scene']
        self.assertTrue(validate_scene(out, strict=True)['ok'])
        self.assertTrue(compile_scene(out)['ok'])
        self.assertEqual(out['production'], before['production'])
        self.assertEqual(out['fields']['subjects.a.appearance'], before['fields']['subjects.a.appearance'])
        relations = out['fields']['layout']['value']['relations']
        self.assertTrue(any(r['kind'] == 'occludes' for r in relations))
        self.assertTrue(any(r['kind'] == 'no_overlap' and r['b'] == 'tpl-container-face' for r in relations))
        self.assertIn('脸部', out['fields']['framing']['value']['visible'])

    def test_missing_binding_or_hidden_face_is_rejected_without_writes(self):
        for mutate in ('missing_object', 'excluded_face'):
            scene = self.scene()
            if mutate == 'missing_object':
                scene['production']['blocking']['objects'].clear()
            else:
                scene['fields']['framing'] = {'status': 'specified', 'value': {'excluded': ['脸部']}}
            before = deepcopy(scene)
            with self.assertRaises(WorkflowError):
                plan_scene_template(scene, 'inside-container-viewpoint', self.params())
            self.assertEqual(scene, before)

    def test_claimed_occlusion_cannot_cover_protected_face(self):
        out = plan_scene_template(self.scene(), 'inside-container-viewpoint', self.params())['scene']
        layout = out['fields']['layout']['value']
        anchors = {a['id']: a for a in layout['anchors']}
        anchors['tpl-container-rim']['box'] = anchors['tpl-container-face']['box'][:]
        report = validate_scene(out)
        self.assertFalse(report['ok'])
        self.assertTrue(any(i['code'].startswith('SPATIAL_') for i in report['issues']))


if __name__ == '__main__':
    unittest.main()
