"""A durable author-intent review handoff, separate from image evidence.

Pending literal prose remains editable and renderable as a draft. Delivery
requires explicit acknowledgement, bound to the exact current goal. The
ordinary scene validator still owns all conflicts and required fields.
"""
from copy import deepcopy

from .core.domain_errors import OperationError


def intent_review(scene):
    value = scene.get("provenance", {})
    return value.get("intent_review") if isinstance(value, dict) else None


def attach_intent_review(scene, questions):
    if not questions:
        return scene
    result = deepcopy(scene)
    prov = result.setdefault("provenance", {"original_goal": result["goal"]})
    prov.setdefault("original_goal", result["goal"])
    prior = prov.get("intent_review", {})
    messages = list(dict.fromkeys([*prior.get("questions", []), *(q["message"] for q in questions)]))
    prov["intent_review"] = {"goal": result["goal"], "questions": messages, "state": "pending"}
    return result


def preview_scene(scene):
    """Private preview only; return the detached review so callers restore it."""
    draft = deepcopy(scene)
    prov = draft.get("provenance", {})
    if not isinstance(prov, dict) or ("intent_review" in prov and not valid_intent_review(prov["intent_review"])):
        raise OperationError("intent_invalid_provenance", "场景意图回执无效。")
    review = prov.pop("intent_review", None)
    if review and set(prov) == {"original_goal"} and prov["original_goal"] == draft["goal"]:
        draft.pop("provenance")
    return draft, review


def confirm_intent(scene):
    from .validation.scene_validation import validate_scene
    from .compiler import compile_scene
    if not validate_scene(scene)["ok"]:
        raise OperationError("intent_invalid_scene", "先修正原规格，再确认意图。")
    review = intent_review(scene)
    if not review:
        raise OperationError("intent_no_pending", "该规格没有待确认的意图。")
    result = deepcopy(scene)
    result["provenance"]["intent_review"] = {**review, "goal": result["goal"], "state": "accepted"}
    # Explicit prose acceptance is not a waiver of semantic contradictions.
    compiled = compile_scene(result, delivery=True)
    if not compiled["ok"]:
        raise OperationError("intent_delivery_blocked", "意图已检查，但仍有交付冲突；先修正规格。",
                             details={"issues": compiled["issues"]})
    return result


def valid_intent_review(review):
    from .scene_context import _text
    return (type(review) is dict and set(review) == {"goal", "questions", "state"}
            and _text(review["goal"])
            and review["state"] in ("pending", "accepted")
            and type(review["questions"]) is list and 0 < len(review["questions"]) <= 256
            and all(_text(q) for q in review["questions"]))


def intent_delivery_issue(scene, *, delivery=False):
    review = intent_review(scene)
    if not review or not valid_intent_review(review):
        return []
    if review["state"] == "accepted" and review["goal"] == scene.get("goal"):
        return []
    return [{"severity": "error" if delivery else "warning", "code": "INTENT_CONFIRMATION_REQUIRED",
             "path": "provenance.intent_review",
             "message": "仍有未核实的作者文字；阅读待确认项，修订原请求或显式使用 ds confirm-intent SCENE --accept-prose 后再交付。"}]


