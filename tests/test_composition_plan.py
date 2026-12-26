"""Single-frame method layers through the real CLI, including authored constraints."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
THIRDS = 'atl-04-cf9e3946d821'
SYMMETRY = 'atl-04-82cdb3b49e65'
EMPTY = 'atl-04-61232d8de576'
FOREGROUND = 'ds-spatial-layered-foreground'


def scene():
    return json.loads((ROOT / 'examples/16-layered-composition-scene.json').read_text())


def layer(identity, method, role='space', **kw):
    return {'id': identity, 'method': method, 'role': role, 'params': {}, 'scope': 'frame', 'bindings': {}, **kw}


def plan():
    return json.loads((ROOT / 'examples/17-layered-composition-plan.json').read_text())


class CompositionPlanTests(unittest.TestCase):
    def cli(self, *args, payload=None):
        proc = subprocess.run([sys.executable, '-m', 'ds', *args, '--json'], cwd=ROOT,
                              input=json.dumps(payload) if payload is not None else None,
                              text=True, capture_output=True)
        return proc.returncode, json.loads(proc.stdout)

    def call(self, action, source, request, *flags):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/'scene.json', Path(tmp)/'plan.json'
            a.write_text(json.dumps(source)); b.write_text(json.dumps(request))
            before_a, before_b = a.read_bytes(), b.read_bytes()
            answer = self.cli('composition-plan', action, str(a), '--plan', str(b), *flags)
            self.assertEqual(a.read_bytes(), before_a)
            self.assertEqual(b.read_bytes(), before_b)
            return answer

    def test_schema_exposes_six_roles_and_explicit_no_pixel_claim(self):
        rc, data = self.cli('composition-plan', 'schema')
        self.assertEqual(rc, 0, data)
        self.assertEqual(set(data['roles']), {'skeleton','path','space','weight','frame','look'})
        self.assertEqual(data['scope'], 'single_frame')
        self.assertEqual(data['actual_image'], 'not_inspected')

    def test_spiral_thirds_space_frame_preview_and_apply(self):
        original = scene()
        rc, preview = self.call('preview', original, plan())
        self.assertEqual(rc, 0, preview)
        self.assertEqual(preview['required_moves'], ['tpl-stair-person'])
        self.assertFalse(preview['can_apply'])
        rc, blocked = self.call('apply', original, plan())
        self.assertEqual(rc, 2)
        self.assertEqual(blocked['error']['code'], 'PLAN_MOVE_REQUIRED')
        rc, applied = self.call('apply', original, plan(), '--move', 'tpl-stair-person')
        self.assertEqual(rc, 0, applied)
        self.assertEqual(applied, preview['scene'])
        self.assertEqual(applied['fields']['composition']['value']['description'], original['fields']['composition']['value']['description'])
        self.assertEqual(applied['production'], original['production'])
        for key in original['fields'].keys() - {'composition','layout'}:
            self.assertEqual(applied['fields'][key], original['fields'][key])
        self.assertEqual(len(applied['fields']['composition']['value']['plan']['layers']), 2)
        person = next(x for x in applied['fields']['layout']['value']['anchors'] if x.get('subject') == 'a')
        self.assertAlmostEqual(person['box'][0] + person['box'][2]/2, 1/3)
        for command in (('validate','--strict'), ('compile',)):
            rc, result = self.cli(command[0], '-', *command[1:], payload=applied)
            self.assertEqual(rc, 0, result)
            if command[0] == 'compile':
                for phrase in ('石质旋梯','连续旋梯弧线为构图主轴','空处与主体形成明确面积反差','左侧纵向三分线','保留中心开口','近侧承重梯段'):
                    self.assertIn(phrase, result['prompt'])
                self.assertNotIn(THIRDS, result['prompt'])
                self.assertNotIn('tpl-stair-person', result['prompt'])

    def test_explicit_move_cannot_bypass_layout_lock(self):
        value = scene(); value['fields']['layout']['locked'] = True
        rc, result = self.call('apply', value, plan(), '--move', 'tpl-stair-person')
        self.assertEqual(rc, 2); self.assertEqual(result['error']['code'], 'PLAN_LOCKED')

    def test_composition_lock_and_na_cannot_be_overridden(self):
        for entry in ({'status':'specified','value':'原构图','locked':True}, {'status':'not_applicable'}):
            value = scene(); value['fields']['composition'] = entry
            rc, result = self.call('preview', value, plan())
            self.assertEqual(rc, 2, result)
            self.assertIn(result['error']['code'], {'PLAN_LOCKED','PLAN_NOT_APPLICABLE'})

    def test_fixed_policy_kept(self):
        value = scene(); value['coherence'] = {'fixed': {'composition': deepcopy(value['fields']['composition']['value'])}}
        rc, result = self.call('preview', value, plan())
        self.assertEqual(rc, 2); self.assertEqual(result['error']['code'], 'PLAN_LOCKED')

    def test_same_anchor_opposing_constraints_conflict_atomically(self):
        request = plan(); request['layers'] = [request['layers'][0], layer('other', THIRDS, 'path',
            bindings={'subject':'anchor:tpl-stair-person'}, params={'subject_line':'右侧纵向三分线'})]
        rc, result = self.call('preview', scene(), request)
        self.assertEqual(rc, 2); self.assertEqual(result['error']['code'], 'PLAN_POSITION_CONFLICT')
        self.assertNotIn('scene', result)

    def test_symmetry_off_axis_conflict_without_parsing_prose(self):
        request = {'layers': [layer('center', SYMMETRY, 'skeleton'), layer('offset', 'pattern-off-axis', 'path')]}
        rc, result = self.call('preview', scene(), request)
        self.assertEqual(rc, 2); self.assertEqual(result['error']['code'], 'PLAN_ALIGNMENT_CONFLICT')

    def test_distinct_local_regions_allow_different_alignment(self):
        request = {'layers': [layer('center', SYMMETRY, 'skeleton', scope='anchor:tpl-stair-upper'),
            layer('offset', 'pattern-off-axis', 'skeleton', scope='anchor:tpl-stair-landing')]}
        rc, result = self.call('preview', scene(), request)
        self.assertEqual(rc, 0, result)

    def test_projection_conflict(self):
        request = {'layers':[layer('ortho','ds-spatial-parallel-projection'),layer('oblique','ds-spatial-oblique-projection')]}
        rc, result = self.call('preview', scene(), request)
        self.assertEqual(rc, 2); self.assertEqual(result['error']['code'], 'PLAN_PROJECTION_CONFLICT')

    def test_existing_projection_and_fullframe_photo_are_checked(self):
        request = {'layers':[layer('ortho','ds-spatial-parallel-projection')]}
        for field in ('focus','style'):
            value = scene()
            value['fields'][field] = {'status':'specified', 'value':
                {'controls':{'projection':{'model':'rectilinear'}}} if field=='focus' else
                {'scope':'whole_frame','render_medium':'photography'}}
            rc, result = self.call('preview', value, request)
            self.assertEqual(rc, 2, result)
            self.assertIn(result['error']['code'], {'PLAN_PROJECTION_CONFLICT','PLAN_MEDIUM_CONFLICT'})

    def test_flat_and_deep_space_conflict(self):
        rc, result = self.call('preview', scene(), {'layers':[layer('flat','ds-spatial-flat-space'),layer('deep','ds-spatial-deep-space')]})
        self.assertEqual(rc,2); self.assertEqual(result['error']['code'],'PLAN_DEPTH_CONFLICT')

    def test_unknown_binding_and_misspelled_keys_are_errors(self):
        for request in ({'layers':[layer('x', THIRDS, 'skeleton', bindings={'subject':'anchor:missing'})]},
                        {'layers':[layer('x', THIRDS, 'skeleton', scopes='frame')]},
                        {'layers':[layer('x', THIRDS, 'skeleton', params={'misspelled':1})]}):
            rc, result = self.call('preview', scene(), request)
            self.assertEqual(rc, 2, result)

    def test_same_layer_is_idempotent_but_changed_layer_not_silently_replaced(self):
        request = {'layers':[layer('air',EMPTY,'weight')]}
        rc, applied = self.call('apply',scene(),request); self.assertEqual(rc,0,applied)
        rc, again = self.call('apply',applied,request); self.assertEqual(rc,0,again); self.assertEqual(again,applied)
        request['layers'][0]['params']['empty_share_pct']=60
        rc, result = self.call('apply',applied,request)
        self.assertEqual(rc,2); self.assertEqual(result['error']['code'],'PLAN_LAYER_CONFLICT')

    def test_single_primary_skeleton_per_scope(self):
        rc, result = self.call('preview',scene(),{'layers':[layer('one',THIRDS,'skeleton'),layer('two',EMPTY,'skeleton')]})
        self.assertEqual(rc,2); self.assertEqual(result['error']['code'],'PLAN_PRIMARY_CONFLICT')

    def test_scene_validation_rechecks_manually_edited_plan(self):
        request={'layers':[layer('air',EMPTY,'weight')]}
        rc, applied=self.call('apply',scene(),request);self.assertEqual(rc,0,applied)
        applied['fields']['composition']['value']['plan']['layers'][0]['params']['empty_share_pct']=200
        rc,result=self.cli('validate','-',payload=applied)
        self.assertEqual(rc,2);self.assertTrue(any('PARAMETER_OUT_OF_RANGE' in x['code'] for x in result['issues']))

    def test_no_existing_plan_does_not_change_compiler(self):
        from ds.compiler import compile_scene
        original=scene(); before=compile_scene(original)
        rc, _=self.call('preview',original,plan());self.assertEqual(rc,0)
        self.assertEqual(compile_scene(original),before)

    def test_role_rejects_unrelated_face_method(self):
        from ds.methods import load_methods
        method=next(k for k,v in load_methods().items() if v['target'].startswith('subjects.'))
        rc,result=self.call('preview',scene(),{'layers':[layer('wrong',method,'look')]})
        self.assertEqual(rc,2);self.assertEqual(result['error']['code'],'PLAN_ROLE_TARGET')

    def test_preview_refuses_method_that_would_influence_locked_light(self):
        from ds.methods import load_methods
        method=next(k for k,v in load_methods().items() if v['target']=='light' and not v.get('writes'))
        source=scene();source['fields']['light']['locked']=True
        rc,result=self.call('preview',source,{'layers':[layer('light',method,'look')]})
        self.assertEqual(rc,2);self.assertEqual(result['error']['code'],'PLAN_LOCKED')

    def test_legacy_projection_selected_in_source_conflicts_with_deep_plan(self):
        from ds.cli import _apply_method
        from ds.methods import render_method
        source=_apply_method(scene(),render_method('ds-spatial-parallel-projection'),subject=None,append=False)
        rc,result=self.call('preview',source,{'layers':[layer('deep','ds-spatial-deep-space')]})
        self.assertEqual(rc,2);self.assertEqual(result['error']['code'],'PLAN_DEPTH_CONFLICT')

    def test_legacy_symmetry_source_conflicts_with_off_axis_plan(self):
        from ds.cli import _apply_method
        from ds.methods import render_method
        source=_apply_method(scene(),render_method(SYMMETRY),subject=None,append=False)
        rc,result=self.call('preview',source,{'layers':[layer('offset','pattern-off-axis','path')]})
        self.assertEqual(rc,2);self.assertEqual(result['error']['code'],'PLAN_ALIGNMENT_CONFLICT')

    def test_malformed_placement_returns_json_error_not_traceback(self):
        for anchor,center in (([],[.5,.5]), ('tpl-stair-person',[True,.5]), ('tpl-stair-person',[.5])):
            rc,result=self.call('preview',scene(),{'layers':[layer('air',EMPTY,'weight',placements=[{'anchor':anchor,'center':center}])]})
            self.assertEqual(rc,2);self.assertEqual(result['error']['code'],'PLAN_POSITION')

    def test_unrelated_malformed_layout_does_not_crash_validation_with_plan(self):
        source=scene();source['fields']['composition']['value']['plan']={'layers':[layer('center',SYMMETRY,'skeleton',scope='anchor:tpl-stair-upper'),layer('offset','pattern-off-axis','path',scope='anchor:tpl-stair-landing')]}
        source['fields']['layout']['value']['anchors'][0]['box']=None
        rc,result=self.cli('validate','-',payload=source)
        self.assertEqual(rc,2);self.assertTrue(result['issues'])

    def test_two_stdin_documents_have_clear_error(self):
        rc,result=self.cli('composition-plan','preview','-','--plan','-',payload={})
        self.assertEqual(rc,2);self.assertEqual(result['error']['code'],'stdin_conflict')

    def test_malformed_projection_is_a_validation_error_not_exception(self):
        for model in (['orthographic'], {'unexpected':1}):
            source=scene()
            source['fields']['composition']['value']['plan']={'layers':[layer('deep','ds-spatial-deep-space')]}
            source['fields']['focus']={'status':'specified','value':{'controls':{'projection':{'model':model}}}}
            rc,result=self.cli('validate','-',payload=source)
            self.assertEqual(rc,2)
            self.assertTrue(any(x['code'].startswith('SCENE_CONTROL') for x in result['issues']))
    def test_overall_intent_coordinates_layers_reading_order_and_global_cues(self):
        source = scene()
        source['fields']['mood'] = {'status': 'specified', 'value': '安静中带有向上的希望'}
        source['fields']['grading'] = {'status': 'specified', 'value': '中长款灰阶，亮部柔和，暗部保留石纹'}
        request = plan()
        request['intent'] = {
            'statement': '先让旋梯的连续弧线建立建筑尺度，再落到回望的人，保留安静而有呼吸的停顿。',
            'primary': 'anchor:tpl-stair-upper',
            'supporting': ['anchor:tpl-stair-landing', 'anchor:tpl-stair-person'],
        }
        rc, preview = self.call('preview', source, request)
        self.assertEqual(rc, 0, preview)
        self.assertEqual(preview['coordination']['reading_order'],
                         ['石质旋梯的远层弧边', '石质旋梯的近侧承重梯段', '梯面上完整的单人轮廓'])
        self.assertIn('mood', preview['coordination']['global_cues'])
        rc, applied = self.call('apply', source, request, '--move', 'tpl-stair-person')
        self.assertEqual(rc, 0, applied)
        rc, result = self.cli('validate', '-', '--strict', payload=applied)
        self.assertEqual(rc, 0, result)
        rc, result = self.cli('compile', '-', payload=applied)
        self.assertEqual(rc, 0, result)
        for phrase in (request['intent']['statement'], '阅读顺序：石质旋梯的远层弧边 → 石质旋梯的近侧承重梯段 → 梯面上完整的单人轮廓', '次要区域的视觉对比弱于第一落点', '安静中带有向上的希望', '暗部保留石纹'):
            self.assertIn(phrase, result['prompt'])

    def test_intent_updates_attention_once_and_rechecks_hand_edits(self):
        source = scene()
        del source['fields']['layout']['value']['attention']
        request = {'layers': [layer('air', EMPTY, 'weight')], 'intent': {
            'statement': '人物是第一阅读点，旋梯只作为空间回应。',
            'primary': 'anchor:tpl-stair-person',
            'supporting': ['anchor:tpl-stair-upper'],
        }}
        rc, preview = self.call('preview', source, request)
        self.assertEqual(rc, 0, preview)
        self.assertIn('layout.attention', [x['path'] for x in preview['changes']])
        rc, applied = self.call('apply', source, request)
        self.assertEqual(rc, 0, applied)
        self.assertEqual(applied['fields']['layout']['value']['attention'],
                         ['tpl-stair-person', 'tpl-stair-upper'])
        applied['fields']['layout']['value']['attention'].reverse()
        rc, result = self.cli('validate', '-', payload=applied)
        self.assertEqual(rc, 2)
        self.assertTrue(any(x['code'] == 'PLAN_ATTENTION_MISMATCH' for x in result['issues']))

    def test_intent_never_silently_reorders_existing_attention(self):
        request = plan()
        request['intent'] = {'statement': '人物优先。', 'primary': 'anchor:tpl-stair-person'}
        rc, result = self.call('preview', scene(), request)
        self.assertEqual(rc, 2)
        self.assertEqual(result['error']['code'], 'PLAN_ATTENTION_CONFLICT')
        self.assertNotIn('scene', result)

    def test_intent_rejects_duplicate_or_unknown_reading_points(self):
        for primary, supporting in [('anchor:missing', []),
                                    ('anchor:tpl-stair-person', ['anchor:tpl-stair-person'])]:
            request = {'layers': [layer('air', EMPTY, 'weight')],
                       'intent': {'statement': '一个明确目标。', 'primary': primary, 'supporting': supporting}}
            rc, result = self.call('preview', scene(), request)
            self.assertEqual(rc, 2, result)
            self.assertIn(result['error']['code'], {'PLAN_BINDING', 'PLAN_INTENT'})

    def test_grading_can_be_a_coordinated_look_layer(self):
        request = {'layers': [layer('tone', 'ds-aesthetic-tonal-scale', 'look')]}
        rc, result = self.call('preview', scene(), request)
        self.assertEqual(rc, 0, result)
        self.assertEqual(result['layers'][0]['role'], 'look')

    def test_coordination_warns_about_density_without_fake_aesthetic_score(self):
        layers = [layer(f'weight-{index}', EMPTY, 'weight', params={'empty_share_pct': 55 + index})
                  for index in range(4)]
        request = {'layers': layers, 'intent': {
            'statement': '让人物与中央空域形成安静的尺度对照。',
            'primary': 'anchor:tpl-stair-upper',
            'supporting': ['anchor:tpl-stair-landing', 'anchor:tpl-stair-person'],
        }}
        rc, result = self.call('preview', scene(), request)
        self.assertEqual(rc, 0, result)
        self.assertTrue(any(x['code'] == 'HARMONY_ROLE_DENSITY' for x in result['coordination']['warnings']))
        self.assertNotIn('aesthetic_score', result['coordination'])

    def test_plan_cannot_reference_excluded_or_projected_anchors(self):
        from ds.compiler import compile_scene, validate_scene
        from ds.composition_plan import CompositionPlanError, plan_composition
        source = json.loads((ROOT / 'examples/00-portrait-single.json').read_text())
        fields = source['fields']
        layout = {'anchors': [
            {'id': 'face', 'subject': 'a', 'label': '面部', 'role': '主体', 'keep': False, 'box': [.1,.1,.2,.2]},
            {'id': 'book', 'label': '书页', 'role': '物件', 'box': [.6,.6,.2,.2]}]}
        fields['layout'] = {'status': 'specified', 'value': layout}
        fields['framing']['value'] = {'excluded': ['subject:a']}
        request = {'layers': [layer('air', EMPTY, 'weight')],
                   'intent': {'statement': '先看人物', 'primary': 'anchor:face'}}
        layout['attention'] = ['face']
        fields['composition']['value'] = {'plan': request}
        for check in (validate_scene, compile_scene):
            report = check(source, strict=True)
            self.assertFalse(report['ok'])
            self.assertTrue(any(i['code'] == 'PLAN_ANCHOR_EXCLUDED' and i['path'].endswith('.intent.primary')
                                for i in report['issues']))
        request['intent']['primary'] = 'anchor:book'
        layout['attention'] = ['book']
        self.assertTrue(compile_scene(source)['ok'])

        fields['composition']['value'] = '窗边构图'
        layout['controls'] = {'bindings': {'face': 'subject:a'}}
        for framing in ({'excluded': ['anchor:face']}, {'controls': {'excluded': ['anchor:face']}},
                        {'subject_visibility': {'a': {'mode': 'offscreen'}}}):
            fields['framing']['value'] = framing
            for extra in ({'scope': 'anchor:face'}, {'bindings': {'subject': 'anchor:face'}},
                          {'placements': [{'anchor': 'face', 'center': [.2, .2]}]}):
                with self.subTest(framing=framing, extra=extra), self.assertRaises(CompositionPlanError) as failure:
                    plan_composition(source, {'layers': [layer('air', EMPTY, 'weight', **extra)]})
                self.assertEqual(failure.exception.code, 'PLAN_ANCHOR_EXCLUDED')
            allowed = {'layers': [layer('air', EMPTY, 'weight', scope='anchor:book')]}
            self.assertTrue(compile_scene(plan_composition(source, allowed, apply=True))['ok'])
