"""Move an authored SceneSpec without silently inheriting its old location."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from .appearance_controls import APPEARANCE_AXES
from .core.scene_contract import _ALIAS_RE, _SUBJECT_RE
from .validation.scene_validation import validate_scene
from .wardrobe_controls import WARDROBE_AXES
from .workflow import (
    ACTIVE, WorkflowError, _active_value_key, _check_goal, _value_key, revise_scene,
)

__all__ = ["relocation_requirements", "relocate_scene"]

_CAST_FIELDS = {"appearance", "hair", "clothing", *APPEARANCE_AXES, *WARDROBE_AXES}
_PRESERVED_FIELDS = {
    "product", "aspect_ratio", "camera.lens_mm", "camera.equivalent_focal_mm", "camera.aperture", "camera.sensor",
    "camera.circle_of_confusion_mm",
}
_PRODUCTION_CONTEXT = (
    ("blocking",), ("capture",), ("timeline",), ("reference_edits",),
    ("look", "environment"), ("look", "palette"), ("look", "subjects"),
)
_PROTECTED_REF_ROLES = {"identity", "body", "hair", "clothing"}
_PROTECTED_REF_PARTS = {"face", "body", "hair", "marks", "clothing", "skin", "eyes", "nose", "mouth"}
_CONTEXT_REF_PARTS = {
    "scene", "background", "camera", "framing", "composition",
    "light", "lighting", "style", "palette", "material", "texture",
}


def _validated(scene: Any, code: str) -> None:
    result = validate_scene(scene)
    if not result["ok"]:
        issues = [issue for issue in result["issues"] if issue["severity"] == "error"]
        raise WorkflowError(code, "请先修正规格中的结构、引用或固定项冲突。",
                            issues[0]["path"], details={"issues": issues})


def _cast_field(path: str) -> bool:
    if match := _SUBJECT_RE.fullmatch(path):
        return match[2] in _CAST_FIELDS
    if match := _ALIAS_RE.fullmatch(path):
        return match[1] in _CAST_FIELDS
    return False


def _frozen(scene: dict, path: str) -> bool:
    return (
        scene["fields"].get(path, {}).get("locked", False)
        or path in scene.get("coherence", {}).get("fixed", {})
    )


def _reference_groups(scene: dict) -> tuple[list[dict], list[dict]]:
    production = scene.get("production", {})
    roles = {ref["id"]: ref["role"] for ref in scene.get("refs", ())}
    protected_bindings = {
        binding["ref_id"] for binding in production.get("reference_bindings", ())
        if set(binding["parts"]) & _PROTECTED_REF_PARTS
        # An explicitly posed or expressive performance is not cast identity.
        and roles.get(binding["ref_id"]) not in {"pose", "expression"}
    }
    protected_edits = {row["ref_id"] for row in _protected_edit_rows(scene)}
    protected_ids = protected_bindings | protected_edits
    fixed, context = [], []
    for ref in scene.get("refs", ()):
        owner = fixed if ref["role"] in _PROTECTED_REF_ROLES or ref["id"] in protected_ids else context
        owner.append(ref)
    return fixed, context


def _protected_edit_rows(scene: dict) -> list[dict]:
    result = []
    for row in scene.get("production", {}).get("reference_edits", ()):
        kind, _, path = row["target"].partition(":")
        if kind == "field" and (_cast_field(path) or _frozen(scene, path)):
            result.append(row)
        elif kind == "region" and path in _PROTECTED_REF_PARTS:
            result.append(row)
    return result


def _contextual_spill(scene: dict, fixed_refs: list[dict]) -> dict[str, set[str]]:
    """Find explicitly bound setting parts on sources that must keep their identity use."""
    fixed_ids = {ref["id"] for ref in fixed_refs}
    return {
        binding["ref_id"]: parts
        for binding in scene.get("production", {}).get("reference_bindings", ())
        if binding["ref_id"] in fixed_ids and (parts := set(binding["parts"]) & _CONTEXT_REF_PARTS)
    }


def _production_choices(scene: dict) -> dict[str, tuple[tuple[str, ...], bool]]:
    production = scene.get("production", {})
    choices = {}
    for keys in _PRODUCTION_CONTEXT:
        item = production
        for part in keys[:-1]:
            item = item.get(part, {})
        if keys[-1] not in item:
            continue
        # Wardrobe area colors resolve through the shared palette. This
        # operation cannot re-color the cast via a secondary representation.
        look_subjects = production.get("look", {}).get("subjects", {})
        keep_only = keys == ("look", "subjects") or (
            keys == ("look", "palette") and (bool(look_subjects) or _frozen(scene, "palette"))
        )
        choices["production." + ".".join(keys)] = keys, keep_only
    return choices


def _choices(scene: dict) -> tuple[dict[str, tuple[str, ...]], list[str]]:
    actions: dict[str, tuple[str, ...]] = {}
    preserve = []
    for path, entry in scene["fields"].items():
        if path == "scene":
            continue  # A separate, explicitly new setting is always required.
        if _cast_field(path) or path in _PRESERVED_FIELDS:
            preserve.append(path)
        elif entry["status"] in ACTIVE:
            actions[path] = ("keep",) if _frozen(scene, path) else ("keep", "replace", "clear")
    for path, (_, keep_only) in _production_choices(scene).items():
        actions[path] = ("keep",) if keep_only else ("keep", "replace", "clear")
    if _protected_edit_rows(scene):
        actions["production.reference_edits"] = ("keep", "replace")
    fixed, context = _reference_groups(scene)
    if context or _contextual_spill(scene, fixed):
        actions["refs"] = ("keep", "replace", "clear")
    return actions, sorted(preserve)


def relocation_requirements(scene: Any) -> dict:
    """List contextual paths to review; no free-form description is interpreted."""
    _validated(scene, "relocation_invalid_baseline")
    actions, preserve = _choices(scene)
    return {
        "scope": "authored_context_only",
        "scene_change_allowed": not _frozen(scene, "scene"),
        "required": [{"path": path, "actions": list(kinds)} for path, kinds in sorted(actions.items())],
        "preserved_fields": preserve,
    }


def _operation(value: Any, path: str) -> tuple[str, Any]:
    if type(value) is str and value in {"keep", "clear"}:
        return value, None
    if type(value) is dict and set(value) == {"replace"}:
        return "replace", value["replace"]
    raise WorkflowError("relocation_invalid_decision", "请使用 keep、clear 或 {replace: 新值}。", path)


def _update_refs(result: dict, baseline: dict, value: Any) -> None:
    fixed, previous = _reference_groups(baseline)
    protected = {record["id"] for record in fixed}
    if type(value) is not list:
        raise WorkflowError("relocation_invalid_decision", "refs.replace 须为场景参考记录数组。", "refs")
    for record in value:
        if type(record) is not dict or type(record.get("id")) is not str or type(record.get("role")) is not str:
            raise WorkflowError("relocation_invalid_decision", "参考记录须包含 id 和 role。", "refs")
        if record["id"] in protected or record["role"] in _PROTECTED_REF_ROLES:
            raise WorkflowError("relocation_protected", "换景不能替换或新增身份、发型或服装参考。", "refs")
    result["refs"] = deepcopy(fixed) + deepcopy(value)
    old_context = {record["id"]: record for record in previous}
    retained = {record["id"] for record in value if old_context.get(record["id"]) == record}
    # Drop old bindings for removed/replaced settings; never drop protected
    # cast bindings or infer a scope for a new reference.
    production = result.get("production", {})
    if "reference_bindings" in production:
        spill = _contextual_spill(baseline, fixed)
        bindings = []
        for binding in production["reference_bindings"]:
            key = binding["ref_id"]
            if key in old_context and key not in retained:
                continue
            if key in spill:
                # An edit-base image may carry face and background regions.
                # Keep the face source and exact crop, not the old background.
                binding["parts"] = [part for part in binding["parts"] if part not in spill[key]]
                if not binding["parts"]:
                    continue
                if "regions" in binding:
                    binding["regions"] = {
                        part: box for part, box in binding["regions"].items() if part not in spill[key]
                    }
            bindings.append(binding)
        production["reference_bindings"] = bindings


def relocate_scene(scene: Any, plan: Any) -> dict:
    """Apply explicit setting decisions to a new SceneSpec, retaining cast and locks."""
    _validated(scene, "relocation_invalid_baseline")
    if type(plan) is not dict or set(plan) != {"goal", "scene", "decisions"} or type(plan["decisions"]) is not dict:
        raise WorkflowError("relocation_invalid_plan", "换景计划须包含 goal、scene 和 decisions。")
    _check_goal(plan["goal"])
    actions, preserve = _choices(scene)
    decisions = plan["decisions"]
    if any(type(path) is not str for path in decisions):
        raise WorkflowError("relocation_invalid_plan", "decisions 须以完整字段路径为键。", "decisions")
    old = scene["fields"].get("scene", {})
    if _frozen(scene, "scene"):
        raise WorkflowError("relocation_protected", "原场景已固定，不能在换景时解锁。", "scene")
    if _active_value_key(plan["scene"], "scene") == _value_key(old.get("value"), "scene"):
        raise WorkflowError("relocation_scene_unchanged", "请填写不同的新场景值。", "scene")
    operations = {}
    for path in sorted(decisions):
        op, value = _operation(decisions[path], path)
        if path in preserve or path in {"scene", "production.cast", "production.delivery", "production.reference_bindings"}:
            raise WorkflowError("relocation_protected", "该字段由场景或原身份规格单独管理。", path)
        if path not in actions:
            raise WorkflowError("relocation_unknown_decision", "此路径不是当前场景的已写换景项。", path)
        if op not in actions[path]:
            raise WorkflowError("relocation_protected", "固定项只能明确保留。", path)
        operations[path] = op, value
    if missing := sorted(actions.keys() - operations.keys()):
        raise WorkflowError("relocation_missing_decisions", "请逐项决定保留、替换或清除。", "decisions",
                            details={"missing": missing})
    production_choices = _production_choices(scene)
    field_replacements = {
        path: value for path, (op, value) in operations.items()
        if op == "replace" and path in scene["fields"]
    }
    result = revise_scene(scene, {**field_replacements, "goal": plan["goal"]})
    result["fields"]["scene"] = {"status": "specified", "value": deepcopy(plan["scene"])}
    for path, (op, value) in operations.items():
        if op == "keep" or path in field_replacements:
            continue
        if path in result["fields"]:
            # Unknown is a draft state. Required cleared fields still block
            # strict compilation until the author supplies a new value.
            result["fields"][path] = {"status": "unknown", "value": None}
        elif path == "refs":
            _update_refs(result, scene, [] if op == "clear" else value)
        else:
            keys, _ = production_choices[path]
            item = result["production"]
            for key in keys[:-1]:
                item = item[key]
            if op == "clear":
                del item[keys[-1]]
                if keys[0] == "look" and not item:
                    result["production"].pop("look")
            else:
                item[keys[-1]] = deepcopy(value)
    from .flow_contract import refresh_intent_review
    refresh_intent_review(scene, result, explicit_purpose=True)
    _validated(result, "relocation_invalid_result")
    edit_path = "production.reference_edits"
    if ({_value_key(row, edit_path) for row in _protected_edit_rows(scene)}
            != {_value_key(row, edit_path) for row in _protected_edit_rows(result)}):
        raise WorkflowError("relocation_protected", "换景不能调整涉及固定项或身份的参考编辑规则。", edit_path)
    return result
