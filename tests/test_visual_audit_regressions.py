"""True CLI regressions found while mapping the image audit to SceneSpec."""
import json
from pathlib import Path
import tempfile
import unittest

from test_singleframe_recipes import NAMES, PREFIX, cli, fixture


def entry(value):
    return {'status': 'specified', 'value': value}


def single_window():
    return {
        'schema_version': 1,
        'goal': '一位虚构成年人在窗边停下阅读，画面只有这一人',
        'profile': 'portrait',
        'fields': {key: entry(value) for key, value in {
            'scene': '木桌靠窗，书本摊开，窗外是安静的树影',
            'composition': '人物偏右，窗框和书形成斜线',
            'framing': {'description': '保留桌边的半身人像', 'visible': ['book']},
            'aspect_ratio': '4:5',
            'palette': '木色、低饱和蓝灰',
            'style': '自然纪实摄影',
            'aesthetics': '安静，有明确视觉重心',
            'light': '左前方的窗光',
            'material': '木桌、棉布、纸张',
            'texture': '可辨的木纹和纸页边缘',
            'camera.lens_mm': 50,
            'camera.angle': '侧前方平视',
            'subjects.a.appearance': '一位虚构成年人，眉形自然',
            'subjects.a.hair': '松束深棕发',
            'subjects.a.clothing': '蓝灰色棉布衬衣',
            'subjects.a.pose': '一手轻压书页',
            'subjects.a.expression': '放松的嘴角',
            'subjects.a.gaze': {'target': '书页'},
        }.items()},
    }


