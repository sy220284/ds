"""Cross-entrance consistency for independently authored prompts and handoff."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.compiler import compile_scene
from ds.delivery_contract import audit_delivery
from ds.frame_review import frame_review_plan, review_frame
from ds.rounds import start_round
from ds.series import audit_series
from ds.workflow import WorkflowError
from test_method_cli import run
from test_compiler import field
from test_visual_lock_resolution import spec, identity


class IndependentCastRoundTests(unittest.TestCase):
    def base(self):
        scene = identity()
        scene.pop('refs'); scene['production'].pop('reference_bindings')
        scene['fields']['subjects.a.appearance']['value'] = '椭圆脸的虚构成年人'
        scene['production']['cast']['a']['body'] = '窄肩体型'
        scene['production']['cast']['a']['marks'] = '脸颊浅痣'
        return scene

    def test_appearance_rewrite_needs_explicit_cast_axis_decisions_not_conflicting_cues(self):
        scene = self.base()
        with self.assertRaises(WorkflowError) as err:
            start_round(scene, '另起一张', changes={'subjects.a.appearance':'方脸的虚构成年人'})
        self.assertEqual(err.exception.code, 'round_cast_decisions_required')
        self.assertEqual(set(err.exception.details['missing']), {'a.face','a.body','a.marks'})

    def test_independent_round_can_replace_face_without_dropping_other_identity_facts(self):
        scene = self.base(); original = deepcopy(scene)
        with TemporaryDirectory() as folder:
            changes = Path(folder) / 'changes.json'; choices = Path(folder) / 'cast.json'
            changes.write_text(json.dumps({'subjects.a.appearance':'方脸的虚构成年人'}), encoding='utf-8')
            choices.write_text(json.dumps({'a':{'face':{'replace':'方脸'},'body':'keep','marks':'keep'}}), encoding='utf-8')
            code, updated = run('round','-','--goal','另起一张','--changes',str(changes),
                        '--cast-decisions',str(choices),'--json',data=json.dumps(scene))
        self.assertEqual(code,0,updated)
        prompt = compile_scene(updated)['prompt']
        self.assertIn('方脸', prompt); self.assertNotIn('椭圆脸', prompt)
        self.assertIn('窄肩体型', prompt); self.assertIn('脸颊浅痣', prompt)
        self.assertEqual(scene, original)

    def test_unchanged_appearance_does_not_require_cast_decisions(self):
        scene = self.base(); after = start_round(scene, '独立新画面')
        self.assertEqual(after['production']['cast']['a']['face'], '椭圆脸')


class NarrowCastRoundTests(unittest.TestCase):
    def base(self, *, alias=False):
        scene = spec()
        if alias:
            scene['fields'] = {key.replace('subjects.a.', 'character.'):entry for key,entry in scene['fields'].items()}
        head,actor=('character','main') if alias else ('subjects.a','a')
        scene['fields'][head+'.eye_shape'] = field('杏仁眼型')
        scene['fields'][head+'.hair_style'] = field({'length':'齐肩'})
        scene['production']={'cast':{actor:{'id':'same-person','revision':1,
            'face':{'eyes':'杏仁眼型','shape':'椭圆面部'},'body':'窄肩','marks':'左颊浅痣','hair':'齐肩'}}}
        return scene,head,actor

    def test_static_eye_change_requires_explicit_face_decision_even_after_old_policy_reset(self):
        for alias in (False,True):
            with self.subTest(alias=alias):
                scene,head,actor=self.base(alias=alias)
                original=deepcopy(scene)
                with self.assertRaises(WorkflowError) as err:
                    start_round(scene,'另起眼型试验',changes={head+'.eye_shape':'圆眼型'})
                self.assertEqual(err.exception.code,'round_cast_decisions_required')
                self.assertEqual(err.exception.details['missing'],[actor+'.face'])
                after=start_round(scene,'另起眼型试验',changes={head+'.eye_shape':'圆眼型'},
                     cast_decisions={actor:{'face':{'replace':{'eyes':'圆眼型','shape':'椭圆面部'}}}})
                rendered=compile_scene(after)
                self.assertTrue(rendered['ok'],rendered['issues'])
                self.assertIn('圆眼型',rendered['prompt']);self.assertNotIn('杏仁眼型',rendered['prompt'])
                self.assertIn('椭圆面部',rendered['prompt']);self.assertIn('窄肩',rendered['prompt'])
                self.assertIn('左颊浅痣',rendered['prompt']);self.assertEqual(scene,original)

    def test_static_changes_union_affected_cast_features_not_unrelated_or_transient(self):
        scene,head,actor=self.base()
        changes={head+'.eye_shape':'圆眼型',head+'.hair_style':{'length':'及腰'}}
        with self.assertRaises(WorkflowError) as err:
            start_round(scene,'另起试验',changes=changes,cast_decisions={actor:{'face':'clear'}})
        self.assertEqual(err.exception.code,'round_cast_decisions_required')
        self.assertEqual(err.exception.details['missing'],[actor+'.hair'])
        after=start_round(scene,'另起试验',changes=changes,cast_decisions={actor:{'face':'clear','hair':'clear'}})
        cast=after['production']['cast'][actor]
        self.assertNotIn('face',cast);self.assertNotIn('hair',cast);self.assertEqual(cast['body'],'窄肩')
        self.assertEqual(start_round(scene,'新表情',changes={head+'.expression':'轻微笑意'})['production']['cast'][actor],
                         scene['production']['cast'][actor])
        with self.assertRaises(WorkflowError) as err:
            start_round(scene,'另起试验',changes=changes,cast_decisions={actor:{'face':'clear','hair':'clear','body':'clear'}})
        self.assertEqual(err.exception.code,'round_invalid_cast_decisions')


class ConsistentDeliveryGeometryTests(unittest.TestCase):
    def scene(self):
        scene = spec()
        scene['production'] = {'delivery':{'count':1,'independent':True}}
        return scene

    def test_manifest_requires_matching_explicit_aspect_even_without_exact_dimensions(self):
        scene = self.scene()
        row = {'id':'one','width_px':100,'height_px':100,'frame_count':1,'independent':True}
        report = audit_delivery(scene, {'assets':[row]})
        self.assertFalse(report['ok'])
        self.assertIn('DELIVERY_ASPECT_MISMATCH', {i['code'] for i in report['issues']})
        row['height_px'] = 125
        self.assertTrue(audit_delivery(scene, {'assets':[row]})['ok'])
        del row['height_px']
        self.assertFalse(audit_delivery(scene, {'assets':[row]})['ok'])

    def test_no_authoring_size_or_aspect_still_allows_unspecified_geometry(self):
        scene = self.scene(); del scene['fields']['aspect_ratio']
        row = {'id':'one','frame_count':1,'independent':True}
        self.assertTrue(audit_delivery(scene, {'assets':[row]})['ok'])


class SeriesSuccessAggregationTests(unittest.TestCase):
    def test_core_api_root_ok_is_false_for_lock_violation_without_variation(self):
        base = identity(); change = deepcopy(base)
        change['fields']['subjects.a.appearance']['value'] = '另一张脸'
        report = audit_series([change],baseline=base)
        self.assertFalse(report['ok']); self.assertFalse(report['continuity']['ok'])
        self.assertEqual(report['scope'],'authored_specification_comparison')


class ReviewCoverageTests(unittest.TestCase):
    def test_text_only_check_does_not_pass_when_fixed_face_and_reference_unchecked(self):
        scene = identity()
        scene['production']['delivery'] = {'count':1,'independent':True,'text':{'mode':'none'}}
        plan = frame_review_plan(scene)
        rows = {row['id']:row for row in plan['requirements']}
        self.assertTrue(any(row['kind']=='locked_identity' and row['required'] for row in rows.values()))
        self.assertTrue(any(row['kind']=='reference_fidelity' and row['required'] for row in rows.values()))
        result = review_frame(scene, {'plan_id':plan['plan_id'],'items':[{'id':'delivery.text','state':'pass'}]})
        self.assertFalse(result['ready'])
        self.assertEqual(result['ready_scope'],'configured_manual_checks_only')
        self.assertIn('fields.light', plan['coverage']['uncovered_authored_paths'])
        self.assertNotIn('synthetic.png',str(plan))
        all_pass = [{'id':row['id'],'state':'pass'} for row in rows.values()]
        self.assertFalse(review_frame(scene, {'plan_id':plan['plan_id'],'items':all_pass})['ready'])
        for item in all_pass:
            if rows[item['id']].get('evidence_required'):
                item['note'] = '合成测试人工观察记录'
        self.assertTrue(review_frame(scene, {'plan_id':plan['plan_id'],'items':all_pass})['ready'])

    def test_offscreen_identity_remains_authored_but_not_in_frame_review(self):
        scene=identity()
        scene['fields']['framing']['value']={'description':'背景','subject_visibility':{'a':{'mode':'offscreen'}}}
        plan=frame_review_plan(scene)
        self.assertFalse(any(row['kind'] in {'locked_identity','reference_fidelity'} for row in plan['requirements']))


class InheritedLockReviewTests(unittest.TestCase):
    def partial(self, part, *, alias=False):
        scene = spec()
        if alias:
            scene['fields'] = {path.replace('subjects.a.', 'character.'): entry for path, entry in scene['fields'].items()}
        head, actor = ('character', 'main') if alias else ('subjects.a', 'a')
        scene['fields']['framing'] = field({'description':'仅显示所列部位',
            'subject_visibility': {actor: {'mode':'partial', 'parts':[part]}}})
        scene['production'] = {'delivery':{'count':1,'independent':True,'text':{'mode':'none'}}}
        return scene,head,actor

    def test_visible_eye_shape_inherits_hidden_appearance_lock_and_requires_observation(self):
        scene,head,actor=self.partial('eyes')
        scene['fields'][head+'.appearance']['locked']=True
        scene['fields'][head+'.eye_shape']=field('杏仁形眼睛')
        scene['fields'][head+'.hair']['locked']=True
        scene['fields'][head+'.gaze']['locked']=True
        self.assertTrue(compile_scene(scene, delivery=True)['ok'])
        plan=frame_review_plan(scene); path='fields.'+head+'.eye_shape'
        row=next((r for r in plan['requirements'] if r['source']==path),None)
        self.assertIsNotNone(row,plan)
        self.assertEqual(row['kind'],'locked_identity')
        self.assertTrue(row['required']);self.assertTrue(row['evidence_required'])
        self.assertEqual(row['expected']['declared'],'杏仁形眼睛')
        self.assertNotIn(path, plan['coverage']['uncovered_authored_paths'])
        self.assertFalse(any(r['source'] in {'fields.'+head+'.appearance','fields.'+head+'.hair','fields.'+head+'.gaze'} and r['kind']=='locked_identity'
                             for r in plan['requirements']))
        items=[{'id':r['id'],'state':'pass'} for r in plan['requirements'] if r['id']!=row['id']]
        with TemporaryDirectory() as folder:
            path=Path(folder)/'observed.json'
            def observe():
                path.write_text(json.dumps({'plan_id':plan['plan_id'],'items':items}),encoding='utf-8')
                return run('frame-review','-','--observed',str(path),'--json',data=json.dumps(scene))
            code,result=observe();self.assertEqual(code,2,result);self.assertFalse(result['ready'])
            items.append({'id':row['id'],'state':'pass'})
            code,result=observe();self.assertEqual(code,2,result);self.assertFalse(result['ready'])
            items[-1]['note']='合成观察记录：眼型与声明一致'
            code,result=observe();self.assertEqual(code,0,result);self.assertTrue(result['ready'])
            self.assertFalse(result['media_read'])

    def test_visible_wardrobe_color_inherits_fixed_clothing_alias_lock(self):
        scene,head,actor=self.partial('clothing',alias=True)
        scene['coherence']={'fixed':{head+'.clothing':scene['fields'][head+'.clothing']['value']}}
        scene['fields'][head+'.garment_palette']=field('蓝灰色')
        scene['fields'][head+'.eye_shape']=field('杏仁形眼睛',locked=True)
        rows=frame_review_plan(scene)['requirements']
        selected=next((r for r in rows if r['source']=='fields.'+head+'.garment_palette'),None)
        self.assertIsNotNone(selected,rows)
        self.assertEqual(selected['kind'],'locked_wardrobe');self.assertTrue(selected['evidence_required'])
        self.assertFalse(any(r['source']=='fields.'+head+'.eye_shape' and r['kind']=='locked_identity' for r in rows))

    def test_fixed_cast_face_policy_inherits_visible_eye_shape_lock(self):
        scene,head,actor=self.partial('eyes')
        scene['production']['cast']={actor:{'id':'person-a','revision':1,'face':'椭圆脸','fixed':['face']}}
        scene['fields'][head+'.eye_shape']=field('杏仁形眼睛')
        rows=frame_review_plan(scene)['requirements']
        self.assertTrue(any(r['source']=='fields.'+head+'.eye_shape' and r['kind']=='locked_identity' and r['evidence_required'] for r in rows))
