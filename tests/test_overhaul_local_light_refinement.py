"""Explicit catalogue examples are choices, not actual light-role evidence."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from copy import deepcopy

from ds.methods import render_method
from test_adaptive_parameters import cli

FILL='atl-24-45661931616b'
REFLECT='atl-24-834333d32ac5'
SHADOW='atl-24-cd2c94e41883'
HOTSPOT='atl-23-805cfd83f42f'

class LocalLightRefinement(unittest.TestCase):
    def source(self,brief):
        rc,s=cli('create',brief,'--scene-only');self.assertEqual(rc,0,s);return s

    def row(self,s,mid,params=None):
        with TemporaryDirectory() as f:
            p=Path(f);src=p/'scene.json';src.write_text(json.dumps(s,ensure_ascii=False))
            pp=p/'params.json';pp.write_text(json.dumps(params or render_method(mid)['parameters'],ensure_ascii=False))
            saved=p/'report.json';rc,r=cli('recommend',src,'--method',mid,'--params',pp,'--atlas','--out',saved)
            self.assertEqual(rc,0,r);row=json.loads(saved.read_text())['results'][0]
            if row['status']!='ready':return row,None
            rc,out=cli('choose',saved,'--id',mid,'--scene',src);self.assertEqual(rc,0,out)
            rc,prompt=cli('compile','-','--delivery','--require-coordination',data=out);self.assertEqual(rc,0,prompt)
            return row,out

    def test_explicit_default_examples_cannot_create_new_prop_or_light(self):
        s=self.source('女生在海岸灯塔旁全身照，人物为主')
        for mid in (FILL,REFLECT,SHADOW,HOTSPOT):
            with self.subTest(id=mid):
                row,_=self.row(s,mid)
                self.assertNotEqual(row['status'],'ready')
                self.assertTrue(any(x['code'].startswith('method_light_') for x in row['reasons']),row['reasons'])
                rc,r=cli('method','apply','-',mid,data=s)
                self.assertNotEqual(rc,0,r)
                stale=deepcopy(s)
                stale['fields']['light']={'status':'specified','source':'method:'+mid,'value':render_method(mid)['instruction']}
                rc,r=cli('compile','-','--delivery','--require-coordination',data=stale)
                self.assertNotEqual(rc,0,r)

    def test_real_shadow_relationship_retains_primary_light(self):
        s=self.source('女生在室内，半身')
        s['fields']['light']={'status':'specified','source':'author','value':'主光照亮人物；纸板小窗向浅灰墙投下的影；从画面下方向上方，投影物离受影面越来越远'}
        s['fields']['scene']['value']='室内纸板小窗与浅灰墙'
        row,after=self.row(s,SHADOW)
        self.assertEqual(row['status'],'ready',row['reasons'])
        self.assertTrue(after['fields']['light']['value'].startswith(s['fields']['light']['value']+'；'))

    def test_actual_reflecting_surface_and_receiving_relationship_retained(self):
        s=self.source('女生在窗边，半身')
        s['fields']['scene']['value']='窗边浅木台面'
        s['fields']['light']={'status':'specified','source':'author','value':'浅木台面的微暖漫反射落在下颌和靠近台面的袖底，眼白和远离台面的额头保留原本色相'}
        row,after=self.row(s,REFLECT)
        self.assertEqual(row['status'],'ready',row['reasons'])
        self.assertTrue(after['fields']['light']['value'].startswith(s['fields']['light']['value']+'；'))

    def test_known_typed_fill_and_visible_face_retains_actual_rig(self):
        s=self.source('女生在室内，头肩近景')
        rig={'lights':[{'id':'key','role':'key','target':{'kind':'subject','id':'a'},'azimuth_deg':-25,'elevation_deg':20,'label':'主光','relative_ev':0},
                       {'id':'fill','role':'fill','target':{'kind':'subject','id':'a'},'azimuth_deg':0,'elevation_deg':-10,'label':'低位柔反射','modifier':'bounce','relative_ev':-1.5}],'reference_light':'key','description':'人物两侧面颊受光不同，保留下颌暗部'}
        s['fields']['light']={'status':'specified','value':rig,'source':'author'}
        params={**render_method(FILL)['parameters'],'shadow_detail':'下颌暗部'}
        row,after=self.row(s,FILL,params)
        self.assertEqual(row['status'],'ready',row['reasons'])
        self.assertEqual(after['fields']['light']['value']['lights'],rig['lights'])

    def test_product_and_actual_background_hotspot_preserve_normal_exposure(self):
        s=json.loads((Path(__file__).resolve().parents[1]/'examples/03-product.json').read_text())
        s['fields']['scene']['value']='灰色拍摄台，后方玻璃板，挡板'
        s['fields']['light']={'status':'specified','source':'author','value':'左上方大面积柔光照亮陶杯，后方反射在玻璃的白块；挡板'}
        params={**render_method(HOTSPOT)['parameters'],'subject':s['fields']['product']['value']}
        row,after=self.row(s,HOTSPOT,params)
        self.assertEqual(row['status'],'ready',row['reasons'])
        self.assertTrue(after['fields']['light']['value'].startswith(s['fields']['light']['value']+'；'))

    def test_two_compatible_light_details_share_original_source_without_self_proof(self):
        from ds.local_light_refinement import split_light
        from ds.catchlight_contract import CATCHLIGHT
        s=self.source('女生在窗边，头肩近景，左侧竖向窄窗的自然光照亮面部')
        s['fields']['scene']['value']='窗边浅木台面'
        s['fields']['light']['value']+='；浅木台面的微暖漫反射落在下颌和靠近台面的袖底，眼白和远离台面的额头保留原本色相'
        row,first=self.row(s,CATCHLIGHT)
        self.assertEqual(row['status'],'ready',row['reasons'])
        row,combined=self.row(first,REFLECT)
        self.assertEqual(row['status'],'ready',row['reasons'])
        base,tags,details=split_light(combined['fields']['light'])
        self.assertEqual(base,s['fields']['light']['value'])
        self.assertEqual([d[0] for d in details],[CATCHLIGHT,REFLECT])
        combined['fields']['negative']={'status':'specified','value':'不要竖向窄窗'}
        rc,out=cli('compile','-','--delivery','--require-coordination',data=combined)
        self.assertNotEqual(rc,0,out)
        self.assertIn('method_catchlight_source_required',{i['code'] for i in out['issues']})

    def test_hotspot_adjacent_finite_parameter_exact_roundtrip(self):
        from ds.linked_method_contract import _matches
        from ds.methods import _get
        for approach in _get(HOTSPOT)['params']['approach']['choices']:
            r=render_method(HOTSPOT,{'approach':approach,'hotspot':'玻璃上的白块'})
            matches,complete=_matches(HOTSPOT,r['instruction'],parameters=True)
            self.assertTrue(complete)
            self.assertEqual(len(matches),1)
            self.assertEqual(matches[0][2],r['parameters'])
