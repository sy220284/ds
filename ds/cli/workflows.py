"""Parser and dispatch adapters for the higher-level authoring workflows.

Keeping these adapters outside the CLI core makes the command families independently
readable while preserving the established argparse namespace and JSON contracts.
"""
from __future__ import annotations

import argparse
from typing import Any


def register_plan_parsers(sub, scene_input, json_flag) -> None:
    """Register the intent planning commands on the shared parser."""
    plan = sub("plan", "离线需求计划：统一全维度评估，仅预览候选与缺口，不自动应用素材或模板。")
    plan.add_argument("request", nargs="?", help="精确简报或 {text:需求} JSON 文件；- 读取 stdin")
    plan.add_argument("--text", help="直接传入短句，支持标签式场景/服装/光线等；不是通用语义模型")
    plan.add_argument("--mature", action="store_true", help="成熟艺术提示词：保留原句、归类已明确控制、给出精确目录匹配；不自动应用手法参数")
    plan.add_argument("--scene", help="为已有场景补空值，已有值、锁定和不适用均保留")
    plan.add_argument("--goal-mode", choices=("preserve","replace"), help="已有场景的新目标必须明确保留或替换；不会自动覆盖")
    plan.add_argument("--out", help="另存完整计划 JSON 并显示简要预览；文件已存在则不覆盖")
    plan.add_argument("--detail-level", choices=("unified", "core", "professional"), help=argparse.SUPPRESS)
    plan.add_argument("--verbose", action="store_true", help="有 --out 时仍显示完整计划；不指定 --out 时总是输出可应用的完整 JSON")
    apply_plan = sub("apply-plan", "显式选择已预览候选，检查原场景未变，再输出新场景。")
    apply_plan.add_argument("plan", help="ds plan 输出的计划 JSON")
    apply_plan.add_argument("--candidate", required=True, help="literal 或计划中列出的 selected")
    apply_plan.add_argument("--scene", help="已有场景计划须传入当前源文件，拒绝过期计划")
    apply_plan.add_argument("--out", help="另存 SceneSpec JSON；文件已存在则不覆盖")


def register_wardrobe_parser(sub, scene_input, json_flag) -> None:
    wardrobe = sub("wardrobe", "逐件选择服装、鞋袜和配饰；复用色板，原子预览与应用。")
    wardrobe_actions = wardrobe.add_subparsers(dest="wardrobe_action", required=True)
    for name in ("list", "schema", "preview", "apply", "recommend"):
        action = wardrobe_actions.add_parser(name)
        json_flag(action)
        if name == "list":
            action.add_argument("--query", default="", help="例如 灯芯绒、耳夹、鞋型")
            action.add_argument("--kind", choices=("garment", "footwear", "hosiery", "accessory"))
        if name == "recommend":
            scene_input(action)
            action.add_argument("--subject", metavar="ID", help="多人须明确已声明主体，单人可省略")
            action.add_argument("--context", metavar="JSON", help="可选明确季节、场合、天气等离散上下文")
        if name in {"preview", "apply"}:
            scene_input(action)
            action.add_argument("--plan", required=True, metavar="JSON")
            action.add_argument("--replace", action="append", default=[], metavar="PATH")
            if name == "apply":
                action.add_argument("--confirm", metavar="JSON", help="已审阅的 preview JSON；确认其中全部精确替换，不解除锁定。")

def register_template_parser(sub, scene_input, json_flag) -> None:
    templates = sub("template", "显式预览和应用可复用构图模板；不生成图片。")
    template_actions = templates.add_subparsers(dest="template_action", required=True)
    for name, label in (("list", "列出构图模板"), ("show", "查看参数与验收"),
                        ("preview", "模拟应用并返回场景与差异"), ("apply", "应用并只输出新场景")):
        action = template_actions.add_parser(name, help=label)
        json_flag(action)
        if name in {"preview", "apply"}:
            scene_input(action)
        if name == "list":
            action.add_argument("--query", default="", help="按模板名或别名搜索，如 螺旋楼梯")
        if name != "list":
            action.add_argument("template_id", metavar="ID")
        if name in {"preview", "apply"}:
            action.add_argument("--params", required=True, metavar="JSON", help="模板参数对象（- 读 stdin）")
            action.add_argument("--replace", action="append", default=[], metavar="PATH",
                                help="重复指定要主动替换的精确路径；不会解除锁定")

def register_composition_parser(sub, scene_input, json_flag) -> None:
    composition = sub("composition-plan", "单帧多手法分层：保留参数、职责、绑定与作用域；不生成图片。")
    composition_actions = composition.add_subparsers(dest="composition_action", required=True)
    for name in ("schema", "preview", "apply"):
        action = composition_actions.add_parser(name)
        json_flag(action)
        if name != "schema":
            scene_input(action)
            action.add_argument("--plan", required=True, metavar="JSON", help="含 layers 的计划文件")
            action.add_argument("--move", action="append", default=[], metavar="ANCHOR_ID", help="显式授权移动已有锚点，不解除锁定")
        if name == "preview":
            action.add_argument("--summary", action="store_true", help="仅显示手法、变更路径与待确认移动，不重复完整场景")


