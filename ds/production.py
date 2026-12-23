"""Coordinate authored portrait/production declarations without opening media."""

from __future__ import annotations

from .body_contacts import contact_hand_targets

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


def _cross_contracts(p: dict) -> list[dict]:
    """Connect the explicitly shared prop between staging and chronology."""
    issues = []
    blocking = _map(p.get("blocking"))
    objects = _map(blocking.get("objects"))
    actors = _map(blocking.get("actors"))
    timeline = _map(p.get("timeline"))
    props = _map(timeline.get("props"))
    for prop_id, prop in sorted(props.items()):
        if prop_id not in objects or type(prop) is not dict:
            continue  # The optional timeline can track props that are off screen.
        holder = prop.get("holder")
        if (not isinstance(holder, str) or prop.get("state") not in ("in_hand", "手持")
                or holder not in actors):
            continue
        hands = contact_hand_targets(_map(actors[holder]))
        if not hands:
            continue  # No hand evidence was authored. Do not guess how the prop is held.
        other_hold = any(
            f"object:{prop_id}" in contact_hand_targets(_map(actor)).values()
            for ident, actor in actors.items() if ident != holder
        )
        if f"object:{prop_id}" not in hands.values() and (other_hold or set(hands) >= {"left", "right"}):
            issues.append(_issue(
                "PRODUCTION_HOLDER_CONTACT_CONFLICT", f"production.timeline.props.{prop_id}.holder",
                "道具时序明确写当前人物手持，但手部关系与之冲突。",
                related_paths=[f"production.blocking.actors.{holder}.hands"],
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


def _describe_capture(scene: dict) -> list[str]:
    c = _map(_production(scene).get("capture"))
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
    if not errors:
        errors.extend(_cross_contracts(p))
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


def apply_production_patch(scene: dict, patch: Any, *, beat: bool = False) -> dict:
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
    if not beat:
        errors = _locked_look_drift(scene, [result])
        if errors:
            issue = errors[0]
            raise WorkflowError("locked_production_look", issue["message"], issue["path"],
                                details={"issues": errors})
    return result


def _locked_look_drift(baseline: dict, scenes: list[dict]) -> list[dict]:
    """A typed garment or color layer cannot silently replace a locked legacy value."""
    fields = _map(baseline.get("fields"))
    fixed = _map(_map(baseline.get("coherence")).get("fixed"))
    base_look = _map(_production(baseline).get("look"))
    errors = []

    def wardrobe_signature(garments: Any) -> Any:
        if type(garments) is not list:
            return garments
        return [{key: value for key, value in entry.items() if key not in {"wind_response", "motion"}}
                if type(entry) is dict else entry for entry in garments]

    for index, spec in enumerate(scenes):
        authored = _map(_production(spec).get("look"))
        checks: list[tuple[str, Any, Any, str]] = []
        if "palette" in fixed or _map(fields.get("palette")).get("locked") is True:
            checks.append(("production.look.palette", base_look.get("palette"), authored.get("palette"), "palette"))
        for path, field in fields.items():
            parts = path.split(".")
            if len(parts) == 3 and parts[0] == "subjects" and parts[2] == "clothing":
                actor = parts[1]
            elif path == "character.clothing":
                actor = "main"
            else:
                continue
            if path in fixed or _map(field).get("locked") is True:
                old = _map(_map(base_look.get("subjects")).get(actor)).get("garments")
                new = _map(_map(authored.get("subjects")).get(actor)).get("garments")
                checks.append((f"production.look.subjects.{actor}.garments",
                               wardrobe_signature(old),wardrobe_signature(new),path))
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
    from .compiler import validate_scene

    checked = validate_scene(scene, delivery=True)
    p = _production(scene)
    groups = {
        key: "not_declared" if key not in p else (
            "needs_revision" if any(row["path"].startswith(f"production.{key}") for row in checked["issues"])
            else "declared")
        for key in SECTIONS
    }
    return {**checked, "domains": groups, "actual_image": "not_inspected"}
