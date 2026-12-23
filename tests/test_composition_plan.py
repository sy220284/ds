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
    from ds.scene_templates import plan_scene_template
    value = json.loads((ROOT / 'examples/00-portrait-single.json').read_text())
    for key in ('composition', 'framing'):
        value['fields'].pop(key)
    value['fields']['subjects.a.pose']['value'] = '站在旋梯近段回头，双脚接触梯面'
    value['fields']['subjects.a.appearance']['locked'] = True
    value['production'] = {'blocking': {'objects': {'stair': {'kind': 'support', 'label': '石质旋梯'}}, 'actors': {}}}
    return plan_scene_template(value, 'spiral-stair-scale', {'actor': 'a', 'stair': 'stair'})['scene']


def layer(identity, method, role='space', **kw):
    return {'id': identity, 'method': method, 'role': role, 'params': {}, 'scope': 'frame', 'bindings': {}, **kw}


def plan():
    return {'layers': [
        layer('thirds', THIRDS, 'skeleton', bindings={'subject': 'anchor:tpl-stair-person'},
              params={'subject_line': '左侧纵向三分线', 'minor_clue': '已声明的近梯段'}),
        layer('air', EMPTY, 'weight', params={'empty_surface': '光线均匀的墙面', 'anchor_position': '画面左下'}),
        layer('foreground', FOREGROUND, 'frame',
              bindings={'carriers': ['anchor:tpl-stair-upper', 'anchor:tpl-stair-landing']}, params={'layers': 2}),
    ]}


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
        self.assertEqual(len(applied['fields']['composition']['value']['plan']['layers']), 3)
        person = next(x for x in applied['fields']['layout']['value']['anchors'] if x.get('subject') == 'a')
        self.assertAlmostEqual(person['box'][0] + person['box'][2]/2, 1/3)
        for command in (('validate','--strict'), ('compile',)):
            rc, result = self.cli(command[0], '-', *command[1:], payload=applied)
            self.assertEqual(rc, 0, result)
            if command[0] == 'compile':
                for phrase in ('石质旋梯','主骨架','视觉重量','局部框景','三分','前景'):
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

if __name__ == '__main__': unittest.main()
