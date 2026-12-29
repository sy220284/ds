"""Actual pose recommendations must preserve current action, visible scope and supports."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from test_adaptive_parameters import cli

STATIC=('atl-15-cb4cb8001760','atl-21-03525b87cb96','atl-21-160fed5e154c','atl-21-65080a47f582','atl-21-7c38139f1f50','atl-21-7d6f14ef8165','atl-21-ad5e11d6c7f6','atl-21-ed273f18e9e6','atl-21-efafee3c58cf')
FEET=('atl-15-8f455264550e',*STATIC)
INERTIA='atl-15-51dd05a9d11a'
WALL='atl-21-160fed5e154c'
CHAIR='atl-21-65080a47f582'
STAIRS='atl-21-7c38139f1f50'

class PoseRecipeCoordination(unittest.TestCase):
    def source(self,text):
        rc,s=cli('create',text,'--scene-only');self.assertEqual(rc,0,s);return s

    def test_walking_never_ready_for_static_support_pose_or_pre_motion(self):
        s=self.source('女生在花园散步，全身')
        for identity in STATIC+('atl-15-8f455264550e',):
            with self.subTest(id=identity):
                rc,r=cli('recommend','-','--method',identity,'--atlas',data=s)
                self.assertEqual(rc,0,r);self.assertNotEqual(r['results'][0]['status'],'ready')
        rc,r=cli('recommend','-','--dimension','pose','--atlas',data=s);self.assertEqual(rc,0,r)
        self.assertFalse(any(x['status']=='ready' and x['id'] in STATIC for x in r['results']))
        self.assertLess(r['search']['complete_attempts'],500,'parameter search must not repeat a known scene failure')
        for row in r['results']:
            if row['id']==INERTIA and row['status']=='ready':self.assertEqual(row['recommended']['parameters']['motion'],'跨步落地')

    def test_explicit_half_body_excludes_required_feet_not_local_pose(self):
        s=self.source('花店里女生半身人像')
        for identity in FEET:
            with self.subTest(id=identity):
                rc,r=cli('recommend','-','--method',identity,'--atlas',data=s)
                self.assertEqual(rc,0,r);self.assertNotEqual(r['results'][0]['status'],'ready')
                self.assertIn('method_required_part_hidden',{x['code'] for x in r['results'][0]['reasons']})
        rc,r=cli('recommend','-','--method','atl-22-0f5621eff52b','--atlas',data=s)
        self.assertEqual(rc,0,r)  # local eye recipe is not blocked by hidden feet
        self.assertNotIn('method_required_part_hidden',{x['code'] for x in r['results'][0]['reasons']})

    def test_full_figure_does_not_invent_wall_chair_or_stair(self):
        s=self.source('女生在海岸灯塔旁全身照，人物为主')
        for identity in (WALL,CHAIR,STAIRS):
            with self.subTest(id=identity):
                rc,r=cli('recommend','-','--method',identity,'--atlas',data=s)
                self.assertEqual(rc,0,r);self.assertNotEqual(r['results'][0]['status'],'ready')
                self.assertIn('method_pose_support_required',{x['code'] for x in r['results'][0]['reasons']})
        # Direct apply and persisted recipe are not loopholes.
        rc,r=cli('method','apply','-',WALL,'--subject','a',data=s);self.assertNotEqual(rc,0,r)
        from ds.methods import render_method
        stale=deepcopy(s);stale['fields']['subjects.a.pose']={'status':'specified','source':'method:'+WALL,'value':render_method(WALL)['instruction']}
        rc,r=cli('compile','-','--delivery','--require-coordination',data=stale);self.assertNotEqual(rc,0,r)
        self.assertIn('method_pose_support_required',{x['code'] for x in r['issues']})

    def test_gaze_at_distant_wall_is_not_an_available_body_support(self):
        s=self.source('女生在海边，看向远处墙面，全身')
        rc,r=cli('recommend','-','--method',WALL,'--atlas',data=s)
        self.assertEqual(rc,0,r);self.assertNotEqual(r['results'][0]['status'],'ready')
        self.assertIn('method_pose_support_required',{x['code'] for x in r['results'][0]['reasons']})

    def test_declared_wall_and_full_body_keep_real_ready_chain(self):
        s=self.source('女生在花园石墙旁，全身')
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);src=p/'source.json';saved=p/'report.json';src.write_text(json.dumps(s,ensure_ascii=False))
            rc,r=cli('recommend',src,'--method',WALL,'--atlas','--out',saved);self.assertEqual(rc,0,r)
            self.assertEqual(r['results'][0]['status'],'ready',r['results'][0]['reasons'])
            rc,after=cli('choose',saved,'--number','1','--scene',src);self.assertEqual(rc,0,after)
            rc,prompt=cli('compile','-','--delivery','--require-coordination',data=after);self.assertEqual(rc,0,prompt)
            self.assertEqual(after['fields']['framing'],s['fields']['framing'])

    def test_all_pose_templates_roundtrip_exactly_and_stale_recipe_requires_review(self):
        from ds.method_observable_parts import POSE_RECIPES
        from ds.methods import render_method
        from ds.linked_method_contract import _matches
        self.assertEqual(len(POSE_RECIPES),11)
        for identity in POSE_RECIPES:
            rendered=render_method(identity);matches,complete=_matches(identity,rendered['instruction'],parameters=True)
            self.assertTrue(complete,identity);self.assertEqual(len(matches),1,identity)
            self.assertEqual(matches[0][2],rendered['parameters'],identity)
        s=self.source('女生在花园石墙旁，全身');s['fields']['subjects.a.pose']={'status':'specified','source':'method:'+WALL,'value':render_method(WALL)['instruction'].replace('作为侧面接触','作为虚构侧面接触')}
        rc,r=cli('compile','-','--delivery','--require-coordination',data=s)
        self.assertNotEqual(rc,0,r);self.assertIn('method_pose_recipe_review_required',{x['code'] for x in r['issues']})

    def test_static_body_shape_cannot_reuse_neutral_full_figure_envelope(self):
        low='atl-21-03525b87cb96';seated='atl-21-7d6f14ef8165'
        s=self.source('女生在海岸灯塔旁全身照，人物为主')
        for identity in (low,seated):
            with self.subTest(id=identity):
                rc,r=cli('recommend','-','--method',identity,'--atlas',data=s)
                self.assertEqual(rc,0,r);self.assertNotEqual(r['results'][0]['status'],'ready')
                self.assertIn('method_pose_geometry_required',{x['code'] for x in r['results'][0]['reasons']})
        # Real authored low posture has a different, compatible envelope.
        s=self.source('女生在花园半蹲，全身')
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);src=p/'scene.json';saved=p/'recommend.json';src.write_text(json.dumps(s,ensure_ascii=False))
            rc,r=cli('recommend',src,'--method',low,'--atlas','--out',saved)
            self.assertEqual(rc,0,r);self.assertEqual(r['results'][0]['status'],'ready',r)
            rc,after=cli('choose',saved,'--number','1','--scene',src);self.assertEqual(rc,0,after)
            rc,out=cli('compile','-','--delivery','--require-coordination',data=after);self.assertEqual(rc,0,out)
            self.assertEqual(after['fields']['layout'],s['fields']['layout'])
            pose=after['fields']['subjects.a.pose']
            self.assertTrue(pose['value'].startswith('半蹲；'))
            self.assertEqual(pose['source'],'intent:literal + method:'+low)
            rc,reapplied=cli('method','apply','-',low,'--subject','a',data=after)
            self.assertEqual(rc,0,reapplied);self.assertEqual(reapplied['fields']['subjects.a.pose'],pose)

    def test_both_hands_recipe_cannot_erase_held_prop(self):
        seated='atl-21-7d6f14ef8165'
        s=self.source('女生坐在地面上，撑透明伞，全身')
        self.assertEqual(s['fields']['subjects.a.action']['value'],'撑透明伞')
        rc,r=cli('recommend','-','--method',seated,'--atlas',data=s)
        self.assertEqual(rc,0,r);self.assertNotEqual(r['results'][0]['status'],'ready')
        self.assertIn('method_pose_hand_conflict',{x['code'] for x in r['results'][0]['reasons']})
        rc,r=cli('method','apply','-',seated,'--subject','a',data=s);self.assertNotEqual(rc,0,r)
        # The corresponding seated pose without held-object demand remains available.
        s=self.source('女生坐在地面上，全身')
        rc,r=cli('recommend','-','--method',seated,'--atlas',data=s)
        self.assertEqual(rc,0,r);self.assertEqual(r['results'][0]['status'],'ready',r)
