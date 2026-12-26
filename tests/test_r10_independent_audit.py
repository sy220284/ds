"""Independent R10 audit: bounded implication and confirmed literal conflicts."""
from copy import deepcopy
import unittest
from ds.intent_planner import plan_intent, apply_plan
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.flow_contract import confirm_intent
from ds.core.domain_errors import OperationError


def planned(text):
    return plan_intent({'text':'女生在海边，'+text}, _include_choices=False)


class IndependentAudit(unittest.TestCase):
    def test_known_synonyms_and_hierarchy_block_exact_exclusions(self):
        for text in ('夜晚，不要夜间','夜间，不要夜晚','深夜，不要夜间',
                     '发型：低马尾，不要马尾','发型：高马尾，不要马尾',
                     '发型：头发扎成低马尾，不要马尾'):
            with self.subTest(text=text):
                self.assertTrue(planned(text)['conflicts'])

    def test_directional_exclusion_does_not_exclude_other_subtypes(self):
        for text in ('夜晚，不要深夜','黄昏，不要夜间',
                     '发型：低马尾，不要高马尾','发型：马尾，不要低马尾',
                     '短发，不要长发','夜晚，是否不要夜间？',
                     '海报写着“夜晚”，不要夜间'):
            with self.subTest(text=text):
                self.assertFalse(planned(text)['conflicts'])

    def test_unresolved_literal_eyes_and_back_conflict_before_confirmation(self):
        for text in ('背对镜头，脸完全不可见，直视镜头','闭目，直视镜头',
                     '闭眼，直视镜头'):
            with self.subTest(text=text):
                self.assertTrue(planned(text)['conflicts'])

    def test_mirror_or_facing_camera_does_not_mean_direct_gaze(self):
        for text in ('身体背对镜头，回头看镜头','朝镜头方向闭眼',
                     '闭目，不要直视镜头','闭目，是否直视镜头？'):
            with self.subTest(text=text):
                self.assertFalse(planned(text)['conflicts'])

    def test_historical_accepted_residual_cannot_waive_exact_facts(self):
        pending=create_portraits('女生在海边，嘴角凝住',count=1)['options'][0]['scene']
        for tail in ('闭目，直视镜头','背对镜头，脸完全不可见，直视镜头',
                     '夜晚，不要夜间','发型：低马尾，不要马尾',
                     '服装材质：针织；不穿针织'):
            with self.subTest(tail=tail):
                s=deepcopy(pending); s['goal']='女生在海边，'+tail
                s['provenance']['intent_review']['goal']=s['goal']
                with self.assertRaises(OperationError): confirm_intent(s)
                s['provenance']['intent_review']['state']='accepted'
                self.assertFalse(compile_scene(s,delivery=True)['ok'])

    def test_explicit_garment_material_label_admitted_and_conflicts(self):
        for label in ('服装材质','服装面料'):
            with self.subTest(label=label):
                p=planned(label+'：针织；不穿针织')
                self.assertTrue(p['conflicts'])
                ok=planned(label+'：针织')
                self.assertFalse(ok['conflicts'])
                s=apply_plan(ok,'literal')
                self.assertEqual(s['fields']['subjects.a.garment_material']['value'],'针织')

    def test_non_garment_material_is_not_assumed_to_be_clothing(self):
        p=planned('实物材质：针织；不穿针织')
        self.assertFalse(p['conflicts'])
