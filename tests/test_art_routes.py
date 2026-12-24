"""Scene-bound reusable routes: actual CLI preview, replay, and guardrails."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
PRODUCT='single-product-readable-contact'
SPACE='empty-space-reading-path'
PORTRAIT='single-portrait-visible-action'
CONTACT='atl-08-c4b660dbe054'
APERTURE='atl-25-12643494021f'
BALANCE='atl-23-725c9f8d4f6d'
FOCUS='atl-24-0ecf5009b206'
LINES='atl-04-05aa77ec19ba'
LAYERS='atl-08-b9848fbb764d'
THIRDS='atl-04-cf9e3946d821'


def cli(*args,data=None):
    p=subprocess.run([sys.executable,'-m','ds',*map(str,args),'--json'],cwd=ROOT,
                     input=json.dumps(data,ensure_ascii=False) if data is not None else None,
                     text=True,capture_output=True)
    return p.returncode,json.loads(p.stdout)


def fixture(name):
    return json.loads((ROOT/'examples'/name).read_text())


def text(value):
    return {'text':value,'confirmed':True}


def ref(value):
    return {'ref':value}


def archive(id):
    tasks=json.loads((ROOT/'evaluation/blind-review/tasks.json').read_text())['tasks']
    s=deepcopy(next(t['scene'] for t in tasks if t['id']==id))
    # Shared documented fixture repair only: archive remains untouched.
    if id=='S2':s['fields']['layout']['value']['anchors'][2]['box']=[.08,.31,.84,.31]
    elif id=='R1':s['fields']['layout']['value']['reserved'][0]['box']=[.76,.16,.16,.53]
    return s


def wind():
    scene=fixture('00-portrait-single.json')
    scene['goal']='20岁女性在雨后屋顶收白衬衫，风把衬衫吹向脸，她一手抓布缘、另一手挡脸并自然回头笑。'
    vals={'scene':'湿润屋顶，一条晾衣绳和一件白衬衫，远处低矮屋顶',
          'composition':'人物居左，白衬衫的布缘向脸移动，留出眼手动线',
          'framing':'竖幅中景，脸、两手和衬衫的联系完整',
          'subjects.a.appearance':'20岁女性','subjects.a.hair':'披肩散发，发丝随风',
          'subjects.a.clothing':'淡黄色针织毛衣、白裙',
          'subjects.a.pose':'右手抓白衬衫布边，左手挡吹来的布缘，身体自然回头',
          'subjects.a.expression':'自然回头笑','subjects.a.gaze':{'target':'被风吹来的白衬衫'},
          'material':'针织、白棉布、湿石','texture':'棉布折边和湿石微纹理',
          'focus':'眼和靠脸的白布清楚，抓布边手和挡风的手也可读'}
    for k,v in vals.items():
        scene['fields'][k]={'status':'specified','value':v,
                            **({'locked':True} if k.startswith('subjects.') or k in {'scene','framing'} else {})}
    return scene


def cup_request():
    return {'branch':'contact-focus','bindings':{'product':ref('product'),'product_count':1,
            'contact_patch':text('陶杯露足与素灰拍摄台交界'),'key_side':'从画面左上照来',
            'plane':text('杯沿与杯身前缘'),'back':text('杯把外轮廓')}}


def perfume_request():
    return {'branch':'balance-focus','bindings':{'product':ref('product'),'product_count':1,
            'mass':ref('anchor:bottle'),'counter':ref('anchor:rim'),
            'priority':text('透明瓶前缘和淡金液面'),'secondary':text('喷头与厚玻璃底面'),
            'distractor':text('湿黑石远离瓶底的反光')},
            'params':{BALANCE:{'strength':'靠清晰外缘集中注意'},FOCUS:{'secondary_detail':'清楚辨认结构，细颗粒压低'}}}


def space_request(line,destination,near,middle,far,focus):
    return {'bindings':{'line_feature':line,'edge_start':'左右两侧边缘','destination':destination,
                        'near_anchor':near,'middle_anchor':middle,'far_anchor':far,'focus_layer':focus}}


def portrait_request(side,clue,priority,secondary,distractor):
    return {'bindings':{'actor':ref('subject:a'),'subject_line':side,'minor_clue':clue,
                        'priority':priority,'secondary':secondary,'distractor':distractor}}


class ArtRouteTests(unittest.TestCase):
    def recommend(self,scene,route,request):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'bindings.json';path.write_text(json.dumps(request,ensure_ascii=False))
            return cli('route','recommend','-','--route',route,'--bindings',path,data=scene)

    def test_catalog_discovery_and_art_plan_parity(self):
        from ds.art_plan import build_art_plan
        code,r=cli('route','list')
        self.assertEqual(code,0,r)
        self.assertEqual({row['id'] for row in r['routes']},{PRODUCT,SPACE,PORTRAIT})
        code,r=cli('route','list','--profile','product')
        self.assertEqual([row['id'] for row in r['routes']],[PRODUCT])
        code,r=cli('route','show',PRODUCT)
        self.assertEqual(code,0,r)
        self.assertEqual(set(r['branches']),{'contact-focus','balance-focus'})
        self.assertEqual(r['actual_image'],'not_inspected')
        self.assertIn('bindings',r['branches']['contact-focus'])
        request={'goal':'灯塔人像','approach':'coastal-lighthouse'}
        self.assertEqual(cli('art-plan','-',data=request),(0,build_art_plan(request)))
        # Do not silently widen the existing cross-catalog search.
        _,r=cli('discover',PRODUCT)
        self.assertTrue(all(row['catalog_kind']!='route' for row in r['results']))

    def test_six_cross_theme_cli_witnesses_replay_delivery_and_coordination(self):
        cases=[
            (fixture('03-product.json'),PRODUCT,cup_request(),{'camera.aperture','depth','focus'}),
            (archive('R1'),PRODUCT,perfume_request(),{'composition','focus'}),
            (fixture('02-scene.json'),SPACE,space_request(text('石通道现有两侧边线'),text('偏右尽头玻璃窗'),text('左前景局部叶片'),text('延伸的石通道'),text('尽头玻璃窗'),'后景锚点'),{'composition','depth'}),
            (archive('S2'),SPACE,space_request(ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:arches'),'中景主体'),{'composition','depth'}),
            (fixture('00-portrait-single.json'),PORTRAIT,portrait_request('右侧纵向三分线',text('浅木桌与部分窗框'),text('近侧眼'),text('扶书页的手与纸页接触线'),text('窗框亮边')),{'composition','focus'}),
            (wind(),PORTRAIT,portrait_request('左侧纵向三分线',text('远处低矮屋顶'),text('可辨近侧眼与靠脸白衬衫边缘'),text('抓住布边与挡脸的两手'),text('远屋顶轮廓')),{'composition','focus'}),
        ]
        from ds.art_routes import recommend_route
        from ds.compiler import compile_scene
        from ds.production import coordination_report
        for scene,route,request,paths in cases:
            with self.subTest(route=route,goal=scene['goal']):
                original=deepcopy(scene)
                code,report=self.recommend(scene,route,request)
                self.assertEqual(code,0,report);self.assertEqual(report['status'],'ready',report)
                self.assertFalse(report['applied']);self.assertEqual(report['actual_image'],'not_inspected')
                self.assertEqual(report,recommend_route(scene,route,request))
                self.assertEqual(scene,original)
                selection=report['recommended']['selection']
                with tempfile.TemporaryDirectory() as folder:
                    p=Path(folder)/'witness.json';p.write_text(json.dumps(selection,ensure_ascii=False))
                    code,after=cli('method','compose','-','--selections',p,data=scene)
                self.assertEqual(code,0,after)
                self.assertEqual(after['goal'],scene['goal'])
                changed={k for k in scene['fields'].keys()|after['fields'].keys() if scene['fields'].get(k)!=after['fields'].get(k)}
                self.assertEqual(changed,paths)
                self.assertEqual(set(report['recommended']['preview']['changed_fields']),paths)
                self.assertTrue(compile_scene(after,delivery=True)['ok'])
                self.assertTrue(coordination_report(after)['ok'])
                self.assertEqual(after.get('production'),scene.get('production'))
                if 'product' in scene['fields']:self.assertEqual(after['fields']['product'],scene['fields']['product'])
        # Derive an explicitly mapped geometric parameter from the existing
        # R1 rim anchor, not from prose or an invented object.
        _,r=self.recommend(archive('R1'),PRODUCT,perfume_request())
        self.assertEqual(r['recommended']['selection']['selections'][0]['params']['size'],8)
        self.assertEqual(r['parameter_sources'][BALANCE]['size']['source'],'fields.layout.value.anchors.2.box')
        req=space_request(ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:arches'),'中景主体')
        _,r=self.recommend(archive('S2'),SPACE,req)
        self.assertEqual(r['recommended']['selection']['selections'][1]['params']['near_area_pct'],10)
        self.assertEqual(r['parameter_sources'][LAYERS]['near_area_pct']['kind'],'scene_layout_box_area_upper_bound')
        req['params']={LAYERS:{'near_area_pct':14}}
        _,r=self.recommend(archive('S2'),SPACE,req)
        self.assertEqual(r['status'],'disabled')
        self.assertIsNone(r['recommended'])

    def test_missing_and_unconfirmed_bindings_no_witness(self):
        scene=fixture('03-product.json')
        code,r=cli('route','recommend','-','--route',PRODUCT,data=scene)
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'conditional')
        self.assertIsNone(r['recommended'])
        self.assertIn('ROUTE_BRANCH_REQUIRED',{x['code'] for x in r['reasons']})
        request=cup_request();del request['bindings']['plane'];request['bindings']['contact_patch']={'text':'某个接触','confirmed':False}
        code,r=self.recommend(scene,PRODUCT,request)
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'conditional')
        self.assertIsNone(r['recommended']);self.assertTrue(any(x['path']=='bindings.plane' for x in r['reasons']))

    def test_actor_visibility_media_constraints_and_locks(self):
        product=fixture('03-product.json')
        wrong=deepcopy(product);wrong['fields']['subjects.a.appearance']={'status':'specified','value':'一位人物'}
        _,r=self.recommend(wrong,PRODUCT,cup_request());self.assertEqual(r['status'],'disabled')
        self.assertIn('ROUTE_ACTOR_COUNT',{x['code'] for x in r['reasons']})
        scene=fixture('00-portrait-single.json')
        params=portrait_request('右侧纵向三分线',text('窗框'),text('眼睛'),text('手与书'),text('背景'))
        scene['fields']['framing']['value']={'subject_visibility':{'a':{'mode':'partial','parts':['hands']}}}
        _,r=self.recommend(scene,PORTRAIT,params);self.assertEqual(r['status'],'disabled')
        self.assertIn('ROUTE_REQUIRED_VISIBLE_PART',{x['code'] for x in r['reasons']})
        locked=deepcopy(product);locked['fields']['camera.aperture']={'status':'specified','value':8,'locked':True}
        _,r=self.recommend(locked,PRODUCT,cup_request());self.assertEqual(r['status'],'disabled')
        self.assertIsNone(r['recommended'])
        self.assertTrue(any(x['code']=='locked_field' for x in r['reasons']))
        orth=deepcopy(product);orth['fields']['style']['value']={'scope':'whole_frame','render_medium':'3d','description':'产品模型'}
        orth['fields']['focus']={'status':'specified','value':{'controls':{'projection':{'model':'orthographic'}}}}
        _,r=self.recommend(orth,PRODUCT,cup_request());self.assertEqual(r['status'],'disabled')
        self.assertIn('ROUTE_MEDIA_UNSUITABLE',{x['code'] for x in r['reasons']})
        self.assertIsNone(r['recommended'])

    def test_typed_binding_scope_conflicts_no_raw_id_leak_or_scalar_replacement(self):
        scene=archive('R1')
        scene['fields']['layout']['value']['anchors'][2]['keep']=False
        scene['fields']['layout']['value']['attention']=['bottle','stone']
        scene['fields']['framing']['value']={'excluded':['anchor:rim']}
        _,r=self.recommend(scene,PRODUCT,perfume_request())
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ROUTE_BINDING_OUTSIDE_FRAME',{x['code'] for x in r['reasons']})
        req=perfume_request();req['bindings']['counter']=ref('anchor:missing')
        _,r=self.recommend(archive('R1'),PRODUCT,req);self.assertEqual(r['status'],'disabled')
        self.assertIn('ROUTE_UNKNOWN_BINDING',{x['code'] for x in r['reasons']})
        scene=fixture('03-product.json');scene['fields']['camera.aperture']={'status':'specified','value':11}
        _,ready=self.recommend(scene,PRODUCT,cup_request())
        self.assertEqual(ready['status'],'ready')
        self.assertEqual(ready['recommended']['selection']['selections'][1]['params']['aperture'],11)
        req=cup_request();req['params']={APERTURE:{'aperture':8}}
        _,r=self.recommend(scene,PRODUCT,req);self.assertEqual(r['status'],'disabled')
        self.assertIn('ROUTE_PRESERVE_FIELD_REQUIRED',{x['code'] for x in r['reasons']})
        self.assertIsNone(r['recommended'])
        req=space_request(ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:arches'),'后景锚点')
        _,r=self.recommend(archive('S2'),SPACE,req);self.assertEqual(r['status'],'disabled')
        self.assertIn('ROUTE_FOCAL_CONFLICT',{x['code'] for x in r['reasons']})

    def test_author_confirmed_literal_counter_and_explicit_legacy_medium(self):
        scene=fixture('03-product.json')
        req={'branch':'balance-focus','bindings':{'product':ref('product'),'product_count':1,
            'mass':text('左侧杯身'), 'counter':text('右侧杯把窄反光'),
            'priority':text('杯沿'), 'secondary':text('杯把外缘'), 'distractor':text('素灰背景边缘')}}
        code,r=self.recommend(scene,PRODUCT,req)
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'ready',r)
        self.assertEqual(r['resolved_bindings']['counter']['kind'],'author_confirmed_text')
        paint=deepcopy(scene);paint['fields']['style']['value']='平面插画'
        _,r=self.recommend(paint,PRODUCT,cup_request())
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ROUTE_MEDIA_UNSUITABLE',{x['code'] for x in r['reasons']})
        self.assertIsNone(r['recommended'])

    def test_exact_author_text_and_structured_intent_conflict(self):
        scene=fixture('02-scene.json')
        req=space_request(text('石通道边'),text('尽头玻璃窗'),text('叶片'),text('石通道'),text('尽头玻璃窗'),'中景主体')
        code,r=self.recommend(scene,SPACE,req)
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ROUTE_FOCAL_CONFLICT',{x['code'] for x in r['reasons']})
        # A structured existing composition cannot be silently replaced by a
        # plain method instruction, even if its title sounds appropriate.
        scene['fields']['composition']['value']={'description':'通道线汇向玻璃窗','kept_intent':'原有布局说明'}
        request=space_request(text('石通道边'),text('尽头玻璃窗'),text('叶片'),text('石通道'),text('尽头玻璃窗'),'后景锚点')
        code,r=self.recommend(scene,SPACE,request)
        self.assertEqual(code,0,r);self.assertNotEqual(r['status'],'ready',r)
        self.assertIsNone(r['recommended'])

    def test_bound_slot_cannot_be_overwritten_by_parameter_map(self):
        request=cup_request();request['params']={APERTURE:{'plane':'凭空多出的花瓶'}}
        code,r=self.recommend(fixture('03-product.json'),PRODUCT,request)
        self.assertEqual(code,2,r)
        self.assertEqual(r['error']['code'],'ROUTE_PARAM_SLOT_CONFLICT')

    def test_contact_shadow_respects_locked_typed_key_direction(self):
        scene=fixture('03-product.json')
        def lighting(az,el):
            return {'status':'specified','locked':True,'value':{'description':'当前明确的主光','lights':[
                {'id':'key','role':'key','target':{'kind':'scene'},'azimuth_deg':az,'elevation_deg':el,'quality':'soft'}]}}
        for az,el in ((45,35),(-45,-20),(-45,0),(-45,90)):
            with self.subTest(az=az,el=el):
                scene['fields']['light']=lighting(az,el)
                before=deepcopy(scene)
                code,r=self.recommend(scene,PRODUCT,cup_request())
                self.assertEqual(code,0,r);self.assertEqual(r['status'],'disabled',r)
                self.assertIn('ROUTE_KEY_DIRECTION_CONFLICT',{x['code'] for x in r['reasons']})
                self.assertIsNone(r['recommended'])
                self.assertEqual(scene,before)
        for az,el,side in ((45,35,'从画面右上照来'),(-45,35,'从画面左上照来'),(0,90,'从主体近上方照来')):
            scene['fields']['light']=lighting(az,el)
            request=cup_request();request['bindings']['key_side']=side
            code,r=self.recommend(scene,PRODUCT,request)
            self.assertEqual(code,0,r);self.assertEqual(r['status'],'ready',r)
            self.assertNotIn('light',r['recommended']['preview']['changed_fields'])
        scene['fields']['light']=lighting(0,35)
        code,r=self.recommend(scene,PRODUCT,cup_request())
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'conditional',r)
        self.assertIn('ROUTE_KEY_DIRECTION_UNRESOLVED',{x['code'] for x in r['reasons']})
        self.assertIsNone(r['recommended'])

    def test_typed_key_scopes_never_infer_a_contact_direction(self):
        scene=fixture('03-product.json')
        key={'id':'key','role':'key','target':{'kind':'prop','label':'另一个局部区域'},'azimuth_deg':-45,'elevation_deg':35,'quality':'soft'}
        scene['fields']['light']={'status':'specified','value':{'lights':[key]}}
        _,r=self.recommend(scene,PRODUCT,cup_request())
        self.assertEqual(r['status'],'conditional',r)
        self.assertIn('ROUTE_KEY_DIRECTION_UNRESOLVED',{x['code'] for x in r['reasons']})
        key2=deepcopy(key);key2.update(id='other',target={'kind':'background'},azimuth_deg=45)
        scene['fields']['light']['value']['lights'].append(key2)
        _,r=self.recommend(scene,PRODUCT,cup_request())
        self.assertEqual(r['status'],'conditional',r)
        self.assertIn('ROUTE_KEY_DIRECTION_UNRESOLVED',{x['code'] for x in r['reasons']})

    def test_canonical_object_anchor_aliases_keep_attention_layers_and_area(self):
        scene=archive('S2')
        scene['fields']['layout']['value']['controls']={'bindings':{'aisle':'object:aisle','arches':'object:arches','lamp-table':'object:table'}}
        scene['production']={'blocking':{'actors':{},'objects':{'aisle':{'kind':'support','label':'石地通道'},'arches':{'kind':'support','label':'环绕拱廊'},'table':{'kind':'prop','label':'中央阅读桌'}}}}
        req=space_request(ref('object:aisle'),ref('object:table'),ref('object:aisle'),ref('object:table'),ref('object:arches'),'中景主体')
        _,r=self.recommend(scene,SPACE,req)
        self.assertEqual(r['status'],'ready',r)
        self.assertEqual(r['resolved_bindings']['near_anchor']['anchor_reference'],'anchor:aisle')
        self.assertEqual(r['recommended']['selection']['selections'][1]['params']['near_area_pct'],10)
        excess=deepcopy(req);excess['params']={LAYERS:{'near_area_pct':42}}
        _,r=self.recommend(scene,SPACE,excess)
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ROUTE_PRESERVE_FIELD_REQUIRED',{x['code'] for x in r['reasons']})
        swapped=deepcopy(req);swapped['bindings'].update(near_anchor=ref('object:arches'),far_anchor=ref('object:aisle'))
        _,r=self.recommend(scene,SPACE,swapped)
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ROUTE_LAYER_CONFLICT',{x['code'] for x in r['reasons']})
        wrong=deepcopy(req);wrong['bindings'].update(destination=ref('object:arches'),focus_layer='后景锚点')
        _,r=self.recommend(scene,SPACE,wrong)
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ROUTE_FOCAL_CONFLICT',{x['code'] for x in r['reasons']})
        other=deepcopy(scene['fields']['layout']['value']['anchors'][0]);other.update(id='other-aisle',label='另一段通道')
        scene['fields']['layout']['value']['anchors'].append(other)
        scene['fields']['layout']['value']['controls']['bindings']['other-aisle']='object:aisle'
        _,r=self.recommend(scene,SPACE,req)
        self.assertEqual(r['status'],'conditional',r)
        self.assertIn('ROUTE_BINDING_CONFIRMATION_REQUIRED',{x['code'] for x in r['reasons']})

    def test_first_read_ownership_without_attention_and_independent_focus(self):
        scene=archive('S2');del scene['fields']['layout']['value']['attention']
        scene['fields']['visual_priority']={'status':'specified','value':{'anchor':'lamp-table'}}
        wrong=space_request(ref('anchor:aisle'),ref('anchor:arches'),ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:arches'),'后景锚点')
        _,r=self.recommend(scene,SPACE,wrong)
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ROUTE_FOCAL_CONFLICT',{x['code'] for x in r['reasons']})
        scene['fields']['focus']['value']={'description':'明确首读是桌灯，焦点测定于后方拱廊','primary':'anchor:arches'}
        right=deepcopy(wrong);right['bindings']['destination']=ref('anchor:lamp-table')
        _,r=self.recommend(scene,SPACE,right)
        self.assertEqual(r['status'],'ready',r)
        del scene['fields']['visual_priority']
        scene['fields']['scene']['value']={'description':'原有图书馆','controls':{'element_duties':[{'anchor':'lamp-table','role':'primary','reason':'既有桌灯为主要落点'}]}}
        scene['fields']['focus']['value']='已明确后方焦点'
        _,r=self.recommend(scene,SPACE,wrong)
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ROUTE_FOCAL_CONFLICT',{x['code'] for x in r['reasons']})

    def test_thirds_existing_eye_anchor_never_moved_implicitly(self):
        scene=fixture('00-portrait-single.json')
        scene['fields']['layout']={'status':'specified','value':{'anchors':[
            {'id':'face','label':'脸与眼','role':'首读','subject':'a','box':[.25,.15,.24,.32],'keep':True},
            {'id':'hands','label':'手与书','role':'次读','subject':'a','box':[.4,.62,.18,.18],'keep':True},
            {'id':'window','label':'窗框','role':'背景','box':[.82,.15,.1,.5],'keep':True}
        ],'attention':['face','hands','window']}}
        req=portrait_request('右侧纵向三分线',ref('anchor:window'),ref('anchor:face'),ref('anchor:hands'),ref('anchor:window'))
        _,r=self.recommend(scene,PORTRAIT,req)
        self.assertEqual(r['status'],'conditional',r)
        self.assertIn('ROUTE_EYE_BINDING_REQUIRED',{x['code'] for x in r['reasons']})
        req['bindings']['eye_anchor']=ref('anchor:face')
        _,r=self.recommend(scene,PORTRAIT,req)
        self.assertEqual(r['status'],'disabled',r)
        self.assertIn('ROUTE_THIRDS_CONFLICT',{x['code'] for x in r['reasons']})
        req['bindings']['subject_line']='左侧纵向三分线'
        before=deepcopy(scene)
        _,r=self.recommend(scene,PORTRAIT,req)
        self.assertEqual(r['status'],'ready',r)
        self.assertEqual(scene,before)
        self.assertNotIn('layout',r['recommended']['preview']['changed_fields'])
