"""Plan previews are conservative, offline, and never change authored decisions."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class IntentPlannerTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('ds.intent_planner'), 'offline planner entry point is missing')
        from ds.intent_planner import plan_intent, apply_plan, PlanError
        return plan_intent, apply_plan, PlanError

    def plan(self, request, scene=None):
        return self.api()[0](request, scene=scene)

    def value(self, plan, path):
        return plan['candidates'][0]['scene']['fields'].get(path, {}).get('value')

    def test_preview_is_explicit_apply_and_keeps_unknowns(self):
        p = self.plan('女生在螺旋楼梯上回眸，画幅3:4，全身')
        self.assertFalse(p['applied'])
        self.assertEqual(p['scope'], 'single_frame_prompt_only')
        self.assertFalse(p['candidates'][0]['ready'])
        self.assertTrue(p['candidates'][0]['next'])
        self.assertEqual(self.value(p, 'aspect_ratio'), '3:4')
        self.assertEqual(p['constraints']['subject_count'], 1)
        self.assertIsNone(self.value(p, 'subjects.a.expression'))
        self.assertIsNone(self.value(p, 'subjects.a.physiology'))
        self.assertNotIn('production', p['candidates'][0]['scene'])
        self.assertTrue(any(r['kind']=='template' and not r['applied'] for r in p['choices']))
        result = self.api()[1](p, 'literal')
        self.assertEqual(result, p['candidates'][0]['scene'])

    def test_full_structured_brief_compiles_after_explicit_apply(self):
        from ds.compiler import compile_scene
        scene = json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        request = {k: deepcopy(scene[k]) for k in ['goal','profile','fields']}
        request['subjects'] = ['a']
        p = self.plan(request)
        self.assertTrue(p['candidates'][0]['ready'], p['candidates'][0]['next'])
        self.assertTrue(compile_scene(self.api()[1](p, 'literal'))['ok'])

    def test_false_positive_scope_cases(self):
        for text in ('女生穿半身裙', '女生站在墙上远景画作前', '手机屏幕上的女孩回眸'):
            with self.subTest(text=text):
                p = self.plan(text)
                self.assertIsNone(self.value(p, 'framing'))
        for text in ('女生站在旋梯旁回头', '女生站在旋梯上方阳台回头'):
            p = self.plan(text)
            self.assertNotIn('production', p['candidates'][0]['scene'])
            self.assertFalse(any(c.get('eligible') for c in p['choices'] if c['kind']=='template'))
        p = self.plan('女生拿着写有3:4的卡片')
        self.assertIsNone(self.value(p, 'aspect_ratio'))
        p = self.plan('道具文字3:4，女生回眸')
        self.assertIsNone(self.value(p, 'aspect_ratio'))

    def test_negative_clause_does_not_erase_positive_subject(self):
        p = self.plan('成年女子站在旋梯旁，不在旋梯上，不回头，也不屏息')
        self.assertEqual(p['constraints']['subject_count'], 1)
        self.assertIsNone(self.value(p, 'subjects.a.head_pose'))
        self.assertIsNone(self.value(p, 'subjects.a.physiology'))
        self.assertFalse(any(x['id']=='phys-breath-held-throat' for x in p['choices']))
        self.assertIn('不屏息', self.value(p, 'negative'))

    def test_representation_is_not_physical_person(self):
        p = self.plan('拍一部手机，手机屏幕上的女孩回眸')
        self.assertEqual(p['constraints']['subject_count'], 0)
        self.assertFalse(any(k.startswith('subjects.') for k in p['candidates'][0]['scene']['fields']))
        self.assertFalse(any(c['id']=='action-step-stop-turn' for c in p['choices']))

    def test_seated_turn_does_not_suggest_walking(self):
        p = self.plan('成年女生坐在木椅回头，画幅3:4，全身')
        self.assertIn('坐', self.value(p, 'subjects.a.pose'))
        self.assertNotIn('行走', str(p['candidates']))
        self.assertFalse(any(c['id']=='action-step-stop-turn' for c in p['choices']))

    def test_two_full_people_do_not_become_closeup(self):
        p = self.plan('两位成年女性在楼梯旁，双人全身，画幅3:4')
        self.assertEqual(p['constraints']['subject_count'], 2)
        for c in p['candidates']:
            self.assertIn('全身', c['scene']['fields']['framing']['value'])
            self.assertEqual(len({k.split('.')[1] for k in c['scene']['fields'] if k.startswith('subjects.')}),2)
        self.assertFalse(any(c.get('eligible') for c in p['choices'] if c['kind']=='template'))

    def test_authored_fields_na_and_locks_never_replaced(self):
        scene = json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        scene['fields']['subjects.a.physiology'] = {'status':'not_applicable', 'value':None}
        scene['fields']['aspect_ratio']['locked'] = True
        before = deepcopy(scene)
        p = self.plan('一个女生看镜头，屏息，画幅16:9', scene)
        self.assertEqual(scene, before)
        self.assertTrue(p['conflicts'])
        out = p['candidates'][0]['scene']
        self.assertEqual(out['fields'], scene['fields'])
        self.assertEqual(out['goal'], scene['goal'])
        with self.assertRaises(self.api()[2]): self.api()[1](p,'literal',scene=scene)

    def test_existing_subject_count_is_hard_constraint(self):
        scene = json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        p = self.plan('双人全身，画幅3:4', scene)
        self.assertTrue(any(x['code']=='subject_count_conflict' for x in p['conflicts']))
        self.assertEqual(p['candidates'], [])

    def test_stale_tampered_or_unspecified_selection_rejected(self):
        _, apply, error = self.api()
        scene = json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        p = self.plan('屏息', scene)
        changed = deepcopy(scene); changed['goal'] += '变更'
        with self.assertRaises(error): apply(p, 'literal', scene=changed)
        with self.assertRaises(error): apply(p, 'literal')
        with self.assertRaises(error): apply(p, '')
        damaged = deepcopy(p); damaged['candidates'][0]['scene']['fields']['light']['value']='擅自更改'
        with self.assertRaises(error): apply(damaged, 'literal', scene=scene)

    def test_explicit_asset_batch_uses_catalog_but_not_defaults(self):
        p = self.plan({'text':'女生看镜头，画幅3:4', 'selections':[{'id':'gaze-camera','subject':'a'}]})
        self.assertIn('selected', [x['id'] for x in p['candidates']])
        selected = next(x for x in p['candidates'] if x['id']=='selected')
        self.assertEqual(selected['scene']['fields']['subjects.a.gaze']['source'], 'asset:gaze-camera')
        self.assertIsNone(selected['scene']['fields'].get('subjects.a.expression', {}).get('value'))

    def test_bounds_and_conflicting_explicit_fields_are_reported(self):
        for bad in ('女生，画幅0:4', '女生，画幅3:4，画幅16:9', '女生，全身，面部特写'):
            with self.subTest(bad=bad):
                p = self.plan(bad)
                self.assertTrue(p['conflicts'])
                self.assertEqual(p['candidates'], [])

    def test_unknown_words_are_not_claimed_complete(self):
        p = self.plan('给我一张轻盈的梦')
        self.assertTrue(p['questions'])
        self.assertFalse(p['candidates'][0]['ready'])
        self.assertIsNone(self.value(p, 'style'))
        self.assertEqual(p['constraints']['subject_count'], 0)

    def test_natural_photographic_controls_have_provenance(self):
        p = self.plan('成年女生，场景：窗边书房；服装：蓝色衬衫；发型：黑色长发；光线：窗边柔光；配色：蓝白；画风：真实摄影；构图：右侧三分；景别：半身；画幅3:4；50mm镜头；平视；看镜头')
        self.assertEqual(self.value(p,'camera.lens_mm'),50)
        self.assertEqual(self.value(p,'camera.angle'),'平视')
        self.assertEqual(self.value(p,'subjects.a.clothing'),'蓝色衬衫')
        self.assertEqual(self.value(p,'light'),'窗边柔光')
        self.assertTrue(p['candidates'][0]['evidence'])

    def test_cli_three_step_writes_only_explicit_outputs(self):
        scene = json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        request = {k:scene[k] for k in ['goal','profile','fields']}
        request['subjects']=['a']
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); (d/'request.json').write_text(json.dumps(request))
            def run(*args):
                return subprocess.run([sys.executable,'-m','ds',*args],cwd=ROOT,capture_output=True,text=True)
            p=run('plan',str(d/'request.json'),'--out',str(d/'plan.json'))
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            p=run('apply-plan',str(d/'plan.json'),'--candidate','literal','--out',str(d/'scene.json'))
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            p=run('compile',str(d/'scene.json'))
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            self.assertIn('画面',p.stdout)
            old=(d/'scene.json').read_text()
            p=run('apply-plan',str(d/'plan.json'),'--candidate','literal','--out',str(d/'scene.json'))
            self.assertNotEqual(p.returncode,0)
            self.assertEqual(old,(d/'scene.json').read_text())

    def test_negation_inside_subject_clause_is_not_positive_cue(self):
        p=self.plan('成年女生不回头也不屏息，画幅3:4')
        self.assertEqual(p['constraints']['subject_count'],1)
        self.assertIsNone(self.value(p,'subjects.a.head_pose'))
        self.assertIsNone(self.value(p,'subjects.a.physiology'))
        self.assertFalse(any(x['id'] in ('action-step-stop-turn','phys-breath-held-throat','bms-head-left-part-turn') for x in p['choices']))
        self.assertIn('不回头',self.value(p,'negative'))

    def test_explicit_selection_cannot_turn_seated_person_into_step(self):
        p=self.plan({'text':'女生坐在木椅回头','selections':[{'id':'action-step-stop-turn','subject':'a'}]})
        self.assertFalse(any(c['id']=='selected' for c in p['candidates']))
        self.assertTrue(any(x['code']=='plan_asset_context' for x in p['conflicts']))

    def test_existing_umbrella_lock_prevents_detail_write(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        scene['fields']['subjects.a.appearance']['locked']=True
        p=self.plan({'goal':'眼睛颜色','profile':'portrait','subjects':['a'],
                     'fields':{'subjects.a.iris_color':{'value':'蓝色','status':'specified'}}},scene)
        self.assertTrue(any(c['code']=='locked_field' for c in p['conflicts']))
        self.assertNotIn('subjects.a.iris_color',p['candidates'][0]['scene']['fields'])

    def test_structured_brief_can_derive_declared_subject_from_fields(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        p=self.plan({k:scene[k] for k in ['goal','profile','fields']})
        self.assertTrue(p['candidates'][0]['ready'])
        self.assertEqual(p['constraints']['subject_count'],1)

    def test_ambiguous_embedded_representation_is_not_instantiated(self):
        for text in ('手机屏幕上有一个女孩回头','墙上海报中的一位成年女性回眸','照片里两个人回头'):
            with self.subTest(text=text):
                p=self.plan(text)
                self.assertEqual(p['constraints']['subject_count'],0)
                self.assertFalse(any(k.startswith('subjects.') for k in p['candidates'][0]['scene']['fields']))

    def test_malformed_field_is_value_error_not_attribute_error(self):
        with self.assertRaises(ValueError):
            self.plan({'text':'女生','fields':{'subjects.a.appearance':'invalid record'}})

    def test_failed_apply_does_not_create_destination(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); plan=self.plan('女生，画幅0:4'); (d/'p.json').write_text(json.dumps(plan))
            p=subprocess.run([sys.executable,'-m','ds','apply-plan',str(d/'p.json'),'--candidate','literal','--out',str(d/'s.json')],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(p.returncode,2,p.stdout+p.stderr)
            self.assertFalse((d/'s.json').exists())

    def test_apply_refuses_conflicts_instead_of_silently_compiling_old_scene(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        p=self.plan('画幅16:9',scene)
        self.assertTrue(p['conflicts'])
        with self.assertRaises(self.api()[2]):
            self.api()[1](p,'literal',scene=scene)

    def test_start_mentions_reversible_intent_path(self):
        p=subprocess.run([sys.executable,'-m','ds','start'],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(p.returncode,0)
        self.assertIn('ds plan',p.stdout)
        self.assertIn('ds apply-plan',p.stdout)


    def test_routed_object_goal_keeps_intent_without_clothing_prefix(self):
        # 回归护栏：伞被路由拒绝后，残留投影保留「透明伞」意图但剥掉误导性的「服装：」前缀。
        plan,_,_=self.api()
        p=plan({'text':'场景：雨夜便利店门口；服装：透明伞；画幅9:16。女生撑伞回头'})
        scene=p['candidates'][0]['scene']
        scene['fields']['composition']={'value':'人物中景偏右','status':'specified'}
        scene['fields']['framing']={'value':'中景','status':'specified'}
        scene['fields']['style']={'value':'写实摄影','status':'specified'}
        from ds.compiler import compile_scene
        prompt=compile_scene(scene)['prompt']
        self.assertNotIn('服装：',prompt)
        self.assertIn('透明伞',prompt)

    def test_held_object_never_routes_into_clothing(self):
        # 回归护栏：伞/箱/包等手持物件不进服装字段，转待答并指路 wardrobe。
        plan,_,_=self.api()
        p=plan({'text':'场景：书店门口；服装：透明伞；画幅3:4。女生撑伞'})
        fields=p['candidates'][0]['scene']['fields']
        self.assertNotIn('subjects.a.clothing',fields)
        self.assertTrue(any('wardrobe' in q['message'] for q in p['questions']))

    def test_clothing_words_with_object_prefix_are_not_misrouted(self):
        # 回归护栏：手持物件判定按末字锚定，不误伤以物件字开头的正常服装。
        from ds.intent_planner import _HELD_OBJECT
        for garment in ('灯芯绒外套','书卷气长衫','箱型轮廓大衣','高领毛衫','风衣'):
            self.assertIsNone(_HELD_OBJECT.match(garment), garment)
        for held in ('透明伞','油纸伞','一盏铜灯','旧书','花束','手提包'):
            self.assertIsNotNone(_HELD_OBJECT.match(held), held)

    def test_unresolved_questions_are_deduplicated(self):
        # 回归护栏：同一未解析子句只问一次。
        plan,_,_=self.api()
        p=plan({'text':'女生站在庭院里，手持一盏旧铜灯'})
        texts=[q.get('text') for q in p['questions']]
        self.assertEqual(len(texts),len(set(texts)))

    def test_absurd_aspect_ratio_is_rejected(self):
        # 回归护栏：格式合法但数值荒谬的画幅（99999:1）不透传；合理值不受影响。
        plan,_,_=self.api()
        r=plan({'text':'场景：海边；画幅：99999:1'})
        self.assertFalse(r['candidates'], r['conflicts'])
        ok=plan({'text':'场景：海边；画幅：9:16'})
        self.assertEqual(ok['candidates'][0]['scene']['fields']['aspect_ratio']['value'],'9:16')

    def test_multi_person_connector_prompts_subject_declaration(self):
        # 回归护栏：「女生和男生都在」提示多主体显式声明；单人句与显式双主体不误提示。
        plan,_,_=self.api()
        r=plan({'text':'场景：书店；女生和男生都在；女生回头'})
        self.assertTrue(any('多个人物词' in q['message'] for q in r['questions']))
        self.assertFalse(any('多个人物词' in q['message'] for q in plan({'text':'场景：海边；女生看海'})['questions']))
        self.assertFalse(any('多个人物词' in q['message'] for q in plan({'text':'场景：海边；女生和男生都在','subjects':['a','b']})['questions']))
