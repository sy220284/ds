"""All final delivery claims obey the actual coordinated handoff gate."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_adaptive_parameters import cli
from test_coherent_frame import portrait, rooftop


class CoordinatedAdmissionTests(unittest.TestCase):
    def test_confirm_intent_requires_actual_coordination_after_revision(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            report=root/'report.json';source=root/'source.json'
            production=root/'production.json';fixed=root/'fixed.json'
            blocked=root/'blocked.json';confirmed=root/'confirmed.json'
            rc,preview=cli('create','女生在车站，嘴角凝住','--out',report)
            self.assertEqual(rc,0,preview)
            self.assertEqual(preview['delivery_status'],'needs_confirmation')
            rc,selected=cli('choose',report,'--number',1,'--out',source)
            self.assertEqual(rc,0,selected)
            original=source.read_bytes()
            production.write_text(json.dumps({'blocking':{'objects':{
                'book':{'kind':'prop','label':'书'},'phone':{'kind':'prop','label':'手机'}},
                'actors':{'a':{'hands':{'right':'object:book','left':'object:phone'}}}}},ensure_ascii=False))
            rc,edited=cli('revise',source,'--production',production)
            self.assertEqual(rc,0,edited)
            self.assertEqual(edited['provenance']['intent_review']['state'],'pending')
            rc,error=cli('confirm-intent','-','--accept-prose','--out',blocked,data=edited)
            self.assertEqual(rc,2,error)
            self.assertFalse(blocked.exists())
            self.assertIn('COORDINATION_REVIEW_REQUIRED',str(error))
            self.assertEqual(source.read_bytes(),original)
            # Keep both explicitly held props; supply their actual duties
            # instead of forcing the user to remove them or waive the check.
            fixed.write_text(json.dumps({'goal':edited['goal'],'scene':{
                'description':edited['fields']['scene']['value'],'controls':{'element_duties':[
                    {'object':'book','role':'support','reason':'交代旅途阅读'},
                    {'object':'phone','role':'context','reason':'显示等待联系的状态'}]}}},ensure_ascii=False))
            rc,revised=cli('revise','-','--changes',fixed,data=edited)
            self.assertEqual(rc,0,revised)
            rc,approved=cli('confirm-intent','-','--accept-prose','--out',confirmed,data=revised)
            self.assertEqual(rc,0,approved)
            self.assertEqual(approved['provenance']['intent_review']['state'],'accepted')
            self.assertEqual(approved['production']['blocking'],edited['production']['blocking'])
            rc,handoff=cli('compile',confirmed,'--delivery','--require-coordination','--handoff')
            self.assertEqual(rc,0,handoff)
            self.assertTrue(handoff['ok'])

    def test_delivery_ready_variants_must_pass_coordinated_admission(self):
        scene=portrait()
        scene['fields']['layout']['value']['attention']=['face']
        scene['fields']['visual_priority']={'status':'variable','value':{'anchor':'face'},'source':'user'}
        rc,out=cli('compile','-','--delivery','--require-coordination',data=scene)
        self.assertEqual(rc,0,out)
        with TemporaryDirectory() as folder:
            options=Path(folder)/'options.json'
            invalid='先看人物脸部，再读不可描述的背景线索'
            options.write_text(json.dumps({'visual_priority':[invalid]},ensure_ascii=False))
            rc,report=cli('variants','-','--options',options,'--count',1,'--report',data=scene)
            self.assertEqual(rc,2,report)
            self.assertFalse(report['delivery_ready'])
            self.assertEqual(report['variants'],[])
            self.assertTrue({'COORDINATION_REVIEW_REQUIRED','HARMONY_PRIORITY_REVIEW'}
                            <= {i['code'] for i in report['common_issues']},report['common_issues'])
            # A compatible, distinct choice is still eligible after search.
            options.write_text(json.dumps({'visual_priority':[invalid,'人物脸部']},ensure_ascii=False))
            for seed in (1,3):
                with self.subTest(seed=seed):
                    rc,report=cli('variants','-','--options',options,'--count',1,'--seed',seed,'--report',data=scene)
                    self.assertEqual(rc,0,report)
                    self.assertTrue(report['delivery_ready'])
                    chosen=report['variants'][0]
                    self.assertEqual(chosen['fields']['visual_priority']['value'],'人物脸部')
                    rc,handoff=cli('compile','-','--delivery','--require-coordination',data=chosen)
                    self.assertEqual(rc,0,handoff)

    def test_reviewable_variant_source_remains_editable_not_delivery_ready(self):
        scene=rooftop()
        scene['fields']['style']['status']='variable'
        with TemporaryDirectory() as folder:
            options=Path(folder)/'options.json'
            options.write_text(json.dumps({'style':['自然写实']},ensure_ascii=False))
            rc,report=cli('variants','-','--options',options,'--count',1,'--report',data=scene)
            self.assertEqual(rc,0,report)
            self.assertFalse(report['delivery_ready'])
            self.assertEqual(report['validation_mode'],'strict')
            self.assertEqual(len(report['variants']),1)
            rc,out=cli('compile','-','--delivery','--require-coordination',data=report['variants'][0])
            self.assertEqual(rc,2,out)
            self.assertIn('COORDINATION_REVIEW_REQUIRED',{i['code'] for i in out['issues']})

    def test_light_and_tonality_studies_cannot_certify_uncoordinated_prompts(self):
        for mode,count in (('light',6),('tonality',3)):
            with self.subTest(mode=mode):
                rc,error=cli('light-study','-','--mode',mode,data=rooftop())
                self.assertEqual(rc,2,error.get('assessment'))
                self.assertNotIn('shots',error)
                self.assertIn('COORDINATION_REVIEW_REQUIRED',str(error))
                rc,study=cli('light-study','-','--mode',mode,data=portrait())
                self.assertEqual(rc,0,study.get('error'))
                self.assertEqual(study['assessment']['specification'],'passed')
                self.assertEqual(len(study['shots']),count)
                for shot in study['shots']:
                    rc,out=cli('compile','-','--delivery','--require-coordination',data=shot['scene'])
                    self.assertEqual(rc,0,out.get('issues'))
                    self.assertEqual(shot['prompt'],out['prompt'])

    def test_confirmed_creation_and_selection_replay_actual_delivery_prompt(self):
        with TemporaryDirectory() as folder:
            root=Path(folder);report=root/'confirmed.json';selected=root/'selected.json'
            rc,out=cli('create','女生在车站，嘴角凝住','--count',2,'--accept-prose','--out',report,'--verbose')
            self.assertEqual(rc,0,out)
            self.assertEqual(out['delivery_status'],'ready')
            for index,row in enumerate(out['options'],1):
                with self.subTest(index=index):
                    self.assertEqual(row['prompt_scope'],'specification_ready')
                    self.assertEqual(row['scene']['provenance']['intent_review']['state'],'accepted')
                    rc,scene=cli('choose',report,'--number',index,'--out',selected)
                    self.assertEqual(rc,0,scene)
                    self.assertEqual(scene,row['scene'])
                    rc,compiled=cli('compile',selected,'--delivery','--require-coordination')
                    self.assertEqual(rc,0,compiled.get('issues'))
                    self.assertEqual(row['prompt'],compiled['prompt'])
                    selected.unlink()
