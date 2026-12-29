"""Style preset resolver: actual CLI witnesses and domain policy through the shared advisor."""
from copy import deepcopy
import json
import tempfile
from pathlib import Path
import subprocess
import sys
import unittest

from ds.adaptive_parameters import recommend_parameters
from ds.methods import render_method
from ds.compiler import compile_scene
from ds.production import coordination_report
from test_art_routes import fixture, archive, text, ref, portrait_request, cup_request, wind

ROOT=Path(__file__).resolve().parents[1]
TONAL='ds-aesthetic-tonal-scale'
THIRDS='atl-04-cf9e3946d821'
FOCUS='atl-24-0ecf5009b206'
LAYERS='atl-08-b9848fbb764d'
APERTURE='atl-25-12643494021f'
BALANCE='atl-23-725c9f8d4f6d'
GRAIN='ds-aesthetic-grain-halation'


def call(*args,data=None):
    p=subprocess.run([sys.executable,'-m','ds',*map(str,args),'--json'],cwd=ROOT,
                     input=json.dumps(data,ensure_ascii=False) if data is not None else None,
                     capture_output=True,text=True)
    return p.returncode,json.loads(p.stdout)


def request_cli(scene,preset,request,alias=False):
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'request.json'
        path.write_text(json.dumps(request,ensure_ascii=False),encoding='utf-8')
        prefix=('recommend','-') if alias else ('style-preset','recommend','-')
        return call(*prefix,'--preset',preset,'--bindings',path,data=scene)


class StyleDomainPolicyTests(unittest.TestCase):
    def test_intersection_and_preference_use_existing_solver(self):
        policy={'spread_cm':{'min':1,'max':2,'prefer':{'target':1.5}}, 'penumbra_cm':{'min':.2,'max':1.6}}
        report=recommend_parameters('atl-08-c4b660dbe054',{'contact_patch':'物件底边','key_side':'从画面左上照来'},domain_policy=policy)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(report['recommended']['parameters']['spread_cm'],1.5)
        self.assertEqual(report['recommended']['sources']['spread_cm'],'style_preferred')
        self.assertEqual(report['parameters']['spread_cm']['range']['min'],1)
        self.assertEqual(report['parameters']['spread_cm']['range']['max'],2)
        self.assertLessEqual(report['recommended']['parameters']['penumbra_cm'],1.5)
        self.assertEqual(report['domain_policy'],policy)
        conflict=recommend_parameters('atl-08-c4b660dbe054',{'spread_cm':3},domain_policy=policy)
        self.assertEqual(conflict['status'],'disabled',conflict)
        self.assertEqual(conflict['selected']['spread_cm'],3)
        self.assertIn('STYLE_PARAMETER_CONFLICT',{r['code'] for r in conflict['reasons']})

    def test_fixed_enum_and_allowed_set_not_independent_hints(self):
        policy={'scale':{'allowed':['高中调','高长调'],'prefer':'高中调'},'shadow_detail':{'fixed':5}}
        report=recommend_parameters(TONAL,{'subject':'原有脸与书'},domain_policy=policy)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(report['recommended']['parameters']['scale'],'高中调')
        self.assertEqual(report['recommended']['parameters']['shadow_detail'],5)
        self.assertEqual(report['recommended']['sources']['shadow_detail'],'preset_fixed')
        self.assertEqual(report['parameters']['scale']['available'],['高长调','高中调'])
        conflict=recommend_parameters(TONAL,{'scale':'低中调'},domain_policy=policy)
        self.assertEqual(conflict['status'],'disabled',conflict)
        self.assertIsNone(conflict['recommended'])

    def test_policy_and_atomic_context_guards_share_one_solver(self):
        from test_adaptive_goal_atomic import restoration
        from ds.adaptive_recommendations import recommend_scheme
        from ds.method_application import compose_methods
        source,replace,restore=restoration()
        choices={'selections':[replace,restore]}
        policy={replace['id']:{'gaze_room_pct':{'fixed':35}}}
        before=deepcopy(source)
        report=recommend_scheme(source,choices,domain_policies=policy)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(report['steps'][0]['report']['status'],'conditional')
        self.assertTrue(any(r.get('deferred_in_scheme') for r in report['steps'][0]['report']['reasons']))
        witness=report['recommended']['selection']
        self.assertEqual(witness['selections'][0]['params']['gaze_room_pct'],35)
        after=compose_methods(source,witness,render_method)
        self.assertTrue(compile_scene(after,delivery=True)['ok'])
        bad={replace['id']:{'subject_line':{'fixed':'左侧纵向三分线'}}}
        rejected=recommend_scheme(source,choices,domain_policies=bad)
        self.assertEqual(rejected['status'],'disabled',rejected)
        self.assertIn('STYLE_PARAMETER_CONFLICT',{r['code'] for r in rejected['reasons']})
        self.assertEqual(source,before)

    def test_style_catalog_and_cli_entry(self):
        code,report=call('style-preset','list')
        self.assertEqual(code,0,report)
        ids={row['id'] for row in report['presets']}
        self.assertTrue({'context-candid','window-intimate','reflective-packshot'}<=ids)
        self.assertEqual(report['actual_image'],'not_inspected')
        code,one=call('style-preset','show','context-candid')
        self.assertEqual(code,0,one)
        self.assertIn('methods',one)
        self.assertIn('direction_refs',one)
        self.assertIn('provenance',one)


