"""A selected observable carrier must not disappear silently or be invented."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

def fixture(name='00-portrait-single.json'):
    return json.loads((ROOT/'examples'/name).read_text(encoding='utf-8'))

def frame(scene, visible=(), excluded=()):
    scene['fields']['framing']={'status':'specified','value':{
        'description':'局部取景','visible':list(visible),'excluded':list(excluded)}}
    return scene

def command(*args, data=None):
    proc=subprocess.run([sys.executable,'-m','ds',*map(str,args),'--json'],
                        input=json.dumps(data,ensure_ascii=False) if data is not None else None,
                        cwd=ROOT,capture_output=True,text=True)
    return proc.returncode,json.loads(proc.stdout)

class R11VisibleSelection(unittest.TestCase):
    def test_partial_pair_wardrobe_keeps_visible_side_and_source(self):
        from ds.wardrobe_facts import visible_wardrobe
        scene=frame(fixture(),['a.right_foot','a.right_hand','a.right_ear'],
                    ['a.left_foot','a.left_hand','a.left_ear'])
        items=[
            {'id':'shoes','kind':'footwear','region':'双脚','options':['shoe-mary-jane']},
            {'id':'socks','kind':'hosiery','region':'双脚','options':['sock-ankle']},
            {'id':'gloves','kind':'garment','region':'双手','values':{'cut':'皮手套'}},
            {'id':'earrings','kind':'accessory','location':'both_ears','options':['ornament-ear-clip']},
        ]
        plan={'subject':'a','items':items}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'request.json';p.write_text(json.dumps(plan,ensure_ascii=False))
            code,preview=command('wardrobe','preview','-','--plan',p,data=scene)
            self.assertEqual(code,0,preview)
            self.assertFalse(preview['omitted_from_prompt'],preview)
            confirm=Path(tmp)/'confirm.json';confirm.write_text(json.dumps(preview,ensure_ascii=False))
            code,applied=command('wardrobe','apply','-','--plan',p,'--confirm',confirm,data=scene)
            self.assertEqual(code,0,applied)
            original=deepcopy(applied);look,_=visible_wardrobe(applied)
            owner=look['subjects']['a']
            self.assertEqual([x['region'] for x in owner['garments']],['右脚','右脚','右手'])
            self.assertEqual(owner['accessories'][0]['location'],'right_ear')
            self.assertEqual(applied,original)
            code,compiled=command('compile','-','--delivery',data=applied)
            self.assertEqual(code,0,compiled)
            for phrase in ('玛丽珍鞋','袜口至脚踝附近','皮手套','右耳'):
                self.assertIn(phrase,compiled['prompt'])
            self.assertIn('双脚',applied['production']['look']['subjects']['a']['garments'][0]['region'])

    def test_both_feet_hidden_still_omits_shoes(self):
        from ds.wardrobe_items import preview_wardrobe
        scene=frame(fixture(),excluded=['a.left_foot','a.right_foot'])
        plan={'subject':'a','items':[{'id':'shoes','kind':'footwear','region':'双脚','options':['shoe-mary-jane']}]}
        result=preview_wardrobe(scene,plan)
        self.assertEqual(result['omitted_from_prompt'],[{'path':'production.look.subjects.a.garments.shoes','reason':'item_region_excluded'}])

    def test_left_ear_asset_rejects_hidden_left_but_right_is_independent(self):
        hidden=frame(fixture(),['a.right_ear'],['a.left_ear'])
        code,report=command('assets','apply','-','pw-ornament-flat-silver-ear-clip','--subject','a',data=hidden)
        self.assertEqual(code,2,report)
        self.assertEqual(report['error']['code'],'asset_requirement')
        visible=frame(fixture(),['a.left_ear'],['a.right_ear'])
        code,applied=command('assets','apply','-','pw-ornament-flat-silver-ear-clip','--subject','a',data=visible)
        self.assertEqual(code,0,applied)
        code,result=command('compile','-','--delivery',data=applied)
        self.assertEqual(code,0,result)
        self.assertIn('左耳外侧夹',result['prompt'])
        # An independent right-ear structured accessory remains available.
        from ds.wardrobe_items import preview_wardrobe
        preview=preview_wardrobe(hidden,{'subject':'a','items':[{'id':'ear','kind':'accessory','location':'right_ear','options':['ornament-ear-clip']}]})
        self.assertFalse(preview['omitted_from_prompt'])

    def test_old_exact_left_ear_asset_is_projected_after_explicit_crop(self):
        from ds.assets import apply_asset
        old=apply_asset(fixture(),'pw-ornament-flat-silver-ear-clip',subject='a')
        old['fields']['framing']['value']='左耳出画'
        before=deepcopy(old)
        code,compiled=command('compile','-','--delivery',data=old)
        self.assertEqual(code,0,compiled)
        self.assertNotIn('左耳外侧夹',compiled['prompt'])
        self.assertIn('fields.subjects.a.ornament',[item['path'] for item in compiled['frame_projection']['omitted']])
        self.assertEqual(compiled['scene']['fields']['subjects.a.ornament'],before['fields']['subjects.a.ornament'])
        self.assertEqual(before,old)
        old['fields']['framing']['value']={'description':'左耳出画','controls':{'visible':['a.right_ear']}}
        code,compiled=command('compile','-','--delivery',data=old)
        self.assertEqual(code,0,compiled)
        self.assertNotIn('左耳外侧夹',compiled['prompt'])

    def test_hidden_transient_eye_asset_requires_visible_endpoint(self):
        hidden=frame(fixture(),excluded=['a.left_eye','a.right_eye'])
        code,report=command('assets','apply','-','gaze-tone-assured','--subject','a',data=hidden)
        self.assertEqual(code,2,report)
        self.assertEqual(report['error']['code'],'asset_requirement')
        allowed=frame(fixture(),['a.right_eye'],['a.left_eye'])
        code,applied=command('assets','apply','-','gaze-tone-assured','--subject','a',data=allowed)
        self.assertEqual(code,0,applied)
        self.assertIn('subjects.a.gaze_expression',applied['fields'])
        # Old authored or locked current facts are projected rather than deleted.
        old=deepcopy(hidden);old['fields']['subjects.a.gaze_expression']={'status':'specified','value':{'attention':'focused','phase':'settled'},'locked':True}
        code,compiled=command('compile','-','--delivery',data=old)
        self.assertEqual(code,0,compiled)
        self.assertIn('fields.subjects.a.gaze_expression',[item['path'] for item in compiled['frame_projection']['omitted']])
        self.assertEqual(compiled['scene']['fields']['subjects.a.gaze_expression'],old['fields']['subjects.a.gaze_expression'])

    def test_hidden_simple_eyelids_rejected_and_unknown_visibility_not_rejected(self):
        hidden=frame(fixture(),excluded=['a.left_eye','a.right_eye'])
        code,report=command('assets','apply','-','eyelid-motion-natural-open','--subject','a',data=hidden)
        self.assertEqual(code,2,report)
        self.assertEqual(report['error']['code'],'asset_requirement')
        code,report=command('assets','apply','-','eyelid-motion-natural-open','--subject','a',data=fixture())
        self.assertEqual(code,0,report)

    def test_collar_crop_requires_real_garment_carrier(self):
        cup=fixture('03-product.json')
        code,report=command('assets','apply','-','precision-frame-collar-construction',data=cup)
        self.assertEqual(code,2,report)
        self.assertEqual(report['error']['code'],'asset_requirement')
        garment=deepcopy(cup)
        garment['goal']='展示一件虚构无牌白色衬衫'
        garment['fields']['product']['value']='一件白色衬衫，清楚的翻领与肩部接缝'
        garment['fields']['scene']['value']='无字的素灰拍摄台，一件白色衬衫'
        garment['fields']['composition']['value']='领口与肩部接缝完整'
        garment['fields']['framing']['value']='近景，保留衣领与肩部接缝'
        code,applied=command('assets','apply','-','precision-frame-collar-construction',data=garment)
        self.assertEqual(code,0,applied)
        code,compiled=command('compile','-','--delivery',data=applied)
        self.assertEqual(code,0,compiled)
        self.assertIn('领肩局部近景',compiled['prompt'])
        collarless=deepcopy(garment)
        collarless['fields']['product']['value']='一件无领衬衫'
        code,result=command('assets','apply','-','precision-frame-collar-construction',data=collarless)
        self.assertEqual(code,2,result)
        self.assertEqual(result['error']['code'],'asset_requirement')

    def test_collar_crop_requires_primary_product_not_shape_use_or_pattern(self):
        for phrase in ('一只衬衫形状的釉陶杯','一只用于衬衫清洗的洗衣瓶',
                       '衬衣领造型的项链','印有衬衫图案的陶杯',
                       '一只陶杯旁有白色衬衫'):
            with self.subTest(phrase=phrase):
                product=fixture('03-product.json')
                product['goal']='展示原有单件商品'
                product['fields']['product']['value']=phrase
                product['fields']['scene']['value']='素净拍摄台'
                code,result=command('assets','apply','-','precision-frame-collar-construction',data=product)
                self.assertEqual(code,2,result)
                self.assertEqual(result['error']['code'],'asset_requirement')

    def test_collar_crop_allows_direct_garment_identity_and_typed_garment(self):
        product=fixture('03-product.json')
        product['goal']='展示原有单件商品'
        product['fields']['scene']['value']='素净拍摄台'
        for phrase in ('白色衬衣','白色衬衣，无领饰','蓝色条纹衬衫'):
            with self.subTest(phrase=phrase):
                product['fields']['product']['value']=phrase
                code,applied=command('assets','apply','-','precision-frame-collar-construction',data=product)
                self.assertEqual(code,0,applied)
                code,compiled=command('compile','-','--delivery',data=applied)
                self.assertEqual(code,0,compiled)
                self.assertIn('领肩局部近景',compiled['prompt'])
        portrait=fixture()
        portrait['fields']['subjects.a.clothing']['value']='原有具体衣装'
        portrait['production']={'look':{'subjects':{'a':{'garments':[
            {'id':'coat','kind':'garment','region':'上身','construction':{'collar':'方领'},'cut':'上衣'}
        ]}}}}
        code,applied=command('assets','apply','-','precision-frame-collar-construction',data=portrait)
        self.assertEqual(code,0,applied)
        code,compiled=command('compile','-','--delivery',data=applied)
        self.assertEqual(code,0,compiled)
        self.assertIn('方领',compiled['prompt'])

    def test_collar_crop_rejects_typed_collared_field_with_negative_value(self):
        for collar in ('无领','没有衣领','领口未确认'):
            with self.subTest(collar=collar):
                portrait=fixture()
                portrait['fields']['subjects.a.clothing']['value']='原有具体衣装'
                portrait['production']={'look':{'subjects':{'a':{'garments':[
                    {'id':'coat','kind':'garment','region':'上身','construction':{'collar':collar},'cut':'上衣'}
                ]}}}}
                code,result=command('assets','apply','-','precision-frame-collar-construction',data=portrait)
                self.assertEqual(code,2,result)
                self.assertEqual(result['error']['code'],'asset_requirement')

    def ear_item_scene(self, location, excluded=()):
        scene=fixture()
        scene['fields']['framing']['value']={'description':'局部取景',
            'subject_visibility':{'a':{'mode':'partial','parts':['neck']}},
            'visible':['item:a:ear'],'excluded':list(excluded)}
        scene['production']={'look':{'subjects':{'a':{'accessories':[
            {'id':'ear','location':location,'label':'小型耳夹','state':'present','shape':'贴耳短弧'}
        ]}}}}
        return scene

    def test_explicit_ear_item_overrides_generic_partial_scope_not_exclusions(self):
        for location,expected in (('left_ear','左耳'),('both_ears','双耳')):
            with self.subTest(location=location):
                scene=self.ear_item_scene(location)
                code,compiled=command('compile','-','--delivery',data=scene)
                self.assertEqual(code,0,compiled)
                self.assertIn('小型耳夹',compiled['prompt'])
                self.assertIn(expected,compiled['prompt'])
        # Exact excluded carrier wins over the explicit item requirement.
        for location,excluded in (('left_ear',['a.left_ear']),('left_ear',['a.face']),
                                  ('both_ears',['a.left_ear','a.right_ear'])):
            with self.subTest(location=location,excluded=excluded):
                code,report=command('compile','-','--delivery',data=self.ear_item_scene(location,excluded))
                self.assertEqual(code,2,report)
                self.assertIn('FRAME_VISIBILITY_CONFLICT',{issue['code'] for issue in report['issues']})
        # A pair still has a visible right carrier if only the left is excluded.
        code,compiled=command('compile','-','--delivery',data=self.ear_item_scene('both_ears',['a.left_ear']))
        self.assertEqual(code,0,compiled)
        self.assertIn('右耳',compiled['prompt'])
        self.assertIn('小型耳夹',compiled['prompt'])

    def test_explicit_independent_ear_survives_face_exclusion(self):
        scene=frame(fixture(),['a.left_ear'],['a.face'])
        code,asset=command('assets','apply','-','pw-ornament-flat-silver-ear-clip','--subject','a',data=scene)
        self.assertEqual(code,0,asset)
        code,compiled=command('compile','-','--delivery',data=asset)
        self.assertEqual(code,0,compiled)
        self.assertIn('左耳外侧夹',compiled['prompt'])
        old=deepcopy(scene)
        old['production']={'look':{'subjects':{'a':{'accessories':[
            {'id':'ear','location':'left_ear','label':'小型耳夹','state':'present','shape':'贴耳短弧'}
        ]}}}}
        code,compiled=command('compile','-','--delivery',data=old)
        self.assertEqual(code,0,compiled)
        self.assertIn('小型耳夹',compiled['prompt'])
