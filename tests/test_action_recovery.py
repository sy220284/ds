"""Opt-in instantaneous contacts/actions, exercised through real compilation."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from ds.blocking_contract import validate_blocking, describe_blocking
from ds.compiler import compile_scene
from ds.assets import load_asset_catalog, apply_assets, AssetError
from ds.production import production_schema
from test_compiler import make_scene, add_subject, field
from test_method_cli import run

ROOT=Path(__file__).resolve().parents[1]

def scene():
    s=make_scene('portrait'); add_subject(s,'a')
    s['production']={'blocking':{'objects':{
        'chair':{'kind':'support','label':'木椅'},'floor':{'kind':'support','label':'地面'},
        'cup':{'kind':'prop','label':'陶杯'}, 'book':{'kind':'prop','label':'书本'},
    },'actors':{'a':{'phase':'rest'}}}}
    return s

def contact(part,target,mode='touch',**kw):
    return dict(part=part,target=target,mode=mode,**kw)

class BodyContacts(unittest.TestCase):
    def test_multibody_self_contact_and_two_hand_roles_compile(self):
        s=scene(); a=s['production']['blocking']['actors']['a']
        a['contacts']=[contact('hips','object:chair','bear'),contact('left_foot','object:floor','bear'),
            contact('left_elbow','body:a:left_knee','bear'),
            contact('left_hand','object:cup','grip',grip='palm_cradle',role='stabilize'),
            contact('right_hand','object:cup','touch',grip='fingertip_press',role='operate')]
        before=deepcopy(s)
        self.assertEqual(validate_blocking(s),[])
        for style in ('full','compact','legacy'):
            code,out=run('compile','-','--prompt-style',style,'--json',data=json.dumps(s))
            self.assertEqual(code,0,out)
            self.assertIn('木椅',out['prompt']); self.assertIn('左膝',out['prompt']); self.assertIn('稳定',out['prompt'])
            self.assertNotIn('body:a:',out['prompt'])
        self.assertEqual(s,before)

    def test_bad_contacts_have_typed_errors_not_crashes(self):
        cases=[(None,'BODY_CONTACT_INVALID'),([{}],'BODY_CONTACT_INVALID'),
            ([contact('tail','object:cup')],'BODY_CONTACT_PART'),
            ([contact('left_hand','object:missing')],'BODY_CONTACT_TARGET'),
            ([contact('left_hand','body:b:right_hand')],'BODY_CONTACT_TARGET'),
            ([contact('left_hand','body:a:left_hand')],'BODY_CONTACT_SELF'),
            ([contact('left_foot','object:cup','bear')],'BODY_CONTACT_SUPPORT'),
            ([contact('right_hand','object:cup',grip='magic')],'BODY_CONTACT_GRIP'),
            ([contact('right_hand','object:cup',role='dance')],'BODY_CONTACT_ROLE'),
            ([contact('right_hand','object:cup',mode=['grip'])],'BODY_CONTACT_MODE'),
            ([contact('right_hand','object:cup',extra=True)],'BODY_CONTACT_INVALID')]
        for rows,expected in cases:
            with self.subTest(rows=rows):
                s=scene();s['production']['blocking']['actors']['a']['contacts']=rows
                self.assertIn(expected,{x['code'] for x in validate_blocking(s)})

    def test_same_part_conflicts_airborne_and_legacy_contacts(self):
        for actor,expected in [
            ({'contacts':[contact('left_hand','object:cup'),contact('left_hand','object:book')]},'BODY_CONTACT_CONFLICT'),
            ({'contacts':[contact('left_hand','object:cup')],'hands':{'left':'object:book'}},'BODY_CONTACT_LEGACY_CONFLICT'),
            ({'contacts':[contact('left_foot','object:floor','bear')],'airborne':True},'BODY_CONTACT_AIRBORNE'),
        ]:
            s=scene();s['production']['blocking']['actors']['a']=actor
            self.assertIn(expected,{x['code'] for x in validate_blocking(s)})

    def test_eight_grips_and_schema_example(self):
        schema=production_schema()['body_contacts']
        self.assertEqual(len(schema['grips']),8)
        for grip in schema['grips']:
            s=scene();target='body:a:left_hand' if grip=='interlaced' else 'object:cup'
            part='right_forearm' if grip=='forearm_embrace' else 'right_hand'
            s['production']['blocking']['actors']['a']['contacts']=[contact(part,target,'grip',grip=grip)]
            self.assertEqual(validate_blocking(s),[])
        self.assertIn('role',schema['example'][0])

    def test_absent_extension_does_not_mutate_legacy(self):
        s=scene();a=s['production']['blocking']['actors']['a'];a.update({'phase':'hold','hands':{'right':'object:cup'}})
        before=deepcopy(s)
        self.assertEqual(describe_blocking(s),['主体 a：动作停在持稳的阶段；右手接触陶杯。'])
        self.assertEqual(s,before)

    def test_typed_contacts_participate_in_existing_action_stage_hand_check(self):
        s=scene();s['production']['blocking']['actors']['a']={'contacts':[contact('left_hand','object:book'),contact('right_hand','object:book')],
            'action_stage':{'action':'jar_open','phase':'twist','target':'object:cup'}}
        self.assertIn('ACTION_STAGE_HAND_CONTACT_CONFLICT',{x['code'] for x in validate_blocking(s)})

class EverydayStages(unittest.TestCase):
    def test_all_eight_families_compile_each_phase(self):
        names={'open_close','fold_unfold','wrap_tie','insert_remove','button_knob','hand_transfer','tool_action','small_addition'}
        schema=production_schema()['action_stages']['actions']
        self.assertTrue(names<=schema.keys())
        for name in names:
            for phase in schema[name]:
                s=scene();s['production']['blocking']['actors']['a']={'action_stage':{'action':name,'phase':phase,'target':'object:cup'}}
                if name in ('insert_remove','tool_action','small_addition'):s['production']['blocking']['actors']['a']['action_stage']['destination']='object:book'
                self.assertEqual(validate_blocking(s),[])
                output=compile_scene(s)
                self.assertTrue(output['ok'],output)
                self.assertIn(schema[name][phase],output['prompt'])

    def test_phases_conflict_only_on_same_object(self):
        s=scene();s['production']['blocking']['actors']['a']={'action_stage':{'action':'fold_unfold','phase':'folding','target':'object:book'}}
        s['fields']['subjects.a.action']=field({'action_stage':{'action':'fold_unfold','phase':'unfolding','target':'object:book'}})
        self.assertIn('ACTION_STAGE_CONFLICT',{x['code'] for x in validate_blocking(s)})

class NaturalAssets(unittest.TestCase):
    def test_exact_eleven_natural_and_six_dynamic_options(self):
        cat=load_asset_catalog()
        natural=[x for x in cat['assets'] if '自然表现扩展' in x['tags']]
        dynamic=[x for x in cat['assets'] if '单帧动态姿态' in x['tags']]
        self.assertEqual(len(natural),11);self.assertEqual(len(dynamic),6)
        self.assertIn('natural-gaze-distant-scene',{x['id'] for x in natural})
        for row in natural+dynamic:
            self.assertNotIn('expression',row.get('patches',{}));self.assertNotIn('physiology',row['target'])

    def test_head_option_does_not_change_gaze_expression_or_locks(self):
        s=scene();s['fields']['subjects.a.gaze']=field('看着书页',locked=True)
        s['fields']['subjects.a.expression']=field('平静',locked=True)
        before=deepcopy(s);cat=load_asset_catalog()
        out=apply_assets(s,[{'id':'natural-head-turn','subject':'a','bindings':{'side':'left','extent':'back'}}],cat)
        self.assertEqual({k for k in out['fields'] if out['fields'][k]!=s['fields'].get(k)}, {'subjects.a.head_pose'})
        self.assertEqual(s,before)
        s['fields']['subjects.a.head_pose']=field('原头部角度',locked=True)
        with self.assertRaises(AssetError):apply_assets(s,[{'id':'natural-head-turn','subject':'a','bindings':{'side':'left','extent':'back'}}],cat)

class ContactSemanticEdges(unittest.TestCase):
    def test_interlaced_requires_opposite_hand_and_embrace_forearm(self):
        for row in [contact('right_hand','object:cup','grip',grip='interlaced'),
                    contact('right_hand','object:cup','grip',grip='forearm_embrace')]:
            s=scene();s['production']['blocking']['actors']['a']['contacts']=[row]
            self.assertIn('BODY_CONTACT_GRIP_RELATION',{x['code'] for x in validate_blocking(s)})

    def test_no_unbound_target_surface_or_destination_in_new_stages(self):
        for family in ('insert_remove','tool_action','small_addition'):
            phase=next(iter(production_schema()['action_stages']['actions'][family]))
            s=scene();s['production']['blocking']['actors']['a']['action_stage']={'action':family,'phase':phase,'target':'object:cup'}
            self.assertIn('ACTION_STAGE_CONTEXT_REQUIRED',{x['code'] for x in validate_blocking(s)})
            s['production']['blocking']['actors']['a']['action_stage']['destination']='object:book'
            self.assertEqual(validate_blocking(s),[])
            self.assertIn('书本',compile_scene(s)['prompt'])

    def test_new_body_target_occupies_hand_in_old_stage_checks(self):
        s=scene();s['production']['blocking']['actors']['a']={'contacts':[contact('left_hand','body:a:right_forearm')],
            'action_stage':{'action':'prop_lift','phase':'held','target':'object:cup'}}
        self.assertIn('ACTION_STAGE_HAND_CONTACT_CONFLICT',{x['code'] for x in validate_blocking(s)})

class AllActionAssetsCLI(unittest.TestCase):
    def fixture(self,row):
        s=scene(); s['fields'].pop('subjects.a.'+row['target'].rsplit('.',1)[1],None)
        from ds.assets import _BIND_ENUMS
        bindings={name:(next(iter(_BIND_ENUMS[kind])) if kind in _BIND_ENUMS else name)
                  for name,kind in row.get('bindings',{}).items() if name!='subject'}
        objs=s['production']['blocking']['objects']
        for key,kind in row.get('bindings',{}).items():
            if kind not in _BIND_ENUMS:objs[key]={'kind':kind,'label':'测试'+key}
        env={'subject':'a',**bindings}
        def sub(v):
            if isinstance(v,str):return v.format(**env)
            if isinstance(v,list):return [sub(x) for x in v]
            if isinstance(v,dict):return {sub(k):sub(x) for k,x in v.items()}
            return v
        for path,value in row.get('requirements',{}).get('fields',{}).items():
            concrete=sub(path);cur=s
            keys=concrete.split('.')
            for key in keys[:-1]:cur=cur.setdefault(key,{})
            cur[keys[-1]]=sub(value)
        s['fields']['framing']=field({'shot':'全身','visible':sub(row.get('requirements',{}).get('visible',[]))})
        return s,bindings

    def test_each_natural_and_dynamic_asset_via_real_cli_apply_compile(self):
        from tempfile import TemporaryDirectory
        cat=load_asset_catalog()
        rows=[x for x in cat['assets'] if set(x['tags']) & {'自然表现扩展','单帧动态姿态'}]
        self.assertEqual(len(rows),17)
        with TemporaryDirectory() as folder:
            for row in rows:
                with self.subTest(id=row['id']):
                    s,bindings=self.fixture(row)
                    p=Path(folder)/'bindings.json';p.write_text(json.dumps(bindings))
                    code,out=run('assets','apply','-',row['id'],'--subject','a','--bindings',str(p),'--json',data=json.dumps(s))
                    self.assertEqual(code,0,out)
                    self.assertEqual(out.get('production'),s.get('production'))
                    for style in ('full','compact'):
                        code,compiled=run('compile','-','--prompt-style',style,'--json',data=json.dumps(out))
                        self.assertEqual(code,0,compiled)
                        self.assertNotIn('{subject}',compiled['prompt'])
                    target=row['target'].replace('{subject}','a')
                    s['fields'][target]=field(None,'not_applicable')
                    with self.assertRaises(AssetError):apply_assets(s,[{'id':row['id'],'subject':'a','bindings':bindings}],cat)

    def test_released_ball_cannot_also_be_gripped(self):
        cat=load_asset_catalog();row=next(x for x in cat['assets'] if x['id']=='dynamic-pose-dribble')
        s,bindings=self.fixture(row)
        s['production']['blocking']['actors']['a']['contacts']=[contact('right_hand','object:ball','grip')]
        with self.assertRaises(AssetError):apply_assets(s,[{'id':row['id'],'subject':'a','bindings':bindings}],cat)

class ContactVisibility(unittest.TestCase):
    def test_partial_hands_keep_visible_contacts_only(self):
        s=scene();s['production']['blocking']['actors']['a']['contacts']=[
            contact('hips','object:chair','bear'),contact('left_hand','object:cup','grip'),
            contact('right_hand','body:a:left_knee','touch')]
        s['fields']['framing']=field({'subject_visibility':{'a':{'mode':'partial','parts':['hands']}}})
        before=deepcopy(s)
        out=compile_scene(s)
        self.assertTrue(out['ok'],out)
        self.assertIn('左手握持陶杯',out['prompt'])
        self.assertNotIn('臀部由木椅',out['prompt']);self.assertNotIn('右手轻触主体 a 的左膝',out['prompt'])
        self.assertEqual(s,before)

class ContactModeSemantics(unittest.TestCase):
    def test_light_touch_cannot_claim_to_carry_weight(self):
        s=scene();s['production']['blocking']['actors']['a']['contacts']=[contact('left_hand','object:cup','touch',role='carry')]
        self.assertIn('BODY_CONTACT_ROLE_MODE',{x['code'] for x in validate_blocking(s)})