class VisualAuditRegressionTests(unittest.TestCase):
    def test_generic_recipes_do_not_bind_an_unselected_station_or_second_actor(self):
        base = single_window()
        for slug, (_, path) in NAMES.items():
            with self.subTest(slug=slug):
                authored = cli('method', 'apply', '-', PREFIX + slug, '--json', data=base)
                projected = json.dumps(authored['fields'][path]['value'], ensure_ascii=False)
                for unselected in ('站台', '候车', '铁轨', '伞', '棚', '两人', '两位成人', '两个人'):
                    self.assertNotIn(unselected, projected)
                self.assertEqual(authored['fields']['scene'], base['fields']['scene'])
                self.assertFalse(any(k.startswith('subjects.b.') for k in authored['fields']))

    def test_circular_horizon_preserves_explicit_duo_and_in_frame_elements(self):
        base = fixture()
        base['fields']['framing'] = entry({'description': '双人近景', 'visible': ['umbrella-handle']})
        with tempfile.TemporaryDirectory() as tmp:
            params = Path(tmp) / 'params.json'
            params.write_text(json.dumps({
                'circle': '候车亭的圆形窗洞', 'inside': '两位成人的脸与肩部',
                'horizon': '远处站台水平栏杆',
            }, ensure_ascii=False), encoding='utf-8')
            updated = cli('method', 'apply', '-', PREFIX + 'circular-horizon', '--params', str(params),
                          '--json', data=base)
        value = updated['fields']['framing']['value']
        self.assertEqual(value['visible'], ['umbrella-handle'])
        for term in ('候车亭的圆形窗洞', '两位成人的脸与肩部', '远处站台水平栏杆'):
            self.assertIn(term, value['description'])
        self.assertEqual(updated['fields']['subjects.b.appearance'], base['fields']['subjects.b.appearance'])

    def test_text_warm_recipe_cannot_discard_bound_structured_palette(self):
        scene = single_window()
        scene['fields']['light'] = entry({'lights': [{'id': 'lamp', 'label': '桌角暖灯', 'role': 'practical', 'target': {'kind': 'scene'}}]})
        scene['fields']['palette'] = entry({'controls': {'colors': [
            {'kind': 'light', 'region': '手背', 'color': '浅暖橙', 'source_light': 'lamp'},
            {'kind': 'object', 'region': '衬衣', 'color': '蓝灰'},
        ]}})
        error = cli('method', 'apply', '-', PREFIX + 'warm-island', '--json', data=scene, expected=2)
        self.assertEqual(error['error']['code'], 'method_structured_palette')
        self.assertEqual(error['error']['path'], 'palette')
        self.assertNotIn('fields', error)
        self.assertTrue(cli('compile', '-', '--json', data=scene)['ok'])

    def test_text_bokeh_recipe_cannot_discard_structured_light_controls(self):
        scene = single_window()
        scene['fields']['light'] = entry({'controls': {'shadows': [
            {'caster': '窗棂', 'receiver': '木桌', 'direction': '斜向桌脚'},
        ]}})
        error = cli('method', 'apply', '-', PREFIX + 'warm-bokeh-dark-cloth', '--json', data=scene, expected=2)
        self.assertEqual(error['error']['code'], 'method_structured_light')
        self.assertEqual(error['error']['path'], 'light')
        self.assertNotIn('fields', error)

    def test_declared_object_gaze_projects_authored_label_in_both_views(self):
        scene = single_window()
        scene['production'] = {'blocking': {'objects': {
            'lantern': {'kind': 'prop', 'label': '窗边的铜灯'},
        }, 'actors': {}}}
        for target_source in ('local', 'interaction'):
            with self.subTest(target_source=target_source):
                candidate = {**scene, 'fields': dict(scene['fields'])}
                if target_source == 'local':
                    candidate['fields']['subjects.a.gaze'] = entry({'target': 'object:lantern'})
                else:
                    candidate['fields']['subjects.a.gaze'] = entry('目光稍向下')
                    candidate['fields']['interaction'] = entry({'gaze_targets': {'a': 'object:lantern'}})
                for style in ('full', 'compact'):
                    compiled = cli('compile', '-', '--prompt-style', style, '--json', data=candidate)
                    self.assertTrue(compiled['ok'])
                    self.assertIn('看向窗边的铜灯', compiled['prompt'])
                    self.assertNotIn('object:lantern', compiled['prompt'])

    def test_object_gaze_can_use_an_existing_directly_bound_layout_anchor(self):
        scene = single_window()
        scene['fields']['subjects.a.gaze'] = entry({'target': 'object:kite'})
        scene['fields']['layout'] = entry({
            'anchors': [{'id': 'kite-near', 'label': '浅白风筝', 'role': '注视目标',
                         'box': [.17, .10, .10, .13]}],
            'controls': {'bindings': {'kite-near': 'object:kite'}},
        })
        for style in ('full', 'compact'):
            result = cli('compile', '-', '--prompt-style', style, '--json', data=scene)
            self.assertIn('看向浅白风筝', result['prompt'])
            self.assertNotIn('object:kite', result['prompt'])
        scene['production'] = {'blocking': {'objects': {
            'kite': {'kind': 'prop', 'label': '旧纸风筝'},
        }, 'actors': {}}}
        result = cli('compile', '-', '--json', data=scene)
        self.assertIn('看向旧纸风筝', result['prompt'])

    def test_reflection_only_binding_does_not_claim_its_label_names_the_object(self):
        scene = single_window()
        scene['fields']['subjects.a.gaze'] = entry({'target': 'object:kite'})
        scene['fields']['layout'] = entry({
            'anchors': [{'id': 'kite-mirror', 'label': '玻璃里的风筝倒影', 'role': '反射区',
                         'box': [.17, .10, .10, .13]}],
            'controls': {'bindings': {'kite-mirror': 'reflection:object:kite'}},
        })
        result = cli('compile', '-', '--json', data=scene)
        self.assertIn('看向所绑定物件', result['prompt'])
        self.assertNotIn('看向玻璃里的风筝倒影', result['prompt'])

    def test_gaze_method_keeps_object_id_but_uses_display_name_in_new_prose(self):
        scene = single_window()
        scene['fields']['subjects.a.gaze'] = entry({'target': 'object:lantern'})
        scene['production'] = {'blocking': {'objects': {
            'lantern': {'kind': 'prop', 'label': '窗边的铜灯'},
        }, 'actors': {}}}
        updated = cli('method', 'apply', '-', 'atl-22-06af02aa0b17', '--subject', 'a', '--json', data=scene)
        gaze = updated['fields']['subjects.a.gaze']['value']
        self.assertEqual(gaze['target'], 'object:lantern')
        self.assertIn('窗边的铜灯', gaze['description'])
        self.assertNotIn('object:lantern', gaze['description'])

    def test_missing_object_gaze_is_rejected_without_inventing_a_label(self):
        scene = single_window()
        scene['fields']['subjects.a.gaze'] = entry({'target': 'object:lantern'})
        error = cli('compile', '-', '--prompt-style', 'compact', '--json', data=scene, expected=2)
        self.assertFalse(error['ok'])
        self.assertIn(('UNDECLARED_OBJECT', 'subjects.a.gaze'), [(i['code'], i['path']) for i in error['issues']])
        self.assertFalse(error.get('prompt'))
