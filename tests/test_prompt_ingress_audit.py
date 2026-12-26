"""Current-baseline counterexamples: preserve literal facts and admission state."""
import json
from copy import deepcopy
import unittest

from ds.compiler import compile_scene, validate_scene
from ds.compact_prompt import compact_prompt, layered_prompt
from ds.draft import build_draft
from ds.intent_planner import plan_intent, apply_plan
from test_cli import run_cli

SUFFIX = '；场景：庭院；构图：中心构图；景别：全身；画幅：3:4；风格：自然摄影'
LAND = '；构图：横向均衡；景别：全景；画幅：3:2；风格：自然摄影'


def row(value):
    return {'status': 'specified', 'value': value}


def core_scene():
    return {'schema_version': 1, 'detail_level': 'core', 'goal': '静态肖像', 'profile': 'portrait',
            'fields': {'scene': row('摄影棚'), 'composition': row('中央构图'), 'framing': row('全身'),
                       'aspect_ratio': row('3:4'), 'style': row('自然摄影'),
                       'subjects.a.appearance': row('20岁女性'), 'subjects.a.hair': row('披肩散发')}}


class PromptIngressAuditTests(unittest.TestCase):
    def test_quoted_label_value_preserved_in_scene_spec_and_every_prompt(self):
        wording = '商店门口，招牌写着“欢迎光临；画幅9:16，主体：成年女性”'
        plan = plan_intent('场景：' + wording + LAND)
        self.assertEqual(plan['conflicts'], [])
        self.assertEqual(plan['constraints']['subject_count'], 0)
        self.assertTrue(plan['candidates'][0]['ready'])
        scene = apply_plan(plan, 'literal')
        self.assertEqual(scene['fields']['scene']['value'], wording)
        self.assertEqual(scene['fields']['aspect_ratio']['value'], '3:2')
        compiled = compile_scene(scene, delivery=True)
        self.assertTrue(compiled['ok'])
        for rendered in (compiled, layered_prompt(compiled), compact_prompt(compiled)):
            with self.subTest(style=rendered.get('prompt_style', 'legacy')):
                self.assertIn('“欢迎光临；画幅9:16，主体：成年女性”', rendered['prompt'])
                self.assertNotIn('〈画内文字〉', rendered['prompt'])

    def test_quoted_clothing_label_preserved_and_not_interpreted_as_subject(self):
        wording = '胸前写着「2位男性，画幅：9:16」的白色T恤'
        p = plan_intent('一位女性；服装：' + wording + SUFFIX)
        self.assertEqual(p['constraints']['subject_count'], 1)
        self.assertFalse(p['conflicts'])
        self.assertEqual(p['candidates'][0]['scene']['fields']['subjects.a.clothing']['value'], wording)

    def test_natural_quoted_environment_keeps_actual_literal(self):
        p = plan_intent('商店门口有招牌“画幅9:16；三位女性”' + LAND)
        self.assertEqual(p['constraints']['subject_count'], 0)
        s = p['candidates'][0]['scene']
        self.assertIn('“画幅9:16；三位女性”', s['fields']['scene']['value'])
        self.assertNotIn('〈画内文字〉', compact_prompt(compile_scene(s))['prompt'])

    def test_chinese_ages_conflict_with_chinese_or_arabic_ages(self):
        for first, second in [('三十', '四十'), ('三十', '40'), ('二十', '二十一')]:
            with self.subTest(first=first, second=second):
                p = plan_intent(f'一位{first}岁女性；外貌：{second}岁女性' + SUFFIX)
                self.assertFalse(p['candidates'])
                self.assertTrue(any(x['code'] == 'request_conflict' for x in p['conflicts']))

    def test_equivalent_age_not_conflict_and_quoted_age_not_identity(self):
        p = plan_intent('一位三十岁女性；外貌：30岁女性' + SUFFIX)
        self.assertFalse(p['conflicts'])
        self.assertTrue(p['candidates'][0]['ready'])
        p = plan_intent('一位三十岁女性；服装：印有“40岁”的衬衣' + SUFFIX)
        self.assertFalse(p['conflicts'])
        self.assertEqual(p['constraints']['subject_count'], 1)

    def test_precise_brief_accepts_character_namespace_without_creating_roster(self):
        scene = core_scene()
        scene['fields'] = {k.replace('subjects.a.', 'character.'): v for k, v in scene['fields'].items()}
        brief = {k: scene[k] for k in ('goal', 'profile', 'detail_level', 'fields')}
        snapshot = deepcopy(brief)
        self.assertTrue(build_draft(brief)['ready'])
        p = plan_intent(brief)
        self.assertFalse(p['conflicts'])
        self.assertTrue(p['candidates'][0]['ready'])
        actual = apply_plan(p, 'literal')
        # Fresh briefs canonicalize the mode; the exact authored fields and
        # existing character namespace must remain unchanged.
        self.assertEqual(actual, {**scene, 'detail_level': 'unified'})
        for level in ('professional', 'unified'):
            alias_plan = plan_intent({**brief, 'detail_level': level})
            self.assertEqual(apply_plan(alias_plan, 'literal'), actual)
        self.assertEqual(apply_plan(plan_intent({k: v for k, v in brief.items()
                                                if k != 'detail_level'}), 'literal'), actual)
        self.assertEqual(brief, snapshot)
        self.assertTrue(compile_scene(actual)['ok'])

    def test_precise_roster_uses_schema_id_pattern_and_order_is_not_identity(self):
        scene = core_scene()
        scene['fields'] = {k.replace('subjects.a.', 'subjects.1.'): v for k, v in scene['fields'].items()}
        brief = {k: scene[k] for k in ('goal', 'profile', 'detail_level', 'fields')}
        brief['subjects'] = ['1']
        self.assertTrue(build_draft(brief)['ready'])
        p = plan_intent(brief)
        self.assertTrue(p['candidates'][0]['ready'])
        # Same roster in different list order isn't a different cast.
        scene = core_scene()
        scene['fields'].update({'subjects.b.appearance': row('成年女性'), 'interaction': row('并肩站立')})
        p = plan_intent({'goal': scene['goal'], 'subjects': ['b', 'a']}, scene=scene)
        self.assertFalse(p['conflicts'])

    def test_coordination_gate_keeps_prompt_capability_in_sync(self):
        scene = core_scene()
        scene['production'] = {'blocking': {'objects': {'book': {'kind': 'prop', 'label': '旧书'},
            'cup': {'kind': 'prop', 'label': '白瓷杯'}},
            'actors': {'a': {'hands': {'left': 'object:book', 'right': 'object:cup'}}}}}
        plain = validate_scene(scene, strict=True)
        self.assertTrue(plain['ok'])
        self.assertTrue(plain['capabilities']['prompt']['ready'])
        proc = run_cli('validate', '-', '--strict', '--require-coordination', '--json', data=json.dumps(scene))
        self.assertEqual(proc.returncode, 2, proc.stderr)
        gated = json.loads(proc.stdout)
        self.assertEqual(gated['coordination_status'], 'needs_review')
        self.assertFalse(gated['capabilities']['prompt']['ready'])
        self.assertIn('COORDINATION_REVIEW_REQUIRED', {i['code'] for i in gated['capabilities']['prompt']['issues']})
        for key, value in plain['capabilities'].items():
            if key != 'prompt':
                self.assertEqual(gated['capabilities'][key], value)
        proc = run_cli('compile', '-', '--delivery', '--require-coordination', '--prompt-style', 'compact', '--json', data=json.dumps(scene))
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(json.loads(proc.stdout)['prompt'])

    def test_numeric_count_matches_explicit_roster(self):
        for count_text, ids in [('2位成年女性', ['a', 'b']), ('四位成年女性', ['a','b','c','d'])]:
            p = plan_intent({'text': count_text + '在海边' + LAND, 'subjects': ids})
            self.assertEqual(p['constraints']['subject_count'], len(ids))
            self.assertFalse(p['conflicts'])
            self.assertTrue(p['candidates'])

    def test_unsupported_or_vague_plural_without_roster_not_single_ready(self):
        for text in ('四位成年女性', '几位成年女性', '一群女性'):
            with self.subTest(text=text):
                p = plan_intent(text + '在海边' + LAND)
                self.assertNotEqual(p['constraints']['subject_count'], 1)
                self.assertTrue(any(x['path'] == 'subjects' for x in p['questions']))
                self.assertFalse(any(c['ready'] for c in p['candidates']))

    def test_embedded_plural_count_does_not_create_physical_cast(self):
        for text in ('照片里四位成年女性', '手机屏幕上有5位女性', '墙上海报中的一群女性'):
            with self.subTest(text=text):
                p = plan_intent(text + LAND)
                self.assertEqual(p['constraints']['subject_count'], 0)
                self.assertFalse(any(q['path'] == 'subjects' for q in p['questions']))
                self.assertEqual(p['candidates'][0]['scene']['fields']['scene']['value'], text)

    def test_single_person_cues_do_not_override_explicit_group_count(self):
        p = plan_intent({'text': '一位女性，一位男性，双人全身；场景：海边；构图：横向均衡；画幅：3:2；风格：自然摄影',
                         'subjects': ['a', 'b']})
        self.assertFalse(p['conflicts'])
        self.assertEqual(p['constraints']['subject_count'], 2)

    def test_explicit_count_mismatch_remains_conflict(self):
        p = plan_intent({'text': '2位成年女性在海边' + LAND, 'subjects': ['a']})
        self.assertTrue(any(x['code'] == 'subject_count_conflict' for x in p['conflicts']))
        self.assertFalse(p['candidates'])

    def test_clear_compound_clothing_pose_verb_boundaries(self):
        p = plan_intent('一位女性；身穿红色连衣裙站在窗边微笑看镜头' + SUFFIX)
        self.assertTrue(p['candidates'][0]['ready'])
        fields = p['candidates'][0]['scene']['fields']
        self.assertEqual(fields['subjects.a.clothing']['value'], '红色连衣裙')
        self.assertEqual(fields['subjects.a.pose']['value'], '站在窗边')
        self.assertEqual(fields['subjects.a.expression']['value'], '微笑')
        self.assertEqual(fields['subjects.a.gaze']['value']['target'], 'camera:lens')


if __name__ == '__main__':
    unittest.main()
