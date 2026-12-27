"""Read-only adaptive methods: exact bounds, constraints and complete witnesses."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.methods import method_schema, render_method

ROOT=Path(__file__).resolve().parents[1]
ZOOM='atl-10-9e6897e37d8e'
ANONYMOUS='atl-02-1da560802298'


def cli(*args, data=None):
    cp=subprocess.run([sys.executable,'-m','ds',*map(str,args),'--json'],cwd=ROOT,
                      input=json.dumps(data,ensure_ascii=False) if data is not None else None,
                      text=True,capture_output=True)
    return cp.returncode,json.loads(cp.stdout)


def fixture(name):return json.loads((ROOT/'examples'/name).read_text())


class AdaptiveParameterTests(unittest.TestCase):
    def advisor(self, method, selected, **kwargs):
        from ds.adaptive_parameters import recommend_parameters
        return recommend_parameters(method,selected,**kwargs)

    def test_schema_default_output_unchanged_and_opt_in_cli_has_integer_bounds(self):
        self.assertEqual(cli('method','schema',ZOOM),(0,method_schema(ZOOM)))
        code,out=cli('method','schema',ZOOM,'--params','-',data={'short':70})
        self.assertEqual(code,0,out)
        report=out['adaptive']
        self.assertEqual(report['parameters']['long']['range'],{'min':71,'max':200,'min_inclusive':True,'max_inclusive':True,'excluded':[]})
        chosen=report['recommended']['parameters']
        self.assertEqual(chosen['short'],70)
        self.assertGreaterEqual(chosen['long'],71)
        self.assertEqual(render_method(ZOOM,chosen)['parameters'],chosen)

    def test_explicit_long_preserved_and_conflict_not_repaired(self):
        okay=self.advisor(ZOOM,{'short':70,'long':100})
        self.assertEqual(okay['recommended']['parameters']['long'],100)
        self.assertEqual(okay['recommended']['sources']['long'],'selected')
        bad=self.advisor(ZOOM,{'short':70,'long':65})
        self.assertEqual(bad['selected'],{'short':70,'long':65})
        self.assertEqual(bad['status'],'disabled')
        self.assertIsNone(bad['recommended'])
        self.assertTrue(any(r['code']=='CONSTRAINT_FAILED' for r in bad['reasons']))
        invalid=self.advisor(ZOOM,{'short':200})
        self.assertEqual(invalid['selected']['short'],200)
        self.assertEqual(invalid['status'],'disabled')
        self.assertEqual(invalid['reasons'][0]['code'],'PARAMETER_OUT_OF_RANGE')

    def test_float_strict_bound_stays_open_and_witness_satisfies_it(self):
        r=self.advisor('atl-08-accf11f5775d',{'start_distance_m':240.5})
        interval=r['parameters']['far_distance_m']['range']
        self.assertEqual(interval['min'],240.5)
        self.assertFalse(interval['min_inclusive'])
        w=r['recommended']['parameters']
        self.assertGreater(w['far_distance_m'],240.5)
        render_method(r['method_id'],w)

    def test_chain_bounds_propagate_and_enum_ne_does_not_offer_equal_choice(self):
        r=self.advisor('atl-06-13c4de06fe02',{'dark_pct':70})
        self.assertEqual(r['parameters']['mid_pct']['range']['min'],71)
        self.assertEqual(r['parameters']['light_pct']['range']['min'],72)
        render_method(r['method_id'],r['recommended']['parameters'])
        e=self.advisor('atl-13-f4209da30ba7',{'from':'前景手部'})
        choices={x['value']:x for x in e['parameters']['to']['choices']}
        self.assertEqual(choices['前景手部']['status'],'disabled')
        self.assertTrue(choices['前景手部']['reasons'])
        self.assertNotEqual(e['recommended']['parameters']['to'],'前景手部')

    def test_anonymous_crop_uses_declared_roster_and_enum_choice(self):
        one=fixture('00-portrait-single.json');two=fixture('01-portrait.json');before=deepcopy(one)
        r=self.advisor(ANONYMOUS,{'identity_hint':'蓝灰棉布袖缘','linked_action':'轻压翻开的书页'},scene=one)
        values={x['value']:x for x in r['parameters']['remaining_face']['choices']}
        self.assertEqual(values['只保留另一位主体可辨的表情']['status'],'disabled')
        self.assertEqual(values['所有脸部都不入画']['status'],'ready')
        self.assertEqual(r['recommended']['parameters']['remaining_face'],'所有脸部都不入画')
        self.assertEqual(r['status'],'ready')
        self.assertEqual(one,before)
        r=self.advisor(ANONYMOUS,{'remaining_face':'只保留另一位主体可辨的表情'},scene=one)
        self.assertEqual(r['status'],'disabled');self.assertIsNone(r['recommended'])
        r=self.advisor(ANONYMOUS,{'identity_hint':'雨衣袖口','linked_action':'递出雨伞'},scene=two)
        self.assertEqual(r['recommended']['parameters']['remaining_face'],'只保留另一位主体可辨的表情')
        unknown=self.advisor(ANONYMOUS,{})
        self.assertEqual(unknown['status'],'conditional')

    def test_sparse_identity_no_automatic_bundle_or_selected_appearance(self):
        base=fixture('00-portrait-single.json');before=deepcopy(base)
        r=self.advisor('ds-27-hair-style',{},scene=base,subject='a')
        self.assertEqual(r['recommended']['parameters'],{})
        self.assertTrue(all(x['state']=='unselected' for x in r['parameters'].values()))
        self.assertEqual(base,before)
        spec=method_schema('ds-27-hair-style')
        key=next(iter(spec['params']));value=spec['params'][key]['default']
        r=self.advisor('ds-27-hair-style',{key:value},scene=base,subject='a')
        self.assertEqual(r['recommended']['parameters'],{key:value})

    def test_recommend_cli_file_and_stdin_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'selected.json';path.write_text('{"short":70,"anchor":"杯口中心亮点"}',encoding='utf-8')
            code,r=cli('recommend','-','--method',ZOOM,'--params',path,data=fixture('03-product.json'))
            self.assertEqual(code,0,r);self.assertEqual(r['status'],'ready')
            p=Path(d)/'witness.json';p.write_text(json.dumps(r['recommended']['parameters']))
            code,applied=cli('method','apply','-',ZOOM,'--params',p,data=fixture('03-product.json'))
            self.assertEqual(code,0,applied)
            code,error=cli('method','schema',ZOOM,'--scene','-','--params','-',data={})
            self.assertEqual(code,2,error)

    def test_malformed_inputs_return_diagnostics(self):
        code,r=cli('method','schema',ZOOM,'--params','-',data=['not-object'])
        self.assertEqual(code,2,r)
        code,r=cli('method','schema',ZOOM,'--params','-',data={'unknown':1})
        self.assertEqual(code,2,r)
        code,r=cli('recommend','-','--method',ZOOM,data={'profile':'product'})
        self.assertEqual(code,0,r)
        self.assertEqual(r['status'],'disabled')
        self.assertTrue(r['reasons'])

    def test_locked_primary_disables_unselected_options(self):
        base=fixture('03-product.json');base['fields']['composition']['locked']=True
        before=deepcopy(base)
        locked=self.advisor('atl-04-82cdb3b49e65',{},scene=base)
        self.assertEqual(locked['status'],'disabled',locked)
        self.assertIsNone(locked['recommended'])
        self.assertTrue(any(r['code']=='locked_field' and r['path']=='composition' for r in locked['reasons']))
        self.assertEqual(base,before)

    def test_query_budget_bounded_and_role_choices_not_invented(self):
        base=fixture('01-portrait.json')
        base['fields']={k.replace('subjects.a.','subjects.alpha.').replace('subjects.b.','subjects.beta.'):v for k,v in base['fields'].items()}
        r=self.advisor('atl-16-06aa60028f92',{},scene=base)
        self.assertEqual(r['status'],'conditional',r)
        self.assertTrue(any(x['code']=='ACTOR_ROLE_CONFIRMATION_REQUIRED' for x in r['reasons']))
        self.assertTrue(set(r['parameters']['actor_a']['available']) <= {'alpha','beta'})
        self.assertLessEqual(r['search']['nodes'],r['search']['max_nodes'])
        self.assertLessEqual(r['search']['complete_attempts'],r['search']['max_complete_attempts'])
        ready=self.advisor('atl-16-06aa60028f92',{'actor_a':'alpha','actor_b':'beta'},scene=base)
        self.assertEqual(ready['status'],'ready',ready)
        self.assertEqual(ready['recommended']['parameters']['actor_a'],'alpha')

    def test_scene_independent_subject_and_role_conflicts(self):
        global_subject=self.advisor(ZOOM,{},subject='a')
        self.assertEqual(global_subject['status'],'disabled')
        self.assertIn('method_subject_unused',{r['code'] for r in global_subject['reasons']})
        malformed=self.advisor('ds-27-hair-style',{},subject='Not Valid')
        self.assertEqual(malformed['status'],'disabled')
        self.assertIn('method_subject_invalid',{r['code'] for r in malformed['reasons']})
        duplicate=self.advisor('atl-16-06aa60028f92',{'actor_a':'a','actor_b':'a'})
        self.assertEqual(duplicate['status'],'disabled')
        self.assertIn('method_duplicate_actor',{r['code'] for r in duplicate['reasons']})
        self.assertIsNone(duplicate['recommended'])
        distinct=self.advisor('atl-16-06aa60028f92',{'actor_a':'a','actor_b':'b'})
        self.assertEqual(distinct['status'],'conditional')
        self.assertEqual(distinct['recommended']['parameters']['actor_a'],'a')
        self.assertEqual(distinct['recommended']['parameters']['actor_b'],'b')


    def test_declared_subject_binding_uses_human_hint_not_machine_ref(self):
        # 回归护栏：cast 标签缺失时绑定值用外观描述摘要，机器 ref（subject:x）不进提示词。
        from ds.adaptive_bindings import _subject_hint
        fields={'subjects.a.appearance':{'value':'一个女生，20岁','status':'specified'}}
        self.assertEqual(_subject_hint(fields,'a'),'一个女生')
        self.assertIsNone(_subject_hint({},'a'))
