"""Canonical authoring policy and read-only inventory of scene dimensions.

The report is a decision/visibility ledger, not a second editable scene,
nor a claim that every catalog capability is needed in every frame.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Mapping

UNIFIED = "unified"


def is_new_mode(value: object) -> bool:
    """Legacy option spellings remain accepted as aliases for new requests."""
    return isinstance(value, str) and value in ("core", "professional", UNIFIED)


def draft_mode(brief: dict, *, historical: bool = False) -> Any:
    # A versioned saved SceneSpec has its own specific admission contract. A
    # fresh structured brief (including an explicit legacy option spelling)
    # takes the same policy as a new conversational brief.
    # A declared roster belongs to the draft-brief schema, not SceneSpec.
    # A saved scene may be reopened with prepare, so prepare alone does not
    # establish fresh authorship.
    persisted = "schema_version" in brief and "subjects" not in brief
    if historical or persisted:
        return brief.get("detail_level", "professional")
    return UNIFIED if "detail_level" not in brief or is_new_mode(brief["detail_level"]) else brief["detail_level"]


def _derived_visual_sources(scene: Mapping[str, Any], visible: Mapping[str, Any]) -> dict[str, list[str]]:
    """Visible authored values carried by structured identity/wardrobe, not fields.

    Reuse the actual wardrobe evidence resolver and the already projected cast.
    This includes optional axes that strict admission does not need to derive.
    A person's wardrobe cannot establish a product's material or texture.
    """
    from .actor_applicability import stored_actor_path
    from .identity_contract import _cast, _detail
    from .wardrobe_facts import wardrobe_coverage

    fields = scene["fields"]
    sources = wardrobe_coverage(scene)
    if scene["profile"] == "product":
        sources.pop("material", None)
        sources.pop("texture", None)
    for owner, cast in _cast(visible).items():
        if not isinstance(cast, dict):
            continue
        appearance = stored_actor_path(fields, f"subjects.{owner}.appearance")
        hair = stored_actor_path(fields, f"subjects.{owner}.hair")
        for feature in ("face", "body"):
            if _detail(cast.get(feature)):
                sources.setdefault(appearance, []).append(f"production.cast.{owner}.{feature}")
        if _detail(cast.get("hair")):
            sources.setdefault(hair, []).append(f"production.cast.{owner}.hair")
    return sources


def _subject_axis(axis: str) -> bool:
    from .core.scene_contract import _SUBJECT_ATTRS
    return axis == "subject.interaction" or (axis in _SUBJECT_ATTRS and axis != "interaction")


def _dimension_paths(fields, actors, axis):
    from .actor_applicability import stored_actor_path
    if _subject_axis(axis):
        attr = "interaction" if axis == "subject.interaction" else axis
        return [stored_actor_path(fields, f"subjects.{actor}.{attr}") for actor in actors]
    return [axis]


def dimension_coverage(scene: Mapping[str, Any], required: list[str], missing: list[str], *,
                       visible_scene: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate each advertised dimension against validated actual source.

    Exact values/locks remain in SceneSpec; the ledger only points to them.
    Visibility is the existing frame projection, not an interpretation of
    pixels or an inferred crop from arbitrary text.
    """
    from .actor_applicability import scene_actor_ids
    from .dimensions import ASSET_DIMENSIONS
    from .frame_visibility import field_frame_visible, project_frame
    from .visual_locks import field_lock_owner

    fields = scene["fields"]
    visible = visible_scene if visible_scene is not None else project_frame(scene)[0]
    shown_fields = visible["fields"]
    derived = _derived_visual_sources(scene, visible)
    actors = sorted(scene_actor_ids(dict(scene)))
    required_set, missing_set = set(required), set(missing)
    rows: list[dict[str, Any]] = []
    for axis, label in ASSET_DIMENSIONS.items():
        if axis == "preset":
            rows.append({"dimension": axis, "label": label, "state": "container",
                         "reason": "selection_container_not_visual_field", "records": []})
            continue
        if _subject_axis(axis) and not actors:
            needs_owner = scene["profile"] == "portrait"
            rows.append({"dimension": axis, "label": label,
                         "state": "conditional" if needs_owner else "not_applicable",
                         "reason": "subject_identity_required" if needs_owner else "no_declared_person",
                         "records": []})
            continue
        paths = _dimension_paths(fields, actors, axis)
        records: list[dict[str, Any]] = []
        for path in paths:
            entry = fields.get(path, {})
            projected = shown_fields.get(path, {})
            status = entry.get("status", "absent")
            if status == "not_applicable":
                state, reason = "not_applicable", "explicit_not_applicable"
            elif not field_frame_visible(scene, path) or (
                    status in ("specified", "inherited", "variable") and
                    projected.get("status") == "not_applicable"):
                state, reason = "out_of_frame", "declared_projection_scope"
            elif status in ("specified", "inherited", "variable"):
                state, reason = "active", "declared_active_field"
            elif path in missing_set:
                state, reason = "pending", "admission_requirement_unresolved"
            elif path in derived:
                state, reason = "active", "visible_derived_field"
            elif axis == "product" and scene["profile"] != "product" and status == "absent":
                state, reason = "conditional", "no_declared_product_field"
            else:
                # No guessing from a bare quantity, profile or missing field.
                state, reason = "unknown", "not_declared"
            lock_owner = field_lock_owner(dict(scene), path)
            records.append({"path": path, "status": status, "state": state, "reason": reason,
                            "source": entry.get("source"), "locked": bool(lock_owner or entry.get("locked", False)),
                            **({"lock_owner": lock_owner} if lock_owner and lock_owner != path else {}),
                            **({"derived_from": derived[path]} if reason == "visible_derived_field" else {}),
                            "admission_required": path in required_set,
                            "missing_required": path in missing_set})
        states = {r["state"] for r in records}
        state = next(iter(states)) if len(states) == 1 else "mixed"
        rows.append({"dimension": axis, "label": label, "state": state,
                     "reason": records[0]["reason"] if len(records) == 1 else "per_actor_records",
                     "records": records})
    return {"scope": "advertised_field_dimensions_not_image_verification",
            "policy": UNIFIED,
            **({"admission_policy": scene.get("detail_level", "professional")}
               if scene.get("detail_level") != UNIFIED else {}),
            "evaluated": len(rows), "counts": dict(sorted(Counter(
                r["state"] for r in rows).items())), "dimensions": rows}

