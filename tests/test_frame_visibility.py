"""Frame-local visibility affects prompts, never cast identity or stored locks."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.compiler import compile_scene, validate_scene
from ds.compact_prompt import compact_prompt, layered_prompt
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]

def field(value, **extra):
    return {'status':'specified', 'value':value, **extra}

def fixture():
    scene = json.loads((ROOT/'examples/00-portrait-single.json').read_text())
    scene['goal'] = '测试静帧'
    scene['fields']['scene'] = field('无字站台与长椅')
    scene['fields']['composition'] = field('沿站台边缘形成对角线')
    scene['fields']['camera.angle'] = field('平视')
    scene['fields']['subjects.a.appearance'] = field('身份甲', locked=True)
    scene['fields']['subjects.a.hair'] = field('长发甲')
    scene['fields']['subjects.a.clothing'] = field('全身衣装甲与靴子甲')
    scene['fields']['subjects.a.expression'] = field('完整表情甲')
    scene['fields']['subjects.a.pose'] = field('全身姿态甲')
    scene['fields']['subjects.a.gaze'] = field('目视甲')
    scene['fields']['subjects.a.hand_gesture'] = field('双手托信甲')
    scene['fields']['subjects.a.footwork'] = field('双脚站稳甲')
    scene['fields']['subjects.a.eye_shape'] = field('杏眼甲')
    scene['fields']['subjects.a.iris_color'] = field('棕瞳甲')
    scene['fields']['subjects.a.clothing_detail'] = field('袖口银线甲')
    scene['fields']['subjects.a.skin_tone'] = field('自然肤色甲')
    scene['fields']['subjects.a.skin_finish'] = field('细小皮纹甲')
    return scene

def prompts(scene):
    compiled = compile_scene(scene, delivery=True)
    if not compiled['ok']:
        raise AssertionError(compiled['issues'])
    return [compiled, layered_prompt(compiled), compact_prompt(compiled)]

class FrameVisibilityTests(unittest.TestCase):
    def test_excluded_whole_actor_stays_in_trace_not_prompt_all_profiles(self):
        for framing in ({'excluded':['subject:a']}, {'controls':{'excluded':['subject:a']}}):
            scene = fixture()
            scene['fields']['framing'] = field(framing)
            scene['production'] = {'cast':{'a':{'id':'a','revision':1,'face':{'shape':'身份档案甲'},'fixed':['face']}}}
            original = deepcopy(scene)
            for out in prompts(scene):
                self.assertNotIn('身份甲', out['prompt'])
                self.assertNotIn('长发甲', out['prompt'])
                self.assertNotIn('身份档案甲', out['prompt'])
                self.assertNotIn('双手托信甲', out['prompt'])
                self.assertTrue(out['scene']['fields']['subjects.a.appearance']['locked'])
                self.assertEqual(out['scene']['production'], scene['production'])
                self.assertTrue(any(x['path']=='subjects.a.appearance' for x in out['sections']))
                self.assertTrue(out['frame_projection']['omitted'])
            self.assertEqual(scene, original)

    def test_partial_hands_and_cuffs_keep_only_explicit_relevant_fields(self):
        scene = fixture()
        scene['fields']['framing'] = field({'subject_visibility':{'a':{
            'mode':'partial','parts':['hands','cuffs'],'include_fields':['clothing_detail']}}})
        for out in prompts(scene):
            for text in ('双手托信甲','袖口银线甲','自然肤色甲','细小皮纹甲'):
                self.assertIn(text, out['prompt'])
            for text in ('身份甲','长发甲','全身衣装甲','靴子甲','完整表情甲','目视甲','全身姿态甲','双脚站稳甲','杏眼甲'):
                self.assertNotIn(text, out['prompt'])
            self.assertNotIn('include_fields', out['prompt'])
            self.assertNotIn('subject_visibility', out['prompt'])
            self.assertIn('仅', out['prompt'])

    def test_eye_detail_not_full_costume_or_hand_fields(self):
        scene = fixture()
        scene['fields']['framing'] = field({'subject_visibility':{'a':{'mode':'partial','parts':['eyes']}}})
        for out in prompts(scene):
            for text in ('杏眼甲','棕瞳甲','目视甲'):
                self.assertIn(text,out['prompt'])
            for text in ('全身衣装甲','靴子甲','双手托信甲','全身姿态甲','完整表情甲'):
                self.assertNotIn(text,out['prompt'])

    def test_mixed_actors_never_borrow_each_others_detail(self):
        scene = fixture()
        for path, item in list(scene['fields'].items()):
            if path.startswith('subjects.a.'):
                scene['fields'][path.replace('subjects.a.','subjects.b.')] = field(str(item['value']).replace('甲','乙'))
        scene['fields']['interaction'] = {'status':'not_applicable','value':None}
        scene['fields']['framing'] = field({'subject_visibility':{
            'a':{'mode':'partial','parts':['hands']},'b':{'mode':'full'}}})
        for out in prompts(scene):
            self.assertIn('双手托信甲',out['prompt'])
            self.assertIn('身份乙',out['prompt'])
            self.assertIn('全身衣装乙',out['prompt'])
            self.assertNotIn('身份甲',out['prompt'])
            self.assertNotIn('全身衣装甲',out['prompt'])

    def test_prop_only_scene_preserves_registered_prop(self):
        scene = fixture()
        scene['profile']='product'
        scene['fields']['product'] = field('皮箱锁扣')
        scene['fields']['framing'] = field({'excluded':['subject:a'],'visible':['object:case']})
        scene['production']={'blocking':{'actors':{},'objects':{'case':{'kind':'prop','label':'皮箱锁扣'}}}}
        for out in prompts(scene):
            self.assertIn('皮箱锁扣',out['prompt'])
            self.assertNotIn('身份甲',out['prompt'])

    def test_whole_offscreen_conflicts_fail_without_partial_prompt(self):
        for framing in (
            {'excluded':['subject:a'],'visible':['subjects.a.left_hand']},
            {'excluded':['subject:a'],'subject_visibility':{'a':{'mode':'full'}}},
            {'subject_visibility':{'b':{'mode':'offscreen'}}},
            {'subject_visibility':{'a':{'mode':'partial','parts':[]}}},
            {'subject_visibility':{'a':{'mode':'partial','parts':['eyes'],'include_fields':['subjects.b.gaze']}}},
        ):
            scene=fixture();scene['fields']['framing']=field(framing)
            out=compile_scene(scene,delivery=True)
            self.assertFalse(out['ok'],framing)
            self.assertIsNone(out['prompt'])
            self.assertEqual(out['prompt_blocks'],[])

    def test_visible_is_not_an_exclusive_allow_list_and_prose_is_not_scope(self):
        for value in ({'visible':['subjects.a.left_hand']}, {'description':'只看手，人物出画'}):
            scene=fixture();scene['fields']['framing']=field(value)
            for out in prompts(scene):
                self.assertIn('身份甲',out['prompt'])
                self.assertNotIn('frame_projection',out)

    def test_cli_all_styles_and_series_inherit_identity_not_visibility(self):
        scene=fixture()
        with tempfile.TemporaryDirectory() as d:
            beats=Path(d)/'beats.json'
            beats.write_text(json.dumps({'beats':[
                {'id':'empty','purpose':'空站台','changes':{'framing':{'excluded':['subject:a']}}},
                {'id':'hands','purpose':'手中信件','changes':{'framing':{'subject_visibility':{'a':{'mode':'partial','parts':['hands']}}}}},
                {'id':'return','purpose':'回到人物','changes':{}},
            ]}))
            for style in ('full','compact','legacy'):
                code,out=run('series-plan','-','--beats',str(beats),'--delivery','--prompt-style',style,'--json',data=json.dumps(scene))
                self.assertEqual(code,0,out)
                self.assertNotIn('身份甲',out['shots'][0]['prompt'])
                self.assertIn('双手托信甲',out['shots'][1]['prompt'])
                self.assertNotIn('完整表情甲',out['shots'][1]['prompt'])
                self.assertIn('身份甲',out['shots'][2]['prompt'])
                for spec in out['scenes']:
                    self.assertEqual(spec['fields']['subjects.a.appearance'], scene['fields']['subjects.a.appearance'])

    def test_production_channels_follow_scope_without_corrupting_source(self):
        scene=fixture()
        scene['fields']['subjects.a.gaze']=field({'target':'object:letter'})
        scene['production']={
            'cast':{'a':{'id':'portrait-a','revision':1,'face':{'eyes':'档案杏眼甲','shape':'档案脸型甲'},'hair':'档案长发甲','body':'档案全身甲','fixed':['face','hair','body']}},
            'blocking':{'objects':{'letter':{'kind':'prop','label':'信封甲'},'floor':{'kind':'support','label':'地面甲'}},
                'actors':{'a':{'phase':'hold','hands':{'left':'object:letter','right':'object:letter'},
                    'support':{'target':'object:floor','weight':'both'},'gaze':{'target':'object:letter','lids':'open'}}}},
            'look':{'subjects':{'a':{'garments':[
                {'id':'cuff','region':'袖口','material':'局部绣线甲'},
                {'id':'shoe','region':'鞋','material':'全身靴料甲'}],'hair_motion':'发梢摆动甲'}}},
        }
        original=deepcopy(scene)
        scene['fields']['framing']=field({'subject_visibility':{'a':{'mode':'partial','parts':['left_hand','cuffs']}}})
        for out in prompts(scene):
            self.assertIn('左手接触信封甲',out['prompt'])
            self.assertNotIn('右手接触',out['prompt'])
            self.assertIn('局部绣线甲',out['prompt'])
            for word in ('档案脸型甲','档案全身甲','档案长发甲','全身靴料甲','发梢摆动甲','支撑来自','视线落在'):
                self.assertNotIn(word,out['prompt'])
            self.assertEqual(out['scene']['production'],original['production'])
        scene['fields']['framing']=field({'subject_visibility':{'a':{'mode':'partial','parts':['eyes']}}})
        for out in prompts(scene):
            self.assertIn('档案杏眼甲',out['prompt'])
            self.assertNotIn('档案脸型甲',out['prompt'])
            self.assertNotIn('左手接触',out['prompt'])
            self.assertNotIn('局部绣线甲',out['prompt'])

    def test_old_layout_and_shared_relation_do_not_reinsert_hidden_actor(self):
        scene=fixture()
        for path,item in list(scene['fields'].items()):
            if path.startswith('subjects.a.'):
                scene['fields'][path.replace('subjects.a.','subjects.b.')]=field(str(item['value']).replace('甲','乙'))
        scene['fields']['interaction']=field({'participants':['a','b'],'description':'两个人牵手'})
        scene['fields']['framing']=field({'excluded':['subject:a']})
        scene['fields']['layout']=field({'anchors':[
            {'id':'hidden','label':'被藏起的甲脸','role':'主体','box':[.1,.1,.2,.3],'subject':'a'},
            {'id':'present','label':'保留的乙','role':'主体','box':[.5,.1,.2,.3],'subject':'b'}],
            'attention':['hidden','present']})
        for out in prompts(scene):
            self.assertNotIn('被藏起的甲脸',out['prompt'])
            self.assertIn('保留的乙',out['prompt'])
            self.assertNotIn('两个人牵手',out['prompt'])
            self.assertNotIn('身份甲',out['prompt'])
            self.assertIn('身份乙',out['prompt'])

    def test_visible_actor_can_look_at_hidden_actor_without_casting_hidden_actor(self):
        scene=fixture()
        for path,item in list(scene['fields'].items()):
            if path.startswith('subjects.a.'):
                scene['fields'][path.replace('subjects.a.','subjects.b.')]=field(str(item['value']).replace('甲','乙'))
        scene['fields']['interaction']={'status':'not_applicable','value':None}
        scene['fields']['subjects.b.gaze']=field({'target':'subject:a'})
        scene['fields']['framing']=field({'excluded':['subject:a']})
        for out in prompts(scene):
            self.assertIn('主体 a',out['prompt'])
            self.assertIn('本镜在画外',out['prompt'])
            self.assertNotIn('身份甲',out['prompt'])
            self.assertIn('身份乙',out['prompt'])
            self.assertEqual(out['scene']['fields']['subjects.b.gaze']['value']['target'],'subject:a')

    def test_alias_and_global_prose_are_not_rewritten_by_scope(self):
        scene=fixture()
        scene['fields']={k.replace('subjects.a.','character.'):v for k,v in scene['fields'].items()}
        scene['fields']['camera.angle']=field('保留原有机位：在人物左侧')
        scene['fields']['framing']=field({'excluded':['character']})
        for out in prompts(scene):
            self.assertNotIn('身份甲',out['prompt'])
            self.assertIn('保留原有机位：在人物左侧',out['prompt'])
            self.assertEqual(out['frame_projection']['global_prose'],'preserved_without_inference')

    def test_scope_input_is_type_safe_and_invalid_cli_is_atomic(self):
        for spec in ({'mode':[]},{'mode':{}},{'mode':'partial','parts':['unknown']},
                     {'mode':'partial','parts':[{}]}, {'mode':'partial','parts':['hands'],'include_fields':[{}]},
                     {'mode':'offscreen','parts':['hands']}):
            scene=fixture();scene['fields']['framing']=field({'subject_visibility':{'a':spec}})
            checked=compile_scene(scene,delivery=True)
            self.assertFalse(checked['ok'],spec)
            self.assertIsNone(checked['prompt'])
        scene=fixture();scene['fields']['framing']=field({'excluded':['subject:a'],'visible':['subjects.a.left_hand']})
        for style in ('full','compact','legacy'):
            code,out=run('compile','-','--delivery','--prompt-style',style,'--json',data=json.dumps(scene))
            self.assertEqual(code,2,out)
            self.assertIsNone(out['prompt'])

    def test_explicit_include_preserves_authored_broad_text_exactly(self):
        scene=fixture()
        sentence='这段是作者明确要求保留的跨部位全文，不做改写'
        scene['fields']['subjects.a.clothing']=field(sentence)
        scene['fields']['framing']=field({'subject_visibility':{'a':{
            'mode':'partial','parts':['cuffs'],'include_fields':['clothing']}}})
        for out in prompts(scene):
            self.assertIn(sentence,out['prompt'])
            self.assertNotIn('完整表情甲',out['prompt'])

    def test_series_audit_records_explicit_scope_change_as_shot_difference(self):
        from ds.series import audit_series
        one=fixture();two=deepcopy(one)
        one['fields']['framing']=field({'subject_visibility':{'a':{'mode':'partial','parts':['hands']}}})
        two['fields']['framing']=field({'subject_visibility':{'a':{'mode':'partial','parts':['eyes']}}})
        out=audit_series([one,two])
        pair=out['pairs'][0]
        self.assertNotEqual(pair['kind'],'exact',out)

    def test_scope_schema_explains_required_lists_and_nonexclusive_full(self):
        from ds.compiler import scene_schema
        scope=scene_schema()['frame_visibility']
        self.assertIn('partial',scope['subject_visibility']['<declared_subject_id>']['mode'])
        self.assertIn('hands',scope['parts'])
        self.assertIn('never hides',scope['required_not_exclusive'])

    def test_new_scope_cannot_bypass_extended_layout_keep_conflicts(self):
        scene=fixture()
        scene['fields']['layout']=field({'anchors':[{'id':'face','label':'人物面部',
            'role':'主体','box':[.2,.2,.3,.3],'subject':'a','keep':True}],
            'controls':{'bindings':{'face':'subject:a'}}})
        for framing in ({'subject_visibility':{'a':{'mode':'offscreen'}}},
                        {'controls':{'excluded':['subject:a']}}):
            scene['fields']['framing']=field(framing)
            out=compile_scene(scene,delivery=True)
            self.assertFalse(out['ok'],out)
            self.assertIsNone(out['prompt'])
            self.assertTrue(any('VISIBILITY_CONFLICT' in issue['code'] for issue in out['issues']))

    def test_structured_framing_description_survives_scope_projection(self):
        scene=fixture()
        description={'visual_cue':'作者原始构图描述','details':['原文细节一','原文细节二']}
        scene['fields']['framing']=field({'description':description,'subject_visibility':{'a':{'mode':'partial','parts':['hands']}}})
        for out in prompts(scene):
            self.assertIn('作者原始构图描述',out['prompt'])
            self.assertIn('原文细节二',out['prompt'])
            self.assertEqual(out['scene']['fields']['framing']['value']['description'],description)
