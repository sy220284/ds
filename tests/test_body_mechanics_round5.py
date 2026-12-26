from copy import deepcopy
import json
from pathlib import Path
import unittest
from ds.action_stages import action_stage_schema
from ds.assets import AssetError, apply_asset, load_asset_catalog
from test_method_cli import run
from test_body_motion_interaction import scene_for, choices
ROOT=Path(__file__).resolve().parents[1]

class BodyMechanicsRound5(unittest.TestCase):
    def test_three_new_families_are_public_and_each_phase_compiles(self):
        code, schema=run('schema','--json')
        self.assertEqual(code,0)
        self.assertIn('jar_open',str(schema))
        for action in ('jar_open','prop_lift','luggage_lift'):
            phases=action_stage_schema()['actions'][action]
            self.assertEqual(len(phases),3)
            for phase, text in phases.items():
                scene=json.loads((ROOT/'examples/01-portrait.json').read_text())
                scene['production']={'blocking':{'objects':{'parcel':{'kind':'prop','label':'测试物件'}},'actors':{}}}
                stage={'action':action,'phase':phase,'target':'object:parcel'}
                scene['fields']['subjects.a.action']={'status':'specified','value':{'action_stage':stage}}
                for mode in ('full','compact'):
                    code,out=run('compile','-','--prompt-style',mode,'--json',data=json.dumps(scene))
                    self.assertEqual(code,0,out)
                    self.assertIn(text,out['prompt'])
                    self.assertNotIn('action_stage',out['prompt'])
                scene['production']['blocking']['actors']['b']={'action_stage':{**stage,'phase':next(p for p in phases if p!=phase)}}
                code,out=run('compile','-','--json',data=json.dumps(scene))
                self.assertEqual(code,2,out)
                self.assertIn('ACTION_STAGE_CONFLICT',{x['code'] for x in out['issues']})

    def test_new_body_recipes_keep_production_and_only_write_target(self):
        catalog=load_asset_catalog()
        rows=[r for r in catalog['assets'] if r['provenance'].get('source_id')=='curated-body-mechanics-v2']
        self.assertEqual(len(rows),6)
        for record in rows:
            with self.subTest(record=record['id']):
                scene=scene_for(record); before=deepcopy(scene)
                bindings=choices(record)
                out=apply_asset(scene,record['id'],subject='a',bindings=bindings,catalog=catalog)
                self.assertEqual(scene,before)
                self.assertEqual(out['production'],before['production'])
                target=record['target'].replace('{subject}','a')
                self.assertEqual({k for k in out['fields'] if out['fields'][k]!=before['fields'].get(k)},{target})
                code,compiled=run('compile','-','--json',data=json.dumps(out))
                self.assertEqual(code,0,compiled)
                bad=deepcopy(scene)
                bad['production']['blocking']['actors']['a'].pop('hands',None)
                with self.assertRaises(AssetError):
                    apply_asset(bad,record['id'],subject='a',bindings=bindings,catalog=catalog)

    def test_cli_asset_discovery(self):
        code,rows=run('assets','list','--tag','受力瞬间','--json')
        self.assertEqual(code,0,rows)
        self.assertEqual(len(rows),6)

    def test_all_explicit_hands_on_other_targets_blocks_impossible_mechanics(self):
        scene=json.loads((ROOT/'examples/01-portrait.json').read_text())
        production=scene['production']={'blocking':{'objects':{
            'jar':{'kind':'prop','label':'旋盖罐'},
            'umbrella':{'kind':'prop','label':'雨伞'},
            'cap':{'kind':'prop','label':'可分离的盖'},
        },'actors':{'a':{'hands':{'left':'object:umbrella','right':'object:umbrella'}}}}}
        blocking=production['blocking']
        hands=blocking['actors']['a']['hands']
        gesture_path='subjects.a.action'
        scene['fields'][gesture_path]={'status':'specified','value':{'action_stage':{
            'action':'jar_open','phase':'twist','target':'object:jar'}}}
        before=deepcopy(scene)
        code,out=run('compile','-','--json',data=json.dumps(scene))
        self.assertEqual(code,2,out)
        self.assertIsNone(out['prompt'])
        issue=next(i for i in out['issues'] if i['code']=='ACTION_STAGE_HAND_CONTACT_CONFLICT')
        self.assertEqual(set(issue['related_paths']),{
            'production.blocking.actors.a.hands.left', 'production.blocking.actors.a.hands.right'})
        self.assertEqual(scene,before)
        # Two-handed actions are impossible if even one hand is explicitly elsewhere.
        hands.pop('left')
        stage=scene['fields'][gesture_path]['value']['action_stage']
        for action,phase in (('jar_open','twist'),('prop_lift','clearance')):
            stage.update(action=action,phase=phase)
            code,out=run('compile','-','--json',data=json.dumps(scene))
            self.assertEqual(code,2,out)
            issue=next(i for i in out['issues'] if i['code']=='ACTION_STAGE_HAND_CONTACT_CONFLICT')
            self.assertEqual(issue['required_hands'],2)
            self.assertEqual(issue['related_paths'],['production.blocking.actors.a.hands.right'])
        # A one-handed luggage lift can still use the unspecified side without binding it.
        stage.update(action='luggage_lift',phase='clearance')
        code,out=run('compile','-','--json',data=json.dumps(scene))
        self.assertEqual(code,0,out)
        actor_line=next(l for l in out['prompt'].splitlines() if l.startswith('动作与接触（女性）：'))
        self.assertIn('右手',actor_line)
        self.assertEqual(out['scene'],scene)
        self.assertNotIn('左手接触',actor_line)
        # The cap can have its own ID; no guessed part ownership is necessary.
        hands.update(left='object:jar',right='object:cap')
        stage.update(action='jar_open',phase='separated',part='object:cap')
        code,out=run('compile','-','--json',data=json.dumps(scene))
        self.assertEqual(code,0,out)
        # Another actor's occupied hands do not constrain this actor.
        blocking['actors']['b']={'hands':{'left':'object:umbrella','right':'object:umbrella'}}
        code,out=run('compile','-','--json',data=json.dumps(scene))
        self.assertEqual(code,0,out)

        # A claimed lid cannot be inferred from its ID or label.
        stage.pop('part')
        code,out=run('compile','-','--json',data=json.dumps(scene))
        self.assertEqual(code,2,out)
        stage['part']='object:jar'
        code,out=run('compile','-','--json',data=json.dumps(scene))
        self.assertEqual(code,2,out)
        self.assertIn('ACTION_STAGE_INVALID_PART',{i['code'] for i in out['issues']})
        # A frame declaration can supply the same explicit component without duplicate cues.
        stage.pop('part')
        blocking['frame_action']={**stage,'subject':'a','part':'object:cap'}
        code,out=run('compile','-','--json',data=json.dumps(scene))
        self.assertEqual(code,0,out)
        self.assertEqual(out['prompt'].count('盖已经离开罐口'),1)
