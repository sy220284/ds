"""Canonical application and atomic composition of rendered method recipes.

Advisory services preview through the same functions as explicit CLI application.
"""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from .actor_applicability import actor_path_parts, resolve_method_path, scene_actor_ids
from .appearance_controls import (
    appearance_lock_owner, is_appearance_axis, may_clear_marks, no_added_marks,
)
from .core.domain_errors import OperationError
from .validation.scene_validation import checked_scene


def compose_methods(scene: dict[str, Any], selection: dict[str, Any], render, *,
                     defer_angle_intent: bool = False,
                     _defer_default_lifecycle: bool = False, _goal_decision: str | None = None) -> dict[str, Any]:
    current = _compose_method_steps(scene, selection, render, defer_angle_intent=defer_angle_intent,
                                    finalize_defaults=not _defer_default_lifecycle)
    if not _defer_default_lifecycle:
        _require_final_atlas_reframe(scene, current)
        # The final selection can be a sparse/no-op. Still reconcile the
        # complete assembled candidate, never a temporary solver prefix.
        from .default_lifecycle import reconcile_default_lifecycle
        if reconcile_default_lifecycle(scene, current):
            current = checked_scene(current, "method compose", defer_angle_intent=defer_angle_intent,
                                    defer_linked_context=True)
    # Check the whole atomic preview, not a temporary incomplete prefix.
    return _check_linked_context(_check_goal_literals(scene, current, goal_decision=_goal_decision))


def _compose_method_steps(scene: dict[str, Any], selection: dict[str, Any], render, *,
                          defer_angle_intent: bool = False,
                          finalize_defaults: bool = False) -> dict[str, Any]:
    """Internal transaction prefix: all canonical step checks except final goal review."""
    options = selection.get("selections")
    if set(selection) != {"selections"} or type(options) is not list or not 1 <= len(options) <= 64:
        raise OperationError("invalid_selections", "expected selections array with 1–64 technique records")
    touched: set[str] = set()
    current = scene
    for index, choice in enumerate(options, 1):
        if (type(choice) is not dict or set(choice) - {"id", "subject", "params", "append", "bundle"}
                or not isinstance(choice.get("id"), str)
                or ("subject" in choice and not isinstance(choice["subject"], str))
                or ("params" in choice and type(choice["params"]) is not dict)
                or ("append" in choice and type(choice["append"]) is not bool)
                or ("bundle" in choice and type(choice["bundle"]) is not bool)):
            raise OperationError("invalid_selection", "invalid id/subject/params/append/bundle record", selection_index=index)
        result = (render(choice["id"], choice.get("params"), bundle=True) if choice.get("bundle", False)
                  else render(choice["id"], choice.get("params")))
        subject = choice.get("subject")
        # Keep malformed inputs on the same structured validation path as
        # apply; resolving a prospective write must not index a bad source.
        fields = current.get("fields") if isinstance(current, dict) else None
        primary = resolve_method_path(fields, result["target"], subject)
        paths = {primary, *(resolve_method_path(fields, path, subject) for path in result.get("writes", {}))}
        if result.get("parameter_mode") == "sparse" and not result["parameters"]:
            paths = set()
        overlap = touched & paths
        needs_replay = overlap - ({primary} if choice.get("append", False) and not is_appearance_axis(primary) else set())
        if needs_replay:
            from .camera_look import is_camera_look_id,marker,camera_look_visual_signature
            existing=marker(fields.get(primary,{}).get("value")) if primary=="grading" and isinstance(fields,dict) else None
            signature=camera_look_visual_signature(result["parameters"]) if is_camera_look_id(result["id"]) else None
            # Two branded references with the very same typed visible vector
            # are one grade. Normal step admission still checks locks/bindings.
            repeated=bool(existing and signature is not None
                          and signature==camera_look_visual_signature(existing.get("parameters")))
            if not repeated and choice.get("append", False) and isinstance(fields, dict):
                from .method_replay import replay_registered_append
                actual_writes = {resolve_method_path(fields, path, subject): value for path, value in result.get("writes", {}).items()}
                actual_writes[primary] = result["instruction"]
                repeated = replay_registered_append(fields, primary, actual_writes, result)
            if not repeated:
                raise OperationError("method_compose_overlap", "more than one choice writes the same field",
                                     paths=sorted(overlap), selection_index=index)
        step = _apply_method_step(current, result, subject=subject, append=choice.get("append", False),
                                  overrides=choice.get("params"), defer_angle_intent=defer_angle_intent,
                                  finalize_defaults=finalize_defaults and index == len(options))
        if needs_replay and step != current:
            from .method_parameter_receipts import unchanged_except_receipts
            if unchanged_except_receipts(current, step):
                current = step
                touched |= paths
                continue
            raise OperationError("method_compose_overlap", "more than one choice writes the same field",
                                 paths=sorted(overlap), selection_index=index)
        current = step
        touched |= paths
    return current


