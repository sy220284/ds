"""Actor location relations share the exact open noun boundary."""
import unittest

from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.scene_context import _location_evidence, scene_replacement_review


def planned(text):
    report = plan_intent(text, _include_choices=False)
    return report, report['candidates'][0]['scene']['fields']


def value(fields, path):
    return fields.get(path, {}).get('value')


class OpenActorLocationTests(unittest.TestCase):
    def assert_exact_path(self, report, raw, path):
        source = report['fact_receipt']['text']
        start = source.index(raw)
        for i in range(start, start+len(raw)):
            self.assertTrue(any(span['span'][0] <= i < span['span'][1]
                                and span['state'] == 'structured' and path in span['paths']
                                for span in report['fact_receipt']['spans']), (raw, path, report['fact_receipt']))

    def test_unregistered_physical_places_have_shared_pose_scene_witnesses(self):
        for text, anchor, pose in (
            ('一位女生站在旧唱片行门口，右手握住纸杯', '旧唱片行门口', '站在旧唱片行门口'),
            ('女生坐在河边长椅的右端，左脚着地', '河边长椅的右端', '坐在河边长椅的右端'),
            ('女生站在古桥中央', '古桥中央', '站在古桥中央'),
            ('一位女生穿深绿针织衣和米白长裤站在河堤上', '河堤上', '站在河堤上'),
            ('女生坐在矮墙边，右手拿着书', '矮墙边', '坐在矮墙边'),
            ('女生站在老钟表铺门口', '老钟表铺门口', '站在老钟表铺门口'),
        ):
            with self.subTest(text=text):
                report, fields = planned(text)
                self.assertEqual(value(fields, 'scene'), anchor)
                self.assertEqual(value(fields, 'subjects.a.pose'), pose)
                self.assert_exact_path(report, anchor, 'scene')
                self.assert_exact_path(report, pose, 'subjects.a.pose')
                self.assertEqual(report['candidates'][0]['scene']['goal'], text)

    def test_unknown_actor_tail_does_not_expand_location_or_pose(self):
        report, fields = planned('女生蹲在花盆旁查看叶片，双膝自然弯曲')
        self.assertEqual(value(fields, 'scene'), '花盆旁')
        self.assertEqual(value(fields, 'subjects.a.pose'), '蹲在花盆旁')
        self.assert_exact_path(report, '花盆旁', 'scene')
        self.assertTrue(any('查看叶片' in q.get('text', '') for q in report['questions']))

    def test_motion_location_source_destination_and_stop_remain_separate(self):
        for text, anchor, action in (
            ('女孩走进老影院', '老影院', '走进老影院'),
            ('女孩从旧砖楼的门洞走出来', '旧砖楼的门洞', '从旧砖楼的门洞走出来'),
            ('女生从旧砖楼的门洞走进老影院', '老影院', '从旧砖楼的门洞走进老影院'),
            ('女生经过旧书店门口', '旧书店门口', '经过旧书店门口'),
        ):
            with self.subTest(text=text):
                report, fields = planned(text)
                self.assertEqual(value(fields, 'scene'), anchor)
                self.assertEqual(value(fields, 'subjects.a.action'), action)
                self.assert_exact_path(report, anchor, 'scene')
                self.assert_exact_path(report, action, 'subjects.a.action')
        report, fields = planned('女孩走进老影院，停在红色门帘前')
        self.assertEqual(value(fields, 'scene'), '老影院')
        self.assertIn('停在红色门帘前', value(fields, 'subjects.a.action'))
        self.assert_exact_path(report, '停在红色门帘前', 'subjects.a.action')

    def test_incomplete_origin_and_relative_actor_support_not_scenes(self):
        for text in ('女生从旧砖楼的门洞走进', '女生站在右脚脚踝上', '女生坐在自己的左腿上',
                     '女生视线落在旧影院门口', '女生右脚搭在左脚脚踝上', '女生在画作中的门洞旁'):
            with self.subTest(text=text):
                report, fields = planned(text)
                self.assertFalse(value(fields, 'scene'))
                self.assertEqual(report['candidates'][0]['scene']['goal'], text)
                if text.endswith('走进'):
                    self.assertTrue(report['questions'])

    def test_catalog_relocation_checks_same_role_bound_author_anchor(self):
        for goal, anchor in (
            ('女生站在旧唱片行门口', '旧唱片行门口'),
            ('拍一位女生坐在旧唱片行门口', '旧唱片行门口'),
            ('女生从旧砖楼的门洞走进老影院', '老影院'),
        ):
            with self.subTest(goal=goal):
                self.assertIn('literal:' + anchor, _location_evidence(goal))
                before = {'goal': goal, 'fields': {'scene': {'status': 'unknown', 'value': None}}}
                after = {'goal': goal, 'fields': {'scene': {'status': 'specified', 'value': '玻璃温室',
                                                           'source': 'asset:scene-glass-greenhouse'}}}
                self.assertEqual(scene_replacement_review(before, after, catalog=True),
                                 {'related_path': 'scene', 'next_action': 'confirm_or_replace_goal'})
        for goal in ('女生视线落在旧影院门口', '女生从旧砖楼门洞走进', '不要让女生站在旧唱片行门口',
                     '女生站在右脚脚踝上'):
            self.assertFalse(_location_evidence(goal), goal)

    def test_exact_request_preamble_is_not_a_location_or_unresolved_action(self):
        for text, anchor in (('拍一位女生在地下通道', '在地下通道'), ('拍女生在天台', '在天台'),
                             ('拍一位女生在车站', '在车站'), ('拍一位女生在玻璃房内', '在玻璃房内'),
                             ('拍摄一位女生在博物馆', '在博物馆')):
            with self.subTest(text=text):
                report, fields = planned(text)
                self.assertEqual(value(fields, 'scene'), anchor)
                self.assertEqual(report['questions'], [])
                self.assert_exact_path(report, anchor, 'scene')
                self.assertEqual(report['candidates'][0]['scene']['goal'], text)
        result = create_portraits('拍一位女生在地下通道', count=1)
        self.assertEqual(result['delivery_status'], 'ready')


if __name__ == '__main__':
    unittest.main()
