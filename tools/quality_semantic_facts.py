"""R21-B frozen source-fact evaluation (offline text/geometry checks only).

The legacy plan API exposes projected fields and a source receipt, not a
complete canonical owner/polarity/relation graph. Check only that observable
evidence and report other semantic metrics as not_measured. Semantic
admission here means *plan's admission decision*; shot/delivery readiness is a
separate observation, never evidence of image quality.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

import ds
from ds.create import create_portraits
from ds.intent_planner import PlanError, plan_intent
from ds.shot_semantics import frame_axes
from ds.workflow import WorkflowError

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "evaluation/semantic-briefs/r21b-corpus.json"
FROZEN_SHA256 = "ccfd96a059de380c2f51d297ded1260caee3a8c5d03bb2a81b6899d1657047e7"
STATUSES = ("pass", "fail", "not_measured")
ADMISSIONS = ("ready", "confirmation", "blocked", "plan_only")
OPS = ("contains", "not_contains", "equals", "ratio_equivalent", "numeric_equals")
ACTIVE = ("specified", "inherited", "variable")
POLARITIES = ("affirmed", "negative", "unknown")
MODALITIES = ("asserted", "conditional", "optional", "quoted", "uncertain", "reported",
              "counterfactual", "corrected")
RECEIPT_STATES = ("structured", "retained_prose", "needs_review", "not_preserved", "retained_request")
SEPARATORS = " ，,；;。！？!?\n\t\r"


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def _valid_span(text: str, value: Any) -> bool:
    return (isinstance(value, list) and len(value) == 2
            and all(type(i) is int for i in value)
            and 0 <= value[0] < value[1] <= len(text))


def _validate_projection(projected: Any, label: str, *, forbidden: bool) -> None:
    _require(isinstance(projected, dict), f"{label}: projection must be a record")
    _require(isinstance(projected.get("path"), str) and bool(projected["path"]),
             f"{label}: projection path missing")
    _require(projected.get("op") in OPS and "value" in projected,
             f"{label}: unsupported projection operation")
    _require((projected["op"] == "not_contains") == forbidden,
             f"{label}: positive/forbidden projection operation mismatch")


def validate_corpus(corpus: dict) -> None:
    """Validate the oracle, not the old parser. No golden data is rewritten."""
    _require(corpus.get("schema_version") == "r21b-corpus-v1", "unsupported corpus schema")
    cases = corpus.get("cases")
    _require(isinstance(cases, list) and bool(cases), "corpus cases missing")
    ids: set[str] = set()
    splits: Counter = Counter()
    groups: Counter = Counter()
    admissions: Counter = Counter()
    total_facts = 0
    for row in cases:
        _require(isinstance(row, dict), "corpus row must be a record")
        cid, text, expected = row.get("id"), row.get("brief"), row.get("expected")
        _require(isinstance(cid, str) and bool(cid) and cid not in ids, "duplicate/invalid case id")
        ids.add(cid)
        _require(isinstance(text, str) and bool(text.strip()), f"{cid}: missing brief")
        _require(row.get("split") in ("development", "holdout"), f"{cid}: invalid split")
        _require(isinstance(row.get("group"), str) and bool(row["group"]), f"{cid}: missing group")
        _require(isinstance(expected, dict), f"{cid}: expected record missing")
        _require(expected.get("profile") in ("portrait", "scene", "product"), f"{cid}: profile")
        count = expected.get("subject_count")
        _require(count is None or type(count) is int and count >= 0, f"{cid}: subject count")
        admission = expected.get("semantic_admission")
        _require(admission in ADMISSIONS, f"{cid}: admission")
        _require(admission == "ready" or isinstance(expected.get("reason"), str)
                 and bool(expected["reason"]), f"{cid}: non-ready reason required")
        route = expected.get("route")
        _require(route in ("create", "plan"), f"{cid}: route")
        _require(route != "create" or count == 1 and expected["profile"] == "portrait",
                 f"{cid}: create route requires one portrait subject")
        _require(admission != "plan_only" or route == "plan", f"{cid}: plan_only route")
        facts = expected.get("facts")
        _require(isinstance(facts, list) and bool(facts), f"{cid}: oracle facts missing")
        for index, fact in enumerate(facts):
            label = f"{cid}:fact[{index}]"
            _require(isinstance(fact, dict), label)
            _require(all(isinstance(fact.get(k), str) and fact[k] for k in ("owner", "axis", "raw")), label)
            _require("canonical" in fact and fact.get("polarity") in POLARITIES
                     and fact.get("modality") in MODALITIES, f"{label}: semantic attributes")
            _require(_valid_span(text, fact.get("span")), f"{label}: invalid source span")
            lo, hi = fact["span"]
            _require(text[lo:hi] == fact["raw"], f"{label}: source slice mismatch")
            if "guard" in fact:
                guard = fact["guard"]
                _require(isinstance(guard, dict) and _valid_span(text, guard.get("span")),
                         f"{label}: invalid condition guard")
                lo, hi = guard["span"]
                _require(text[lo:hi] == guard.get("raw") and fact["modality"] == "conditional",
                         f"{label}: guard/source mismatch")
            if "projection" in fact:
                _validate_projection(fact["projection"], label, forbidden=False)
        forbidden = expected.get("forbidden_facts")
        retained = expected.get("retained")
        _require(isinstance(forbidden, list) and isinstance(retained, list), f"{cid}: oracle guards")
        for index, fact in enumerate(forbidden):
            label = f"{cid}:forbidden[{index}]"
            _require(isinstance(fact, dict) and all(isinstance(fact.get(k), str) and fact[k]
                     for k in ("owner","axis","raw")), label)
            _require(fact.get("polarity") in POLARITIES and fact.get("modality") in MODALITIES, label)
            if "projection" in fact:
                _validate_projection(fact["projection"], label, forbidden=True)
        for retained_span in retained:
            _require(isinstance(retained_span, dict) and isinstance(retained_span.get("raw"), str)
                     and bool(retained_span["raw"]) and retained_span["raw"] in text,
                     f"{cid}: retained source mismatch")
        defaults = expected.get("downstream_defaults", {})
        _require(isinstance(defaults, dict) and set(defaults) <= {"aspect_ratio","framing_body"}
                 and defaults.get("aspect_ratio", "9:16") == "9:16"
                 and defaults.get("framing_body", "full") == "full",
                 f"{cid}: unexpected default geometry oracle")
        _require(not defaults or route == "create" and admission == "ready",
                 f"{cid}: defaults require semantically ready create")
        splits[row["split"]] += 1
        groups[row["group"]] += 1
        admissions[admission] += 1
        total_facts += len(facts)
    expected_counts = {"all":len(cases),"splits":dict(splits),"groups":dict(groups),
                       "semantic_admission":dict(admissions),"facts":total_facts}
    _require(corpus.get("counts") == expected_counts, "corpus header counts mismatch")


def load_corpus(path: Path = CORPUS) -> tuple[dict, str]:
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    _require(digest == FROZEN_SHA256, "frozen R21-B corpus sha256 mismatch")
    corpus = json.loads(raw)
    validate_corpus(corpus)
    return corpus, digest


def select_cases(corpus: dict, split: str = "development", *, case_ids=(),
                 limit: int | None = None) -> list[dict]:
    """No all-split shortcut: held-out data requires an explicit split."""
    _require(split in ("development","holdout"), "invalid split")
    _require(limit is None or type(limit) is int and limit > 0, "limit must be positive")
    rows = [c for c in corpus["cases"] if c["split"] == split]
    if case_ids:
        selected = set(case_ids)
        _require(len(selected) == len(case_ids), "duplicate case id")
        missing = selected - {c["id"] for c in rows}
        _require(not missing, f"cases outside selected split or unknown: {', '.join(sorted(missing))}")
        rows = [c for c in rows if c["id"] in selected]
    if limit is not None:
        rows = rows[:limit]
    _require(bool(rows), "empty case selection")
    return rows


def _check(metric: str, status: str, reason: str | None = None, **details) -> dict:
    result = {"metric":metric,"status":status,**details}
    if reason is not None:
        result["reason"] = reason
    return result


def _verdict(metric: str, passed: bool, reason: str, **details) -> dict:
    return _check(metric, "pass" if passed else "fail", None if passed else reason, **details)


def _ratio(value: Any) -> Fraction:
    if not isinstance(value, str):
        raise ValueError("ratio not a string")
    left, right = value.split(":")
    n, d = Fraction(left.strip()), Fraction(right.strip())
    if n <= 0 or d <= 0:
        raise ValueError("ratio must be positive")
    return n/d


def _number(value: Any) -> Fraction:
    if type(value) not in (int, float, str):
        raise ValueError("not a number")
    return Fraction(str(value))


def _literal(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)


def projection_check(fields: dict | None, projection: dict, *, author_required: bool = True) -> dict:
    """Compare exactly the declared legacy path; do not infer missing owner."""
    path, op, expected = projection["path"], projection["op"], projection["value"]
    detail = {"path":path,"op":op,"expected":expected}
    if fields is None:
        return _check("legacy_projection","not_measured","no literal plan candidate",**detail)
    record = fields.get(path)
    active = isinstance(record, dict) and record.get("status") in ACTIVE and record.get("value") is not None
    if op == "not_contains":
        # A checked, absent legacy field only proves absence in that field.
        present = active and str(expected) in _literal(record["value"])
        return _verdict("legacy_projection", not present, "forbidden text in exact projected path",
                        **detail,actual=record.get("value") if active else None)
    if not active:
        return _check("legacy_projection","fail","author path absent or inactive",**detail)
    value = record["value"]
    source = record.get("source")
    if author_required and not (isinstance(source, str) and source.startswith("intent:")):
        return _check("legacy_projection","fail","value lacks intent-derived source",
                      **detail,actual=value,source=source)
    if op == "contains":
        passed = str(expected) in _literal(value)
    elif op == "equals":
        passed = type(value) is type(expected) and value == expected
    elif op in ("ratio_equivalent","numeric_equals"):
        try:
            convert = _ratio if op == "ratio_equivalent" else _number
            passed = convert(value) == convert(expected)
        except (TypeError, ValueError, ZeroDivisionError, OverflowError):
            passed = False
    else:
        raise ValueError(f"unknown projection operation: {op}")
    return _verdict("legacy_projection",passed,"exact owner/path projection mismatch",
                    **detail,actual=value,source=source)


def receipt_errors(text: str, receipt: Any) -> list[str]:
    """Verify the receipt against its source bytes/codepoints, not raw phrase search."""
    if not isinstance(receipt, dict):
        return ["receipt missing"]
    issues = []
    if receipt.get("text") != text:
        issues.append("receipt text differs from original brief")
    if not isinstance(receipt.get("discarded"), list):
        issues.append("discarded is not a list")
    rows = receipt.get("spans")
    if not isinstance(rows, list):
        return [*issues,"spans missing"]
    previous = 0
    for index, row in enumerate(rows):
        prefix = f"receipt.spans[{index}]"
        if not isinstance(row, dict) or not _valid_span(text, row.get("span")):
            issues.append(f"{prefix}: invalid source span")
            continue
        lo, hi = row["span"]
        if lo < previous:
            issues.append(f"{prefix}: overlapping or unordered span")
        previous = max(previous,hi)
        if text[lo:hi] != row.get("text"):
            issues.append(f"{prefix}: raw source mismatch")
        if row.get("state") not in RECEIPT_STATES:
            issues.append(f"{prefix}: invalid state")
        paths = row.get("paths")
        if not isinstance(paths,list) or not all(isinstance(p,str) and p for p in paths):
            issues.append(f"{prefix}: malformed paths")
        elif row.get("state") == "structured" and not paths:
            issues.append(f"{prefix}: structured state lacks path")
        elif row.get("state") != "structured" and paths:
            issues.append(f"{prefix}: non-structured state has paths")
        if row.get("state") == "retained_request" and row.get("retained_in_goal") is not False:
            issues.append(f"{prefix}: source-only receipt cannot claim a scene goal")
    return issues


def exact_path_coverage(spans: list[dict], wanted: list[int], path: str) -> bool:
    """An identically spelled occurrence elsewhere does not cover this interval."""
    start,end = wanted
    pos = start
    for row in spans:
        lo,hi = row["span"]
        if hi <= pos:
            continue
        if lo > pos or row.get("state") != "structured" or path not in row.get("paths",[]):
            return False
        pos = min(hi,end)
        if pos == end:
            return True
    return False


def _receipt_source_complete(text: str, spans: list[dict]) -> bool:
    marked=set(i for row in spans for i in range(*row["span"]))
    return all(i in marked or char in SEPARATORS for i,char in enumerate(text))


def _claim_details(fact: dict) -> dict:
    return {k:fact[k] for k in ("owner","axis","raw","span","polarity","modality") if k in fact}


def _literal_scene(plan: dict) -> dict | None:
    # Never judge an unrelated alternative candidate as if it were the
    # literal parse. Most current plans expose exactly one literal candidate.
    candidate = next((c for c in plan.get("candidates",[]) if c.get("id")=="literal"),None)
    return candidate.get("scene") if isinstance(candidate,dict) and isinstance(candidate.get("scene"),dict) else None


def _resolved_subject_count(plan: dict) -> Any:
    if any(q.get("path")=="subjects" and q.get("blocking") and q.get("inferred_count") is None
           for q in plan.get("questions",[])):
        return None
    return plan.get("constraints",{}).get("subject_count")


def _plan_admission(plan: dict, literal: dict | None, count: Any) -> str:
    if plan.get("conflicts"):
        return "blocked"
    if plan.get("questions") or count is None:
        return "confirmation"
    if literal is None:
        return "not_measured"
    if count != 1 or plan.get("constraints",{}).get("profile") != "portrait":
        return "plan_only"
    return "ready"


def _semantic_fact_check(fact, ir, text, fields, spans, issues):
    from ds.semantic_facts import VERSION, supports_fact, candidate_value_matches
    from ds.core.literal_text import _unquoted_characters
    detail=_claim_details(fact)
    if not isinstance(ir,dict) or ir.get("schema_version")!=VERSION:
        return _check("semantic_fact","not_measured","versioned semantic projection unavailable",**detail)
    if not supports_fact(fact["owner"],fact["axis"],fact["canonical"],fact["polarity"],fact["modality"]):
        return _check("semantic_fact","not_measured","outside partial typed projection scope",**detail)
    if fields is None:
        return _check("semantic_fact","not_measured","no literal candidate",**detail)
    rows=ir.get("facts")
    if not isinstance(rows,list) or issues:
        return _check("semantic_fact","fail","semantic projection or source receipt malformed",**detail)
    outside={i for i,_ in _unquoted_characters(text)}
    for row in rows:
        if not isinstance(row,dict) or any(row.get(k)!=fact[k] for k in ("owner","axis","span","raw","polarity","modality")):
            continue
        if row.get("canonical")!=fact["canonical"]:
            # Aspect ratios may be numerically equivalent despite spelling.
            if fact["axis"]!="aspect_ratio":
                continue
            try:
                if _ratio(row.get("canonical"))!=_ratio(fact["canonical"]):
                    continue
            except (TypeError,ValueError,ZeroDivisionError):
                continue
        owner,axis=row["owner"],row["axis"]
        path="depth" if owner=="background" and axis=="object" else ("camera.angle" if axis in ("camera.height","camera.pitch") else
              "light" if axis in ("light.direction","light.source","light.receiver","shadow") else axis) if owner=="frame" else (
              "negative" if row["polarity"]=="negative" else "motion" if axis in ("hair_motion","garment_motion") else f"subjects.{owner}." + ({"body_support":"footwork","identity.gender":"appearance","gaze.target":"gaze","wardrobe.color":"clothing","wardrobe.garment":"clothing"}.get(axis,axis)))
        if row.get("path")!=path or not _valid_span(text,row["span"]):
            continue
        lo,hi=row["span"]
        if text[lo:hi]!=row["raw"] or not all(i in outside for i in range(lo,hi)) or not exact_path_coverage(spans,row["span"],path):
            continue
        if owner not in ("frame","background"):
            owners={key.split(".")[1] for key in fields if key.startswith("subjects.")}
            if owners!={owner}:
                continue
        entry=fields.get(path,{})
        if not (isinstance(entry,dict) and entry.get("status") in ACTIVE
                and isinstance(entry.get("source"),str) and entry["source"].startswith("intent:")
                and row.get("source")==entry["source"] and row.get("lock")==bool(entry.get("locked",False))
                and candidate_value_matches(row,entry)):
            continue
        return _check("semantic_fact","pass",None,**detail,actual=row["canonical"])
    return _check("semantic_fact","fail","no matching canonical owner, polarity and exact source with admitted field evidence",**detail)


def evaluate_plan(case: dict, plan: dict) -> dict:
    """Legacy observable checks, explicitly separated from unavailable IR."""
    text,expected=case["brief"],case["expected"]
    scene=_literal_scene(plan)
    fields=scene.get("fields") if scene is not None and isinstance(scene.get("fields"),dict) else None
    profile=plan.get("constraints",{}).get("profile")
    count=_resolved_subject_count(plan)
    observed=_plan_admission(plan,scene,count)
    receipt=plan.get("fact_receipt")
    issues=receipt_errors(text,receipt)
    if not issues and any(r.get("state")=="retained_request" for r in receipt.get("spans",[])):
        if scene is not None or not plan.get("conflicts") or plan.get("request",{}).get("text") != text:
            issues.append("source-only receipt requires an exact rejected request without a literal candidate")
    spans=receipt.get("spans",[]) if not issues else []
    checks=[
        _verdict("profile",profile==expected["profile"],"plan profile differs",
                 expected=expected["profile"],actual=profile),
        _verdict("subject_count",count==expected["subject_count"],"resolved physical subject count differs",
                 expected=expected["subject_count"],actual=count),
        (_check("semantic_admission","not_measured","no literal candidate or decisive plan signal",
                expected=expected["semantic_admission"],actual=observed) if observed=="not_measured" else
         _verdict("semantic_admission",observed==expected["semantic_admission"],
                  "plan decision differs from semantic admission oracle",
                  expected=expected["semantic_admission"],actual=observed)),
        _verdict("request_source_preserved",plan.get("request",{}).get("text")==text,"plan request source differs"),
        _verdict("receipt_integrity",not issues,"invalid source receipt",errors=issues),
        _verdict("receipt_source_coverage",not issues and _receipt_source_complete(text,spans),
                 "receipt leaves source characters unaccounted for"),
        _verdict("receipt_no_discarded",isinstance(receipt,dict) and receipt.get("discarded")==[],
                 "receipt reports discarded or unavailable source spans"),
        (_check("candidate_goal_preserved","not_measured","no literal candidate") if scene is None else
         _verdict("candidate_goal_preserved",scene.get("goal")==text,"candidate goal differs from original brief")),
    ]
    for fact in expected["facts"]:
        detail=_claim_details(fact)
        checks.append(_semantic_fact_check(fact,plan.get("semantic_facts"),text,fields,spans,issues))
        proj=fact.get("projection")
        if proj is None:
            checks.extend([
                _check("legacy_projection","not_measured","no legacy field projection oracle",**detail),
                _check("receipt_path_span","not_measured","no legacy field path for claim",**detail),
                _check("legacy_evidence_pair","not_measured","no legacy projection/receipt pair",**detail),
            ])
            continue
        projected={**projection_check(fields,proj),**detail}
        if fields is None:
            covered=_check("receipt_path_span","not_measured","no literal plan candidate",
                           path=proj["path"],**detail)
        elif issues:
            covered=_check("receipt_path_span","fail","receipt integrity invalid",path=proj["path"],**detail)
        else:
            ok=exact_path_coverage(spans,fact["span"],proj["path"])
            covered=_verdict("receipt_path_span",ok,"exact source interval lacks structured owner/path evidence",
                             path=proj["path"],**detail)
        statuses={projected["status"],covered["status"]}
        combined=("fail" if "fail" in statuses else "not_measured" if "not_measured" in statuses else "pass")
        checks.extend([projected,covered,_check("legacy_evidence_pair",combined,
            None if combined=="pass" else "legacy projection and exact source evidence must both pass",
            path=proj["path"],**detail)])
    for fact in expected["forbidden_facts"]:
        detail=_claim_details(fact)
        checks.append(_check("semantic_forbidden_fact","not_measured",
                             "complete asserted semantic facts unavailable",**detail))
        projected=(_check("legacy_forbidden_projection","not_measured","no legacy forbidden path oracle") if "projection" not in fact
                   else {**projection_check(fields,fact["projection"],author_required=False),
                         "metric":"legacy_forbidden_projection"})
        checks.append({**projected,**detail})
    for row in expected["retained"]:
        detail={"raw":row["raw"],"required_reason":row["reason"]}
        if scene is None:
            checks.append(_check("retained_goal_text","not_measured","no literal candidate",**detail))
        else:
            goal=scene.get("goal")
            checks.append(_verdict("retained_goal_text",isinstance(goal,str) and row["raw"] in goal,
                                   "required retained text absent from candidate goal",**detail))
    return {"observed_plan_admission":observed,"raw_subject_count":plan.get("constraints",{}).get("subject_count"),
            "resolved_subject_count":count,"observed_profile":profile,
            "plan_candidates":len(plan.get("candidates",[])),
            "plan_questions":[{"path":q.get("path"),"text":q.get("text") or q.get("message"),
                               "blocking":q.get("blocking")} for q in plan.get("questions",[])],
            "plan_conflicts":plan.get("conflicts",[]),"semantic_truth_verified":False,
            "semantic_ir_status":"partial" if isinstance(plan.get("semantic_facts"),dict) else "not_measured","checks":checks}


def _actual_field(fields: dict, key: str) -> Any:
    row=fields.get(key,{})
    return row.get("value") if isinstance(row,dict) else None


def _body(fields: dict) -> str | None:
    axes=frame_axes(_actual_field(fields,"framing"))
    return axes.body if axes and not axes.body_conflict else None


def _delivery_body(fields: dict, expected: str, metric: str, raw: str | None = None) -> dict:
    actual=_body(fields)
    return _verdict(metric,actual==expected,"delivered framing body differs",axis="framing_body",
                    raw=raw,expected=expected,actual=actual)


def _delivery_ratio(fields: dict, expected: str, metric: str, raw: str | None = None) -> dict:
    projection={"path":"aspect_ratio","op":"ratio_equivalent","value":expected}
    return {**projection_check(fields,projection,author_required=False),"metric":metric,"axis":"aspect_ratio","raw":raw}


def evaluate_create(case: dict, result: dict | None) -> dict:
    """Delivery geometry only on a ready returned candidate, never pixels."""
    expected=case["expected"]
    status=result.get("delivery_status") if isinstance(result,dict) else "not_called"
    options=result.get("options",[]) if isinstance(result,dict) else []
    candidate=options[0] if options else None
    raw_fields=(candidate.get("scene",{}).get("fields") if isinstance(candidate,dict) else None)
    fields=raw_fields if status=="ready" and isinstance(raw_fields,dict) else None
    reason="create did not return a ready candidate"
    checks=[]
    needs_full=expected.get("downstream_defaults",{}).get("framing_body")=="full"
    for axis,value in expected.get("downstream_defaults",{}).items():
        if fields is None:
            checks.append(_check("default_geometry","not_measured",reason,axis=axis,expected=value))
        elif axis=="aspect_ratio":
            checks.append(_delivery_ratio(fields,value,"default_geometry"))
        elif axis=="framing_body":
            checks.append(_delivery_body(fields,value,"default_geometry"))
    for fact in expected["facts"]:
        if fact["modality"]!="asserted" or fact["polarity"]!="affirmed":
            continue
        axis=fact["axis"]
        if axis=="aspect_ratio" and isinstance(fact["canonical"],str):
            if fields is not None:
                checks.append(_delivery_ratio(fields,fact["canonical"],"explicit_delivery_geometry",fact["raw"]))
            else:
                checks.append(_check("explicit_delivery_geometry","not_measured",reason,axis=axis,raw=fact["raw"]))
        elif axis=="framing":
            desired=fact["canonical"]
            body=desired if isinstance(desired,str) and desired in ("full","half","three_quarter","head","head_shoulders") else None
            # More specific local visible-body relationships need an IR
            # adapter; do not guess from a generic framing substring.
            if body is None or fields is None:
                checks.append(_check("explicit_delivery_geometry","not_measured",
                    reason if fields is None else "framing relation needs canonical adapter",axis=axis,raw=fact["raw"]))
            else:
                checks.append(_delivery_body(fields,body,"explicit_delivery_geometry",fact["raw"]))
            needs_full |= body=="full"
    if needs_full:
        if fields is None:
            checks.append(_check("figure_kept","not_measured",reason))
        else:
            layout=_actual_field(fields,"layout") or {}
            figures=[a for a in layout.get("anchors",[]) if isinstance(a,dict) and a.get("subject")=="a"] if isinstance(layout,dict) else []
            checks.append(_verdict("figure_kept",len(figures)==1 and figures[0].get("keep") is True,
                                   "full-figure layout lacks one protected figure anchor"))
    if isinstance(result,dict):
        checks.append(_verdict("create_result_integrity",
                               status in ("ready","needs_confirmation") and (status!="ready" or fields is not None),
                               "returned status/candidate schema does not prove ready delivery"))
        checks.append(_verdict("offline_backend_guard",result.get("backend_called") is False,
                               "create did not confirm offline-only path"))
    return {"create_status":status,"create_candidate_count":len(options),
            "backend_called":result.get("backend_called") if isinstance(result,dict) else None,
            "image_scope":"not_inspected","checks":checks}


def evaluate_case(case: dict, *, plan_fn=plan_intent, create_fn=create_portraits) -> dict:
    result={"id":case["id"],"group":case["group"],"split":case["split"],
            "expected_admission":case["expected"]["semantic_admission"]}
    t=time.perf_counter()
    try:
        p=plan_fn(case["brief"],_include_choices=False)
        plan_observed=evaluate_plan(case,p)
    except Exception as exc:
        # Keep crashes visible; absence of evidence never counts as success.
        plan_observed={"observed_plan_admission":"exception","plan_error":type(exc).__name__,
                       "plan_message":str(exc),"semantic_truth_verified":False,
                       "checks":[_check("plan_execution","fail",str(exc))]}
        # Preserve every metric's denominator even on parser exceptions.
        # None of the absent observations can silently become a success.
        metrics=("profile","subject_count","semantic_admission","request_source_preserved",
                 "receipt_integrity","receipt_source_coverage","receipt_no_discarded","candidate_goal_preserved")
        for metric in metrics:
            plan_observed["checks"].append(_check(metric,"not_measured","plan failed"))
        for fact in case["expected"]["facts"]:
            for metric in ("semantic_fact","legacy_projection","receipt_path_span","legacy_evidence_pair"):
                plan_observed["checks"].append(_check(metric,"not_measured","plan failed",**_claim_details(fact)))
        for fact in case["expected"]["forbidden_facts"]:
            for metric in ("semantic_forbidden_fact","legacy_forbidden_projection"):
                plan_observed["checks"].append(_check(metric,"not_measured","plan failed",**_claim_details(fact)))
        for row in case["expected"]["retained"]:
            plan_observed["checks"].append(_check("retained_goal_text","not_measured","plan failed",raw=row["raw"]))
    result.update(plan_observed)
    result["plan_elapsed_ms"]=round((time.perf_counter()-t)*1000,3)
    t=time.perf_counter()
    if case["expected"]["route"]=="plan":
        result.update(create_status="not_called_plan_route",create_elapsed_ms=0,
                      backend_called=None,image_scope="not_inspected")
        return result
    try:
        c=create_fn(case["brief"],count=1)
        delivery=evaluate_create(case,c)
    except (WorkflowError, PlanError) as exc:
        delivery=evaluate_create(case,None)
        delivery.update(create_status="blocked",create_code=exc.code,create_message=str(exc))
    except Exception as exc:
        delivery=evaluate_create(case,None)
        delivery.update(create_status="exception",create_code=type(exc).__name__,create_message=str(exc))
    checks=delivery.pop("checks")
    result.update(delivery)
    result["checks"].extend(checks)
    result["create_elapsed_ms"]=round((time.perf_counter()-t)*1000,3)
    return result


def metric_counts(checks) -> dict:
    result={}
    for row in checks:
        metric=row["metric"]
        bucket=result.setdefault(metric,dict.fromkeys(STATUSES,0))
        bucket[row["status"]]+=1
    return result


def _percentile(values: list[float], q: float) -> float:
    ordered=sorted(values)
    if not ordered:
        return 0.0
    index=max(0,min(len(ordered)-1,ceil(q*len(ordered))-1))
    return round(ordered[index],3)


def _group_summary(rows: list[dict]) -> dict:
    observed=Counter(r["observed_plan_admission"] for r in rows)
    delivery=Counter(r["create_status"] for r in rows)
    confusion={}
    for r in rows:
        target=confusion.setdefault(r["expected_admission"],{})
        key=r["observed_plan_admission"]
        target[key]=target.get(key,0)+1
    t=[r["plan_elapsed_ms"]+r["create_elapsed_ms"] for r in rows]
    return {"cases":len(rows),"expected_admission":dict(Counter(r["expected_admission"] for r in rows)),
            "observed_plan_admission":dict(observed),"admission_confusion":confusion,
            "create_status":dict(delivery),
            "blocked_create_codes":dict(Counter(r["create_code"] for r in rows if "create_code" in r)),
            "metrics":metric_counts(c for r in rows for c in r["checks"]),
            "cost_ms":{"sum":round(sum(t),3),"p50":_percentile(t,.5),"p95":_percentile(t,.95),
                       "plan_sum":round(sum(r["plan_elapsed_ms"] for r in rows),3),
                       "create_sum":round(sum(r["create_elapsed_ms"] for r in rows),3)}}


def summarize(rows: list[dict]) -> dict:
    total=_group_summary(rows)
    total["groups"]={g:_group_summary([r for r in rows if r["group"]==g])
                     for g in sorted({r["group"] for r in rows})}
    total["semantic_truth_verified_cases"]=sum(r["semantic_truth_verified"] is True for r in rows)
    total["semantic_fact_precision"]="not_measured"
    total["semantic_fact_recall"]="not_measured"
    total["semantic_reason"]="partial versioned canonical facts measured individually; complete IR precision/recall not measured"
    total["images_generated"]=None if any(r.get("backend_called") is True for r in rows) else 0
    total["image_quality"]="not_inspected"
    return total


def _source_identity() -> dict:
    package=Path(ds.__file__).resolve().parent
    digest=sha256()
    inventory=0
    for path in sorted(package.rglob("*")):
        if not path.is_file() or path.suffix not in (".py",".json"):
            continue
        raw=path.read_bytes()
        name=path.relative_to(package).as_posix().encode()
        digest.update(name+b"\0"+str(len(raw)).encode()+b"\0"+raw)
        inventory+=1
    info={"source_inventory_sha256":digest.hexdigest(),"source_inventory_files":inventory,
          "source_commit":None,"source_git_tree":None,"source_dirty":None}
    try:
        root=Path(subprocess.check_output(["git","rev-parse","--show-toplevel"],cwd=package.parent,
                                         text=True,stderr=subprocess.DEVNULL).strip()).resolve()
        if root==package.parent:
            def git(*args):
                return subprocess.check_output(["git",*args],cwd=root,stderr=subprocess.DEVNULL,text=True).strip()
            info.update(source_commit=git("rev-parse","HEAD"),
                        source_git_tree=git("rev-parse","HEAD:ds"),
                        source_dirty=bool(git("status","--porcelain","--","ds")))
    except (OSError,subprocess.CalledProcessError):
        pass
    return info


def make_report(split: str = "development", *, case_ids=(), limit: int|None=None,
                workers: int=1, details: bool=False) -> dict:
    _require(type(workers) is int and 1<=workers<=8,"workers must be 1–8")
    corpus,digest=load_corpus()
    cases=select_cases(corpus,split,case_ids=case_ids,limit=limit)
    start=time.perf_counter()
    if workers==1:
        rows=[evaluate_case(c) for c in cases]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            rows=list(pool.map(evaluate_case,cases))
    elapsed=round((time.perf_counter()-start)*1000,3)
    summary=summarize(rows)
    output_rows=[]
    for row in rows:
        counts=metric_counts(row["checks"])
        compact={k:v for k,v in row.items() if k!="checks"}
        compact["metrics"]=counts
        compact["failures"]=[c for c in row["checks"] if c["status"]=="fail"]
        if details:
            compact["checks"]=row["checks"]
        output_rows.append(compact)
    return {"scope":"offline_plan_source_and_delivery_geometry_not_image_quality",
            "corpus_sha256":digest,"frozen_reference":corpus["frozen_reference"],
            "evaluated_split":split,"selected_cases":[c["id"] for c in cases],
            "holdout_executed":split=="holdout","workers":workers,"wall_elapsed_ms":elapsed,
            **_source_identity(),"summary":summary,"cases":output_rows}


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split",choices=("development","holdout"),default="development",
                        help="Holdout must be selected explicitly after implementation freeze.")
    parser.add_argument("--case",action="append",default=[],help="Exact case ID within selected split; repeatable.")
    parser.add_argument("--limit",type=int)
    parser.add_argument("--workers",type=int,default=1)
    parser.add_argument("--details",action="store_true",help="Include passed and not-measured individual checks.")
    parser.add_argument("--output",type=Path,help="Write JSON report to file; stdout then emits summary only.")
    args=parser.parse_args()
    try:
        report=make_report(args.split,case_ids=args.case,limit=args.limit,
                           workers=args.workers,details=args.details)
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
    if args.output:
        args.output.write_text(json.dumps(report,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
        print(json.dumps({k:v for k,v in report.items() if k!="cases"},ensure_ascii=False,separators=(",",":")))
    else:
        print(json.dumps(report,ensure_ascii=False,separators=(",",":")))
    # A baseline is expected to contain failures; report completion is not a
    # passing semantic gate. Fatal invocation errors still exit nonzero.
    return 0


if __name__=="__main__":
    sys.exit(main())
