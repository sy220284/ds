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
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
# A direct script invocation must audit the source checkout, not require
# an unrelated installed ds version or a manually configured PYTHONPATH.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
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


def _unquoted_span(text: str, row: dict) -> tuple[int,int] | None:
    from ds.core.literal_text import _unquoted_characters
    span = _span(text,row)
    outside = {i for i,_ in _unquoted_characters(text)}
    return span if span and all(i in outside for i in range(*span)) else None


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


def _verified_blocked_hand_absences(text, obs, facts):
    """Only certify the opposite hand of a proven rejected primary contact.

    This is not complete-axis coverage: exact source rows, their independently
    parsed endpoints, an actual strict rejection and zero candidates must agree.
    Unknown residual clauses or a projected hand assertion defeat the proof.
    """
    from ds.semantic_domains import pieces, hand_endpoint_atoms
    if (obs.get("strict_admission") != "blocked" or obs.get("create_error") != "plan_conflicts"
            or type(obs.get("plan_candidate_count")) is not int or obs["plan_candidate_count"] != 0
            or obs.get("live_subject_count") != 1 or obs.get("reported_questions") != []
            or any(r.get("predicate") in _ENDPOINT_AXES for r in facts)):
        return set()
    source = obs.get("source_assertions")
    conflicts = obs.get("reported_conflicts")
    if (not isinstance(source,list) or not source or not isinstance(conflicts,list)
            or not all(isinstance(r,dict) and _assertion_shape(r) and _source_endpoint_matches(text,r)
                       and r.get("source_kind")=="author" and r.get("modality")=="asserted"
                       and r.get("polarity")=="affirmed" for r in source)):
        return set()
    owners = {r["owner"].rsplit(".",1)[0] for r in source}
    if len(owners)!=1:
        return set()
    actor = next(iter(owners))
    path = f"subjects.{actor}.hand_gesture"
    actual = {(actor+"."+side+"_hand",axis,value,role,part,(lo,hi))
              for part,lo,hi in pieces(text) if _unquoted_span(text,{"raw":part,"span":[lo,hi]})
              for side,axis,value,role,_ in hand_endpoint_atoms(part)}
    observed = {(r["owner"],r["predicate"],r["value"],r["object_role"],r["raw"],tuple(r["span"])) for r in source}
    if actual != observed:
        return set()
    absence = set()
    for a in actual:
        for b in actual:
            if (a[0]!=b[0] or a[1] not in ("hold","contact.support") or b[1] not in ("hold","contact.support")
                    or a[2]==b[2] or not any(isinstance(c,dict) and c.get("code")=="request_conflict"
                        and c.get("path")==path and c.get("values") in ([a[4],b[4]],[b[4],a[4]]) for c in conflicts)):
                continue
            opposite = actor + (".left_hand" if a[0].endswith(".right_hand") else ".right_hand")
            if not any(r[:3]==(opposite,a[1],a[2]) for r in actual):
                absence.add((opposite,a[1],a[2]))
    return absence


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


def _subject_ids(scene):
    fields = scene.get("fields")
    if not isinstance(fields, dict):
        return set()
    return {p.split(".")[1] for p in fields if isinstance(p,str) and p.startswith("subjects.") and len(p.split(".")) >= 3}


