"""Unified projection: semantic image language, literal authored facts and exact audit trace.

Historical rendering remains an internal replay contract, covered separately.
"""
import json
import re
from pathlib import Path
import unittest

from test_cli import run_cli
from test_light_prompt_ownership import scene as lighting_scene

ROOT = Path(__file__).resolve().parents[1]


def fixture(name):
    return json.loads((ROOT / 'examples' / name).read_text(encoding='utf-8'))


def f(value, **metadata):
    return {'status': 'specified', 'value': value, **metadata}


def compile_cli(scene, style='unified', *, receipt=False):
    args = ['compile', '-', '--delivery', '--prompt-style', style, '--json']
    if receipt:
        args.append('--handoff')
    p = run_cli(*args, data=json.dumps(scene, ensure_ascii=False))
    if p.returncode != 0:
        raise AssertionError(p.stderr + p.stdout)
    return json.loads(p.stdout)


class CompactV3Tests(unittest.TestCase):
    def test_ordinary_examples_unified_without_deleting_author_visual_values(self):
        for name in ('01-portrait.json', '02-scene.json', '03-product.json'):
            with self.subTest(name=name):
                scene = fixture(name)
                full = compile_cli(scene, 'full')
                compact = compile_cli(scene)
                self.assertEqual(compact['prompt_projection']['version'], 10)
                self.assertEqual(compact['prompt_style'], 'unified')
                self.assertEqual(compact['prompt'], full['prompt'])
                self.assertEqual(compact['prompt_projection'], full['prompt_projection'])
                for path, row in scene['fields'].items():
                    if isinstance(row['value'], str):
                        if path == "aesthetics" and "人物关系优先于背景装饰" in row["value"]:
                            self.assertIn("人物与其交互物件清晰可辨", compact["prompt"])
                            self.assertTrue(any(omission["path"] == "fields.aesthetics.value" and omission["reason"] == "visible_design_projection" for omission in compact["prompt_projection"]["omitted"]))
                        else:
                            self.assertEqual(compact['prompt'].count(row['value']), 1, path)
                self.assertEqual(compact['scene'], full['scene'])
                self.assertEqual(compact['sections'], full['sections'])
                self.assertEqual(compact['prompt_blocks'], full['prompt_blocks'])
                self.assertNotIn('保持不变：', compact['prompt'])
                # Previous compact-v3 output must still be exact and concise
                # when replaying a historical receipt; new rendering is not
                # artificially bounded to that obsolete mode's length.
                from ds.compiler import compile_scene
                from ds.render.render_service import prepare_render_prompt
                compiled = compile_scene(scene, delivery=True)
                old_full = prepare_render_prompt(compiled, 'full', None, historical=True)
                old_compact = prepare_render_prompt(compiled, 'compact', None, historical=True)
                self.assertEqual(old_compact['prompt_projection']['version'], 3)
                self.assertLess(len(old_compact['prompt']), len(old_full['prompt']))

    def test_control_geometry_coordinates_and_weights_are_trace_not_prompt(self):
        scene = fixture('02-scene.json')
        literal = '招牌印着“归一化区域 [0.05,0.03,0.7,0.8]；权重 [1, 4, 1, 2]；0 EV”'
        scene['fields']['scene']['value'] += '；' + literal
        cross = {'id': 'cross', 'kind': 'asymmetric_cross', 'box': [.05, .03, .7, .8],
                 'at': [.35, .6], 'weights': [1, 4, 1, 2]}
        lines = {'id': 'lines', 'kind': 'parallel_lines', 'box': [.1, .1, .8, .8],
                 'count': 3, 'angle_deg': 35, 'spacing': .12}
        scene['fields']['layout'] = f({'anchors': [
            {'id': 'plant', 'label': '叶片', 'role': '前景', 'box': [.1, .2, .15, .2]},
            {'id': 'frame', 'label': '窗框', 'role': '背景', 'box': [.72, .3, .15, .2]},
        ], 'controls': {'geometry': [cross, lines], 'outline_clearance': [{'a': 'plant', 'b': 'frame', 'min_gap': .1}]}})
        full = compile_cli(scene, 'full')
        compact = compile_cli(scene, receipt=True)
        prompt = compact['prompt']
        self.assertIn(literal, prompt)
        self.assertEqual(prompt.count('归一化区域 [0.05,0.03,0.7,0.8]'), 1)
        self.assertEqual(prompt.count('[1, 4, 1, 2]'), 1)
        self.assertNotIn('归一化距离', prompt)
        self.assertIn('非对称交叉构图', prompt)
        self.assertIn('右臂', prompt)
        self.assertIn('3 条', prompt)
        self.assertIn('平行', prompt)
        self.assertIn('叶片与窗框', prompt)
        self.assertIn('不相切', prompt)
        self.assertEqual(prompt, full['prompt'])
        omissions = {row['path']: row['value'] for row in compact['prompt_projection']['omitted']}
        self.assertEqual(omissions['fields.layout.value.controls.geometry.0.box'], cross['box'])
        self.assertEqual(omissions['fields.layout.value.controls.geometry.0.at'], cross['at'])
        self.assertEqual(omissions['fields.layout.value.controls.geometry.0.weights'], cross['weights'])
        self.assertEqual(omissions['fields.layout.value.controls.outline_clearance.0.min_gap'], .1)

    def test_light_relative_ev_is_visible_comparison_and_exact_trace_even_when_locked(self):
        scene = lighting_scene()
        scene['fields']['light']['locked'] = True
        scene['fields']['light']['value']['description'] = '招牌文字“相对亮度 -2 EV”按原样出现'
        full = compile_cli(scene, 'full')
        compact = compile_cli(scene, receipt=True)
        text = compact['prompt']
        self.assertIn('招牌文字“相对亮度 -2 EV”按原样出现', text)
        self.assertEqual(text.count(' EV'), 1)
        self.assertNotIn('档位参照：', text)
        self.assertNotIn('灯位参数：', text)
        self.assertIn('主光 左后狭缝灯', text)
        self.assertIn('主光 右前窗口', text)
        self.assertIn('较弱', text)
        self.assertNotIn('25%', text)
        self.assertIn('光照强度比主光 左后狭缝灯明显较弱', text)
        self.assertIn('2800 K', text)
        self.assertIn('9000 K', text)
        self.assertIn('环境光参考色温 6000 K', text)
        self.assertIn('保持光线', text)
        self.assertEqual(text, full['prompt'])
        omissions = {row['path']: row['value'] for row in compact['prompt_projection']['omitted']}
        self.assertEqual(omissions['fields.light.value.lights.1.relative_ev'], -2)
        self.assertEqual(omissions['fields.light.value.lights.0.size_m'], 1.2)
        self.assertEqual(omissions['fields.light.value.lights.1.distance_m'], 2.8)
        self.assertEqual(compact['author_constraints']['locked_fields']['light'], scene['fields']['light'])

    def test_unnamed_lights_remain_consistent_across_bound_effects_without_angle_names(self):
        scene = lighting_scene()
        del scene['fields']['light']['value']['lights'][0]['label']
        compact = compile_cli(scene)
        prompt = compact['prompt']
        self.assertNotIn('方位 -135°', prompt)
        self.assertNotIn('灯组第', prompt)
        # Same readable source on its rig line, bound volumetric shaft, and lit zone.
        name = re.search(r'光源 ([^；\n]+?)（侧逆光）', prompt).group(1)
        self.assertIn(name + '：照向全场', prompt)
        self.assertIn('关联光源：' + name, prompt)
        omissions = {row['path']: row['value'] for row in compact['prompt_projection']['omitted']}
        self.assertEqual(omissions['fields.light.value.lights.0.azimuth_deg'], -135)
        self.assertEqual(omissions['fields.light.value.lights.0.elevation_deg'], 25)

    def test_lock_visible_intent_inline_and_author_continuity_literal_retained(self):
        scene = fixture('01-portrait.json')
        literal = '铭牌上的“保持不变：a 的外貌”一字不改。'
        scene['fields']['continuity'] = f({'description': literal,
            'locked_fields': ['subjects.a.appearance', 'subjects.b.clothing'],
            'varied_fields': ['composition']})
        full = compile_cli(scene, 'full')
        compact = compile_cli(scene, receipt=True)
        prompt = compact['prompt']
        self.assertIn(literal, prompt)
        self.assertEqual(prompt.count('保持不变：'), 1)
        self.assertIn('保持外貌：' + scene['fields']['subjects.a.appearance']['value'], prompt)
        self.assertIn('保持服装：' + scene['fields']['subjects.b.clothing']['value'], prompt)
        self.assertEqual(prompt, full['prompt'])
        omissions = {row['path']: row['value'] for row in compact['prompt_projection']['omitted']}
        self.assertEqual(omissions['fields.continuity.value.locked_fields'], ['subjects.a.appearance', 'subjects.b.clothing'])
        self.assertEqual(omissions['fields.continuity.value.varied_fields'], ['composition'])
        self.assertTrue(omissions['fields.subjects.a.appearance.locked'])

    def test_single_actor_caption_and_light_target_do_not_dump_internal_id(self):
        scene = fixture('00-portrait-single.json')
        literal = '纸上原文“人物 a：主体 a”'
        scene['fields']['scene']['value'] += '；' + literal
        scene['fields']['light'] = f({'lights': [{'id': 'key', 'role': 'key', 'target': {'kind':'subject','id':'a'},
            'azimuth_deg': -35, 'elevation_deg': 20, 'quality': 'soft'}]})
        compact = compile_cli(scene)
        full = compile_cli(scene, 'full')
        self.assertIn(literal, compact['prompt'])
        self.assertEqual(compact['prompt'].count('人物 a：'), 1)
        self.assertEqual(compact['prompt'].count('主体 a'), 1)
        self.assertIn('人物：外貌：', compact['prompt'])
        self.assertIn('照向人物', compact['prompt'])
        self.assertNotIn('照向主体 a', full['prompt'])
        self.assertEqual(compact['prompt'], full['prompt'])
        self.assertTrue(any(row['path'] == 'fields.light.value.lights.0.azimuth_deg' for row in compact['prompt_projection']['omitted']))

    def test_hidden_lock_is_trace_only_and_offscreen_light_target_not_reintroduced(self):
        scene = fixture('00-portrait-single.json')
        scene['goal'] = '窗边空镜'
        scene['fields']['composition'] = f('窗框与空桌形成平衡')
        scene['fields']['subjects.a.hair'] = f('独有的深棕发束', locked=True)
        scene['fields']['continuity'] = f({'locked_fields':['subjects.a.hair']})
        scene['fields']['framing'] = f({'shot':'窗边空镜','subject_visibility':{'a':{'mode':'offscreen'}}})
        scene['fields']['light'] = f({'lights': [{'id':'key','role':'key','target':{'kind':'subject','id':'a'},
            'azimuth_deg':-35,'elevation_deg':20,'quality':'soft'}]}, locked=True)
        result = compile_cli(scene, receipt=True)
        self.assertNotIn('独有的深棕发束', result['prompt'])
        self.assertIn('保持光线', result['prompt'])
        self.assertIn('照向画外人物', result['prompt'])
        omissions = {row['path']: row['value'] for row in result['prompt_projection']['omitted']}
        self.assertTrue(omissions['fields.subjects.a.hair.locked'])
        self.assertEqual(omissions['fields.continuity.value.locked_fields'], ['subjects.a.hair'])
        self.assertEqual(result['author_constraints']['locked_fields']['subjects.a.hair'], scene['fields']['subjects.a.hair'])

    def test_camera_visible_settings_keep_numbers_but_model_calculation_tolerance_is_trace(self):
        scene = fixture('03-product.json')
        scene['fields']['camera.circle_of_confusion_mm'] = f(.03)
        scene['fields']['camera.aperture'] = f(5.6)
        scene['fields']['scene']['value'] += '；纸上印着“弥散圈 0.03 mm、85 mm”'
        result = compile_cli(scene, receipt=True)
        self.assertIn('纸上印着“弥散圈 0.03 mm、85 mm”', result['prompt'])
        self.assertEqual(result['prompt'].count('0.03 mm'), 1)
        self.assertIn('85 mm', result['prompt'])
        self.assertIn('f/5.6', result['prompt'])
        self.assertNotIn('弥散圈标准0.03毫米', result['prompt'])
        self.assertIn('镜头实际焦距85毫米', result['prompt'])
        self.assertTrue(any(row['path'] == 'fields.camera.circle_of_confusion_mm.value' and row['value'] == .03
                            and row['precision'] == 'exact_internal'
                            for row in result['prompt_projection']['semantic_trace']))


if __name__ == '__main__':
    unittest.main()