def with_framing_text(current: Any, description: str) -> Any:
    if type(current) is not dict:
        return description
    prose_keys = {"shot", "shot_size", "scale", "kind", "setting", "description"}
    return {**{key: value for key, value in current.items() if key not in prose_keys},
            "description": description}


def _apply_gaze_method(scene: dict, path: str, current: Any, instruction: str,
                       rule: dict, overrides: dict | None, append: bool) -> Any:
    from .methods import render_method
    from .relations import (
        CAMERA_GAZE_TARGET, explicit_gaze_target, gaze_object_labels, gaze_target_key, gaze_target_label,
        gaze_object_display_labels, gaze_object_is_hidden, gaze_object_aliases,
    )

    fields = scene["fields"]
    object_labels = gaze_object_labels(scene)
    object_aliases = gaze_object_aliases(scene)
    target = explicit_gaze_target(fields, path)
    subjects = scene_actor_ids(scene)
    directive = rule.get("gaze", {})
    mode = directive.get("mode")

    def ensure_compatible(requested: str) -> None:
        if (target is not None and gaze_target_key(requested, subjects, object_labels, object_aliases)
                != gaze_target_key(target, subjects, object_labels, object_aliases)):
            raise OperationError(
                "method_gaze_target_conflict",
                "technique gaze target conflicts with the declared target; revise both declarations first",
                path=path, method_id=rule["id"], declared=target, requested=requested,
            )

    if mode == "camera":
        ensure_compatible(CAMERA_GAZE_TARGET)
        target = target or CAMERA_GAZE_TARGET
    elif mode == "preserve":
        param = directive["param"]
        if overrides is not None and param in overrides:
            requested = overrides[param]
            key = gaze_target_key(requested, subjects, object_labels, object_aliases)
            if key is None:
                raise OperationError("method_gaze_target_unresolved",
                                     "视线目标不存在或称呼不唯一，请明确已登记物件 ID。",
                                     path=path, method_id=rule["id"])
            ensure_compatible(requested)
            if target is None and key[0] == "object":
                if gaze_object_is_hidden(scene, key[1]):
                    raise OperationError("method_gaze_target_unresolved",
                                         "物件没有可见的直接绑定，不能作为新的注视目标。",
                                         path=path, method_id=rule["id"])
                target = "object:" + key[1]
            elif target is None and key[0] in ("subject", "camera"):
                target = "subject:" + key[1] if key[0] == "subject" else CAMERA_GAZE_TARGET
        if target is not None:
            key = gaze_target_key(target, subjects, object_labels, object_aliases)
            if key is None:
                raise OperationError("method_gaze_target_unresolved", "视线目标尚未唯一绑定。",
                                     path=path, method_id=rule["id"])
            if key[0] == "object":
                target = "object:" + key[1]
                label = gaze_object_display_labels(scene).get(key[1])
                if label is None:
                    raise OperationError("method_gaze_target_unresolved", "物件须具备唯一可读称呼或明确可见区别。",
                                         path=path, method_id=rule["id"])
            else:
                label = gaze_target_label(target, subjects, object_labels)
            values = {**rule["parameters"], param: label}
            instruction = render_method(rule["id"], values)["instruction"]
    elif target is not None:
        raise OperationError(
            "method_gaze_target_unresolved",
            "technique has no verifiable target binding for this structured gaze",
            path=path, method_id=rule["id"],
        )

    structured = type(current) is dict and "target" in current
    if append and current is not None and not structured and current != CAMERA_GAZE_TARGET:
        raise OperationError(
            "method_gaze_append_unverified",
            "replace old gaze prose or first declare a structured target before appending",
            path=path, method_id=rule["id"],
        )
    if target is None:
        return instruction
    kept = deepcopy(current) if structured else {}
    old = kept.get("description")
    if append and old:
        instruction = old + ("" if old.endswith(("。", "；", "！", "？")) else "；") + instruction
    return {**kept, "target": target, "description": instruction}


