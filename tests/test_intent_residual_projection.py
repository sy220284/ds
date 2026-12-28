"""Audit reproductions: partial recognition is not complete intent coverage."""
import contextlib
import copy
import io
import json
import sys
import unittest

from ds.cli import main
from ds.intent_planner import plan_intent, apply_plan, _parse_text
from ds.prompt_goal import _literal_goal_projection


FORM = ('场景：雨夜便利店门口；主体：成年女性；动作：撑透明伞回头；'
        '光线：霓虹反光；画幅：9:16；构图：人物偏右下，湿地面引导线；'
        '景别：中景；风格：纪实摄影')


def cli(*args, data=None):
    before = sys.stdin
    stream = io.StringIO()
    try:
        sys.stdin = io.StringIO(json.dumps(data, ensure_ascii=False))
        with contextlib.redirect_stdout(stream):
            code = main([*args, '--json'])
    finally:
        sys.stdin = before
    return code, json.loads(stream.getvalue())


class IntentResidualProjectionTests(unittest.TestCase):
    def test_actual_natural_cli_preserves_umbrella_and_recognizes_location_light(self):
        text = '雨夜便利店门口，女生撑透明伞回头，霓虹反光'
        code, plan = cli('plan', '--text', text)
        self.assertEqual(code, 0)
        self.assertEqual(plan['questions'], [])
        code, scene = cli('apply-plan', '-', '--candidate', 'literal', data=plan)
        self.assertEqual(code, 0)
        self.assertEqual(scene['goal'], text)
        fields = scene['fields']
        for path, value in [('scene', '雨夜便利店门口'), ('light', '霓虹反光'),
                            ('subjects.a.action', '撑透明伞')]:
            self.assertEqual(fields[path]['value'], value)
        self.assertNotIn('production', scene)

    def test_partial_clause_reports_uncovered_words_not_whole_recognized_subject(self):
        plan = plan_intent('女生掂着旧钥匙回头，银色发夹闪了一下')
        questions = plan['questions']
        self.assertTrue(any(q['text'] == '掂着旧钥匙' for q in questions), questions)
        self.assertTrue(any(q['text'] == '银色发夹闪了一下' for q in questions), questions)
        self.assertEqual(len({q['message'] for q in questions}), len(questions))
        for question in questions:
            self.assertIn(question['text'], question['message'])
        self.assertIn('掂着旧钥匙', plan['candidates'][0]['scene']['goal'])

    def test_subject_alias_is_explicit_and_no_subject_label_residue(self):
        plan = plan_intent(FORM)
        self.assertEqual(plan['questions'], [])
        scene = apply_plan(plan, 'literal')
        for style in ('full', 'compact', 'legacy'):
            code, out = cli('compile', '-', '--prompt-style', style, data=scene)
            self.assertEqual(code, 0, out)
            self.assertNotIn('主体：成年女性', out['prompt'])
            self.assertEqual(out['prompt'].count('成年女性'), 1, out['prompt'])
            self.assertEqual(out['scene']['goal'], FORM)

    def test_all_prompt_modes_render_form_facts_once_and_keep_original_trace(self):
        scene = apply_plan(plan_intent(FORM), 'literal')
        snapshot = copy.deepcopy(scene)
        for style in ('full', 'compact', 'legacy'):
            code, out = cli('compile', '-', '--prompt-style', style, data=scene)
            self.assertEqual(code, 0, out)
            # The exact source and its visual relationship now share the
            # actual light paragraph. One occurrence must witness both,
            # not duplicate a standalone form field plus a detached cue.
            prompt=out["prompt"]
            rows=prompt.splitlines()
            for phrase in ('雨夜便利店门口', '霓虹反光', '撑透明伞回头', '纪实摄影', '9:16'):
                self.assertEqual(prompt.count(phrase), 1, (style, phrase, prompt))
            cue=next(r["cue"] for r in out["director_plan"]["relations"] if r["id"]=="environment.rain-umbrella")
            self.assertEqual([row for row in rows if row.startswith("光线：")],["光线："+cue])
            self.assertIn("伞缘和面部轮廓",cue)
            self.assertFalse(any(row.startswith("画面关系：") and cue in row for row in rows))
            self.assertEqual(next(r["text"] for r in out["sections"] if r["path"]=="light"),"霓虹反光")
            self.assertTrue(any(row["path"]=="fields.light.value" and row["value"]=="霓虹反光"
                                and row["reason"]=="exact_light_represented_by_director"
                                for row in out["prompt_projection"]["omitted"]))
            self.assertEqual(out['scene'], snapshot)
            self.assertEqual(next(r['text'] for r in out['sections'] if r['path'] == 'goal'), FORM)

    def test_natural_compound_is_removed_only_when_all_parts_are_rendered(self):
        text = ('场景：雨夜便利店门口；女生撑透明伞回头；画幅9:16；'
                '构图：人物偏右；景别：中景；画风：纪实摄影')
        scene = apply_plan(plan_intent(text), 'literal')
        for style in ('full', 'compact', 'legacy'):
            code, out = cli('compile', '-', '--prompt-style', style, data=scene)
            self.assertEqual(code, 0)
            self.assertEqual(out['prompt'].count('撑透明伞'), 1, out['prompt'])
        # Unrecognized action must not disappear merely because 女生/回头 matched.
        text = text.replace('撑透明伞', '掂着旧钥匙')
        plan = plan_intent(text)
        self.assertTrue(plan['questions'])
        scene = apply_plan(plan, 'literal')
        for style in ('full', 'compact', 'legacy'):
            code, out = cli('compile', '-', '--prompt-style', style, data=scene)
            self.assertEqual(code, 0)
            self.assertIn('女生掂着旧钥匙回头', out['prompt'])

    def test_explicit_creative_quoted_and_negative_intent_survive_every_mode(self):
        extra = '；像一封迟来的信；牌子写着“画幅9:16，主体：成年女性”；不要改变她等待的人；先看伞沿，再看湿地'
        scene = apply_plan(plan_intent(FORM + extra), 'literal')
        for style in ('full', 'compact', 'legacy'):
            code, out = cli('compile', '-', '--prompt-style', style, data=scene)
            self.assertEqual(code, 0)
            for phrase in ('像一封迟来的信', '“画幅9:16，主体：成年女性”', '不要改变她等待的人', '先看伞沿', '再看湿地'):
                self.assertIn(phrase, out['prompt'])

    def test_umbrella_negation_and_unknown_reaction_are_not_positive_actions(self):
        parsed = _parse_text('女生不撑透明伞回头', ['a'])
        self.assertNotIn('subjects.a.action', parsed['fields'])
        self.assertIn('不撑透明伞', parsed['fields']['negative']['value'])
        parsed = _parse_text('女生忽然怔住回头', ['a'])
        self.assertTrue(any(x['text'] == '忽然怔住' for x in parsed['unresolved']))

    def test_negative_modality_and_double_negation_are_not_rewritten(self):
        for prefix in ('不想', '不要再', '无需', '不再', '不用', '没有不', '不得不', '未必'):
            text = '女生' + prefix + '撑透明伞回头'
            with self.subTest(text=text):
                parsed = _parse_text(text, ['a'])
                self.assertNotIn('subjects.a.action', parsed['fields'])
                self.assertNotIn('negative', parsed['fields'])
                self.assertTrue(any(row['text'] == text for row in parsed['unresolved']))

    def test_inline_negative_scene_uses_actual_copied_coverage(self):
        parsed = _parse_text('女生在便利店门口不撑透明伞回头', ['a'])
        self.assertNotIn('subjects.a.action', parsed['fields'])
        self.assertEqual(parsed['fields']['negative']['value'], '不撑透明伞')
        self.assertEqual(parsed['fields']['scene']['value'], '在便利店门口')
        self.assertIn('回头', parsed['fields']['subjects.a.head_pose']['value'])
        self.assertEqual(parsed['unresolved'], [])

    def test_sequence_and_phase_are_not_dropped_as_grammar(self):
        for text in ('女生微笑然后回头', '女生微笑同时回头',
                     '女生正在微笑回头', '女生微笑了回头'):
            with self.subTest(text=text):
                parsed = _parse_text(text, ['a'])
                self.assertTrue(parsed['unresolved'])
                model = {path: row['value'] for path, row in parsed['fields'].items()}
                rendered = '\n'.join(model.values())
                reduced, omitted = _literal_goal_projection(text, parsed['fields'], model, rendered)
                self.assertEqual(reduced, text)
                self.assertEqual(omitted, [])

    def test_unowned_goal_is_not_assigned_to_the_only_literal_source(self):
        fields = {
            'subjects.a.expression': {'status': 'specified', 'value': '微笑', 'source': 'intent:literal'},
            'subjects.b.expression': {'status': 'specified', 'value': '沉思', 'source': 'manual'},
            'aspect_ratio': {'status': 'specified', 'value': '9:16', 'source': 'intent:literal'},
        }
        model = {path: row['value'] for path, row in fields.items()}
        for text in ('神情：微笑', '微笑', '女生微笑'):
            reduced, omitted = _literal_goal_projection(text, fields, model, '\n'.join(model.values()))
            self.assertEqual(reduced, text)
            self.assertEqual(omitted, [])
        reduced, omitted = _literal_goal_projection('画幅9:16', fields, model, '\n'.join(model.values()))
        self.assertEqual(reduced, '')
        self.assertEqual(omitted[0]['represented_by'], ['aspect_ratio'])

    def test_subject_negative_never_becomes_global_for_multiple_people(self):
        for text in ('女生不撑透明伞，男生撑透明伞', '女生不回头，男生回头'):
            with self.subTest(text=text):
                parsed = _parse_text(text, ['a', 'b'])
                self.assertNotIn('negative', parsed['fields'])
                self.assertTrue(any(row['text'] == text.split('，')[0] for row in parsed['unresolved']))

    def test_non_negative_style_and_material_words_are_not_modal_negation(self):
        for text, path, value in (
            ('未来城市霓虹灯光', 'light', '未来城市霓虹灯光'),
            ('女生穿不对称长裙', 'subjects.a.clothing', '不对称长裙'),
            ('女生穿不规则印花长裙', 'subjects.a.clothing', '不规则印花长裙'),
            ('女生擦拭不锈钢杯', 'subjects.a.action', '擦拭不锈钢杯'),
        ):
            with self.subTest(text=text):
                parsed = _parse_text(text, ['a'])
                self.assertEqual(parsed['fields'].get(path, {}).get('value'), value)
                self.assertEqual(parsed['unresolved'], [])


if __name__ == '__main__':
    unittest.main()