def _explicit_singleton_count(text, obs, facts):
    """Cross-check singleton source, delivered topology, and reported count."""
    from ds.intent_planner import _entity_scope
    from ds.semantic_domains import pieces
    from ds.semantic_facts import candidate_value_matches
    from ds.core.literal_text import _unquoted_characters
    proof = obs.get("subject_topology")
    if obs.get("strict_admission") != "ready" or not isinstance(proof,dict):
        return None
    scene = proof.get("scene")
    if not isinstance(scene,dict) or scene.get("goal") != text or scene.get("profile") != "portrait":
        return None
    actual = _subject_ids(scene)
    if len(actual) != 1 or obs.get("live_subject_count") != 1:
        return None
    owner = next(iter(actual))
    sources = [(part,lo,hi,_entity_scope(part).exclusive_live) for part,lo,hi in pieces(text) if _entity_scope(part).exclusive_live]
    if len(sources) != 1:
        return None
    part,lo,hi,(_,identity) = sources[0]
    proof_rows = proof.get("evidence")
    outside = {i for i,_ in _unquoted_characters(text)}
    if (proof_rows != [{"raw":part,"span":[lo,hi]}] or not all(i in outside for i in range(lo,hi))):
        return None
    field = scene["fields"].get(f"subjects.{owner}.appearance", {})
    if not _active_author_field(field):
        return None
    if not any(r.get("owner") == owner and r.get("predicate") == "identity.gender" and r.get("source_kind") == "author"
               and r.get("polarity") == "affirmed" and r.get("modality") == "asserted"
               and (span := _span(text,r)) and lo+identity[0] <= span[0] < span[1] <= lo+identity[1]
               and candidate_value_matches({**r,"axis":"identity.gender","canonical":r["value"]},field) for r in facts):
        return None
    return len(actual)


def _verified_roster_binding(text, obs):
    """Check source roster, explicit request, and applied appearance independently.

    This is a separate probe; it is never an original plan fact or ready proof.
    The accepted rows and exclusive axes exist only for the explicit binding
    chosen by this fixture and must exactly agree with the original entities.
    """
    from ds.intent_planner import _entity_scope, _gender_evidence
    from ds.semantic_domains import pieces
    from ds.semantic_facts import candidate_value_matches
    from ds.core.literal_text import _unquoted_characters
    probe = obs.get("binding_probe")
    if obs.get("strict_admission") != "plan_only" or not isinstance(probe,dict) or probe.get("source") != "public_plan_then_apply_plan":
        return [], set()
    request, scene = probe.get("request"), probe.get("scene")
    if (not isinstance(request,dict) or request.get("text") != text or not isinstance(scene,dict)
            or scene.get("goal") != text or scene.get("profile") != "portrait"):
        return [],set()
    actors, bindings = request.get("subjects"), request.get("subject_bindings")
    if (not isinstance(actors,list) or not all(isinstance(a,str) and a for a in actors) or len(set(actors)) != len(actors)
            or len(actors) < 2 or not isinstance(bindings,dict) or list(sorted(bindings.values(),key=str)) != sorted(actors)
            or len(actors) != obs.get("live_subject_count") or set(actors) != _subject_ids(scene)):
        return [],set()
    outside = {i for i,_ in _unquoted_characters(text)}
    roster = {}
    for part,lo,_ in pieces(text):
        scope = _entity_scope(part)
        if scope.ambiguous or scope.represented:
            continue
        for start,end in scope.live_roster:
            if not all(i in outside for i in range(lo+start,lo+end)):
                continue
            raw = part[start:end]
            gender = _gender_evidence(raw)
            if gender:
                roster[f"entity:{lo+start}"] = ({"raw":raw,"span":[lo+start,lo+end]},gender[1],
                    (lo+start+gender[0].start(),lo+start+gender[0].end()))
    if set(roster) != set(bindings):
        return [],set()
    originals = obs.get("unprojected_source_facts")
    rows = probe.get("facts")
    if not isinstance(originals,list) or not isinstance(rows,list) or len(rows) != len(actors):
        return [],set()
    source = {}
    for row in originals:
        if not isinstance(row,dict) or row.get("axis") != "identity.gender" or row.get("binding") != "unbound_source_entity":
            continue
        key = row.get("owner")
        if (not isinstance(key,str) or key not in roster or key in source or row.get("entity") != roster[key][0]
                or row.get("canonical") != roster[key][1] or row.get("polarity") != "affirmed" or row.get("modality") != "asserted"
                or not str(row.get("source","")).startswith("intent:") or not (span := _span(text,row))
                or span != roster[key][2]):
            return [],set()
        source[key] = row
    if set(source) != set(roster):
        return [],set()
    accepted = []
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("entity"),dict) or not _span(text,row["entity"]):
            return [],set()
        key = f"entity:{row['entity']['span'][0]}"
        owner = bindings.get(key)
        original = source.get(key)
        path = f"subjects.{owner}.appearance"
        field = scene["fields"].get(path,{})
        if (owner is None or original is None or row.get("owner") != owner or row.get("binding") != "scene_bound"
                or row.get("path") != path or any(row.get(k) != original.get(k) for k in ("axis","canonical","entity","raw","span","polarity","modality"))
                or not str(row.get("source","")).startswith("intent:") or not _active_author_field(field) or not candidate_value_matches(row,field)):
            return [],set()
        accepted.append({"owner": owner, "predicate": "identity.gender", "value": row["canonical"],
                         "raw":row["raw"], "span":row["span"], "source_kind":"author", "polarity":"affirmed", "modality":"asserted"})
    if {r["owner"] for r in accepted} != set(actors):
        return [],set()
    return accepted, {(a,"identity.gender") for a in actors}


