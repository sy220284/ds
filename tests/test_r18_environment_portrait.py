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
        self.assertIn('中距', high[0]['scene']['fields']['camera.angle']['value'])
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

    def test_reference_rails_have_joint_layout_and_sun_receiver_relationship(self):
        from ds.layout_geometry import guides
        from ds.visual_director import build_visual_director
        brief='成年女生，场景：海边石质旋梯上，内外两道弧形镂空石栏杆；环境人像；1:1；光线：明亮斜射阳光；视线：抬眼看向镜头'
        row=create_portraits(brief)['options'][0]
        scene=row['scene']; f=scene['fields']; layout=f['layout']['value']
        self.assertTrue(row['id'].endswith('/high-right'))
        self.assertIn('中距',f['camera.angle']['value'])
        self.assertEqual(f['camera.orientation']['value']['pitch_deg'],-55)
        self.assertIn('较陡的斜俯视角',row['prompt'])
        self.assertIn('镜头明显高于人物头顶',row['prompt'])
        self.assertIn('朝人物脚下的阶面',row['prompt'])
        self.assertIn('踏面明显宽于踢面',row['prompt'])
        self.assertIn('鞋面可见',row['prompt'])
        self.assertIn('沿内侧扶手上方',row['prompt'])
        self.assertNotIn('沿内侧扶手上方',create_portraits('女生在旋梯上，环境人像')['options'][0]['prompt'])
        box=figure(row)['box']
        self.assertGreaterEqual(box[0]+box[2]/2,.70)
        pair=guides(layout['controls'],f)[0]
        self.assertEqual(pair['kind'],'open_curve_pair')
        self.assertEqual(len(pair['paths']),2)
        self.assertTrue(all(not (box[0] <= x <= box[0]+box[2] and box[1] <= y <= box[1]+box[3]) for path in pair['paths'] for x,y in path))
        self.assertIn('内侧扶手',row['prompt'])
        self.assertIn('外侧扶手',row['prompt'])
        rel=next(r for r in build_visual_director(scene)['relations'] if r['id']=='environment.curve-stair-sunlight')
        self.assertEqual(rel['status'],'ready')
        self.assertIn('脸部受光面',rel['cue'])
        self.assertIn('条状投影',rel['cue'])
        self.assertIn('石阶',rel['cue'])
        self.assertEqual(f['light']['value'],'明亮斜射阳光')

    def test_no_rail_or_hard_sun_invention_and_explicit_camera_respected(self):
        from ds.visual_director import build_visual_director
        for text in ('女生在旋梯上，环境人像','女生在旋梯上，环境人像，阴天',
                     '女生，场景：海边石质旋梯上，内外两道弧形石扶手；环境人像；光线：阴天柔光',
                     '女生，场景：海边石质旋梯上，内外两道弧形石扶手；环境人像；光线：明亮斜射阳光；不要阴影'):
            with self.subTest(text=text):
                row=create_portraits(text)['options'][0]
                self.assertNotIn('environment.curve-stair-sunlight',{r['id'] for r in build_visual_director(row['scene'])['relations']})
                if '扶手' not in text:
                    self.assertNotIn('geometry',row['scene']['fields']['layout']['value'].get('controls',{}))
        row=create_portraits('女生在旋梯上，环境人像，平视')['options'][0]
        self.assertEqual(row['scene']['fields']['camera.angle']['value'],'平视')
        self.assertNotIn('camera.orientation',row['scene']['fields'])

    def test_pair_guide_stale_carrier_and_inconsistent_pitch_are_blocked(self):
        from copy import deepcopy
        from ds.compiler import compile_scene
        brief='成年女生，场景：海边石质旋梯上，内外两道弧形石扶手；环境人像；1:1；光线：明亮斜射阳光'
        scene=create_portraits(brief)['options'][0]['scene']
        for path,value in (('scene','海边石质旋梯上，无扶手'),('camera.orientation',{'pitch_deg':15})):
            with self.subTest(path=path):
                changed=deepcopy(scene); changed['fields'][path]['value']=value
                result=compile_scene(changed,delivery=True)
                self.assertFalse(result['ok'])

    def test_rail_viewpoint_requires_current_carrier_even_after_layout_replaced(self):
        from ds.compiler import compile_scene
        brief='女生，场景：海边石质旋梯上，内外两道弧形石扶手；环境人像；1:1'
        scene=create_portraits(brief)['options'][0]['scene']
        fields=scene['fields']
        fields['layout']['source']='user'
        fields['layout']['value'].pop('controls',None)
        fields['scene']['value']='海边石质旋梯上，无扶手'
        result=compile_scene(scene,delivery=True)
        self.assertIn('SHOT_CURVE_CAMERA_CARRIER_CHANGED',{i['code'] for i in result['issues']})

    def test_environment_exclusion_and_named_contexts_are_coherent(self):
        from ds.workflow import WorkflowError
        for place in ('花园','湖岸','竹林','草甸','玻璃大厅'):
            report=create_portraits('女生在'+place+'回头，环境人像')
            self.assertIn(place,report['options'][0]['scene']['fields']['scene']['value'])
        row=create_portraits('女生在海边，环境人像，不要天空')['options'][0]
        self.assertNotIn('天空',row['scene']['fields'].get('depth',{}).get('value',''))
        self.assertNotIn('天空',row['scene']['fields'].get('light',{}).get('value',''))
        with self.assertRaises(WorkflowError):
            create_portraits('女生在旋梯上，全身，不要楼梯')

    def test_opaque_or_unspecified_rails_do_not_create_perforated_shadows(self):
        from ds.visual_director import build_visual_director
        for rail in ('内外两道弧形石扶手','内外两道弧形实心石栏杆'):
            with self.subTest(rail=rail):
                row=create_portraits('女生，场景：海边石质旋梯上，'+rail+'；环境人像；光线：明亮斜射阳光')['options'][0]
                plans=build_visual_director(row['scene'])['relations']
                self.assertFalse(any('条状投影' in (p.get('cue') or '') for p in plans))

    def test_explicit_camera_method_does_not_keep_conflicting_default_pitch(self):
        from ds.method_application import apply_method
        from ds.methods import render_method
        from ds.compiler import compile_scene
        from ds.core.domain_errors import OperationError
        from copy import deepcopy
        s=create_portraits('女生在旋梯上，环境人像')['options'][0]['scene']
        high=render_method('atl-03-2797b6b61a18',{'down_tilt_deg':25,'plane_anchor':'人物脚下台阶','view_side':'斜前上方'})
        actual=apply_method(s,high,subject=None,append=False)
        self.assertTrue(compile_scene(actual,delivery=True)['ok'])
        self.assertNotIn('camera.orientation',actual['fields'])
        s=deepcopy(s);s['fields']['camera.orientation']['source']='user';s['fields']['camera.orientation']['locked']=True
        with self.assertRaises((OperationError,ValueError)):
            apply_method(s,high,subject=None,append=False)

    def test_declared_sun_side_controls_cast_direction(self):
        from ds.visual_director import build_visual_director
        for source,shadow in (('左上方','右下'),('右上方','左下')):
            row=create_portraits('女生，场景：海边石质旋梯上，内外两道弧形镂空石栏杆；环境人像；光线：'+source+'明亮斜射阳光')['options'][0]
            cue=next(r['cue'] for r in build_visual_director(row['scene'])['relations'] if r['id']=='environment.curve-stair-sunlight')
            self.assertIn(source,cue)
            self.assertIn('画面'+shadow,cue)

    def test_same_frame_conflicting_methods_cannot_append(self):
        from ds.method_application import compose_methods
        from ds.methods import render_method
        from ds.core.domain_errors import OperationError
        base=create_portraits('女生在公园，环境人像')['options'][0]['scene']
        for a,b in (('atl-05-64180b8145da','atl-05-e7e9ee49d08d'),
                    ('atl-02-3daa593fc128','atl-02-30a5ac89867c'),
                    ('atl-03-2797b6b61a18','atl-03-e12a8d997102')):
            with self.subTest(a=a,b=b), self.assertRaises((OperationError,ValueError)):
                compose_methods(base,{'selections':[{'id':a},{'id':b,'append':True}]},render_method)
        scene=compose_methods(base,{'selections':[{'id':'atl-05-64180b8145da'},{'id':'atl-05-e732d82bc90e','append':True}]},render_method)
        self.assertIn('黑旗',scene['fields']['light']['value'])

    def test_selected_shot_method_requires_matching_existing_geometry(self):
        from ds.method_application import apply_method
        from ds.methods import render_method
        from ds.core.domain_errors import OperationError
        scene=create_portraits('女生在公园，环境人像')['options'][0]['scene']
        for mid in ('atl-02-30a5ac89867c','atl-02-6c8fdaea6bfd'):
            with self.subTest(mid=mid), self.assertRaises((OperationError,ValueError)):
                apply_method(scene,render_method(mid),subject=None,append=False)

    def test_inherently_conflicting_recommendation_is_disabled_not_pending_binding(self):
        from ds.adaptive_recommendations import recommend_scheme
        scene=create_portraits('女生在公园，环境人像')['options'][0]['scene']
        s={'selections':[{'id':'atl-03-2797b6b61a18'},{'id':'atl-03-e12a8d997102','append':True}]}
        report=recommend_scheme(scene,s)
        self.assertEqual(report['status'],'disabled')
        self.assertIn('METHOD_SINGLE_FRAME_PRIMARY_CONFLICT',{r['code'] for r in report['reasons']})
        self.assertIsNone(report['recommended'])

    def test_planned_camera_pitch_has_observable_acceptance_without_exact_pixel_claim(self):
        from ds.frame_review import frame_review_plan
        scene=create_portraits('女生在旋梯上，环境人像')['options'][0]['scene']
        plan=frame_review_plan(scene)
        self.assertNotIn('fields.camera.orientation',plan['coverage']['uncovered_authored_paths'])
        row=next(r for r in plan['requirements'] if r['source']=='fields.camera.orientation')
        self.assertIn('不验证精确角度',row['label'])
        self.assertTrue(row['evidence_required'])
        self.assertFalse(plan['pixel_analysis'])