def dispatch_workflow(command: str, ns: Any, *, read_json, read_object, read_pair, command_error) -> Any:
    """Return a workflow result, or None when the command belongs to the CLI core."""
    if command not in {"plan", "apply-plan", "wardrobe", "template", "composition-plan"}:
        return None
    if command in {"plan", "apply-plan"}:
        from ..intent_planner import apply_plan, plan_intent, summarize_plan, write_new_json
        if command == "plan":
            if ns.request == "-" and ns.scene == "-":
                raise command_error("ambiguous_stdin", "需求与源场景至多一项从 stdin 读取。")
            if bool(ns.request) == bool(ns.text):
                raise command_error("plan_request_required", "选择 REQUEST 文件或 --text 需求之一。")
            request = read_json(ns.request) if ns.request else {"text": ns.text}
            if getattr(ns, "mature", False):
                if type(request) is str:
                    request = {"text":request}
                if type(request) is not dict or request.get("mode", "mature") != "mature":
                    raise command_error("plan_mode_conflict", "文件与 --mature 不同；成熟简报须提供 text。")
                request = dict(request, mode="mature")
            if ns.detail_level:
                if type(request) is str:
                    request = {"text": request}
                if type(request) is not dict:
                    raise command_error("plan_invalid_request", "请求须为 JSON 对象。")
                if "detail_level" in request and request["detail_level"] not in ("core", "professional", "unified"):
                    raise command_error("plan_invalid_detail_level", "detail_level 使用 unified（旧 core / professional 为兼容输入）。")
                request = dict(request, detail_level=ns.detail_level)
            if ns.goal_mode:
                if type(request) is str:
                    request = {"text":request}
                if type(request) is not dict:
                    raise command_error("plan_invalid_request", "请求须为 JSON 对象。")
                if request.get("goal_mode", ns.goal_mode) != ns.goal_mode:
                    raise command_error("plan_goal_mode_conflict", "文件与 --goal-mode 不同，请保留一个明确选择。")
                request = dict(request, goal_mode=ns.goal_mode)
            result = plan_intent(request, scene=read_object(ns.scene) if ns.scene else None)
        else:
            if ns.plan == "-" and ns.scene == "-":
                raise command_error("ambiguous_stdin", "计划与源场景至多一项从 stdin 读取。")
            result = apply_plan(read_object(ns.plan), ns.candidate,
                                scene=read_object(ns.scene) if ns.scene else None)
        if ns.out:
            write_new_json(ns.out, result)
        if command == "plan" and ns.out and not ns.verbose:
            return summarize_plan(result, saved_path=ns.out, source_path=ns.scene)
        return result
    if command == "wardrobe":
        from ..wardrobe_items import confirm_wardrobe, plan_wardrobe, preview_wardrobe, wardrobe_options, wardrobe_schema
        if ns.wardrobe_action == "list":
            if ns.query:
                from ..intent_search import search_wardrobe
                return [row for row in search_wardrobe(ns.query)
                        if not ns.kind or ns.kind in row["kinds"]]
            return wardrobe_options(ns.query, ns.kind)
        if ns.wardrobe_action == "schema":
            return wardrobe_schema()
        if ns.wardrobe_action == "recommend":
            from ..wardrobe_recommendations import recommend_wardrobe
            scene, context = read_pair(ns.scene,ns.context) if ns.context else (read_object(ns.scene),None)
            return recommend_wardrobe(scene,subject=ns.subject,context=context)
        if sum(path == "-" for path in (ns.scene, ns.plan, getattr(ns, "confirm", None))) > 1:
            raise command_error("stdin_conflict", "场景、造型计划、确认文件至多一项使用标准输入。")
        scene, request = read_pair(ns.scene, ns.plan)
        if ns.wardrobe_action == "preview":
            return preview_wardrobe(scene, request, ns.replace)
        if ns.confirm:
            if ns.replace:
                raise command_error("wardrobe_confirmation_invalid", "--confirm 与 --replace 二选一，避免扩大已审阅范围。")
            return confirm_wardrobe(scene, request, read_object(ns.confirm))["scene"]
        return plan_wardrobe(scene, request, ns.replace)["scene"]
    if command == "template":
        from ..scene_templates import get_scene_template, plan_scene_template
        if ns.template_action == "list":
            from ..intent_search import search_templates
            return search_templates(ns.query)
        if ns.template_action == "show":
            return get_scene_template(ns.template_id)
        scene, params = read_pair(ns.scene, ns.params)
        plan = plan_scene_template(scene, ns.template_id, params, ns.replace)
        return plan if ns.template_action == "preview" else plan["scene"]
    from ..composition_plan import composition_plan_schema, plan_composition
    if ns.composition_action == "schema":
        return composition_plan_schema()
    source, request = read_pair(ns.scene, ns.plan)
    result = plan_composition(source, request, move=ns.move,
                              apply=ns.composition_action == "apply")
    if ns.composition_action == "preview" and ns.summary:
        from ..composition_plan import summarize_composition_preview
        return summarize_composition_preview(result)
    return result