# Candidate reports need every evaluated state, but not 91 identical-structure
# audit rows per option. Keep the complete decision ledger in the compiler;
# group states and retain sparse exact exception records only at create.
_CANDIDATE_LEDGER_ENCODING = "grouped-dimension-states-v1"


def _absent_unknown_row(scene, actors, axis, label):
    """The one reconstructible omitted row: entirely absent field(s)."""
    if axis == "preset" or (_subject_axis(axis) and not actors):
        return None
    paths = _dimension_paths(scene["fields"], actors, axis)
    records = [{"path": path, "status": "absent", "state": "unknown",
                "reason": "not_declared", "source": None, "locked": False,
                "admission_required": False, "missing_required": False}
               for path in paths]
    return {"dimension": axis, "label": label, "state": "unknown",
            "reason": records[0]["reason"] if len(records) == 1 else "per_actor_records",
            "records": records}


def _coverage_source_digest(scene: Mapping[str, Any]) -> str:
    from .flow_contract import scene_digest
    # Intent-review acknowledgement changes provenance, not evaluated
    # visual fields, locks, geometry, or actor ownership.
    return scene_digest({key: value for key, value in scene.items() if key != "provenance"})


def compact_candidate_dimension_coverage(ledger: Mapping[str, Any],
                                         scene: Mapping[str, Any]) -> dict[str, Any]:
    """Lossless grouping of an actually evaluated candidate ledger.

    No missing, required, locked, derived, explicit unknown, conditional or
    mixed record is removed. The full audit can be reconstructed against the
    same chosen scene/catalog, or recomputed by the ordinary strict compiler.
    """
    from copy import deepcopy
    from .actor_applicability import scene_actor_ids
    from .dimensions import ASSET_DIMENSIONS
    from .flow_contract import scene_digest
    actors = sorted(scene_actor_ids(dict(scene)))
    states: dict[str, list[str]] = {}
    details = {}
    for row in ledger["dimensions"]:
        axis, state = row["dimension"], row["state"]
        states.setdefault(state, []).append(axis)
        if row == _absent_unknown_row(scene, actors, axis, ASSET_DIMENSIONS[axis]):
            continue
        details[axis] = deepcopy({key: value for key, value in row.items()
                                  if key not in ("dimension", "label", "state")})
        # Keep an explicit label override if a future catalog supplies one.
        if row["label"] != ASSET_DIMENSIONS[axis]:
            details[axis]["label"] = row["label"]
    return {**deepcopy({key: value for key, value in ledger.items() if key != "dimensions"}),
            "encoding": _CANDIDATE_LEDGER_ENCODING,
            "coverage_source_sha256": _coverage_source_digest(scene),
            "coverage_sha256": scene_digest(dict(ledger)),
            "states": dict(sorted(states.items())), "details": details}


