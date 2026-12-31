"""Open locative syntax must prove a physical head, not a relative suffix alone."""
import unittest

from test_adaptive_parameters import cli

class PhysicalPlaceHeads(unittest.TestCase):
    def test_open_physical_place_head_and_full_boundary(self):
        examples=(
            ('女生在摄影棚，头肩近景','在摄影棚'),
            ('女生在陶艺窑室，半身','在陶艺窑室'),
            ('女生在古老粮仓，人物全身','在古老粮仓'),
            ('女生在档案库，半身','在档案库'),
            ('女生在无人岛，全身','在无人岛'),
            ('女生在森林防火瞭望哨，全身','在森林防火瞭望哨'),
            ('女生在旧盐池旁，全身','在旧盐池旁'),
            ('女生在石窑前，全身','在石窑前'),
            ('一位女生在老邮局前回头','在老邮局前'),
            ('女生在公园一边','在公园一边'),
            ('女生在准备室里，半身','在准备室里'),
            ('女生在讨论室，半身','在讨论室'),
            ('女生在城墙脚下，全身照；相机与人物腰部齐高，镜头朝上拍。','在城墙脚下'),
            ('女生在山间溪流边，逆光只给头发轮廓一点亮线，脸依靠环境反射光有细节，不是剪影。','在山间溪流边'),
        )
        for brief,place in examples:
            with self.subTest(brief=brief):
                rc,s=cli('create',brief,'--scene-only')
                self.assertEqual(rc,0,s.get('error'))
                self.assertEqual(s['fields']['scene']['value'],place)
                self.assertEqual(s['fields']['scene']['source'],'intent:literal')
                rc,out=cli('compile','-','--delivery','--require-coordination',data=s)
                self.assertEqual(rc,0,out.get('issues'))

    def test_independent_height_pitch_claims_still_detect_real_conflict(self):
        brief='女生在城墙脚下，全身照；相机与人物腰部齐高，镜头朝上拍。'
        rc,scene=cli('create',brief,'--scene-only')
        self.assertEqual(rc,0,scene.get('error'))
        self.assertEqual(scene['fields']['camera.angle']['value'],'腰高机位仰拍')
        for angle in ('腰高机位俯拍','眼高机位仰拍'):
            with self.subTest(angle=angle):
                from copy import deepcopy
                changed=deepcopy(scene)
                changed['fields']['camera.angle']['value']=angle
                rc,res=cli('compile','-','--delivery','--require-coordination',data=changed)
                self.assertNotEqual(rc,0,res)

    def test_abstract_endpoint_and_progressive_verb_do_not_supply_a_site(self):
        for brief in ('女生在心里想着故乡，半身','女生在回忆里，半身','女生在故事中，半身',
                      '女生在梦想里，半身','女生在讨论室内构图，半身','女生在等待，半身',
                      '女生在画面中央，半身','女生在镜头前，半身','女生在某处，半身'):
            with self.subTest(brief=brief):
                rc,s=cli('create',brief,'--scene-only')
                self.assertEqual(rc,0,s.get('error'))
                row=s['fields']['scene']
                self.assertEqual(row.get('source'),'create:open_brief')
                rc,out=cli('compile','-','--delivery','--require-coordination',data=s)
                self.assertEqual(rc,0,out.get('issues'))
                self.assertIn(brief,out['prompt'])

    def test_represented_carrier_is_not_clipped_to_a_physical_head(self):
        from ds.author_facts import open_location_body
        for text in ('车站主题海报中','海报上','照片中'):
            with self.subTest(text=text):
                self.assertIsNone(open_location_body(text,0))
