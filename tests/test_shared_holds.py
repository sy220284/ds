"""Optional shared prop holds need two explicit owners and distinct owned grips."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from ds.blocking_contract import validate_blocking,describe_blocking
from ds.production import production_schema
from tests.test_red_relationship_cli import complete_example

ROOT=Path(__file__).resolve().parents[1]


def shared_scene():
    scene=complete_example()
    scene['goal']='两位成年旅人共同持稳现有旅行箱'
    for key,value in {'composition':'两位人物并列，旅行箱居中，两侧握位可见','framing':'两人和旅行箱完整入画','interaction':'两位人物分别握住同一旅行箱两侧把手'}.items():
        scene['fields'][key]={'status':'specified','value':value}
    for key,value in list(scene['fields'].items()):
        if key.startswith('subjects.a.'):
            scene['fields'][key.replace('subjects.a.','subjects.b.')]=deepcopy(value)
    scene['fields']['subjects.b.appearance']['value']='另一位成年旅人'
    block=scene['production']['blocking']
    block['objects']={
        'case':{'kind':'prop','label':'旅行箱'},
        'near-handle':{'kind':'prop','label':'旅行箱近侧把手','part_of':'object:case'},
        'far-handle':{'kind':'prop','label':'旅行箱远侧把手','part_of':'object:case'},
    }
    block['actors']={'a':{'hands':{'left':'object:near-handle'}},'b':{'hands':{'right':'object:far-handle'}}}
    block['shared_holds']=[{'object':'object:case','grips':[
        {'actor':'a','hand':'left','part':'object:near-handle'},
        {'actor':'b','hand':'right','part':'object:far-handle'},
    ]}]
    return scene


class SharedHoldsTests(unittest.TestCase):
    def test_two_declared_actors_on_distinct_owned_grips_validate_without_mutation(self):
        scene=shared_scene();before=deepcopy(scene)
        self.assertEqual(validate_blocking(scene),[])
        self.assertEqual(scene,before)
        text='\n'.join(describe_blocking(scene))
        self.assertIn('共同持稳',text)
        for label in ('旅行箱','近侧把手','远侧把手','左手','右手'):self.assertIn(label,text)
        self.assertNotIn('object:',text)

    def test_absent_contract_keeps_legacy_projection_unchanged(self):
        scene=shared_scene();scene['production']['blocking'].pop('shared_holds')
        self.assertEqual(validate_blocking(scene),[])
        self.assertNotIn('共同持稳',''.join(describe_blocking(scene)))
        source=deepcopy(scene);scene['production']['blocking']['shared_holds']=[]
        self.assertEqual(describe_blocking(scene),describe_blocking(source))

    def test_bad_shapes_references_owners_grips_and_contacts_fail(self):
        cases=[]
        for value in (None,{},True,[{}]):
            scene=shared_scene();scene['production']['blocking']['shared_holds']=value;cases.append(scene)
        for key,value in (('object','object:missing'),('grips',[]),('grips',[{'actor':'a','hand':'left','part':'object:near-handle'}])):
            scene=shared_scene();scene['production']['blocking']['shared_holds'][0][key]=value;cases.append(scene)
        for key,value in (('actor','a'),('actor','unknown'),('hand','both'),('part','object:near-handle'),('part','object:missing')):
            scene=shared_scene();scene['production']['blocking']['shared_holds'][0]['grips'][1][key]=value;cases.append(scene)
        scene=shared_scene();scene['production']['blocking']['objects']['far-handle'].pop('part_of');cases.append(scene)
        scene=shared_scene();scene['production']['blocking']['actors']['b']['hands']['right']='object:case';cases.append(scene)
        scene=shared_scene();scene['production']['blocking']['objects']['cup']={'kind':'prop','label':'杯子'};scene['production']['blocking']['objects']['far-handle']['part_of']='object:cup';cases.append(scene)
        scene=shared_scene();scene['production']['blocking']['shared_holds']*=2;cases.append(scene)
        for index,scene in enumerate(cases):
            with self.subTest(index=index):
                issues=validate_blocking(scene)
                self.assertTrue(any(i['code'].startswith('BLOCKING_SHARED_') for i in issues),issues)
                self.assertEqual(describe_blocking(scene),[])

    def test_each_person_can_use_their_own_left_hand(self):
        scene=shared_scene();block=scene['production']['blocking']
        block['actors']['b']['hands']={'left':'object:far-handle'}
        block['shared_holds'][0]['grips'][1]['hand']='left'
        self.assertEqual(validate_blocking(scene),[])

    def test_cli_validates_and_compiles_real_shared_hold_and_rejects_mismatch(self):
        scene=shared_scene()
        scene['goal']='两位既有人物'
        for key,value in {'interaction':'两人并列','composition':'单张画面','framing':'单张完整画面'}.items():
            scene['fields'][key]={'status':'specified','value':value}
        scene['production']['cast']={
            'a':{'id':'traveler-a','revision':1,'label':'旅人甲'},
            'b':{'id':'traveler-b','revision':1,'label':'旅人乙'},
        }
        markers={'case':'CASE-CONTRACT','near-handle':'LEFT-PART-CONTRACT','far-handle':'RIGHT-PART-CONTRACT'}
        for key,label in markers.items():scene['production']['blocking']['objects'][key]['label']=label
        for style in ('full','compact','legacy'):
            command=[sys.executable,'-m','ds','compile','-','--delivery','--prompt-style',style,'--json']
            result=subprocess.run(command,cwd=ROOT,input=json.dumps(scene),capture_output=True,text=True)
            out=json.loads(result.stdout);self.assertEqual(result.returncode,0,out)
            self.assertIn('共同持稳',out['prompt'])
            for marker in markers.values():self.assertIn(marker,out['prompt'])
            self.assertIn('旅人甲的左手握住LEFT-PART-CONTRACT',out['prompt'])
            self.assertIn('旅人乙的右手握住RIGHT-PART-CONTRACT',out['prompt'])
        scene['production']['blocking']['actors']['b']['hands']['right']='object:case'
        result=subprocess.run([sys.executable,'-m','ds','compile','-','--json'],cwd=ROOT,input=json.dumps(scene),capture_output=True,text=True)
        out=json.loads(result.stdout);self.assertNotEqual(result.returncode,0,out)
        self.assertFalse(out.get('prompt'));self.assertFalse(out['ok'])

    def test_schema_describes_explicit_shared_hold_contract(self):
        self.assertIn('blocking_shared_holds',production_schema())

    def test_frame_visibility_removes_shared_statement_but_keeps_visible_individual_hand(self):
        for scope in ({'mode':'offscreen'},{'mode':'partial','parts':['eyes']},{'mode':'partial','parts':['right_hand']}):
            for style in ('full','compact','legacy'):
                with self.subTest(scope=scope,style=style):
                    scene=shared_scene();scene['goal']='现有画面'
                    scene['fields']['interaction']={'status':'specified','value':'两人并列'}
                    scene['fields']['composition']={'status':'specified','value':'单张画面'}
                    scene['fields']['framing']={'status':'specified','value':{'description':'当前取景','subject_visibility':{'a':scope}}}
                    objects=scene['production']['blocking']['objects']
                    objects['near-handle']['label']='LEFT-PART-CONTRACT';objects['far-handle']['label']='RIGHT-PART-CONTRACT'
                    before=deepcopy(scene)
                    process=subprocess.run([sys.executable,'-m','ds','compile','-','--delivery','--prompt-style',style,'--json'],cwd=ROOT,input=json.dumps(scene),capture_output=True,text=True)
                    out=json.loads(process.stdout);self.assertEqual(process.returncode,0,out)
                    self.assertNotIn('共同持稳',out['prompt']);self.assertNotIn('LEFT-PART-CONTRACT',out['prompt'])
                    self.assertIn('RIGHT-PART-CONTRACT',out['prompt']);self.assertEqual(scene,before)
                    self.assertEqual(out['scene']['production'],before['production'])

    def test_two_visible_hands_keep_shared_contract_even_without_faces(self):
        scene=shared_scene();scene['goal']='现有画面'
        scene['fields']['interaction']={'status':'specified','value':'两人并列'}
        scene['fields']['framing']={'status':'specified','value':{'description':'手部取景','subject_visibility':{
            'a':{'mode':'partial','parts':['left_hand']},'b':{'mode':'partial','parts':['right_hand']}}}}
        for style in ('full','compact','legacy'):
            process=subprocess.run([sys.executable,'-m','ds','compile','-','--delivery','--prompt-style',style,'--json'],cwd=ROOT,input=json.dumps(scene),capture_output=True,text=True)
            out=json.loads(process.stdout);self.assertEqual(process.returncode,0,out)
            self.assertIn('共同持稳',out['prompt']);self.assertIn('旅行箱近侧把手',out['prompt']);self.assertIn('旅行箱远侧把手',out['prompt'])

    def test_both_offscreen_omit_all_holds_and_person_parts(self):
        scene=shared_scene();scene['goal']='空镜'
        for key in ('scene','interaction','composition'):scene['fields'][key]={'status':'specified','value':'现有环境'}
        scene['fields']['framing']={'status':'specified','value':{'description':'环境空镜','subject_visibility':{'a':{'mode':'offscreen'},'b':{'mode':'offscreen'}}}}
        for style in ('full','compact','legacy'):
            process=subprocess.run([sys.executable,'-m','ds','compile','-','--delivery','--prompt-style',style,'--json'],cwd=ROOT,input=json.dumps(scene),capture_output=True,text=True)
            out=json.loads(process.stdout);self.assertEqual(process.returncode,0,out)
            for text in ('共同持稳','近侧把手','远侧把手'):self.assertNotIn(text,out['prompt'])
