"""Canonical actor owners and choice-dependent requirements at real mutation boundaries."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.adaptive_parameters import recommend_parameters
from ds.compiler import compile_scene
from ds.core.domain_errors import OperationError
from ds.method_application import apply_method, compose_methods
from ds.method_parameter_receipts import trusted_method_parameter_sources, unchanged_except_receipts
from ds.methods import MethodError, method_schema, render_method
from ds.workflow import WorkflowError
from ds.wardrobe_items import preview_wardrobe
from ds.series_variation import prepare_variation
from test_composition_guards import portrait, field
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
POSE = 'atl-15-51dd05a9d11a'
GAZE_CAMERA = 'atl-22-0f5621eff52b'
# Independent expectation, not derived from the code under test.
ACTOR_OPTIONS = (
    ('atl-04-7d2bebc94d76','figure_relation','身体朝同一斜向伸展'),
    ('atl-04-7d2bebc94d76','figure_relation','面部避开斜线边缘'),
    ('atl-13-bd4091831155','reveal','周边人物'),
    ('atl-19-48605ced8bd8','reset','用一个全景重新交代人物位置'),
    ('ds-singleframe-circular-horizon','relation','圆形居中但人物错位'),
    ('atl-13-0682a44c0bc4','anchor','人物头肩所在区域'),
    ('atl-13-e0ff6ac57af5','anchor','主体眼睛'),
    ('atl-13-e0ff6ac57af5','anchor','主体手部'),
    ('atl-13-f4209da30ba7','from','前景手部'),
    ('atl-13-f4209da30ba7','from','中景面部'),
    ('atl-13-f4209da30ba7','to','前景手部'),
    ('atl-13-f4209da30ba7','to','中景面部'),
    ('atl-14-f595550aeeda','space','人物视线方向'),
    ('atl-19-c77a69885b49','cut_phase','手与道具刚接触的一刻'),
)


def fixture(name='00-portrait-single.json'):
    return json.loads((ROOT/'examples'/name).read_text(encoding='utf-8'))


def alias(scene):
    out=deepcopy(scene)
    out['fields']={key.replace('subjects.a.','character.'):val for key,val in out['fields'].items()}
    return out


class RealOwnerTests(unittest.TestCase):
    def test_alias_method_apply_compose_advisor_and_actual_cli(self):
        base=alias(fixture()); base['fields']['character.action']=field('回身末段'); original=deepcopy(base)
        self.assertTrue(compile_scene(base,delivery=True)['ok'])
        rule=render_method(POSE); params=rule['parameters']
        report=recommend_parameters(POSE,params,scene=base,subject='main')
        self.assertEqual(report['status'],'ready',report['reasons'])
        self.assertEqual(report['recommended']['preview']['changed_fields'],['character.pose'])
        requested={'selections':[{'id':POSE,'subject':'main','params':params}]}
        expected=compose_methods(base,requested,render_method)
        # A rendered default and explicit parameters with the same values
        # write the exact same owner/field, but differ in authorship receipts.
        default=apply_method(base,rule,subject='main',append=False)
        self.assertTrue(unchanged_except_receipts(default, expected))
        self.assertEqual(default['fields'],expected['fields'])
        self.assertEqual(trusted_method_parameter_sources(default,'character.pose'),
                         {key:'catalog_default' for key in params})
        self.assertEqual(trusted_method_parameter_sources(expected,'character.pose'),
                         {key:'explicit' for key in params})
        self.assertEqual(expected,apply_method(base,render_method(POSE,params),subject='main',append=False))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'params.json'; p.write_text(json.dumps(params),encoding='utf8')
            rc,actual=run('method','apply','-',POSE,'--subject','main','--params',str(p),'--json',data=json.dumps(base))
            self.assertEqual((rc,actual),(0,expected))
            s=Path(d)/'selections.json'; s.write_text(json.dumps(requested),encoding='utf8')
            rc,actual=run('method','compose','-','--selections',str(s),'--json',data=json.dumps(base))
            self.assertEqual((rc,actual),(0,expected))
        self.assertTrue(compile_scene(expected,delivery=True)['ok'])
        self.assertEqual(base,original)
        self.assertEqual({k:v for k,v in base['fields'].items() if k!='character.pose'},
                         {k:v for k,v in expected['fields'].items() if k!='character.pose'})
        self.assertFalse(any(k.startswith('subjects.') for k in expected['fields']))

    def test_alias_gaze_preserves_structured_target_and_does_not_bypass_locks(self):
        s=alias(fixture())
        s['fields']['character.gaze']=field({'target':'窗外','description':'自然睁眼'})
        initial=deepcopy(s)
        with self.assertRaises(OperationError) as caught:
            apply_method(s,render_method(GAZE_CAMERA),subject='main',append=False)
        self.assertEqual(caught.exception.data['error']['code'],'method_gaze_target_conflict')
        self.assertEqual(s,initial)
        s['fields']['character.gaze']=field({'target':'camera:lens','description':'自然睁眼'})
        out=apply_method(s,render_method(GAZE_CAMERA),subject='main',append=True)
        self.assertEqual(out['fields']['character.gaze']['value']['target'],'camera:lens')
        self.assertIn('自然睁眼',out['fields']['character.gaze']['value']['description'])
        s['fields']['character.pose']['locked']=True
        before=deepcopy(s)
        with self.assertRaises(OperationError) as caught:
            apply_method(s,render_method(POSE),subject='main',append=False)
        self.assertEqual(caught.exception.data['error']['code'],'locked_field')
        self.assertEqual(s,before)

    def test_alias_wrong_subject_and_mixed_schema_reject_without_mutation(self):
        s=alias(fixture()); before=deepcopy(s)
        with self.assertRaises(OperationError) as caught:
            apply_method(s,render_method(POSE),subject='a',append=False)
        self.assertEqual(caught.exception.data['error']['code'],'method_subject_not_found')
        self.assertEqual(s,before)
        mixed=deepcopy(s); mixed['fields']['subjects.a.pose']=field('自然站立')
        with self.assertRaises(OperationError) as rejected:
            apply_method(mixed,render_method(POSE),subject='main',append=False)
        self.assertEqual(rejected.exception.data['error']['code'],'invalid_scene_output')

    def test_malformed_compose_input_retains_structured_error(self):
        choice={'selections':[{'id':POSE,'subject':'main'}]}
        for scene in ({}, {'fields':None}):
            with self.subTest(scene=scene):
                with self.assertRaises(OperationError) as e:
                    compose_methods(scene,choice,render_method)
                self.assertEqual(e.exception.data['error']['code'],'invalid_scene_output')

    def test_alias_wardrobe_summary_warning(self):
        s=alias(fixture())
        plan={'subject':'main','items':[{'id':'shirt','kind':'garment','region':'上身',
                 'values':{'cut':'鲜红色麻料上衣'}}]}
        before=deepcopy(s)
        r=preview_wardrobe(s,plan)
        self.assertTrue(any(w['code']=='WARDROBE_SUMMARY_REVIEW' and w['path']=='character.clothing'
                            for w in r['warnings']),r['warnings'])
        self.assertEqual(s,before)

    def test_alias_iris_layout_warning(self):
        scene=alias(portrait())
        scene['fields']['framing']=field('全景')
        scene['fields']['layout']=field({'anchors':[
            {'id':'main-iris','subject':'main','label':'虹膜','role':'subject','box':[.4,.2,.1,.1]},
            {'id':'window','label':'窗','role':'environment','box':[.1,.1,.3,.7]}],
            'attention':['main-iris','window']})
        result=compile_scene(scene,delivery=True)
        self.assertTrue(result['ok'],result['issues'])
        self.assertTrue(any(row['code']=='COHERENCE_IRIS_SCALE_WARNING' for row in result['issues']))

    def test_alias_appearance_umbrella_compares_same_owner(self):
        from ds.appearance_controls import appearance_lock_owner
        s=alias(fixture()); s['fields']['character.appearance']['locked']=True
        self.assertEqual(appearance_lock_owner(s,'subjects.main.eye_shape'),'character.appearance')

    def test_alias_explicit_hand_contract_compares_same_owner(self):
        s=alias(fixture())
        s['fields']['character.action']=field({'description':'扶杯','must_show':['left_hand']})
        s['fields']['framing']=field({'shot':'中景','excluded':['subjects.main.hands']})
        result=compile_scene(s,delivery=True)
        self.assertFalse(result['ok'],result['issues'])
        self.assertIn('COHERENCE_HAND_VISIBILITY_CONFLICT',{row['code'] for row in result['issues']})

    def test_alias_atlas_append_and_series_overlap_use_actual_owner(self):
        from ds.atlas_recommendation import _author_guard
        from ds.series_planning import plan_series
        s=alias(fixture()); s['fields']['character.action']=field('回身末段'); rule=render_method(POSE)
        after=apply_method(s,rule,subject='main',append=True)
        reasons,preview=_author_guard(s,after,{'selections':[{'id':POSE,'subject':'main','append':True}]})
        self.assertFalse(reasons,reasons)
        self.assertEqual(preview['changed_fields'],['character.pose'])
        spec={'beats':[{'id':'one','purpose':s['goal'],'changes':{'character.pose':'自然站立'},
                        'selections':[{'id':POSE,'subject':'main','params':rule['parameters']}]}]}
        with self.assertRaises(OperationError) as e:
            plan_series(s,spec,delivery=True)
        self.assertEqual(e.exception.data['error']['code'],'beat_write_overlap')
        self.assertEqual(e.exception.data['error']['path'],'character.pose')

    def test_alias_variation_policy_lock_uses_same_storage_owner(self):
        scene=alias(fixture()); scene['fields']['character.clothing']['locked']=True
        before=deepcopy(scene)
        for name in ('character.clothing','subjects.main.clothing'):
            with self.subTest(name=name):
                with self.assertRaises(WorkflowError) as error:
                    prepare_variation(scene,{'must_lock':[],'allow':[name]},1)
                self.assertEqual(error.exception.code,'variation_lock_conflict')
        self.assertEqual(scene,before)
        s=alias(fixture())
        for name in ('character.clothing','subjects.main.clothing'):
            r=prepare_variation(s,{'must_lock':[name],'allow':['light']},1)
            self.assertTrue(r['fields']['character.clothing']['locked'])
            self.assertFalse(any(k.startswith('subjects.') for k in r['fields']))

    def test_alias_series_variation_classification_reads_each_actual_storage_path(self):
        from ds.series import audit_series
        for axis,old,new,expected in (
            ('expression','平静','微笑','prose_change_unconfirmed'),
            ('hair_style',{'color':'红','description':'固定描述'},{'color':'蓝','description':'固定描述'},'color_only'),
        ):
            for legacy in (False,True):
                with self.subTest(axis=axis,legacy=legacy):
                    base=fixture()
                    if legacy:
                        base=alias(base)
                    path=('character.' if legacy else 'subjects.a.')+axis
                    base['fields'][path]=field(old)
                    second=deepcopy(base); second['fields'][path]['value']=new
                    policy={'must_lock':[],'allow':[path]}
                    result=audit_series([base,second],baseline=base,variation=policy)
                    self.assertTrue(result['ok'],result)
                    pair=result['variation']['pairs'][0]
                    self.assertEqual(pair['classification'],expected)
                    self.assertEqual(pair['changed_axes'],[('subjects.main.' if legacy else 'subjects.a.')+axis])


class RegisteredActorChoiceTests(unittest.TestCase):
    def test_all_reviewed_actor_choice_options_share_render_advisor_apply_compose_boundary(self):
        product=fixture('03-product.json'); before=deepcopy(product)
        for identity,key,value in ACTOR_OPTIONS:
            with self.subTest(method=identity,parameter=key,value=value):
                requirement=method_schema(identity)['requirements'].get('min_actors_by_choice',{})
                self.assertEqual(requirement.get(key,{}).get(value),1)
                # The rack-focus recipe requires distinct layers; select its
                # other endpoint explicitly if an individual default conflicts.
                params={key:value}
                if identity=='atl-13-f4209da30ba7':
                    other='to' if key=='from' else 'from'
                    params[other]='中景面部' if value=='前景手部' else '前景手部'
                r=render_method(identity,params)
                self.assertGreaterEqual(r['requirements']['min_actors'],1)
                report=recommend_parameters(identity,r['parameters'],scene=product)
                self.assertEqual(report['status'],'disabled')
                self.assertIn('method_actor_count',{row['code'] for row in report['reasons']})
                with self.assertRaises(MethodError) as e:
                    apply_method(product,r,subject=None,append=False)
                self.assertEqual(e.exception.code,'method_actor_count')
                with self.assertRaises(MethodError) as e:
                    compose_methods(product,{'selections':[{'id':identity,'params':params}]},render_method)
                self.assertEqual(e.exception.code,'method_actor_count')
        self.assertEqual(product,before)

    def test_profile_discovery_preserves_methods_with_actor_free_choice(self):
        from ds.intent_search import discover_choices
        for phrase,identity in (('推进','atl-13-e0ff6ac57af5'),('地平线滚转','atl-13-0682a44c0bc4'),
                                ('横幅3∶2','atl-14-f595550aeeda')):
            for profile in ('product','scene'):
                with self.subTest(phrase=phrase,profile=profile):
                    out=discover_choices(phrase,kind='method',profile=profile)
                    self.assertIn(identity,{row['id'] for row in out['results']})
            actual=run('discover',phrase,'--kind','method','--profile','product','--json')
            self.assertEqual(actual[0],0,actual[1])
            self.assertIn(identity,{row['id'] for row in actual[1]['results']})
        rc,out=run('discover','随动与滞后','--kind','method','--profile','product','--json')
        self.assertEqual(rc,0,out)
        self.assertNotIn(POSE,{row['id'] for row in out['results']})
        out=discover_choices('随动与滞后',kind='method',profile='portrait')
        self.assertIn(POSE,{row['id'] for row in out['results']})
        safe=render_method('atl-13-e0ff6ac57af5',{'anchor':'核心道具'})
        self.assertEqual(safe['requirements']['min_actors'],0)
        self.assertTrue(compile_scene(apply_method(fixture('03-product.json'),safe,subject=None,append=False),delivery=True)['ok'])

    def test_explicit_actor_free_choice_without_scene_and_schema_re_evaluation(self):
        from ds.actor_applicability import method_requirements
        identity='atl-13-e0ff6ac57af5'
        schema=method_schema(identity)
        self.assertEqual(schema['requirements']['min_actors'],1)
        self.assertEqual(method_requirements(schema,{'anchor':'核心道具'})['min_actors'],0)
        result=recommend_parameters(identity,{'anchor':'核心道具'})
        self.assertEqual(result['status'],'ready',result['reasons'])
        result=recommend_parameters(identity,{'anchor':'主体眼睛'})
        self.assertEqual(result['status'],'conditional')
        self.assertIn('SCENE_CONTEXT_REQUIRED',{r['code'] for r in result['reasons']})

    def test_registered_apply_and_compose_rederive_actor_gate_from_rendered_params(self):
        identity='atl-13-e0ff6ac57af5'
        s=fixture('03-product.json'); before=deepcopy(s)
        params={'anchor':'主体眼睛'}
        tampered=render_method(identity,params); tampered['requirements']={}
        with self.assertRaises(MethodError) as e:
            apply_method(s,tampered,subject=None,append=False)
        self.assertEqual(e.exception.code,'method_actor_count')
        def altered_render(mid,p):
            out=render_method(mid,p); out.pop('requirements',None)
            return out
        with self.assertRaises(MethodError) as e:
            compose_methods(s,{'selections':[{'id':identity,'params':params}]},altered_render)
        self.assertEqual(e.exception.code,'method_actor_count')
        wrong=render_method(identity,params); wrong['parameters']['anchor']='非登记值'
        with self.assertRaises(MethodError) as e:
            apply_method(s,wrong,subject=None,append=False)
        self.assertEqual(e.exception.code,'INVALID_PARAMETER_CHOICE')
        self.assertEqual(s,before)

    def test_real_cli_render_without_scene_and_role_free_choice_remain_executable(self):
        identity='atl-13-e0ff6ac57af5'; product=fixture('03-product.json')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'params.json';p.write_text(json.dumps({'anchor':'主体眼睛'}),encoding='utf8')
            rc,r=run('method','render',identity,'--params',str(p),'--json')
            self.assertEqual(rc,0,r)
            rc,out=run('method','apply','-',identity,'--params',str(p),'--json',data=json.dumps(product))
            self.assertEqual((rc,out.get('error',{}).get('code')),(2,'method_actor_count'))
            q=Path(d)/'sel.json';q.write_text(json.dumps({'selections':[{'id':identity,'params':{'anchor':'主体眼睛'}}]}),encoding='utf8')
            rc,out=run('method','compose','-','--selections',str(q),'--json',data=json.dumps(product))
            self.assertEqual((rc,out.get('error',{}).get('code')),(2,'method_actor_count'))
        safe=render_method('atl-04-7d2bebc94d76',{'figure_relation':'沿斜向前进'})
        self.assertEqual(safe['requirements']['min_actors'],0)
        self.assertTrue(compile_scene(apply_method(product,safe,subject=None,append=False),delivery=True)['ok'])
        self.assertTrue(compile_scene(apply_method(fixture(),r,subject=None,append=False),delivery=True)['ok'])
