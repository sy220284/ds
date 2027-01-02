"""Public regressions for sparse, scoped, replayable v3 plans."""
import copy
import json
import subprocess
import sys
import unittest

from ds.decision_engine import design, validate

AXES = {'hierarchy', 'composition', 'space', 'camera', 'focus',
        'lighting', 'color', 'texture', 'finish', 'motion'}


class V3EndToEnd(unittest.TestCase):
    def plan(self, brief):
        report = design(brief)
        self.assertIn(report['status'], {'valid', 'conditional'}, report)
        self.assertEqual(report['schema_version'], 3)
        self.assertEqual(len(report['options']), 1)
        result = report['options'][0]
        self.assertEqual(result['author_brief'], brief)
        self.assertEqual(set(result['decisions']), AXES)
        self.assertEqual(validate(result), result['validation'])
        self.assertEqual(report['image_quality'], 'not_inspected')
        return result

    def test_sparse_single_selection_and_product_aspect(self):
        brief = {'techniques': ['achromatic']}
        p = self.plan(brief)
        d = p['decisions']
        self.assertEqual(d['composition']['aspect_ratio'], '9:16')
        self.assertEqual(d['composition']['aspect_ratio_source'], 'product_default')
        self.assertEqual(d['color']['saturation'], 0)
        for axis, fields in {
            'composition': ('framing', 'anchor', 'visible_height', 'primary_box'),
            'camera': ('focal_mm', 'height', 'pitch_deg', 'projection'),
            'lighting': ('key_azimuth_deg', 'fill', 'quality'),
            'finish': ('medium',), 'focus': ('focus',),
        }.items():
            for field in fields:
                self.assertIsNone(d[axis].get(field), (axis, field, d[axis]))
        self.assertEqual({t for a in d.values() for t in a['techniques']}, {'achromatic'})
        brief['aspect_ratio'] = '4:5'
        explicit=self.plan(brief)['decisions']['composition']
        self.assertEqual(explicit['aspect_ratio'], '4:5')
        self.assertEqual(explicit['aspect_ratio_source'], 'author')

    def test_exact_author_and_center_preference(self):
        req = {'techniques': ['centered'], 'constraints': {'anchor': [.52000000000001, .5]},
               'relations': {'regions': [{'id': '主体', 'role': 'primary'}]}}
        baseline = copy.deepcopy(req)
        p = self.plan(req)
        self.assertEqual(p['decisions']['composition']['anchor'], req['constraints']['anchor'])
        self.assertEqual(req, baseline)
        p['author_brief']['constraints']['anchor'][0] = .8
        self.assertEqual(req, baseline)
        self.assertEqual(validate(p)['status'], 'invalid')

    def test_scoped_finish_and_lighting(self):
        req = {'relations': {'regions': [{'id': 'a', 'role': 'primary'}, {'id': 'b', 'role': 'support'}]},
               'techniques': [{'id': 'watercolor', 'scope': {'region': 'a'}},
                              {'id': 'cg-render', 'scope': {'region': 'b'}}]}
        p = self.plan(req)
        finish = p['decisions']['finish']
        self.assertIsNone(finish.get('medium'))
        self.assertEqual(set(finish['techniques']), {'watercolor', 'cg-render'})
        local={(t['scope']['ids'][0],t['targets'].get('medium')) for t in finish['local_targets']}
        self.assertTrue({('a','painting'),('b','cg')}<=local)
        self.assertEqual({tuple(r['scope']['ids']) for r in p['technique_receipts']},
                         {('a',), ('b',)})
        req['techniques'].reverse()
        q = self.plan(req)
        self.assertEqual(p['decisions'], q['decisions'])
        self.assertEqual(p['relations'], q['relations'])

    def test_replay_tampering_and_v2_refusal(self):
        p = self.plan({'techniques': ['achromatic']})
        for mutate in (
            lambda v: v.update(schema_version=2),
            lambda v: v.pop('author_brief'),
            lambda v: v['decisions']['camera'].update(focal_mm=50),
            lambda v: v['technique_receipts'].clear(),
        ):
            q = copy.deepcopy(p)
            mutate(q)
            self.assertEqual(validate(q)['status'], 'invalid')
        q = copy.deepcopy(p)
        q['validation'] = {'status': 'invalid', 'issues': []}
        self.assertEqual(validate(q), p['validation'])

    def test_zero_effect_preserves_physical_structure(self):
        req = {'relations': {
            'regions': [{'id': 'p', 'role': 'primary', 'surface': {'transmission': 'opaque'}}],
            'lights': [{'id': 'L', 'role': 'practical', 'strength': 0,
                        'effects': [{'region': 'p', 'kind': 'transmission', 'strength': 1}]}]}}
        # Inactive source must not establish a contradiction; active source must.
        self.plan(req)
        req['relations']['lights'][0]['strength'] = 1
        self.assertEqual(design(req)['status'], 'invalid')

    def test_same_light_direction_with_explicit_bearings(self):
        req = {'constraints': {'key_azimuth_deg': 360, 'key_elevation_deg': 0},
               'relations': {'lights': [{'id': 'L', 'role': 'key', 'azimuth_deg': 0, 'elevation_deg': 0}]}}
        p = self.plan(req)
        self.assertEqual(p['decisions']['lighting']['key_azimuth_deg'], 360)

    def test_active_occlusion_requires_distance_order(self):
        req = {'relations': {'regions': [
            {'id': 'a', 'role': 'primary', 'box': [.1, .1, .5, .5], 'space': {'distance_m': 8}},
            {'id': 'b', 'role': 'support', 'box': [.2, .2, .5, .5], 'space': {'distance_m': 2}}],
            'links': [{'from': 'a', 'to': 'b', 'kind': 'occludes'}]}}
        self.assertEqual(design(req)['status'], 'invalid')
        req['relations']['regions'][0]['space']['distance_m'] = 1
        self.plan(req)

    def test_unbound_selected_evidence_is_conditional(self):
        req = {'techniques': ['s-curve'], 'available': {'curved_path': True}}
        p = self.plan(req)
        self.assertEqual(p['validation']['status'], 'conditional')
        self.assertNotEqual(p['technique_receipts'][0]['status'], 'bound')

    def test_unicode_cli_bad_input_has_structured_diagnostic(self):
        for payload in ('{"\\ud800": 1}', '{"techniques": ["\\ud800"]}'):
            proc = subprocess.run([sys.executable, '-m', 'ds', 'design', '-'],
                                  input=payload, text=True, capture_output=True)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertEqual(json.loads(proc.stdout)['status'], 'invalid')
            self.assertNotIn('Traceback', proc.stderr)

    def test_mirror_backface_cannot_directly_reflect_to_camera(self):
        req = {'relations': {'regions': [{'id': 'p', 'role': 'primary',
                   'surface': {'reflectance': 'mirror', 'normal': [0, 0, -1]}}],
               'lights': [{'id': 'k', 'role': 'key', 'azimuth_deg': 0, 'elevation_deg': 0,
                           'effects': [{'region': 'p', 'kind': 'specular', 'direct': True, 'strength': 1}]}]}}
        self.assertEqual(design(req)['status'], 'invalid')
        req['relations']['lights'][0]['effects'][0]['strength'] = 0
        self.plan(req)
        req['relations']['lights'][0]['effects'][0]['strength'] = 1
        req['relations']['regions'][0]['surface']['normal'] = [0, 0, 1]
        self.plan(req)

    def test_freeze_and_tone_known_artist_mismatch_are_not_silent(self):
        motion = {'techniques': ['freeze'], 'relations': {
            'regions': [{'id': 'p', 'role': 'primary',
                         'motion': {'path': [[.1, .1], [.9, .9]], 'interval_s': .1}}],
            'exposure': {'duration_s': .1}}}
        p = self.plan(motion)
        self.assertEqual(p['validation']['status'],'conditional')
        notes = {x['code']:x['severity'] for x in p['validation']['issues']}
        self.assertEqual(notes['FREEZE_MOTION_NOTE'],'warning')
        # Matched camera movement has exactly zero relative blur even for a
        # moving subject, so lack of absolute stillness is not a conflict.
        motion['relations']['exposure'].update(camera_path=[[.1,.1],[.9,.9]],interval_s=.1)
        p = self.plan(motion)
        self.assertEqual(p['relations']['precision']['motion']['p']['relative_blur_vector'],[0,0])
        self.assertNotIn('FREEZE_MOTION_NOTE',{x['code'] for x in p['validation']['issues']})
        tone = {'techniques': ['low-key'], 'relations': {
            'tone': {'curve': [[0,0],[.5,.9],[1,1]]}}}
        p = self.plan(tone)
        self.assertEqual(p['validation']['status'],'conditional')
        notes = {x['code']:x['severity'] for x in p['validation']['issues']}
        self.assertEqual(notes['TONE_EXPRESSION_NOTE'],'warning')
        self.assertEqual(p['relations']['precision']['finish']['global']['curve'],tone['relations']['tone']['curve'])
        tone['relations']['tone']['curve'][1][1]=.2
        p = self.plan(tone)
        self.assertNotIn('TONE_EXPRESSION_NOTE',{x['code'] for x in p['validation']['issues']})

    def test_split_focus_requires_two_known_planes_and_assignments(self):
        req = {'techniques': ['split-focus'], 'relations': {'regions': [
            {'id': 'near', 'role': 'primary', 'anchor': [.25, .5], 'layer': 'near',
             'space': {'distance_m': 1}},
            {'id': 'far', 'role': 'support', 'anchor': [.75, .5], 'layer': 'far',
             'space': {'distance_m': 8}}]}}
        self.assertEqual(design(req)['status'], 'conditional')
        req['relations']['optics'] = {'focus_planes_m': [1, 8], 'focal_mm': 50,
                                     'f_number': 2, 'circle_mm': .03}
        req['relations']['regions'][0]['focus_detail'] = {'plane_index': 0}
        req['relations']['regions'][1]['focus_detail'] = {'plane_index': 1}
        p = self.plan(req)
        self.assertEqual(p['validation']['status'], 'valid')
        for rid in ('near', 'far'):
            self.assertEqual(p['relations']['focus_targets'][rid]['value'], 'sharp')
            self.assertEqual(p['relations']['precision']['focus'][rid]['defocus_mm'], 0)

    def test_independent_ten_axis_selection_orders(self):
        ids = ['single-focus', 'thirds', 'layered', 'low-angle', 'deep-focus',
               'side-light', 'analogous', 'clean-edges', 'watercolor', 'static']
        req = {'techniques': ids, 'relations': {'regions': [
            {'id': 'p', 'role': 'primary', 'box': [.2, .2, .4, .5], 'layer': 'mid'},
            {'id': 'b', 'role': 'quiet', 'box': [0, 0, 1, .2], 'layer': 'far'}]},
            'constraints': {'pitch_deg': 92}}
        p = self.plan(req)
        self.assertEqual(set(t for axis in p['decisions'].values() for t in axis['techniques']),
                         set(ids))
        for axis in AXES:
            self.assertEqual(len(p['decisions'][axis]['techniques']), 1)
        self.assertEqual(p['decisions']['camera']['pitch_deg'], 92)
        self.assertIsNone(p['decisions']['camera'].get('focal_mm'))
        q = self.plan({**req, 'techniques': list(reversed(ids))})
        self.assertEqual(p['decisions'], q['decisions'])
        self.assertEqual(p['relations'], q['relations'])
        self.assertEqual(p['technique_receipts'], q['technique_receipts'])

    def test_scoped_fill_never_replaces_key_or_author_fill(self):
        req = {'techniques': ['rembrandt', 'negative-fill',
                {'id': 'bounce', 'scope': {'light': 'fill'}}],
               'constraints': {'fill': 'low', 'key_azimuth_deg': -60},
               'available': {'face_receiver': True},
               'relations': {'regions': [
                   {'id': 'p', 'role': 'primary'}, {'id': 'reflector', 'role': 'support',
                    'surface': {'reflectance': 'glossy'}}],
                   'lights': [{'id': 'fill', 'role': 'fill', 'effects': [
                       {'region': 'p', 'kind': 'diffuse', 'direct': False, 'strength': .3,
                        'path': [{'region': 'reflector', 'interaction': 'reflection', 'factor': .6}]}]}]}}
        p = self.plan(req)
        d = p['decisions']['lighting']
        self.assertEqual(d['fill'], 'low')
        self.assertEqual(d['key_azimuth_deg'], -60)
        self.assertEqual(set(d['techniques']), {'rembrandt','negative-fill','bounce'})
        q = self.plan({**req, 'techniques': list(reversed(req['techniques']))})
        self.assertEqual(p['decisions'], q['decisions'])
        self.assertEqual(p['relations'], q['relations'])
