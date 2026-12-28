"""A registered asymmetrical composition must agree with actual visible layout."""
import json
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from test_adaptive_parameters import cli

BALANCE='atl-23-725c9f8d4f6d'

class CounterweightGeometryTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory(); self.addCleanup(self.folder.cleanup)
        self.root=Path(self.folder.name)
        rc,self.scene=cli('create','女生在海岸灯塔旁全身照，人物为主','--scene-only')
        self.assertEqual(rc,0,self.scene)
        self.src=self.root/'scene.json';self.src.write_text(json.dumps(self.scene,ensure_ascii=False))
        self.anchors={a['id']:a for a in self.scene['fields']['layout']['value']['anchors']}

    def recommend(self, params=None):
        report=self.root/f'report-{len(list(self.root.glob("report-*.json")))}.json'
        args=['recommend',self.src,'--method',BALANCE,'--atlas','--out',report]
        if params is not None:
            p=self.root/'params.json';p.write_text(json.dumps(params,ensure_ascii=False));args+=['--params',p]
        rc,summary=cli(*args);self.assertEqual(rc,0,summary)
        return json.loads(report.read_text()),report

    def test_real_geometry_supplies_existing_roles_and_adaptive_size(self):
        report,path=self.recommend();r=report['results'][0]
        self.assertEqual(r['status'],'ready',r['reasons'])
        params=r['recommended']['parameters']
        self.assertEqual(params['mass'],'anchor:figure')
        self.assertEqual(params['counter'],'anchor:landmark')
        self.assertAlmostEqual(params['size'],100*self.anchors['landmark']['box'][2],delta=.5)
        self.assertEqual(r['recommended']['sources']['size'],'scene_derived_geometry')
        self.assertEqual(report['parameters']['size']['range']['min'],params['size'])
        self.assertEqual(report['parameters']['size']['range']['max'],params['size'])
        rc,after=cli('choose',path,'--number','1','--scene',self.src);self.assertEqual(rc,0,after)
        self.assertEqual(after['fields']['layout'],self.scene['fields']['layout'])
        self.assertEqual(after['fields']['framing'],self.scene['fields']['framing'])
        self.assertEqual(after['fields']['aspect_ratio'],self.scene['fields']['aspect_ratio'])
        rc,compiled=cli('compile','-','--delivery','--require-coordination',data=after);self.assertEqual(rc,0,compiled)
        self.assertIn('灯塔',compiled['prompt']);self.assertNotIn('anchor:landmark',compiled['prompt'])
        self.assertNotIn('雕塑',compiled['prompt']);self.assertNotIn('小旗',compiled['prompt'])
        self.assertIn('配重保持既有较小轮廓与占比',compiled['prompt'])
        self.assertNotIn(f'小砝码宽度约占画面 {params["size"]}%',compiled['prompt'])
        self.assertIn('anchor:landmark',after['fields']['composition']['value'])

    def test_conflicting_size_role_and_nonexistent_objects_never_ready(self):
        for params in ({'mass':'人物全身','counter':'灯塔','size':7},
                       {'mass':'灯塔','counter':'人物全身','size':7},
                       {'mass':'左下的深色雕塑','counter':'右上孤立的橙色小旗','size':7}):
            with self.subTest(params=params):
                r,path=self.recommend(params)
                self.assertNotEqual(r['results'][0]['status'],'ready',r['results'][0])
                rc,after=cli('choose',path,'--number','1','--scene',self.src);self.assertNotEqual(rc,0,after)

    def test_direct_apply_and_strict_compile_cannot_bypass_actual_geometry(self):
        from ds.methods import render_method
        wrong={'mass':'人物全身','counter':'灯塔','size':7}
        p=self.root/'wrong.json';p.write_text(json.dumps(wrong,ensure_ascii=False))
        rc,result=cli('method','apply',self.src,BALANCE,'--params',p)
        self.assertNotEqual(rc,0,result);self.assertEqual(result['error']['code'],'COUNTERWEIGHT_WIDTH_CONFLICT')
        corrupted=deepcopy(self.scene)
        corrupted['fields']['composition']={'status':'specified','source':'method:'+BALANCE,'value':render_method(BALANCE,wrong)['instruction']}
        rc,result=cli('compile','-','--delivery','--require-coordination',data=corrupted)
        self.assertNotEqual(rc,0,result)
        self.assertIn('COUNTERWEIGHT_WIDTH_CONFLICT',{x['code'] for x in result['issues']})
        width=round(self.anchors['landmark']['box'][2]*100)
        p.write_text(json.dumps({**wrong,'size':width},ensure_ascii=False))
        rc,after=cli('method','apply',self.src,BALANCE,'--params',p);self.assertEqual(rc,0,after)
        self.assertIn('anchor:landmark',after['fields']['composition']['value'])
        for edit in ('width','identity'):
            with self.subTest(edit=edit):
                stale=deepcopy(after);l=stale['fields']['layout']['value'];a=next(x for x in l['anchors'] if x['id']=='landmark')
                if edit=='width':a['box'][2]*=.75
                else:
                    a['id']='another-landmark';l['attention']=['figure','another-landmark']
                    l['relations']=[{'kind':'no_overlap','a':'figure','b':'another-landmark'}]
                rc,rejected=cli('compile','-','--delivery','--require-coordination',data=stale)
                self.assertNotEqual(rc,0,rejected)
                codes={x['code'] for x in rejected['issues']}
                self.assertIn('COUNTERWEIGHT_WIDTH_CONFLICT' if edit=='width' else 'ATLAS_VISIBLE_BINDING_REQUIRED',codes)

    def test_no_guess_between_two_viable_existing_secondary_anchors(self):
        s=deepcopy(self.scene);l=s['fields']['layout']['value']
        l['anchors'].append({'id':'secondary','label':'海岸岩石','box':[.04,.70,.12,.14],'role':'环境与空间锚点','layer':'background','keep':True})
        self.src.write_text(json.dumps(s,ensure_ascii=False))
        report,_=self.recommend()
        self.assertNotEqual(report['results'][0]['status'],'ready')
        chosen,path=self.recommend({'counter':'anchor:landmark'})
        self.assertEqual(chosen['results'][0]['status'],'ready',chosen['results'][0]['reasons'])
        self.assertEqual(chosen['results'][0]['recommended']['parameters']['counter'],'anchor:landmark')
        locked=deepcopy(self.scene);locked['fields']['composition']['locked']=True
        self.src.write_text(json.dumps(locked,ensure_ascii=False));r,_=self.recommend()
        self.assertNotEqual(r['results'][0]['status'],'ready')

    def test_declared_visual_duty_is_shared_first_read_without_attention(self):
        from ds.adaptive_bindings import counterweight_hints, counterweight_evidence
        s=deepcopy(self.scene)
        s['goal']='女生在海岸灯塔旁全身照'
        s['fields']['layout']['value'].pop('attention')
        s['fields']['scene']['value']={'description':'在海岸灯塔旁','controls':{'element_duties':[
          {'anchor':'figure','role':'primary','reason':'人物是首读'}, {'anchor':'landmark','role':'support','reason':'地标衬托人物'}]}}
        hints=counterweight_hints(s,{})
        self.assertEqual(hints['mass'],'anchor:figure');self.assertEqual(hints['counter'],'anchor:landmark')
        blockers,_=counterweight_evidence(s,{'mass':'anchor:landmark','counter':'anchor:figure','size':60})
        self.assertIn('COUNTERWEIGHT_PRIORITY_CONFLICT',{b['code'] for b in blockers})

    def test_raw_counterweight_recipe_without_replay_source_fails_closed(self):
        from ds.methods import render_method
        s=deepcopy(self.scene)
        params={'mass':'anchor:figure','counter':'anchor:landmark','size':26}
        text=render_method(BALANCE,params)['instruction']
        for row in ({'value':text,'status':'specified'},
                    {'value':text.replace('在对侧','在同一侧'),'status':'specified','source':'method:'+BALANCE}):
            s['fields']['composition']=row
            rc,r=cli('compile','-','--delivery','--require-coordination',data=s)
            self.assertNotEqual(rc,0,r)
            self.assertIn('COUNTERWEIGHT_REFERENCE_SOURCE_REQUIRED',{x['code'] for x in r['issues']})

    def test_invalid_source_returns_diagnostic_not_geometry_lookup_exception(self):
        rc,r=cli('recommend','-','--method',BALANCE,'--atlas',data={'profile':'product'})
        self.assertEqual(rc,0,r);self.assertEqual(r['status'],'disabled');self.assertTrue(r['reasons'])
