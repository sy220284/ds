"""Canonical facts are bounded, source-owned, and replay-safe."""
import unittest
from copy import deepcopy

from ds.intent_planner import plan_intent,apply_plan,PlanError
from tools.quality_semantic_facts import evaluate_plan
from tests.test_quality_semantic_facts import claim,sample,get


class SemanticProjection(unittest.TestCase):
    def facts(self,text):
        return plan_intent(text,_include_choices=False)["semantic_facts"]["facts"]

    def test_ratio_pitch_height_are_independent(self):
        text="女生在车站，画幅：9:16，低机位镜头水平，微笑。"
        facts=self.facts(text)
        result={(r["owner"],r["axis"]):r for r in facts}
        for owner,axis,value,raw in (("frame","aspect_ratio","9:16","9:16"),
            ("frame","camera.height","low","低机位"),("frame","camera.pitch","level","镜头水平"),
            ("a","expression","smile","微笑")):
            fact=result[owner,axis]
            self.assertEqual(fact["canonical"],value)
            self.assertEqual(fact["raw"],raw)
            self.assertEqual(text[slice(*fact["span"])],raw)
            self.assertEqual(fact["modality"],"asserted")
            self.assertEqual(fact["source"],"intent:literal")

    def test_only_actual_owner_and_negative_predicate(self):
        text='女生在车站，海报写着“微笑”，不要微笑。'
        facts=self.facts(text)
        expressions=[r for r in facts if r["axis"]=="expression"]
        self.assertEqual(len(expressions),1)
        self.assertEqual(expressions[0]["raw"],"不要微笑")
        self.assertEqual(expressions[0]["polarity"],"negative")
        self.assertEqual(expressions[0]["owner"],"a")
        self.assertFalse(any(r["axis"]=="hair" for r in facts))

    def test_optional_conditional_not_asserted(self):
        facts=self.facts("女生在车站，如果下雨就微笑，可以微笑。")
        self.assertFalse(any(r["axis"]=="expression" for r in facts))

    def test_evaluator_wrong_owner_value_or_offset_is_not_a_hit(self):
        text="女生在车站，微笑，海报写着“微笑”。"
        p=plan_intent(text,_include_choices=False)
        expected=claim(text,"微笑",owner="a",axis="expression")
        expected["canonical"]="smile"
        case=sample(text,[expected])
        self.assertEqual(get(evaluate_plan(case,p),"semantic_fact")[0]["status"],"pass")
        for key,value in (("owner","b"),("canonical","laugh"),("span",[text.rindex("微笑"),text.rindex("微笑")+2])):
            altered=deepcopy(p)
            target=next(row for row in altered["semantic_facts"]["facts"] if row["axis"]=="expression")
            target[key]=value
            self.assertEqual(get(evaluate_plan(case,altered),"semantic_fact")[0]["status"],"fail")

    def test_additive_projection_does_not_break_existing_apply(self):
        p=plan_intent("女生在车站，9:16，镜头水平")
        baseline=apply_plan(p,"literal")
        old=deepcopy(p);old.pop("semantic_facts")
        self.assertEqual(apply_plan(old,"literal"),baseline)
        tampered=deepcopy(p);tampered["semantic_facts"]["facts"][0]["canonical"]="3:4"
        with self.assertRaises(PlanError):
            apply_plan(tampered,"literal")

    def test_evaluator_cannot_substitute_default_or_wrong_field_value(self):
        text="女生在车站，9:16。"
        p=plan_intent(text,_include_choices=False)
        wanted=claim(text,"9:16",owner="frame",axis="aspect_ratio")
        case=sample(text,[wanted])
        self.assertEqual(get(evaluate_plan(case,p),"semantic_fact")[0]["status"],"pass")
        for key,value in (("value","3:4"),("source","default:atlas-quality-v1")):
            altered=deepcopy(p)
            altered["candidates"][0]["scene"]["fields"]["aspect_ratio"][key]=value
            self.assertEqual(get(evaluate_plan(case,altered),"semantic_fact")[0]["status"],"fail")

    def test_focal_and_pitch_are_not_the_same_axis(self):
        text="女生在车站，等效焦距：50毫米，实际焦距：35毫米，仰拍10度。"
        facts=self.facts(text)
        canonical={r["axis"]:r["canonical"] for r in facts}
        self.assertEqual(canonical["camera.equivalent_focal_mm"],50)
        self.assertEqual(canonical["camera.lens_mm"],35)
        self.assertEqual(canonical["camera.pitch"],{"direction":"up","degrees":10})
        for row in facts:
            self.assertEqual(row["raw"],text[slice(*row["span"])])

    def test_integrated_numeric_witness_uses_shared_typed_lexer(self):
        text = "女生在公园，画幅:９：１６，镜头等效五十毫米，实际焦距：３５毫米。"
        facts=self.facts(text)
        by_axis={r["axis"]:r for r in facts}
        self.assertEqual(by_axis["aspect_ratio"]["canonical"],"9:16")
        self.assertEqual(by_axis["camera.equivalent_focal_mm"]["canonical"],50)
        self.assertEqual(by_axis["camera.lens_mm"]["canonical"],35)
        for fact in facts:
            self.assertEqual(text[slice(*fact["span"])],fact["raw"])

    def test_conflict_emits_no_admitted_fact(self):
        facts=self.facts("女生在车站，画幅：9:16；画幅：4:5。")
        self.assertEqual(facts,[])
