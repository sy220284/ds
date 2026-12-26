import unittest
from ds.assets import load_asset_catalog
from ds.facial_controls import face_value_problem,face_prompt_parts

class EyelidCanonicalTests(unittest.TestCase):
    def test_no_general_expression_contains_single_component_duplicate(self):
        rows=load_asset_catalog()['assets'];by={r['id']:r for r in rows}
        for retired in ('lids-released-half-open','lids-brief-blink','lids-one-side-more-open','expr-brow-release','expr-inner-brow-check','expr-jaw-tension-release'):
            self.assertFalse(retired in by,retired)
        self.assertEqual(by['eyelid-motion-uneven-open']['value']['asymmetry'],'unspecified')
        self.assertNotIn('expr-one-brow-lift',by)
        self.assertEqual(by['brow-motion-tail-up']['target'],'subjects.{subject}.brow_expression')
    def test_no_direction_guess_preserve_explicit_eye_asymmetry(self):
        for side,phrase in (('left_higher','左上睑'),('right_higher','右上睑'),('unspecified','一侧上睑')):
            value={'state':'open','asymmetry':side}
            self.assertIsNone(face_value_problem('eyelids',value))
            parts,other=face_prompt_parts('eyelids',value)
            self.assertEqual(other,{})
            self.assertIn(phrase,'；'.join(parts))
        self.assertIsNotNone(face_value_problem('eyelids',{'state':'closed','asymmetry':'left_higher'}))
        self.assertIsNotNone(face_value_problem('eyelids',{'state':'open','asymmetry':'unknown'}))

    def test_partial_eye_crop_never_reintroduces_comparison_between_both_eyes(self):
        from ds.assets import apply_asset,AssetError
        from ds.create import create_portraits
        from ds.frame_visibility import project_frame
        s=create_portraits('成年女性在窗边，面部特写',count=1)['options'][0]['scene']
        selected=apply_asset(s,'eyelid-motion-uneven-open',subject='a')
        for scene in (s,selected):
            scene['fields']['framing']['value']={'shot':'面部特写','excluded':['a.left_eye']}
        with self.assertRaises(AssetError):apply_asset(s,'eyelid-motion-uneven-open',subject='a')
        projected,trace=project_frame(selected)
        self.assertEqual(projected['fields']['subjects.a.eyelids']['value'],{'state':'open'})
        self.assertEqual(selected['fields']['subjects.a.eyelids']['value']['asymmetry'],'unspecified')
        self.assertTrue(any(x['path'].endswith('.asymmetry') for x in trace['omitted']))
