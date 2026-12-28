"""Choosing a recommended default does not turn it into an exact author number."""
import json
from pathlib import Path
import tempfile
import unittest

from ds.method_parameter_receipts import trusted_method_parameter_sources
from test_adaptive_parameters import cli

LIGHT='atl-05-64180b8145da'
STANCE='atl-15-cb4cb8001760'
LOW='atl-21-03525b87cb96'

class RecommendedParameterProvenance(unittest.TestCase):
    def selected(self,brief,identity,params=None,scheme=False):
        rc,source=cli('create',brief,'--scene-only');self.assertEqual(rc,0,source)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);src=p/'source.json';report=p/'report.json';src.write_text(json.dumps(source,ensure_ascii=False))
            if scheme:
                f=p/'selection.json';f.write_text(json.dumps({'selections':[{'id':identity,**({'params':params} if params is not None else {})}]}))
                args=['--selections',f]
            else:
                args=['--method',identity]
                if params is not None:
                    f=p/'params.json';f.write_text(json.dumps(params));args.extend(['--params',f])
            rc,r=cli('recommend',src,*args,'--atlas','--out',report);self.assertEqual(rc,0,r)
            self.assertEqual(r['results'][0]['status'],'ready',r['results'][0]['reasons'])
            rc,out=cli('choose',report,'--id',identity,'--scene',src);self.assertEqual(rc,0,out)
            rc,compiled=cli('compile','-','--delivery','--require-coordination',data=out);self.assertEqual(rc,0,compiled)
            return source,out,compiled['prompt']

    def test_exact_and_scheme_light_replay_retains_catalog_default_intent(self):
        brief='女生在海岸灯塔旁全身照，人物为主'
        for scheme in (False,True):
            with self.subTest(scheme=scheme):
                _,out,prompt=self.selected(brief,LIGHT,scheme=scheme)
                origins=trusted_method_parameter_sources(out,'light')
                self.assertTrue(origins)
                for k in ('height_deg','off_axis_deg','source_span_deg'):
                    self.assertEqual(origins[k],'catalog_default')
                self.assertIn('正面柔光',prompt)
                self.assertNotIn('偏离镜头轴6°',prompt)
                self.assertNotIn('上抬18°',prompt)
                self.assertNotIn('张开42°',prompt)
                self.assertIn('6°',out['fields']['light']['value'])

    def test_explicit_value_equal_to_default_is_not_softened(self):
        _,out,prompt=self.selected('女生在海岸灯塔旁全身照，人物为主',LIGHT,{'off_axis_deg':6})
        self.assertEqual(trusted_method_parameter_sources(out,'light')['off_axis_deg'],'explicit')
        self.assertIn('偏离镜头轴6°',prompt)

    def test_pose_default_uses_visible_professional_relationships(self):
        _,out,prompt=self.selected('女生在海岸灯塔旁全身照，人物为主',STANCE)
        pose=out['fields']['subjects.a.pose']
        self.assertIn('72%',pose['value'])
        self.assertIn('12°',pose['value'])
        self.assertIn('对立式站姿',prompt)
        self.assertNotIn('72%',prompt)
        self.assertNotIn('12°',prompt)
        self.assertIn('承重',prompt)
        self.assertIn('肩线',prompt)

    def test_literal_pose_prefix_kept_and_only_registered_default_projected(self):
        source,out,prompt=self.selected('女生在花园半蹲，全身',LOW)
        pose=out['fields']['subjects.a.pose']
        self.assertTrue(pose['value'].startswith(source['fields']['subjects.a.pose']['value']+'；'))
        self.assertIn('18°',pose['value'])
        self.assertIn('半蹲',prompt)
        self.assertNotIn('18°',prompt)
        self.assertIn('重心',prompt)
        self.assertEqual(trusted_method_parameter_sources(out,'subjects.a.pose')['torso_pitch_deg'],'catalog_default')

    def test_literal_pose_receipt_does_not_authorize_stale_lock_or_explicit_number(self):
        from copy import deepcopy
        from ds.method_parameter_receipts import KEY
        brief='女生在花园半蹲，全身'
        _,out,_=self.selected(brief,LOW)
        path='subjects.a.pose'
        for mutation in ('no_receipt','lock','edited'):
            with self.subTest(mutation=mutation):
                changed=deepcopy(out)
                if mutation=='no_receipt':
                    changed['provenance'].pop(KEY)
                elif mutation=='lock':
                    changed['fields'][path]['locked']=True
                else:
                    changed['fields'][path]['value']=changed['fields'][path]['value'].replace('半蹲；','原文作者半蹲；',1)
                self.assertIsNone(trusted_method_parameter_sources(changed,path))
                if mutation!='edited':
                    rc,result=cli('compile','-','--delivery','--require-coordination',data=changed)
                    self.assertEqual(rc,0,result);self.assertIn('18°',result['prompt'])
        _,explicit,prompt=self.selected(brief,LOW,{'torso_pitch_deg':18})
        self.assertEqual(trusted_method_parameter_sources(explicit,path)['torso_pitch_deg'],'explicit')
        self.assertIn('18°',prompt)
