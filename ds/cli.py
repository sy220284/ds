"""CLI boundary for the local visual design toolkit."""

from __future__ import annotations

import argparse
from copy import deepcopy
from difflib import get_close_matches
import json
import math
import os
from pathlib import Path
import re
import sys
import unicodedata
import zipfile
from collections.abc import Sequence
from typing import Any


from .appearance_controls import (
    APPEARANCE_ALIASES, APPEARANCE_AXES, appearance_lock_owner, is_appearance_axis,
    may_clear_marks, no_added_marks,
)


class _CommandError(Exception):
    def __init__(self, code: str, message: str, *, status: int = 2, **details: Any):
        super().__init__(message)
        self.status = status
        self.data = {"ok": False, "error": {"code": code, "message": message, **details}}


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message: str) -> None:
        if "required: command" in message:
            message += "；新手从 ds start 开始，查看可复制的三步流程。"
        raise _CommandError("usage_error", message)


def _positive_int(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("expected an integer greater than zero")
    return number


def _json_flag(parser: argparse.ArgumentParser) -> None:
    # Keep an already-parsed global --json when the subparser has no such flag.
    parser.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="emit machine-readable JSON (also available before the command)")


def _make_parser() -> argparse.ArgumentParser:
    root = _Parser(prog="ds", description="新手先运行 ds start：简报 → 素材/模板 → 校验/导出。离线编译单张画面的提示词。")
    _json_flag(root)
    commands = root.add_subparsers(dest="command", required=True)

    def sub(name: str, help_: str) -> argparse.ArgumentParser:
        parser = commands.add_parser(name, help=help_, description=help_)
        _json_flag(parser)
        return parser

    def scene_input(parser: argparse.ArgumentParser, name: str = "scene") -> None:
        parser.add_argument(name, metavar=name.upper(), help="path to a JSON object (or - for stdin)")

    def layout_control(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--layout-control", action="append", default=[],
                            metavar="FEATURE=POLICY",
                            help="regions or geometry = required or preferred (repeatable)")

    def catalog(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--catalog", metavar="PATH", help="catalog directory or JSON (default: DS_CATALOG)")

    start = sub("start", "新手三步：简报 → 素材/模板 → 校验/导出；不生成图片。")
    start.add_argument("--example", choices=("brief", "params", "selections", "blocking"),
                       help="输出可复制的教学样例 JSON；不修改任何场景")

    discover = sub("discover", "用日常词跨素材、手法与模板查找候选；只检索，不应用或出图。")
    discover_query = discover.add_mutually_exclusive_group(required=True)
    discover_query.add_argument("query", nargs="?", help="例如 回眸、睁眼、螺旋楼梯；与 --query 二选一")
    discover_query.add_argument("--query", dest="query_option", metavar="TEXT",
                                help="与位置查询词等价；离线别名与关键词检索，不同时使用两种入口")
    discover.add_argument("--kind", choices=("asset", "method", "template", "wardrobe"))
    discover.add_argument("--dimension", help="按实际写入维度筛选，例如 头部朝向、gaze、expression")
    discover.add_argument("--limit", type=_positive_int, default=6, metavar="N")
    discover.add_argument("--details", action="store_true", help="展开完整取值和应用条件；默认仅展示候选与下一步")
    discover.add_argument("--profile", choices=("portrait", "product", "scene"),
                          help="可选检索范围；product/scene 不推荐需要人物的选项，混合场景请省略")

    plan = sub("plan", "离线需求计划：只预览候选与缺口，不自动应用素材或模板。")
    plan.add_argument("request", nargs="?", help="精确简报或 {text:需求} JSON 文件；- 读取 stdin")
    plan.add_argument("--text", help="直接传入短句，支持标签式场景/服装/光线等；不是通用语义模型")
    plan.add_argument("--scene", help="为已有场景补空值，已有值、锁定和不适用均保留")
    plan.add_argument("--out", help="另存完整计划 JSON 并显示简要预览；文件已存在则不覆盖")
    plan.add_argument("--detail-level", choices=("core", "professional"), help="新自然简报默认 core；professional 使用完整专业验收，已有场景保留原层级")
    plan.add_argument("--verbose", action="store_true", help="有 --out 时仍显示完整计划；不指定 --out 时总是输出可应用的完整 JSON")
    apply_plan = sub("apply-plan", "显式选择已预览候选，检查原场景未变，再输出新场景。")
    apply_plan.add_argument("plan", help="ds plan 输出的计划 JSON")
    apply_plan.add_argument("--candidate", required=True, help="literal 或计划中列出的 selected")
    apply_plan.add_argument("--scene", help="已有场景计划须传入当前源文件，拒绝过期计划")
    apply_plan.add_argument("--out", help="另存 SceneSpec JSON；文件已存在则不覆盖")

    search = sub("search", "Search local source references; use method list for runnable rules.")
    search.add_argument("query")
    search.add_argument("--limit", type=_positive_int, default=10, metavar="N")
    catalog(search)

    show = sub("show", "Show a source reference by catalog ID; use method schema for rule parameters.")
    show.add_argument("id")
    catalog(show)

    sub("directions", "List opt-in art-direction sets and their fixed visual language.")
    assets = sub("assets", "人物与摄影选值素材库：查找、查看和显式应用，离线运行。")

    def asset_catalog_arg(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--catalog", dest="asset_catalog", default=argparse.SUPPRESS,
                            metavar="JSON", help="使用指定本地素材目录，默认使用内置目录")

    def asset_filters(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--dimension", dest="asset_dimension", default=argparse.SUPPRESS,
                            help="按维度查找，例如 发型、hair、subjects.a.hair")
        parser.add_argument("--tag", dest="asset_tag", default=argparse.SUPPRESS,
                            help="按素材标签筛选")
        parser.add_argument("--query", dest="asset_query", default=argparse.SUPPRESS,
                            help="按名称、值、标签或常用别名搜索，如 回头、期待、屏息")

    asset_catalog_arg(assets)
    asset_filters(assets)
    asset_actions = assets.add_subparsers(dest="asset_action")

    def asset_sub(name: str, description: str) -> argparse.ArgumentParser:
        parser = asset_actions.add_parser(name, help=description, description=description)
        _json_flag(parser)
        asset_catalog_arg(parser)
        return parser

    asset_filters(asset_sub("list", "列出候选素材，可用中文维度筛选。"))
    asset_sub("coverage", "按维度盘点可选素材、参数方法、结构化规格及手填项。")
    atlas = asset_sub("import-atlas", "把明确指定的本地色卡和材质 TSV 变为独立选值目录。")
    atlas.add_argument("--colors", metavar="TSV", help="色彩主册/增补/补遗索引")
    atlas.add_argument("--materials", metavar="TSV", help="材质分类索引")
    atlas.add_argument("--pairs", metavar="TSV", help="材质搭配索引")
    asset_sub("show", "查看素材或预设的值、依赖和适用条件。").add_argument("asset_id", metavar="ID")
    asset_schema = asset_sub("schema", "查看素材格式或某项素材的完整结构。")
    asset_schema.add_argument("asset_id", metavar="ID", nargs="?")
    asset_apply = asset_sub("apply", "把一项明确选择的素材应用到一份场景。")
    scene_input(asset_apply)
    asset_apply.add_argument("asset_id", metavar="ID")
    asset_apply.add_argument("--subject", metavar="ID", help="绑定已声明的目标主体")
    asset_apply.add_argument("--bindings", metavar="JSON", help="道具、对象或角色的绑定文件（- 读 stdin）")
    asset_compose = asset_sub("compose", "原子应用一批选择；出错时不返回部分场景。")
    scene_input(asset_compose)
    asset_compose.add_argument("--selections", required=True, metavar="JSON",
                               help="含 selections 列表的对象文件（- 读 stdin）")

    wardrobe = sub("wardrobe", "逐件选择服装、鞋袜和配饰；复用色板，原子预览与应用。")
    wardrobe_actions = wardrobe.add_subparsers(dest="wardrobe_action", required=True)
    for name in ("list", "schema", "preview", "apply"):
        action = wardrobe_actions.add_parser(name)
        _json_flag(action)
        if name == "list":
            action.add_argument("--query", default="", help="例如 灯芯绒、耳夹、鞋型")
            action.add_argument("--kind", choices=("garment", "footwear", "hosiery", "accessory"))
        if name in {"preview", "apply"}:
            scene_input(action)
            action.add_argument("--plan", required=True, metavar="JSON")
            action.add_argument("--replace", action="append", default=[], metavar="PATH")
            if name == "apply":
                action.add_argument("--confirm", metavar="JSON", help="已审阅的 preview JSON；确认其中全部精确替换，不解除锁定。")

    draft = sub("draft", "Build an editable SceneSpec from an explicit brief, without inventing details.")
    draft.epilog = "从 ds start 查看完整路径；ds start --example brief 输出正确简报结构。"
    scene_input(draft, "brief")
    draft.add_argument("--scene-only", action="store_true", help="return only the editable SceneSpec")
    draft.add_argument("--assets", metavar="JSON", help="显式素材选值文件，格式为 {selections:[...]}（- 读 stdin）")
    draft.add_argument("--asset-catalog", metavar="JSON", help="为 --assets 使用指定本地素材目录")
    art = sub("art-plan", "为明确登记的艺术方向生成可编辑画面方案。")
    scene_input(art, "request")
    relocate = sub("relocate", "换景前列出要复核的字段，或应用逐项确认的换景方案。")
    scene_input(relocate)
    relocate.add_argument("--plan", metavar="JSON")
    cards = sub("visual-cards", "查看从样图提炼的复用手法卡；不是出图。")
    cards.add_argument("card_id", nargs="?", metavar="ID")
    templates = sub("template", "显式预览和应用可复用构图模板；不生成图片。")
    template_actions = templates.add_subparsers(dest="template_action", required=True)
    for name, label in (("list", "列出构图模板"), ("show", "查看参数与验收"),
                        ("preview", "模拟应用并返回场景与差异"), ("apply", "应用并只输出新场景")):
        action = template_actions.add_parser(name, help=label)
        _json_flag(action)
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
    composition = sub("composition-plan", "单帧多手法分层：保留参数、职责、绑定与作用域；不生成图片。")
    composition_actions = composition.add_subparsers(dest="composition_action", required=True)
    for name in ("schema", "preview", "apply"):
        action = composition_actions.add_parser(name)
        _json_flag(action)
        if name != "schema":
            scene_input(action)
            action.add_argument("--plan", required=True, metavar="JSON", help="含 layers 的计划文件")
            action.add_argument("--move", action="append", default=[], metavar="ANCHOR_ID", help="显式授权移动已有锚点，不解除锁定")
        if name == "preview":
            action.add_argument("--summary", action="store_true", help="仅显示手法、变更路径与待确认移动，不重复完整场景")
    frame_recipe = sub("frame-recipe", "应用一个单帧焦点或过肩构图手法。")
    frame_actions = frame_recipe.add_subparsers(dest="frame_recipe_action", required=True)
    for name in ("list", "show", "preview", "apply"):
        action = frame_actions.add_parser(name)
        _json_flag(action)
        if name in {"preview", "apply"}:
            scene_input(action)
        if name != "list":
            action.add_argument("recipe_id", metavar="ID")
        if name in {"preview", "apply"}:
            action.add_argument("--params", required=True, metavar="JSON")
            action.add_argument("--replace", action="append", default=[], metavar="PATH")
    study = sub("light-study", "为同一构图编排六种布光，或三种影调对照的独立画面。")
    scene_input(study)
    study.add_argument("--mode", choices=("light", "tonality"), default="light",
                       help="light 保留原有六灯位；tonality 只改变 grading，输出高长调/中长调/低短调")
    receipt = sub("series-review", "生成逐镜验收单，或检查成图文件与人工观察回执。")
    scene_input(receipt, "series")
    receipt.add_argument("--receipt", metavar="JSON")
    receipt.add_argument("--artifact-root", metavar="DIR")
    coordination = sub("coordination", "Report authored cross-domain coherence and unresolved production domains.")
    scene_input(coordination)
    resolutions = sub("resolutions", "Preview 2K, 4K and 8K planned sizes for a given aspect ratio.")
    resolutions.add_argument("--ratio", required=True, help="width:height, for example 9:16")
    manifest = sub("manifest", "List planned output slots or check supplied file metadata; does not open images.")
    scene_input(manifest)
    manifest.add_argument("--observed", metavar="JSON", help="author-supplied asset metadata")

    frame_review = sub("frame-review", "Export authored visual checks or review a supplied observation record offline.")
    scene_input(frame_review)
    frame_review.add_argument("--observed", metavar="JSON", help="manual check results, not image files")
    frame_review.add_argument("--measure", metavar="JSON", help="optional anchor metrics/tolerances, e.g. {anchors:{id:{height_fraction:0.02}}}; manually observed fractions, no image reading")


    validate = sub("validate", "Validate scene syntax and coverage.")
    scene_input(validate)
    validate.add_argument("--strict", action="store_true", help="require complete applicable scene fields")
    validate.add_argument("--delivery", action="store_true", help="require delivery-ready content and coherent declared references")

    preflight = sub("preflight", "Compare planned image size with an offline renderer capability record.")
    scene_input(preflight)
    preflight.add_argument("--backend", required=True, metavar="JSON",
                           help="declared or observed renderer sizes, without calling it")
    layout_control(preflight)

    compile_ = sub("compile", "Compile a complete scene into a prompt.")
    scene_input(compile_)
    compile_.add_argument("--delivery", action="store_true", help="enable delivery checks before rendering a prompt")
    compile_.add_argument("--prompt-style", choices=("full", "compact", "legacy"), default="full",
                          help="layered full prompt, shorter layered prompt, or legacy grouping")
    compile_.add_argument("--backend", metavar="JSON", help="refuse prompt output unless this plan passes renderer preflight")
    layout_control(compile_)
    compile_.add_argument("--max-chars", type=_positive_int, metavar="N",
                          help="reject a prompt over N Unicode characters; never truncate it")

    variants = sub("variants", "Generate deterministic alternatives for unlocked variable fields.")
    scene_input(variants)
    variants.add_argument("--options", required=True, metavar="PATH", help="JSON choices by field path")
    variants.add_argument("--count", type=_positive_int, default=3, metavar="N")
    variants.add_argument("--seed", type=int, default=0, metavar="N")

    diff = sub("diff", "Compare two scenes by field.")
    scene_input(diff, "before")
    scene_input(diff, "after")

    revise = sub("revise", "Apply targeted changes without losing untouched scene details.")
    scene_input(revise)
    revise.add_argument("--changes", metavar="PATH", help="JSON values by field path; optional goal updates the current brief atomically")
    revise.add_argument("--production", metavar="PATH", help="replace explicitly named editable production sections")
    revise.add_argument("--unlock", action="append", default=[], metavar="FIELD",
                        help="allow one change to this locked field (repeatable)")

    round_ = sub("round", "从旧场景另起一条提示词，不沿用旧锁。")
    scene_input(round_)
    round_.add_argument("--goal", required=True, help="新一轮的画面目标")
    round_.add_argument("--changes", metavar="JSON", help="可选：先在新一轮修改已有字段的值")
    round_.add_argument("--lock", action="append", default=[], metavar="FIELD",
                        help="只为新一轮锁定指定字段，可重复提供")

    merge = sub("merge", "Merge scene defaults and overrides subject to the base locks.")
    scene_input(merge, "base")
    scene_input(merge, "overlay")

    import_ = sub("import-skill", "Build a catalog pack from a local visual-craft-atlas ZIP.")
    import_.add_argument("zip", metavar="ZIP")
    import_.add_argument("--out", required=True, metavar="DIR")
    import_.add_argument("--original-pdf", metavar="PATH")
    import_.add_argument("--supplement-pdf", metavar="PATH")

    reframe = sub("reframe", "Adapt a layout to a target aspect without cutting must-keep subjects.")
    scene_input(reframe)
    reframe.add_argument("--ratio", required=True, help="target width:height, for example 9:16")
    reframe.add_argument("--framing", help="explicit replacement for conflicting shot-orientation wording")
    reframe.add_argument("--plan", action="store_true", help="include viewport, warnings and resulting scene")
    camera_report = sub("camera-report", "Inspect physical lens, orientation, field of view and estimated depth of field.")
    scene_input(camera_report)
    light_report = sub("lighting-report", "Inspect an authored multi-light rig without rendering.")
    scene_input(light_report)
    layout_map = sub("layout-map", "Export authored normalized regions for a compatible generator.")
    scene_input(layout_map)
    audit_series_ = sub("audit-series", "Compare composition choices across a planned series.")
    scene_input(audit_series_, "series")
    audit_series_.add_argument("--baseline", metavar="SCENE", help="also audit locks and style against the specified scene")
    series_plan = sub("series-plan", "Build independent scenes from a base and authored shot beats.")
    scene_input(series_plan)
    series_plan.add_argument("--beats", required=True, metavar="JSON", help="object with a beats array")
    series_plan.add_argument("--delivery", action="store_true", help="require delivery checks for every shot")
    series_plan.add_argument("--prompt-style", choices=("full", "compact", "legacy"), default="full",
                             help="layered full, layered compact, or legacy for every shot")
    series_plan.add_argument("--backend", metavar="JSON",
                             help="refuse all prompts if any shot fails renderer preflight")
    series_plan.add_argument("--asset-catalog", metavar="JSON",
                             help="为每镜明确选择的 assets 使用指定本地素材目录")
    sub("schema", "Print machine-readable scene schema information.")
    method = sub("method", "List and execute parameterized visual techniques without images.")
    actions = method.add_subparsers(dest="method_action", required=True)
    def method_sub(name: str, help_: str) -> argparse.ArgumentParser:
        p = actions.add_parser(name, help=help_)
        _json_flag(p)
        return p
    listing = method_sub("list", "List model-ready rendering rules.")
    listing.add_argument("--query", default="")
    listing.add_argument("--category")
    listing.add_argument("--dimension", help="filter by dimension or Chinese label, e.g. 景别, framing; see method coverage")
    listing.add_argument("--mood", help="按登记的读感候选筛选，例如 恢宏、孤独、梦幻")
    listing.add_argument("--impact", choices=("含蓄", "平衡", "强烈", "极致"), help="按视觉强度筛选")
    method_sub("coverage", "Summarize available rules and adjustable parameters by dimension.")
    spec = method_sub("schema", "Show a rule's typed inputs, defaults and limits.")
    spec.add_argument("id")
    render = method_sub("render", "Convert a rule and its parameters to picture instructions.")
    render.add_argument("id")
    render.add_argument("--params", metavar="JSON", help="path to an override JSON object; - reads stdin")
    render.add_argument("--bundle", action="store_true", help="explicitly select all defaults for an independent appearance method")
    apply = method_sub("apply", "Apply a compiled rule to a scene without changing locked fields.")
    scene_input(apply)
    apply.add_argument("id")
    apply.add_argument("--params", metavar="JSON", help="path to an override JSON object; - reads stdin")
    apply.add_argument("--bundle", action="store_true", help="explicitly select all defaults for an independent appearance method")
    apply.add_argument("--subject", metavar="ID", help="bind a subject-specific rule")
    apply.add_argument("--append", action="store_true", help="keep older plain-text field content")
    batch = method_sub("compose", "Apply multiple independent techniques atomically.")
    scene_input(batch)
    batch.add_argument("--selections", required=True, metavar="JSON",
                       help="object with selections array of id/subject/params/append/bundle records")
    return root


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key!r}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> float:
    raise ValueError(f"not a finite JSON number: {value}")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        return _reject_nonfinite(value)
    return number


