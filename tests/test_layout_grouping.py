import copy
import unittest
from ds.global_layout_controls import (global_layout_report,validate_global_layout,
    format_global_layout_controls,global_layout_controls_schema)


def scene(kind='proximity', **params):
    group={'id':'cups','kind':kind,'members':['a','b'],'contrast':['c']}
    group.update({'max_gap':.12,'min_external_gap':.15} if kind=='proximity' else
                 {'dimension':'color','traits':{'a':'深蓝','b':'深蓝','c':'暖橙'}})
    group.update(params)
    return {'fields':{'aspect_ratio':{'status':'specified','value':'3:2'},
        'layout':{'status':'specified','value':{'anchors':[
          {'id':'a','label':'小杯','box':[.1,.2,.1,.1],'keep':False},
          {'id':'b','label':'大杯','box':[.25,.2,.1,.1],'keep':False},
          {'id':'c','label':'花瓶','box':[.75,.2,.1,.1],'keep':False}],
          'controls':{'grouping':[group]}}}}}

class LayoutGroupingTests(unittest.TestCase):
    def test_proximity_uses_aspect_correct_edge_gaps_and_labels(self):
        s=scene();self.assertEqual(validate_global_layout(s),[])
        r=global_layout_report(s)['perceptual_groups'][0]
        self.assertTrue(r['connected']);self.assertEqual(r['evidence'],'authored_boxes_only')
        self.assertAlmostEqual(r['external_min_gap'],.6)
        self.assertIn('小杯',format_global_layout_controls(s));self.assertIn('花瓶',format_global_layout_controls(s))
    def test_disconnect_and_external_conflict(self):
        for p in ({'max_gap':.01},{'min_external_gap':.8}):
            self.assertTrue(validate_global_layout(scene(**p)))
    def test_connected_chain_not_all_pairs(self):
        s=scene(members=['a','b','c'],contrast=[],max_gap=.12,min_external_gap=.15)
        s['fields']['layout']['value']['anchors'][2]['box']=[.4,.2,.1,.1]
        self.assertEqual(validate_global_layout(s),[])
    def test_similarity_requires_explicit_shared_and_distinct_traits(self):
        s=scene('similarity');self.assertEqual(validate_global_layout(s),[])
        r=global_layout_report(s)['perceptual_groups'][0]
        self.assertEqual(r['evidence'],'declared_traits_only')
        self.assertEqual(r['shared_trait'],'深蓝')
        self.assertIn('色彩',format_global_layout_controls(s));self.assertIn('暖橙',format_global_layout_controls(s))
        for traits in ({'a':'深蓝','b':'暖橙','c':'灰'}, {'a':'深蓝','b':'深蓝','c':'深蓝'}, {'a':'深蓝','b':'深蓝'}):
            self.assertTrue(validate_global_layout(scene('similarity',traits=traits)))
    def test_bad_members_and_duplicates_and_unknown_shapes(self):
        for p in ({'members':['a']},{'members':['a','a']},{'members':['a','unknown']},
                  {'contrast':['a']},{'max_gap':float('nan')},{'max_gap':True},{'min_external_gap':0},
                  {'unknown':42},{'max_gap':.15,'min_external_gap':.1}):
            with self.subTest(p=p):self.assertTrue(validate_global_layout(scene(**p)))
        s=scene();s['fields']['layout']['value']['controls']['grouping']*=2;self.assertTrue(validate_global_layout(s))
        for v in ('x',None,{},[None],[]):
            s=scene();s['fields']['layout']['value']['controls']['grouping']=v;self.assertTrue(validate_global_layout(s))
    def test_similarity_bad_keys_and_values(self):
        for p in ({'dimension':'identity'},{'traits':{'a':{},'b':{},'c':'x'}},{'max_gap':.1}):
            self.assertTrue(validate_global_layout(scene('similarity',**p)))
    def test_members_and_contrast_are_protected_against_exclusion(self):
        s=scene();s['fields']['framing']={'status':'specified','value':{'excluded':['anchor:c']}}
        self.assertIn('LAYOUT_CONTROL_VISIBILITY_CONFLICT',{i['code'] for i in validate_global_layout(s)})
        self.assertEqual(global_layout_report(s)['required_anchor_ids'],['a','b','c'])
    def test_no_mutation_and_schema(self):
        s=scene();old=copy.deepcopy(s);validate_global_layout(s);global_layout_report(s);format_global_layout_controls(s)
        self.assertEqual(s,old);self.assertIn('grouping',global_layout_controls_schema())

class GroupingMalformedTests(unittest.TestCase):
    def test_nonhashable_dimension_and_huge_numbers_are_errors(self):
        for dimension in ([],{},None):
            self.assertTrue(validate_global_layout(scene('similarity',dimension=dimension)))
        self.assertTrue(validate_global_layout(scene(max_gap=10**1000)))
    def test_all_structural_values_are_checked_without_crash(self):
        for key in ('id','kind','members','contrast','max_gap','min_external_gap'):
            for value in (None,[],{},True,'x',10**1000):
                if (key=='id' and value=='x') or (key=='contrast' and value==[]):continue
                with self.subTest(key=key,value=repr(value)[:30]):
                    self.assertTrue(validate_global_layout(scene(**{key:value})))

class GroupingCliTests(unittest.TestCase):
    def test_compile_and_layout_map_use_user_entry_points(self):
        import json
        from pathlib import Path
        import subprocess
        import sys
        root=Path(__file__).resolve().parents[1]
        s=json.loads((root/'examples/02-scene.json').read_text())
        s['fields']['layout']=scene('similarity')['fields']['layout']
        for anchor in s['fields']['layout']['value']['anchors']:anchor['role']='物件'
        for args in (['compile','-','--json','--prompt-style','full'],
                     ['compile','-','--json','--prompt-style','compact'],
                     ['compile','-','--json','--prompt-style','legacy'],['layout-map','-','--json']):
            with self.subTest(args=args):
                result=subprocess.run([sys.executable,'-m','ds',*args],input=json.dumps(s),text=True,capture_output=True,cwd=root)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                data=json.loads(result.stdout)
                if args[0]=='compile':
                    self.assertIn('深蓝',data['prompt']);self.assertIn('暖橙',data['prompt']);self.assertNotIn('traits',data['prompt'])
                else:self.assertEqual(data['authored_controls']['perceptual_groups'][0]['evidence'],'declared_traits_only')
        s['fields']['layout']['value']['controls']['grouping'][0]['traits']['b']='亮黄'
        result=subprocess.run([sys.executable,'-m','ds','compile','-','--json'],input=json.dumps(s),text=True,capture_output=True,cwd=root)
        self.assertNotEqual(result.returncode,0);self.assertIsNone(json.loads(result.stdout)['prompt'])
