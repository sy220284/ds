"""Source-qualified methods must enter the same visual intent constraints as prose."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from ds.methods import render_method
from test_adaptive_parameters import cli

SILHOUETTE="atl-05-e7e9ee49d08d"
FRONT="atl-05-64180b8145da"
REMBRANDT="atl-05-c808a8a8d8cf"
BUTTERFLY="atl-05-1d520a8d7878"


class LightRoleClosure(unittest.TestCase):
    def source(self,text):
        rc,s=cli('create',text,'--scene-only')
        self.assertEqual(rc,0,s)
        return s

    def persisted(self,s,mid):
        scene=deepcopy(s)
        scene['fields']['light']={'status':'specified','source':'method:'+mid,'value':render_method(mid)['instruction']}
        return scene

    def assert_blocked(self,s):
        rc,out=cli('compile','-','--delivery','--require-coordination',data=s)
        self.assertNotEqual(rc,0,out.get('prompt',out.get('error')))
        self.assertTrue(any(r['code'] in ('REGISTERED_LIGHT_ROLE_CONFLICT','METHOD_SINGLE_FRAME_PRIMARY_CONFLICT','GOAL_LITERAL_CONFLICT','REGISTERED_KEY_POSITION_CONFLICT') and r['path'] in ('light','fields.light') for r in out['issues']),out['issues'])

    def test_face_focus_cannot_be_silhouetted(self):
        s=self.source('女生在花店半身人像，面部是最清晰的区域')
        rc,out=cli('method','apply','-',SILHOUETTE,data=s)
        self.assertNotEqual(rc,0,out.get('error'))
        self.assert_blocked(self.persisted(s,SILHOUETTE))

    def test_primary_receiver_exclusion_survives_exact_recipe(self):
        s=self.source('女生在室内，半身，主光只照背景')
        self.assert_blocked(self.persisted(s,FRONT))

    def test_named_face_shaping_needs_actual_visible_face(self):
        s=self.source('女生在室内，背对镜头')
        for mid in (REMBRANDT,BUTTERFLY):
            with self.subTest(method=mid):
                self.assert_blocked(self.persisted(s,mid))

    def test_direct_face_light_conflicts_with_dark_silhouette(self):
        s=self.source('女生在室内，半身，主光照亮面部')
        self.assert_blocked(self.persisted(s,SILHOUETTE))

    def test_two_registered_primary_lights_share_same_owner(self):
        s=self.source('女生在窗边，半身')
        light=s['fields']['light']={'status':'specified','source':'method:'+FRONT+' + method:'+SILHOUETTE,
            'value':render_method(FRONT)['instruction']+'；'+render_method(SILHOUETTE)['instruction']}
        self.assert_blocked(s)

    def test_broad_recommendation_does_not_offer_dark_face_as_ordinary_portrait_default(self):
        s=self.source('花店里女生半身人像')
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/'scene.json';src.write_text(json.dumps(s,ensure_ascii=False))
            rc,out=cli('recommend',src,'--dimension','light','--atlas','--limit','12')
            self.assertEqual(rc,0,out)
            rows=[r for r in out['results']+out['disabled'] if r['id']==SILHOUETTE]
            self.assertEqual(len(rows),1)
            self.assertNotEqual(rows[0]['status'],'ready')
            self.assertIn('ATLAS_LIGHT_ROLE_REVIEW',{r['code'] for r in rows[0]['reasons']})
            rc,explicit=cli('recommend',src,'--method',SILHOUETTE,'--atlas')
            self.assertEqual(rc,0,explicit)
            self.assertEqual(explicit['status'],'ready',explicit['reasons'])

    def test_explicit_deliberate_silhouette_not_banned(self):
        # Deliberate selection with no incompatible author fact remains legal.
        s=self.source('女生在海边，全身')
        rc,out=cli('method','apply','-',SILHOUETTE,data=s)
        self.assertEqual(rc,0,out)
        rc,prompt=cli('compile','-','--delivery','--require-coordination',data=out)
        self.assertEqual(rc,0,prompt)

    def test_broad_frontal_light_preserves_specific_landmark_and_structure_lighting(self):
        for brief in ('女生在海岸灯塔旁全身照，人物为主','女生站在海滨石质旋梯上回望，人物为主，全身'):
            with self.subTest(brief=brief), TemporaryDirectory() as tmp:
                s=self.source(brief)
                src=Path(tmp)/'scene.json';src.write_text(json.dumps(s,ensure_ascii=False))
                rc,out=cli('recommend',src,'--dimension','light','--atlas','--limit','12')
                self.assertEqual(rc,0,out)
                row=next(r for r in out['results']+out['disabled'] if r['id']==FRONT)
                self.assertNotEqual(row['status'],'ready')
                reason=next(r for r in row['reasons'] if r['code']=='ATLAS_LIGHT_ROLE_REVIEW')
                self.assertEqual(reason['current_light'],s['fields']['light']['value'])
                rc,explicit=cli('recommend',src,'--method',FRONT,'--atlas')
                self.assertEqual(rc,0,explicit)
                self.assertEqual(explicit['status'],'ready',explicit['reasons'])

    def test_explicit_exclusion_cannot_be_overridden_by_registered_light(self):
        s=self.source('女生在海边，全身，不要剪影')
        self.assert_blocked(self.persisted(s,SILHOUETTE))
        rc,out=cli('method','apply','-',SILHOUETTE,data=s)
        self.assertNotEqual(rc,0,out.get('error'))

    def test_parameter_search_does_not_retry_proven_author_light_role_conflict(self):
        for brief,mid in (('女生在花店半身人像，面部是最清晰的区域',SILHOUETTE),
                          ('女生在室内，背对镜头',REMBRANDT)):
            with self.subTest(brief=brief),TemporaryDirectory() as tmp:
                s=self.source(brief)
                p=Path(tmp)/'scene.json';p.write_text(json.dumps(s,ensure_ascii=False))
                rc,r=cli('recommend',p,'--method',mid,'--atlas')
                self.assertEqual(rc,0,r)
                self.assertEqual(r['status'],'disabled',r['reasons'])
                self.assertIn('REGISTERED_LIGHT_ROLE_CONFLICT',{x['code'] for x in r['reasons']})
                self.assertLessEqual(r['search']['complete_attempts'],1)

    def test_source_qualified_primary_direction_cannot_override_authored_axis(self):
        for method in (REMBRANDT, 'atl-05-6abebc6447ca'):
            for claim in ('主光来自右侧','主光从右侧照射面部','右侧光'):
                with self.subTest(method=method,claim=claim):
                    s=self.source('女生在摄影棚，半身，'+claim)
                    # Keep the original literal too: append may not bypass it.
                    rc,result=cli('method','apply','-',method,'--append',data=s)
                    self.assertNotEqual(rc,0,result.get('fields',{}).get('light'))
                    self.assert_blocked(self.persisted(s,method))
        # The same left-side physical direction is legal, and the auxiliary
        # light is not a second principal light on the same axis.
        for brief in ('女生在摄影棚，半身，主光来自左侧',
                      '女生在摄影棚，半身，补光来自右侧'):
            with self.subTest(brief=brief):
                s=self.source(brief)
                rc,result=cli('method','apply','-',REMBRANDT,'--append',data=s)
                self.assertEqual(rc,0,result)
                rc,prompt=cli('compile','-','--delivery','--require-coordination',data=result)
                self.assertEqual(rc,0,prompt)

    def test_distinct_registered_primary_positions_cannot_share_one_key(self):
        s=self.source('女生在摄影棚，半身')
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/'scene.json'; source.write_text(json.dumps(s,ensure_ascii=False))
            for params in ({'key_side':'画面右侧'},{'azimuth_deg':65},{'elevation_deg':42}):
                with self.subTest(params=params):
                    left=self.persisted(s,REMBRANDT)
                    param=root/'params.json'; param.write_text(json.dumps(params,ensure_ascii=False))
                    rc,result=cli('method','apply','-',REMBRANDT,'--append','--params',param,data=left)
                    self.assertNotEqual(rc,0,result.get('fields',{}).get('light'))
                    old=deepcopy(left)
                    old['fields']['light']['source']+=' + method:'+REMBRANDT
                    old['fields']['light']['value']+='；'+render_method(REMBRANDT,params)['instruction']
                    self.assert_blocked(old)
                    selection=root/'selection.json'
                    selection.write_text(json.dumps({'selections':[{'id':REMBRANDT},
                        {'id':REMBRANDT,'params':params,'append':True}]},ensure_ascii=False))
                    rc,report=cli('recommend',source,'--selections',selection,'--atlas')
                    self.assertEqual(rc,0,report)
                    self.assertNotEqual(report['status'],'ready',report)
            duplicate=self.persisted(s,REMBRANDT)
            rc,out=cli('method','apply','-',REMBRANDT,'--append',data=duplicate)
            self.assertEqual(rc,0,out)
            self.assertEqual(out['fields']['light'],duplicate['fields']['light'])

    def test_quoted_or_unbound_recipe_does_not_claim_current_key_position(self):
        s=self.source('女生在摄影棚，半身，主光来自右侧')
        recipe=render_method(REMBRANDT)['instruction']
        for source,value in (('author','布光示例：“'+recipe+'”'),
                             ('method:'+REMBRANDT,'布光示例：“'+recipe+'”')):
            with self.subTest(source=source):
                current=deepcopy(s)
                current['fields']['light']={'status':'specified','source':source,'value':value+'；主光来自右侧'}
                rc,out=cli('compile','-','--delivery','--require-coordination',data=current)
                self.assertEqual(rc,0,out.get('issues',out))

    def test_unbound_primary_side_recommendation_uses_author_axis_before_search(self):
        s=self.source('女生在摄影棚，半身，主光来自右侧')
        with TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'scene.json';sel=root/'selection.json'
            src.write_text(json.dumps(s,ensure_ascii=False))
            sel.write_text(json.dumps({'selections':[{'id':REMBRANDT,'append':True}]}))
            rc,r=cli('recommend',src,'--selections',sel,'--atlas')
            self.assertEqual(rc,0,r)
            self.assertEqual(r['status'],'ready',r['reasons'])
            self.assertEqual(r['recommended']['selection']['selections'][0]['params']['key_side'],'画面右侧')
            p=root/'report.json';p.write_text(json.dumps(r,ensure_ascii=False))
            rc,chosen=cli('choose',p,'--number','1','--scene',src)
            self.assertEqual(rc,0,chosen)
            rc,out=cli('compile','-','--delivery','--require-coordination',data=chosen)
            self.assertEqual(rc,0,out)
            self.assertIn('画面右侧',out['prompt'])