def _verified_named_wardrobe(text,proof,facts,admission):
    from ds.semantic_domains import garment_atoms,named_garment
    from ds.semantic_facts import candidate_value_matches
    owner, axis, field = proof.get("owner"),proof.get("predicate"),proof.get("field")
    if (admission != "ready" or proof.get("complete") is not True or axis not in ("wardrobe.color","wardrobe.garment")
            or proof.get("path") != f"subjects.{owner}.clothing" or not isinstance(field,dict)
            or field.get("status") not in ("specified","inherited","variable") or not str(field.get("source","")).startswith("intent:")):
        return False
    garments = garment_atoms(field.get("value"))
    if len(garments) != 1 or not (garment := named_garment(garments[0][0])) or garment.color is None:
        return False
    value = garment.color if axis == "wardrobe.color" else garment.kind
    rows = [r for r in facts if r.get("owner") == owner and r.get("predicate") == axis]
    witnesses = proof.get("evidence")
    return (proof.get("value") == value and bool(rows) and isinstance(witnesses,list)
            and all(r.get("value") == value and r.get("source_kind") == "author" and r.get("polarity") == "affirmed"
                    and r.get("modality") == "asserted" and _unquoted_span(text,r) is not None
                    and candidate_value_matches({**r,"axis":axis,"canonical":r["value"],"path":proof["path"]},field) for r in rows)
            and all(isinstance(w,dict) and _span(text,w) is not None for w in witnesses)
            and {(w["raw"],tuple(w["span"])) for w in witnesses} == {(r["raw"],tuple(r["span"])) for r in rows})


def _active_author_field(field):
    return (isinstance(field,dict) and field.get("status") in ("specified","inherited","variable")
            and str(field.get("source","")).startswith("intent:"))


def _verified_scoped_absences(text,obs,facts):
    """Only exact claimed values, not completeness of unrelated color/object axes."""
    from ds.semantic_domains import pieces, wardrobe_color_exclusion, background_anchor
    from ds.semantic_facts import candidate_value_matches
    scene = obs.get("scoped_projection")
    if (obs.get("strict_admission") != "ready" or not isinstance(scene,dict) or scene.get("goal") != text
            or scene.get("profile") != "portrait" or len(_subject_ids(scene)) != 1):
        return set()
    fields = scene["fields"]
    owner = next(iter(_subject_ids(scene)))
    negative, depth = fields.get("negative"),fields.get("depth")
    if not _active_author_field(negative) or not _active_author_field(depth):
        return set()
    # The exact negative field is understood throughout: no possible background
    # exclusion is hidden in another, unrecognized clause.
    neg_parts = list(pieces(negative.get("value")))
    if not neg_parts or any(wardrobe_color_exclusion(part) is None for part,_,_ in neg_parts):
        return set()
    expected = {(part,wardrobe_color_exclusion(part)) for part,_,_ in neg_parts}
    rows = [r for r in facts if r.get("owner")==owner and r.get("predicate")=="wardrobe.color" and r.get("polarity")=="negative"
            and r.get("modality")=="asserted" and r.get("source_kind")=="author"]
    if (expected != {(r.get("raw"),r.get("value")) for r in rows}
            or not all(_unquoted_span(text,r) and candidate_value_matches({**r,"axis":"wardrobe.color","canonical":r["value"]},negative) for r in rows)):
        return set()
    result = set()
    # A specified garment that cannot be independently audited is not proof of
    # color absence; leave that case unmeasured rather than interpreting default.
    clothing = fields.get(f"subjects.{owner}.clothing")
    if not clothing or (isinstance(clothing,dict) and clothing.get("status")=="unknown" and clothing.get("value") is None):
        result |= {(owner,"wardrobe.color",color) for _,color in expected}
    retained = [r for r in facts if r.get("owner")=="background" and r.get("predicate")=="object" and r.get("polarity")=="affirmed"
                and r.get("modality")=="asserted" and r.get("source_kind")=="author"]
    for r in retained:
        if (_unquoted_span(text,r) and background_anchor(r["raw"])==r["value"]
                and candidate_value_matches({**r,"axis":"object","canonical":r["value"]},depth)):
            result.add(("background","exclude",r["value"]))
    return result


