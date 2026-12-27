"""Compact quick plans remove exact repetitions, never unrepresented intent."""
import copy
import unittest

from ds.compiler import compile_scene
from ds.compact_prompt import compact_prompt, layered_prompt
from ds.intent_planner import plan_intent

ELDER = ('一位65岁的银发老人坐在海边木凳上修补渔网，微笑看着手中的网眼。'
         '清晨柔和侧光，写实纪实摄影，横幅16:9，全身，35mm平视。'
         '蓝灰海水和暖棕木凳，前景少量渔网，人物位于右三分线，左侧留白')
PRODUCT = '一只白瓷杯在木桌上，柔和侧光，商业静物摄影，横幅3:2，中心构图，近景'
LANDSCAPE = '无人山谷里的一条溪流，水彩画，横幅16:9，远景，清晨柔和光线，青绿与浅蓝，S形构图'


class CompactLiteralGoalTests(unittest.TestCase):
    def compile(self, text):
        planned = plan_intent(text)
        self.assertFalse(planned['conflicts'], planned['conflicts'])
        scene = planned['candidates'][0]['scene']
        result = compile_scene(scene)
        self.assertTrue(result['ok'], result['issues'])
        snapshot = copy.deepcopy(result)
        output = compact_prompt(result)
        self.assertEqual(result, snapshot)
        self.assertEqual(output['scene']['goal'], text)
        self.assertEqual(output['sections'], result['sections'])
        return output, result

    def test_elder_full_brief_not_repeated_at_top(self):
        out, full = self.compile(ELDER)
        self.assertNotIn('视觉焦点：', out['prompt'])
        for fragment in ('清晨柔和侧光', '写实纪实摄影', '蓝灰海水和暖棕木凳', '前景少量渔网', '右三分线', '左侧留白'):
            self.assertEqual(out['prompt'].count(fragment), 1, out['prompt'])
        for fragment in ('65岁', '银发', '修补渔网', '看着手中的网眼', '微笑', '16:9', '35.0 mm'):
            self.assertIn(fragment, out['prompt'])
        self.assertTrue(any(x['reason']=='exact_literal_already_rendered' for x in out['prompt_projection']['omitted']))
        self.assertNotIn(ELDER, layered_prompt(full)['prompt'])
        self.assertEqual(layered_prompt(full)['scene']['goal'], ELDER)

    def test_product_scene_and_product_are_not_duplicated(self):
        out, _ = self.compile(PRODUCT)
        self.assertNotIn('视觉焦点：', out['prompt'])
        self.assertEqual(out['prompt'].count('一只白瓷杯在木桌上'), 1)
        self.assertIn('物品：一只白瓷杯在木桌上', out['prompt'])
        self.assertNotIn('人物', out['prompt'])

    def test_nonphoto_scene_has_canvas_parameters_and_no_repeated_brief(self):
        out, _ = self.compile(LANDSCAPE)
        self.assertNotIn('视觉焦点：', out['prompt'])
        self.assertNotIn('拍摄参数', out['prompt'])
        self.assertIn('画面参数：画幅：16:9', out['prompt'])
        self.assertEqual(out['prompt'].count('山谷里的一条溪流'), 1)
        self.assertIn('排除项：不出现人物', out['prompt'])

    def test_unrepresented_story_and_emotional_goal_survive(self):
        extra = '他终于找回了少年时的耐心；渔网不是谋生工具，而是对故人的纪念。'
        out, _ = self.compile(ELDER + '。' + extra)
        self.assertIn(extra.rstrip('。'), out['prompt'])
        self.assertIn('视觉焦点：他终于找回了少年时的耐心', out['prompt'])
        self.assertEqual(out['prompt'].count('写实纪实摄影'), 1)
        # A reference to youth describes memory, not the actor's present age.
        appearance=out['scene']['fields']['subjects.a.appearance']['value']
        self.assertIn('65岁',appearance)
        self.assertNotIn('少年',appearance)
        self.assertEqual(out['prompt'].count('少年时的耐心'),1)

    def test_age_in_memory_is_not_current_identity_or_a_new_person(self):
        text = '一位35岁女生在窗边，半身，4:5，中心构图，写实摄影。她回忆起16岁时的勇气，少年时代的梦想仍然清晰。'
        plan=plan_intent(text)
        self.assertFalse(plan['conflicts'],plan['conflicts'])
        appearance=plan['candidates'][0]['scene']['fields']['subjects.a.appearance']['value']
        self.assertIn('35岁',appearance)
        self.assertNotIn('16岁',appearance)
        self.assertNotIn('少年',appearance)
        self.assertEqual(plan['constraints']['subject_count'],1)
        out,_=self.compile(text)
        self.assertIn('16岁时的勇气',out['prompt'])
        self.assertIn('少年时代的梦想',out['prompt'])

    def test_no_fuzzy_removal_or_erasure_of_literal_print(self):
        extra = '远方应该像一封迟来的信；木牌写着“横幅16:9，35mm平视”；配色有回忆的温度'
        out, _ = self.compile(ELDER + '。' + extra)
        self.assertIn('远方应该像一封迟来的信', out['prompt'])
        self.assertIn('木牌写着“横幅16:9，35mm平视”', out['prompt'])
        self.assertIn('配色有回忆的温度', out['prompt'])

    def test_labelled_lists_retained_once_and_unknown_tail_survives(self):
        out, _ = self.compile('一只白瓷杯在木桌上；画风：水彩画；构图：中心构图；景别：近景；画幅：3:4；配色：青绿与浅蓝；像等待一个永远不来的人')
        self.assertEqual(out['prompt'].count('青绿与浅蓝'), 1)
        self.assertIn('像等待一个永远不来的人', out['prompt'])

    def test_unknown_or_nonrendered_field_never_justifies_goal_removal(self):
        out, full = self.compile(PRODUCT)
        full['scene']['goal'] += '；丝绸般的声音'
        full['scene']['fields']['texture'] = {'status':'unknown', 'value':None, 'source':'intent:literal'}
        projected = compact_prompt(compile_scene(full['scene']))
        self.assertIn('丝绸般的声音', projected['prompt'])
        scene = copy.deepcopy(full['scene'])
        scene['goal'] = '中心构图，商业静物摄影，暗暗期待一场雨'
        for entry in scene['fields'].values():
            entry.pop('source', None)
        projected = compact_prompt(compile_scene(scene))
        self.assertIn('暗暗期待一场雨', projected['prompt'])
        self.assertIn('商业静物摄影', projected['prompt'].splitlines()[0])

if __name__ == '__main__':
    unittest.main()
