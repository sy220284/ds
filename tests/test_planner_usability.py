"""Cold-start regressions from real single-frame briefs, not asset defaults."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from ds.intent_planner import plan_intent

ROOT = Path(__file__).resolve().parents[1]

class PlannerUsabilityTests(unittest.TestCase):
    def fields(self, text):
        p=plan_intent(text)
        self.assertFalse(p['conflicts'],p['conflicts'])
        return p,p['candidates'][0]['scene']['fields']

    def test_labels_preserve_commas_and_common_label_aliases(self):
        p,f=self.fields('一位成年女子；外貌：鹅蛋脸，颧骨平缓，下巴圆润；神态：微笑，嘴角放松；视线：看向手中的杯子；焦距：50mm；构图：人物右三分位，左侧海面留白；配色：蓝灰海水，暖棕木凳')
        self.assertEqual(f['subjects.a.appearance']['value'],'一位成年女子；鹅蛋脸，颧骨平缓，下巴圆润')
        self.assertEqual(f['subjects.a.expression']['value'],'微笑，嘴角放松')
        self.assertEqual(f['subjects.a.gaze']['value'],'看向手中的杯子')
        self.assertEqual(f['camera.lens_mm']['value'],50)
        self.assertIn('左侧海面留白',f['composition']['value'])
        self.assertFalse(p['questions'],p['questions'])

    def test_natural_documentary_brief_keeps_independent_axes(self):
        p,f=self.fields('一位65岁的银发老人坐在海边木凳上修补渔网，微笑看着手中的网眼。清晨柔和侧光，写实纪实摄影，横幅16:9，全身，35mm平视。蓝灰海水和暖棕木凳，前景少量渔网，人物位于右三分线，左侧留白')
        self.assertEqual(p['constraints']['subject_count'],1)
        self.assertIn('65岁',f['subjects.a.appearance']['value'])
        self.assertNotIn('修补',f['subjects.a.appearance']['value'])
        self.assertEqual(f['subjects.a.hair']['value'],'银发')
        self.assertIn('坐在',f['subjects.a.pose']['value'])
        self.assertIn('修补渔网',f['subjects.a.action']['value'])
        self.assertEqual(f['subjects.a.expression']['value'],'微笑')
        self.assertIn('网眼',f['subjects.a.gaze']['value'])
        self.assertEqual(f['camera.lens_mm']['value'],35)
        self.assertEqual(f['camera.angle']['value'],'平视')
        self.assertIn('留白',f['composition']['value'])
        self.assertIn('海边',f['scene']['value'])
        self.assertLessEqual(len(p['candidates'][0]['next']),5)
        self.assertFalse(any('production' in k for k in f))
        self.assertNotIn('production',p['candidates'][0]['scene'])
        self.assertFalse(any(c['id']=='off-center-corridor' for c in p['choices']))

    def test_no_people_scope_does_not_negate_positive_scene(self):
        p,f=self.fields('无人山谷里的一条溪流，水彩画，横幅16:9，远景，清晨柔和光线，青绿与浅蓝，S形构图')
        self.assertEqual(p['constraints']['subject_count'],0)
        self.assertIn('山谷',f['scene']['value'])
        self.assertNotIn('山谷',f.get('negative',{}).get('value',''))
        self.assertNotIn('溪流',f.get('negative',{}).get('value',''))
        self.assertFalse(any(q['path']=='subjects' for q in p['questions']))

    def test_product_request_does_not_ask_for_person(self):
        p,f=self.fields('产品：一只陶瓷杯，杯面绘有女孩图案；场景：白色桌面；画风：商业摄影')
        self.assertEqual(p['constraints']['profile'],'product')
        self.assertEqual(p['constraints']['subject_count'],0)
        self.assertFalse(any(q['path']=='subjects' for q in p['questions']))
        self.assertIn('女孩图案',f['product']['value'])

    def test_incidental_cup_does_not_convert_landscape_into_product(self):
        p,_=self.fields('无人山谷里的一条溪流，旁边木桌上一只白瓷杯，水彩画，远景，S形构图，3:4')
        self.assertEqual(p['constraints']['profile'],'scene')

    def test_words_in_quotes_or_scene_objects_are_not_controls(self):
        p,f=self.fields('成年女子拿着写有“16:9 35mm”的卡片，身穿半身裙，墙上挂着远景画作')
        self.assertIsNone(f.get('camera.lens_mm',{}).get('value'))
        self.assertIsNone(f.get('aspect_ratio',{}).get('value'))
        self.assertIsNone(f.get('framing',{}).get('value'))

    def test_preserved_labels_do_not_hide_identity_or_crop_conflicts(self):
        for text in ('女生；外貌：30岁的成年男性；画幅3:4',
                     '一位25岁的女生；外貌：30岁的成年女性；画幅3:4',
                     '女生；景别：全身，面部特写；画幅3:4'):
            p=plan_intent(text)
            self.assertTrue(p['conflicts'],text)
            self.assertFalse(p['candidates'])
        p,_=self.fields('女生；景别：全身，不要面部特写；画幅3:4')
        self.assertFalse(p['conflicts'])

    def test_core_default_keeps_optional_details_without_demanding_them(self):
        text='一位成年女生在海边回眸，右三分构图，左侧留白，全身，竖幅3:4，自然摄影'
        p,f=self.fields(text)
        self.assertEqual(p['constraints']['detail_level'],'core')
        self.assertTrue(p['candidates'][0]['ready'],p['candidates'][0]['next'])
        self.assertNotIn('subjects.a.physiology',f)
        self.assertNotIn('subjects.a.clothing',f)
        professional=plan_intent({'text':text,'detail_level':'professional'})
        self.assertFalse(professional['candidates'][0]['ready'])
        self.assertIn('subjects.a.clothing',[x['path'] for x in professional['candidates'][0]['next']])

    def test_product_and_landscape_only_ask_for_missing_picture_decisions(self):
        for text in (
            '一只白瓷杯在木桌上，柔和侧光，浅灰背景，商业静物摄影，横幅3:2',
            '无人山谷里的一条溪流，清晨薄雾，水彩画，竖幅3:4',
        ):
            p,f=self.fields(text)
            self.assertFalse(p['questions'],p['questions'])
            self.assertEqual({x['path'] for x in p['candidates'][0]['next']},{'composition','framing'})
            self.assertEqual(p['constraints']['subject_count'],0)

    def test_existing_professional_scene_is_not_silently_downgraded(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        p=plan_intent('屏息',scene=scene)
        self.assertEqual(p['constraints']['detail_level'],'professional')
        p=plan_intent({'text':'屏息','detail_level':'core'},scene=scene)
        self.assertTrue(any(c['code']=='detail_level_conflict' for c in p['conflicts']))
        self.assertFalse(p['candidates'])

    def test_simple_natural_cli_three_commands_compile_without_invented_details(self):
        with tempfile.TemporaryDirectory() as d:
            plan=Path(d)/'plan.json'; scene=Path(d)/'scene.json'
            run=lambda *args: subprocess.run([sys.executable,'-m','ds',*args],cwd=ROOT,capture_output=True,text=True)
            p=run('plan','--text','成年女性在公园，中心构图，全身，竖幅3:4，自然摄影','--out',str(plan))
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            self.assertTrue(json.loads(p.stdout)['candidates'][0]['ready'])
            p=run('apply-plan',str(plan),'--candidate','literal','--out',str(scene))
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            p=run('compile',str(scene),'--prompt-style','compact')
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            self.assertNotIn('屏息',p.stdout)
            self.assertNotIn('蓝色衬衫',p.stdout)
            self.assertIn('公园',p.stdout)

    def test_summary_keeps_explicit_selection_and_existing_source_argument(self):
        from ds.intent_planner import summarize_plan
        p=plan_intent({'text':'女生看镜头，画幅3:4','selections':[{'id':'gaze-camera','subject':'a'}]})
        summary=summarize_plan(p,saved_path='chosen.json')
        self.assertIn('--candidate selected',summary['next_commands'][0])
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        p=plan_intent('屏息',scene=scene)
        summary=summarize_plan(p,saved_path='p.json',source_path='current scene.json')
        import shlex
        args=shlex.split(summary['next_commands'][0])
        self.assertEqual(args[args.index('--scene')+1],'current scene.json')

    def test_cli_saved_plan_summary_and_verbose_compatibility(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'plan.json'
            run=lambda *args: subprocess.run([sys.executable,'-m','ds',*args],cwd=ROOT,capture_output=True,text=True)
            result=run('plan','--text','成年女子，场景：书房；画幅3:4','--out',str(path))
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            summary=json.loads(result.stdout)
            self.assertEqual(summary['view'],'summary')
            self.assertEqual(summary['candidates'][0]['id'],'literal')
            self.assertNotIn('scene',summary['candidates'][0])
            self.assertIn('scene',json.loads(path.read_text())['candidates'][0])
            result=run('apply-plan',str(path),'--candidate','literal')
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result=run('plan','--text','成年女子','--verbose')
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('scene',json.loads(result.stdout)['candidates'][0])

if __name__=='__main__': unittest.main()
