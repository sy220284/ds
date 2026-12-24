"""Authored picture evidence links a single visible cue to a subject reaction."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from ds.global_scene_controls import validate_global_scene, format_global_scene
ROOT=Path(__file__).resolve().parents[1]
def field(value,status='specified'): return {'value':value,'status':status}
def relation():
    return {'effect':'confinement','subject':'a','cue_anchor':'gate',
            'mechanism':'narrowing','evidence':'栏杆只留一条狭窄出口','reaction':'肩膀停在出口外，双手收拢'}
def fields(row):
    return {'scene':field({'controls':{'story_relations':[row]}}),
            'subjects.a.appearance':field('虚构成年人'),
            'layout':field({'anchors':[{'id':'gate','label':'旧门栏杆','role':'环境','box':[.2,.1,.3,.7]}]})}
class StaticStoryRelationsTests(unittest.TestCase):
    def test_confinement_requires_visible_boundary_and_reaction(self):
        data=fields(relation()); before=deepcopy(data)
        self.assertEqual(validate_global_scene(data),[])
        rendered='；'.join(format_global_scene('scene',data['scene']['value'],data))
        for text in ['旧门栏杆','狭窄出口','双手收拢','空间收窄']: self.assertIn(text,rendered)
        self.assertNotIn('gate',rendered)
        self.assertEqual(data,before)
    def test_time_pressure_uses_explicit_static_cue_no_timeline(self):
        row=relation(); row.update(effect='time_pressure',mechanism='depletion',
                                  evidence='沙漏上半部仅剩少量砂粒',reaction='手指悬在未签名处')
        data=fields(row); data['layout']['value']['anchors'][0]['label']='桌上沙漏'
        self.assertEqual(validate_global_scene(data),[])
        rendered='；'.join(format_global_scene('scene',data['scene']['value'],data))
        self.assertIn('沙漏上半部',rendered); self.assertIn('手指悬在',rendered)
        self.assertNotIn('时间线',rendered)
    def test_invalid_pairs_or_missing_evidence_fail(self):
        for key,value in [('mechanism','deadline'),('evidence',''),('reaction',None),('effect','next_scene')]:
            row=relation(); row[key]=value
            self.assertTrue(validate_global_scene(fields(row)))
        for key in relation():
            row=relation(); row.pop(key)
            self.assertTrue(validate_global_scene(fields(row)))
    def test_missing_subject_unknown_anchor_or_inactive_layout_fail(self):
        for mode in ['subject','anchor','layout']:
            row=relation(); data=fields(row)
            if mode=='subject': row['subject']='b'
            if mode=='anchor': row['cue_anchor']='unknown'
            if mode=='layout': data['layout']['status']='unknown'
            self.assertTrue(validate_global_scene(data),mode)
    def test_duplicate_semantic_scope_fails(self):
        data=fields(relation()); data['scene']['value']['controls']['story_relations'].append(relation())
        self.assertTrue(validate_global_scene(data))
    def test_explicitly_excluded_story_cue_fails(self):
        data=fields(relation()); data['framing']=field({'excluded':['anchor:gate']})
        self.assertTrue(any(i['code']=='SCENE_CONTROL_HIDDEN_STORY_CUE' for i in validate_global_scene(data)))
    def test_story_cue_resolves_exact_typed_framing_bindings(self):
        for binding,exclude,conflict in (
            ('object:clock','object:clock',True),
            ('subject:a','subject:a',True),
            ('reflection:object:clock','reflection:object:clock',True),
            ('reflection:object:clock','object:clock',False),
        ):
            with self.subTest(binding=binding,exclude=exclude):
                data=fields(relation())
                data['layout']['value']['controls']={'bindings':{'gate':binding}}
                data['framing']=field({'excluded':[exclude]})
                self.assertEqual([i['code'] for i in validate_global_scene(data)],
                                 ['SCENE_CONTROL_HIDDEN_STORY_CUE'] if conflict else [])
        data=fields(relation())
        data['layout']['value']['anchors'][0]['subject']='a'
        data['framing']=field({'excluded':['subject:a']})
        self.assertIn('SCENE_CONTROL_HIDDEN_STORY_CUE',[i['code'] for i in validate_global_scene(data)])

    def test_protected_story_anchor_api_respects_opt_in_and_malformed_rows(self):
        from ds.global_scene_controls import story_cue_anchor_ids
        data=fields(relation())
        self.assertEqual(story_cue_anchor_ids(data),{'gate'})
        data['scene']['value']['controls']['story_relations'].append({'cue_anchor':'invalid'})
        self.assertEqual(story_cue_anchor_ids(data),{'gate'})
        data['scene']['status']='not_applicable'
        self.assertEqual(story_cue_anchor_ids(data),set())

    def test_compiler_uses_anchor_label_and_preserves_scene(self):
        scene=json.loads((ROOT/'examples/07-layout.json').read_text())
        row=relation(); row['cue_anchor']='side-sign'
        # A required story cue must clear the six percent left margin.
        sign = next(a for a in scene['fields']['layout']['value']['anchors'] if a['id'] == 'side-sign')
        sign['box'][0] = .06
        scene['fields']['scene']=field({'controls':{'story_relations':[row]}})
        for style in ['full','compact','legacy']:
            cp=subprocess.run([sys.executable,'-B','-m','ds','compile','-','--json','--prompt-style',style],
                              input=json.dumps(scene,ensure_ascii=False),text=True,capture_output=True,cwd=ROOT)
            self.assertEqual(cp.returncode,0,cp.stdout+cp.stderr)
            out=json.loads(cp.stdout)
            self.assertEqual(out['scene'],scene)
            self.assertIn('棚柱后的无字站牌',out['prompt'])
            self.assertNotIn('story_relations',out['prompt'])
            self.assertIn('双手收拢',out['prompt'])