def candid_case():
    scene=wind()
    req=portrait_request('左侧纵向三分线',text('远处低矮屋顶'),text('近侧眼与靠脸白衬衫边缘'),text('抓布边与挡脸的两手'),text('远处屋顶轮廓'))
    req['bindings']['action_context_confirmed']=True
    return scene,req


def window_case():
    scene=fixture('00-portrait-single.json')
    req=portrait_request('右侧纵向三分线',text('浅木桌和窗框'),text('近侧眼'),text('扶书页的手'),text('远侧窗框亮边'))
    req['bindings'].update(window=text('原有窗面'),window_context_confirmed=True,protect=text('肤色和浅木桌固有色'))
    return scene,req


def fullbody_case():
    scene=fixture('00-portrait-single.json')
    scene['goal']='既有单人整身服装肖像，站在室内墙边，头脚完整，沿原斜向投影阅读。'
    for p,v in {'scene':'有实体斜向墙棱与平整地面，人物站在墙边','composition':'完整人物居中，原墙棱与地面形成斜向投影',
                'framing':'完整头脚及服装，保留脚下空间','subjects.a.pose':'自然站立，两脚着地，两手放松，停在斜线远端',
                'subjects.a.clothing':'蓝灰色上衣、深灰直筒长裤、平底鞋','light':'画面左上侧小面积硬光形成既有斜向投影'}.items():
        scene['fields'][p]={'status':'specified','value':v}
    scene['fields']['layout']={'status':'specified','value':{'anchors':[
        {'id':'body','label':'完整着装人物','role':'主体','subject':'a','box':[.32,.08,.36,.82],'keep':True},
        {'id':'wall','label':'既有斜向墙棱投影','role':'引导边','box':[.04,.45,.24,.3],'keep':True}
    ],'attention':['body','wall']}}
    req={'bindings':{'actor':ref('subject:a'),'body_anchor':ref('anchor:body'),'primary':ref('anchor:body'),
                     'full_body_confirmed':True,'light_shape_confirmed':True,'diagonal_element':ref('anchor:wall'),
                     'diagonal_direction':'左下到右上','figure_relation':'停在斜线的远端','lead_space':'两侧均衡，保留完整站姿'}}
    return scene,req


def copyspace_case():
    scene=fixture('03-product.json')
    scene['goal']='单件陶杯首图，右侧保留原文案空位，杯身和轮廓清楚。'
    for path,value in {'style':'高调静物摄影，原有素灰背景','composition':'陶杯偏左、右侧连续留空','framing':'完整陶杯，保留右侧连续留白',
                       'light':'柔和大面积主光，原素灰背景浅亮，杯沿不爆白'}.items():
        scene['fields'][path]={'status':'specified','value':value}
    scene['fields']['layout']={'status':'specified','value':{'anchors':[
        {'id':'cup','label':'陶杯主形','role':'主体','box':[.12,.24,.32,.49],'keep':True},
        {'id':'edge','label':'已有左侧台面边缘','role':'收束','box':[.06,.77,.44,.1],'keep':True}],
        'reserved':[{'id':'copy-right','label':'右侧可用连续文案留空','box':[.55,.05,.42,.9]}],'attention':['cup','edge']}}
    req={'bindings':{'product':ref('product'),'product_count':1,'reserve':ref('reserved:copy-right'),
                     'return_to':ref('anchor:cup'),'closing':ref('anchor:edge'),'copyspace_confirmed':True}}
    return scene,req


