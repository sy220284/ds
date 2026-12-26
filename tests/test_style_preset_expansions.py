"""Additional genuinely grounded style strategies; no external imagery."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.compiler import compile_scene
from ds.production import coordination_report
from test_art_routes import fixture, archive, ref, text, space_request, perfume_request
from test_style_presets import call, request_cli

TOP="atl-03-948d90b1b3b0"
GRID="pattern-grid"
ARCH="atl-23-f01769fca063"
TELE="atl-01-61d1e85d673f"
NEGATIVE="atl-04-25b87dc425d3"
INK="atl-12-6d7f279b9e10"


def put(scene,path,value):
    scene['fields'][path]={'status':'specified','value':value}


def overhead_case():
    s=fixture('02-scene.json');s['goal']='已有四件陶器平榻静物，正顶拍点阵。'
    for p,v in {'scene':'平整素灰台面上已经放好四件独立陶器','style':'静物摄影，清楚边缘',
                'composition':'四件器物均匀分布，大小相近','framing':'顶拍全景，四件器物完整',
                'camera.angle':'垂直顶拍','camera.orientation':{'pitch_deg':-90,'roll_deg':0},
                'material':'四件哑光器物','texture':'原陶器细微纹理','light':'上方柔光，四件器物接触阴影清楚'}.items():put(s,p,v)
    anchors=[];objects={};bindings={}
    for id,x,y in [('a',.15,.15),('b',.58,.15),('c',.15,.58),('d',.58,.58)]:
        label='陶器 '+id
        anchors.append({'id':id,'label':label,'role':'物件','box':[x,y,.2,.2],'layer':'midground','keep':True})
        objects[id]={'kind':'prop','label':label};bindings[id]='object:'+id
    s['production']={'blocking':{'actors':{},'objects':objects}}
    put(s,'layout',{'anchors':anchors,'controls':{'bindings':bindings},'attention':['a','b','c','d']})
    req={'bindings':{'elements':{'refs':['anchor:'+i for i in 'abcd']},'ground_pattern':text('原有平整素灰台面边线'),
                     'overhead_confirmed':True}}
    return s,req


def architecture_case():
    s=archive('S2');put(s,'camera.angle','水平正对中庭轴线，竖线保持直立')
    put(s,'camera.orientation',{'pitch_deg':0,'roll_deg':0})
    req=space_request(ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:arches'),'中景主体')
    req['bindings'].update(space=text('既有中庭的建筑端面'),architecture_confirmed=True)
    req['params']={ARCH:{'height':1.55,'vp_x':50}}
    return s,req


def tele_case():
    s=fixture('02-scene.json');s['goal']='远站位拍摄原有山岭、房屋和近处栅栏层次。'
    for p,v in {'scene':'近处石栅栏、远处坡地房屋和山岭，现有观看位置较远','composition':'栅栏线通往坡地房屋，远山保留层次',
                'framing':'横幅环境全景，保留三层实际参照','style':'自然风景摄影','aspect_ratio':'3:2',
                'camera.sensor':{'width_mm':36,'height_mm':24},'camera.lens_mm':180,
                'camera.angle':'远处水平观看','material':'石栅栏、房屋墙体、山岭','texture':'原石材与远处层次'}.items():put(s,p,v)
    put(s,'layout',{'anchors':[
        {'id':'near','label':'近处栅栏边线','role':'近参照','box':[.06,.7,.3,.22],'layer':'foreground','keep':True},
        {'id':'mid','label':'坡地原房屋','role':'主体','box':[.38,.46,.24,.23],'layer':'midground','keep':True},
        {'id':'far','label':'原远山山岭','role':'远景','box':[.18,.15,.65,.29],'layer':'background','keep':True}
    ],'attention':['mid','far','near']})
    req=space_request(ref('anchor:near'),ref('anchor:mid'),ref('anchor:near'),ref('anchor:mid'),ref('anchor:far'),'中景主体')
    req['bindings'].update(tele_context_confirmed=True,overlap='远景只叠在主体侧后方')
    req['params']={TELE:{'camera_distance_m':30}}
    return s,req


def bluehour_case():
    s=archive('S2');s['goal']='夜间中庭，已有实景阅读灯和石面倒影，保留桌椅、拱廊。'
    put(s,'light',{'description':'实际中央阅读灯在石面映出窄亮带','lights':[
        {'id':'lamp','role':'practical','label':'中央绿色罩阅读灯','target':{'kind':'scene'},'kelvin':3000}]})
    s['production']={'blocking':{'actors':{},'objects':{'lamp':{'kind':'prop','label':'中央绿色罩阅读灯'}}}}
    layout=s['fields']['layout']['value'];layout['anchors'].append(
        {'id':'reflection','label':'石地已有灯罩倒影','role':'次读倒影','box':[.51,.77,.14,.08],'layer':'foreground','keep':True})
    layout['controls']={'bindings':{'lamp-table':'object:lamp','reflection':'reflection:object:lamp'}}
    req=space_request(ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:aisle'),ref('anchor:lamp-table'),ref('anchor:arches'),'中景主体')
    req['bindings'].update(practical=ref('light:lamp'),reflection=ref('anchor:reflection'),dusk_reflection_confirmed=True)
    return s,req


def mono_case():
    s=fixture('03-product.json');s['goal']='既有无牌陶杯，以明确灰阶表现原有釉面和把手。'
    put(s,'product','无字无牌单件灰釉陶杯');put(s,'style',{'scope':'whole_frame','render_medium':'photography','color_mode':'grayscale'})
    put(s,'palette','黑白灰阶，保留暗部和亮部结构');put(s,'material','灰釉陶器和素灰台面')
    req=perfume_request();req.pop('branch');req.pop('params')
    req['bindings'].update(mass=text('杯身主要大形'),counter=text('杯把外侧窄反光'),priority=text('杯沿和釉面细节'),
                           secondary=text('杯把外轮廓'),distractor=text('远侧台面边缘'),dark_carrier=text('杯底原暗部'),
                           black=text('杯底原暗部可辨结构'),white=text('杯沿受光亮部'),monochrome_confirmed=True)
    return s,req


def ink_case():
    s=fixture('02-scene.json');s['goal']='限色版画插画，以两段已有建筑轮廓之间的空隙建立负形。'
    for p,v in {'scene':'现有两段错开的建筑轮廓与原有空隙','composition':'两段轮廓相对，中间保留原有窄开口',
                'framing':'平面完整轮廓和白底','style':'限色版画插画','palette':'已有墨黑、灰蓝两色与暖白纸底',
                'material':'暖白纸面与两色油墨','texture':'原有局部纸纤维'}.items():put(s,p,v)
    for p in tuple(s['fields']):
        if p.startswith('camera.'):s['fields'].pop(p)
    put(s,'layout',{'anchors':[
        {'id':'left','label':'左侧已有墨黑建筑轮廓','role':'左边形','box':[.1,.18,.32,.6],'keep':True},
        {'id':'right','label':'右侧已有灰蓝建筑轮廓','role':'右边形','box':[.56,.2,.34,.56],'keep':True}],
        'attention':['left','right']})
    req={'bindings':{'edges':{'refs':['anchor:left','anchor:right']},'silhouette_shape':'一段可辨的折线开口',
                     'separation':'边缘深、空隙偏亮','paper':text('原有暖白纤维纸面'),
                     'silhouette':ref('anchor:left'),'registration':'整齐套准','ink_context_confirmed':True},
         'params':{INK:{'plates':2}}}
    return s,req


CASES={'overhead-modular':overhead_case,'architectural-corrected':architecture_case,'layered-tele-landscape':tele_case,
       'blue-hour-reflection':bluehour_case,'monochrome-graphic':mono_case,'limited-ink-poster':ink_case}


class ExpansionPresetTests(unittest.TestCase):
    def test_no_shell_entries_each_expansion_witness_replays(self):
        code,listing=call('style-preset','list')
        self.assertEqual(code,0,listing)
        self.assertTrue(CASES.keys()<={p['id'] for p in listing['presets']})
        for identity,make in CASES.items():
            with self.subTest(preset=identity):
                s,req=make();before=deepcopy(s)
                code,r=request_cli(s,identity,req)
                self.assertEqual(code,0,r);self.assertEqual(r['status'],'ready',r)
                self.assertFalse(r['applied']);self.assertEqual(r['actual_image'],'not_inspected')
                witness=r['recommended']['selection']
                with tempfile.TemporaryDirectory() as folder:
                    p=Path(folder)/'witness.json';p.write_text(json.dumps(witness,ensure_ascii=False))
                    code,after=call('method','compose','-','--selections',p,data=s)
                self.assertEqual(code,0,after)
                self.assertEqual(s,before);self.assertEqual(after['goal'],s['goal']);self.assertEqual(after.get('production'),s.get('production'))
                self.assertEqual(after['fields'].get('aspect_ratio'),s['fields'].get('aspect_ratio'))
                self.assertTrue(compile_scene(after,delivery=True)['ok'])
                self.assertTrue(coordination_report(after)['ok'])
                if identity=='overhead-modular':
                    self.assertEqual(next(x['params']['rows'] for x in witness['selections'] if x['id']==GRID),2)
                if identity=='layered-tele-landscape':
                    self.assertEqual(after['fields']['camera.lens_mm']['value'],180)
                    self.assertEqual(after['fields']['camera.equivalent_focal_mm']['value'],180)
                if identity=='blue-hour-reflection':
                    self.assertEqual(after['fields']['light'],s['fields']['light'])
                if identity=='limited-ink-poster':
                    self.assertFalse(any(k.startswith('camera.') for k in after['fields']))

    def test_each_expansion_rejects_or_requests_missing_facts(self):
        cases=[]
        s,req=overhead_case();s['fields']['camera.orientation']['value']['pitch_deg']=-35;put(s,'camera.angle','轻俯拍')
        cases.append(('overhead-modular',s,req,'disabled','STYLE_TOP_VIEW_CONFLICT'))
        s,req=architecture_case();del req['params'][ARCH]['height']
        cases.append(('architectural-corrected',s,req,'conditional','STYLE_PARAMETER_REQUIRED'))
        s,req=tele_case();put(s,'camera.sensor',{'width_mm':23.6,'height_mm':15.6})
        cases.append(('layered-tele-landscape',s,req,'disabled','STYLE_EQUIVALENT_RANGE_CONFLICT'))
        s,req=bluehour_case();s['fields']['layout']['value']['controls']['bindings']['reflection']='object:lamp'
        cases.append(('blue-hour-reflection',s,req,'disabled','STYLE_REFLECTION_BINDING_CONFLICT'))
        s,req=mono_case();s['fields']['style']['value']['color_mode']='full_color'
        s['goal']='既有无牌陶杯，真实彩色表现原有釉面和把手。'
        put(s,'palette','保留青灰釉色和暖色台面')
        cases.append(('monochrome-graphic',s,req,'disabled','STYLE_MONOCHROME_REQUIRED'))
        s,req=ink_case();put(s,'style','自然摄影')
        cases.append(('limited-ink-poster',s,req,'disabled','STYLE_MEDIA_CONFLICT'))
        for identity,s,req,status,reason in cases:
            with self.subTest(preset=identity):
                code,r=request_cli(s,identity,req)
                self.assertEqual(code,0,r);self.assertEqual(r['status'],status,r)
                self.assertIn(reason,{row['code'] for row in r['reasons']})
                self.assertIsNone(r['recommended'])

    def test_top_view_vertical_spacing_uses_actual_frame_aspect(self):
        s,req=overhead_case();put(s,'aspect_ratio','16:9')
        s['fields']['layout']['value']['anchors'][2]['box'][1]=.39
        s['fields']['layout']['value']['anchors'][3]['box'][1]=.39
        code,r=request_cli(s,'overhead-modular',req)
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'disabled',r)
        self.assertIn('STYLE_GRID_GEOMETRY_CONFLICT',{row['code'] for row in r['reasons']})

    def test_optional_visible_carriers_never_assumed_absent_from_reserve_or_gap(self):
        from test_style_presets import copyspace_case
        s,req=copyspace_case()
        s['fields']['layout']['value']['anchors'].append({'id':'maybe','label':'现有小边缘','role':'环境','box':[.65,.35,.1,.1],'keep':False})
        code,r=request_cli(s,'high-key-copyspace',req)
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'conditional',r)
        self.assertIn('STYLE_COPYSPACE_VISIBILITY_REVIEW',{row['code'] for row in r['reasons']})
        s,req=ink_case()
        s['fields']['layout']['value']['anchors'].append({'id':'maybe','label':'可能可见的小线条','role':'次形','box':[.46,.4,.06,.1],'keep':False})
        code,r=request_cli(s,'limited-ink-poster',req)
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'conditional',r)
        self.assertIn('STYLE_INK_GAP_VISIBILITY_REVIEW',{row['code'] for row in r['reasons']})

    def test_invalid_numeric_author_selection_has_structured_error(self):
        s,req=architecture_case();req['params'][ARCH]['vp_x']='不是整数'
        code,r=request_cli(s,'architectural-corrected',req)
        self.assertEqual(code,2,r)
        self.assertIn('error',r)
        self.assertIn('parameter',r['error'])

    def test_existing_typed_grayscale_cannot_receive_warm_colour_preset(self):
        from test_style_presets import window_case
        s,req=window_case()
        put(s,'style',{'scope':'whole_frame','render_medium':'photography','color_mode':'grayscale'})
        code,r=request_cli(s,'window-intimate',req)
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'disabled',r)
        self.assertIn('STYLE_COLOUR_MODE_CONFLICT',{row['code'] for row in r['reasons']})
        s,req=bluehour_case()
        put(s,'style',{'scope':'whole_frame','render_medium':'photography','color_mode':'black_and_white'})
        code,r=request_cli(s,'blue-hour-reflection',req)
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'disabled',r)
        self.assertIn('STYLE_COLOUR_MODE_CONFLICT',{row['code'] for row in r['reasons']})
