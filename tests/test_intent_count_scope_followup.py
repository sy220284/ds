"""Number and representation scope regressions through the public planning CLI."""
import json
import unittest

from test_cli import run_cli

LAND = '；构图：横向均衡；景别：全景；画幅：3:2；风格：自然摄影'


class IntentCountScopeFollowupTests(unittest.TestCase):
    def plan(self, text, **options):
        if options:
            proc = run_cli('plan', '-', '--json', data=json.dumps({'text': text, **options}, ensure_ascii=False))
        else:
            proc = run_cli('plan', '--text', text, '--json')
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        return json.loads(proc.stdout)

    def test_unresolved_group_numbers_do_not_become_a_single_default_actor(self):
        for text in ('四名女性', '一群二十岁女性', '几名二十岁女性', '十多名女性', '约两名女性', '两名男性'):
            with self.subTest(text=text):
                p = self.plan(text + '在海边' + LAND)
                self.assertEqual(p['constraints']['subject_count'], 0)
                self.assertTrue(any(q['path'] == 'subjects' for q in p['questions']))
                self.assertFalse(any(c['ready'] for c in p['candidates']))

    def test_named_classifier_count_can_be_checked_against_explicit_roster(self):
        ids = ['a', 'b', 'c', 'd']
        fields = {f'subjects.{i}.appearance': {'status': 'specified', 'value': '二十岁女性'} for i in ids}
        p = self.plan('四名二十岁女性在海边' + LAND, subjects=ids, fields=fields)
        self.assertEqual(p['constraints']['subject_count'], 4)
        self.assertFalse(p['conflicts'])
        self.assertTrue(p['candidates'])
        self.assertEqual(set(k for k in p['candidates'][0]['scene']['fields'] if k.endswith('.appearance')), set(fields))

    def test_mixed_physical_and_represented_people_have_distinct_count_and_identity(self):
        text = '一位35岁男性在海边看着照片里的两位女性'
        p = self.plan(text + LAND)
        self.assertEqual(p['constraints']['subject_count'], 1)
        self.assertFalse(p['conflicts'])
        s = p['candidates'][0]['scene']
        self.assertEqual(s['fields']['scene']['value'], text)
        appearance = s['fields']['subjects.a.appearance']['value']
        self.assertIn('35岁', appearance)
        self.assertIn('男性', appearance)
        self.assertNotIn('女性', appearance)
        proc = run_cli('compile', '-', '--delivery', '--require-coordination', '--prompt-style', 'compact', '--json',
                       data=json.dumps(s, ensure_ascii=False))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('35岁男性', json.loads(proc.stdout)['prompt'])
        self.assertIn('照片里的两位女性', json.loads(proc.stdout)['prompt'])

    def test_embedded_group_with_classifier_age_and_hair_never_creates_cast(self):
        for text in ('照片里的四名女性', '海报中的一群二十岁女性', '手机屏幕上有5名短发女性', '照片里两人'):
            with self.subTest(text=text):
                p = self.plan(text + LAND)
                self.assertEqual(p['constraints']['subject_count'], 0)
                self.assertFalse(any(q['path'] == 'subjects' for q in p['questions']))
                self.assertEqual(p['candidates'][0]['scene']['fields']['scene']['value'], text)
                self.assertTrue(p['candidates'][0]['ready'])

    def test_scope_with_unparsed_locative_or_across_clauses_requests_roster(self):
        for text in ('照片里从左到右有两位女性在海边', '照片里，一位女性在海边', '照片里从左到右有两个人', '照片里一位女性和一位男性', '照片里的女性旁站着一位男性'):
            with self.subTest(text=text):
                p = self.plan(text + LAND)
                self.assertEqual(p['constraints']['subject_count'], 0)
                self.assertTrue(any(q['path'] == 'subjects' for q in p['questions']))
                self.assertFalse(any(c['ready'] for c in p['candidates']))

    def test_existing_single_and_dual_explicit_paths_remain_compatible(self):
        p = self.plan('一位女性在海边' + LAND)
        self.assertEqual(p['constraints']['subject_count'], 1)
        self.assertTrue(p['candidates'][0]['ready'])
        f = p['candidates'][0]['scene']['fields']
        self.assertIn('20岁', f['subjects.a.appearance']['value'])
        self.assertEqual(f['subjects.a.hair']['value'], '披肩散发')
        p = self.plan('两位成年女性在海边' + LAND, subjects=['a', 'b'])
        self.assertEqual(p['constraints']['subject_count'], 2)
        self.assertFalse(p['conflicts'])
        self.assertTrue(p['candidates'])


if __name__ == '__main__':
    unittest.main()
