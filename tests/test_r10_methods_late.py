"""R10: actual method selection, merged families, scope and inactive knobs."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.methods import load_methods, method_schema, render_method, MethodError
from ds.method_application import apply_method
from ds.core.domain_errors import OperationError
from ds.adaptive_parameters import recommend_parameters

ROOT=Path(__file__).resolve().parents[1]


def portrait():
    return json.loads((ROOT/'examples/00-portrait-single.json').read_text())


class LateMethodConsolidationTests(unittest.TestCase):
    def test_root_rectangles_are_one_recipe_with_exact_root_order(self):
        method=method_schema('ratio-root-rectangle')
        self.assertEqual(method['params']['root_order']['choices'],['3','4','5'])
        self.assertNotIn('等分',render_method('ratio-root-rectangle')['instruction'])
        self.assertNotIn('切分时',render_method('ratio-root-rectangle')['instruction'])
        for n in ('3','4','5'):
            result=render_method('ratio-root-rectangle',{'root_order':n,'division':'沿长边分成同类子矩形'})
            self.assertIn('√'+n,result['instruction'])
            self.assertIn('等分 '+n+' 份',result['instruction'])
        self.assertFalse(set(load_methods()) & {'ratio-root-three','ratio-root-four','ratio-root-five'})
        with self.assertRaises(MethodError):
            render_method('ratio-root-rectangle',{'root_order':'6'})

    def test_off_switch_has_one_choice_and_rejects_ineffective_overrides(self):
        identity='atl-24-c3831e358467'
        self.assertNotIn('none',method_schema(identity)['params']['pattern']['choices'])
        neutral=render_method(identity)
        self.assertNotIn('鼻梁',neutral['instruction'])
        with self.assertRaises(MethodError):
            render_method(identity,{'pattern':'无','placement':'不生效位置'})
        expected=render_method(identity,{'pattern':'鼻翼一带的自然毛孔','placement':'额头'})
        self.assertIn('额头',expected['instruction'])
        self.assertEqual(render_method(identity,neutral['parameters'])['instruction'],neutral['instruction'])

    def test_single_brow_methods_write_local_axis_not_composite_expression(self):
        for identity in ('atl-22-8d7868c625d3','atl-22-b020be24a019','atl-22-93940007fb5e'):
            with self.subTest(identity=identity):
                self.assertEqual(method_schema(identity)['target'],'subjects.{subject}.brow_expression')
                scene=portrait(); original=deepcopy(scene)
                out=apply_method(scene,render_method(identity),subject='a',append=False)
                self.assertEqual(scene,original)
                self.assertEqual(out['fields']['subjects.a.expression'],scene['fields']['subjects.a.expression'])
                self.assertTrue(out['fields']['subjects.a.brow_expression']['value'])

    def test_body_method_cannot_require_hidden_feet(self):
        scene=portrait()
        scene['fields']['framing']['value']={'description':'头像','excluded':['a.feet']}
        original=deepcopy(scene)
        identity='atl-21-fd835ac9e3ac'
        with self.assertRaises(OperationError) as error:
            apply_method(scene,render_method(identity),subject='a',append=False)
        self.assertEqual(error.exception.data['error']['code'],'method_required_part_hidden')
        self.assertEqual(scene,original)
        r=recommend_parameters(identity,{},scene=scene,subject='a')
        self.assertNotEqual(r['status'],'ready')

    def test_brow_selection_still_works_with_feet_excluded(self):
        scene=portrait()
        scene['fields']['framing']['value']={'description':'面部','excluded':['a.feet']}
        out=apply_method(scene,render_method('atl-22-8d7868c625d3'),subject='a',append=False)
        self.assertIn('subjects.a.brow_expression',out['fields'])

    def test_method_typed_values_obey_existing_author_exclusion_gate(self):
        # Real typed method selections must not bypass the existing asset gate.
        from ds.compiler import compile_scene
        from ds.semantic_vocabulary import vocabulary_conflicts
        cases=[
            ("不要圆脸","ds-28-face-shape",{"outline":"整体短圆，面颊饱满，额侧与颏侧以弧线相接"}),
            ("不要蓝眼睛","ds-27-iris-color",{"base_color":"灰蓝"}),
            ("不要酒窝","ds-28-natural-asymmetry",{"dimple":"左颊有固有浅酒窝，仅随表情显现"}),
            ("不要腿短","ds-28-body-proportion",{"leg_body":"腿部相对较短、躯干相对长"}),
            ("不要短发","ds-27-hair-style",{"length":"耳下"}),
        ]
        for goal,identity,params in cases:
            with self.subTest(goal=goal):
                scene=portrait()
                scene['fields']['negative']={'status':'specified','value':goal}
                result=render_method(identity,params)
                path=result['target'].replace('{subject}','a')
                # Verify not merely source IDs, but actual persisted typed values
                # on the strict compile path as well as selection.
                direct=deepcopy(scene)
                direct['fields'][path]={'status':'specified','value':result['field_values']}
                self.assertFalse(compile_scene(direct,delivery=True)['ok'])
                self.assertTrue(vocabulary_conflicts(direct['fields'],goal,['subjects.a.']))
                with self.assertRaises(OperationError):
                    apply_method(scene,result,subject='a',append=False)

    def test_frozen_appearance_witnesses_still_exist_in_real_registry(self):
        from ds.method_appearance_vocabulary import _registry
        from ds.semantic_vocabulary import _TERMS
        actual={(m['target'].split('.')[-1],p['label'],v)
                for m in load_methods().values() for p in m['params'].values()
                for v in p.get('choices',[])}
        self.assertLessEqual(set(_registry()),actual)
        for facts in _registry().values():
            self.assertTrue(all(k in _TERMS[a] for a,k in facts))

    def test_family_view_retains_exact_effects_and_diversifies_broad_choice(self):
        from ds.method_family_view import diverse_family_order
        from test_method_cli import run
        for key,count in (('camera_look',7),('visual_skeleton',21),('ratio_skeleton',6)):
            status,rows=run('method','list','--family',key,'--json')
            self.assertEqual(status,0,rows)
            self.assertEqual(len(rows),count)
            self.assertTrue(all(row['family']['id']==key for row in rows))
            self.assertEqual(len({row['id'] for row in rows}),count)
        ids=['pattern-wave','pattern-zigzag','ratio-root-rectangle','pattern-v']
        rows=[{'id':mid,'status':'ready'} for mid in ids]
        self.assertEqual([r['id'] for r in diverse_family_order(rows,load_methods(),preserve_status=True)],
                         [ids[0],ids[2],ids[1],ids[3]])
        self.assertEqual(method_schema(ids[0])['family']['id'],'visual_skeleton')

    def test_real_frozen_late_vocab_evidence_and_joint_feasibility(self):
        from ds.method_vocab_review_late import reviewed_method_vocabulary_rows,review_data
        d=review_data();rows=reviewed_method_vocabulary_rows()
        self.assertEqual(len(rows),sum(d['counts'][k] for k in ('methods','parameters','enum_choices')))
        # Integration may independently update a method; a frozen record
        # must then become changed_needs_review rather than silently pass.
        self.assertFalse(d['unwitnessed'])
        self.assertTrue(all(x['audit_state']=='reviewed' for x in rows.values()))
        m=load_methods()
        m['ratio-root-rectangle']['template']+='test change'
        stale=reviewed_method_vocabulary_rows(m)
        self.assertEqual(stale[('method','ratio-root-rectangle')]['audit_state'],'changed_needs_review')

    def test_known_parameter_relations_do_not_admit_impossible_media_or_roles(self):
        with self.assertRaises(MethodError):
            render_method('atl-24-6d090877b7a4',{'medium':'稀疏小雨','direction':'向上缓慢扩散'})
        with self.assertRaises(MethodError):
            render_method('atl-24-6d090877b7a4',{'medium':'近地湿雾','direction':'几乎垂直下落'})
        self.assertIn('向上缓慢扩散',render_method('atl-24-6d090877b7a4',{'medium':'放晴后逆光中少量水汽','direction':'向上缓慢扩散'})['instruction'])
        with self.assertRaises(MethodError):
            render_method('ratio-root-rectangle',{'primary':'同一元素','secondary':'同一元素'})
        self.assertEqual(len(method_schema('ratio-fifths')['params']['slot']['choices']),4)
