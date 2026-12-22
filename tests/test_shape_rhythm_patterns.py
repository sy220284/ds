"""Public method contract: real numeric skeletons, not only composition names."""
import json
import subprocess
import sys
import unittest
from ds.methods import MethodError, load_methods, render_method

KINDS = 't v wave zigzag triangle diamond concentric quadrants radial off-axis dual-axis odd grid scatter checkerboard stair cascade branch alternating progressive random'.split()

class ShapeRhythmTests(unittest.TestCase):
    def test_all_patterns_render_parameterized_geometry(self):
        methods = load_methods()
        for kind in KINDS:
            with self.subTest(kind=kind):
                identity = 'pattern-' + kind
                self.assertIn(identity, list(methods))
                result = render_method(identity)
                self.assertIn('scaffold', result)
                self.assertEqual(result['scaffold']['evidence'], 'designed_coordinates_only')
                self.assertEqual(result['scaffold']['actual_image'], 'not_inspected')
                self.assertTrue(result['scaffold']['points'])
                self.assertIn('归一化', result['instruction'])
                for point in result['scaffold']['points']:
                    self.assertTrue(0 <= point['x'] <= 1 and 0 <= point['y'] <= 1)

    def test_odd_rejects_even_and_bool(self):
        for n in (4, True):
            with self.assertRaises(MethodError): render_method('pattern-odd', {'count':n})

    def test_reproducible_but_distinct_random_seed(self):
        a = render_method('pattern-scatter', {'seed':3})
        self.assertEqual(a,render_method('pattern-scatter',{'seed':3}))
        self.assertNotEqual(a['scaffold']['points'], render_method('pattern-scatter',{'seed':4})['scaffold']['points'])

    def test_scatter_spacing_is_enforced_or_rejected(self):
        from math import hypot
        pts=render_method('pattern-scatter',{'min_gap':0.12})['scaffold']['points']
        self.assertTrue(all(hypot(a['x']-b['x'],a['y']-b['y'])>=0.12-1e-7 for i,a in enumerate(pts) for b in pts[i+1:]))
        with self.assertRaises(MethodError):render_method('pattern-scatter',{'count':64,'min_gap':0.8})

    def test_outside_frame_never_clamps_silently(self):
        with self.assertRaises(MethodError):render_method('pattern-diamond',{'center_x':0.95,'width':0.8})

    def test_conflicting_traits_and_axes_rejected(self):
        with self.assertRaises(MethodError):render_method('pattern-alternating',{'trait_a':'红','trait_b':'红'})
        with self.assertRaises(MethodError):render_method('pattern-dual-axis',{'axis_a_deg':45,'axis_b_deg':45})

    def test_grid_rows_and_checkerboard_traits(self):
        grid=render_method('pattern-grid',{'rows':3,'columns':4})['scaffold']
        self.assertEqual(len(grid['points']),12)
        self.assertEqual(len({p['y'] for p in grid['points']}),3)
        checker=render_method('pattern-checkerboard',{'rows':2,'columns':3})['scaffold']
        self.assertEqual([p['trait'] for p in checker['points']],['A','B','A','B','A','B'])

    def test_t_junction_reuses_connected_node(self):
        plan=render_method('pattern-t')['scaffold']
        self.assertEqual(len(plan['points']),4)
        self.assertEqual(plan['paths'][0][1], plan['paths'][1][0])

    def test_triangle_and_ray_direction(self):
        down=render_method('pattern-triangle',{'apex':'down'})['scaffold']['points']
        self.assertGreater(down[0]['y'],down[1]['y'])
        out=render_method('pattern-radial',{'direction':'outward'})['scaffold']
        inside=render_method('pattern-radial',{'direction':'inward'})['scaffold']
        self.assertEqual(out['paths'][0],list(reversed(inside['paths'][0])))

    def test_progressive_scale_monotonic_and_random_jitter_bounded(self):
        pts=render_method('pattern-progressive',{'start_scale':0.4,'end_scale':1.0})['scaffold']['points']
        self.assertEqual([p['scale'] for p in pts], sorted(p['scale'] for p in pts))
        with self.assertRaises(MethodError):render_method('pattern-progressive',{'start_scale':1.0,'end_scale':1.0})

    def test_bad_numeric_inputs_have_public_errors(self):
        for bad in (True, float('nan'), float('inf'), [], {}, '0.2'):
            with self.subTest(bad=bad), self.assertRaises(MethodError) as caught:
                render_method('pattern-diamond', {'width':bad})
            self.assertEqual(caught.exception.code, 'INVALID_PARAMETER_TYPE')

    def test_no_implicit_writes_and_old_records_untouched(self):
        from pathlib import Path
        for kind in KINDS:
            self.assertEqual(render_method('pattern-'+kind)['writes'], {})
        old = render_method('atl-04-75612c4f7aa2')
        self.assertNotIn('scaffold', old)
        self.assertIn('三个不共线的焦点', old['instruction'])

    def test_cli_apply_compile_and_conflicting_parameter_fail_atomically(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/'source.json'
            scene=json.loads(Path('examples/02-scene.json').read_text())
            source.write_text(json.dumps(scene,ensure_ascii=False))
            proc=subprocess.run([sys.executable,'-m','ds','method','apply',str(source),'pattern-wave','--json'],capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
            changed=json.loads(proc.stdout)
            original=source.read_bytes()
            self.assertEqual({k:v for k,v in changed['fields'].items() if k!='composition'},
                             {k:v for k,v in scene['fields'].items() if k!='composition'})
            target=Path(directory)/'result.json';target.write_text(proc.stdout)
            for mode in ('full','compact','legacy'):
                compiled=subprocess.run([sys.executable,'-m','ds','compile',str(target),'--prompt-style',mode,'--json'],capture_output=True,text=True)
                self.assertEqual(compiled.returncode,0,compiled.stdout+compiled.stderr)
                self.assertIn('波浪',compiled.stdout)
            params=Path(directory)/'params.json';params.write_text('{"count":4}')
            invalid=subprocess.run([sys.executable,'-m','ds','method','apply',str(source),'pattern-odd','--params',str(params),'--json'],capture_output=True,text=True)
            self.assertEqual(invalid.returncode,2)
            self.assertIn('PATTERN_CONSTRAINT_FAILED',invalid.stdout)
            self.assertNotIn('"prompt"',invalid.stdout)
            self.assertEqual(original,source.read_bytes())

    def test_real_cli_schema_and_render(self):
        proc=subprocess.run([sys.executable,'-m','ds','method','schema','pattern-wave','--json'],capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertIn('cycles',proc.stdout)
        proc=subprocess.run([sys.executable,'-m','ds','method','render','pattern-wave','--json'],capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertIn('scaffold',proc.stdout)

if __name__=='__main__':unittest.main()
