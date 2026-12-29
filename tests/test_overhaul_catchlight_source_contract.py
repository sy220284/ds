"""An iris reflection refines a real light and a readable pair of eyes."""
import json
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from ds.methods import render_method
from test_adaptive_parameters import cli

METHOD='atl-24-41addcea8244'


class CatchlightSourceContract(unittest.TestCase):
    def source(self,brief):
        rc,s=cli('create',brief,'--scene-only')
        self.assertEqual(rc,0,s)
        return s

    def report(self,s,params=None):
        with TemporaryDirectory() as folder:
            p=Path(folder);src=p/'scene.json';out=p/'report.json'
            src.write_text(json.dumps(s,ensure_ascii=False))
            args=['recommend',src,'--method',METHOD,'--atlas','--out',out]
            if params is not None:
                f=p/'params.json';f.write_text(json.dumps(params,ensure_ascii=False));args+=['--params',f]
            rc,r=cli(*args);self.assertEqual(rc,0,r)
            complete=json.loads(out.read_text())
            row=complete['results'][0]
            if row['status']!='ready':
                return row,None
            rc,selected=cli('choose',out,'--id',METHOD,'--scene',src)
            self.assertEqual(rc,0,selected)
            rc,compiled=cli('compile','-','--delivery','--require-coordination',data=selected)
            self.assertEqual(rc,0,compiled)
            return row,selected

    def test_outdoor_full_body_does_not_invent_window_or_eye_detail(self):
        s=self.source('女生在海岸灯塔旁全身照，人物为主')
        row,_=self.report(s)
        self.assertNotEqual(row['status'],'ready')
        self.assertTrue(set(x['code'] for x in row['reasons']) & {'method_catchlight_source_required','method_catchlight_receiver_review'})
        rc,out=cli('method','apply','-',METHOD,data=s)
        self.assertNotEqual(rc,0,out)

    def test_close_portrait_without_actual_emitter_shape_not_ready(self):
        s=self.source('女生在窗边，头肩近景，窗光')
        row,_=self.report(s)
        self.assertNotEqual(row['status'],'ready')
        self.assertIn('method_catchlight_source_required',{r['code'] for r in row['reasons']})

    def test_named_window_refines_preserves_original_light_and_goal(self):
        s=self.source('女生在窗边，头肩近景，左侧竖向窄窗的自然光照亮面部')
        row,selected=self.report(s)
        self.assertEqual(row['status'],'ready',row['reasons'])
        self.assertEqual(row['recommended']['parameters']['shape'],'竖向窄窗')
        self.assertEqual(selected['goal'],s['goal'])
        self.assertTrue(selected['fields']['light']['value'].startswith(s['fields']['light']['value']+'；'))
        self.assertIn('主光斑',selected['fields']['light']['value'])
        rc,again=cli('method','apply','-',METHOD,data=selected)
        self.assertEqual(rc,0,again)
        self.assertEqual(again['fields']['light'], selected['fields']['light'])

    def test_explicit_different_shape_not_substituted(self):
        s=self.source('女生在室内，头肩近景，左侧圆形柔光源照亮面部')
        wrong,_=self.report(s,{'shape':'竖向窄窗'})
        self.assertNotEqual(wrong['status'],'ready')
        self.assertIn('method_catchlight_source_required',{r['code'] for r in wrong['reasons']})
        row,selected=self.report(s)
        self.assertEqual(row['status'],'ready',row['reasons'])
        self.assertEqual(row['recommended']['parameters']['shape'],'圆形柔光源')

    def test_closed_eyes_or_one_eye_not_a_pair_even_with_actual_source(self):
        s=self.source('女生在窗边，头肩近景，左侧竖向窄窗的自然光照亮面部')
        closed=deepcopy(s)
        closed['fields']['subjects.a.expression']={'status':'specified','value':'闭眼'}
        row,_=self.report(closed)
        self.assertNotEqual(row['status'],'ready')
        one=deepcopy(s)
        one['fields']['framing']={'status':'specified','value':{'shot':'headshot','excluded':['subjects.a.right_eye']}}
        row,_=self.report(one)
        self.assertNotEqual(row['status'],'ready')

    def test_persisted_exact_recipe_cannot_supply_its_own_source(self):
        s=self.source('女生在海边，头肩近景')
        s['fields']['light']={'status':'specified','value':render_method(METHOD)['instruction'],'source':'method:'+METHOD}
        rc,out=cli('compile','-','--delivery','--require-coordination',data=s)
        self.assertNotEqual(rc,0,out)
        self.assertIn('method_catchlight_source_required',{r['code'] for r in out['issues']})

    def test_typed_key_rig_is_preserved_when_light_detail_selected(self):
        s=self.source('女生在室内，头肩近景')
        rig={'lights':[{'id':'main','role':'key','target':{'kind':'subject','id':'a'},'azimuth_deg':-25,'elevation_deg':20,'label':'圆形柔光源','modifier':'softbox'}],'description':'主光塑造面部，保留暗侧过渡'}
        s['fields']['light']={'status':'specified','value':rig,'source':'author'}
        row,selected=self.report(s)
        self.assertEqual(row['status'],'ready',row['reasons'])
        self.assertEqual(row['recommended']['parameters']['shape'],'圆形柔光源')
        self.assertEqual(selected['fields']['light']['value']['lights'],rig['lights'])
        self.assertTrue(selected['fields']['light']['value']['description'].startswith(rig['description']+'；'))

    def test_direction_and_source_exclusion_are_not_swapped(self):
        s=self.source('女生在窗边，头肩近景，右侧竖向窄窗的自然光照亮面部')
        wrong,_=self.report(s,{'position':'虹膜左上方','shape':'竖向窄窗'})
        self.assertNotEqual(wrong['status'],'ready')
        self.assertIn('method_catchlight_direction_conflict',{r['code'] for r in wrong['reasons']})
        row,selected=self.report(s)
        self.assertEqual(row['status'],'ready',row['reasons'])
        self.assertEqual(row['recommended']['parameters']['position'],'虹膜右上方')
        selected['fields']['negative']={'status':'specified','value':'不要竖向窄窗'}
        rc,result=cli('compile','-','--delivery','--require-coordination',data=selected)
        self.assertNotEqual(rc,0,result)
        self.assertIn('method_catchlight_source_required',{r['code'] for r in result['issues']})

    def test_primary_light_excludes_face_even_when_shape_exists(self):
        s=self.source('女生在窗边，头肩近景')
        s['fields']['light']={'status':'specified','value':'左侧竖向窄窗是主光；主光只照背景','source':'author'}
        row,_=self.report(s)
        self.assertNotEqual(row['status'],'ready')
        self.assertIn('method_catchlight_receiver_review',{r['code'] for r in row['reasons']})

    def test_secondary_reflections_require_actual_weaker_lights(self):
        s=self.source('女生在室内，头肩近景')
        rig={'lights':[{'id':'key','role':'key','target':{'kind':'subject','id':'a'},'azimuth_deg':-25,'elevation_deg':20,'label':'圆形柔光源','modifier':'softbox','relative_ev':0}],'reference_light':'key'}
        s['fields']['light']={'status':'specified','value':rig,'source':'author'}
        params={'shape':'圆形柔光源','secondary':1}
        row,_=self.report(s,params)
        self.assertNotEqual(row['status'],'ready')
        self.assertIn('method_catchlight_secondary_required',{r['code'] for r in row['reasons']})
        rig['lights'].append({'id':'fill','role':'fill','target':{'kind':'subject','id':'a'},'azimuth_deg':25,'elevation_deg':15,'label':'小型补光','relative_ev':-2})
        row,selected=self.report(s,params)
        self.assertEqual(row['status'],'ready',row['reasons'])
        self.assertEqual(selected['fields']['light']['value']['lights'],rig['lights'])

    def test_method_only_prefix_is_not_independent_source(self):
        s=self.source('女生在海边，头肩近景')
        s['fields']['light']={'status':'specified','value':'左侧竖向窄窗主光照亮面部；'+render_method(METHOD)['instruction'],'source':'method:'+METHOD}
        rc,out=cli('compile','-','--delivery','--require-coordination',data=s)
        self.assertNotEqual(rc,0,out)
        self.assertIn('method_catchlight_recipe_review_required',{i['code'] for i in out['issues']})

    def test_default_reflection_width_professional_but_explicit_number_and_zero_preserved(self):
        from ds.method_parameter_receipts import trusted_method_parameter_sources
        s=self.source('女生在窗边，头肩近景，左侧竖向窄窗的自然光照亮面部')
        _,selected=self.report(s)
        rc,compiled=cli('compile','-','--delivery','--require-coordination',data=selected)
        self.assertEqual(rc,0,compiled)
        self.assertNotIn('15%',compiled['prompt'])
        self.assertNotIn('0个',compiled['prompt'])
        self.assertIn('不添加次光斑',compiled['prompt'])
        self.assertIn(s['fields']['light']['value'],compiled['prompt'])
        origins=trusted_method_parameter_sources(selected,'light')
        self.assertEqual(origins['footprint'],'catalog_default')
        self.assertEqual(origins['secondary'],'catalog_default')
        _,explicit=self.report(s,{'footprint':15})
        rc,compiled=cli('compile','-','--delivery','--require-coordination',data=explicit)
        self.assertEqual(rc,0,compiled)
        self.assertIn('15%',compiled['prompt'])
        self.assertNotIn('0个',compiled['prompt'])
        rc,replayed=cli('method','apply','-',METHOD,data=explicit)
        self.assertEqual(rc,0,replayed)
        self.assertEqual(trusted_method_parameter_sources(replayed,'light')['footprint'],'explicit')
