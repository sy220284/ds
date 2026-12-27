"""Scoped atlas policy: real CLI admission and explanation, not image scoring."""
from copy import deepcopy
import json
import unittest

from test_cli import run_cli

SOURCE='default:atlas-quality-v1'

def record(value,**extra):
    return {'status':'specified','value':value,**extra}

def make(text='女生在海边'):
    result=run_cli('create',text,'--json')
    assert result.returncode==0,result.stdout
    return json.loads(result.stdout)

class AtlasCreateTests(unittest.TestCase):
    def test_zero_parameter_create_materializes_scoped_quality(self):
        for text in ('女生在海边','女生在天台','女生在公园'):
            with self.subTest(text=text):
                report=make(text); option=report['options'][0]; scene=option['scene']
                self.assertEqual(report['policy']['role'],'ordinary_portrait')
                self.assertIn('/portrait-',option['id'])
                self.assertIn('从头到脚入画',option['prompt'])
                fields=scene['fields']
                self.assertEqual(fields['aspect_ratio'],record('9:16',source=SOURCE))
                self.assertEqual(fields['layout']['value']['anchors'][0]['role'],'人物全身')
                self.assertEqual(fields['subjects.a.hair']['value'],'披肩散发')
                self.assertNotIn('subjects.a.clothing',fields)
                # The sparse scene does not specify a facial event, gaze
                # target, body movement or wind; retain neutral appearance.
                for axis in ("expression", "gaze", "pose", "hair_style"):
                    self.assertNotIn("subjects.a."+axis, fields)
                self.assertIn("不主动新增局部标记", fields["subjects.a.skin_finish"]["value"])
                self.assertEqual(scene['production']['delivery']['width_px'],1080)
                self.assertEqual(scene['production']['delivery']['height_px'],1920)
                # Full-body environment context is not automatically stripped
                # of real signage; no-text remains a near-shot default.
                self.assertNotIn('text',scene['production']['delivery'])
                self.assertEqual(option['policy']['status'],'applied')
                self.assertFalse(report['backend_called'])
                self.assertEqual(option['ranking']['actual_image'],'not_inspected')
                strict=run_cli('compile','-','--delivery','--require-coordination','--prompt-style','compact','--json',data=json.dumps(scene,ensure_ascii=False))
                self.assertEqual(strict.returncode,0,strict.stdout)

    def test_close_portrait_historical_delivery_and_text_policy(self):
        for aspect, width, height in (("4:5",1024,1280),("9:16",1080,1920)):
            with self.subTest(aspect=aspect):
                row=make("女生在天台，半身，"+aspect)["options"][0]
                delivery=row["scene"]["production"]["delivery"]
                self.assertEqual((delivery["width_px"],delivery["height_px"]),(width,height))
                self.assertEqual(delivery["text"],{"mode":"none"})
        printed=make("女生在天台，半身，穿印有HELLO的T恤")["options"][0]
        self.assertNotIn("text",printed["scene"]["production"]["delivery"])
        self.assertIn("HELLO",printed["prompt"])

    def test_mouth_eye_mask_print_and_environment_scale(self):
        for text,forbidden in (('女生在海边抿嘴',('subjects.a.expression','subjects.a.physiology')),
                               ('女生在海边双目紧闭',('subjects.a.gaze','subjects.a.expression','subjects.a.physiology')),
                               ('女生在海边戴口罩',('subjects.a.skin_finish','subjects.a.expression','subjects.a.physiology')),
                               ('女生在海边手持花篮',('subjects.a.hand_gesture',)),
                               ('女生在海边穿印有HELLO的T恤',()),
                               ('女生在海边，人物只占画高5%',('subjects.a.expression','subjects.a.skin_finish','subjects.a.physiology','subjects.a.gaze'))):
            with self.subTest(text=text):
                out=make(text); option=out['options'][0]; scene=option['scene']
                for key in forbidden:
                    self.assertNotEqual(scene['fields'].get(key,{}).get('source'),SOURCE)
                if 'HELLO' in text:
                    self.assertNotEqual(scene.get('production',{}).get('delivery',{}).get('text'),{'mode':'none'})
                    self.assertIn('HELLO',option['prompt'])
                if '5%' in text:
                    self.assertIn('/scale-',option['id']);self.assertIn('5%',option['prompt'])
                    self.assertEqual(out['policy']['role'],'environment_establishing')


    def test_role_height_distinct_expanded_families_and_offscreen(self):
        report=make('女生在海边，环境人像')
        row=report['options'][0]
        self.assertIn('/envfull-',row['id'])
        box=row['scene']['fields']['layout']['value']['anchors'][0]['box']
        self.assertTrue(.55<=box[3]<=.75)
        self.assertEqual(row['scene']['fields']['framing']['value'].split('，')[0],'全身')
        out=make('女生在海边，远景')
        self.assertLess(out['options'][0]['scene']['fields']['layout']['value']['anchors'][0]['box'][3],.5)
        for text in ('女生在海边，人物不入画','女生在海边，画幅未知','女生在海边，画幅待定','女生在海边，只拍双手'):
            with self.subTest(text=text):
                result=run_cli('create',text,'--json')
                self.assertEqual(result.returncode,2,result.stdout)

    def test_explicit_medium_and_monochrome_never_receive_ordinary_photo_defaults(self):
        for args in (('女生在海边，风格：水彩',),('女生在海边','--direction','eastern-ink-space'),('女生在海边，黑白摄影',)):
            with self.subTest(args=args):
                result=run_cli('create',*args,'--json')
                self.assertEqual(result.returncode,0,result.stdout)
                out=json.loads(result.stdout);row=out['options'][0]
                self.assertIn(out['policy']['role'],('nonphoto','special_portrait'))
                self.assertNotIn('自然真实皮肤质感',row['prompt'])
                self.assertNotIn('双唇轻松微张',row['prompt'])
                self.assertNotIn('主色低到中饱和',row['prompt'])
                self.assertNotIn('production.delivery',row['policy']['owned'])

    def test_expanded_typed_eyelids_remain_locked_and_gaze_not_inferred_from_candidate_side(self):
        base={'goal':'女生在海边','profile':'portrait','detail_level':'core','fields':{'scene':record('海边'),'aspect_ratio':record('4:5'),'subjects.a.eyelids':record({'state':'closed'},locked=True)}}
        def select(data, suffix):
            result=run_cli('shot-options','-','--expand','--explore','natural-snapshot','--select','natural-snapshot/'+suffix,'--json',data=json.dumps(data,ensure_ascii=False))
            self.assertEqual(result.returncode,0,result.stdout)
            return json.loads(result.stdout)
        selected=select(base,'waist-left')
        self.assertEqual(selected['fields']['subjects.a.eyelids'],base['fields']['subjects.a.eyelids'])
        self.assertNotIn('subjects.a.gaze',selected['fields'])
        self.assertNotIn('subjects.a.expression',selected['fields'])
        del base['fields']['subjects.a.eyelids']
        for side in ('left','right'):
            selected=select(base,'waist-'+side)
            self.assertNotIn('subjects.a.gaze',selected['fields'])

    def test_scale_alternative_is_conditional_not_a_chosen_exact_scale(self):
        for text in ('女生在海边，人物只占画高5%，还是8%？','女生在海边，人物只占画高5%，或8%'):
            with self.subTest(text=text):
                result=run_cli('create',text,'--count','3','--json')
                self.assertEqual(result.returncode,2,result.stdout)
                report=json.loads(result.stdout)
                reasons=report['error'].get('details',{}).get('policy',{}).get('blocked',[])
                self.assertIn('scale_choice_required',{row['reason'] for row in reasons})
        for text in ('女生在海边，人物只占画高5%','女生在海边，人物只占画高5%，背景是红还是蓝？'):
            report=make(text)
            self.assertIn('/scale-',report['options'][0]['id'])
            self.assertEqual(report['policy']['exact_scale'],.05)

    def test_autonomous_creation_does_not_default_focal_but_explicit_shot_keeps_optics(self):
        from tempfile import TemporaryDirectory
        report=make('女生在海边')
        selected=report['options'][0]
        fields=selected['scene']['fields']
        self.assertNotIn('camera.lens_mm',fields)
        self.assertNotIn('焦距：',selected['prompt'])
        self.assertEqual(selected['policy']['optical_choice']['status'],'suggested_not_applied')
        self.assertIsInstance(selected['policy']['optical_choice']['candidate_equivalent_focal_mm'],int)
        explicit=make('女生在海边，85mm')
        f=explicit['options'][0]['scene']['fields']['camera.lens_mm']
        self.assertEqual(f['value'],85)
        self.assertIn('85',explicit['options'][0]['prompt'])
        self.assertEqual(explicit['options'][0]['policy']['optical_choice']['status'],'author_preserved')
        base={'goal':'女生在海边','profile':'portrait','detail_level':'core','fields':{'scene':record('海边'),'aspect_ratio':record('4:5')}}
        result=run_cli('shot-options','-','--expand','--explore','natural-snapshot','--select','natural-snapshot/waist-center','--json',data=json.dumps(base,ensure_ascii=False))
        self.assertEqual(result.returncode,0,result.stdout)
        prior=json.loads(result.stdout)
        self.assertEqual(prior['fields']['camera.equivalent_focal_mm']['value'],70)
        self.assertNotIn('camera.lens_mm',prior['fields'])
        # History cannot count exact same geometry as novel just because auto
        # creation leaves the lens open and explicit exploration chose one.
        with TemporaryDirectory() as temp:
            path=__import__('pathlib').Path(temp)/'prior.json';path.write_text(json.dumps(prior,ensure_ascii=False))
            result=run_cli('create','女生在海边','--avoid',str(path),'--json')
            self.assertEqual(result.returncode,0,result.stdout)
            next_option=json.loads(result.stdout)['options'][0]
            self.assertNotEqual(next_option['id'],'natural-snapshot/waist-center')
            self.assertNotIn('camera.lens_mm',next_option['scene']['fields'])

    def test_additional_affirmative_eye_closure_phrases_withhold_coupled_defaults(self):
        for phrase in ('合上双眼','合上眼睛','双眼合上','闭上眼'):
            with self.subTest(phrase=phrase):
                report=make('女生在海边，'+phrase)
                option=report['options'][0]
                self.assertIn(phrase,option['prompt'])
                self.assertNotIn('看向画外',option['prompt'])
                for axis in ('gaze','expression','physiology'):
                    self.assertNotEqual(option['scene']['fields'].get('subjects.a.'+axis,{}).get('source'),SOURCE)
                self.assertTrue(any(row['fact']=='eyes' and row['state']=='affirmed' for row in report['policy']['evidence']))
        ordinary=make('女生在海边')['options'][0]
        self.assertNotIn('subjects.a.gaze',ordinary['scene']['fields'])
        for text in ('女生在海边，合上双眼？','女生在海边，牌子写着“合上双眼”','女生在海边，不要合上双眼'):
            with self.subTest(text=text):
                report=make(text)
                self.assertFalse(any(row['fact']=='eyes' and row['state']=='affirmed' for row in report['policy']['evidence']))

    def test_unresolved_author_text_withholds_new_actor_semantics(self):
        text='女生在海边，嘴角凝住'
        report=make(text);option=report['options'][0]
        self.assertTrue(report['questions'])
        self.assertIn('嘴角凝住',option['prompt'])
        self.assertTrue(option['policy']['unresolved_author_text'])
        for axis in ('expression','physiology','gaze','pose','hand_gesture','hair_style','ornament','skin_finish'):
            self.assertNotEqual(option['scene']['fields'].get('subjects.a.'+axis,{}).get('source'),SOURCE)
        self.assertTrue(any(r['reason']=='unresolved_author_text' for r in option['policy']['skipped']))
        base={'goal':text,'profile':'portrait','detail_level':'core','fields':{'scene':record('海边'),'aspect_ratio':record('4:5')}}
        result=run_cli('shot-options','-','--expand','--explore','natural-snapshot','--select','natural-snapshot/waist-center','--json',data=json.dumps(base,ensure_ascii=False))
        self.assertEqual(result.returncode,0,result.stdout)
        self.assertNotIn('subjects.a.expression',json.loads(result.stdout)['fields'])
