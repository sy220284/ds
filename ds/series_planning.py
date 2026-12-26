"""Atomic planning of authored independent series beats.

Each beat starts from the same baseline; compilation, render admission and
series audit must all succeed before any shots are returned.
"""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from .actor_applicability import resolve_method_path
from .core.domain_errors import OperationError
from .method_application import _compose_method_steps, _check_goal_literals, _check_linked_context
from .render.render_service import prepare_render_prompt
from .validation.scene_validation import checked_scene


def plan_series(base: dict[str, Any], spec: dict[str, Any], *, delivery: bool = False,
                 prompt_style: str = "unified", backend: dict[str, Any] | None = None,
                 asset_catalog_path: str | None = None, require_coordination: bool = False) -> dict[str, Any]:
    from .compiler import compile_scene
    from .methods import render_method
    from .series import audit_series
    from .workflow import WorkflowError, diff_scenes, revise_scene
    from .production import apply_production_patch
    from .default_lifecycle import reconcile_default_lifecycle, require_atlas_reframe
    from .flow_contract import scene_digest
    from .frame_coordination import require_coordination as gate_coordination
    from .render.handoff_receipt import handoff_receipt
    from .series_plan_contract import (SERIES_PLAN_VERSION, replay_policy, prompt_scope,
                                       series_status, coordination_status)

    try:
        policy = replay_policy(delivery, require_coordination, prompt_style, deepcopy(backend))
        prompt_style = policy["prompt_style"]
    except ValueError as exc:
        raise OperationError("invalid_series_policy", str(exc)) from exc

    beats = spec.get("beats")
    if not {"beats"} <= set(spec) or set(spec) - {"beats", "variation"} or type(beats) is not list or not 1 <= len(beats) <= 32:
        raise OperationError("invalid_series_beats", "expected an object with 1–32 beats")
    if asset_catalog_path is not None and not any(type(beat) is dict and "assets" in beat for beat in beats):
        raise OperationError("asset_selection_required", "--asset-catalog 需搭配至少一镜明确的 assets。")
    chosen_catalog = None
    base = checked_scene(base, "series-plan base")
    authored_baseline = deepcopy(base)
    variation = spec.get("variation")
    if "variation" in spec:
        from .series_variation import prepare_variation
        try:
            base = prepare_variation(base, variation, len(beats))
        except WorkflowError as exc:
            raise OperationError(exc.code, str(exc), path=exc.path) from exc
    production = base.get("production", {})
    count = production.get("delivery", {}).get("count") if isinstance(production, dict) else None
    if count is not None and count != len(beats):
        raise OperationError("series_delivery_count_mismatch",
                            "制作规格的独立图数须等于镜头数。",
                            expected_count=count, actual_count=len(beats))
    indexes: set[str] = set()
    scenes, captions = [], []
    for index, beat in enumerate(beats, 1):
        if (type(beat) is not dict or set(beat) - {"id", "purpose", "selections", "changes", "production", "assets", "accept_prose"}
                or type(beat.get("id")) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", beat["id"])
                or beat["id"] in indexes or type(beat.get("purpose")) is not str
                or not beat["purpose"].strip() or len(beat["purpose"]) > 300
                or not {"selections", "changes", "production", "assets"}.intersection(beat)
                or type(beat.get("selections", [])) is not list
                or type(beat.get("changes", {})) is not dict
                or ("assets" in beat and (type(beat["assets"]) is not list or not beat["assets"]))):
            raise OperationError("invalid_series_beat", "每镜需唯一 ID、画面目标和至少一种明确改动；assets 须为非空列表。",
                                beat_index=index)
        indexes.add(beat["id"])
        # Each shot starts from the same locked source, never from the previous shot.
        work = deepcopy(base)
        work["goal"] = beat["purpose"]
        from .flow_contract import refresh_intent_review, intent_review, confirm_intent, intent_delivery_issue, _require_intent_resolution
        refresh_intent_review(base, work, explicit_purpose=True)
        if "accept_prose" in beat and (type(beat["accept_prose"]) is not str or beat["accept_prose"] != beat["purpose"]):
            raise OperationError("beat_intent_acknowledgement", "accept_prose 必须逐字等于本镜当前 purpose；请重新核对镜头。", beat_index=index)
        authored_beat = deepcopy(work)
        changes, selections = beat.get("changes", {}), beat.get("selections", [])
        if "goal" in changes:
            if changes["goal"] != beat["purpose"]:
                raise OperationError("beat_goal_conflict", "镜头目标与 purpose 冲突，请只用 purpose 声明目标。",
                                    beat_index=index, path="changes.goal")
            # A redundant matching goal is root metadata, never a field write.
            changes = {key: value for key, value in changes.items() if key != "goal"}
        asset_selections = beat.get("assets", [])
        method_paths: set[str] = set()
        try:
            # Prove every explicit field belongs to the authored base and its locks.
            # Do not validate half of a coordinated edit (e.g. gaze plus interaction).
            # purpose is the explicit new beat goal, not stale base prose.
            # Include it in the atomic revision so field synchronization cannot
            # rewrite an authored shot summary (and invalidate its receipt).
            revised = revise_scene(work, {**changes, "goal": beat["purpose"]},
                                   _defer_default_lifecycle=True, _defer_atlas_reframe=True) if changes else work
        except WorkflowError as exc:
            raise OperationError(exc.code, str(exc), beat_index=index, path=exc.path) from exc
        if selections:
            def compose_with_beat_guard(source: dict[str, Any]) -> dict[str, Any]:
                choices = iter(selections)

                def checked_render(identity: str, params: dict | None, *, bundle: bool = False) -> dict:
                    # compose_methods validates each selection before invoking this
                    # callback. Guard its exact resolved paths before applying it.
                    choice = next(choices)
                    rule = render_method(identity, params, bundle=bundle)
                    subject = choice.get("subject", "")
                    if rule.get("parameter_mode") == "sparse" and not rule["parameters"]:
                        return rule
                    for template in (rule["target"], *rule.get("writes", {})):
                        path = resolve_method_path(source["fields"], template, subject)
                        method_paths.add(path)
                        if path in changes:
                            raise OperationError(
                                "beat_write_overlap",
                                f"choose either a method or an explicit change for {path}",
                                beat_index=index, path=path, method_id=identity,
                            )
                    return rule

                return _compose_method_steps(source, {"selections": selections}, checked_render,
                                             defer_angle_intent="camera.orientation" in changes)

            try:
                if "camera.orientation" in changes:
                    # Check the unchanged base. After that, defer only old-pitch
                    # vs new-description conflicts until the prepared orientation
                    # is restored and strict compilation checks the full beat.
                    checked_scene(work, "series-plan base")
                work = compose_with_beat_guard(work)
            except OperationError as exc:
                exc.data["error"]["beat_index"] = index
                raise
            except ValueError as exc:
                raise OperationError(
                    getattr(exc, "code", "invalid_technique"), str(exc), beat_index=index,
                    method_id=getattr(exc, "method_id", None), parameter=getattr(exc, "parameter", None),
                ) from exc
            # Only disjoint, prevalidated edits survive; strict compilation below
            # still checks the complete assembled beat.
            for path in changes:
                work["fields"][path] = revised["fields"][path]
        else:
            work = revised
        if "production" in beat:
            try:
                work = apply_production_patch(work, beat["production"], beat=True,
                                              _defer_default_lifecycle=True)
            except WorkflowError as exc:
                raise OperationError(exc.code, str(exc), beat_index=index, path=exc.path) from exc
        reconcile_default_lifecycle(base, work, explicit_paths=(*changes, *method_paths))
        actual_asset_writes = []
        if asset_selections:
            from .assets import apply_assets, load_asset_catalog

            forbidden = set(changes) | method_paths | {f"production.{key}" for key in beat.get("production", {})}
            try:
                if chosen_catalog is None:
                    chosen_catalog = load_asset_catalog(asset_catalog_path)
                from .linked_method_contract import linked_method_issues
                if linked_method_issues(work["fields"]):
                    # Only an actual temporary linked conflict needs the private
                    # asset-prefix boundary. Ordinary beats retain the public API.
                    from .assets import _apply_asset_steps
                    applied = _apply_asset_steps(work, asset_selections, catalog=chosen_catalog,
                                                 forbidden_paths=sorted(forbidden), _goal_decision=beat["purpose"],
                                                 defer_linked_context=True)
                else:
                    applied = apply_assets(work, asset_selections, catalog=chosen_catalog,
                                           forbidden_paths=sorted(forbidden), _goal_decision=beat["purpose"])
            except ValueError as exc:
                code = getattr(exc, "code", "invalid_asset_selection")
                path = getattr(exc, "path", None)
                details = getattr(exc, "details", None) or {}
                related = details.get("related_path")
                collision = code == "asset_conflict" and related in forbidden
                info = {"paths": sorted({path, related} - {None})} if collision else {}
                if details:
                    info["details"] = details
                raise OperationError("beat_write_overlap" if collision else code, str(exc),
                                    beat_index=index, path=path, **info) from exc
            actual_asset_writes = [row["path"] for row in diff_scenes(work, applied)]
            previous = work
            work = applied
            # Authored asset writes already own their source records. Recheck
            # untouched defaults against the complete resulting beat.
            reconcile_default_lifecycle(previous, work)
        try:
            require_atlas_reframe(base, work)
        except WorkflowError as exc:
            raise OperationError(exc.code, str(exc), beat_index=index, path=exc.path,
                                 **(exc.details or {})) from exc
        try:
            _check_linked_context(work)
        except OperationError as exc:
            exc.data["error"]["beat_index"] = index
            raise
        if "accept_prose" in beat:
            try:
                if intent_review(work):
                    work = confirm_intent(work)
                else:
                    _require_intent_resolution(work)
            except OperationError as exc:
                exc.data["error"]["beat_index"] = index
                raise
        compiled = compile_scene(work, delivery=delivery)
        if require_coordination:
            compiled = gate_coordination(compiled)
        if not compiled["ok"]:
            error = OperationError("invalid_beat_output", "shot does not compile in strict mode; resolve the shot issues and retry", beat_index=index)
            error.data.update(issues=compiled["issues"], coverage=compiled["coverage"],
                              coordination_status=compiled["coordination_status"])
            if any(row["code"] == "INTENT_HARD_CONFLICT" for row in compiled["issues"]):
                error.data["intent_review"] = intent_review(work)
                error.data["next_action"] = {"beat_id": beat["id"],
                                             "hint": "先明确选定互斥事实并修订该镜 purpose 与相关字段，再重新 series-plan；不能仅确认原文。"}
            elif any(row["code"] == "INTENT_CONFIRMATION_REQUIRED" for row in compiled["issues"]):
                error.data["intent_review"] = intent_review(work)
                error.data["next_action"] = {"preview": "ds series-plan SCENE --beats BEATS --json（暂不加 --delivery）",
                                             "beat_id": beat["id"], "accept_prose": beat["purpose"],
                                             "hint": "核对该镜草稿和待确认原文后，在该镜 beat 对象中填写 accept_prose，再用 --delivery。"}
            raise error
        try:
            _check_goal_literals(authored_beat, work, goal_decision=beat["purpose"])
        except OperationError as exc:
            exc.data["error"]["beat_index"] = index
            raise
        compiled = prepare_render_prompt(compiled, prompt_style, backend, beat_index=index)
        receipt = handoff_receipt(compiled, work, prompt_style=prompt_style,
                                  delivery=delivery, require_coordination=require_coordination)
        scenes.append(work)
        shot = {"id": beat["id"], "purpose": beat["purpose"], **{key: receipt[key] for key in (
            "prompt", "prompt_style", "source_scene_sha256", "source_hash_basis", "coordination_status", "issues")}}
        if asset_selections:
            shot["asset_changes"] = actual_asset_writes
        if "render_preflight" in compiled:
            shot["render_preflight"] = compiled["render_preflight"]
        pending = bool(intent_delivery_issue(work))
        shot["prompt_scope"] = prompt_scope(delivery, pending)
        if pending:
            shot["intent_review"] = intent_review(work)
            shot["next_action"] = {"beat_id": beat["id"], "accept_prose": beat["purpose"]}
        captions.append(shot)
    audit = audit_series(scenes, baseline=base, variation=variation)
    if variation is not None and audit.get("variation", {}).get("violations"):
        issue = audit["variation"]["violations"][0]
        failure = OperationError(issue["code"], "系列超出明确的变化范围或额度，未输出任何镜头。",
                                beat_index=issue["index"] + 1, path=issue.get("path"))
        failure.data["audit"] = audit
        raise failure
    if not audit.get("continuity", {}).get("ok") or audit.get("error"):
        failure = OperationError("series_continuity_conflict", "series violates the authored baseline; no shots were emitted")
        failure.data["audit"] = audit
        raise failure
    production_audit = audit.get("production")
    if production_audit is not None:
        if not production_audit["ok"]:
            failure = OperationError("series_production_conflict", "制作规格的跨镜检查失败，未输出任何镜头。")
            failure.data["production"] = production_audit
            raise failure
    delivery_status, scope = series_status([shot["prompt_scope"] for shot in captions])
    return {"series_plan_version": SERIES_PLAN_VERSION, "policy": policy,
            "baseline": authored_baseline, "baseline_sha256": scene_digest(authored_baseline),
            "scenes": scenes, "shots": captions, "audit": audit,
            "coordination_status": coordination_status([shot["coordination_status"] for shot in captions]),
            "delivery_status": delivery_status, "prompt_scope": scope,
            **({"variation": variation} if variation is not None else {})}
