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
