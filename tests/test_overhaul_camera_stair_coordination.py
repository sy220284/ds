"""Camera authoring representation must not change site geometry or its director."""
import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene


class CameraStairCoordination(unittest.TestCase):
    def test_independent_horizontal_placement_preserves_explicit_oblique_stair_plan(self):
        base = '女生在海边石质旋梯上，全身，9:16，镜头向下俯拍45度'
        plain = create_portraits(base,count=3)['options'][0]
        self.assertTrue(plain['id'].endswith('/high-right'))
        for placement in ('相机在人物右前方','相机在人物左前方'):
            with self.subTest(placement=placement):
                report = create_portraits(base+'，'+placement,count=3)
                self.assertEqual('ready',report['delivery_status'])
                row = report['options'][0]
                self.assertEqual(plain['id'],row['id'])
                old,new = plain['scene']['fields'],row['scene']['fields']
                self.assertEqual(old['layout']['value'],new['layout']['value'])
                self.assertEqual(old['depth']['value'],new['depth']['value'])
                self.assertEqual(old['light']['value'],new['light']['value'])
                self.assertEqual(old['camera.angle']['value'],new['camera.angle']['value']['vertical'])
                self.assertIn('水平方位',row['prompt'])
                self.assertIn('对角配重',row['prompt'])
                self.assertTrue(compile_scene(row['scene'],delivery=True)['ok'])

    def test_incompatible_or_unspecified_pitch_does_not_claim_oblique_geometry(self):
        for angle in ('相机在人物右前方','相机在人物右前方，镜头保持水平',
                      '相机在人物右前方，镜头向上仰拍15度',
                      '相机在人物右前方，垂直俯拍',
                      '高机位，镜头保持水平'):
            with self.subTest(angle=angle):
                r=create_portraits('女生在海边石质旋梯上，全身，9:16，'+angle,count=3)
                self.assertEqual('ready',r['delivery_status'])
                self.assertTrue(r['options'])
                for row in r['options']:
                    self.assertFalse(row['id'].endswith('/high-right'))
                    self.assertNotIn('阶面为主',row['scene']['fields']['depth']['value'])

    def test_subject_priority_does_not_erase_readable_stair_geometry(self):
        base='女生在海边石质旋梯上，全身，人物为主，9:16'
        r=create_portraits(base,count=3)
        self.assertEqual('ready',r['delivery_status'])
        first=r['options'][0]
        self.assertTrue(first['id'].endswith('/high-right'))
        self.assertEqual('subject',first['ranking']['decision']['primary_read'])
        self.assertAlmostEqual(.55,first['scene']['fields']['layout']['value']['anchors'][0]['box'][3])
        self.assertIn('对角配重',first['prompt'])
        self.assertTrue(compile_scene(first['scene'],delivery=True)['ok'])
        for row in r['options']:
            self.assertEqual('subject',row['ranking']['decision']['primary_read'])
        for row in create_portraits(base+'，人物占高80%',count=3)['options']:
            self.assertAlmostEqual(.8,row['scene']['fields']['layout']['value']['anchors'][0]['box'][3])
            self.assertFalse(row['id'].endswith('/high-right'))

    def test_specific_light_witness_matches_coastal_stair_projection(self):
        from ds.scene_visual_effects import specific_light
        from ds.visual_method_witness import broad_light_role_review
        for angle in ('','，相机在人物右前方，镜头向下俯拍45度'):
            with self.subTest(angle=angle):
                row=create_portraits('女生在海边石质旋梯上，全身，人物为主，9:16'+angle,count=1)['options'][0]
                scene=row['scene']; plan=specific_light(scene)
                self.assertIsNotNone(plan)
                self.assertEqual(scene['fields']['light']['value'],plan[1])
                self.assertIsNotNone(broad_light_role_review(scene,'atl-05-64180b8145da',row['policy']))