def reflective_case():
    scene=archive('R1')
    scene['fields']['light']={'status':'specified','value':'左上后侧真实长条扩散板与紧邻黑卡，右后弱冷光分离喷头，正面弱补光'}
    scene['fields']['camera.aperture']={'status':'specified','value':11}
    req=cup_request();req.pop('branch')
    req['bindings'].update(contact_patch=text('瓶底与湿黑石接触边'),plane=text('瓶前缘与淡金液面'),back=text('喷头后缘'),
                           mass=ref('anchor:bottle'),counter=ref('anchor:rim'),reflective_surface_confirmed=True,
                           reflection_setup='长条扩散板和紧邻黑卡',reflection_axis='沿物件最长的边延伸')
    return scene,req


def flash_case():
    scene=fixture('00-portrait-single.json')
    scene['goal']='既有窗边阅读人像，已允许近轴直闪随拍，保留读书动作。'
    scene['fields']['style']={'status':'specified','value':'纪实随拍摄影，轻微旧数码纹理'}
    scene['fields']['light']={'status':'specified','value':{'description':'相机近轴直闪来源明确','lights':[
        {'id':'flash','role':'key','target':{'kind':'subject','id':'a'},'azimuth_deg':5,'elevation_deg':8,'modifier':'bare','quality':'hard'}]}}
    req=portrait_request('右侧纵向三分线',text('原窗框'),text('近侧眼'),text('手与书页接触边'),text('远侧环境轮廓'))
    req['bindings'].update(flash_confirmed=True,edge=text('近侧眼与手指接触书页的边缘'))
    return scene,req


CORE_CASES={'context-candid':candid_case,'window-intimate':window_case,'sculptural-editorial':fullbody_case,
            'high-key-copyspace':copyspace_case,'reflective-packshot':reflective_case,'direct-flash-snapshot':flash_case}


