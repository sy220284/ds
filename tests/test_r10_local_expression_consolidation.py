from copy import deepcopy
import json
from pathlib import Path
import unittest
from itertools import product

from ds.assets import AssetError, apply_asset, apply_assets, load_asset_catalog, show_asset
from ds.compiler import compile_scene
from ds.facial_controls import face_value_problem
from ds.facial_audit import audit_facial_performance
from ds.intent_search import discover_choices
from ds.method_application import apply_method
from ds.methods import render_method
from test_method_cli import run

ROOT=Path(__file__).resolve().parents[1]

def base():
    scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
    scene['fields']['subjects.a.expression']={'status':'specified','value':'表情自然'}
    return scene

class LocalExpressionConsolidation(unittest.TestCase):
    def test_canonical_counts_and_real_default_or_explicit_bound_parameters(self):
        c=load_asset_catalog()
        local=[a for a in c['assets'] if a['target'].split('.')[-1] in ('brow_expression','cheek_expression','jaw_expression')]
        self.assertEqual(len(local),12)
        self.assertEqual(sum(a['target'].rsplit('.',1)[-1]=='expression' for a in c['assets']),63)
        ids={r['id'] for r in c['assets']}
        self.assertNotIn('jaw-motion-settled',ids)
        self.assertNotIn('brow-motion-released',ids)
        self.assertNotIn('cheek-motion-high-lift',ids)
        scene=base()
        default=apply_asset(scene,'jaw-motion-soft-rest',subject='a')
        self.assertEqual(default['fields']['subjects.a.jaw_expression']['value'],{'state':'rest','phase':'settled'})
        moving=apply_asset(scene,'jaw-motion-soft-rest',subject='a',bindings={'phase':'releasing'})
        self.assertEqual(moving['fields']['subjects.a.jaw_expression']['value'],{'state':'rest','phase':'releasing'})
        selected=apply_asset(scene,'cheek-motion-lift',subject='a',bindings={'side':'right','intensity':'clear'})
        self.assertEqual(selected['fields']['subjects.a.cheek_expression']['value'],
                         {'state':'lift','side':'right','intensity':'clear','phase':'held'})
        self.assertIn('right',show_asset(c,'cheek-motion-lift')['parameter_choices']['side']['choices'])
        with self.assertRaises(AssetError):
            apply_asset(scene,'jaw-motion-soft-rest',subject='a',bindings={'side':'left'})
        with self.assertRaises(AssetError):
            apply_asset(scene,'jaw-motion-soft-rest',subject='a',bindings={'phase':'held'})

    def test_all_registered_optional_finite_choices_render_valid_values(self):
        from ds.assets import _BIND_ENUMS,_subst
        c=load_asset_catalog()
        for row in c['assets']:
            if not row.get('binding_defaults'):continue
            keys=list(row['binding_defaults'])
            domains=[_BIND_ENUMS[row['bindings'][key]] for key in keys]
            for choices in product(*(list(d) for d in domains)):
                env=dict(zip(keys,choices))
                env.update({k+'_label':d[x] for k,d,x in zip(keys,domains,choices)})
                value=_subst(row['value'],env,row['id'])
                self.assertIsNone(face_value_problem(row['target'].rsplit('.',1)[-1],value),(row['id'],value))

    def test_phase_only_is_not_visible_signature_change_but_state_is(self):
        s=base()
        a=apply_asset(s,'jaw-motion-soft-rest',subject='a')
        b=apply_asset(s,'jaw-motion-soft-rest',subject='a',bindings={'phase':'releasing'})
        report=audit_facial_performance([a,b])
        self.assertEqual(report['pairs'][0]['classification'],'unconfirmed_change')
        c=apply_asset(s,'jaw-motion-brace',subject='a')
        report=audit_facial_performance([a,c])
        self.assertEqual(report['pairs'][0]['classification'],'confirmed_change')

    def test_explicit_negative_and_compound_incompatibility(self):
        scene=base()
        denied=deepcopy(scene)
        denied['fields']['negative']={'status':'specified','value':'不要右侧面颊上抬'}
        with self.assertRaises(AssetError):
            apply_asset(denied,'cheek-motion-lift',subject='a',bindings={'side':'right'})
        self.assertTrue(compile_scene(apply_asset(denied,'cheek-motion-lift',subject='a',bindings={'side':'left'}))['ok'])
        with self.assertRaises(AssetError) as err:
            apply_assets(scene,[{'id':'emotion-delighted','subject':'a'},
                                {'id':'cheek-motion-resting','subject':'a'}])
        self.assertIn('FACE_LOCAL_COMPOSITE_CONFLICT',{i['code'] for i in err.exception.details['issues']})
        chosen=apply_assets(scene,[{'id':'emotion-gentle','subject':'a'},
                                  {'id':'cheek-motion-lift','subject':'a'}])
        self.assertTrue(compile_scene(chosen)['ok'])

    def test_exact_compound_clause_removed_only_from_model_projection(self):
        s=apply_assets(base(),[{'id':'emotion-relieved','subject':'a'},
                 {'id':'jaw-motion-soft-rest','subject':'a','bindings':{'phase':'releasing'}}])
        before=deepcopy(s)
        code,out=run('compile','-','--prompt-style','compact','--json',data=json.dumps(s,ensure_ascii=False))
        self.assertEqual(code,0,out)
        self.assertNotIn('下颌从绷紧回到松弛',out['prompt'])
        self.assertIn('双唇自然合拢',out['prompt'])
        self.assertIn('从发力形态回到静息',out['prompt'])
        self.assertEqual(s,before)
        self.assertIn('下颌从绷紧回到松弛',s['fields']['subjects.a.expression']['value']['description'])
        manual=deepcopy(s);manual['fields']['subjects.a.expression']['source']='author'
        code,out=run('compile','-','--prompt-style','compact','--json',data=json.dumps(manual,ensure_ascii=False))
        self.assertEqual(code,0,out)
        self.assertIn('下颌从绷紧回到松弛',out['prompt'])

    def test_brow_method_same_typed_axis_and_exact_receipt(self):
        from ds.method_parameter_receipts import trusted_method_render
        s=base()
        result=render_method('atl-22-8d7868c625d3',{'side':'人物自身右眉'})
        out=apply_method(s,result,subject='a',append=False)
        state=out['fields']['subjects.a.brow_expression']['value']
        self.assertEqual(state['state'],'outer_peak_up')
        self.assertEqual(state['side'],'right')
        self.assertEqual(state['description'],result['instruction'])
        self.assertIsNotNone(trusted_method_render(out,'subjects.a.brow_expression'))
        code,compiled=run('compile','-','--prompt-style','compact','--json',data=json.dumps(out,ensure_ascii=False))
        self.assertEqual(code,0,compiled)
        self.assertEqual(compiled['prompt'].count('只提外眉峰'),1)

    def test_compound_families_cover_every_live_expression_and_keep_variants(self):
        from ds.expression_families import _GROUP_FOR
        c=load_asset_catalog()
        expressions={a['id'] for a in c['assets'] if a['target'].endswith('.expression')}
        self.assertEqual(expressions,set(_GROUP_FOR))
        self.assertEqual(len(expressions),63)
        rows=discover_choices('互动神态',kind='asset',dimension='expression',limit=100)['results']
        self.assertEqual(len(rows),8)
        self.assertEqual(sum(1+len(r['expression_family'].get('matched_variants',[])) for r in rows),28)
        self.assertEqual(discover_choices('emotion-relieved',kind='asset')['results'][0]['id'],'emotion-relieved')
        s=base()
        x=apply_asset(s,'emotion-pleasant-surprise',subject='a',bindings={'phase':'releasing'})
        self.assertIn('正在回合',x['fields']['subjects.a.expression']['value']['description'])
        self.assertEqual(x['fields']['subjects.a.expression']['value']['mouth'],'parted')
        y=apply_asset(s,'emotion-curious',subject='a',bindings={'brow_side':'both'})
        self.assertIn('两侧眉头',y['fields']['subjects.a.expression']['value']['description'])

    def test_hidden_local_region_does_not_become_new_facial_geometry(self):
        from ds.frame_visibility import project_frame
        scene=base()
        selected=apply_asset(scene,'cheek-motion-lift',subject='a')
        scene['fields']['framing']['value']={'shot':'手部特写','excluded':['a.face']}
        with self.assertRaises(AssetError):
            apply_asset(scene,'cheek-motion-lift',subject='a')
        selected['fields']['framing']=deepcopy(scene['fields']['framing'])
        projection,trace=project_frame(selected)
        self.assertEqual(projection['fields']['subjects.a.cheek_expression']['status'],'not_applicable')
        self.assertTrue(any(x['path']=='fields.subjects.a.cheek_expression' for x in trace['omitted']))
