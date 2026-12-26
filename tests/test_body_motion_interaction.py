"""The posture interaction assets use original subject, prop and blocking contracts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.assets import AssetError, apply_asset, load_asset_catalog
from ds.compiler import compile_scene
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
_BINDINGS = {'partner':'b','prop':'parcel','support':'bench','side':'right'}
_FORMAT = {'subject':'a',**_BINDINGS}


def scene_for(record):
    scene = json.loads((ROOT/'examples/01-portrait.json').read_text(encoding='utf-8'))
    fields = scene['fields']
    for actor in ('a','b'):
        fields.pop(f'subjects.{actor}.interaction',None)
        fields[f'subjects.{actor}.pose'] = {'value':'上身微侧，脚下稳住', 'status':'specified'}
    fields['interaction'] = {'status':'specified','value':{
        'participants':['a','b'],'description':'两人在旧站台等候',
        'gaze_targets':{'a':'候车位外侧','b':'场景原有参照点'},
    }}
    for actor in ('a','b'):
        fields[f'subjects.{actor}.gaze']['value'] = {'target':fields['interaction']['value']['gaze_targets'][actor]}
    fields['framing']['value'] = {'shot':'中景','visible':['parcel','bench','a.right_hand'],
                                 'description':'保留两人与现有动作物件。'}
    scene['production'] = {
        'cast': {'a':{'id':'visitor','revision':1,'label':'访客'},
                 'b':{'id':'host','revision':1,'label':'主人'}},
        'blocking': {'objects':{'parcel':{'kind':'prop','label':'小件木盒'},
                                'bench':{'kind':'support','label':'稳固木凳'}}, 'actors':{}},
    }
    for path, value in record.get('requirements',{}).get('fields',{}).items():
        parts = path.format_map(_FORMAT).split('.')
        node = scene
        for part in parts[:-1]:
            node = node.setdefault(part,{})
        node[parts[-1]] = value.format_map(_FORMAT) if type(value) is str else deepcopy(value)
    for actor in scene['production']['blocking']['actors'].values():
        if 'support' in actor:
            actor['support'].setdefault('weight','both')
    return scene


def choices(record, **edits):
    return {slot:edits.get(slot,_BINDINGS[slot]) for slot in record['bindings']}


class BodyMotionInteractions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=load_asset_catalog()
        cls.records={r['id']:r for r in cls.catalog['assets'] if r['provenance'].get('source_id')=='curated-body-interaction-v1'}

    def test_each_candidate_uses_real_compile_and_only_writes_its_axis(self):
        self.assertEqual(len(self.records),22)
        self.assertEqual(sum(r['target']=='interaction' for r in self.records.values()),14)
        self.assertEqual(len({r['value']['description'] for r in self.records.values()}),22)
        for ident, record in self.records.items():
            with self.subTest(ident=ident):
                scene=scene_for(record)
                original=deepcopy(scene)
                updated=apply_asset(scene,ident,subject='a',bindings=choices(record),catalog=self.catalog)
                target=record['target'].format_map(_FORMAT)
                changed={key for key in scene['fields'].keys() | updated['fields'].keys()
                         if scene['fields'].get(key) != updated['fields'].get(key)}
                self.assertEqual(changed,{target})
                self.assertEqual(updated['production'],original['production'])
                self.assertEqual(scene,original)
                if target=='interaction':
                    relation=updated['fields'][target]['value']
                    self.assertEqual(relation['participants'],['a','b'])
                    self.assertEqual(relation['gaze_targets'],original['fields']['interaction']['value']['gaze_targets'])
                compiled=compile_scene(updated,strict=True)
                self.assertTrue(compiled['ok'],compiled['issues'])
                self.assertIn(updated['fields'][target]['value']['description'].rstrip('。'),compiled['prompt'])
                self.assertNotIn('object:parcel',compiled['prompt'])

    def test_handoff_rejects_missing_contact_or_wrong_holder_without_partial_update(self):
        ident='body-interact-handoff-release'
        record=self.records[ident]
        scene=scene_for(record)
        scene['production']['timeline']['props']['parcel']['holder']='a'
        original=deepcopy(scene)
        with self.assertRaises(AssetError) as failure:
            apply_asset(scene,ident,subject='a',bindings=choices(record),catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_requirement')
        self.assertEqual(failure.exception.path,'production.timeline.props.parcel.holder')
        self.assertEqual(scene,original)
        scene=scene_for(record)
        scene['production']['blocking']['actors']['b']['hands'].clear()
        with self.assertRaises(AssetError) as failure:
            apply_asset(scene,ident,subject='a',bindings=choices(record),catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_requirement')
        self.assertEqual(failure.exception.path,'production.blocking.actors.b.hands.right')

    def test_explicit_pair_and_support_are_not_guessed_or_shared(self):
        ident='body-interact-accept-forearm-balance'
        record=self.records[ident]
        scene=scene_for(record)
        before=deepcopy(scene)
        for bindings, expected in (({},'asset_invalid_binding'),({'partner':'a'},'asset_invalid_binding')):
            with self.assertRaises(AssetError) as failure:
                apply_asset(scene,ident,subject='a',bindings=bindings,catalog=self.catalog)
            self.assertEqual(failure.exception.code,expected)
        self.assertEqual(scene,before)
        ident='body-interact-support-palm-brace'
        record=self.records[ident]
        scene=scene_for(record)
        with self.assertRaises(AssetError) as failure:
            apply_asset(scene,ident,subject='a',bindings={'support':'parcel'},catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_invalid_binding')

    def test_cli_discovery_apply_and_prompt_for_the_selected_instant(self):
        code, results=run('assets','list','--tag','双人互动','--query','松手','--json')
        self.assertEqual(code,0,results)
        self.assertEqual([item['id'] for item in results],['body-interact-handoff-release'])
        record=self.records[results[0]['id']]
        scene=scene_for(record)
        with tempfile.TemporaryDirectory() as temp:
            file=Path(temp)/'bindings.json'
            file.write_text(json.dumps(choices(record)),encoding='utf-8')
            code, result=run('assets','apply','-',record['id'],'--subject','a','--bindings',str(file),'--json',
                             data=json.dumps(scene,ensure_ascii=False))
        self.assertEqual(code,0,result)
        code, compiled=run('compile','-','--prompt-style','compact','--json',data=json.dumps(result,ensure_ascii=False))
        self.assertEqual(code,0,compiled)
        self.assertIn('左拇指离开握位',compiled['prompt'])
        self.assertIn('右手已经稳住小件木盒',compiled['prompt'])
        self.assertEqual(compiled['scene']['production'],scene['production'])

    def test_hidden_story_prop_fails_before_apply(self):
        ident='body-interact-handoff-contact'
        record=self.records[ident]
        scene=scene_for(record)
        scene['fields']['framing']['value']['visible']=['bench']
        with self.assertRaises(AssetError) as failure:
            apply_asset(scene,ident,subject='a',bindings=choices(record),catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_requirement')
        self.assertEqual(failure.exception.details['required_visible'],'parcel')
