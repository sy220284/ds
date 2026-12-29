"""One physical stair-carrier grammar across location, layout and lighting."""
import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.scene_visual_effects import specific_light


class CurvedStairCarrier(unittest.TestCase):
    def test_physical_curved_steps_have_same_joint_geometry_and_light(self):
        for name in ("石质旋梯", "旋转石阶", "弧形石阶", "弧形楼梯"):
            with self.subTest(name=name):
                report=create_portraits(f"女生在海边{name}上，全身，人物为主，9:16，镜头向下俯拍45度", count=3)
                self.assertEqual(report['delivery_status'], 'ready')
                row=report['options'][0]
                self.assertTrue(row['id'].endswith('/high-right'), row['id'])
                scene=row['scene']
                self.assertIn(name,scene['fields']['scene']['value'])
                self.assertAlmostEqual(.55,scene['fields']['layout']['value']['anchors'][0]['box'][3])
                self.assertIn('对角配重',scene['fields']['depth']['value'])
                self.assertIn('阶面为主',scene['fields']['depth']['value'])
                if name.startswith('弧形'):
                    self.assertNotIn('旋梯',scene['fields']['depth']['value'])
                self.assertEqual(scene['fields']['light']['value'],specific_light(scene)[1])
                self.assertTrue(compile_scene(scene,delivery=True)['ok'])

    def test_unproven_curve_not_inferred_from_straight_steps_or_represented_object(self):
        for place in ("海边石阶上", "海边平直石阶上", "海边墙面上绘有弧形石阶的壁画旁"):
            with self.subTest(place=place):
                report=create_portraits(f"女生在{place}，全身，人物为主，9:16，镜头向下俯拍45度",count=3)
                for row in report.get('options',[]):
                    self.assertNotIn('对角配重',row['scene']['fields'].get('depth',{}).get('value',''))
                    self.assertNotIn('阶面为主',row['scene']['fields'].get('depth',{}).get('value',''))


    def test_excluded_stair_cannot_deliver_a_full_body_standing_on_it(self):
        from copy import deepcopy
        row=create_portraits("女生在海边弧形石阶上，全身，人物为主，9:16，镜头向下俯拍45度",count=1)['options'][0]
        scene=deepcopy(row['scene'])
        scene['fields']['negative']={'value':'不要弧形石阶入画','status':'specified'}
        self.assertFalse(compile_scene(scene,delivery=True)['ok'])