def _require_final_atlas_reframe(scene: dict, candidate: dict) -> None:
    from .default_lifecycle import require_atlas_reframe
    from .workflow import WorkflowError
    try:
        require_atlas_reframe(scene, candidate)
    except WorkflowError as exc:
        raise OperationError(exc.code, str(exc), path=exc.path, **(exc.details or {})) from exc


def _check_goal_literals(scene: dict, candidate: dict, *, goal_decision: str | None = None) -> dict:
    from .scene_context import GOAL_LITERAL_REVIEW_MESSAGE, goal_literal_review, scene_replacement_review
    if review := goal_literal_review(scene, candidate):
        raise OperationError("goal_context_review_required", GOAL_LITERAL_REVIEW_MESSAGE,
                             path="goal", **review)
    if review := scene_replacement_review(scene,candidate,goal_decision=goal_decision,catalog=True):
        raise OperationError("goal_context_review_required",
                             "场景更换需要明确目标决策；请用 ds revise 同时修订 goal 与场景，或用 relocate。",
                             path="goal", **review)
    return candidate


def _check_linked_context(candidate: dict) -> dict:
    from .linked_method_contract import linked_method_issues
    if issues:=linked_method_issues(candidate["fields"]):
        error=OperationError("invalid_scene_output","method transaction would return stale linked technique text")
        error.data["issues"]=issues
        raise error
    return candidate


def apply_method(scene: dict[str, Any], result: dict[str, Any], *,
                 subject: str | None, append: bool, overrides: dict | None = None,
                 defer_angle_intent: bool = False) -> dict[str, Any]:
    candidate = _apply_method_step(scene, result, subject=subject, append=append,
                                   overrides=overrides, defer_angle_intent=defer_angle_intent,
                                   finalize_defaults=True)
    _require_final_atlas_reframe(scene, candidate)
    return _check_linked_context(_check_goal_literals(scene, candidate))


