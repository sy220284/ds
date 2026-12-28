"""The semantic benchmark must not count legacy substrings as proven facts."""
from copy import deepcopy
from pathlib import Path
import unittest

from tools.quality_semantic_facts import (
    FROZEN_SHA256, load_corpus, validate_corpus, select_cases,
    evaluate_plan, evaluate_create, evaluate_case, summarize,
    projection_check, receipt_errors, exact_path_coverage,
)

ROOT = Path(__file__).resolve().parents[1]


def claim(text, raw, *, start=None, owner="a", axis="expression",
          projection=None, modality="asserted", polarity="affirmed"):
    start = text.index(raw) if start is None else start
    row = {"owner": owner, "axis": axis, "raw": raw,
           "span": [start, start+len(raw)], "canonical": raw,
           "modality": modality, "polarity": polarity}
    if projection is not None:
        row["projection"] = projection
    return row


def sample(brief, facts=(), *, admission="ready", forbidden=(), retained=(),
           subjects=1, route="create", profile="portrait", defaults=None):
    return {"id":"X","group":"test","split":"development","brief":brief,
            "expected":{"profile":profile,"subject_count":subjects,"route":route,
                        "semantic_admission":admission,"facts":list(facts),
                        "forbidden_facts":list(forbidden),"retained":list(retained),
                        "downstream_defaults":defaults or {}}}


def field(value, source="intent:literal", status="specified"):
    return {"value":value,"source":source,"status":status}


def span(text, start, end, paths=(), state="structured"):
    return {"span":[start,end],"text":text[start:end],"state":state,
            "paths":list(paths),"retained_in_goal":True}


def plan(text, fields=None, spans=None, *, conflicts=(), questions=(),
         profile="portrait", subjects=1, candidate=True, goal=None):
    return {"request":{"text":text},"constraints":{"profile":profile,"subject_count":subjects},
            "conflicts":list(conflicts),"questions":list(questions),
            "candidates":[{"id":"literal","scene":{"goal":text if goal is None else goal,"fields":fields or {}}}] if candidate else [],
            "fact_receipt":{"text":text,"spans":spans or [],"discarded":[]}}


def get(result, metric):
    return [x for x in result["checks"] if x["metric"]==metric]


