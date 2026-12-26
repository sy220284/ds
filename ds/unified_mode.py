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


def dimension_coverage(scene: Mapping[str, Any], required: list[str], missing: list[str]) -> dict[str, Any]:
    """Evaluate each advertised dimension against validated actual source.

    Exact values/locks remain in SceneSpec; the ledger only points to them.
    Visibility is the existing frame projection, not an interpretation of
    pixels or an inferred crop from arbitrary text.
    """
    from .actor_applicability import scene_actor_ids, stored_actor_path
    from .core.scene_contract import _SUBJECT_ATTRS
    from .dimensions import ASSET_DIMENSIONS
    from .frame_visibility import field_frame_visible, project_frame

    fields = scene["fields"]
    visible, _ = project_frame(scene)
    shown_fields = visible["fields"]
    actors = sorted(scene_actor_ids(scene))
    required_set, missing_set = set(required), set(missing)
    rows = []
    for axis, label in ASSET_DIMENSIONS.items():
        if axis == "preset":
            rows.append({"dimension": axis, "label": label, "state": "container",
                         "reason": "selection_container_not_visual_field", "records": []})
            continue
        subject_axis = axis == "subject.interaction" or (axis in _SUBJECT_ATTRS and axis != "interaction")
        if subject_axis:
            if not actors:
                needs_owner = scene["profile"] == "portrait"
                rows.append({"dimension": axis, "label": label,
                             "state": "conditional" if needs_owner else "not_applicable",
                             "reason": "subject_identity_required" if needs_owner else "no_declared_person",
                             "records": []})
                continue
            attr = "interaction" if axis == "subject.interaction" else axis
            paths = [stored_actor_path(fields, f"subjects.{actor}.{attr}") for actor in actors]
        else:
            paths = [axis]
        records = []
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
            elif axis == "product" and scene["profile"] != "product" and status == "absent":
                state, reason = "conditional", "no_declared_product_field"
            else:
                # No guessing from a bare quantity, profile or missing field.
                state, reason = "unknown", "not_declared"
            records.append({"path": path, "status": status, "state": state, "reason": reason,
                            "source": entry.get("source"), "locked": entry.get("locked", False),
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
