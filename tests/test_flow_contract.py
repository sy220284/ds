import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent


class FlowIntentTests(unittest.TestCase):
    def test_locations_and_explicit_light(self):
        report = create_portraits('女生在古镇石桥，侧逆光，远景，人物只占画高5%')
        fields = report['options'][0]['scene']['fields']
        self.assertIn('古镇石桥', fields['scene']['value'])
        self.assertEqual(fields['light']['value'], '侧逆光')
        self.assertNotIn('侧逆光', fields['scene']['value'])

    def test_scene_label_does_not_absorb_visual_controls(self):
        plan = plan_intent({'text': '女生，场景：古镇石桥，侧逆光，漂亮的红色上衣，举起左手向朋友挥手'})
        fields = plan['candidates'][0]['scene']['fields']
        self.assertEqual(fields['scene']['value'], '古镇石桥')
        self.assertEqual(fields['light']['value'], '侧逆光')
        self.assertIn('红色上衣', fields['subjects.a.clothing']['value'])
        self.assertIn('挥手', fields['subjects.a.action']['value'])

    def test_new_short_controls_have_correct_owner(self):
        plan = plan_intent({'text': '女生在商场，摄影风格要复古，皮肤自然，手里拿咖啡'})
        fields = plan['candidates'][0]['scene']['fields']
        self.assertIn('商场', fields['scene']['value'])
        self.assertIn('复古', fields['style']['value'])
        self.assertIn('皮肤自然', fields['subjects.a.skin_finish']['value'])
        self.assertIn('拿咖啡', fields['subjects.a.hand_gesture']['value'])
        self.assertFalse(plan['questions'])

    def test_environment_list_opaque_objects_not_controls(self):
        plan = plan_intent({'text': '女生，场景：古镇石桥，石板路，红色上衣图案的海报，侧逆光'})
        fields = plan['candidates'][0]['scene']['fields']
        self.assertIn('石板路', fields['scene']['value'])
        self.assertIn('海报', fields['scene']['value'])
        self.assertNotIn('subjects.a.clothing', fields)
        self.assertEqual(fields['light']['value'], '侧逆光')


    def test_already_supported_crop_and_closed_eyes_are_not_pending(self):
        for text in ('女生在天台，只拍面部特写，不要全身',
                     '女生在窗边，面部特写，合上双眼'):
            with self.subTest(text=text):
                report = create_portraits(text)
                self.assertEqual(report['delivery_status'], 'ready')
                self.assertFalse(report['questions'])
