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
