"""Reference-driven portrait-first environmental framing (not pixel predictions)."""
import unittest

from ds.create import create_portraits
from ds.figure_scale import full_figure


def figure(row):
    return row['scene']['fields']['layout']['value']['anchors'][0]


class EnvironmentPortraitReferenceTests(unittest.TestCase):
    def test_stair_close_high_angle_and_readable_person(self):
        rows = create_portraits('女生在旋梯上回头，环境人像', count=5)['options']
        self.assertTrue(all(figure(row)['box'][3] >= .50 for row in rows if full_figure(figure(row))))
        high = [row for row in rows if '斜俯' in row['scene']['fields']['camera.angle']['value']]
        self.assertTrue(high, '缺少参照图的邻近斜俯拍候选')
        box = figure(high[0])['box']
        self.assertTrue(.50 <= box[3] <= .65)
        self.assertTrue(.60 <= box[0] + box[2] / 2 <= .76)
        self.assertTrue(.88 <= box[1] + box[3] <= .96)
        self.assertIn('近', high[0]['scene']['fields']['camera.angle']['value'])
        self.assertIn('俯', high[0]['prompt'])
        self.assertNotIn('从远处', high[0]['prompt'])
        self.assertEqual(rows[0]['id'], high[0]['id'])
        self.assertEqual(rows[0]['ranking']['decision']['primary_read'], 'subject')
        self.assertIn('弧线', rows[0]['prompt'])
        self.assertIn('对角配重', rows[0]['prompt'])
        self.assertIn('眼睛', rows[0]['prompt'])
        self.assertIn('鞋尖', rows[0]['prompt'])
        self.assertIn('头顶落在上三分线与画面中线之间',rows[0]['prompt'])
        self.assertIn('完整人物略过半幅高度',rows[0]['prompt'])
        self.assertNotIn('花枝', rows[0]['prompt'])
        self.assertNotIn('红衣', rows[0]['prompt'])

    def test_other_structural_portraits_do_not_fill_count_with_distant_figures(self):
        for place in ('石桥上', '鸟居长廊', '美术馆', '旋梯旁'):
            with self.subTest(place=place):
                rows = create_portraits('女生在'+place+'回头', count=5)['options']
                self.assertTrue(all(figure(row)['box'][3] >= .50 for row in rows if full_figure(figure(row))))

    def test_explicit_architecture_scale_and_crop_still_available(self):
        wide = create_portraits('女生在旋梯上，环境全景', count=3)['options']
        self.assertTrue(all(figure(row)['box'][3] <= .25 for row in wide))
        exact = create_portraits('女生在旋梯上，人物占画高12%', count=3)['options']
        self.assertTrue(all(abs(figure(row)['box'][3]-.12)<1e-9 for row in exact))
        half = create_portraits('女生在旋梯上，半身近景', count=3)['options']
        self.assertTrue(all(figure(row)['role']=='人物上半身' for row in half))

    def test_explicit_camera_direction_stays(self):
        rows = create_portraits('女生在旋梯上，环境人像，俯拍', count=3)['options']
        self.assertTrue(all(row['scene']['fields']['camera.angle']['value']=='俯拍' for row in rows))
        self.assertTrue(all(figure(row)['box'][3] >= .50 for row in rows if full_figure(figure(row))))

    def test_tutorial_and_template_defaults_prioritize_near_person(self):
        from ds.onboarding import example, guide
        from ds.scene_templates import get_scene_template
        from ds.intent_search import search_templates
        defaults = get_scene_template('open-curve-stair-close')['parameters']
        self.assertEqual(defaults['actor_height']['default'], .55)
        self.assertEqual(defaults['actor_side']['default'], 'right')
        self.assertEqual(example('params')['actor_height'], .55)
        self.assertIn('近距离', example('brief')['fields']['camera.angle']['value'])
        self.assertIn('人物', example('brief')['fields']['aesthetics']['value'])
        self.assertIn('open-curve-stair-close', guide()['scale_note'])
        rows = search_templates('螺旋楼梯')
        self.assertEqual(rows[0]['id'], 'open-curve-stair-close')
        self.assertIn('spiral-stair-scale', [row['id'] for row in rows])
        self.assertEqual(get_scene_template('spiral-stair-scale')['parameters']['actor_height']['default'], .12)

    def test_corridor_template_does_not_default_to_an_overview(self):
        from ds.scene_templates import get_scene_template
        row = get_scene_template('off-center-corridor')['parameters']['actor_height']
        self.assertGreaterEqual(row['default'], .55)
        self.assertGreaterEqual(row['min'], .45)

    def test_coastal_stair_reference_combines_both_locations_and_smile(self):
        for brief in ('成年女生在海边石质旋梯上回头微笑，环境人像，1:1',
                      '成年女生，场景：海边石质旋梯上，环境人像，1:1，回头微笑'):
            with self.subTest(brief=brief):
                report=create_portraits(brief, count=3)
                self.assertEqual(report['delivery_status'], 'ready')
                row=report['options'][0]
                self.assertTrue(row['id'].endswith('/high-right'))
                self.assertIn('海边石质旋梯上',row['scene']['fields']['scene']['value'])
                self.assertEqual(row['scene']['fields']['composition']['value'],'环境人像')
                self.assertIn('远处海面',row['prompt'])
                self.assertIn('阶面为主',row['prompt'])
                self.assertNotIn('背景保留连续的水面与天空',row['prompt'])
                self.assertIn('明显斜俯拍',row['scene']['fields']['camera.angle']['value'])
                self.assertIn('对角配重',row['prompt'])

    def test_explicit_negative_camera_direction_vetoes_automatic_choices(self):
        for directive, forbidden in (('不要俯拍', ('俯拍','俯视','俯看')), ('不要仰拍', ('仰拍',))):
            with self.subTest(directive=directive):
                rows=create_portraits('女生在旋梯上，环境人像，'+directive,count=5)['options']
                self.assertTrue(rows)
                self.assertTrue(all(not any(token in row['scene']['fields']['camera.angle']['value'] for token in forbidden) for row in rows))

    def test_near_stair_effect_rejects_stale_camera(self):
        from copy import deepcopy
        from ds.compiler import compile_scene
        row=create_portraits('女生在旋梯上，环境人像')['options'][0]
        s=deepcopy(row['scene'])
        s['fields']['camera.angle']['value']='平视'
        self.assertFalse(compile_scene(s,delivery=True)['ok'])

    def test_excluded_vertical_top_view_does_not_exclude_oblique_high_portrait(self):
        row=create_portraits('女生在旋梯上，环境人像，不要顶拍')['options'][0]
        self.assertTrue(row['id'].endswith('/high-right'))
        self.assertIn('斜俯拍',row['scene']['fields']['camera.angle']['value'])
