import unittest
from copy import deepcopy

from ds.compiler import compile_scene, validate_scene
from ds.workflow import revise_scene, WorkflowError
from ds.rounds import start_round
from tests.test_compiler import make_scene, field


class ContextualReadinessTests(unittest.TestCase):
    def test_watercolor_does_not_need_photographic_camera(self):
        scene = make_scene()
        scene['fields']['style'] = field('水彩画，纸张留白与透明色层')
        scene['fields'].pop('camera.lens_mm')
        scene['fields']['camera.angle'] = field(None, 'unknown')
        before = deepcopy(scene)
        result = compile_scene(scene)
        self.assertTrue(result['ok'], result['issues'])
        self.assertNotIn('camera.lens_mm', result['coverage']['required'])
        self.assertNotIn('camera.angle', result['coverage']['required'])
        self.assertEqual(scene, before)
        self.assertNotIn('mm', result['prompt'])

    def test_context_never_discards_explicit_camera(self):
        scene = make_scene()
        scene['fields']['style'] = field({'scope':'whole_frame', 'render_medium':'illustration'})
        result = compile_scene(scene)
        self.assertTrue(result['ok'], result['issues'])
        self.assertIn('50 mm', result['prompt'])
        scene['fields']['camera.lens_mm'] = field(-5)
        self.assertFalse(compile_scene(scene)['ok'])

    def test_gallery_or_mixed_style_does_not_disable_camera(self):
        for style in ('在水彩画廊进行真实摄影', '水彩画与真实摄影混合', '摄影，背景有油画'):
            scene = make_scene()
            scene['fields']['style'] = field(style)
            scene['fields'].pop('camera.lens_mm')
            self.assertIn('camera.lens_mm', validate_scene(scene, strict=True)['coverage']['missing'])

    def test_explicit_goal_revision_and_palette_in_one_atomic_edit(self):
        scene = make_scene()
        scene['goal'] = '女孩坐在海边，暖棕和米白配色，保留她手中的旧信封'
        result = revise_scene(scene, {'goal':'女孩坐在海边，冷白与浅蓝配色，保留她手中的旧信封', 'palette':['冷白','浅蓝']})
        self.assertEqual(result['provenance']['original_goal'], scene['goal'])
        prompt = compile_scene(result)['prompt']
        self.assertNotIn('暖棕和米白', prompt)
        self.assertIn('旧信封', prompt)
        self.assertNotIn('provenance', prompt)
        self.assertEqual(scene['fields']['palette']['value'], ['暖棕', '冷灰'])

    def test_exact_superseded_fragment_updates_goal_but_preserves_source(self):
        scene = make_scene()
        scene['fields']['palette'] = field('暖棕和米白')
        scene['goal'] = '保留手中旧信封，配色为暖棕和米白。海风带动信纸。'
        result = revise_scene(scene, {'palette':'冷白与浅蓝'})
        self.assertEqual(result['goal'], '保留手中旧信封，配色为冷白与浅蓝。海风带动信纸。')
        self.assertEqual(result['provenance']['original_goal'], scene['goal'])
        self.assertTrue(compile_scene(result)['ok'])
        self.assertIn('海风', compile_scene(result)['prompt'])

    def test_partial_color_reference_warns_instead_of_guessing(self):
        scene = make_scene()
        scene['fields']['palette'] = field(['暖棕', '米白'])
        scene['goal'] = '海边人物，暖棕和米白搭配，旧信封保持完整'
        result = revise_scene(scene, {'palette':['冷白', '浅蓝']})
        report = compile_scene(result)
        self.assertFalse(report['ok'])
        issue = next(i for i in report['issues'] if i['code']=='GOAL_STALE_VALUE')
        self.assertIn('goal', issue['message'])
        self.assertEqual(result['goal'], scene['goal'])
        fixed = revise_scene(result, {'goal':'海边人物，冷白和浅蓝搭配，旧信封保持完整'})
        self.assertTrue(compile_scene(fixed)['ok'])

    def test_goal_revision_is_atomic_with_locked_field_failure(self):
        scene = make_scene()
        scene['fields']['palette']['locked'] = True
        before = deepcopy(scene)
        with self.assertRaises(WorkflowError):
            revise_scene(scene, {'goal':'新目标', 'palette':['冷白']})
        self.assertEqual(scene, before)

    def test_round_clears_old_request_provenance(self):
        scene = revise_scene(make_scene(), {'goal':'本轮新目标'})
        self.assertIn('provenance', scene)
        self.assertNotIn('provenance', start_round(scene, '独立新图'))

    def test_invalid_provenance_cannot_hide_prompt_or_change_fields(self):
        scene = make_scene()
        scene['provenance'] = {'original_goal':'old', 'unsupported':'inject'}
        result = compile_scene(scene)
        self.assertFalse(result['ok'])
        self.assertTrue(any(i['code']=='INVALID_PROVENANCE' for i in result['issues']))

    def test_core_policy_does_not_require_optional_parameters(self):
        scene = make_scene('portrait')
        scene['detail_level'] = 'core'
        scene['fields'] = {key: value for key, value in scene['fields'].items() if key in ('scene','composition','framing','aspect_ratio','style')}
        scene['fields']['subjects.a.appearance'] = field('65岁银发老人')
        scene['fields']['subjects.a.physiology'] = field(None, 'unknown')
        result = compile_scene(scene)
        self.assertTrue(result['ok'], result['issues'])
        self.assertEqual(len(result['coverage']['required']), 6)
        self.assertNotIn('skin', result['prompt'])
        scene['fields']['camera.lens_mm'] = field(35)
        self.assertIn('35 mm', compile_scene(scene)['prompt'])
        scene.pop('detail_level')
        self.assertFalse(compile_scene(scene)['ok'])

    def test_core_product_still_needs_real_product_identity(self):
        scene = make_scene('product')
        scene['detail_level'] = 'core'
        self.assertIn('product', validate_scene(scene, strict=True)['coverage']['missing'])
        scene['fields']['product'] = field('带盖陶杯')
        self.assertTrue(compile_scene(scene)['ok'])

    def test_visible_wardrobe_resolves_repeated_fields_without_inventing_values(self):
        from tests.test_compiler import add_subject
        scene = make_scene('portrait')
        add_subject(scene, 'a')
        for path in ('subjects.a.clothing','material','texture'):
            scene['fields'].pop(path)
        scene['production'] = {'look':{'subjects':{'a':{'garments':[{'id':'coat','region':'上身','cut':'宽袖开衫','material':'棉斜纹'}]}}}}
        before = deepcopy(scene)
        result = compile_scene(scene)
        self.assertTrue(result['ok'], result['issues'])
        self.assertEqual(set(result['coverage']['derived']), {'subjects.a.clothing','material','texture'})
        self.assertEqual(result['scene']['fields'], scene['fields'])
        self.assertEqual(scene, before)
        self.assertIn('棉斜纹', result['prompt'])
        self.assertEqual(result['prompt'].count('棉斜纹'), 1)

    def test_wardrobe_cannot_answer_product_material_or_invalid_authored_value(self):
        scene = make_scene('product')
        from tests.test_compiler import add_subject
        add_subject(scene, 'a')
        scene['fields']['product'] = field('陶杯')
        scene['fields'].pop('material')
        scene['production'] = {'look':{'subjects':{'a':{'garments':[{'id':'coat','region':'上身','material':'棉斜纹'}]}}}}
        self.assertIn('material', compile_scene(scene)['coverage']['missing'])
        scene['profile'] = 'portrait'
        scene['fields']['material'] = field('')
        result = compile_scene(scene)
        self.assertFalse(result['ok'])
        self.assertTrue(any(i['code']=='EMPTY_VALUE' for i in result['issues']))

    def test_real_cli_core_compile_and_explicit_goal_revision(self):
        import json
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from tests.test_method_cli import run
        scene = make_scene('scene')
        scene['detail_level']='core'
        scene['goal']='无人山谷中的溪流，暖棕和米白配色'
        scene['fields']={key:value for key,value in scene['fields'].items() if key in ('scene','composition','framing','aspect_ratio','style','palette')}
        scene['fields']['scene']=field('山谷中的一条溪流')
        scene['fields']['style']=field('水彩画')
        with TemporaryDirectory() as directory:
            changes=Path(directory)/'changes.json'
            changes.write_text(json.dumps({'goal':'无人山谷中的溪流，冷白与浅蓝配色','palette':['冷白','浅蓝']},ensure_ascii=False),encoding='utf8')
            code, revised=run('revise','-','--changes',str(changes),'--json',data=json.dumps(scene))
            self.assertEqual(code,0,revised)
            for style in ('full','compact','legacy'):
                code,compiled=run('compile','-','--prompt-style',style,'--json',data=json.dumps(revised))
                self.assertEqual(code,0,compiled)
                self.assertIn('溪流',compiled['prompt'])
                self.assertNotIn('暖棕',compiled['prompt'])
                self.assertNotIn('米白',compiled['prompt'])
                self.assertNotIn('mm',compiled['prompt'])

    def test_revision_does_not_rewrite_literal_lettering(self):
        scene=make_scene()
        scene['fields']['palette']=field('暖棕和米白')
        scene['goal']='墙上写着“暖棕和米白”，配色为暖棕和米白'
        revised=revise_scene(scene,{'palette':'冷白与浅蓝'})
        self.assertEqual(revised['goal'],'墙上写着“暖棕和米白”，配色为冷白与浅蓝')

    def test_explicit_merge_goal_clears_previous_stale_review(self):
        from ds.workflow import merge_scenes
        scene=make_scene()
        scene['fields']['palette']=field(['暖棕','米白'])
        scene['goal']='海边人像，暖棕和米白配色'
        revised=revise_scene(scene,{'palette':['冷白','浅蓝']})
        self.assertFalse(compile_scene(revised)['ok'])
        merged=merge_scenes(revised,{'goal':'海边人像，冷白与浅蓝配色','fields':{}},replace_goal=True)
        self.assertTrue(compile_scene(merged)['ok'])
        self.assertEqual(merged['provenance']['original_goal'],scene['goal'])

    def test_repeating_same_goal_does_not_clear_pending_stale_review(self):
        scene=make_scene()
        scene['fields']['palette']=field(['暖棕','米白'])
        scene['goal']='海边人像，暖棕和米白配色'
        revised=revise_scene(scene,{'palette':['冷白','浅蓝']})
        repeated=revise_scene(revised,{'goal':revised['goal']})
        self.assertFalse(compile_scene(repeated)['ok'])