# Reviews have two deliberate modes: checklist preview and receipt-based
# verification. The same evidence contract drives dispatch and exit status.
_REVIEW_EVIDENCE = {
    "frame-review": ("observed", "ok"),
    "series-review": ("receipt", "ready"),
}


def review_exit_failed(command: str, ns: Any, result: dict) -> bool:
    evidence, ordinary_status = _REVIEW_EVIDENCE[command]
    if getattr(ns, evidence) is None:
        return bool(ns.strict_production)
    return not result.get("production_ready" if ns.strict_production else ordinary_status)


def dispatch_review(command: str, ns: Any, *, read_object, read_pair, command_error) -> Any:
    evidence, _ = _REVIEW_EVIDENCE[command]
    if ns.strict_production and getattr(ns, evidence) is None:
        raise command_error("production_review_evidence_required",
                            f"--strict-production 须提供 --{evidence}；不带此选项可先生成验收单，不能视为成图交付通过。")
    if command == "series-review":
        from ..series_receipt import review_series, series_review_plan

        if ns.receipt is None:
            if ns.artifact_root is not None:
                raise command_error("missing_series_receipt", "指定 --artifact-root 时亦须提供 --receipt。")
            return series_review_plan(read_object(ns.series))
        series, receipt = read_pair(ns.series, ns.receipt)
        return review_series(series, receipt, artifact_root=ns.artifact_root)
    if command == "frame-review":
        from ..frame_review import frame_review_plan, review_frame

        if ns.previous is not None and ns.observed is None:
            raise command_error("review_previous", "--previous 需配合 --observed；量化对照另外指定 --measure-figures 或 --measure。")
        artifact_mode = ns.artifact_image is not None or ns.artifact_aspect is not None
        if (ns.previous_artifact_image is not None and (ns.previous is None or ns.artifact_image is None)
                or artifact_mode and ns.previous is not None and (ns.artifact_image is None or ns.previous_artifact_image is None)):
            raise command_error("review_previous_artifact", "图像绑定的前后轮对照须同时提供 --artifact-image 和 --previous-artifact-image。")
        if ns.backend is not None and ns.handoff is None:
            raise command_error("review_backend_requires_handoff", "--backend 需配合 --handoff，使用 compile 时保存的回执与原档案。")
        if sum(path == "-" for path in (ns.scene, ns.observed, ns.measure, ns.previous, ns.handoff, ns.backend)) > 1:
            raise command_error("stdin_conflict", "场景、交付回执、观察记录、量化配置、生成端档案至多一项从 stdin 读取。")
        measurements = "figures" if ns.measure_figures else (read_object(ns.measure) if ns.measure else None)
        handoff = read_object(ns.handoff) if ns.handoff is not None else None
        backend_profile = read_object(ns.backend) if ns.backend is not None else None
        if ns.observed is None:
            return frame_review_plan(read_object(ns.scene), measurements=measurements, handoff=handoff,
                                     backend_profile=backend_profile, artifact_image=ns.artifact_image, artifact_aspect=ns.artifact_aspect)
        scene, observations = read_pair(ns.scene, ns.observed)
        if ns.previous is not None:
            from ..frame_review import compare_observations, review_frame_pair
            result, previous = review_frame_pair(scene, observations, read_object(ns.previous),
                                                measurements=measurements, handoff=handoff,
                                                backend_profile=backend_profile, artifact_image=ns.artifact_image, previous_artifact_image=ns.previous_artifact_image,
                                                artifact_aspect=ns.artifact_aspect)
            if artifact_mode and any(row.get("observation_binding") != "local_digest_match" or row.get("artifact_issues")
                                     for row in (previous, result)):
                raise command_error("review_previous_artifact_unverified", "前后轮必须各自核对文件摘要及容器元数据后才比较。")
            result["qualitative_comparison"] = compare_observations(previous, result)
            if measurements:
                from ..frame_measurements import compare_figures
                result["comparison"] = compare_figures(previous, result)
                if result["comparison"]["pause_correction"]:
                    result.pop("correction_prompt", None)
        else:
            result = review_frame(scene, observations, measurements=measurements, handoff=handoff,
                                  backend_profile=backend_profile, artifact_image=ns.artifact_image, artifact_aspect=ns.artifact_aspect)
        return result
