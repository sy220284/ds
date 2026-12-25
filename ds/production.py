"""Coordinate authored portrait/production declarations without opening media."""

from __future__ import annotations

from .body_contacts import contact_hand_targets, explicit_empty_hand_path, object_contact_matches

from copy import deepcopy
import math
from typing import Any

from .workflow import WorkflowError

SECTIONS = ("cast", "reference_bindings", "blocking", "look", "capture", "delivery", "timeline", "reference_edits")
_BEAT_SECTIONS = frozenset(SECTIONS) - {"delivery", "reference_edits"}
_REVISION_SECTIONS = frozenset(SECTIONS) - {"cast"}


def production_schema() -> dict:
    from .onboarding import blocking_example
    from .action_stages import action_stage_schema
    from .body_contacts import body_contact_schema
    from .look_contract import look_schema
    from .timeline_contract import timeline_schema
    from .delivery_contract import delivery_schema
    from .reference_edit import reference_edit_schema

    return {
        "sections": list(SECTIONS),
        "beat_overrides": sorted(_BEAT_SECTIONS),
        "revision_overrides": sorted(_REVISION_SECTIONS),
        "cast": "subject ID -> {id,revision,label?,face?,body?,hair?,marks?,fixed?,approved_changes?}",
        "reference_bindings": "array of {ref_id,subject?,parts,regions?,priority?}; metadata only",
        "reference_edits": reference_edit_schema(),
        "blocking": "actors: typed support, contacts, action phase, gaze; objects: declared props and supports",
        "blocking_objects": {
            "kind": "prop | support", "label": "visible object or part name",
            "part_of?": "object:<parent-id>; optional explicit membership in another declared object; no self-reference or cycles",
        },
        "blocking_example": blocking_example(),
        "blocking_support": {"target": "object:<已声明支撑物ID>", "weight": "left | right | both"},
        "blocking_shared_holds": {
            "items": "{object: object:<prop-id>, grips: [{actor, hand: left|right, part: object:<part-id>}, ...]}",
            "participants": "exactly two distinct declared actors, one explicit hand each, two distinct declared parts",
            "ownership": "each part.part_of equals the shared object; each actor's blocking.hands[hand] equals their part",
            "scope": "optional authored contact contract; no force calculation or scene mutation",
        },
        "action_stages": action_stage_schema(),
        "body_contacts": body_contact_schema(),
        "capture": {
            "shutter_seconds": "positive finite reference exposure time in seconds",
            "iso": "optional positive integer exposure reference",
            "motion_intent": ["freeze", "motion_blur", "still"],
        },
        "timeline": timeline_schema(),
        "delivery": delivery_schema(),
        "look": look_schema(),
        "media_read": False,
        "mode": "authored_specification",
    }


def _issue(code: str, path: str, message: str, **details: Any) -> dict:
    return {"severity": "error", "code": code, "path": path, "message": message, **details}


def _map(value: Any) -> dict:
    return value if type(value) is dict else {}


def _production(scene: dict) -> dict:
    return _map(scene.get("production"))


def references_for_delivery(scene: dict) -> list:
    refs = scene.get("refs", [])
    if type(refs) is not list:
        return []
    bindings = _production(scene).get("reference_bindings")
    if type(bindings) is not list:
        return refs
    explicit = {
        x["ref_id"]: x["subject"] for x in bindings
        if type(x) is dict and type(x.get("ref_id")) is str and type(x.get("subject")) is str
    }
    return [{**x, "subject": explicit[x["id"]]}
            if type(x) is dict and "subject" not in x and type(x.get("id")) is str and x["id"] in explicit
            else x for x in refs]