class StylePresetWitnessTests(unittest.TestCase):
    def test_sculptural_shadow_relation_requires_actual_carrier(self):
        from ds.style_presets import recommend_style_preset, apply_style_preset
        scene,request=fullbody_case()
        self.assertEqual(recommend_style_preset(scene,"sculptural-editorial",request)["status"],"ready")
        request["bindings"]["figure_relation"]="面部避开斜线边缘"
        rejected=recommend_style_preset(scene,"sculptural-editorial",request)
        self.assertNotEqual(rejected["status"],"ready")
        self.assertIn("method_shadow_carrier_required",{r["code"] for r in rejected["reasons"]})
        scene["fields"]["light"]["value"]+="；主对角线来自墙上的三角阴影"
        scene["fields"]["layout"]["value"]["anchors"][1]["label"]="墙上的三角阴影"
        valid=recommend_style_preset(scene,"sculptural-editorial",request)
        self.assertEqual(valid["status"],"ready")
        after=apply_style_preset(scene,"sculptural-editorial",request)
        self.assertEqual(after["status"],"applied_spec")
        self.assertIn("面部避开斜线边缘",after["prompt"])

    def test_each_core_preset_actual_cli_replays_without_content_change(self):
        from ds.style_presets import recommend_style_preset
        from ds.method_application import compose_methods
        for id,factory in CORE_CASES.items():
            with self.subTest(preset=id):
                scene,req=factory()
                before=deepcopy(scene)
                code,report=request_cli(scene,id,req)
                self.assertEqual(code,0,report)
                self.assertEqual(report['status'],'ready',report)
                self.assertFalse(report['applied'])
                self.assertEqual(report['actual_image'],'not_inspected')
                self.assertFalse(report['direction_applied'])
                self.assertEqual(len(report['source_sha256']),64)
                self.assertEqual(len(report['catalog_sha256']),64)
                self.assertEqual(scene,before)
                witness=report['recommended']['selection']
                self.assertEqual(set(report['parameter_domains']),{r['id'] for r in witness['selections']})
                self.assertEqual(report['validation']['coordination'],True)
                with tempfile.TemporaryDirectory() as folder:
                    path=Path(folder)/'selections.json';path.write_text(json.dumps(witness,ensure_ascii=False))
                    code,after=call('method','compose','-','--selections',path,data=scene)
                self.assertEqual(code,0,after)
                self.assertEqual(after,compose_methods(scene,witness,render_method))
                self.assertEqual(after['goal'],scene['goal'])
                self.assertEqual(after.get('production'),scene.get('production'))
                self.assertEqual(after['fields'].get('aspect_ratio'),scene['fields'].get('aspect_ratio'))
                self.assertEqual({k:v for k,v in after['fields'].items() if k.startswith('subjects.')},{k:v for k,v in scene['fields'].items() if k.startswith('subjects.')})
                self.assertTrue(compile_scene(after,delivery=True)['ok'])
                self.assertTrue(coordination_report(after)['ok'])
                self.assertEqual(set(report['recommended']['preview']['changed_fields']),
                                 {p for p in after['fields'].keys()|scene['fields'].keys() if after['fields'].get(p)!=scene['fields'].get(p)})
                if id=='reflective-packshot':
                    self.assertEqual(after['fields']['camera.aperture']['value'],11)
                    self.assertEqual(report['parameter_sources'][APERTURE]['aperture']['kind'],'scene_authored')
                if id=='high-key-copyspace':
                    self.assertEqual(report['parameter_sources']['east-opening-and-closing']['open_share']['kind'],'typed_geometry')
                    self.assertAlmostEqual(next(r['params']['open_share'] for r in witness['selections'] if r['id']=='east-opening-and-closing'),37.8)
                if id=='direct-flash-snapshot':
                    self.assertEqual(after['fields']['light'],scene['fields']['light'])
            # Expensive recommendation parity is sampled once for both public entrances.
        scene,req=window_case()
        code,report=request_cli(scene,'window-intimate',req,alias=True)
        self.assertEqual(code,0)
        from ds.flow_contract import seal_recommendations
        expected=recommend_style_preset(scene,'window-intimate',req)
        # The public CLI now always returns the exact selectable envelope;
        # the domain advisor API retains its original unsealed data.
        self.assertEqual(report,seal_recommendations(scene,expected,source_path='-'))

    def test_each_core_preset_has_a_real_context_block_or_conditional(self):
        cases=[]
        scene,req=candid_case();req['bindings']['action_context_confirmed']=False
        cases.append(('context-candid',scene,req,'conditional','STYLE_CONFIRMATION_REQUIRED'))
        scene,req=window_case();scene['fields']['style']={'status':'specified','value':'平面插画'}
        cases.append(('window-intimate',scene,req,'disabled','STYLE_MEDIA_CONFLICT'))
        scene,req=fullbody_case();scene['fields']['layout']['value']['anchors'][0]['box'][3]=.55
        cases.append(('sculptural-editorial',scene,req,'disabled','STYLE_FULL_BODY_BOX_CONFLICT'))
        scene,req=copyspace_case();scene['fields']['layout']['value']['reserved'][0]['box'][2]=.22
        cases.append(('high-key-copyspace',scene,req,'disabled','STYLE_COPYSPACE_GEOMETRY_CONFLICT'))
        scene,req=reflective_case();req['params']={APERTURE:{'aperture':8}}
        cases.append(('reflective-packshot',scene,req,'disabled','ROUTE_PRESERVE_FIELD_REQUIRED'))
        scene,req=flash_case();scene['fields']['light']['value']['lights'][0]['azimuth_deg']=45
        cases.append(('direct-flash-snapshot',scene,req,'disabled','STYLE_FLASH_RIG_CONFLICT'))
        for id,scene,req,status,reason in cases:
            with self.subTest(preset=id):
                code,report=request_cli(scene,id,req)
                self.assertEqual(code,0,report)
                self.assertEqual(report['status'],status,report)
                self.assertIn(reason,{r['code'] for r in report['reasons']})
                self.assertIsNone(report['recommended'])

    def test_hard_aperture_policy_and_locks_preserve_authored_value(self):
        scene,req=reflective_case()
        scene['fields']['camera.aperture']['value']=5.6
        code,report=request_cli(scene,'reflective-packshot',req)
        self.assertEqual(code,0,report)
        self.assertIn(report['status'],('disabled','conditional'))
        self.assertIn('STYLE_PARAMETER_CONFLICT',{r['code'] for r in report['reasons']})
        self.assertIsNone(report['recommended'])
        scene['fields']['camera.aperture']['value']=11
        scene['fields']['camera.aperture']['locked']=True
        code,report=request_cli(scene,'reflective-packshot',req)
        self.assertEqual(code,0,report)
        self.assertIn('locked_field',{r['code'] for r in report['reasons']})
        self.assertIsNone(report['recommended'])
