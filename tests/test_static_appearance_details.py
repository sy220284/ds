"""Static, optional morphology controls: no identity or state assumptions."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.assets import apply_assets, list_assets, load_asset_catalog
from ds.compiler import compile_scene, scene_schema
from ds.methods import load_methods, method_schema, render_method
from ds.workflow import revise_scene, merge_scenes, variants, WorkflowError
from test_compiler import add_subject, field, make_scene
from test_method_cli import run

AXES = {
    'ear_structure': ('耳廓耳垂', 'face', 'appearance'),
    'natural_asymmetry': ('自然不对称', 'face', 'appearance'),
    'facial_placement': ('五官相对位置', 'face', 'appearance'),
    'brow_detail': ('眉毛疏密', 'face', 'appearance'),
    'nose_detail': ('鼻小柱', 'face', 'appearance'),
    'lip_detail': ('唇珠唇缘', 'face', 'appearance'),
    'body_proportion': ('稳定身材比例', 'body', 'appearance'),
    'hair_topology': ('发束拓扑', 'hair', 'hair'),
    'skin_region': ('局部肤质', 'face', 'appearance'),
}

def method(axis):
    return 'ds-28-' + axis.replace('_', '-')

def scene():
    result = make_scene('portrait')
    for who in ('a', 'b'):
        add_subject(result, who)
        result['fields'][f'subjects.{who}.appearance'] = field('保留已定的成年人物形态')
        result['fields'][f'subjects.{who}.hair'] = field('沿用本次已选发型')
    result['fields']['interaction'] = field('两人在窗边观察陶杯')
    return result

class StaticAppearanceDetailsTests(unittest.TestCase):
    def test_schema_and_discovery_have_all_independent_axes(self):
        schema = scene_schema()
        registry = load_methods()
        for axis in AXES:
            with self.subTest(axis=axis):
                self.assertIn(axis, schema['optional_subject_attributes'])
                self.assertIn(method(axis), registry)
                self.assertEqual(method_schema(method(axis))['target'], f'subjects.{{subject}}.{axis}')

    def test_actual_cli_discovers_and_composes_all_groups_without_order_dependence(self):
        choices = []
        for axis, (query, _, _) in AXES.items():
            rc, rows = run('method', 'list', '--dimension', query, '--json')
            self.assertEqual(rc, 0, rows)
            self.assertIn(method(axis), [r['id'] for r in rows])
            schema = method_schema(method(axis))['params']
            key = next(iter(schema))
            choices.append({'id':method(axis), 'subject':'a', 'params':{key:schema[key]['choices'][-1]}})
        base = scene()
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'picks.json'
            results = []
            for selected in (choices, choices[::-1]):
                path.write_text(json.dumps({'selections':selected}), encoding='utf-8')
                rc, result = run('method','compose','-','--selections',str(path),'--json',data=json.dumps(base))
                self.assertEqual(rc, 0, result)
                results.append(result)
        self.assertEqual(results[0], results[1])
        self.assertEqual(set(results[0]['fields']) - set(base['fields']), {f'subjects.a.{axis}' for axis in AXES})
        for key, value in base['fields'].items():
            self.assertEqual(results[0]['fields'][key], value)

    def test_optional_and_sparse_no_implicit_age_hair_or_marks(self):
        base = scene()
        for axis in AXES:
            with self.subTest(axis=axis):
                no_op = render_method(method(axis))
                self.assertEqual(no_op['field_values'], {})
                status, after = run('method', 'apply', '-', method(axis), '--subject', 'a', '--json', data=json.dumps(base))
                self.assertEqual(status, 0, after)
                self.assertEqual(base, after)
                params = method_schema(method(axis))['params']
                first = next(iter(params))
                value = params[first]['choices'][-1]
                one = render_method(method(axis), {first:value})
                self.assertEqual(one['field_values'], {params[first]['label']:value})
                for key in params.keys() - {first}:
                    self.assertNotIn(params[key]['label'], one['instruction'])
        self.assertEqual(method_schema('atl-24-c3831e358467')['params']['pattern']['default'], '无')

    def test_catalog_options_are_authored_generic_and_compile_all_styles(self):
        catalog = load_asset_catalog()
        picks = []
        for axis, (query, _, _) in AXES.items():
            assets = list_assets(catalog, dimension=query)
            self.assertGreaterEqual(len(assets), 3, axis)
            params = method_schema(method(axis))['params']
            allowed = {spec['label']:spec['choices'] for spec in params.values()}
            for row in assets:
                self.assertEqual(row['provenance']['kind'], 'synthetic')
                self.assertEqual(row['target'], f'subjects.{{subject}}.{axis}')
                self.assertFalse(row.get('patches'))
                self.assertTrue(row['value'])
                for label, value in row['value'].items():
                    self.assertIn(label, allowed)
                    self.assertIn(value, allowed[label])
            picks.append({'id':assets[0]['id'], 'subject':'a'})
        before = scene()
        after = apply_assets(before, picks, catalog)
        changed = {key for key in after['fields'] if after['fields'][key] != before['fields'].get(key)}
        self.assertEqual(changed, {f'subjects.a.{axis}' for axis in AXES})
        for style in ('full', 'compact', 'legacy'):
            status, out = run('compile', '-', '--json', '--prompt-style', style, data=json.dumps(after))
            self.assertEqual(status, 0, out)
            self.assertTrue(out['ok'])
            for path in changed:
                for value in after['fields'][path]['value'].values():
                    self.assertIn(value, out['prompt'])
            for text in ('20岁', '少女', '女性', 'v128', '八字', 'source_id', 'ds-28-'):
                self.assertNotIn(text, out['prompt'])

    def test_every_choice_is_effective_and_invalid_values_are_rejected(self):
        for axis in AXES:
            definition = method_schema(method(axis))
            for key, spec in definition['params'].items():
                self.assertGreaterEqual(len(spec['choices']), 3)
                instructions = set()
                for value in spec['choices']:
                    result = render_method(method(axis), {key:value})
                    self.assertIn(value, result['instruction'])
                    instructions.add(result['instruction'])
                self.assertEqual(len(instructions), len(spec['choices']))
                with self.assertRaises(ValueError):
                    render_method(method(axis), {key:'not-a-valid-option'})

    def test_cast_parent_coherence_and_direct_locks_block_every_write_route(self):
        catalog = load_asset_catalog()
        for axis, (_, cast_dimension, parent) in AXES.items():
            identifier = list_assets(catalog, dimension=axis)[0]['id']
            params = method_schema(method(axis))['params']
            key = next(iter(params))
            values = {key:params[key]['choices'][-1]}
            for kind in ('cast', 'parent', 'coherence', 'direct'):
                with self.subTest(axis=axis, lock=kind):
                    base = scene()
                    path = f'subjects.a.{axis}'
                    if kind == 'cast':
                        base['production'] = {'cast':{'a':{'id':'identity-a','revision':1,cast_dimension:'原设定','fixed':[cast_dimension]}}}
                    elif kind == 'parent':
                        base['fields'][f'subjects.a.{parent}']['locked'] = True
                    elif kind == 'coherence':
                        base['coherence'] = {'fixed':{f'subjects.a.{parent}':base['fields'][f'subjects.a.{parent}']['value']}}
                    else:
                        base['fields'][path] = field({'已定局部':'保持'}, locked=True)
                    original = deepcopy(base)
                    with self.assertRaises(ValueError) as denied:
                        apply_assets(base, [{'id':identifier,'subject':'a'}], catalog)
                    self.assertEqual(denied.exception.code, 'asset_locked_field')
                    editable = deepcopy(base)
                    editable['fields'].setdefault(path, field('原细节'))
                    for index, operation in enumerate((
                        lambda: revise_scene(editable, {path:'新值'}),
                        lambda: merge_scenes(editable, {'fields':{path:field('新值')}}),
                        lambda: variants(editable, {path:['新值']}, count=1, seed=1),
                    )):
                        with self.assertRaises(WorkflowError) as error:
                            operation()
                        self.assertEqual(error.exception.code, 'non_variable_axis' if kind == 'direct' and index == 2 else 'locked_field')
                    with TemporaryDirectory() as temp:
                        p = Path(temp)/'params.json'; p.write_text(json.dumps(values))
                        rc, result = run('method','apply','-',method(axis),'--subject','a','--params',str(p),'--json',data=json.dumps(base))
                    self.assertEqual(rc, 2, result)
                    self.assertEqual(base, original)
                    # A fixed identity for a cannot mutate or freeze b.
                    after = apply_assets(base, [{'id':identifier,'subject':'b'}], catalog)
                    self.assertIn(f'subjects.b.{axis}', after['fields'])

    def test_sparse_update_keeps_siblings_and_state_axes(self):
        catalog = load_asset_catalog()
        for axis in AXES:
            entry = list_assets(catalog, dimension=axis)[0]
            base = apply_assets(scene(), [{'id':entry['id'],'subject':'a'}], catalog)
            base['fields']['subjects.a.physiology'] = field('慢跑后呼吸正在恢复')
            schema = method_schema(method(axis))['params']
            key = next(iter(schema)); label = schema[key]['label']
            value = schema[key]['choices'][-1]
            path = f'subjects.a.{axis}'
            with TemporaryDirectory() as temp:
                p=Path(temp)/'params.json'; p.write_text(json.dumps({key:value}))
                rc, updated = run('method','apply','-',method(axis),'--subject','a','--params',str(p),'--json',data=json.dumps(base))
            self.assertEqual(rc, 0, updated)
            self.assertEqual(updated['fields'][path]['value'], {**base['fields'][path]['value'], label:value})
            self.assertEqual({k:v for k,v in updated['fields'].items() if k != path}, {k:v for k,v in base['fields'].items() if k != path})

    def test_fixed_static_features_leave_transient_expression_gaze_and_physiology_editable(self):
        base = scene()
        base['fields']['subjects.a.physiology'] = field('平缓呼吸')
        base['production']={'cast':{'a':{'id':'identity-a','revision':1,'face':'原脸','body':'原身体','hair':'原发型','fixed':['face','body','hair']}}}
        for axis, text in (('expression','放松地微笑'), ('gaze','看向窗外的树'), ('physiology','跑步后呼吸逐渐平稳')):
            result = revise_scene(base, {f'subjects.a.{axis}':text})
            self.assertEqual(result['fields'][f'subjects.a.{axis}']['value'], text)