def _cross_contracts(p: dict, *, scene: dict | None = None) -> list[dict]:
    """Connect the explicitly shared prop between staging and chronology."""
    from .action_stages import detached_stage_parts

    issues = []
    detached = detached_stage_parts(scene) if scene is not None else set()
    blocking = _map(p.get("blocking"))
    objects = _map(blocking.get("objects"))
    actors = _map(blocking.get("actors"))
    timeline = _map(p.get("timeline"))
    props = _map(timeline.get("props"))
    for prop_id, prop in sorted(props.items()):
        if prop_id not in objects or type(prop) is not dict:
            continue  # The optional timeline can track props that are off screen.
        holder = prop.get("holder")
        if "holder" in prop and holder is None and prop.get("state") in ("in_hand", "手持"):
            issues.append(_issue("PRODUCTION_HOLDER_CONTACT_CONFLICT", f"production.timeline.props.{prop_id}.holder",
                                 "道具已声明手持，但同时声明无人持有；请填写实际持有者。"))
            continue
        if (not isinstance(holder, str) or prop.get("state") not in ("in_hand", "手持")
                or holder not in actors):
            continue
        actor = _map(actors[holder])
        actor_path = f"production.blocking.actors.{holder}"
        hands = contact_hand_targets(actor)
        empty = explicit_empty_hand_path(actor, actor_path)
        if not hands and not empty:
            continue  # No hand evidence was authored. Do not guess how the prop is held.
        def matches(contact):
            return object_contact_matches(contact, f"object:{prop_id}", objects, detached=detached)
        other_hold = any(
            any(matches(contact) for contact in contact_hand_targets(_map(actor)).values())
            for ident, actor in actors.items() if ident != holder
        )
        if empty or (not any(matches(contact) for contact in hands.values()) and (other_hold or set(hands) >= {"left", "right"})):
            issues.append(_issue(
                "PRODUCTION_HOLDER_CONTACT_CONFLICT", f"production.timeline.props.{prop_id}.holder",
                "道具时序明确写当前人物手持，但手部关系与之冲突。",
                related_paths=[empty or actor_path + ".hands"],
            ))
    return issues


_MOTION = {"freeze": "定格主要动作", "motion_blur": "保留有意的运动拖影", "still": "静态成像"}


def _capture_issues(p: dict) -> list[dict]:
    if "capture" not in p:
        return []
    value = p["capture"]
    if type(value) is not dict or not value:
        return [_issue("CAPTURE_INVALID", "production.capture", "成像参数须为非空对象。")]
    issues = []
    for key, node in sorted(value.items()):
        path = f"production.capture.{key}"
        if key == "shutter_seconds":
            valid = type(node) in (int, float) and 0 < node <= 3600 and math.isfinite(node)
        elif key == "iso":
            valid = type(node) is int and 0 < node <= 1_000_000
        elif key == "motion_intent":
            valid = isinstance(node, str) and node in _MOTION
        else:
            valid = False
        if not valid:
            issues.append(_issue("CAPTURE_INVALID", path, "填写受支持的成像字段与有效参考值。"))
    return issues


def capture_conflicts(left: dict, right: dict) -> list[str]:
    """Compare shared declared references; no speed-to-sharpness inference."""
    different = []
    if "shutter_seconds" in left and "shutter_seconds" in right:
        a, b = left["shutter_seconds"], right["shutter_seconds"]
        if (type(a) in (int, float) and type(b) in (int, float)
                and 0 < a <= 3600 and 0 < b <= 3600
                and not math.isclose(a, b, rel_tol=1e-9, abs_tol=0)):
            different.append("shutter_seconds")
    if "motion_intent" in left and "motion_intent" in right and left["motion_intent"] != right["motion_intent"]:
        different.append("motion_intent")
    return different


def describe_capture_values(c: dict) -> list[str]:
    result = []
    value = c.get("shutter_seconds")
    if value:
        inv = 1 / value
        text = f"1/{round(inv)}" if value <= .5 and math.isfinite(inv) and abs(inv-round(inv)) < .001 else f"{value:g}"
        result.append(f"参考快门 {text} 秒")
    if c.get("iso"):
        result.append(f"参考 ISO {c['iso']}")
    if c.get("motion_intent"):
        result.append(_MOTION[c["motion_intent"]])
    return result


def _describe_capture(scene: dict) -> list[str]:
    return describe_capture_values(_map(_production(scene).get("capture")))


