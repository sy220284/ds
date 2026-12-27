"""P3 semantic adapters bind only actual literal subclaims."""
import unittest
from copy import deepcopy

from ds.intent_planner import plan_intent
from tools.quality_semantic_facts import evaluate_plan
from tests.test_quality_semantic_facts import claim,sample,get


def plan(text):
    return plan_intent(text,_include_choices=False)


class SemanticDomainTests(unittest.TestCase):
    def test_scene_location_keeps_noun_and_independent_literal(self):
        text='女生在旧唱片行门口，海报写着“在旧唱片行门口”。'
        facts=plan(text)["semantic_facts"]["facts"]
        locations=[f for f in facts if f["axis"]=="scene"]
        self.assertEqual([(f["raw"],f["canonical"],f["owner"]) for f in locations],
                         [("旧唱片行门口","旧唱片行门口","frame")])
        self.assertEqual(locations[0]["span"],[text.index("旧唱片行门口"),text.index("旧唱片行门口")+len("旧唱片行门口")])
        self.assertEqual(text[slice(*locations[0]["span"])],locations[0]["raw"])

    def test_clothes_are_independent_atoms_not_repeated_whole_field(self):
        text="一位女生穿深绿针织衣和米白长裤站在河堤上。"
        facts=plan(text)["semantic_facts"]["facts"]
        self.assertEqual([(f["raw"],f["canonical"]) for f in facts if f["axis"]=="clothing"],
                         [("深绿针织衣","深绿针织衣"),("米白长裤","米白长裤")])
        self.assertTrue(any(f["axis"]=="pose" and f["canonical"]=="standing" for f in facts))
        for fact in facts:
            self.assertEqual(text[slice(*fact["span"])],fact["raw"])

    def test_hand_predicates_keep_side_and_object_separate(self):
        text="女生在车站，右手握书，左手扶着栏杆。"
        facts=plan(text)["semantic_facts"]["facts"]
        h=[f for f in facts if f["axis"]=="hand_gesture"]
        self.assertEqual([f["canonical"] for f in h],
             [{"hand":"right","object":"书"},{"hand":"left","object":"栏杆","contact":"support"}])
        self.assertEqual([f["raw"] for f in h],["右手握书","左手扶着栏杆"])

    def test_evaluator_cannot_reuse_wrong_garment_or_holding_field(self):
        text="女生在车站，穿白衬衫，右手握住纸杯。"
        p=plan(text)
        expected=claim(text,"白衬衫",owner="a",axis="clothing")
        case=sample(text,[expected])
        self.assertEqual(get(evaluate_plan(case,p),"semantic_fact")[0]["status"],"pass")
        changed=deepcopy(p)
        changed["candidates"][0]["scene"]["fields"]["subjects.a.clothing"]["value"]="蓝色衬衫"
        self.assertEqual(get(evaluate_plan(case,changed),"semantic_fact")[0]["status"],"fail")
        claimed=claim(text,"右手握住纸杯",owner="a",axis="hand_gesture")
        claimed["canonical"]={"hand":"right","object":"纸杯","contact":"hold"}
        case=sample(text,[claimed])
        self.assertEqual(get(evaluate_plan(case,p),"semantic_fact")[0]["status"],"pass")
        wrong=deepcopy(p)
        wrong["candidates"][0]["scene"]["fields"]["subjects.a.hand_gesture"]["value"]="左手握住纸杯"
        self.assertEqual(get(evaluate_plan(case,wrong),"semantic_fact")[0]["status"],"fail")

    def test_quoted_uncertain_or_embedded_action_not_new_domain_fact(self):
        for text in ('女生在车站，海报写着“右手握书”。',
                     '女生在车站，如果下雨就右手握书。',
                     '女生在车站，右手握书然后看向窗外。'):
            facts=plan(text)["semantic_facts"]["facts"]
            self.assertFalse(any(f["axis"]=="hand_gesture" for f in facts),text)

    def test_loose_scene_label_does_not_certify_negated_location(self):
        text="女生；场景：不在车站；全身。"
        facts=plan(text)["semantic_facts"]["facts"]
        self.assertFalse(any(f["axis"]=="scene" for f in facts))

    def test_cup_is_not_conflated_with_beverage(self):
        text="女生在车站，右手握住咖啡杯。"
        facts=plan(text)["semantic_facts"]["facts"]
        self.assertEqual([f["canonical"] for f in facts if f["axis"]=="hand_gesture"],
                         [{"hand":"right","object":"咖啡杯","contact":"hold"}])

    def test_existing_relative_eye_camera_contract_is_not_lost(self):
        text="女生在车站，机位比眼睛略高，镜头水平。"
        facts=plan(text)["semantic_facts"]["facts"]
        height=[r for r in facts if r["axis"]=="camera.height"]
        self.assertEqual([r["canonical"] for r in height],
                         [{"relative_to":"eyes","relation":"slightly_above"}])
        self.assertEqual(height[0]["raw"],"机位比眼睛略高")
