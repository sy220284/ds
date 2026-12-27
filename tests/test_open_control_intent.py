import unittest
from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.shot_semantics import camera_axes, frame_axes

class OpenControlIntent(unittest.TestCase):
    def selected(self, brief):
        plan=plan_intent(brief,_include_choices=False)
        self.assertFalse(plan['questions'],plan['questions'])
        self.assertFalse(plan['conflicts'],plan['conflicts'])
        result=create_portraits(brief,count=1)
        self.assertEqual(result['delivery_status'],'ready')
        scene=result['options'][0]['scene']
        self.assertTrue(compile_scene(scene,delivery=True)['ok'])
        return plan,scene

    def test_axis_labels_and_full_visible_boundary(self):
        text='一位女生，地点：雨后街角，机位高度：腰高，镜头朝上，人物从头到脚全部拍入。'
        plan,scene=self.selected(text)
        facts=scene['fields']; angle=camera_axes(facts['camera.angle']['value'])
        self.assertEqual((angle.height,angle.direction),('腰','up'))
        self.assertEqual(frame_axes(facts['framing']['value']).body,'full')
        receipt=plan['fact_receipt']; spans=receipt['spans']; self.assertTrue(any('机位高度：腰高' in r['text'] and 'camera.angle' in r['paths'] for r in spans))
        sem=plan['semantic_facts']['facts']; self.assertTrue(any(f['axis']=='camera.height' and f['canonical']=='waist' and f['raw']=='腰高' for f in sem))

    def test_disjoint_axis_label_does_not_accept_wrong_control(self):
        for input in ('一位女生在街角，机位高度：仰拍','一位女生在街角，镜头俯仰：腰高机位'):
            with self.subTest(input=input): self.assertTrue(plan_intent(input,_include_choices=False)['questions'])

    def test_full_visibility_is_a_real_geometry_control(self):
        for raw in ('从头到脚全部拍入','人物全身完整入画','主体头脚完整可见'):
            with self.subTest(raw=raw):
                _,scene=self.selected('一位女生在古城门前，'+raw)
                self.assertEqual(frame_axes(scene['fields']['framing']['value']).body,'full')
        p=plan_intent('一位女生在公园，半身，人物从头到脚全部拍入',_include_choices=False)
        self.assertTrue(p['conflicts'] or p['questions'])

    def test_capture_preamble_after_actual_location(self):
        for text,place in [('在山顶拍一位女生，身高所占画面高度的百分之七十五，低角度，视轴向上。','山顶'),('在江滩拍摄一位女生，全身。','江滩'),('一位女生在江滩，镜头等效五十毫米，画幅三比二，横构图，全身。','江滩')]:
            with self.subTest(text=text):
                _,scene=self.selected(text);self.assertIn(place,scene['fields']['scene']['value'])
        p=plan_intent('女生，标牌写着“在江滩拍一位女生”',_include_choices=False)
        self.assertTrue(p['questions'] or p['conflicts'])

if __name__=='__main__': unittest.main()
