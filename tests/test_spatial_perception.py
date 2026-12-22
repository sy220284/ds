from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.methods import load_methods, render_method, MethodError
from ds.compiler import validate_scene

ROOT = Path(__file__).resolve().parents[1]
IDS = ['parallel-projection','oblique-projection','isometric-projection','flat-space','deep-space',
       'layered-foreground','crystalline-balance','figure-ground-reversal','gestalt-closure',
       'common-region','common-direction','isolation','value-masses']
PREFIX = 'ds-spatial-'

class SpatialPerceptionTests(unittest.TestCase):
    def test_all_selected_methods_are_discoverable_typed_and_rendered(self):
        methods = load_methods()
        for key in IDS:
            with self.subTest(key=key):
                self.assertIn(PREFIX + key, methods)
                row = render_method(PREFIX + key)
                self.assertGreaterEqual(len(row['parameters']), 3)
                self.assertTrue(row['checks'])
                self.assertNotIn('{', row['instruction'])

    def test_value_masses_reject_inconsistent_area_and_thresholds(self):
        for params in ({'dark_pct':70,'mid_pct':40,'light_pct':10},
                       {'dark_ceiling':75,'light_floor':60}):
            with self.assertRaises(MethodError) as cm:
                render_method(PREFIX+'value-masses',params)
            self.assertEqual(cm.exception.code,'CONSTRAINT_FAILED')

    def test_depth_and_closure_bounds(self):
        for key,params in [('deep-space',{'near_m':4,'middle_m':2}),
                           ('gestalt-closure',{'visible_pct':0}),
                           ('crystalline-balance',{'max_weight':.1,'min_weight':.4})]:
            with self.assertRaises(MethodError):
                render_method(PREFIX+key,params)

    def test_isometric_is_fixed_equal_axis_not_free_perspective(self):
        row=render_method(PREFIX+'isometric-projection',{'axis_length':.3})
        self.assertIn('120°',row['instruction'])
        self.assertIn('等缩短',row['instruction'])
        with self.assertRaises(MethodError):
            render_method(PREFIX+'isometric-projection',{'axis_angle':45})

    def test_projection_has_machine_readable_construction_not_image_measurement(self):
        plan=render_method(PREFIX+'isometric-projection')['construction_plan']
        self.assertEqual(plan['evidence'],'authored_intent')
        self.assertEqual(len(plan['axis_vectors']),3)
        from math import hypot
        lengths=[hypot(*v) for v in plan['axis_vectors']]
        for length in lengths:self.assertAlmostEqual(length,.25)
        for a,b in zip(plan['axis_vectors'],plan['axis_vectors'][1:]):
            self.assertAlmostEqual(sum(x*y for x,y in zip(a,b))/(.25*.25),-.5)

    def test_deep_space_rejects_same_size_recession_under_parallel_projection(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        scene['fields']['focus']={'status':'specified','value':{'controls':{'projection':{'model':'orthographic'}}}}
        scene['fields']['depth_organization']={'status':'specified','value':'近大远小','source':'method:'+PREFIX+'deep-space'}
        self.assertTrue(any(i['code']=='SPATIAL_DEPTH_PROJECTION_CONFLICT' for i in validate_scene(scene)['issues']))

    def run_cli(self,*args):
        p=subprocess.run([sys.executable,'-m','ds',*args,'--json'],cwd=ROOT,capture_output=True,text=True)
        return p.returncode,json.loads(p.stdout)

    def test_projection_apply_preserves_focus_and_compiles_via_public_cli(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        scene['fields']['style']={'status':'specified','value':'精细插画'}
        scene['fields']['focus']={'status':'specified','value':{'primary':'面部','description':'原有焦点描述','controls':{'focal_plane':{'mode':'normal'}}}}
        with tempfile.TemporaryDirectory() as d:
            input=Path(d)/'scene.json';input.write_text(json.dumps(scene))
            rc,out=self.run_cli('method','apply',str(input),PREFIX+'isometric-projection')
            self.assertEqual(rc,0,out)
            updated=out['scene'] if 'scene' in out else out
            v=updated['fields']['focus']['value']
            self.assertEqual(v['primary'],'面部')
            self.assertEqual(v['controls']['projection']['model'],'orthographic')
            self.assertEqual(v['controls']['focal_plane'],{'mode':'normal'})
            input.write_text(json.dumps(updated))
            rc,compiled=self.run_cli('compile',str(input))
            self.assertEqual(rc,0,compiled)
            self.assertIn('120°',json.dumps(compiled,ensure_ascii=False))

    def test_projection_declared_conflict_and_photography_rejected(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        scene['fields']['focus']={'status':'specified','value':{'controls':{'projection':{'model':'rectilinear'}}}}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'s.json';p.write_text(json.dumps(scene))
            rc,out=self.run_cli('method','apply',str(p),PREFIX+'isometric-projection')
            self.assertNotEqual(rc,0,out)
            self.assertIn('projection',json.dumps(out))
        scene['fields']['focus']={'status':'specified','source':'method:'+PREFIX+'parallel-projection',
                                 'value':{'controls':{'projection':{'model':'orthographic'}}}}
        scene['fields']['style']={'status':'specified','value':{'scope':'whole_frame','render_medium':'photography'}}
        result=validate_scene(scene)
        self.assertTrue(any(i['code']=='SPATIAL_PROJECTION_MEDIUM_CONFLICT' for i in result['issues']),result)

    def test_oblique_model_disables_inapplicable_optics_estimate(self):
        from ds.global_scene_controls import optical_estimate_blockers
        fields={'focus':{'status':'specified','value':{'controls':{'projection':{'model':'oblique'}}}}}
        self.assertTrue(optical_estimate_blockers(fields))

    def test_area_weights_corridor_limits_and_bad_types(self):
        for key,params in [('parallel-projection',{'scale':.9,'margin':.1}),
                           ('crystalline-balance',{'min_weight':1.2,'max_weight':1.4}),
                           ('layered-foreground',{'layers':5,'opening':.7,'offset':.2}),
                           ('common-region',{'padding':.2,'outside_gap':.1}),
                           ('isolation',{'group_gap':.2,'focal_gap':.1}),
                           ('common-direction',{'direction_deg':True})]:
            with self.subTest(key=key),self.assertRaises(MethodError):
                render_method(PREFIX+key,params)

    def test_append_flat_and_deep_is_explicit_error_not_success(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        scene['fields']['depth_organization']={'status':'specified','value':'空间设计',
            'source':'method:'+PREFIX+'flat-space + method:'+PREFIX+'deep-space'}
        self.assertTrue(any(i['code']=='SPATIAL_DEPTH_CONFLICT' for i in validate_scene(scene)['issues']))

    def test_new_projection_cannot_edit_locked_focus(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        scene['fields']['focus']={'status':'specified','value':'近侧眼','locked':True}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'s.json';p.write_text(json.dumps(scene))
            rc,out=self.run_cli('method','apply',str(p),PREFIX+'isometric-projection')
            self.assertNotEqual(rc,0,out)
            self.assertIn('locked_field',json.dumps(out))

    def test_invalid_dormant_source_does_not_change_legacy(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        before=validate_scene(scene)
        after=deepcopy(scene)
        after['fields']['depth_organization']={'status':'unknown','source':'method:'+PREFIX+'flat-space + method:'+PREFIX+'deep-space'}
        self.assertEqual(validate_scene(after)['ok'],before['ok'])
