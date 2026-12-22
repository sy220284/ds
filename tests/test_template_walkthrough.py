"""Independent CLI journeys from authored subjects/objects to one-frame prompts."""
from copy import deepcopy
import unittest

from ds.compiler import validate_scene
from ds.scene_templates import plan_scene_template
from ds.workflow import WorkflowError

def specified(value):
    return {'status': 'specified', 'value': value}


def scene():
    """Author original identity, optics and objects instead of applying a style bundle."""
    return {'schema_version': 1, 'profile': 'portrait', 'goal': '单张环境人物画面',
            'fields': {key: specified(value) for key, value in {
                'scene': '晴天的河边植物园，游人停在玻璃温室入口', 'aspect_ratio': '4:5',
                'subjects.visitor.appearance': '成年女性，圆润鹅蛋脸，深褐色眼睛，无雀斑',
                'subjects.visitor.hair': '自然黑色长发束成低马尾',
                'subjects.visitor.clothing': '米白细针织上衣和深绿色长裙，完整不透明衣着',
                'subjects.visitor.expression': '欣喜而自然的微笑',
                'subjects.visitor.gaze': '看向画内明亮处', 'style': '清新水彩插画',
                'light': '上午日光从左上方进入', 'palette': '叶绿、奶油白和少量赭石',
                'camera.lens_mm': 50, 'camera.angle': '平视斜侧机位',
                'aesthetics': '明亮清透，主体层次分明', 'material': '哑光针织与石材',
                'texture': '细线圈和石纹，不夸大颗粒',
                'subjects.visitor.pose': '站立时重心自然，肩颈放松',
            }.items()},
            'production': {'cast': {'visitor': {'id': 'visitor-01', 'revision': 1, 'label': '植物园访客'}},
                'blocking': {'actors': {}, 'objects': {
                    'stair': {'kind': 'support', 'label': '温室石阶'},
                    'corridor': {'kind': 'support', 'label': '植物园木质长廊'},
                    'support': {'kind': 'support', 'label': '室外石台'},
                    'guide': {'kind': 'prop', 'label': '沿岸石栏'},
                    'target': {'kind': 'prop', 'label': '河对岸钟楼'},
                    'water': {'kind': 'prop', 'label': '清浅池水的水面'},
                    'container': {'kind': 'prop', 'label': '打开的木质收藏匣'},
                    'pane': {'kind': 'prop', 'label': '温室玻璃窗'},
                    'prop': {'kind': 'prop', 'label': '竹编小篮'},
                    'grip': {'kind': 'prop', 'label': '竹篮提梁', 'part_of': 'object:prop'},
                    'bearing': {'kind': 'prop', 'label': '竹篮底面', 'part_of': 'object:prop'},
                }}}}


PARAMS = {
    'spiral-stair-scale': {'stair': 'stair'},
    'remote-anchor-negative-space': {'guide': 'guide', 'target': 'target', 'guide_origin': 'ground'},
    'split-waterline-continuity': {'water': 'water'},
    'inside-container-viewpoint': {'container': 'container'},
    'off-center-corridor': {'corridor': 'corridor'},
    'open-curve-stair-close': {'stair': 'stair'},
    'palm-far-object-alignment': {'target': 'target'},
    'window-plane-separation': {'pane': 'pane', 'target': 'target'},
    'two-hand-prop-support': {'prop': 'prop', 'grip_part': 'grip', 'bearing_part': 'bearing', 'support': 'support'},
    'supported-reach-to-prop': {'target': 'target', 'support': 'support'},
}


class TemplateWalkthroughTests(unittest.TestCase):
    def test_grounded_environment_templates_reject_typed_airborne_phase(self):
        for identity in ('spiral-stair-scale', 'off-center-corridor', 'open-curve-stair-close'):
            with self.subTest(identity=identity):
                base = scene()
                base['production']['blocking']['actors']['visitor'] = {'phase': 'airborne'}
                base['fields']['subjects.visitor.pose'] = specified('双脚腾空，处于跃起瞬间')
                self.assertTrue(validate_scene(base)['ok'])
                original = deepcopy(base)
                with self.assertRaises(WorkflowError) as caught:
                    plan_scene_template(base, identity, {'actor': 'visitor', **PARAMS[identity]})
                self.assertEqual(caught.exception.code, 'template_binding')
                self.assertEqual(base, original)

    def test_grounded_templates_preserve_compatible_explicit_rest_phase(self):
        for identity in ('spiral-stair-scale', 'off-center-corridor', 'open-curve-stair-close'):
            with self.subTest(identity=identity):
                base = scene()
                base['production']['blocking']['actors']['visitor'] = {'phase': 'rest'}
                planned = plan_scene_template(base, identity, {'actor': 'visitor', **PARAMS[identity]})
                self.assertEqual(planned['scene']['production'], base['production'])
                self.assertTrue(validate_scene(planned['scene'], strict=True)['ok'])


if __name__ == '__main__':
    unittest.main()