def scene_digest(scene):
    from hashlib import sha256
    import json
    return sha256(json.dumps(scene, ensure_ascii=False, allow_nan=False,
                             sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def seal_report(report):
    report["candidate_report_version"] = 1
    for option in report["options"]:
        option["scene_sha256"] = scene_digest(option["scene"])
    return report


def candidate_summary(report, saved_path):
    from shlex import quote
    rows = []
    for n, option in enumerate(report["options"], 1):
        fields = option["scene"]["fields"]
        layout = fields.get("layout", {}).get("value", {})
        anchor = next((x for x in layout.get("anchors", []) if x.get("subject")), {})
        rank = option.get("ranking", {})
        rows.append({"number": n, "id": option["id"],
                     **{p: fields.get(p, {}).get("value") for p in
                        ("framing", "composition", "aspect_ratio", "camera.angle", "light", "style")},
                     "planned_box": anchor.get("box"),
                     "ranking": {key: rank[key] for key in ("score", "decision", "reasons") if key in rank}})
    return {"view": "summary", "saved_report": saved_path,
            "status": report["status"], "delivery_status": report["delivery_status"],
            "requested_count": report["requested_count"], "shortfall": report["shortfall"],
            "questions": report["questions"], "options": rows,
            "excluded_count": len(report["excluded"]), "actual_image": "not_inspected",
            "next_commands": [f"ds choose {quote(saved_path)} --number 1 --out scene.json",
                              "ds recommend scene.json --atlas --summary --json",
                              "ds compile scene.json --delivery --require-coordination --prompt-style compact --handoff --json"]}


def choose_candidate(report, *, identity=None, number=None, accept_prose=False):
    from .validation.scene_validation import validate_scene
    from .compiler import compile_scene
    from .frame_coordination import require_coordination
    if (type(report) is not dict or report.get("candidate_report_version") != 1
            or type(report.get("options")) is not list or not 1 <= len(report["options"]) <= 8
            or (identity is None) == (number is None)):
        raise OperationError("choose_report", "使用 ds create --out 保存的完整候选报告；明确一个 ID 或序号。")
    options = report["options"]
    if not all(type(row) is dict and isinstance(row.get("id"), str) for row in options):
        raise OperationError("choose_report", "候选记录格式错误；重新预览。")
    if len({row["id"] for row in options}) != len(options):
        raise OperationError("choose_report", "候选 ID 重复；重新预览。")
    selected = (next((row for row in options if row["id"] == identity), None)
                if identity is not None else options[number-1] if 1 <= number <= len(options) else None)
    if not selected:
        raise OperationError("choose_missing", "所选候选不存在；使用报告中的序号或完整 ID。")
    scene = selected.get("scene")
    if not isinstance(scene, dict) or scene_digest(scene) != selected.get("scene_sha256"):
        raise OperationError("choose_changed", "候选场景与预览指纹不同；重新预览或通过 revise 修改所选规格。")
    if not validate_scene(scene, strict=True)["ok"]:
        raise OperationError("choose_invalid", "候选未通过规格检查。")
    review = intent_review(scene)
    if accept_prose and review:
        scene = confirm_intent(scene)
    # Revalidate the precise preview geometry, without promoting unresolved
    # intent. A failed preview is not eligible even for history.
    preview, _review = preview_scene(scene)
    compiled = require_coordination(compile_scene(preview, delivery=True))
    if not compiled["ok"]:
        raise OperationError("choose_invalid", "候选不再满足交付条件；重新预览。",
                             details={"issues": compiled["issues"]})
    return deepcopy(scene)


def recommendation_summary(report):
    """Keep actionable status, exact IDs and reason codes; never invent a winner."""
    def row(value):
        if not isinstance(value, dict):
            return value
        return {key: deepcopy(value[key]) for key in (
            "id", "name", "target", "dimension", "status", "reasons", "subject", "recommended", "flow_replay_unavailable"
        ) if key in value}
    results = report.get("results", [])
    disabled = report.get("disabled", [])
    return {"view": "summary", "status": report.get("status"), "applied": False,
            "actual_image": "not_inspected", **{k: report[k] for k in ("total_matches", "available_total", "unexamined", "note") if k in report},
            "results": [row(x) for x in results[:12]] if isinstance(results, list) else [],
            "disabled_count": len(disabled) if isinstance(disabled, list) else 0,
            "disabled": [row(x) for x in disabled[:6]] if isinstance(disabled, list) else [],
            "preferred": row(report.get("preferred")), "alternatives": [row(x) for x in report.get("alternatives", [])],
            "next": "若无 ready 首选，保持原方案；根据原因补真实绑定，或用 method schema ID / recommend SCENE --method ID 查看精确参数；完整报告可省略 --summary。"}


def seal_recommendations(scene, report):
    """Store only real replay witnesses; conditional rows remain read-only."""
    from .atlas_recommendation import method_selection
    from .method_application import compose_methods
    from .methods import render_method
    from .validation.scene_validation import validate_scene
    from .frame_coordination import require_coordination
    sealed = deepcopy(report)
    sealed["recommendation_report_version"] = 1
    sealed["source_scene_sha256"] = scene_digest(scene)
    for row in sealed.get("results", []):
        if row.get("status") != "ready":
            continue
        selection = ((row.get("whole_scheme") or {}).get("selection")
                     if report.get("selected_scheme") is not None else method_selection(row["id"], row))
        if not selection:
            row["flow_replay_unavailable"] = "未保存完整可重放参数。"
            continue
        # Re-run the same canonical operation, not inferred parameters.
        try:
            candidate = compose_methods(scene, selection, render_method)
            if "atlas" in report and not require_coordination(validate_scene(candidate, delivery=True))["ok"]:
                row["flow_replay_unavailable"] = "完整重放未通过交付或协调检查。"
                continue
        except (ValueError, OperationError) as exc:
            row["flow_replay_unavailable"] = str(exc)
            continue
        row["flow_replay"] = {"selection": selection, "scene_sha256": scene_digest(candidate)}
    return sealed


def choose_recommendation(report, scene, *, identity=None, number=None):
    from .method_application import compose_methods
    from .methods import render_method
    from .validation.scene_validation import validate_scene
    from .frame_coordination import require_coordination
    if (type(report) is not dict or report.get("recommendation_report_version") != 1
            or report.get("source_scene_sha256") != scene_digest(scene)):
        raise OperationError("recommendation_stale", "当前规格与推荐预览来源不一致；重新运行 recommend --out。")
    rows = report.get("results")
    if (not isinstance(rows, list) or len(rows)>12 or not all(isinstance(row,dict) for row in rows)
            or (identity is None)==(number is None)):
        raise OperationError("recommendation_report", "推荐报告格式错误。")
    row = (next((r for r in rows if r.get("id")==identity), None) if identity is not None
           else rows[number-1] if 1 <= number <= len(rows) else None)
    if not row or row.get("status") != "ready" or not isinstance(row.get("flow_replay"), dict):
        raise OperationError("recommendation_not_ready", "该项没有完整可复用的共同见证；先补待确认绑定或选择其他手法。")
    replay = row["flow_replay"]
    candidate = compose_methods(scene, replay.get("selection"), render_method)
    if scene_digest(candidate) != replay.get("scene_sha256"):
        raise OperationError("recommendation_changed", "规则或预览结果已变化；重新推荐，不应用未审阅的新方案。")
    if "atlas" in report and not require_coordination(validate_scene(candidate, delivery=True))["ok"]:
        raise OperationError("recommendation_invalid", "当前完整方案未通过交付与协调门禁。")
    return candidate


def recommendation_report_summary(report, saved_path, source_path):
    from shlex import quote
    summary = recommendation_summary(report)
    summary["saved_report"] = saved_path
    summary["source_scene_sha256"] = report["source_scene_sha256"]
    summary["results"] = [
        {**row, "number": n, "replay_ready": bool(original.get("flow_replay"))}
        for n, (row, original) in enumerate(zip(summary["results"], report.get("results", [])), 1)]
    if source_path == "-":
        source_path = "scene.json"
    summary["next_commands"] = [
        f"ds choose {quote(saved_path)} --number {r['number']} --scene {quote(source_path)} --out revised.json"
        for r in summary["results"] if r["replay_ready"]]
    return summary