def _apply_method_step(scene: dict[str, Any], result: dict[str, Any], *,
                       subject: str | None, append: bool, overrides: dict | None = None,
                       defer_angle_intent: bool = False,
                       finalize_defaults: bool = False) -> dict[str, Any]:
    # A draft may be incomplete, but existing hard conflicts must not be concealed.
    original = checked_scene(scene, "method apply input", defer_angle_intent=defer_angle_intent,
                             defer_linked_context=True)
    from .adaptive_bindings import (project_bound_method, actual_slot_blockers, TRIANGLE, FILTERED_PATCHES,
                                    COUNTERWEIGHT, canonical_counterweight_parameters, RATIO_METHODS,
                                    canonical_ratio_method_parameters)
    selected_result = result
    if blockers := actual_slot_blockers(original, result["id"], result["parameters"]):
        reason = blockers[0]
        raise OperationError(reason["code"], reason["message"],
                             **{k: v for k, v in reason.items() if k not in {"code", "message"}})
    if result["id"]==COUNTERWEIGHT:
        params=canonical_counterweight_parameters(original,result["parameters"])
        if params!=result["parameters"]:
            from .methods import render_method
            selected_result=result=render_method(COUNTERWEIGHT,params)
    if result["id"] in RATIO_METHODS:
        params=canonical_ratio_method_parameters(original,result["id"],result["parameters"])
        if params!=result["parameters"]:
            from .methods import render_method
            selected_result=result=render_method(result["id"],params)
    result = project_bound_method(original, result)
    # These source-qualified composition recipes have an existing canonical
    # projection boundary. Retain the exact source ID in the stored recipe;
    # otherwise replacing an anchor with another of the same display label
    # would silently rebind the previous selection. Emit readable labels only
    # when compiling the current scene, never as the source identity.
    if selected_result["id"] in (TRIANGLE, "atl-04-05aa77ec19ba", FILTERED_PATCHES, COUNTERWEIGHT, *RATIO_METHODS):
        result = selected_result
    fields = original["fields"]
    paths = [result["target"], *result.get("writes", {})]
    needs_subject = any("{subject}" in path for path in paths)
    if needs_subject and not subject:
        raise OperationError("method_subject_required", "pass --subject ID for this subject rule")
    if subject is not None and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", subject):
        raise OperationError("method_subject_invalid", "subject must be a lowercase identifier")
    if subject is not None and not needs_subject:
        raise OperationError("method_subject_unused", "this rule does not target a subject")
    if needs_subject and subject not in scene_actor_ids(original):
        raise OperationError("method_subject_not_found", "declare the subject in the scene first", subject=subject)
    resolve = lambda path: resolve_method_path(fields, path, subject)
    primary = resolve(result["target"])
    if result.get("parameter_mode") == "sparse" and not result["parameters"]:
        return deepcopy(scene)
    if append and is_appearance_axis(primary):
        raise OperationError("method_appearance_append", "同一外貌维度不叠加冲突选项；请改用替换或选择另一个维度。", path=primary)
    writes = {resolve(path): value for path, value in result.get("writes", {}).items()}
    if primary in writes:
        raise OperationError("method_duplicate_target", f"rule has two writes to {primary}")
    writes[primary] = result["instruction"]
    from .actor_applicability import check_method_actors
    from .typed_field_policy import lost_typed_keys
    from .camera_look import is_camera_look_id, independent_grain_method, marker, merge_camera_look, merge_independent_grain
    actors = check_method_actors(original, result, subject=subject)
    from .method_observable_parts import POSE_RECIPES, check_observable_method_parts, refine_literal_pose
    if result["id"] in POSE_RECIPES and fields.get(primary, {}).get("locked"):
        raise OperationError("locked_field", f"rule cannot change locked field {primary}", path=primary)
    check_observable_method_parts(original, result, actors, subject)
    from .local_light_refinement import LOCAL_LIGHT_RECIPES, local_light_check, refine_local_light
    if result["id"] in LOCAL_LIGHT_RECIPES:
        if fields.get(primary, {}).get("locked"):
            raise OperationError("locked_field", f"rule cannot change locked field {primary}", path=primary)
        local_light_check(original,result["id"],result["parameters"])
    candidate = deepcopy(scene)
    primary_written = False
    for path, value in writes.items():
        existing = fields.get(path, {})
        semantic_owner = appearance_lock_owner(scene, path)
        if path == primary and no_added_marks(result) and (
            semantic_owner or existing.get("locked") or existing.get("status") == "not_applicable"
            or (existing.get("value") is not None and not may_clear_marks(existing))
        ):
            continue
        if semantic_owner:
            raise OperationError("locked_field", "该外貌细节受上级字段或身份规格保护。", path=path, related_path=semantic_owner)
        if existing.get("locked"):
            raise OperationError("locked_field", f"rule cannot change locked field {path}", path=path)
        if existing.get("status") == "not_applicable":
            raise OperationError("not_applicable", f"rule cannot fill an inapplicable field {path}", path=path)
        if path == primary == "post":
            from .post_method_contract import require_post_region, require_post_append_compatible
            require_post_region(result, overrides)
            if append:
                require_post_append_compatible(existing, result)
        source = f'method:{result["id"]}'
        current = existing.get("value")
        if path == primary == "grading" and is_camera_look_id(result["id"]):
            value = merge_camera_look(original, current, result, overrides)
            if value == current:
                continue  # Preserve the exact existing entry, including source/status.
            if existing.get("source"):
                source = existing["source"] + " + " + source
        elif path == primary == "grading" and marker(current) is not None and independent_grain_method(result["id"]):
            value = merge_independent_grain(current, value)
            if value == current:
                continue
            if existing.get("source"):
                source = existing["source"] + " + " + source
        elif path == primary and "parameter_mode" in result:
            from .methods import merge_sparse_appearance
            value, source = merge_sparse_appearance(existing, result)
        elif path == primary == "focus" and result["id"] in {
            "ds-spatial-parallel-projection", "ds-spatial-oblique-projection", "ds-spatial-isometric-projection"
        }:
            from .spatial_perception import projection_value
            value = projection_value(result, current, append=append, source=existing.get("source"))
        elif path == primary and path in {"focus", "motion"}:
            from .method_optics import merge_method_controls
            value = merge_method_controls(result, current, append=append)
            if append and existing.get("source"):
                source = existing["source"] + " + " + source
        elif actor_path_parts(path) is not None and path.endswith(".gaze"):
            gaze_rule = result if path == primary else {"id": result["id"]}
            value = _apply_gaze_method(
                original, path, current, value, gaze_rule, overrides if path == primary else None,
                append and path == primary,
            )
            if (path == primary and result.get("gaze", {}).get("mode") == "preserve"
                    and isinstance(value, dict) and value.get("target", "").startswith("object:")):
                from .methods import render_method
                param = result["gaze"]["param"]
                explicit = {k: v for k, v in selected_result["parameters"].items()
                            if selected_result["parameter_sources"][k] == "explicit"}
                selected_result = render_method(result["id"], {**explicit, param: value["target"]},
                                                bundle="bundle_default" in selected_result["parameter_sources"].values())
            if append and path == primary and current is not None and existing.get("source"):
                source = existing["source"] + " + " + source
        elif path == primary and path.endswith(".mouth_expression"):
            from .facial_controls import method_mouth_value
            typed = method_mouth_value(result)
            if typed is None:
                raise OperationError("method_mouth_contract", "嘴部手法缺少明确结构化状态。", path=path)
            if append and current is not None and current != typed:
                raise OperationError("method_mouth_overlap", "同一人物的嘴部只保留一个可见状态；请明确替换。", path=path)
            if current == typed and existing.get("source") == source:
                continue
            value = typed
        elif path == primary and path.endswith((".brow_expression", ".cheek_expression", ".jaw_expression")):
            from .local_facial_controls import method_local_value
            typed = method_local_value(result)
            if typed is None:
                raise OperationError("method_local_contract", "局部面部方法缺少登记的结构化状态。", path=path)
            if append and current is not None and current != typed:
                raise OperationError("method_local_overlap", "同一局部动态只保留一个可见状态；请明确替换。", path=path)
            if current == typed and existing.get("source") == source:
                continue
            value = typed
        elif path == primary and result["id"] in LOCAL_LIGHT_RECIPES:
            value,source = refine_local_light(existing,result)
        elif lost := lost_typed_keys(path, current, value):
            code = {"light": "method_structured_light", "palette": "method_structured_palette"}.get(
                path, "method_structured_controls")
            raise OperationError(code,
                                "文字配方不能替换已声明的结构化控制；用 method render 查看做法，再在原字段明确调整。",
                                path=path, protected_keys=lost)
        elif path == primary == "interaction" and (actors or isinstance(current, dict)):
            value_before = deepcopy(current) if isinstance(current, dict) else {}
            declared = value_before.get("participants", [])
            if actors and declared and set(actors) != set(declared):
                raise OperationError("method_actor_conflict", "selected actors disagree with existing interaction participants",
                                    path=path, actors=actors)
            if actors and not declared:
                value_before["participants"] = actors
            action_key = next((key for key in ("action", "description", "relation", "scene") if
                               isinstance(value_before.get(key), str)), "description")
            if append:
                old_text = current if isinstance(current, str) else value_before.get(action_key)
                if old_text:
                    value = old_text + "；" + value
                if existing.get("source"):
                    source = existing["source"] + " + " + source
            value_before[action_key] = value
            value = value_before
        elif path == primary and path in {"framing", "continuity"} and type(current) is dict:
            # Selecting a new shot can replace its old shot wording, never its must-show/protected constraints.
            previous_text = current.get("description")
            if append and isinstance(previous_text, str):
                value = previous_text + "；" + value
            if append and existing.get("source"):
                source = existing["source"] + " + " + source
            value = (with_framing_text(current, value) if path == "framing" and not append
                     else {**current, "description": value})
        elif not append and path == primary and (refinement := refine_literal_pose(existing,result)) is not None:
            value, source = refinement
        elif append and path == primary and current is not None:
            if not isinstance(current, str):
                raise OperationError("method_append_nontext", f"append requires an existing text field: {path}", path=path)
            value = existing["value"] + "；" + value
            if existing.get("source"):
                source = existing["source"] + " + " + source
        candidate["fields"][path] = {"value": value,
                                     "status": "variable" if existing.get("status") == "variable" else "specified",
                                     "source": source}
        primary_written = primary_written or path == primary
    # A replay is considered only after normal actor, lock, structured gaze,
    # interaction and typed-control checks have executed. No-op must not hide
    # a repaired or changed typed value, even if prose is byte-identical.
    if append:
        from .method_replay import replay_registered_append, unchanged_nonprose
        if (unchanged_nonprose(fields.get(primary, {}).get("value"),
                               candidate["fields"].get(primary, {}).get("value"))
                and replay_registered_append(fields, primary, writes, result)):
            from .method_parameter_receipts import preserve_explicit_replay
            replayed = deepcopy(scene)
            preserve_explicit_replay(replayed, primary, selected_result)
            return replayed
    from .default_lifecycle import retire_auto_pitch
    retire_auto_pitch(original,candidate,writes)
    if finalize_defaults:
        from .default_lifecycle import reconcile_default_lifecycle
        reconcile_default_lifecycle(original, candidate, explicit_paths=writes)
    if primary_written:
        from .method_parameter_receipts import record_method_parameter_receipt
        record_method_parameter_receipt(candidate, primary, selected_result, before=scene)
    return checked_scene(candidate, "method apply", defer_angle_intent=defer_angle_intent,
                         defer_linked_context=True)