def validate_production(scene: dict) -> list[dict]:
    if "production" not in scene:
        return []
    if type(scene.get("production")) is not dict:
        return [_issue("INVALID_PRODUCTION", "production", "制作规格需要一个按模块组织的对象。")]
    from .blocking_contract import validate_blocking
    from .delivery_contract import validate_delivery_manifest
    from .identity_contract import validate_identity
    from .look_contract import validate_look
    from .reference_edit import validate_reference_edits
    from .timeline_contract import validate_timeline

    p = scene["production"]
    errors = [_issue("UNKNOWN_PRODUCTION_SECTION", f"production.{key}", "未知制作模块。")
              for key in sorted(p) if key not in SECTIONS]
    for checker in (validate_identity, validate_blocking, validate_look,
                    validate_delivery_manifest, validate_timeline, validate_reference_edits):
        errors.extend(checker(scene))
    errors.extend(_capture_issues(p))
    motion = _map(scene.get("fields", {}).get("motion"))
    if motion.get("status") in ("specified", "inherited", "variable"):
        control = _map(_map(_map(motion.get("value")).get("controls")).get("capture"))
        for key in capture_conflicts(control, _map(p.get("capture"))):
            errors.append(_issue("CAPTURE_METHOD_CONFLICT", f"production.capture.{key}",
                                 "成像参考与 motion.controls.capture 冲突；请统一两处声明。"))
        if _map(p.get("capture")).get("motion_intent") == "still":
            from .global_scene_controls import still_motion_conflicts
            errors.extend(still_motion_conflicts(scene.get("fields", {}), production_still=True))
    if not errors:
        errors.extend(_cross_contracts(p, scene=scene))
    return errors


def describe_production(scene: dict) -> dict[str, list[str]]:
    if not _production(scene):
        return {}
    from .blocking_contract import describe_blocking
    from .delivery_contract import describe_delivery
    from .identity_contract import describe_identity
    from .look_contract import describe_look
    from .reference_edit import describe_reference_edits
    from .timeline_contract import describe_timeline

    # Remove duplicates without conflating different detail or visual roles.
    combined: dict[str, list[str]] = {}
    for title, describe in (("人物设定", describe_identity), ("动作与接触", describe_blocking),
                            ("环境与造型", describe_look), ("镜头状态", describe_timeline),
                            ("成像意图", _describe_capture), ("参考编辑范围", describe_reference_edits),
                            ("输出要求", describe_delivery)):
        text = list(dict.fromkeys(describe(scene)))
        if text:
            combined[title] = text
    return combined


def revise_with_production(scene: dict, changes: dict, patch: Any, *, unlock: list[str] | tuple[str, ...] = ()) -> dict:
    """One atomic field revision plus its explicitly authored production patch.

    Only revise_scene's validated one-edit unlocks are suspended while checking
    the corresponding production facts. The output retains every original
    lock; other owners (including shared palette users and cast) still apply.
    """
    from .workflow import revise_scene

    result = revise_scene(scene, changes, unlock=unlock, _defer_default_lifecycle=True)
    policy = deepcopy(result)
    for path in unlock:
        policy['fields'][path].pop('locked', None)
    final = apply_production_patch(result, patch, _lock_policy=policy, _defer_default_lifecycle=True)
    from .default_lifecycle import reconcile_default_lifecycle
    reconcile_default_lifecycle(scene, final, explicit_paths=changes, explicit_delivery="delivery" in patch)
    return final


def apply_production_patch(scene: dict, patch: Any, *, beat: bool = False,
                           _lock_policy: dict | None = None,
                           _defer_default_lifecycle: bool = False) -> dict:
    allowed = _BEAT_SECTIONS if beat else _REVISION_SECTIONS
    if type(patch) is not dict or not patch:
        raise WorkflowError("invalid_production_patch", "请提供非空制作模块映射。", "production")
    for key in patch:
        if key not in allowed:
            raise WorkflowError("protected_production_section", "此入口不能改动该制作模块。", f"production.{key}")
    if "production" in scene and type(scene["production"]) is not dict:
        raise WorkflowError("invalid_production_patch", "请先修正底稿的制作规格。", "production")
    result = deepcopy(scene)
    result["production"] = {**_production(result), **deepcopy(patch)}
    from .default_lifecycle import SOURCE, reconcile_default_lifecycle
    # A whole delivery replacement belongs to the caller, even if copied
    # verbatim from the previous default delivery record.
    if "delivery" in patch and isinstance(result["production"]["delivery"], dict):
        if result["production"]["delivery"].get("source") == SOURCE:
            result["production"]["delivery"].pop("source")
    if not beat:
        from .identity_contract import audit_identity
        policy = scene if _lock_policy is None else _lock_policy
        errors = _locked_look_drift(policy, [result])
        if errors:
            issue = errors[0]
            raise WorkflowError("locked_production_look", issue["message"], issue["path"],
                                details={"issues": errors})
        errors = audit_identity(policy, [result])
        if errors:
            issue = errors[0]
            raise WorkflowError("locked_production_identity", issue["message"], issue["path"],
                                details={"issues": errors})
    if "look" in patch:
        from .look_contract import validate_look
        from .wardrobe_facts import wardrobe_goal_review
        # Preserve existing validation diagnostics for malformed look input.
        if not validate_look(scene) and not validate_look(result):
            if review:=wardrobe_goal_review(scene,result):
                raise WorkflowError("goal_context_review_required",
                                    "制作造型会移除 goal 明确描述；请用 ds revise 同时确认目标和造型。",
                                    "goal",details=review)
    if not _defer_default_lifecycle:
        reconcile_default_lifecycle(scene, result, explicit_delivery="delivery" in patch)
    return result


