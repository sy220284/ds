"""Actual prompt effect, not camera brand, determines rendering equivalence."""
from copy import deepcopy
import unittest
from ds.compiler import compile_scene
from ds.methods import render_method
from ds.adaptive_parameters import recommend_parameters
from ds.domain_errors import OperationError
from test_camera_look import (example,apply,BASE,CANON_NEUTRAL,NIKON_FLAT,PENTAX_MUTED,
                              PENTAX_BRIGHT,CANON_PORTRAIT,NIKON_PORTRAIT)

GLOBAL=(BASE,CANON_NEUTRAL,NIKON_FLAT,PENTAX_MUTED,PENTAX_BRIGHT)
GLOBAL_AXES=('contrast','midtone','saturation','highlight','shadow','sharpness')

class CameraLookEquivalence(unittest.TestCase):
    def test_same_global_parameter_vector_produces_exact_same_compiled_prompt_and_is_noop(self):
        source=example()
        params=render_method(CANON_NEUTRAL)['parameters']
        applied=apply(source,CANON_NEUTRAL,params)
        prompt=compile_scene(applied,delivery=True)['prompt']
        for identity in GLOBAL:
            with self.subTest(identity=identity):
                fresh=apply(source,identity,params)
                self.assertEqual(compile_scene(fresh,delivery=True)['prompt'],prompt)
                self.assertEqual(apply(applied,identity,params),applied)

    def test_same_local_vector_requires_same_actor_region_and_keeps_original_receipt(self):
        source=example()
        p=render_method(CANON_PORTRAIT,{'actor_a':'a','skin_region':'face'})['parameters']
        first=apply(source,CANON_PORTRAIT,p)
        second=apply(source,NIKON_PORTRAIT,p)
        self.assertEqual(compile_scene(first,delivery=True)['prompt'],compile_scene(second,delivery=True)['prompt'])
        self.assertEqual(apply(first,NIKON_PORTRAIT,p),first)
        with self.assertRaises(OperationError):
            apply(first,NIKON_PORTRAIT,{**p,'skin_detail':2})
        with self.assertRaises(OperationError):
            apply(first,BASE,{k:p[k] for k in GLOBAL_AXES})
        first["fields"]["grading"]["locked"]=True
        before=deepcopy(first)
        with self.assertRaises(OperationError):apply(first,NIKON_PORTRAIT,p)
        self.assertEqual(first,before)

    def test_zero_saturation_grayscale_admission_depends_on_vector_not_brand(self):
        s=example();s['fields']['palette']={'status':'specified','value':{'scope':'whole_frame','color_mode':'grayscale'}}
        p={k:0 for k in GLOBAL_AXES}
        prompt=compile_scene(apply(s,BASE,p),delivery=True)['prompt']
        for identity in GLOBAL:
            with self.subTest(identity=identity):
                self.assertEqual(compile_scene(apply(s,identity,p),delivery=True)['prompt'],prompt)
                self.assertEqual(recommend_parameters(identity,p,scene=s)['status'],'ready')
                with self.assertRaises(OperationError):apply(s,identity,{**p,'saturation':1})
        # No silent substitution of a reference profile's non-zero default.
        self.assertNotEqual(recommend_parameters(PENTAX_BRIGHT,{},scene=s)['status'],'ready')

    def test_recommendation_groups_only_witnessed_same_effect_and_reports_reference_ids(self):
        from ds.method_family_view import collapse_equal_camera_looks,family_details
        from ds.methods import load_methods
        records=load_methods()
        p=render_method(CANON_NEUTRAL)['parameters']
        rows=[{'id':CANON_NEUTRAL,'status':'ready','recommended':{'parameters':p}},
              {'id':NIKON_FLAT,'status':'ready','recommended':{'parameters':p}},
              {'id':PENTAX_BRIGHT,'status':'ready','recommended':{'parameters':{**p,'saturation':1}}},
              {'id':PENTAX_MUTED,'status':'conditional','recommended':None}]
        active,count=collapse_equal_camera_looks(rows,records)
        self.assertEqual(count,1)
        self.assertEqual([row['id'] for row in active],[CANON_NEUTRAL,PENTAX_BRIGHT,PENTAX_MUTED])
        self.assertEqual(active[0]['same_effect_reference_ids'],[NIKON_FLAT])
        self.assertEqual(active[0]['camera_look_selected_effect']['actual_image'],'not_inspected')
        metadata=family_details(records[CANON_PORTRAIT])['camera_look_preset']
        self.assertTrue(metadata['local_skin_reference']['requires_explicit_actor_region'])

    def test_atomic_batch_same_vector_is_one_grade_not_an_overlap(self):
        from ds.method_application import compose_methods
        p=render_method(CANON_NEUTRAL)['parameters']
        source=example();first=apply(source,CANON_NEUTRAL,p)
        merged=compose_methods(source,{'selections':[{'id':CANON_NEUTRAL,'params':p},
                                                    {'id':NIKON_FLAT,'params':p}]},render_method)
        self.assertEqual(merged,first)
        with self.assertRaises(OperationError):
            compose_methods(source,{'selections':[{'id':CANON_NEUTRAL,'params':p},
                                                 {'id':NIKON_FLAT,'params':{**p,'contrast':2}}]},render_method)

    def test_distinct_default_effect_vectors_are_not_falsely_claimed_equivalent(self):
        vectors={i:tuple(render_method(i)['parameters'][k] for k in GLOBAL_AXES) for i in GLOBAL}
        self.assertEqual(len(set(vectors.values())),len(GLOBAL))
        source=example();first=apply(source,CANON_NEUTRAL)
        with self.assertRaises(OperationError):apply(first,PENTAX_MUTED)
