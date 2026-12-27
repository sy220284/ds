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


def dimension_coverage(scene: Mapping[str, Any], required: list[str], missing: list[str], *,
                       visible_scene: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate each advertised dimension against validated actual source.

    Exact values/locks remain in SceneSpec; the ledger only points to them.
    Visibility is the existing frame projection, not an interpretation of
    pixels or an inferred crop from arbitrary text.
    """
    from .actor_applicability import scene_actor_ids, stored_actor_path
    from .core.scene_contract import _SUBJECT_ATTRS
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