def _verified_conditional_absences(text,obs):
    """The actual pending review did not apply either known conditional arm."""
    from ds.author_facts import conditional_arms
    from ds.semantic_domains import conditional_actor_atoms
    scene = obs.get("conditional_projection")
    if (obs.get("strict_admission") != "confirmation" or not isinstance(scene,dict) or scene.get("goal") != text
            or scene.get("profile") != "portrait" or len(_subject_ids(scene)) != 1):
        return set()
    owner = next(iter(_subject_ids(scene)))
    fields = scene["fields"]
    provenance = scene.get("provenance")
    review = provenance.get("intent_review") if isinstance(provenance,dict) else None
    if (not isinstance(review,dict) or review.get("state") != "pending" or review.get("goal") != text
            or not isinstance(review.get("questions"),list)):
        return set()
    gesture = fields.get(f"subjects.{owner}.hand_gesture")
    if gesture and (not isinstance(gesture,dict) or gesture.get("status") != "unknown" or gesture.get("value") is not None):
        return set()
    rows = obs.get("unprojected_source_facts")
    if not isinstance(rows,list):
        return set()
    arms = [r for r in rows if isinstance(r,dict) and r.get("binding")=="condition_pending"]
    if not arms:
        return set()
    scopes = {}
    observed = set()
    for r in arms:
        relation = r.get("relation")
        if (not isinstance(relation,dict) or r.get("modality")!="conditional" or r.get("polarity")!="affirmed"
                or r.get("owner")!=owner or r.get("path")!=f"subjects.{owner}.hand_gesture"
                or r.get("axis") not in ("hand.hold","hands.state") or not str(r.get("source","")).startswith("intent:")):
            return set()
        scope_span = relation.get("scope_span")
        if (not isinstance(scope_span,list) or len(scope_span)!=2 or any(type(i) is not int for i in scope_span)
                or not 0 <= scope_span[0] < scope_span[1] <= len(text)):
            return set()
        lo,hi=scope_span
        scope=text[lo:hi]
        if not _unquoted_span(text,{"raw":scope,"span":scope_span}):
            return set()
        parsed=conditional_arms(scope)
        if (not parsed or not parsed["else"] or not any(scope in question for question in review.get("questions",[]) if isinstance(question,str))):
            return set()
        branch=relation.get("branch")
        cond_lo,cond_hi=parsed.span("condition")
        if (branch not in ("then","else") or relation.get("condition_raw")!=parsed["condition"]
                or relation.get("condition_span")!=[lo+cond_lo,lo+cond_hi] or not _span(text,r)):
            return set()
        scopes[(lo,hi)] = parsed
        if not isinstance(r.get("canonical"),str):
            return set()
        observed.add((lo,hi,branch,r["axis"],r["canonical"],tuple(r["span"])))
    # Reparse *all* arms independently and compare each exact value and span;
    # a dropped arm or forged branch cannot support absence.
    expected=set()
    for (lo,hi),parsed in scopes.items():
        for branch in ("then","else"):
            atoms=conditional_actor_atoms(parsed[branch])
            if not atoms or any(axis not in ("hand.hold","hands.state") or not isinstance(value,str) for axis,value,_,_ in atoms):
                return set()
            offset=lo+parsed.start(branch)
            expected |= {(lo,hi,branch,axis,value,(offset+a,offset+b)) for axis,value,a,b in atoms}
    if expected != observed:
        return set()
    return {(owner,axis,value) for _,_,_,axis,value,_ in expected}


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
                    else _verified_named_wardrobe(text,r,facts,obs.get("strict_admission")) if r.get("basis")=="actual_named_wardrobe_field"
                    else _verified_scalar_coverage(text,r,facts))}
    valid_fact_collection = (isinstance(fact_rows,list) and len(facts)==len(fact_rows)
                             and all(_assertion_shape(row) for row in facts))
    covered = covered if valid_fact_collection else set()
    # A contradictory author brief must preserve what was asserted while
    # staying blocked. Source-only witnesses never satisfy a ready oracle.
    source_only=obs.get("source_assertions",[])
    required_rows=facts
    if expected["strict_admission"] in ("not_ready","blocked") and obs.get("strict_admission") in ("blocked","confirmation"):
        if isinstance(source_only,list):
            required_rows=facts+[r for r in source_only if isinstance(r,dict) and _assertion_shape(r) and _source_endpoint_matches(text,r)]
    bound_rows = []
    if valid_fact_collection and expected["strict_admission"] == "plan_only":
        bound_rows, bound_coverage = _verified_roster_binding(text,obs)
        required_rows = required_rows + bound_rows
        covered |= bound_coverage
    topology_count = _explicit_singleton_count(text,obs,facts) if valid_fact_collection else None
    scoped_absences = _verified_scoped_absences(text,obs,facts) if valid_fact_collection else set()
    conditional_absences = _verified_conditional_absences(text,obs) if valid_fact_collection else set()
    blocked_hand_absences = (_verified_blocked_hand_absences(text,obs,facts) if valid_fact_collection
                            and expected["strict_admission"] in ("blocked","not_ready") else set())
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
                             ("exact author witness after explicit binding probe" if any(r in bound_rows for r in matches) else "exact author witness") if matches else "required author fact missing or ungrounded"))
    for claim in expected["forbidden"]:
        if any(_matches(row, claim) for row in required_rows):
            checks.append(_check("forbidden", "fail", claim, "forbidden assertion observed"))
        elif (claim["owner"] == "frame" and claim["predicate"] == "live_subject_count" and topology_count is not None
              and claim.get("polarity","affirmed") == "affirmed"):
            checks.append(_check("forbidden", "fail" if _same_value(topology_count,claim["value"]) else "pass", claim,
                                 "actual delivered singleton topology"))
        elif (claim.get("polarity","affirmed") == "affirmed" and isinstance(claim["value"],str)
              and (claim["owner"],claim["predicate"],claim["value"]) in scoped_absences):
            checks.append(_check("forbidden","pass",claim,"exact scoped negative/retained current field"))
        elif (claim.get("polarity","affirmed") == "affirmed" and isinstance(claim["value"],str)
              and (claim["owner"],claim["predicate"],claim["value"]) in conditional_absences):
            checks.append(_check("forbidden","pass",claim,"verified conditional arm not applied in pending review"))
        elif (claim.get("polarity","affirmed") == "affirmed" and isinstance(claim["value"],str)
              and (claim["owner"],claim["predicate"],claim["value"]) in blocked_hand_absences):
            checks.append(_check("forbidden","pass",claim,"exact opposite-hand absence in rejected contact conflict; no candidate delivered"))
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
    from ds.core.json_input import strict_json_loads
    try:
        raw = MANIFEST.read_bytes()
        digest = sha256(raw).hexdigest()
        if digest != FROZEN_SHA256:
            raise ValueError("frozen development oracle changed")
        supplied = strict_json_loads(args.observations.read_text(encoding="utf-8"))
        if not isinstance(supplied, dict) or supplied.get("manifest_sha256") != digest:
            raise ValueError("observations do not identify the frozen oracle")
        report = evaluate_manifest(json.loads(raw), supplied.get("observations"))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False))
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
