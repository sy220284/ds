"""Run the frozen overhaul development witnesses on the real offline parser.

This adapter deliberately exposes only what the v1 partial semantic projection
actually proves, without making up coverage or relations. It generates a
descriptive baseline; use quality_semantic_gate.py to check the designated
assertions. The existing independent holdout is never read here.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ds.create import create_portraits
from ds.intent_planner import plan_intent, PlanError
from ds.workflow import WorkflowError
from tools.quality_semantic_gate import MANIFEST, FROZEN_SHA256, evaluate_manifest
from tools.quality_semantic_facts import _resolved_subject_count

TRACKED = {
    "ds.composition_policy": {"classify_scene", "rank_candidates"},
    "ds.scene_visual_effects": {"scene_visual_evidence", "context_for"},
    "ds.shot_options": {"_candidate", "shot_options"},
    "ds.validation.scene_validation": {"_assess", "validate_scene"},
    "ds.frame_visibility": {"project_frame"},
    "ds.visual_director": {"build_visual_director"},
}
PERFORMANCE_CASES = (
    "女生在车站", "女生在花园", "女生在唱片店", "女生在玻璃温室",
    "女生在海边灯塔旁，全身，人物为主",
    "女生在街边，全身，9:16，人物占画面高度的75%",
)


def legacy_observation(case: dict, plan: dict, *, strict_admission: str) -> dict:
    """Copy existing canonical typed v1 atom evidence only; never mark coverage."""
    text = case["brief"]
    ir = plan.get("semantic_facts")
    rows = ir.get("facts", []) if isinstance(ir, dict) and ir.get("schema_version") == "ds-semantic-facts-v1" else []
    def observation_rows(rows):
        facts=[]
        for row in rows if isinstance(rows,list) else []:
            if not isinstance(row, dict) or "canonical" not in row:
                continue
            if not all(isinstance(row.get(k), str) and row[k]
                       for k in ("owner", "axis", "raw", "source", "polarity", "modality")):
                continue
            # Copy the exact v1 predicate, not a guessed relation or a new owner.
            # With incomplete v1 projection the gate must leave absence unmeasured.
            fact = {"owner": row["owner"], "predicate": row["axis"],
                          "value": row["canonical"], "raw": row["raw"], "span": row.get("span"),
                          "polarity": row["polarity"], "modality": row["modality"],
                          "source_kind": "author" if row["source"].startswith("intent:") else "unknown"}
            relation = row.get("relation")
            if isinstance(relation,dict) and isinstance(relation.get("object_role"),str):
                fact["object_role"] = relation["object_role"]
            facts.append(fact)
        return facts
    facts=observation_rows(rows)
    pending=ir.get("unprojected_facts",[]) if isinstance(ir,dict) else []
    source_assertions=observation_rows([r for r in pending if r.get("binding")=="projection_unavailable"
        and r.get("modality")=="asserted" and r.get("axis") in ("contact.support","hold","contact.pinch","contact.touch")])
    count = _resolved_subject_count(plan)
    return {"id": case["id"], "brief": text, "live_subject_count": count,
            "strict_admission": strict_admission, "facts": facts, "covered": [], "source_assertions":source_assertions,
            "unprojected_source_facts": ir.get("unprojected_facts", []) if isinstance(ir,dict) else [],
            "scope": "legacy_v1_partial_typed_projection_and_reported_count"}


def verified_exclusive_coverage(plan: dict, scene: dict, layout_facts: list[dict]) -> list[dict]:
    """Only certify an exclusive *current* field checked against delivery.

    An absence in the partial author graph is never coverage. Conditions,
    multi-valued fields and unknown values stay outside this narrow contract.
    """
    from ds.semantic_facts import candidate_value_matches
    graph=plan.get("semantic_facts",{})
    if plan.get("questions") or plan.get("conflicts"):
        return []
    facts=graph.get("facts",[])+layout_facts
    pending=graph.get("unprojected_facts",[])
    fields=scene.get("fields",{})
    axes={"camera.height","camera.pitch","identity.gender","figure.frame_height"}
    result=[]
    for owner,axis in sorted({(r["owner"],r["axis"]) for r in facts if r["axis"] in axes}):
        rows=[r for r in facts if r["owner"]==owner and r["axis"]==axis]
        if (not rows or any(r["modality"]!="asserted" or r["polarity"]!="affirmed" or r["canonical"]!=rows[0]["canonical"] for r in rows)
                or any(r.get("owner")==owner and r.get("axis")==axis and r.get("modality")=="asserted" for r in pending
                       if r.get("binding")!="layout_pending")):
            continue
        path=rows[0].get("path")
        field=fields.get(path,{})
        if field.get("status") not in ("specified","inherited","variable"):
            continue
        if axis=="figure.frame_height":
            if any(r.get("binding")!="layout_verified" for r in rows):
                continue
            basis="actual_full_figure_layout"
        else:
            if not str(field.get("source","")).startswith("intent:") or not all(candidate_value_matches(r,field) for r in rows):
                continue
            basis="actual_exclusive_field"
        result.append({"owner":owner,"predicate":axis,"complete":True,"basis":basis,
                       "path":path,"field":field,"value":rows[0]["canonical"],
                       "evidence":[{"raw":r["raw"],"span":r["span"]} for r in rows]})
    return result


def verified_primary_contact_coverage(plan: dict, scene: dict) -> list[dict]:
    """Certify only a complete, exactly parsed current hand field."""
    from ds.semantic_domains import pieces, hand_endpoint_atoms
    from ds.semantic_facts import candidate_value_matches
    from ds.body_contacts import literal_primary_hand_conflicts
    if plan.get("questions") or plan.get("conflicts"):
        return []
    facts=plan.get("semantic_facts",{}).get("facts",[])
    result=[]
    for path,field in scene.get("fields",{}).items():
        if (not path.startswith("subjects.") or not path.endswith(".hand_gesture")
                or not str(field.get("source","")).startswith("intent:") or not isinstance(field.get("value"),str)):
            continue
        parts=list(pieces(field["value"]))
        if not parts or any(not hand_endpoint_atoms(part) for part,_,_ in parts):
            continue
        actor=path.split(".")[1]
        rows=[r for r in facts if r.get("path")==path and r["axis"] in ("contact.support","hold","contact.pinch","contact.touch")]
        actual={(f"{actor}.{side}_hand",axis,value,role,part)
                for part,_,_ in parts for side,axis,value,role,_ in hand_endpoint_atoms(part)}
        observed={(r["owner"],r["axis"],r["canonical"],r["relation"]["object_role"],r["raw"]) for r in rows}
        if actual!=observed or not all(candidate_value_matches(r,field) for r in rows) or literal_primary_hand_conflicts(scene["fields"],"",[f"subjects.{actor}."]):
            continue
        for owner in sorted({r["owner"] for r in rows}):
            for axis in ("contact.support","hold"):
                result.append({"owner":owner,"predicate":axis,"complete":True,"basis":"actual_primary_contact_field",
                               "path":path,"field":field,
                               "evidence":[{"raw":r["raw"],"span":r["span"]} for r in rows]})
    return result


def verified_light_source_coverage(plan: dict, scene: dict) -> list[dict]:
    """A named direct source with an explicit ONLY receiver is exclusive.

    Reflected fill is independent; incomplete or unrecognized light clauses
    do not certify coverage.
    """
    from ds.portrait_cues import scoped_source_receivers,source_receiver_values
    from ds.semantic_domains import pieces
    from ds.semantic_facts import candidate_value_matches
    from ds.intent_planner import _owners
    if plan.get("questions") or plan.get("conflicts"):
        return []
    field=scene.get("fields",{}).get("light",{})
    value=field.get("value")
    if not isinstance(value,str) or not str(field.get("source","")).startswith("intent:"):
        return []
    actors=_owners(scene)
    actor=actors[0] if len(actors)==1 else None
    relations=scoped_source_receivers(value,joined_field=True)
    if not relations or len(relations)!=len(list(pieces(value))):
        return []
    facts=plan.get("semantic_facts",{}).get("facts",[])
    result=[]
    for source in sorted({r["source_id"] for r in relations if r["mode"]=="direct" and r["only"] and not r["negative"]}):
        current=[r for r in relations if r["source_id"]==source and r["mode"]=="direct"]
        actual={(r["raw"],source_receiver_values(r,actor),"negative" if r["negative"] else "affirmed") for r in current}
        rows=[r for r in facts if r["owner"]==source and r["axis"]=="direct.receiver"]
        observed={(r["raw"],(r["owner"],r["axis"],r["canonical"],r["relation"]["object_role"]),r["polarity"]) for r in rows}
        if actual!=observed or not all(candidate_value_matches(r,field) for r in rows):
            continue
        if len({r["receiver_key"] for r in current if not r["negative"]})!=1:
            continue
        result.append({"owner":source,"predicate":"direct.receiver","complete":True,"basis":"actual_exclusive_light_source",
                       "path":"light","field":field,"actor":actor,
                       "evidence":[{"raw":r["raw"],"span":r["span"]} for r in rows]})
    return result


def observe_case(case: dict) -> dict:
    text = case["brief"]
    plan = plan_intent({"text": text}, _include_choices=False)
    constraints = plan.get("constraints", {})
    admission = "blocked"
    error = None
    layout_facts = []
    coverage = []
    if constraints.get("profile") == "portrait" and constraints.get("subject_count") == 1:
        try:
            result = create_portraits(text, count=1)
            status = result.get("delivery_status")
            if status == "ready" and result.get("options"):
                admission = "ready"
                option=result["options"][0]
                layout_facts = option.get("layout_facts",[])
                coverage=verified_exclusive_coverage(plan,option["scene"],layout_facts)+verified_primary_contact_coverage(plan,option["scene"])+verified_light_source_coverage(plan,option["scene"])
                # Recheck newly admitted endpoint atoms against actual
                # delivered fields, not merely a plan's possible scene.
                from copy import deepcopy
                from ds.semantic_facts import candidate_value_matches
                plan=deepcopy(plan)
                plan["semantic_facts"]["facts"]=[r for r in plan["semantic_facts"]["facts"]
                    if r["axis"] not in ("contact.support","hold","contact.pinch","contact.touch","direct.receiver","indirect.receiver")
                    or candidate_value_matches(r,option["scene"]["fields"].get(r["path"],{}))]
            elif status == "needs_confirmation":
                admission = "confirmation"
        except (WorkflowError, PlanError) as exc:
            error = exc.code
    elif _resolved_subject_count(plan) is None and not plan.get("conflicts"):
        admission = "confirmation"
    elif plan.get("candidates") and not plan.get("conflicts"):
        admission = "plan_only"
    # Only delivered candidate layout facts qualify, never unbound source rows.
    if layout_facts:
        from copy import deepcopy
        plan = deepcopy(plan)
        plan["semantic_facts"]["facts"].extend(layout_facts)
        admitted = {(r["axis"],tuple(r["span"])) for r in layout_facts}
        plan["semantic_facts"]["unprojected_facts"] = [
            r for r in plan["semantic_facts"]["unprojected_facts"]
            if (r["axis"],tuple(r["span"])) not in admitted]
    obs = legacy_observation(case, plan, strict_admission=admission)
    obs["covered"] = coverage
    obs["reported_questions"] = plan.get("questions", [])
    obs["reported_conflicts"] = plan.get("conflicts", [])
    obs["create_error"] = error
    return obs


def performance_case(text: str, *, count: int = 3) -> dict:
    """Measure actual creation time separately from profiled call counts."""
    started = perf_counter()
    report = create_portraits(text, count=count)
    elapsed = perf_counter() - started
    counters = Counter({name: 0 for names in TRACKED.values() for name in names})

    def profile(frame: Any, event: str, _arg: Any) -> None:
        if event == "call":
            name = frame.f_code.co_name
            if name in counters and name in TRACKED.get(frame.f_globals.get("__name__"), ()):
                counters[name] += 1

    old = sys.getprofile()
    try:
        sys.setprofile(profile)
        create_portraits(text, count=count)
    finally:
        sys.setprofile(old)
    options = report.get("options", [])
    return {"brief": text, "requested_count": count, "candidate_count": len(options),
            "delivery_status": report.get("delivery_status"),
            "elapsed_ms": round(elapsed * 1000, 3), "call_counts": dict(counters),
            "serialized_bytes": len(json.dumps(report, ensure_ascii=False, separators=(",", ":")).encode()),
            "prompt_characters": [len(row.get("prompt", "")) for row in options],
            "backend_called": report.get("backend_called")}


def source_identity() -> dict:
    def git(*args):
        result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)
        return result.stdout.strip()
    return {"commit": git("rev-parse", "HEAD"), "ds_source_tree": git("rev-parse", "HEAD:ds"),
            "tree": git("rev-parse", "HEAD^{tree}"), "python": sys.version.split()[0],
            "production_worktree_clean": not bool(git("status", "--porcelain", "--", "ds"))}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--performance", action="store_true")
    args = parser.parse_args()
    raw = MANIFEST.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest != FROZEN_SHA256:
        parser.error("frozen development oracle changed")
    manifest = json.loads(raw)
    observations = [observe_case(case) for case in manifest["cases"]]
    assessment = evaluate_manifest(manifest, observations)
    report = {"scope": "descriptive_preflight_or_main_baseline_not_release_gate",
              "source": source_identity(), "manifest_sha256": digest,
              "observations": observations,
              "assessment": assessment,
              "performance": [performance_case(text) for text in PERFORMANCE_CASES] if args.performance else [],
              "image_quality": "not_inspected"}
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"source": report["source"], "denominator": assessment["denominator"],
                      "counts": assessment["counts"], "gate_exit_code": assessment["exit_code"],
                      "performance": report["performance"]}, ensure_ascii=False, indent=2))
    # Descriptive baseline completion is separate from the strict gate.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
