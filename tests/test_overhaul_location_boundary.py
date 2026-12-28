"""Unknown local relations must not expand a physical-setting source span."""
import unittest

from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.scene_context import _location_evidence
from ds.semantic_domains import location_atom


def plan(text, **kwargs):
    result = plan_intent(text, _include_choices=False, **kwargs)
    return result, result['candidates'][0]['scene']['fields']


def value(fields, path):
    return fields.get(path, {}).get('value')


class LocationDomainBoundaryTests(unittest.TestCase):
    def assert_not_scene_owned(self, report, raw):
        text=report['fact_receipt']['text']
        lo=text.index(raw); hi=lo+len(raw)
        self.assertFalse(any(row['span'][0]<hi and lo<row['span'][1] and 'scene' in row.get('paths', [])
                             for row in report['fact_receipt']['spans']), (raw,report['fact_receipt']))
        self.assertFalse(any(r['axis']=='scene' and r['span'][0]<hi and lo<r['span'][1]
                             for r in report['semantic_facts']['facts']),report['semantic_facts'])

    def test_relative_direction_stops_open_place_before_actor_motion(self):
        for text, scene, tail in (
            ('女生在海边向后退，先脚尖落地，脚跟抬起，身体重心后移。','在海边','向后退'),
            ('女生在森林向后退','在森林','向后退'),
            ('女生在森林向后退到路边','在森林','向后退到路边'),
            ('女生在旧唱片行门口朝右侧移动','在旧唱片行门口','朝右侧移动'),
            ('女生在河堤旁往左边移动','在河堤旁','往左边移动'),
        ):
            with self.subTest(text=text):
                report,fields=plan(text)
                self.assertEqual(value(fields,'scene'),scene)
                self.assert_not_scene_owned(report,tail)
                self.assertTrue(tail in str(report['questions']) or tail in str(value(fields,'subjects.a.action')))
        self.assertEqual(value(plan('女生在海边向后退')[1],'subjects.a.action'),'向后退')

    def test_body_receiver_locative_is_not_an_environment(self):
        for tail in ('在脸上形成锐利清晰的影子','在她的脸颊上留下光斑','在肩部上形成柔和阴影'):
            with self.subTest(tail=tail):
                text='女生站在玻璃窗边，窗外阳光穿过磨砂玻璃，'+tail
                report,fields=plan(text)
                self.assertEqual(value(fields,'scene'),'玻璃窗边')
                self.assert_not_scene_owned(report,tail)
                self.assertTrue(any(q.get('text')==tail for q in report['questions']))
                self.assertFalse(any(x.startswith('literal:') for x in _location_evidence(tail)))
        self.assertIsNone(location_atom('在脸上'))
        self.assertIsNone(location_atom('在面部'))

    def test_bound_surface_color_and_optical_results_stay_out_of_scene(self):
        for tail in ('桌面红色为强调色','桌面红色作为点缀色','木桌暖色用作辅助色','在桌面上形成清晰的投影'):
            for prefix in ('女生在咖啡馆，','女生，场景：咖啡馆，'):
                with self.subTest(tail=tail,prefix=prefix):
                    report,fields=plan(prefix+tail)
                    self.assertEqual(value(fields,'scene'),'在咖啡馆' if prefix.startswith('女生在') else '咖啡馆')
                    self.assert_not_scene_owned(report,tail)
                    self.assertTrue(any(q.get('text')==tail for q in report['questions']))
            self.assertFalse(_location_evidence(tail))

    def test_open_vocabulary_and_explicit_setting_not_overclassified(self):
        for text, setting in (
            ('女生在东向阳村旁','在东向阳村旁'),
            ('女生站在旧唱片行门口','旧唱片行门口'),
            ('女生在旧向右路','在旧向右路'),
            ('女生在河边长椅的右端','在河边长椅的右端'),
            ('女生在古桥中央','在古桥中央'),
            ('产品：一只陶瓷杯，场景：白色桌面','白色桌面'),
        ):
            with self.subTest(text=text):
                self.assertEqual(value(plan(text)[1],'scene'),setting)
        report,fields=plan('女生在咖啡馆，不要桌面红色为强调色')
        self.assertEqual(value(fields,'scene'),'在咖啡馆')
        report,fields=plan('女生在咖啡馆，标牌写着“桌面红色为强调色”')
        self.assertFalse(any(r['axis']=='scene' and r['raw']=='桌面红色为强调色' for r in report['semantic_facts']['facts']))

    def test_leading_place_survives_unresolved_color_or_optical_relation(self):
        for tail in ('桌面红色为强调色','阳光照亮脸部'):
            text='女生在咖啡馆'+tail
            report,fields=plan(text)
            self.assertEqual(value(fields,'scene'),'在咖啡馆')
            self.assert_not_scene_owned(report,tail)
            self.assertIn('咖啡馆',_location_evidence(text))
            self.assertNotIn('桌面',_location_evidence(text))

    def test_existing_locked_scene_survives_independent_unresolved_domain(self):
        from ds.intent_planner import apply_plan
        base=apply_plan(plan('女生在咖啡馆')[0],'literal')
        base['fields']['scene']['locked']=True
        report,fields=plan('女生在咖啡馆，桌面红色为强调色',scene=base)
        self.assertEqual(fields['scene'],base['fields']['scene'])
        self.assertFalse(report['conflicts'])
        self.assertTrue(report['questions'])
        self.assert_not_scene_owned(report,'桌面红色为强调色')

    def test_actual_create_never_certifies_false_location(self):
        brief='女生在咖啡馆，桌面红色为强调色'
        result=create_portraits(brief,count=1)
        self.assertEqual(result['delivery_status'],'needs_confirmation')
        self.assertEqual(value(result['options'][0]['scene']['fields'],'scene'),'在咖啡馆')