class GoalSynchronizationTests(unittest.TestCase):
    def test_atomic_replacements_across_revise_merge_and_variants(self):
        from ds.workflow import merge_scenes, variants
        scene = make_scene()
        scene['goal'] = '材质为玻璃，纹理为磨砂。标牌写着“玻璃”。'
        scene['fields'].update(material=field('玻璃','variable'), texture=field('磨砂','variable'))
        changes = {'material': '磨砂金属', 'texture': '拉丝'}
        for edit in (changes, dict(reversed(list(changes.items())))):
            overlay = {'fields': {key: field(value) for key, value in edit.items()}}
            options = {key: [value] for key, value in edit.items()}
            for result in (revise_scene(scene, edit), merge_scenes(scene, overlay),
                           variants(scene, options, 1, 3, validator=validate_scene)[0]):
                self.assertEqual(result['goal'], '材质为磨砂金属，纹理为拉丝。标牌写着“玻璃”。')
                self.assertEqual(result['provenance']['original_goal'], scene['goal'])

    def test_overlapping_replacements_require_an_explicit_goal(self):
        scene = make_scene()
        scene['goal'] = '磨砂玻璃'
        scene['fields'].update(material=field('磨砂玻璃'), texture=field('磨砂'))
        changes = {'material': '铝板', 'texture': '拉丝'}
        revised = revise_scene(scene, changes)
        self.assertEqual(revised['goal'], scene['goal'])
        self.assertEqual(revised, revise_scene(scene, dict(reversed(list(changes.items())))))
        self.assertIn('GOAL_STALE_VALUE', {i['code'] for i in validate_scene(revised)['issues']})
        self.assertTrue(validate_scene(revise_scene(scene, {**changes, 'goal': '拉丝铝板'}))['ok'])

    def test_variant_syncs_palette_before_validation_and_refills_stale_choices(self):
        from ds.workflow import variants
        scene = make_scene()
        scene['goal'] = '暖棕和米白配色'
        scene['fields']['palette'] = field('暖棕和米白', 'variable')
        candidate, = variants(scene, {'palette': ['冷白和浅蓝']}, 1, 1, validator=validate_scene)
        self.assertEqual(candidate['goal'], '冷白和浅蓝配色')
        self.assertNotIn('暖棕和米白', compile_scene(candidate)['prompt'])
        scene['fields']['palette'] = field(['暖棕','米白'], 'variable')
        options = {'palette': [['黑色','蓝色'], ['暖棕','米白','浅灰']]}
        candidate, = variants(scene, options, 1, 1, validator=validate_scene)
        self.assertEqual(candidate['fields']['palette']['value'], options['palette'][1])