def _read_json(path: str) -> Any:
    label = "stdin" if path == "-" else path
    try:
        if path == "-":
            if hasattr(sys.stdin, "buffer"):
                content = sys.stdin.buffer.read().decode("utf-8-sig")
            else:
                content = sys.stdin.read().removeprefix("\ufeff")
        else:
            content = Path(path).read_text(encoding="utf-8-sig")
        result = json.loads(content, object_pairs_hook=_unique_keys,
                            parse_constant=_reject_nonfinite, parse_float=_finite_float)
        # Reject escaped lone surrogates before a scene can produce an invalid UTF-8 prompt.
        json.dumps(result, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError) as exc:
        raise _CommandError("invalid_json", f"{label}: {exc}", source=label) from exc
    return result


def _read_object(path: str) -> dict[str, Any]:
    value = _read_json(path)
    if not isinstance(value, dict):
        label = "stdin" if path == "-" else path
        raise _CommandError("invalid_json", f"{label}: expected a JSON object", source=label)
    return value


def _read_pair(first: str, second: str) -> tuple[dict[str, Any], dict[str, Any]]:
    if first == second == "-":
        raise _CommandError("stdin_conflict", "only one JSON document can be read from stdin")
    return _read_object(first), _read_object(second)


def _source_call(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except (ValueError, zipfile.BadZipFile) as exc:
        raise _CommandError("source_error", str(exc), status=3) from exc


def _checked_scene(scene: dict[str, Any], command: str, *,
                   candidate_index: int | None = None,
                   defer_angle_intent: bool = False) -> dict[str, Any]:
    from .compiler import validate_scene

    validation = validate_scene(scene, strict=False)
    errors = [item for item in validation["issues"] if item["severity"] == "error"]
    deferred = (defer_angle_intent and errors and
                all(item["code"] == "OPTICS_ANGLE_INTENT_CONFLICT" for item in errors))
    if not validation["ok"] and not deferred:
        output = command if candidate_index is None else f"{command} candidate {candidate_index}"
        error = _CommandError("invalid_scene_output", f"{output} would return an invalid scene")
        if candidate_index is not None:
            error.data["error"]["candidate_index"] = candidate_index
        error.data.update(issues=validation["issues"], coverage=validation["coverage"])
        raise error
    return scene


_DIMENSION_NAMES = {
    **APPEARANCE_AXES,
    "pose": "静态姿势", "action": "阶段动作", "expression": "神情",
    "smile": "笑容", "gaze": "眼神视线", "appearance": "外貌",
    "hair": "发型", "clothing": "服装", "interaction": "全局人物互动",
    "subject.interaction": "主体交互",
    "composition": "构图和视觉动线", "framing": "景别与裁切",
    "layout": "主体位置和空间关系", "depth": "纵深",
    "occlusion": "遮挡", "light": "光影", "palette": "配色",
    "material": "材质", "texture": "表面纹理", "scene": "空间和环境",
    "style": "表现风格", "aesthetics": "审美与主次", "focus": "对焦和景深",
    "post": "后期控制", "aspect_ratio": "画幅", "continuity": "图间连续",
    "motion": "静态动势与镜头运动", "camera.angle": "机位",
    "camera.lens_mm": "焦距", "camera.distance": "拍摄距离", "camera.aperture": "光圈",
    "camera.sensor": "感光面", "camera.focus_distance_m": "实际对焦距离",
    "camera.orientation": "相机三轴朝向", "camera.circle_of_confusion_mm": "景深弥散圈",
    "product": "物品", "negative": "排除项",
}
_DIMENSION_ALIASES = {
    **APPEARANCE_ALIASES,
    "pose": ("姿势", "姿态", "静态姿态"), "action": ("动作", "动作阶段"),
    "expression": ("表情", "神态"), "smile": ("笑",), "gaze": ("眼神", "视线", "目光"),
    "appearance": ("长相",), "hair": ("头发",), "clothing": ("穿搭", "服饰"),
    "interaction": ("互动", "人物互动", "全局互动"),
    "subject.interaction": ("主体互动", "人物自身互动"),
    "composition": ("构图", "视觉动线", "构图与视觉动线"),
    "framing": ("景别", "裁切", "取景范围"), "layout": ("布局", "画面布局", "空间关系"),
    "depth": ("空间纵深", "空间层次"), "occlusion": ("遮挡关系",),
    "light": ("光线", "布光", "灯光"), "palette": ("色彩", "颜色"),
    "material": ("材料",), "texture": ("纹理", "表面质感"),
    "scene": ("场景", "环境"), "style": ("风格",), "aesthetics": ("审美",),
    "focus": ("对焦", "景深", "对焦与景深"), "post": ("后期", "后期处理"),
    "aspect_ratio": ("画幅比例", "画面比例", "宽高比"),
    "continuity": ("连续性", "跨图连续性"), "motion": ("运镜", "镜头运动", "动势"),
    "camera.angle": ("镜头角度", "机位角度", "角度"), "camera.lens_mm": ("镜头",),
    "camera.distance": ("机位距离",), "camera.aperture": ("光圈值",),
    "camera.sensor": ("感光面尺寸", "传感器尺寸"),
    "camera.focus_distance_m": ("对焦距离",), "camera.orientation": ("相机朝向", "三轴朝向"),
    "camera.circle_of_confusion_mm": ("弥散圈",), "product": ("物件",), "negative": ("排除",),
}
_AMBIGUOUS_DIMENSIONS = {
    "质感": ("texture", "material"),
    "视角": ("camera.angle", "camera.lens_mm"),
    "镜头语言": ("camera.angle", "framing", "motion", "camera.lens_mm"),
}


def _dimension_key(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()


_DIMENSION_FILTERS = {
    _dimension_key(label): key
    for key, canonical_label in _DIMENSION_NAMES.items()
    for label in (key, canonical_label, *_DIMENSION_ALIASES.get(key, ()))
}


def _resolve_method_dimension(raw: str, paths: set[str]) -> str:
    key = _dimension_key(raw)
    if key in _DIMENSION_FILTERS:
        return _DIMENSION_FILTERS[key]
    if key in paths:
        return key
    alternatives = _AMBIGUOUS_DIMENSIONS.get(key)
    if alternatives is None:
        near = get_close_matches(key, sorted(_DIMENSION_FILTERS), n=10, cutoff=0.6)
        alternatives = tuple(dict.fromkeys(_DIMENSION_FILTERS[name] for name in near))[:3]
    raise _CommandError(
        "unknown_dimension", "未识别该维度。可查看 method coverage，或用 --query 按手法名查找。",
        dimension=raw,
        suggestions=[{"dimension": option, "label": _DIMENSION_NAMES[option]} for option in alternatives],
        next_command=["ds", "method", "coverage", "--json"],
    )


def _axis(path: str) -> str:
    if path.startswith("subjects.") and path.endswith(".interaction"):
        return "subject.interaction"
    return path.rsplit(".", 1)[-1] if path.startswith("subjects.") else path


def _method_command(ns: argparse.Namespace) -> Any:
    from .methods import load_methods, method_schema, render_method

    action = ns.method_action
    if action == "coverage":
        groups = {key: {"dimension": key, "label": label, "primary_rules": 0,
                        "linked_rules": 0, "parameters": set(), "options": [], "linked_options": [], "linked_parameters": set()}
                  for key, label in _DIMENSION_NAMES.items()}
        for item in load_methods().values():
            key = _axis(item["target"])
            target = groups.setdefault(key, {"dimension": key, "label": key,
                                              "primary_rules": 0, "linked_rules": 0, "parameters": set(),
                                              "options": [], "linked_options": [], "linked_parameters": set()})
            target["primary_rules"] += 1
            target["options"].append(item["id"])
            target["parameters"].update(spec.get("label", name) for name, spec in item["params"].items())
            for path, linked_write in item.get("writes", {}).items():
                other = _axis(path)
                if other != key and other in groups:
                    groups[other]["linked_rules"] += 1
                    groups[other]["linked_options"].append(item["id"])
                    if isinstance(linked_write, dict) and linked_write.get("param") in item["params"]:
                        param = linked_write["param"]
                        groups[other]["linked_parameters"].add(item["params"][param].get("label", param))
        from .coverage_inventory import annotate_method_coverage
        return annotate_method_coverage([{"coverage": "selectable" if v["primary_rules"] else
                            "linked" if v["linked_rules"] else
                            "structured" if v["dimension"] in {"layout", "camera.sensor",
                              "camera.focus_distance_m", "camera.orientation", "camera.circle_of_confusion_mm"}
                            else "scene_field_only",
                 **v, "aliases": list(_DIMENSION_ALIASES.get(v["dimension"], ())),
                 "parameters": sorted(v["parameters"]), "options": sorted(v["options"]),
                 "linked_options": sorted(v["linked_options"]),
                 "linked_parameters": sorted(v["linked_parameters"])}
                for v in groups.values()])
    if action == "list":
        from .discovery import discover_methods

        recipes = load_methods()
        paths = {path for item in recipes.values() for path in (item["target"], *item.get("writes", {}))}
        dimension = _resolve_method_dimension(ns.dimension, paths) if ns.dimension is not None else None
        rows = [{"id": item["id"], "name": item["name"], "category": item["category"],
                 "target": item["target"], "dimension": _axis(item["target"]),
                 **({key: deepcopy(item[key]) for key in ("aesthetic_effect", "moods", "impact") if key in item})}
                for item in recipes.values()
                if (not ns.category or item["category"] == ns.category)
                and (not ns.mood or any(ns.mood in mood for mood in item.get("moods", [])))
                and (not ns.impact or item.get("impact") == ns.impact)
                and (not dimension or dimension in {_axis(item["target"]), item["target"]}
                     or any(dimension in {p, _axis(p)} for p in item.get("writes", {})))]
        if dimension:
            for row in rows:
                method = recipes[row["id"]]
                primary_match = dimension in {_axis(method["target"]), method["target"]}
                matched_writes = [p for p in method.get("writes", {}) if dimension in {p, _axis(p)}]
                row.update(matched_by="primary" if primary_match else "linked",
                           matched_write_paths=matched_writes)
        return discover_methods(rows, ns.query)
    if action == "schema":
        return method_schema(ns.id)
    if action == "render":
        return render_method(ns.id, _read_object(ns.params) if ns.params else None, bundle=ns.bundle)
    if action == "compose":
        scene, selection = _read_pair(ns.scene, ns.selections)
        return _compose_methods(scene, selection, render_method)
    scene, params = (_read_pair(ns.scene, ns.params) if ns.params else (_read_object(ns.scene), None))
    result = render_method(ns.id, params, bundle=ns.bundle)
    return _apply_method(scene, result, subject=ns.subject, append=ns.append, overrides=params)


def _compose_methods(scene: dict[str, Any], selection: dict[str, Any], render, *,
                     defer_angle_intent: bool = False) -> dict[str, Any]:
    options = selection.get("selections")
    if set(selection) != {"selections"} or type(options) is not list or not 1 <= len(options) <= 64:
        raise _CommandError("invalid_selections", "expected selections array with 1–64 technique records")
    touched: set[str] = set()
    current = scene
    for index, choice in enumerate(options, 1):
        if (type(choice) is not dict or set(choice) - {"id", "subject", "params", "append", "bundle"}
                or not isinstance(choice.get("id"), str)
                or ("subject" in choice and not isinstance(choice["subject"], str))
                or ("params" in choice and type(choice["params"]) is not dict)
                or ("append" in choice and type(choice["append"]) is not bool)
                or ("bundle" in choice and type(choice["bundle"]) is not bool)):
            raise _CommandError("invalid_selection", "invalid id/subject/params/append/bundle record", selection_index=index)
        result = (render(choice["id"], choice.get("params"), bundle=True) if choice.get("bundle", False)
                  else render(choice["id"], choice.get("params")))
        subject = choice.get("subject")
        primary = result["target"].replace("{subject}", subject or "")
        paths = {primary, *(path.replace("{subject}", subject or "") for path in result.get("writes", {}))}
        if result.get("parameter_mode") == "sparse" and not result["parameters"]:
            paths = set()
        overlap = touched & paths
        if overlap - ({primary} if choice.get("append", False) and not is_appearance_axis(primary) else set()):
            raise _CommandError("method_compose_overlap", "more than one choice writes the same field",
                                paths=sorted(overlap), selection_index=index)
        current = _apply_method(current, result, subject=subject, append=choice.get("append", False),
                                overrides=choice.get("params"), defer_angle_intent=defer_angle_intent)
        touched |= paths
    return current


def _with_framing_text(current: Any, description: str) -> Any:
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
    )

    fields = scene["fields"]
    object_labels = gaze_object_labels(scene)
    target = explicit_gaze_target(fields, path)
    subjects = {key.split(".")[1] for key in fields if key.startswith("subjects.") and key.count(".") == 2}
    directive = rule.get("gaze", {})
    mode = directive.get("mode")

    def ensure_compatible(requested: str) -> None:
        if (target is not None and gaze_target_key(requested, subjects, object_labels)
                != gaze_target_key(target, subjects, object_labels)):
            raise _CommandError(
                "method_gaze_target_conflict",
                "technique gaze target conflicts with the declared target; revise both declarations first",
                path=path, method_id=rule["id"], declared=target, requested=requested,
            )

    if mode == "camera":
        ensure_compatible(CAMERA_GAZE_TARGET)
        target = target or CAMERA_GAZE_TARGET
    elif mode == "preserve" and target is not None:
        param = directive["param"]
        if overrides is not None and param in overrides:
            ensure_compatible(overrides[param])
        values = {**rule["parameters"], param: gaze_target_label(target, subjects, object_labels)}
        instruction = render_method(rule["id"], values)["instruction"]
    elif target is not None:
        raise _CommandError(
            "method_gaze_target_unresolved",
            "technique has no verifiable target binding for this structured gaze",
            path=path, method_id=rule["id"],
        )

    structured = type(current) is dict and "target" in current
    if append and current is not None and not structured and current != CAMERA_GAZE_TARGET:
        raise _CommandError(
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


def _apply_method(scene: dict[str, Any], result: dict[str, Any], *,
                  subject: str | None, append: bool, overrides: dict | None = None,
                  defer_angle_intent: bool = False) -> dict[str, Any]:
    # A draft may be incomplete, but existing hard conflicts must not be concealed.
    original = _checked_scene(scene, "method apply input", defer_angle_intent=defer_angle_intent)
    fields = original["fields"]
    paths = [result["target"], *result.get("writes", {})]
    needs_subject = any("{subject}" in path for path in paths)
    if needs_subject and not subject:
        raise _CommandError("method_subject_required", "pass --subject ID for this subject rule")
    if subject is not None and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", subject):
        raise _CommandError("method_subject_invalid", "subject must be a lowercase identifier")
    if subject is not None and not needs_subject:
        raise _CommandError("method_subject_unused", "this rule does not target a subject")
    if needs_subject and not any(path.startswith(f"subjects.{subject}.") for path in fields):
        raise _CommandError("method_subject_not_found", "declare the subject in the scene first", subject=subject)
    resolve = lambda path: path.replace("{subject}", subject or "")
    primary = resolve(result["target"])
    if result.get("parameter_mode") == "sparse" and not result["parameters"]:
        return deepcopy(scene)
    if append and is_appearance_axis(primary):
        raise _CommandError("method_appearance_append", "同一外貌维度不叠加冲突选项；请改用替换或选择另一个维度。", path=primary)
    writes = {resolve(path): value for path, value in result.get("writes", {}).items()}
    if primary in writes:
        raise _CommandError("method_duplicate_target", f"rule has two writes to {primary}")
    writes[primary] = result["instruction"]
    actors = []
    if primary == "interaction":
        actors = [value for key, value in sorted(result.get("parameters", {}).items())
                  if re.fullmatch(r"actor_[a-z]", key)]
        subjects = {p.split(".")[1] for p in fields if p.startswith("subjects.") and p.count(".") == 2}
        if any(type(actor) is not str or actor not in subjects for actor in actors):
            raise _CommandError("method_unknown_actor", "interaction actors must be declared subjects",
                                actors=actors)
        if len(actors) != len(set(actors)):
            raise _CommandError("method_duplicate_actor", "each interaction role needs a distinct subject",
                                actors=actors)
    candidate = deepcopy(scene)
    for path, value in writes.items():
        existing = fields.get(path, {})
        semantic_owner = appearance_lock_owner(scene, path)
        if path == primary and no_added_marks(result) and (
            semantic_owner or existing.get("locked") or existing.get("status") == "not_applicable"
            or (existing.get("value") is not None and not may_clear_marks(existing))
        ):
            continue
        if semantic_owner:
            raise _CommandError("locked_field", "该外貌细节受上级字段或身份规格保护。", path=path, related_path=semantic_owner)
        if existing.get("locked"):
            raise _CommandError("locked_field", f"rule cannot change locked field {path}", path=path)
        if existing.get("status") == "not_applicable":
            raise _CommandError("not_applicable", f"rule cannot fill an inapplicable field {path}", path=path)
        source = f'method:{result["id"]}'
        current = existing.get("value")
        if path == primary and "parameter_mode" in result:
            from .methods import merge_sparse_appearance
            value, source = merge_sparse_appearance(existing, result)
        elif path == primary == "focus" and result["id"] in {
            "ds-spatial-parallel-projection", "ds-spatial-oblique-projection", "ds-spatial-isometric-projection"
        }:
            from .spatial_perception import projection_value
            value = projection_value(result, current, append=append)
        elif path.startswith("subjects.") and path.endswith(".gaze"):
            gaze_rule = result if path == primary else {"id": result["id"]}
            value = _apply_gaze_method(
                original, path, current, value, gaze_rule, overrides if path == primary else None,
                append and path == primary,
            )
            if append and path == primary and current is not None and existing.get("source"):
                source = existing["source"] + " + " + source
        elif (path == "light" and type(current) is dict and type(value) is str
              and {"lights", "controls"} & current.keys()):
            raise _CommandError("method_structured_light",
                                "文字配方不能替换已声明的灯组或光区关系；用 method render 查看做法，再在结构化光线字段中调整。",
                                path=path)
        elif (path == "palette" and type(current) is dict and type(value) is str
              and current.keys() - {"description"}):
            raise _CommandError("method_structured_palette",
                                "文字配方不能替换已声明的配色关系；用 method render 查看做法，再在 palette 中调整色彩角色及光源绑定。",
                                path=path)
        elif path == primary == "interaction" and (actors or isinstance(current, dict)):
            value_before = deepcopy(current) if isinstance(current, dict) else {}
            declared = value_before.get("participants", [])
            if actors and declared and set(actors) != set(declared):
                raise _CommandError("method_actor_conflict", "selected actors disagree with existing interaction participants",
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
            value = (_with_framing_text(current, value) if path == "framing" and not append
                     else {**current, "description": value})
        elif append and path == primary and current is not None:
            if not isinstance(current, str):
                raise _CommandError("method_append_nontext", f"append requires an existing text field: {path}", path=path)
            value = existing["value"] + "；" + value
            if existing.get("source"):
                source = existing["source"] + " + " + source
        candidate["fields"][path] = {"value": value,
                                     "status": "variable" if existing.get("status") == "variable" else "specified",
                                     "source": source}
    return _checked_scene(candidate, "method apply", defer_angle_intent=defer_angle_intent)


def _layout_policy(options: list[str]) -> dict[str, str] | None:
    if not options:
        return None
    from .render_preflight import LAYOUT_FEATURES, LAYOUT_POLICIES

    policy = {}
    for option in options:
        feature, _, setting = option.partition("=")
        if feature not in LAYOUT_FEATURES or setting not in LAYOUT_POLICIES or feature in policy:
            raise _CommandError("invalid_layout_control",
                                "每个 regions 或 geometry 只能设置一次，取 required 或 preferred。")
        policy[feature] = setting
    return policy


def _prepare_render_prompt(compiled: dict[str, Any], prompt_style: str,
                           backend: dict[str, Any] | None, *, beat_index: int | None = None,
                           layout_policy: dict[str, str] | None = None) -> dict[str, Any]:
    if not compiled.get("ok"):
        return compiled
    preflight = None
    if backend is not None:
        from .render_preflight import preflight_render

        preflight = preflight_render(compiled["scene"], backend, layout_policy=layout_policy)
        if not preflight["ok"]:
            position = {} if beat_index is None else {"beat_index": beat_index}
            message = ("必需的布局控制未通过，不输出纯文字提示词作为替代。"
                       if preflight["status"] == "layout_blocked"
                       else "预检未确认原生尺寸，不输出可直接投送的提示词。")
            error = _CommandError("render_preflight_blocked", message, **position)
            error.data["preflight"] = preflight
            raise error
    if isinstance(compiled.get("prompt_blocks"), list) and compiled["prompt_blocks"]:
        if prompt_style == "compact":
            from .compact_prompt import compact_prompt

            compiled = compact_prompt(compiled)
        elif prompt_style == "full":
            from .compact_prompt import layered_prompt

            compiled = layered_prompt(compiled)
    if preflight is not None:
        compiled["render_preflight"] = preflight
    return compiled


def _series_plan(base: dict[str, Any], spec: dict[str, Any], *, delivery: bool = False,
                 prompt_style: str = "full", backend: dict[str, Any] | None = None,
                 asset_catalog_path: str | None = None) -> dict[str, Any]:
    from .compiler import compile_scene
    from .methods import render_method
    from .series import audit_series
    from .workflow import WorkflowError, diff_scenes, revise_scene
    from .production import apply_production_patch, production_series_audit

    beats = spec.get("beats")
    if not {"beats"} <= set(spec) or set(spec) - {"beats", "variation"} or type(beats) is not list or not 1 <= len(beats) <= 32:
        raise _CommandError("invalid_series_beats", "expected an object with 1–32 beats")
    if asset_catalog_path is not None and not any(type(beat) is dict and "assets" in beat for beat in beats):
        raise _CommandError("asset_selection_required", "--asset-catalog 需搭配至少一镜明确的 assets。")
    chosen_catalog = None
    base = _checked_scene(base, "series-plan base")
    variation = spec.get("variation")
    if "variation" in spec:
        from .series_variation import prepare_variation
        try:
            base = prepare_variation(base, variation, len(beats))
        except WorkflowError as exc:
            raise _CommandError(exc.code, str(exc), path=exc.path) from exc
    production = base.get("production", {})
    count = production.get("delivery", {}).get("count") if isinstance(production, dict) else None
    if count is not None and count != len(beats):
        raise _CommandError("series_delivery_count_mismatch",
                            "制作规格的独立图数须等于镜头数。",
                            expected_count=count, actual_count=len(beats))
    indexes: set[str] = set()
    scenes, captions = [], []
    for index, beat in enumerate(beats, 1):
        if (type(beat) is not dict or set(beat) - {"id", "purpose", "selections", "changes", "production", "assets"}
                or type(beat.get("id")) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", beat["id"])
                or beat["id"] in indexes or type(beat.get("purpose")) is not str
                or not beat["purpose"].strip() or len(beat["purpose"]) > 300
                or not {"selections", "changes", "production", "assets"}.intersection(beat)
                or type(beat.get("selections", [])) is not list
                or type(beat.get("changes", {})) is not dict
                or ("assets" in beat and (type(beat["assets"]) is not list or not beat["assets"]))):
            raise _CommandError("invalid_series_beat", "每镜需唯一 ID、画面目标和至少一种明确改动；assets 须为非空列表。",
                                beat_index=index)
        indexes.add(beat["id"])
        # Each shot starts from the same locked source, never from the previous shot.
        work = deepcopy(base)
        work["goal"] = beat["purpose"]
        changes, selections = beat.get("changes", {}), beat.get("selections", [])
        asset_selections = beat.get("assets", [])
        method_paths: set[str] = set()
        try:
            # Prove every explicit field belongs to the authored base and its locks.
            # Do not validate half of a coordinated edit (e.g. gaze plus interaction).
            # purpose is the explicit new beat goal, not stale base prose.
            # Include it in the atomic revision so field synchronization cannot
            # rewrite an authored shot summary (and invalidate its receipt).
            revised = revise_scene(work, {**changes, "goal": beat["purpose"]}) if changes else work
        except WorkflowError as exc:
            raise _CommandError(exc.code, str(exc), beat_index=index, path=exc.path) from exc
        if selections:
            def compose_with_beat_guard(source: dict[str, Any]) -> dict[str, Any]:
                choices = iter(selections)

                def checked_render(identity: str, params: dict | None, *, bundle: bool = False) -> dict:
                    # _compose_methods validates each selection before invoking this
                    # callback. Guard its exact resolved paths before applying it.
                    choice = next(choices)
                    rule = render_method(identity, params, bundle=bundle)
                    subject = choice.get("subject", "")
                    if rule.get("parameter_mode") == "sparse" and not rule["parameters"]:
                        return rule
                    for template in (rule["target"], *rule.get("writes", {})):
                        path = template.replace("{subject}", subject)
                        method_paths.add(path)
                        if path in changes:
                            raise _CommandError(
                                "beat_write_overlap",
                                f"choose either a method or an explicit change for {path}",
                                beat_index=index, path=path, method_id=identity,
                            )
                    return rule

                return _compose_methods(source, {"selections": selections}, checked_render,
                                        defer_angle_intent="camera.orientation" in changes)

            try:
                if "camera.orientation" in changes:
                    # Check the unchanged base. After that, defer only old-pitch
                    # vs new-description conflicts until the prepared orientation
                    # is restored and strict compilation checks the full beat.
                    _checked_scene(work, "series-plan base")
                work = compose_with_beat_guard(work)
            except _CommandError as exc:
                exc.data["error"]["beat_index"] = index
                raise
            except ValueError as exc:
                raise _CommandError(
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
                work = apply_production_patch(work, beat["production"], beat=True)
            except WorkflowError as exc:
                raise _CommandError(exc.code, str(exc), beat_index=index, path=exc.path) from exc
        actual_asset_writes = []
        if asset_selections:
            from .assets import apply_assets, load_asset_catalog

            forbidden = set(changes) | method_paths | {f"production.{key}" for key in beat.get("production", {})}
            try:
                if chosen_catalog is None:
                    chosen_catalog = load_asset_catalog(asset_catalog_path)
                applied = apply_assets(work, asset_selections, catalog=chosen_catalog,
                                       forbidden_paths=sorted(forbidden))
            except ValueError as exc:
                code = getattr(exc, "code", "invalid_asset_selection")
                path = getattr(exc, "path", None)
                details = getattr(exc, "details", None) or {}
                related = details.get("related_path")
                collision = code == "asset_conflict" and related in forbidden
                info = {"paths": sorted({path, related} - {None})} if collision else {}
                if details:
                    info["details"] = details
                raise _CommandError("beat_write_overlap" if collision else code, str(exc),
                                    beat_index=index, path=path, **info) from exc
            actual_asset_writes = [row["path"] for row in diff_scenes(work, applied)]
            work = applied
        compiled = compile_scene(work, delivery=delivery)
        if not compiled["ok"]:
            error = _CommandError("invalid_beat_output", "shot does not compile in strict mode", beat_index=index)
            error.data.update(issues=compiled["issues"], coverage=compiled["coverage"])
            raise error
        compiled = _prepare_render_prompt(compiled, prompt_style, backend, beat_index=index)
        scenes.append(work)
        shot = {"id": beat["id"], "purpose": beat["purpose"], "prompt": compiled["prompt"]}
        if asset_selections:
            shot["asset_changes"] = actual_asset_writes
        if "render_preflight" in compiled:
            shot["render_preflight"] = compiled["render_preflight"]
        if "prompt_style" in compiled:
            shot["prompt_style"] = compiled["prompt_style"]
        captions.append(shot)
    audit = audit_series(scenes, baseline=base, variation=variation)
    if variation is not None and audit.get("variation", {}).get("violations"):
        issue = audit["variation"]["violations"][0]
        failure = _CommandError(issue["code"], "系列超出明确的变化范围或额度，未输出任何镜头。",
                                beat_index=issue["index"] + 1, path=issue.get("path"))
        failure.data["audit"] = audit
        raise failure
    if not audit.get("ok") or not audit["continuity"]["ok"]:
        failure = _CommandError("series_continuity_conflict", "series violates the authored baseline; no shots were emitted")
        failure.data["audit"] = audit
        raise failure
    production_audit = production_series_audit(scenes, baseline=base)
    if production_audit is not None:
        if not production_audit["ok"]:
            failure = _CommandError("series_production_conflict", "制作规格的跨镜检查失败，未输出任何镜头。")
            failure.data["production"] = production_audit
            raise failure
        audit["production"] = production_audit
    return {"scenes": scenes, "shots": captions, "audit": audit, **({"variation": variation} if variation is not None else {})}


_ASSET_FILTERS = ("asset_dimension", "asset_tag", "asset_query")


def _asset_bare(ns: argparse.Namespace) -> bool:
    return ns.asset_action is None and not any(hasattr(ns, name) for name in (*_ASSET_FILTERS, "asset_catalog"))


def _asset_selections(data: dict[str, Any]) -> list[dict[str, Any]]:
    choices = data.get("selections")
    if set(data) != {"selections"} or type(choices) is not list or not choices:
        raise _CommandError("asset_invalid_selections", "素材选择须为含非空 selections 列表的 JSON 对象。")
    # The engine checks individual selections, expansion bounds and blockages.
    return choices


def _asset_command(ns: argparse.Namespace) -> Any:
    from .assets import apply_asset, apply_assets, asset_schema, list_assets, load_asset_catalog, show_asset

    action = ns.asset_action
    filters = {name.removeprefix("asset_"): getattr(ns, name, None) for name in _ASSET_FILTERS}
    if action not in (None, "list") and any(value is not None for value in filters.values()):
        raise _CommandError("asset_invalid_filters", "维度、标签和关键词只用于列出候选素材。")
    if _asset_bare(ns) or (action == "schema" and ns.asset_id is None):
        return asset_schema()
    if action == "import-atlas":
        from .atlas_import import import_atlas

        if getattr(ns, "asset_catalog", None):
            raise _CommandError("asset_invalid_input", "导入只读显式 TSV，不会写入或合并已有目录。")
        filenames = {key: getattr(ns, key) for key in ("colors", "materials", "pairs")}
        if sum(path == "-" for path in filenames.values()) > 1:
            raise _CommandError("ambiguous_stdin", "最多一个图集索引从 stdin 读取。")
        return import_atlas(**{key: None if path is None else (
            sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8-sig")
        ) for key, path in filenames.items()})
    catalog = load_asset_catalog(getattr(ns, "asset_catalog", None))
    if action in (None, "list"):
        return list_assets(catalog, **filters)
    if action == "coverage":
        from .assets import asset_coverage

        return asset_coverage(catalog)
    if action in ("show", "schema"):
        return show_asset(catalog, ns.asset_id)
    if action == "compose":
        scene, selections = _read_pair(ns.scene, ns.selections)
        result = apply_assets(scene, _asset_selections(selections), catalog=catalog)
    else:
        scene, bindings = (_read_pair(ns.scene, ns.bindings) if ns.bindings else (_read_object(ns.scene), None))
        result = apply_asset(scene, ns.asset_id, subject=ns.subject, bindings=bindings, catalog=catalog)
    return _checked_scene(result, f"assets {action}")


def _require_report_capability(scene: dict, command: str) -> None:
    """Use the same readiness reasons shown by validate; never fill optional data."""
    from .compiler import validate_scene

    capability = validate_scene(scene)['capabilities'][command]
    if not capability['ready']:
        issue = capability['issues'][0]
        raise _CommandError(issue['code'], issue['message'],
                            **{key: value for key, value in issue.items() if key not in ('code', 'message')})


def _plain_asset_guide(schema: dict[str, Any]) -> str:
    labels = "、".join(schema["dimensions"].values())
    return (
        "人物与摄影选值素材库（离线）\n"
        "查发型：ds assets --dimension 发型 --json\n"
        "查看素材：ds assets show ID --json\n"
        "填入简报：ds draft BRIEF --assets SELECTIONS --json\n"
        "查看字段：ds assets schema --json\n"
        f"可查维度：{labels}"
    )


def _dispatch(ns: argparse.Namespace) -> Any:
    command = ns.command
    if command == "start":
        from .onboarding import example, guide
        return example(ns.example) if ns.example else guide()


    if command in {"plan", "apply-plan"}:
        from .intent_planner import plan_intent, apply_plan, write_new_json, summarize_plan
        if command == "plan":
            if bool(ns.request) == bool(ns.text):
                raise _CommandError("plan_request_required", "选择 REQUEST 文件或 --text 需求之一。")
            request = _read_json(ns.request) if ns.request else {"text": ns.text}
            if ns.detail_level:
                if type(request) is str:
                    request = {"text": request}
                if type(request) is not dict:
                    raise _CommandError("plan_invalid_request", "请求须为 JSON 对象。")
                if request.get("detail_level", ns.detail_level) != ns.detail_level:
                    raise _CommandError("plan_detail_conflict", "文件与 --detail-level 不同，请保留一个明确选择。")
                request = dict(request, detail_level=ns.detail_level)
            result = plan_intent(request, scene=_read_object(ns.scene) if ns.scene else None)
        else:
            result = apply_plan(_read_object(ns.plan), ns.candidate,
                                scene=_read_object(ns.scene) if ns.scene else None)
        if ns.out:
            write_new_json(ns.out, result)
        if command == "plan" and ns.out and not ns.verbose:
            return summarize_plan(result, saved_path=ns.out, source_path=ns.scene)
        return result
    if command == "discover":
        from .intent_search import discover_choices
        query = ns.query if ns.query is not None else ns.query_option
        if not query.strip():
            raise _CommandError("invalid_query", "请填写动作、状态或构图词，例如 回眸、屏息、螺旋楼梯。")
        return discover_choices(query, kind=ns.kind, dimension=ns.dimension, limit=ns.limit,
                                details=ns.details, profile=ns.profile)
    if command == "assets":
        return _asset_command(ns)
    if command == "wardrobe":
        from .wardrobe_items import wardrobe_options, wardrobe_schema, plan_wardrobe, preview_wardrobe, confirm_wardrobe
        if ns.wardrobe_action == "list":
            if ns.query:
                from .intent_search import search_wardrobe
                return [row for row in search_wardrobe(ns.query)
                        if not ns.kind or ns.kind in row['kinds']]
            return wardrobe_options(ns.query, ns.kind)
        if ns.wardrobe_action == "schema":
            return wardrobe_schema()
        scene, request = _read_pair(ns.scene, ns.plan)
        if ns.wardrobe_action == "preview":
            return preview_wardrobe(scene, request, ns.replace)
        if ns.confirm:
            if ns.replace:
                raise _CommandError("wardrobe_confirmation_invalid", "--confirm 与 --replace 二选一，避免扩大已审阅范围。")
            return confirm_wardrobe(scene, request, _read_object(ns.confirm))["scene"]
        return plan_wardrobe(scene, request, ns.replace)["scene"]
    if command == "art-plan":
        from .art_plan import build_art_plan

        return build_art_plan(_read_object(ns.request))
    if command == "relocate":
        from .relocate import relocate_scene, relocation_requirements

        if ns.plan is None:
            return relocation_requirements(_read_object(ns.scene))
        scene, plan = _read_pair(ns.scene, ns.plan)
        return _checked_scene(relocate_scene(scene, plan), command)
    if command == "visual-cards":
        from .visual_cards import get_visual_card, list_visual_cards

        return get_visual_card(ns.card_id) if ns.card_id is not None else list_visual_cards()
    if command == "composition-plan":
        from .composition_plan import composition_plan_schema, plan_composition
        if ns.composition_action == "schema":
            return composition_plan_schema()
        source, request = _read_pair(ns.scene, ns.plan)
        result = plan_composition(source, request, move=ns.move,
                                  apply=ns.composition_action == "apply")
        if ns.composition_action == "preview" and ns.summary:
            from .composition_plan import summarize_composition_preview
            return summarize_composition_preview(result)
        return result
    if command == "template":
        from .scene_templates import get_scene_template, list_scene_templates, plan_scene_template

        if ns.template_action == "list":
            from .intent_search import search_templates
            return search_templates(ns.query)
        if ns.template_action == "show":
            return get_scene_template(ns.template_id)
        scene, params = _read_pair(ns.scene, ns.params)
        plan = plan_scene_template(scene, ns.template_id, params, ns.replace)
        return plan if ns.template_action == "preview" else plan["scene"]
    if command == "frame-recipe":
        from .frame_recipes import get_frame_recipe, list_frame_recipes, plan_frame_recipe

        if ns.frame_recipe_action == "list":
            return list_frame_recipes()
        if ns.frame_recipe_action == "show":
            return get_frame_recipe(ns.recipe_id)
        scene, params = _read_pair(ns.scene, ns.params)
        plan = plan_frame_recipe(scene, ns.recipe_id, params, ns.replace)
        return plan if ns.frame_recipe_action == "preview" else plan["scene"]
    if command == "light-study":
        from .light_study import build_light_study

        return build_light_study(_read_object(ns.scene), mode=ns.mode)
    if command == "series-review":
        from .series_receipt import review_series, series_review_plan

        if ns.receipt is None:
            if ns.artifact_root is not None:
                raise _CommandError("missing_series_receipt", "指定 --artifact-root 时亦须提供 --receipt。")
            return series_review_plan(_read_object(ns.series))
        series, receipt = _read_pair(ns.series, ns.receipt)
        return review_series(series, receipt, artifact_root=ns.artifact_root)
    if command == "reframe":
        from .layout import reframe_plan

        scene = _checked_scene(_read_object(ns.scene), "reframe input")
        if ns.framing is not None:
            from .workflow import revise_scene

            previous = scene.get("fields", {}).get("framing", {}).get("value")
            scene = revise_scene(scene, {"framing": _with_framing_text(previous, ns.framing)})
        plan = reframe_plan(scene, ns.ratio)
        _checked_scene(plan["scene"], "reframe")
        if ns.plan:
            return plan
        orientation = [item for item in plan["warnings"] if item["code"] == "REFRAME_ORIENTATION_TEXT"]
        if orientation:
            failure = _CommandError(
                "reframe_orientation_text",
                "existing wording conflicts with the new ratio; inspect --plan, use --framing, "
                "or revise the conflicting field before compiling",
            )
            failure.data["issues"] = orientation
            raise failure
        return plan["scene"]
    if command == "camera-report":
        from .optics import camera_report

        scene = _checked_scene(_read_object(ns.scene), "camera-report")
        return camera_report(scene["fields"])
    if command == "lighting-report":
        from .global_look_controls import format_look_controls, split_look_controls
        from .lighting import format_light_settings, format_light_visual

        scene = _checked_scene(_read_object(ns.scene), "lighting-report")
        _require_report_capability(scene, "lighting-report")
        entry = scene["fields"].get("light", {})
        value = entry.get("value")
        base, controls = split_look_controls("light", value)
        result = {"rig": value, "visual": format_light_visual(base), "settings": format_light_settings(base)}
        if controls is not None:
            result["authored_controls"] = format_look_controls("light", value, scene["fields"])
        return result
    if command == "series-plan":
        if [ns.scene, ns.beats, ns.backend].count("-") > 1:
            raise _CommandError("ambiguous_stdin", "场景、镜头计划和生成端规格至多一项可从 stdin 读取。")
        return _series_plan(*_read_pair(ns.scene, ns.beats), delivery=ns.delivery, prompt_style=ns.prompt_style,
                            backend=_read_object(ns.backend) if ns.backend else None,
                            asset_catalog_path=ns.asset_catalog)
    if command == "layout-map":
        scene = _checked_scene(_read_object(ns.scene), "layout-map")
        _require_report_capability(scene, "layout-map")
        entry = scene["fields"].get("layout", {})
        authored = entry["value"]
        ratio = scene["fields"].get("aspect_ratio", {}).get("value")
        result = {"layout_map_version": 1, "coordinate_system": "normalized xywh; top-left origin",
                "aspect_ratio": ratio,
                "regions": [{**item, "keep": item.get("keep", True)} for item in authored["anchors"]],
                "safe": authored.get("safe", {}), "reserved": authored.get("reserved", []),
                "relations": authored.get("relations", []), "attention": authored.get("attention", [])}
        from .global_layout_controls import global_layout_report, layout_for_global_prompt

        authored_controls = global_layout_report(scene)
        if authored_controls:
            # Export the same frame that the compiler describes, not off-frame
            # working anchors or unprotected source coordinates as controls.
            projected = layout_for_global_prompt(scene)
            kept_ids = {item["id"] for item in projected["anchors"]}
            result["excluded_region_ids"] = sorted(item["id"] for item in authored["anchors"]
                                                  if item["id"] not in kept_ids)
            result["regions"] = [{**item, "keep": item.get("keep", True)} for item in projected["anchors"]]
            result["authored_controls"] = authored_controls
        return result
    if command == "audit-series":
        from .series import audit_series

        if ns.baseline is not None and ns.series == ns.baseline == "-":
            raise _CommandError("ambiguous_stdin", "series and baseline cannot both read stdin")
        series = _read_json(ns.series)
        variation = None
        if isinstance(series, dict):
            is_plan = (set(series) in ({"scenes", "shots", "audit"}, {"scenes", "shots", "audit", "variation"})
                       and isinstance(series["shots"], list) and isinstance(series["audit"], dict))
            if set(series) != {"scenes"} and not is_plan:
                raise _CommandError("series_invalid", "expected a scene array, scenes object, or series-plan output")
            # Recompute from scenes and explicit policy; never trust saved reports/captions.
            if "variation" in series:
                if type(series["variation"]) is not dict:
                    raise _CommandError("invalid_variation_policy", "variation 须为显式配置对象")
                variation = series["variation"]
            series = series["scenes"]
        baseline = _checked_scene(_read_object(ns.baseline), "audit baseline") if ns.baseline else None
        result = audit_series(series, baseline=baseline, variation=variation)
        if result.get("ok"):
            from .production import production_series_audit
            report = production_series_audit(series, baseline)
            if report is not None:
                result["production"] = report
                result["ok"] = result["ok"] and report["ok"]
            if baseline is not None:
                result["ok"] = result["ok"] and result["continuity"]["ok"]
        return result
    if command == "method":
        return _method_command(ns)
    if command in {"search", "show"}:
        catalog_path = ns.catalog if ns.catalog is not None else os.environ.get("DS_CATALOG")
        runnable = (["ds", "method", "list", f"--query={ns.query}", "--json"] if command == "search"
                    else ["ds", "method", "schema", ns.id, "--json"])
        if not catalog_path:
            lookup = "method list" if command == "search" else "method schema"
            raise _CommandError(
                "catalog_required",
                f"资料目录需通过 --catalog 或 DS_CATALOG 指定。若要查内置可执行手法，请用 ds {lookup}。",
                next_command=runnable,
            )
        if command == "search" and not ns.query.strip():
            raise _CommandError("invalid_query", "search query must not be blank")
        from .catalog import load_catalog

        loaded = _source_call(load_catalog, catalog_path)
        if command == "search":
            from .catalog import search_catalog

            return search_catalog(loaded, ns.query, limit=ns.limit)
        from .catalog import show_entry

        try:
            return show_entry(loaded, ns.id)
        except KeyError as exc:
            raise _CommandError("entry_not_found", f"资料目录没有该编号：{ns.id}。可用 method schema 查询内置手法。",
                                id=ns.id, next_command=runnable) from exc

    if command == "import-skill":
        from .catalog import import_skill

        return _source_call(import_skill, ns.zip, ns.out,
                            original_pdf=ns.original_pdf, supplement_pdf=ns.supplement_pdf)

    if command == "schema":
        from .compiler import scene_schema

        return scene_schema()

    if command == "coordination":
        from .production import coordination_report

        return coordination_report(_read_object(ns.scene))

    if command == "preflight":
        from .render_preflight import preflight_render

        return preflight_render(*_read_pair(ns.scene, ns.backend), layout_policy=_layout_policy(ns.layout_control))

    if command == "resolutions":
        from .delivery_contract import resolution_presets

        return resolution_presets(ns.ratio)

    if command == "frame-review":
        from .frame_review import frame_review_plan, review_frame

        if sum(path == "-" for path in (ns.scene, ns.observed, ns.measure)) > 1:
            raise _CommandError("stdin_conflict", "场景、观察记录、量化配置至多一项从 stdin 读取。")
        measurements = _read_object(ns.measure) if ns.measure else None
        if ns.observed is None:
            return frame_review_plan(_read_object(ns.scene), measurements=measurements)
        scene, observations = _read_pair(ns.scene, ns.observed)
        return review_frame(scene, observations, measurements=measurements)
    if command == "manifest":
        from .delivery_contract import audit_delivery, expected_manifest

        if ns.observed:
            scene, observed = _read_pair(ns.scene, ns.observed)
            return audit_delivery(_checked_scene(scene, "manifest"), observed)
        return expected_manifest(_checked_scene(_read_object(ns.scene), "manifest"))

    if command == "directions":
        from .directions import list_directions

        return list_directions()

    if command == "draft":
        from .compiler import validate_scene
        from .draft import build_draft
        from .directions import apply_direction

        if ns.asset_catalog and not ns.assets:
            raise _CommandError("asset_selection_required", "--asset-catalog 需与显式的 --assets 一起使用。")
        brief, asset_data = (_read_pair(ns.brief, ns.assets) if ns.assets else (_read_object(ns.brief), None))
        prepared = apply_direction(brief)

        def review(scene):
            return validate_scene(scene, delivery=True)

        result = build_draft(prepared, delivery_validator=review)
        if asset_data is not None:
            from .assets import apply_assets, load_asset_catalog

            selections = _asset_selections(asset_data)
            applied = apply_assets(result["scene"], selections, catalog=load_asset_catalog(ns.asset_catalog))
            checked_brief = {**applied}
            if "subjects" in prepared:
                # Preserve an explicit empty roster as well as explicit IDs
                # when rebuilding readiness after asset application.
                checked_brief["subjects"] = prepared["subjects"]
            if "prepare" in prepared:
                checked_brief["prepare"] = prepared["prepare"]
            filled = build_draft(checked_brief, delivery_validator=review)
            scaffolded = dict.fromkeys([*result["scaffolded"], *filled["scaffolded"]])
            filled["scaffolded"] = [path for path in scaffolded
                                    if filled["scene"]["fields"][path]["status"] == "unknown"]
            result = filled
        return result["scene"] if ns.scene_only else result

    if command in {"validate", "compile"}:
        policy = None
        if command == "compile":
            if ns.scene == ns.backend == "-":
                raise _CommandError("ambiguous_stdin", "场景和生成端规格不能同时从 stdin 读取。")
            policy = _layout_policy(ns.layout_control)
            if policy is not None:
                if not ns.backend:
                    raise _CommandError("layout_control_backend_required", "使用 --layout-control 时须提供 --backend。")
                if not getattr(ns, "json", False):
                    raise _CommandError("layout_control_json_required", "使用 --layout-control 时须加 --json，保留结构化投送数据。")
        scene = _read_object(ns.scene)
        if command == "validate":
            from .compiler import validate_scene

            return (validate_scene(scene, delivery=True) if ns.delivery
                    else validate_scene(scene, strict=ns.strict))
        from .compiler import compile_scene

        result = (compile_scene(scene, delivery=True) if ns.delivery
                  else compile_scene(scene, strict=True))
        result = _prepare_render_prompt(result, ns.prompt_style, _read_object(ns.backend) if ns.backend else None,
                                        layout_policy=policy)
        if result.get("ok") and ns.max_chars is not None:
            actual = len(result["prompt"])
            if actual > ns.max_chars:
                raise _CommandError("prompt_too_long", f"prompt has {actual} characters, limit is {ns.max_chars}",
                                    actual=actual, limit=ns.max_chars)
        return result

    if command == "variants":
        scene, options = _read_pair(ns.scene, ns.options)
        from .compiler import validate_scene
        from .workflow import variants

        return variants(scene, options, count=ns.count, seed=ns.seed,
                        validator=lambda candidate: validate_scene(candidate, strict=False))

    if command == "revise":
        from .production import apply_production_patch
        from .workflow import revise_scene

        if not (ns.changes or ns.production):
            raise _CommandError("missing_changes", "请提供 --changes 或 --production。")
        if [ns.scene, ns.changes, ns.production].count("-") > 1:
            raise _CommandError("ambiguous_stdin", "修订输入至多一项可从 stdin 读取。")
        scene = _read_object(ns.scene)
        if ns.changes or ns.unlock:
            scene = revise_scene(scene, _read_object(ns.changes) if ns.changes else {}, unlock=ns.unlock)
        if ns.production:
            scene = apply_production_patch(scene, _read_object(ns.production))
        return _checked_scene(scene, command)

    if command == "round":
        from .rounds import start_round

        scene, changes = (_read_pair(ns.scene, ns.changes) if ns.changes
                          else (_read_object(ns.scene), None))
        return _checked_scene(start_round(scene, ns.goal, changes=changes, lock=ns.lock), command)

    if command == "diff":
        before, after = _read_pair(ns.before, ns.after)
        from .workflow import diff_scenes

        return diff_scenes(before, after)

    if command == "merge":
        base, overlay = _read_pair(ns.base, ns.overlay)
        from .workflow import merge_scenes

        return _checked_scene(merge_scenes(base, overlay), command)

    raise AssertionError(f"unhandled command: {command}")


def _emit_json(result: Any, stream) -> None:
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2), file=stream)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    # Choose the error stream even if parsing fails before there is a namespace.
    plain_compile = bool(args and args[0] == "compile" and "--json" not in args)
    try:
        ns = _make_parser().parse_args(args)
        plain_compile = ns.command == "compile" and not getattr(ns, "json", False)
        result = _dispatch(ns)
        failure = ns.command in {"compile", "validate", "audit-series", "coordination", "preflight"} and not result.get("ok")
        if ns.command == "series-review" and ns.receipt is not None:
            failure = not result.get("ready")
        if ns.command in {"manifest", "frame-review"} and ns.observed:
            failure = not result.get("ok")
        if ns.command == "audit-series" and "production" in result:
            failure = failure or not result["production"].get("ok")
        if ns.command == "audit-series" and ns.baseline is not None:
            failure = failure or not result.get("continuity", {}).get("ok")
        if plain_compile and not failure:
            print(result["prompt"])
            return 0
        if ns.command == "assets" and _asset_bare(ns) and not getattr(ns, "json", False):
            print(_plain_asset_guide(result))
            return 0
        if ns.command == "start" and not ns.example and not getattr(ns, "json", False):
            from .onboarding import plain_guide
            print(plain_guide(result))
            return 0

        if result == [] and not getattr(ns, "json", False):
            query = (getattr(ns, "asset_query", "") if ns.command == "assets"
                     else getattr(ns, "query", "") if ns.command in {"method", "template"} else "")
            if query:
                import shlex
                print("当前筛选未找到候选；可跨维度查看：ds discover "
                      + shlex.quote(query) + " --json。未自动放宽筛选或修改场景。", file=sys.stderr)
                if ns.command == "method" and getattr(ns, "dimension", None):
                    from .intent_search import discover_choices
                    try:
                        related = discover_choices(query, kind="method", dimension=ns.dimension,
                                                   details=False)["related_searches"]
                    except ValueError:
                        related = []  # A method-only dimension need not exist in asset discovery.
                    if related:
                        print("相关手法实际写入维度：" + "、".join(r["dimension"] for r in related)
                              + "；请明确切换筛选后查看。", file=sys.stderr)
        _emit_json(result, sys.stderr if plain_compile else sys.stdout)
        return 2 if failure else 0
    except _CommandError as exc:
        status, error = exc.status, exc.data
    except OSError as exc:
        status = 3
        error = {"ok": False, "error": {"code": "io_error", "message": str(exc)}}
    except ValueError as exc:
        status = 2
        detail = {"code": getattr(exc, "code", "invalid_input"), "message": str(exc)}
        for attribute in ("path", "method_id", "parameter", "details"):
            if getattr(exc, attribute, None) is not None:
                detail[attribute] = getattr(exc, attribute)
        error = {"ok": False, "error": detail}
    _emit_json(error, sys.stderr if plain_compile else sys.stdout)
    return status