def _locked_look_drift(baseline: dict, scenes: list[dict]) -> list[dict]:
    """A typed garment or color layer cannot silently replace a locked legacy value."""
    from .visual_locks import direct_lock_owner, resolved_wardrobe_items
    from .wardrobe_controls import WARDROBE_AXES

    fields = _map(baseline.get("fields"))
    base_look = _map(_production(baseline).get("look"))
    errors = []

    for index, spec in enumerate(scenes):
        authored = _map(_production(spec).get("look"))
        checks: list[tuple[str, Any, Any, str]] = []
        if direct_lock_owner(baseline, "palette"):
            checks.append(("production.look.palette", base_look.get("palette"), authored.get("palette"), "palette"))
        for path in fields:
            parts = path.split(".")
            axis = parts[-1]
            if axis not in {'clothing', *WARDROBE_AXES}:
                continue
            if len(parts) == 3 and parts[0] == "subjects":
                actor = parts[1]
            elif len(parts) == 2 and parts[0] == "character":
                actor = "main"
            else:
                continue
            if direct_lock_owner(baseline, path):
                for bucket in ("garments", "accessories"):
                    checks.append((f"production.look.subjects.{actor}.{bucket}",
                                   resolved_wardrobe_items(base_look, actor, bucket, axis),
                                   resolved_wardrobe_items(authored, actor, bucket, axis), path))
        for path, old, new, source in checks:
            if old != new:
                errors.append(_issue("PRODUCTION_LOCKED_LOOK_CHANGED", path,
                                     "该结构化造型或色板不能替代已锁定的基准。", frame=index + 1,
                                     related_paths=[source]))
    return errors


def production_series_audit(scenes: list[dict], baseline: dict | None = None) -> dict | None:
    if not any(_production(x) for x in scenes) and not (baseline and _production(baseline)):
        return None
    from .identity_contract import audit_identity
    from .timeline_contract import audit_timeline

    issues = []
    for index, scene in enumerate(scenes):
        for item in validate_production(scene):
            issues.append({**item, "frame": index + 1})
    if baseline is not None:
        issues.extend(audit_identity(baseline, scenes))
        issues.extend(_locked_look_drift(baseline, scenes))
    chronology = audit_timeline(scenes, baseline=baseline)
    declared_count = _map(_production(baseline or {}).get("delivery")).get("count")
    if declared_count is None and scenes:
        declared_count = _map(_production(scenes[0]).get("delivery")).get("count")
    return {"ok": not issues and chronology["ok"], "issues": issues, "timeline": chronology,
            "scene_count": {"scope": "audited_specs_may_be_subset", "reviewed": len(scenes),
                            "planned": declared_count,
                            "matches_plan": None if declared_count is None else declared_count == len(scenes)},
            "actual_image": "not_inspected"}


def coordination_report(scene: dict) -> dict:
    from .validation.scene_validation import validate_scene

    checked = validate_scene(scene, delivery=True)
    p = _production(scene)
    groups = {
        key: "not_declared" if key not in p else (
            "needs_revision" if any(row["path"].startswith(f"production.{key}") for row in checked["issues"])
            else "declared")
        for key in SECTIONS
    }
    return {**checked, "domains": groups, "actual_image": "not_inspected"}
