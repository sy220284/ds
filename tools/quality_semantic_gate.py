"""Fixed-denominator author-fact acceptance gate.

The descriptive semantic baseline stays independent. This module does not
pretend that the old partial fact projection is a complete observation.
A later producer must emit typed facts and explicitly evidenced coverage.
Only designated oracle assertions are measured; no population accuracy claim.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "evaluation/overhaul/semantic-witnesses-dev.json"
FROZEN_SHA256 = "fe58bdfc50d6f2307281f9b38b2381f0dfb94f67a212a827df4e236ec74ddef1"
STATUSES = ("pass", "fail", "unmeasured")
ADMISSIONS = {"ready", "blocked", "confirmation", "not_ready", "plan_only"}


def _span(text: str, row: dict) -> tuple[int, int] | None:
    span = row.get("span")
    if (not isinstance(span, list) or len(span) != 2
            or any(type(i) is not int for i in span)):
        return None
    lo, hi = span
    if not 0 <= lo < hi <= len(text) or text[lo:hi] != row.get("raw"):
        return None
    return lo, hi


def _same_value(left: Any, right: Any) -> bool:
    if type(left) in (int, float) and type(right) in (int, float):
        return left == right
    return type(left) is type(right) and left == right


def _matches(row: dict, claim: dict) -> bool:
    return (row.get("owner") == claim["owner"]
            and row.get("predicate") == claim["predicate"]
            and "value" in row
            and _same_value(row["value"], claim["value"])
            and row.get("polarity") == claim.get("polarity", "affirmed")
            and row.get("modality") == "asserted"
            and ("object_role" not in claim
                 or row.get("object_role") == claim["object_role"]))


def _assertion_shape(row: dict) -> bool:
    return (all(isinstance(row.get(k), str) and row[k] for k in ("owner", "predicate"))
            and "value" in row
            and row.get("polarity") in ("affirmed", "negative", "unknown")
            and row.get("modality") in (
                "asserted", "conditional", "optional", "quoted", "uncertain",
                "reported", "counterfactual", "corrected"))


def _oracle(case: dict) -> tuple[str, dict]:
    if not isinstance(case, dict) or not isinstance(case.get("id"), str) or not case["id"]:
        raise ValueError("case id required")
    text = case.get("brief")
    exp = case.get("expected")
    if not isinstance(text, str) or not text or not isinstance(exp, dict):
        raise ValueError(f"{case['id']}: brief and expected record required")
    if (type(exp.get("live_subject_count")) is not int
            or exp["live_subject_count"] < 0
            or exp.get("strict_admission") not in ADMISSIONS):
        raise ValueError(f"{case['id']}: invalid count/admission oracle")
    for key in ("required", "forbidden"):
        rows = exp.get(key)
        if not isinstance(rows, list):
            raise ValueError(f"{case['id']}: missing {key} assertions")
        for row in rows:
            if (not isinstance(row, dict) or "value" not in row
                    or not all(isinstance(row.get(k), str) and row[k] for k in ("owner", "predicate"))
                    or row.get("polarity", "affirmed") not in ("affirmed", "negative")):
                raise ValueError(f"{case['id']}: invalid {key} assertion")
            if key == "required" and _span(text, row) is None:
                raise ValueError(f"{case['id']}: required assertion lacks exact author span")
    return text, exp


def _check(kind: str, status: str, expected: Any, reason: str) -> dict:
    return {"kind": kind, "status": status, "expected": expected, "reason": reason}


def _verified_scalar_coverage(text: str, proof: dict, facts: list[dict]) -> bool:
    """Require real current-field evidence, not an unsupported complete flag."""
    owner,axis=proof.get("owner"),proof.get("predicate")
    rows=[r for r in facts if r.get("owner")==owner and r.get("predicate")==axis
          and r.get("modality")=="asserted" and r.get("polarity")=="affirmed"]
    if any(r.get("owner")==owner and r.get("predicate")==axis and r.get("modality")=="asserted"
           and r.get("polarity")=="negative" and _same_value(r.get("value"),proof.get("value")) for r in facts):
        return False
    witnesses=proof.get("evidence")
    field=proof.get("field")
    if (proof.get("complete") is not True or not rows or not isinstance(witnesses,list) or not witnesses
            or not isinstance(field,dict) or field.get("status") not in ("specified","inherited","variable")
            or any(r.get("polarity")!="affirmed" or r.get("source_kind")!="author"
                   or not _same_value(r.get("value"),proof.get("value")) or _span(text,r) is None for r in rows)):
        return False
    if (any(not isinstance(w,dict) or _span(text,w) is None for w in witnesses)
            or {(w["raw"],tuple(w["span"])) for w in witnesses}
               != {(r["raw"],tuple(r["span"])) for r in rows}):
        return False
    if proof.get("basis")=="actual_full_figure_layout" and axis=="figure.frame_height" and proof.get("path")=="layout":
        from ds.figure_scale import full_figure
        value=field.get("value")
        anchors=value.get("anchors",[]) if isinstance(value,dict) else []
        actual=[a for a in anchors if isinstance(a,dict) and a.get("subject")==owner and full_figure(a)
                and a.get("role") not in ("面部","头肩","人物头肩","人物上半身","人物大腿以上")]
        if len(actual)!=1 or type(proof.get("value")) not in (int,float):
            return False
        box=actual[0].get("box")
        return (isinstance(box,list) and len(box)==4 and all(type(v) in (int,float) for v in box)
                and .01<=proof["value"]<=.98 and abs(box[3]-proof["value"])<=.0050001)
    if proof.get("basis")!="actual_exclusive_field" or not str(field.get("source","")).startswith("intent:"):
        return False
    path="camera.angle" if owner=="frame" and axis in ("camera.height","camera.pitch") else (
        f"subjects.{owner}.appearance" if axis=="identity.gender" and owner!="frame" else None)
    if path is None or path!=proof.get("path"):
        return False
    from ds.semantic_facts import candidate_value_matches
    return all(candidate_value_matches({**r,"axis":axis,"canonical":r["value"],"path":path},field) for r in rows)


_ENDPOINT_AXES={"contact.support","hold","contact.pinch","contact.touch"}


def _source_endpoint_matches(text,row):
    from ds.semantic_domains import hand_endpoint_atoms
    from ds.core.literal_text import _unquoted_characters
    span=_span(text,row)
    if span is None or not isinstance(row.get("owner"),str):
        return False
    outside={i for i,_ in _unquoted_characters(text)}
    if not all(i in outside for i in range(*span)):
        return False
    return any(row["owner"].endswith(f".{side}_hand") and row.get("predicate")==axis
               and _same_value(row.get("value"),canonical) and row.get("object_role")==role
               for side,axis,canonical,role,_ in hand_endpoint_atoms(row["raw"]))


def _verified_primary_contact_coverage(text,proof,facts,admission):
    from ds.semantic_domains import pieces,hand_endpoint_atoms
    from ds.body_contacts import literal_primary_hand_conflicts
    owner,axis,path=proof.get("owner"),proof.get("predicate"),proof.get("path")
    field=proof.get("field")
    if (admission!="ready" or proof.get("complete") is not True or axis not in ("contact.support","hold")
            or not isinstance(owner,str) or not isinstance(path,str) or not path.startswith("subjects.")
            or not path.endswith(".hand_gesture") or not isinstance(field,dict)
            or not str(field.get("source","")).startswith("intent:") or not isinstance(field.get("value"),str)
            or field.get("status") not in ("specified","inherited","variable")):
        return False
    actor=path.split(".")[1]
    if owner not in (f"{actor}.left_hand",f"{actor}.right_hand"):
        return False
    parts=list(pieces(field["value"]))
    if not parts or any(not hand_endpoint_atoms(part) for part,_,_ in parts):
        return False
    actual={(f"{actor}.{side}_hand",kind,value,role,part)
            for part,_,_ in parts for side,kind,value,role,_ in hand_endpoint_atoms(part)}
    rows=[r for r in facts if r.get("owner") in (f"{actor}.left_hand",f"{actor}.right_hand") and r.get("predicate") in _ENDPOINT_AXES
          and r.get("modality")=="asserted" and r.get("polarity")=="affirmed"]
    if not rows or not all(r.get("source_kind")=="author" and _source_endpoint_matches(text,r) for r in rows):
        return False
    observed={(r["owner"],r["predicate"],r["value"],r["object_role"],r["raw"]) for r in rows}
    witnesses=proof.get("evidence")
    return (actual==observed and isinstance(witnesses,list) and all(isinstance(w,dict) and _span(text,w) is not None for w in witnesses)
            and {(w["raw"],tuple(w["span"])) for w in witnesses}=={(r["raw"],tuple(r["span"])) for r in rows}
            and not literal_primary_hand_conflicts({path:field},"",[f"subjects.{actor}."]))


def _verified_light_coverage(text,proof,facts,admission):
    from ds.portrait_cues import scoped_source_receivers,source_receiver_values
    from ds.semantic_domains import pieces
    from ds.core.literal_text import _unquoted_characters
    field=proof.get("field")
    source=proof.get("owner")
    actor=proof.get("actor")
    if (admission!="ready" or proof.get("complete") is not True or proof.get("predicate")!="direct.receiver"
            or proof.get("path")!="light" or not isinstance(field,dict) or not isinstance(field.get("value"),str)
            or field.get("status") not in ("specified","inherited","variable") or not str(field.get("source","")).startswith("intent:")):
        return False
    if actor is not None and not any(r.get("owner")==actor and r.get("predicate")=="identity.gender" for r in facts):
        return False
    value=field["value"]
    relations=scoped_source_receivers(value,joined_field=True)
    if len(relations)!=len(list(pieces(value))):
        return False
    current=[r for r in relations if r["source_id"]==source and r["mode"]=="direct"]
    if not any(r["only"] and not r["negative"] for r in current) or len({r["receiver_key"] for r in current if not r["negative"]})!=1:
        return False
    rows=[r for r in facts if r.get("owner")==source and r.get("predicate")=="direct.receiver" and r.get("modality")=="asserted"]
    outside={i for i,_ in _unquoted_characters(text)}
    if not rows or not all(r.get("source_kind")=="author" and (span:=_span(text,r)) is not None
                           and all(i in outside for i in range(*span)) for r in rows):
        return False
    actual={(r["raw"],source_receiver_values(r,actor),"negative" if r["negative"] else "affirmed") for r in current}
    observed={(r["raw"],(r["owner"],r["predicate"],r["value"],r.get("object_role")),r["polarity"]) for r in rows}
    witnesses=proof.get("evidence")
    return (actual==observed and isinstance(witnesses,list) and all(isinstance(w,dict) and _span(text,w) is not None for w in witnesses)
            and {(w["raw"],tuple(w["span"])) for w in witnesses}=={(r["raw"],tuple(r["span"])) for r in rows})


def evaluate_case(case: dict, observed: dict | None) -> dict:
    """Score every fixed oracle assertion, even for absent observations."""
    text, expected = _oracle(case)
    obs = (observed if isinstance(observed, dict)
           and observed.get("id") == case["id"] and observed.get("brief") == text else {})
    fact_rows = obs.get("facts")
    facts = [r for r in fact_rows if isinstance(r, dict)] if isinstance(fact_rows, list) else []
    # Coverage is unusable if the observation's fact collection itself is missing
    # or malformed. The future in-process producer must warrant each complete axis.
    coverage = obs.get("covered")
    covered = {(r.get("owner"), r.get("predicate")) for r in (coverage if isinstance(coverage, list) else [])
               if isinstance(r, dict) and isinstance(r.get("owner"), str) and isinstance(r.get("predicate"), str)
               and (_verified_primary_contact_coverage(text,r,facts,obs.get("strict_admission")) if r.get("basis")=="actual_primary_contact_field"
                    else _verified_light_coverage(text,r,facts,obs.get("strict_admission")) if r.get("basis")=="actual_exclusive_light_source"
                    else _verified_scalar_coverage(text,r,facts))}
    covered = (covered if isinstance(fact_rows, list) and len(facts) == len(fact_rows)
               and all(_assertion_shape(row) for row in facts) else set())
    # A contradictory author brief must preserve what was asserted while
    # staying blocked. Source-only witnesses never satisfy a ready oracle.
    source_only=obs.get("source_assertions",[])
    required_rows=facts
    if expected["strict_admission"] in ("not_ready","blocked") and obs.get("strict_admission") in ("blocked","confirmation"):
        if isinstance(source_only,list):
            required_rows=facts+[r for r in source_only if isinstance(r,dict) and _assertion_shape(r) and _source_endpoint_matches(text,r)]
    checks = []
    for claim in expected["required"]:
        oracle_span = _span(text, claim)
        matches = []
        for row in required_rows:
            if not _matches(row, claim) or row.get("source_kind") != "author":
                continue
            s = _span(text, row)
            if s and oracle_span and oracle_span[0] <= s[0] < s[1] <= oracle_span[1]:
                matches.append(row)
        checks.append(_check("required", "pass" if matches else "fail", claim,
                             "exact author witness" if matches else "required author fact missing or ungrounded"))
    for claim in expected["forbidden"]:
        if any(_matches(row, claim) for row in required_rows):
            checks.append(_check("forbidden", "fail", claim, "forbidden assertion observed"))
        elif (claim["owner"], claim["predicate"]) in covered:
            checks.append(_check("forbidden", "pass", claim, "absence within explicitly complete axis"))
        else:
            checks.append(_check("forbidden", "unmeasured", claim, "complete asserted axis unavailable"))
    count = obs.get("live_subject_count")
    count_status = ("unmeasured" if type(count) is not int
                    else "pass" if count == expected["live_subject_count"] else "fail")
    checks.append(_check("live_subject_count", count_status, expected["live_subject_count"],
                         "live entity count" if count_status != "unmeasured" else "live count unavailable"))
    admission = obs.get("strict_admission")
    if admission == "needs_confirmation":
        admission = "confirmation"
    target = expected["strict_admission"]
    if not isinstance(admission, str) or admission not in ADMISSIONS - {"not_ready"}:
        admission_status = "unmeasured"
    else:
        ok = admission in {"blocked", "confirmation"} if target == "not_ready" else admission == target
        admission_status = "pass" if ok else "fail"
    checks.append(_check("strict_admission", admission_status, target,
                         "observed strict admission" if admission_status != "unmeasured" else "admission unavailable"))
    counts = Counter(row["status"] for row in checks)
    return {"id": case["id"], "stage": case.get("stage"), "denominator": len(checks),
            "counts": {status: counts[status] for status in STATUSES}, "checks": checks}


def gate_exit_code(results: list[dict]) -> int:
    """A zero exit requires a nonempty, completely satisfied oracle."""
    if not results:
        return 1
    for result in results:
        counts = result.get("counts", {})
        denominator = result.get("denominator")
        checks = result.get("checks")
        if (type(denominator) is not int or denominator <= 0
                or not isinstance(checks, list) or len(checks) != denominator
                or not all(isinstance(row, dict) and row.get("status") == "pass" for row in checks)
                or counts != {"pass": denominator, "fail": 0, "unmeasured": 0}):
            return 1
    return 0


def evaluate_manifest(manifest: dict, observations: list[dict]) -> dict:
    cases = manifest.get("cases") if isinstance(manifest, dict) else None
    if not isinstance(cases, list) or not cases:
        raise ValueError("nonempty designated oracle cases required")
    known = set()
    for case in cases:
        _oracle(case)
        if case["id"] in known:
            raise ValueError(f"duplicate oracle case: {case['id']}")
        known.add(case["id"])
    indexed = {}
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")
    for obs in observations:
        if (not isinstance(obs, dict) or not isinstance(obs.get("id"), str)
                or obs["id"] not in known or obs["id"] in indexed):
            raise ValueError("unknown, malformed or duplicate observation id")
        indexed[obs["id"]] = obs
    results = [evaluate_case(case, indexed.get(case["id"])) for case in cases]
    total = {status: sum(row["counts"][status] for row in results) for status in STATUSES}
    return {"scope": "designated_witness_gate_not_population_accuracy",
            "case_count": len(cases), "denominator": sum(total.values()),
            "counts": total, "exit_code": gate_exit_code(results), "results": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observations", required=True, type=Path,
                        help="Strict typed observation record; partial legacy reports are not admitted.")
    args = parser.parse_args()
    try:
        raw = MANIFEST.read_bytes()
        digest = sha256(raw).hexdigest()
        if digest != FROZEN_SHA256:
            raise ValueError("frozen development oracle changed")
        supplied = json.loads(args.observations.read_text(encoding="utf-8"))
        if not isinstance(supplied, dict) or supplied.get("manifest_sha256") != digest:
            raise ValueError("observations do not identify the frozen oracle")
        report = evaluate_manifest(json.loads(raw), supplied.get("observations"))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False))
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