def expand_candidate_dimension_coverage(ledger: Mapping[str, Any],
                                         scene: Mapping[str, Any]) -> dict[str, Any]:
    """Rebuild the full machine audit, not an admission or validation result.

    Unknown data remains unknown. Reject an incomplete or ambiguous grouping
    rather than using it to silently infer absent states.
    """
    from copy import deepcopy
    from .actor_applicability import scene_actor_ids
    from .dimensions import ASSET_DIMENSIONS
    from .flow_contract import scene_digest
    states, details = ledger.get("states"), ledger.get("details")
    if (ledger.get("encoding") != _CANDIDATE_LEDGER_ENCODING
            or not isinstance(states, dict) or not isinstance(details, dict)
            or ledger.get("coverage_source_sha256") != _coverage_source_digest(scene)):
        raise ValueError("invalid grouped candidate dimension ledger")
    by_axis = {}
    actual_counts = {}
    for state, axes in states.items():
        if not isinstance(state, str) or not isinstance(axes, list) or not axes:
            raise ValueError("invalid dimension state group")
        actual_counts[state] = len(axes)
        for axis in axes:
            if not isinstance(axis, str) or axis not in ASSET_DIMENSIONS or axis in by_axis:
                raise ValueError("unknown or duplicated dimension")
            by_axis[axis] = state
    if (set(by_axis) != set(ASSET_DIMENSIONS) or set(details) - set(by_axis)
            or ledger.get("evaluated") != len(by_axis) or ledger.get("counts") != actual_counts):
        raise ValueError("incomplete or inconsistent candidate dimension ledger")
    actors = sorted(scene_actor_ids(dict(scene)))
    rows = []
    for axis, label in ASSET_DIMENSIONS.items():
        state = by_axis[axis]
        if axis not in details:
            row = _absent_unknown_row(scene, actors, axis, label)
            if state != "unknown" or row is None:
                raise ValueError("missing required dimension detail")
        else:
            detail = details[axis]
            if (not isinstance(detail, dict) or not isinstance(detail.get("reason"), str)
                    or not isinstance(detail.get("records"), list)
                    or {"dimension", "state"} & detail.keys()):
                raise ValueError("invalid dimension detail")
            row = {"dimension": axis, "label": label, "state": state, **deepcopy(detail)}
        rows.append(row)
    full = {**deepcopy({k: v for k, v in ledger.items()
                        if k not in ("encoding", "states", "details", "coverage_source_sha256", "coverage_sha256")}),
            "dimensions": rows}
    if scene_digest(full) != ledger.get("coverage_sha256"):
        raise ValueError("candidate dimension ledger integrity mismatch")
    return full
