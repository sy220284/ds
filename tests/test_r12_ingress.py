"""R12 malformed inputs and exact whole-frame exclusion semantics through CLI."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.catalog import import_skill
from test_catalog import build_zip

ROOT = Path(__file__).resolve().parents[1]

def cli(*args):
    p = subprocess.run([sys.executable, "-m", "ds", *map(str,args), "--json"],
                       cwd=ROOT, capture_output=True, text=True)
    assert "Traceback" not in p.stderr, p.stderr
    return p.returncode, json.loads(p.stdout)

def field(value):
    return {"status":"specified","value":value}

class IngressTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.scene_path = self.root / 'scene.json'
        self.scene = json.loads((ROOT/'examples/00-portrait-single.json').read_text())

    def write_scene(self):
        self.scene_path.write_text(json.dumps(self.scene,ensure_ascii=False))

    def test_bad_catalog_search_and_show(self):
        archive = self.root/'source.zip'
        pack = self.root/'pack'
        build_zip(archive)
        import_skill(archive,pack)
        path=pack/'catalog.json'
        good=json.loads(path.read_text())
        for group,key,value in [('categories','name',None),('entries','aliases',[14]),('entries','dimensions',3),
                                ('categories','aliases',[14]),('categories','dimensions',3),('entries','aliases',[chr(0xd800)])]:
            with self.subTest(group=group,key=key):
                bad=copy.deepcopy(good)
                if value is None: bad[group][0].pop(key)
                else: bad[group][0][key]=value
                path.write_text(json.dumps(bad))
                for args in [('search','纸雕'),('show',good['entries'][0]['id'])]:
                    rc,out=cli(*args,'--catalog',path)
                    self.assertNotEqual(rc,0)
                    self.assertEqual(out['error']['code'],'source_error')
                    self.assertIn(key,out['error']['message'])
        good['entries'][0]['aliases']=['custom synonym']
        good['entries'][0]['dimensions']=['custom-axis']
        path.write_text(json.dumps(good))
        rc,out=cli('search','custom synonym','--catalog',path)
        self.assertEqual(rc,0)
        self.assertEqual(out[0]['id'],good['entries'][0]['id'])

    def test_scene_numeric_arrays_are_not_descriptive(self):
        self.scene['fields']['scene']=field([1,2,3])
        self.write_scene()
        for command in ['validate','compile']:
            rc,out=cli(command,self.scene_path,*(['--strict'] if command=='validate' else ['--delivery']))
            self.assertNotEqual(rc,0)
            self.assertFalse(out['ok'])
            self.assertIn('INVALID_VALUE',{r['code'] for r in out['issues']})
            self.assertFalse(out.get('prompt'))

    def test_scene_text_and_controls_and_palette_types_remain(self):
        for value in ('窗边', ['窗边','木桌'], {'description':'窗边'},
                      {'controls':{'atmospheric_media':[{'medium':'mist','region':'远景'}]}}):
            with self.subTest(value=value):
                self.scene['fields']['scene']=field(value)
                self.scene['fields']['palette']=field(['浅蓝','木色'])
                self.write_scene()
                rc,out=cli('compile',self.scene_path,'--delivery')
                self.assertEqual(rc,0,out)

    def test_invalid_recommend_summary_keeps_reason(self):
        self.scene['fields']['aspect_ratio']=field('bad')
        self.write_scene()
        for options in (['--summary'],['--out',self.root/'report.json']):
            rc,out=cli('recommend',self.scene_path,'--atlas',*options)
            self.assertEqual(out['status'],'disabled')
            self.assertIn('INVALID_ASPECT_RATIO',{r['code'] for r in out['reasons']})
            self.assertIn('ds validate SCENE --json',out['next'])
            if options[0]=='--out':
                report=json.loads(options[1].read_text())
                self.assertEqual(out['reasons'],report['reasons'])

    def test_color_exclusions_are_not_affirmations(self):
        for positive,negative,conflict in [
            ('全彩照片','纯黑白摄影',False),
            ('纯黑白摄影','全彩照片',False),
            ('全彩照片','全彩照片',True),
            ('纯黑白摄影','纯黑白摄影',True),
            ('全彩照片','不要全彩照片',True),
            ('全彩','全画面不得出现任何彩色',True),
            ('纯黑白摄影','全画面不得出现任何彩色',False),
            ('纯黑白摄影','不要纯黑白摄影',True),
            ('full color','monochrome',False),
            ('monochrome','full color',False),
            ('full color','no full color',True),
            ('monochrome','no monochrome',True),
            ('Full Color','No Full Color.',True),
            ('全彩照片',['纯黑白摄影','背景全彩照片'],False),
            ('全彩照片',['不要纯黑白摄影','全彩照片'],True),
            ('全彩照片','“全彩照片”',False),
            ('全彩照片','全彩照片？',False),
            ('全彩照片',{'scope':'background','description':'全彩照片'},False),
            ('纯黑白摄影','背景全彩照片',False),
            ('全彩照片','招牌上的“全彩照片”',False),
            ('全彩照片','人物衣服黑白条纹',False),
            ({'scope':'whole_frame','color_mode':'full_color'},
             {'scope':'whole_frame','color_mode':'grayscale'},False),
            ({'scope':'whole_frame','color_mode':'full_color'},
             {'scope':'background','color_mode':'full_color'},False),
        ]:
            with self.subTest(positive=positive,negative=negative):
                self.scene['fields']['palette']=field(positive)
                self.scene['fields']['negative']=field(negative)
                self.write_scene()
                rc,out=cli('validate',self.scene_path,'--strict')
                self.assertEqual(rc!=0,conflict,out)

    def test_positive_conflicts_remain_without_negative_short_circuit(self):
        self.scene['fields']['palette']=field('全彩照片')
        self.scene['fields']['style']=field('纯黑白摄影')
        self.scene['fields']['negative']=field('纯黑白摄影')
        self.write_scene()
        rc,out=cli('validate',self.scene_path,'--strict')
        self.assertNotEqual(rc,0)
        self.assertTrue(any(r['code']=='COHERENCE_COLOR_CONFLICT'
                            and 'style' in r['related_paths'] for r in out['issues']))

    def test_compatible_negative_preserved_in_compiled_prompt(self):
        self.scene['fields']['palette']=field('全彩照片')
        self.scene['fields']['negative']=field(['纯黑白摄影','不要出现额外文字'])
        self.write_scene()
        rc,out=cli('compile',self.scene_path,'--delivery')
        self.assertEqual(rc,0,out)
        for text in ('全彩照片','纯黑白摄影','不要出现额外文字'):
            self.assertIn(text,out['prompt'])

    def test_color_mode_exclusion_is_not_saturation_or_any_color_exclusion(self):
        for positive, negative, conflict in (
            ('全彩照片','全画面高饱和多彩配色',False),
            ('全画面高饱和多彩配色','全彩照片',False),
            ('全画面高饱和多彩配色','全画面高饱和多彩配色',True),
            ('全画面高饱和多彩配色','全画面高饱和配色',True),
            ('全画面高饱和配色','全画面高饱和多彩配色',False),
            ({'scope':'background','color_mode':'full_color'},'全彩照片',False),
            ('全画面高饱和多彩配色','全画面不得出现任何彩色',True),
            ({'scope':'whole_frame','color_mode':'full_color'},'全画面高饱和多彩配色',False),
        ):
            with self.subTest(positive=positive,negative=negative):
                self.scene['fields']['palette']=field(positive)
                self.scene['fields']['negative']=field(negative)
                self.write_scene()
                for command, option in [('validate','--strict'),('compile','--delivery')]:
                    rc,out=cli(command,self.scene_path,option)
                    self.assertEqual(rc!=0,conflict,out)
                    if conflict:
                        self.assertIn('COHERENCE_COLOR_CONFLICT',{r['code'] for r in out['issues']})

    def test_absolute_color_ban_distinct_from_full_color_mode_for_registered_recipes(self):
        from ds.methods import render_method
        for identity,params,has_color in (
            ('atl-06-c3ca280ef77e',{},True),
            ('ds-aesthetic-colour-treatment',{},True),
            ('ds-aesthetic-colour-treatment',{'strength_pct':0},False),
            ('ds-post-local-colour-mist',{'region':'背景空隙','tint':'低饱和暗红'},True),
            ('ds-post-local-colour-mist',{'region':'背景空隙','tint':'中性灰'},False),
        ):
            for negative,conflict in [('全画面不得出现任何彩色',has_color),('全彩照片',False)]:
                with self.subTest(identity=identity,negative=negative,params=params):
                    original=self.scene['fields'].copy()
                    item=render_method(identity,params)
                    self.scene['fields'][item['target']]={**field(item['instruction']),'source':'method:'+identity}
                    self.scene['fields']['negative']=field(negative)
                    self.write_scene()
                    for command,option in [('validate','--strict'),('compile','--delivery')]:
                        rc,out=cli(command,self.scene_path,option)
                        self.assertEqual(rc!=0,conflict,out)
                        if conflict:
                            self.assertTrue(any(r['code']=='COHERENCE_COLOR_CONFLICT' and identity in r['message']
                                                for r in out['issues']))
                    self.scene['fields']=original

    def test_explicit_scene_description_type(self):
        for description in ([1,2,3],3,{'x':1},['窗边',False]):
            with self.subTest(description=description):
                self.scene['fields']['scene']=field({'description':description})
                self.write_scene()
                for command,option in [('validate','--strict'),('compile','--delivery')]:
                    rc,out=cli(command,self.scene_path,option)
                    self.assertNotEqual(rc,0,out)
                    self.assertIn('INVALID_VALUE',{r['code'] for r in out['issues']})
        for value in ({'description':['窗边','木桌']},{'description':'窗边','controls':{'atmospheric_media':[{'medium':'mist','region':'远景'}]}},
                      {'coordinates':{'x':1,'y':2}}):
            self.scene['fields']['scene']=field(value)
            self.write_scene()
            rc,out=cli('compile',self.scene_path,'--delivery')
            self.assertEqual(rc,0,out)