class SemanticFactQualityTests(unittest.TestCase):
    def test_frozen_fixture_and_split_are_exact(self):
        corpus, sha = load_corpus(ROOT/"evaluation/semantic-briefs/r21b-corpus.json")
        self.assertEqual(sha,FROZEN_SHA256)
        self.assertEqual(len(corpus["cases"]),168)
        self.assertEqual(len(select_cases(corpus)),126)
        holdout=next(c["id"] for c in corpus["cases"] if c["split"]=="holdout")
        with self.assertRaises(ValueError):
            select_cases(corpus,case_ids=[holdout])
        # Selection only; never run any holdout parsing in this unit test.
        self.assertEqual(len(select_cases(corpus,split="holdout",case_ids=[holdout])),1)
        self.assertEqual(len(select_cases(corpus,limit=2)),2)
        broken=deepcopy(corpus)
        broken["cases"][0]["expected"]["facts"][0]["span"]=[0,1]
        with self.assertRaises(ValueError):
            validate_corpus(broken)

    def test_equal_words_at_different_source_offsets_are_not_interchangeable(self):
        text="微笑，海报“微笑”"
        original=claim(text,"微笑",projection={"path":"subjects.a.expression","op":"contains","value":"微笑"})
        quoted=claim(text,"微笑",start=text.rindex("微笑"),owner="image:poster",axis="text",modality="quoted")
        case=sample(text,[original,quoted])
        misplaced=span(text,*quoted["span"],["subjects.a.expression"])
        p=plan(text,{"subjects.a.expression":field("微笑")},[
            span(text,0,2,[],state="retained_prose"),misplaced])
        result=evaluate_plan(case,p)
        self.assertEqual(get(result,"legacy_projection")[0]["status"],"pass")
        self.assertEqual(get(result,"receipt_path_span")[0]["status"],"fail")
        self.assertEqual(get(result,"legacy_evidence_pair")[0]["status"],"fail")
        self.assertEqual([x["status"] for x in get(result,"semantic_fact")],["not_measured","not_measured"])
        self.assertFalse(result["semantic_truth_verified"])

    def test_receipt_exact_coverage_checks_all_chars_and_detects_bad_offsets(self):
        text="站在旧书店"
        row=claim(text,"旧书店",owner="frame",axis="scene",
                  projection={"path":"scene","op":"contains","value":"旧书店"})
        receipt=plan(text,{"scene":field("旧书店")},[
            span(text,2,4,["scene"]),span(text,4,5,["scene"])])["fact_receipt"]
        self.assertEqual(receipt_errors(text,receipt),[])
        self.assertTrue(exact_path_coverage(receipt["spans"],row["span"],"scene"))
        receipt["spans"][1]["text"]="错"
        self.assertTrue(receipt_errors(text,receipt))
        p=plan(text,{"scene":field("旧书店")},receipt["spans"])
        result=evaluate_plan(sample(text,[row]),p)
        self.assertEqual(get(result,"receipt_integrity")[0]["status"],"fail")
        self.assertEqual(get(result,"receipt_path_span")[0]["status"],"fail")

    def test_source_only_receipt_is_not_a_candidate_or_delivery_proof(self):
        text = "女生在书馆，互斥画幅"
        row = {**span(text, 0, len(text), state="retained_request"), "retained_in_goal": False}
        blocked = plan(text, spans=[row], conflicts=[{"code":"request_conflict"}], candidate=False)
        result = evaluate_plan(sample(text, admission="blocked"), blocked)
        self.assertEqual(get(result,"receipt_integrity")[0]["status"],"pass")
        self.assertEqual(get(result,"receipt_no_discarded")[0]["status"],"pass")
        forged = plan(text, spans=[row], candidate=True)
        self.assertEqual(get(evaluate_plan(sample(text), forged),"receipt_integrity")[0]["status"],"fail")
        bad = deepcopy(blocked); bad["fact_receipt"]["spans"][0]["retained_in_goal"] = True
        self.assertEqual(get(evaluate_plan(sample(text, admission="blocked"), bad),"receipt_integrity")[0]["status"],"fail")

    def test_relational_and_conditional_facts_not_measured_without_ir(self):
        text="如果下雨就撑伞"
        conditional=claim(text,"撑伞",axis="action",modality="conditional")
        relation=claim(text,"如果下雨",owner="frame",axis="weather",modality="conditional")
        case=sample(text,[conditional,relation],admission="confirmation")
        result=evaluate_plan(case,plan(text,{"subjects.a.action":field("撑伞")}))
        self.assertEqual(get(result,"semantic_admission")[0]["status"],"fail")
        self.assertEqual([x["status"] for x in get(result,"semantic_fact")],["not_measured","not_measured"])
        self.assertEqual([x["status"] for x in get(result,"legacy_projection")],["not_measured","not_measured"])

    def test_forbidden_absence_is_field_only_and_no_candidate_is_unknown(self):
        text="她读书，海报写着“雨伞”"
        forbidden={"owner":"a","axis":"hand_gesture","raw":"雨伞","polarity":"affirmed",
                   "modality":"asserted","projection":{"path":"subjects.a.hand_gesture","op":"not_contains","value":"雨伞"}}
        case=sample(text,forbidden=[forbidden])
        result=evaluate_plan(case,plan(text,{"subjects.a.action":field("读书")}))
        self.assertEqual(get(result,"legacy_forbidden_projection")[0]["status"],"pass")
        self.assertEqual(get(result,"semantic_forbidden_fact")[0]["status"],"not_measured")
        unavailable=evaluate_plan(case,plan(text,candidate=False))
        self.assertEqual(get(unavailable,"legacy_forbidden_projection")[0]["status"],"not_measured")

    def test_augmented_default_and_wrong_owner_do_not_prove_author_fact(self):
        p={"path":"subjects.a.clothing","op":"contains","value":"白裙"}
        self.assertEqual(projection_check(None,p)["status"],"not_measured")
        self.assertEqual(projection_check({"subjects.b.clothing":field("白裙")},p)["status"],"fail")
        self.assertEqual(projection_check({"subjects.a.clothing":field("白裙","default:person")},p)["status"],"fail")
        self.assertEqual(projection_check({"subjects.a.clothing":field("白裙")},p)["status"],"pass")

    def test_typed_projection_equivalence(self):
        ratio={"path":"aspect_ratio","op":"ratio_equivalent","value":"2:3"}
        self.assertEqual(projection_check({"aspect_ratio":field("4:6")},ratio)["status"],"pass")
        self.assertEqual(projection_check({"aspect_ratio":field("3:2")},ratio)["status"],"fail")
        lens={"path":"camera.lens_mm","op":"numeric_equals","value":35}
        self.assertEqual(projection_check({"camera.lens_mm":field(35.0)},lens)["status"],"pass")
        self.assertEqual(projection_check({"camera.lens_mm":field(True)},lens)["status"],"fail")

    def test_plan_admission_is_not_create_or_candidate_geometry(self):
        text="她坐着"
        blocked=evaluate_plan(sample(text,admission="blocked"),plan(text,conflicts=[{"code":"request_conflict"}],candidate=False))
        self.assertEqual(blocked["observed_plan_admission"],"blocked")
        unresolved=evaluate_plan(sample(text,admission="confirmation",subjects=None,route="plan"),
             plan(text,subjects=0,questions=[{"path":"subjects","blocking":True,"inferred_count":None}]))
        self.assertIsNone(unresolved["resolved_subject_count"])
        self.assertEqual(unresolved["observed_plan_admission"],"confirmation")
        self.assertEqual(get(unresolved,"subject_count")[0]["status"],"pass")
        two=evaluate_plan(sample(text,admission="plan_only",subjects=2,route="plan"),plan(text,subjects=2))
        self.assertEqual(two["observed_plan_admission"],"plan_only")
        self.assertEqual(get(two,"semantic_admission")[0]["status"],"pass")

    def test_default_geometry_only_after_ready_create_not_an_image_claim(self):
        text="她站在街口"
        case=sample(text,defaults={"aspect_ratio":"9:16","framing_body":"full"})
        fields={"aspect_ratio":field("9:16","create:geometry"),"framing":field("全身，从头到脚完整入画","create:geometry"),
                "layout":field({"anchors":[{"subject":"a","keep":True}]})}
        candidate={"delivery_status":"needs_confirmation","options":[{"scene":{"fields":fields}}],"backend_called":False}
        result=evaluate_create(case,candidate)
        self.assertEqual([x["status"] for x in get(result,"default_geometry")],["not_measured","not_measured"])
        ready=deepcopy(candidate);ready["delivery_status"]="ready"
        result=evaluate_create(case,ready)
        self.assertEqual([x["status"] for x in get(result,"default_geometry")],["pass","pass"])
        self.assertEqual(get(result,"figure_kept")[0]["status"],"pass")
        self.assertEqual(result["image_scope"],"not_inspected")
        ready["options"][0]["scene"]["fields"]["layout"]["value"]["anchors"][0]["keep"]=False
        self.assertEqual(get(evaluate_create(case,ready),"figure_kept")[0]["status"],"fail")

    def test_explicit_frame_is_checked_instead_of_default(self):
        text="取半身，4:5"
        case=sample(text,[claim(text,"取半身",owner="frame",axis="framing"),
                          claim(text,"4:5",owner="frame",axis="aspect_ratio",
                                projection={"path":"aspect_ratio","op":"ratio_equivalent","value":"4:5"})])
        case["expected"]["facts"][0]["canonical"]="half"
        case["expected"]["facts"][1]["canonical"]="4:5"
        fields={"aspect_ratio":field("4:5"),"framing":field("半身")}
        result=evaluate_create(case,{"delivery_status":"ready","options":[{"scene":{"fields":fields}}],"backend_called":False})
        self.assertFalse(get(result,"default_geometry"))
        self.assertEqual([x["status"] for x in get(result,"explicit_delivery_geometry")],["pass","pass"])

    def test_evaluate_case_separates_workflow_error_from_plan_and_counts_unknown(self):
        text="她坐着"; case=sample(text,defaults={"framing_body":"full"},
                                  facts=[claim(text,"坐着",axis="body_support")])
        def plan_fn(*args,**kwargs):return plan(text)
        def create_fn(*args,**kwargs):
            from ds.workflow import WorkflowError
            raise WorkflowError("shot_unavailable","geometry","layout")
        result=evaluate_case(case,plan_fn=plan_fn,create_fn=create_fn)
        self.assertEqual(result["observed_plan_admission"],"ready")
        self.assertEqual(result["create_status"],"blocked")
        self.assertEqual(result["create_code"],"shot_unavailable")
        totals=summarize([result])
        self.assertEqual(totals["metrics"]["semantic_fact"],{"pass":0,"fail":0,"not_measured":1})
        self.assertEqual(totals["groups"]["test"]["cases"],1)
        self.assertEqual(totals["images_generated"],0)

    def test_three_quarter_and_head_shoulders_use_canonical_body_axes(self):
        for label, desired in (("七分身","three_quarter"),("头肩近景","head_shoulders")):
            with self.subTest(label=label):
                text=label
                case=sample(text,[claim(text,label,owner="frame",axis="framing")])
                case["expected"]["facts"][0]["canonical"]=desired
                result=evaluate_create(case,{"delivery_status":"ready","options":[{
                    "scene":{"fields":{"framing":field(label)}}}],"backend_called":False})
                self.assertEqual(get(result,"explicit_delivery_geometry")[0]["status"],"pass")

    def test_invalid_ready_is_not_geometry_success(self):
        case=sample("她在街口",defaults={"framing_body":"full"})
        result=evaluate_create(case,{"delivery_status":"ready","options":[],"backend_called":False})
        self.assertEqual(get(result,"create_result_integrity")[0]["status"],"fail")
        self.assertEqual(get(result,"default_geometry")[0]["status"],"not_measured")

    def test_plan_exception_retains_unknown_denominators(self):
        text="微笑"; fact=claim(text,text,projection={"path":"subjects.a.expression","op":"contains","value":text})
        case=sample(text,[fact],forbidden=[{"owner":"a","axis":"gaze","raw":"镜头","polarity":"affirmed",
            "modality":"asserted","projection":{"path":"subjects.a.gaze","op":"not_contains","value":"镜头"}}])
        def fail(*args,**kwargs):raise RuntimeError("synthetic failure")
        result=evaluate_case(case,plan_fn=fail,create_fn=fail)
        for metric in ("legacy_projection","receipt_path_span","legacy_evidence_pair","semantic_fact",
                       "legacy_forbidden_projection","semantic_forbidden_fact","semantic_admission"):
            self.assertEqual(get(result,metric)[0]["status"],"not_measured",metric)
        self.assertEqual(get(result,"plan_execution")[0]["status"],"fail")

    def test_plan_domain_error_on_create_is_a_block_not_runtime_crash(self):
        from ds.intent_planner import PlanError
        text="她坐着"; case=sample(text,admission="blocked")
        def create_fail(*args,**kwargs):raise PlanError("plan_conflict","conflicting request")
        result=evaluate_case(case,plan_fn=lambda *a,**kw:plan(text,conflicts=[{"code":"request_conflict"}]),
                             create_fn=create_fail)
        self.assertEqual(result["observed_plan_admission"],"blocked")
        self.assertEqual(result["create_status"],"blocked")
        self.assertEqual(result["create_code"],"plan_conflict")

    def test_plan_only_never_invokes_create(self):
        text="两位女生"
        case=sample(text,admission="plan_only",subjects=2,route="plan")
        result=evaluate_case(case,plan_fn=lambda *a,**kw:plan(text,subjects=2),
            create_fn=lambda *a,**kw:self.fail("plan route invoked create"))
        self.assertEqual(result["create_status"],"not_called_plan_route")


if __name__=="__main__":
    unittest.main()
