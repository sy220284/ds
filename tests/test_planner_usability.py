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

    def test_words_in_quotes_or_scene_objects_are_not_controls(self):
        p,f=self.fields('成年女子拿着写有“16:9 35mm”的卡片，身穿半身裙，墙上挂着远景画作')
        self.assertIsNone(f.get('camera.lens_mm',{}).get('value'))
        self.assertIsNone(f.get('aspect_ratio',{}).get('value'))
        self.assertIsNone(f.get('framing',{}).get('value'))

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
