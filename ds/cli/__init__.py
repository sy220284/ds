"""CLI boundary for the local visual design toolkit."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import zipfile
from collections.abc import Sequence
from typing import Any


# Compatibility aliases for earlier Python callers; the domain services own
# the actual implementations and never import this CLI adapter.
from ..core.domain_errors import OperationError as _CommandError
from ..validation.scene_validation import checked_scene as _checked_scene
from ..render.render_service import prepare_render_prompt as _prepare_render_prompt
from ..series_planning import plan_series as _series_plan
from ..dimensions import resolve_method_dimension as _resolve_method_dimension
from .. import method_application as _method_application

_apply_method = _method_application.apply_method
_compose_methods = _method_application.compose_methods
_with_framing_text = _method_application.with_framing_text
_apply_gaze_method = _method_application._apply_gaze_method


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message: str) -> None:
        if "required: command" in message or "required: COMMAND" in message:
            message += "；新手从 ds start 开始，查看可复制的四步流程。"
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
    core_commands = {"start", "create", "choose", "recommend", "compile", "frame-review", "confirm-intent", "discover"}
    advanced = {
        "精确简报与编辑": ("plan", "apply-plan", "draft", "revise", "diff", "merge", "round", "relocate", "variants"),
        "目录、选值与艺术方向": ("search", "show", "assets", "method", "wardrobe", "directions", "switch-direction",
                           "art-plan", "route", "style-preset", "visual-cards", "import-skill"),
        "空间、机位与构图": ("template", "composition-plan", "frame-recipe", "shot-options", "reframe", "layout-map",
                          "camera-report", "lighting-report", "light-study"),
        "规格、交付与系列": ("schema", "validate", "coordination", "resolutions", "manifest", "preflight",
                          "series-plan", "audit-series", "series-review"),
    }
    root = _Parser(prog="ds", formatter_class=argparse.RawDescriptionHelpFormatter,
                   description="新手从 ds start 开始。核心流程（单人快速创作）：create → choose → compile → frame-review。\n离线编译提示词，不生成或观察图像。",
                   epilog="高级命令（按需查阅 ds COMMAND --help）：\n" +
                   "\n".join(f"  {group}：{'、'.join(names)}" for group, names in advanced.items()))
    registered = set()
    from .. import __version__
    root.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    _json_flag(root)
    commands = root.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def sub(name: str, help_: str) -> argparse.ArgumentParser:
        registered.add(name)
        parser = commands.add_parser(name, description=help_,
                                     **({"help": help_} if name in core_commands else {}))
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

    start = sub("start", "四步创作：描述 → 选择/精修 → 导出 → 复查。")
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

    from .workflows import register_plan_parsers
    register_plan_parsers(sub, scene_input, _json_flag)

    search = sub("search", "Search local source references; use method list for runnable rules.")
    search.add_argument("query")
    search.add_argument("--limit", type=_positive_int, default=10, metavar="N")
    catalog(search)

    show = sub("show", "Show a source reference by catalog ID; use method schema for rule parameters.")
    show.add_argument("id")
    catalog(show)

    directions = sub("directions", "List opt-in art-direction sets and their fixed visual language.")
    directions.add_argument("--writes", action="store_true", help="显示方向可能写入的字段、条件与退役策略")
    switch_direction = sub("switch-direction", "Explicitly switch direction-owned visual fields while preserving scene and locks.")
    scene_input(switch_direction)
    switch_direction.add_argument("--direction",required=True)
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
    assets.add_argument("--summary", action="store_true", default=argparse.SUPPRESS, help="仅查看素材候选及筛选原因")
    asset_actions = assets.add_subparsers(dest="asset_action")

    def asset_sub(name: str, description: str) -> argparse.ArgumentParser:
        parser = asset_actions.add_parser(name, help=description, description=description)
        _json_flag(parser)
        asset_catalog_arg(parser)
        return parser

    asset_list = asset_sub("list", "列出候选素材，可用中文维度筛选。")
    asset_filters(asset_list)
    asset_list.add_argument("--summary", action="store_true", default=argparse.SUPPRESS, help="简洁 ID 及无匹配原因；无此选项保留完整列表")
    asset_cov = asset_sub("coverage", "按维度盘点可选素材、参数方法、结构化规格及手填项。")
    asset_cov.add_argument("--summary", action="store_true", default=argparse.SUPPRESS, help="只看分维度计数与回查路径")
    asset_cov.add_argument("--dimension", metavar="AXIS", help="查看该已知维度完整能力说明")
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

    from .workflows import register_wardrobe_parser
    register_wardrobe_parser(sub, scene_input, _json_flag)

    draft = sub("draft", "创建画面规格，未指定的人物默认 20 岁女性、披肩散发。")
    draft.epilog = "从 ds start 查看完整路径；ds start --example brief 输出正确简报结构。"
    scene_input(draft, "brief")
    draft.add_argument("--scene-only", action="store_true", help="return only the editable SceneSpec")
    draft.add_argument("--assets", metavar="JSON", help="显式素材选值文件，格式为 {selections:[...]}（- 读 stdin）")
    draft.add_argument("--asset-catalog", metavar="JSON", help="为 --assets 使用指定本地素材目录")
    art = sub("art-plan", "为明确登记的艺术方向生成可编辑画面方案。")
    scene_input(art, "request")
    route = sub("route", "查阅并只读推荐既有场景的可复用艺术路线。")
    route_actions = route.add_subparsers(dest="route_action", required=True)
    route_list = route_actions.add_parser("list", help="路线目录")
    _json_flag(route_list)
    route_list.add_argument("--profile", choices=("portrait","product","scene"))
    route_list.add_argument("--query", metavar="TEXT")
    route_show = route_actions.add_parser("show", help="查路线分支、明确绑定及参数契约")
    _json_flag(route_show)
    route_show.add_argument("route_id")
    route_recommend = route_actions.add_parser("recommend", help="只读共同见证与实际可交付性复核")
    _json_flag(route_recommend)
    scene_input(route_recommend)
    route_recommend.add_argument("--route", required=True, metavar="ID")
    route_recommend.add_argument("--bindings", metavar="JSON", help="显式分支/槽位与可选参数文件")
    from ..style_preset_cli import register_style_preset_parser
    register_style_preset_parser(sub, scene_input, _json_flag)
    relocate = sub("relocate", "换景前列出要复核的字段，或应用逐项确认的换景方案。")
    scene_input(relocate)
    relocate.add_argument("--plan", metavar="JSON")
    cards = sub("visual-cards", "查看从样图提炼的复用手法卡；不是出图。")
    cards.add_argument("card_id", nargs="?", metavar="ID")
    from .workflows import register_template_parser, register_composition_parser
    register_template_parser(sub, scene_input, _json_flag)
    register_composition_parser(sub, scene_input, _json_flag)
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
    receipt.add_argument("--strict-production", action="store_true", help="收到验收回执时以 production_ready 决定退出码，保留原 ready 状态")
    coordination = sub("coordination", "Report authored cross-domain coherence and unresolved production domains.")
    scene_input(coordination)
    coordination.add_argument("--director", action="store_true",
                              help="附加只读艺术关系计划与来源依据；不修改场景或核验图像")
    resolutions = sub("resolutions", "Preview 2K, 4K and 8K planned sizes for a given aspect ratio.")
    resolutions.add_argument("--ratio", required=True, help="width:height, for example 9:16")
    manifest = sub("manifest", "List planned output slots or check supplied file metadata; does not open images.")
    scene_input(manifest)
    manifest.add_argument("--observed", metavar="JSON", help="author-supplied asset metadata")

    create = sub("create", "从单人自然语言简报生成可复用场景及精简提示词。")
    create.add_argument("text")
    create.add_argument("--count", type=_positive_int, default=1, help="最多 8 个互异候选")
    create.add_argument("--direction", help="内置风格 ID，缺省采用生活抓拍")
    create.add_argument("--avoid", action="append", default=[], metavar="SCENE")
    create.add_argument("--project", type=Path, help="只读取项目目录里由 --remember 保存的近期场景")
    create.add_argument("--avoid-recent", type=_positive_int, metavar="N", help="最近 1 至 32 个已选镜头")
    create.add_argument("--remember", action="store_true", help="显式保存一个方案到项目目录，永不覆盖旧记录")
    create.add_argument("--closed-set", action="store_true")
    create.add_argument("--scene-only", action="store_true", help="输出唯一候选的 SceneSpec")
    create.add_argument("--accept-prose", action="store_true", help="明确接受尚未结构化的原文；仍检查全部交付冲突")
    create.add_argument("--out", help="保存完整候选报告并返回精简对比，不覆盖旧文件")
    create.add_argument("--verbose", action="store_true", help="配合 --out 输出完整报告")
    choose = sub("choose", "从已保存的创作或推荐报告选择，按原见证复现。")
    choose.add_argument("report", help="create/recommend --out 保存的完整报告")
    choose.add_argument("--scene", help="应用推荐时须提供未变动的原场景；创建候选不需要")
    choice = choose.add_mutually_exclusive_group(required=True)
    choice.add_argument("--id", help="完整候选 ID")
    choice.add_argument("--number", type=_positive_int, help="候选对比序号，从 1 开始")
    target = choose.add_mutually_exclusive_group()
    target.add_argument("--out", help="另存所选场景并显示摘要；--json 保留完整场景输出（可保存待确认草稿）")
    target.add_argument("--project", type=Path, help="保存已确认镜头至项目历史；--json 输出完整场景")
    choose.add_argument("--accept-prose", action="store_true", help="明确接受该候选的待确认原文")

    confirm_intent = sub("confirm-intent", "明确确认本场景保留原文；仍须通过所有交付门禁。")
    scene_input(confirm_intent)
    confirm_intent.add_argument("--accept-prose", action="store_true", required=True)
    confirm_intent.add_argument("--out", help="另存确认后的场景，不覆盖原文件")
    shots = sub("shot-options", "为未指定构图的单人简报预览不同机位、人物占比与位置。")
    scene_input(shots, "brief")
    shots.add_argument("--expand", action="store_true", help="探索更多景别和位置，保留适用的已指定景别")
    shots.add_argument("--explore", action="append", default=[], metavar="DIRECTION", help="从 directions 指定候选风格，可重复")
    shots.add_argument("--select", metavar="ID", help="按候选 ID 输出独立 SceneSpec")
    shots.add_argument("--avoid", action="append", default=[], metavar="SCENE", help="排除与历史场景相同或相近的候选，可重复")
    shots.add_argument("--closed-set", action="store_true", help="限制生成时额外添加未声明物件")

    frame_review = sub("frame-review", "Export authored visual checks or review a supplied observation record offline.")
    scene_input(frame_review)
    frame_review.add_argument("--observed", metavar="JSON", help="manual check results, not image files")
    frame_review.add_argument("--handoff", metavar="JSON", help="绑定 compile --handoff 的来源、提示词和准入策略")
    frame_review.add_argument("--backend", metavar="JSON", help="使用 compile 时的原始生成端档案重放预检；须配合 --handoff，不调用生成端")
    frame_review.add_argument("--artifact-image", metavar="FILE", help="显式绑定本地图像文件，核对摘要和容器元数据，不分析像素")
    frame_review.add_argument("--artifact-aspect", choices=("exact", "nearest-pixel"), help="文件画幅策略，默认 exact；可预先声明允许短边最近像素取整")
    frame_review.add_argument("--previous-artifact-image", metavar="FILE", help="实际图像对照时上一轮的本地文件")
    frame_review.add_argument("--strict-production", action="store_true", help="提交观察时以 production_ready 决定退出码，保留原 ready 状态")
    frame_review.add_argument("--previous", metavar="JSON", help="上一轮同一计划的观测记录，比较定性状态及可选量化误差")
    measurement = frame_review.add_mutually_exclusive_group()
    measurement.add_argument("--measure-figures", action="store_true", help="按全身锚点检查人物高度与中心位置，使用人工观测")
    measurement.add_argument("--measure", metavar="JSON", help="optional anchor metrics/tolerances, e.g. {anchors:{id:{height_fraction:0.02}}}; manually observed fractions, no image reading")


    validate = sub("validate", "Validate scene syntax and coverage.")
    scene_input(validate)
    validate.add_argument("--strict", action="store_true", help="require complete applicable scene fields")
    validate.add_argument("--summary", action="store_true", help="opt-in diagnostic summary with shared issue references")
    validate.add_argument("--delivery", action="store_true", help="require delivery-ready content and coherent declared references")
    validate.add_argument("--require-coordination", action="store_true", help="fail if authored frame coordination needs review")

    preflight = sub("preflight", "Compare planned image size with an offline renderer capability record.")
    scene_input(preflight)
    preflight.add_argument("--backend", required=True, metavar="JSON",
                           help="declared or observed renderer sizes, without calling it")
    layout_control(preflight)

    compile_ = sub("compile", "导出提示词；--out 严格保存投送回执，不带交付检查仅为规格预览。")
    scene_input(compile_)
    compile_.add_argument("--delivery", action="store_true", help="enable delivery checks before rendering a prompt")
    compile_.add_argument("--require-coordination", action="store_true", help="withhold prompt while frame coordination needs review")
    compile_.add_argument("--prompt-style", choices=("unified", "full", "compact", "legacy"), default="unified",
                          help="unified prompt; full/compact/legacy are compatibility aliases")
    compile_.add_argument("--backend", metavar="JSON", help="refuse prompt output unless this plan passes renderer preflight")
    layout_control(compile_)
    compile_.add_argument("--max-chars", type=_positive_int, metavar="N",
                          help="reject a prompt over N Unicode characters; never truncate it")
    compile_.add_argument("--handoff", action="store_true",
                          help="opt-in compact JSON receipt; retains delivery checks, refs and conditioning (requires --json)")

    compile_.add_argument("--include-source", action="store_true", help="explicitly return the full normalized source on compilation failure; may be large")
    compile_.add_argument("--out", metavar="HANDOFF", help="严格交付及协调检查通过后另存完整回执；不覆盖旧文件。--json 返回完整回执")

    variants = sub("variants", "Generate deterministic alternatives for unlocked variable fields.")
    scene_input(variants)
    variants.add_argument("--options", required=True, metavar="PATH", help="JSON choices by field path")
    variants.add_argument("--count", type=_positive_int, default=3, metavar="N")
    variants.add_argument("--seed", type=int, default=0, metavar="N")
    variants.add_argument("--report", "--envelope", action="store_true", help="return candidate search counts, causes and actionable suggestions instead of a bare list")

    diff = sub("diff", "Compare two scenes by field.")
    scene_input(diff, "before")
    scene_input(diff, "after")

    revise = sub("revise", "Apply targeted changes without losing untouched scene details.")
    scene_input(revise)
    revise.add_argument("--changes", metavar="PATH", help="JSON values by field path; optional goal updates the current brief atomically")
    revise.add_argument("--production", metavar="PATH", help="replace explicitly named editable production sections")
    revise.add_argument("--receipt", action="store_true", help="return new scene plus exact goal-change receipt")
    revise.add_argument("--unlock", action="append", default=[], metavar="FIELD",
                        help="allow one change to this locked field (repeatable)")

    round_ = sub("round", "从旧场景另起一条提示词，不沿用旧锁。")
    scene_input(round_)
    round_.add_argument("--goal", required=True, help="新一轮的画面目标")
    round_.add_argument("--changes", metavar="JSON", help="可选：先在新一轮修改已有字段的值")
    round_.add_argument("--cast-decisions", metavar="JSON", help="改写外貌或静态身份细节时对关联 face/body/hair/marks 逐项 keep、clear 或 {replace: 新细节}")
    round_.add_argument("--lock", action="append", default=[], metavar="FIELD",
                        help="只为新一轮锁定指定字段，可重复提供")

    merge = sub("merge", "Merge scene defaults and overrides subject to the base locks.")
    scene_input(merge, "base")
    scene_input(merge, "overlay")
    merge.add_argument("--receipt", action="store_true", help="return new scene plus exact goal-change receipt")
    merge_goal = merge.add_mutually_exclusive_group()
    merge_goal.add_argument("--preserve-goal", action="store_true", help="reject differing overlay goals and implicit goal synchronization")
    merge_goal.add_argument("--replace-goal", action="store_true", help="explicitly authorize the supplied overlay.goal; default ignores a different overlay goal")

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
    series_plan.add_argument("--beats", required=True, metavar="JSON", help="object with a beats array; after reviewing a pending beat draft, copy its exact purpose into that beat's accept_prose")
    series_plan.add_argument("--delivery", action="store_true", help="require delivery checks for every shot")
    series_plan.add_argument("--require-coordination", action="store_true",
                             help="withhold the entire series if any shot needs coordination review")
    series_plan.add_argument("--prompt-style", choices=("unified", "full", "compact", "legacy"), default="unified",
                             help="unified prompt for every shot; full/compact/legacy are compatibility aliases")
    series_plan.add_argument("--backend", metavar="JSON",
                             help="refuse all prompts if any shot fails renderer preflight")
    series_plan.add_argument("--asset-catalog", metavar="JSON",
                             help="为每镜明确选择的 assets 使用指定本地素材目录")
    schema_parser = sub("schema", "Print machine-readable scene schema information.")
    schema_view = schema_parser.add_mutually_exclusive_group()
    schema_view.add_argument("--summary", action="store_true", help="核心契约与按路径查阅索引")
    schema_view.add_argument("--section", metavar="PATH", help="读取完整子区段，例如 global_controls.scene 或 production.blocking")
    method = sub("method", "List and execute parameterized visual techniques without images.")
    actions = method.add_subparsers(dest="method_action", required=True)
    def method_sub(name: str, help_: str) -> argparse.ArgumentParser:
        p = actions.add_parser(name, help=help_)
        _json_flag(p)
        return p
    listing = method_sub("list", "List model-ready rendering rules.")
    listing.add_argument("--query", default="")
    listing.add_argument("--category")
    listing.add_argument("--family", choices=("ratio_skeleton","visual_skeleton","camera_look"),
                         help="只看共享控制族内独立视觉方案")
    listing.add_argument("--dimension", help="filter by dimension or Chinese label, e.g. 景别, framing; see method coverage")
    listing.add_argument("--mood", help="按登记的读感候选筛选，例如 恢宏、孤独、梦幻")
    listing.add_argument("--impact", choices=("含蓄", "平衡", "强烈", "极致"), help="按视觉强度筛选")
    method_cov = method_sub("coverage", "Summarize available rules and adjustable parameters by dimension.")
    method_cov.add_argument("--summary", action="store_true", help="只看分维度计数和覆盖范围")
    method_cov.add_argument("--dimension", metavar="AXIS", help="查看指定维度完整规则与参数标签")
    spec = method_sub("schema", "Show a rule's typed inputs, defaults and limits.")
    spec.add_argument("id")
    spec.add_argument("--scene", metavar="JSON", help="可选当前场景，启用自适应参数报告")
    spec.add_argument("--params", metavar="JSON", help="已经明确选择的参数；- 读 stdin")
    spec.add_argument("--subject", metavar="ID", help="明确绑定当前人物")
    spec.add_argument("--bundle", action="store_true", help="显式选择完整独立外貌配方")
    recommend = sub("recommend", "只读推荐已知规格下可行的参数组合，不改 scene。")
    scene_input(recommend)
    modes = recommend.add_mutually_exclusive_group()
    modes.add_argument("--method", metavar="ID")
    modes.add_argument("--preset", metavar="ID", help="使用已登记风格预设的同一只读引擎")
    modes.add_argument("--query", metavar="TEXT", help="检索当前场景可行的手法")
    recommend.add_argument("--dimension", metavar="AXIS", help="限定候选手法写入维度")
    recommend.add_argument("--limit", type=int, default=None, help="候选展示数量，最多 12")
    recommend.add_argument("--selections", metavar="JSON", help="明确选择的手法组合；可与 --query/--dimension 一起预览下一个手法")
    recommend.add_argument("--params", metavar="JSON", help="单手法的明确扁平参数对象；- 读 stdin")
    recommend.add_argument("--bindings","--request",dest="preset_bindings",metavar="JSON",help="风格预设的明确槽位/参数请求")
    recommend.add_argument("--subject", metavar="ID")
    recommend.add_argument("--bundle", action="store_true")
    recommend.add_argument("--atlas", action="store_true", help="按镜头职责排序并复核完整严格交付/协调见证（只读）")
    recommend.add_argument("--summary", action="store_true", help="简明列出推荐状态、ID、条件与排除原因")
    recommend.add_argument("--out", help="保存候选及可重放见证，简洁对比后使用 choose")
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
    assert registered == core_commands | {name for names in advanced.values() for name in names}
    return root


def _read_json(path: str) -> Any:
    from ..core.json_input import read_json_input

    label = "stdin" if path == "-" else path
    try:
        return read_json_input(path)
    except (ValueError, RecursionError) as exc:
        raise _CommandError("invalid_json", f"{label}: {exc}", source=label) from exc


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


def _method_command(ns: argparse.Namespace) -> Any:
    from ..methods import load_methods, method_schema, render_method
    from ..dimensions import _DIMENSION_NAMES, _DIMENSION_ALIASES, axis_for_path as _axis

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
        from ..coverage_inventory import annotate_method_coverage
        rows = annotate_method_coverage([{"coverage": "selectable" if v["primary_rules"] else
                            "linked" if v["linked_rules"] else
                            "structured" if v["dimension"] in {"layout", "camera.sensor",
                              "camera.focus_distance_m", "camera.orientation", "camera.circle_of_confusion_mm"}
                            else "scene_field_only",
                 **v, "aliases": list(_DIMENSION_ALIASES.get(v["dimension"], ())),
                 "parameters": sorted(v["parameters"]), "options": sorted(v["options"]),
                 "linked_options": sorted(v["linked_options"]),
                 "linked_parameters": sorted(v["linked_parameters"])}
                for v in groups.values()])
        from ..inspection_views import method_coverage_view
        raw = getattr(ns, "dimension", None)
        dimension = _resolve_method_dimension(raw, set(groups)) if raw is not None else None
        return method_coverage_view(rows, summary=getattr(ns, "summary", False), dimension=dimension)
    if action == "list":
        from ..discovery import discover_methods, method_discovery_row
        from ..method_family_view import method_family

        recipes = load_methods()
        paths = {path for item in recipes.values() for path in (item["target"], *item.get("writes", {}))}
        dimension = _resolve_method_dimension(ns.dimension, paths) if ns.dimension is not None else None
        rows = [row for item in recipes.values()
                if (not ns.category or item["category"] == ns.category)
                and (not ns.family or (method_family(item) or {}).get("id")==ns.family)
                and (not ns.mood or any(ns.mood in mood for mood in item.get("moods", [])))
                and (not ns.impact or item.get("impact") == ns.impact)
                and (row:=method_discovery_row(item, dimension)) is not None]
        return discover_methods(rows, ns.query)
    if action == "schema":
        schema = method_schema(ns.id)
        if ns.scene is not None or ns.params is not None or ns.subject is not None or ns.bundle:
            from ..adaptive_parameters import recommend_parameters
            if ns.scene == ns.params == "-":
                raise _CommandError("ambiguous_stdin", "场景与参数至多一个从 stdin 读取。")
            scene = _read_object(ns.scene) if ns.scene is not None else None
            selected = _read_object(ns.params) if ns.params is not None else {}
            schema["adaptive"] = recommend_parameters(ns.id, selected, scene=scene, subject=ns.subject, bundle=ns.bundle)
        return schema
    if action == "render":
        return render_method(ns.id, _read_object(ns.params) if ns.params else None, bundle=ns.bundle)
    if action == "compose":
        scene, selection = _read_pair(ns.scene, ns.selections)
        return _compose_methods(scene, selection, render_method)
    scene, params = (_read_pair(ns.scene, ns.params) if ns.params else (_read_object(ns.scene), None))
    result = render_method(ns.id, params, bundle=ns.bundle)
    return _apply_method(scene, result, subject=ns.subject, append=ns.append, overrides=params)


def _layout_policy(options: list[str]) -> dict[str, str] | None:
    if not options:
        return None
    from ..render_preflight import LAYOUT_FEATURES, LAYOUT_POLICIES

    policy = {}
    for option in options:
        feature, _, setting = option.partition("=")
        if feature not in LAYOUT_FEATURES or setting not in LAYOUT_POLICIES or feature in policy:
            raise _CommandError("invalid_layout_control",
                                "每个 regions 或 geometry 只能设置一次，取 required 或 preferred。")
        policy[feature] = setting
    return policy


_ASSET_FILTERS = ("asset_dimension", "asset_tag", "asset_query")


def _asset_bare(ns: argparse.Namespace) -> bool:
    return ns.asset_action is None and not getattr(ns,"summary",False) and not any(hasattr(ns, name) for name in (*_ASSET_FILTERS, "asset_catalog"))


def _asset_selections(data: dict[str, Any]) -> list[dict[str, Any]]:
    choices = data.get("selections")
    if set(data) != {"selections"} or type(choices) is not list or not choices:
        raise _CommandError("asset_invalid_selections", "素材选择须为含非空 selections 列表的 JSON 对象。")
    # The engine checks individual selections, expansion bounds and blockages.
    return choices


def _asset_command(ns: argparse.Namespace) -> Any:
    from ..assets import apply_asset, apply_assets, asset_schema, list_assets, load_asset_catalog, show_asset

    action = ns.asset_action
    if getattr(ns,"summary",False) and action not in (None,"list","coverage"):
        raise _CommandError("asset_invalid_filters","--summary 仅用于素材列表或覆盖索引。")
    filters = {name.removeprefix("asset_"): getattr(ns, name, None) for name in _ASSET_FILTERS}
    if action not in (None, "list") and any(value is not None for value in filters.values()):
        raise _CommandError("asset_invalid_filters", "维度、标签和关键词只用于列出候选素材。")
    if _asset_bare(ns) or (action == "schema" and ns.asset_id is None):
        return asset_schema()
    if action == "import-atlas":
        from ..atlas_import import import_atlas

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
        rows = list_assets(catalog, **filters)
        if getattr(ns, "summary", False):
            from ..inspection_views import asset_list_view
            return asset_list_view(catalog, rows, filters, catalog_path=getattr(ns,"asset_catalog",None))
        if not rows:
            from ..inspection_views import asset_empty_notice
            print(asset_empty_notice(catalog, filters, catalog_path=getattr(ns,"asset_catalog",None)), file=sys.stderr)
        return rows
    if action == "coverage":
        from ..assets import asset_coverage, _dimension
        from ..inspection_views import asset_coverage_view
        raw = getattr(ns,"dimension",None)
        dimension = _dimension(raw) if raw is not None else None
        return asset_coverage_view(asset_coverage(catalog), summary=getattr(ns,"summary",False),
                                   dimension=dimension, catalog_path=getattr(ns,"asset_catalog",None))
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
    from ..compiler import validate_scene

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
    # An explicitly requested JSON export must not silently fall back to a
    # different stdout response. Reject invalid destinations before reading
    # inputs or doing work; omission remains the intentional stdout route.
    if command in {"create", "choose", "confirm-intent", "recommend", "plan", "apply-plan", "compile"}:
        destination = getattr(ns, "out", None)
        if destination is not None and (not destination.strip() or destination == "-" or "\0" in destination):
            raise _CommandError("compile_output_path" if command == "compile" else "output_path",
                                "--out 需要明确的非空本地 JSON 文件路径；需要 stdout 时省略 --out。")
    if command == "start":
        from ..onboarding import example, guide
        return example(ns.example) if ns.example else guide()


    if command in {"plan", "apply-plan", "wardrobe", "template", "composition-plan"}:
        from .workflows import dispatch_workflow
        result = dispatch_workflow(command, ns, read_json=_read_json, read_object=_read_object,
                                   read_pair=_read_pair, command_error=_CommandError)
        if command == "apply-plan" and ns.out and not getattr(ns, "json", False):
            return _saved_scene_summary(result, ns.out)
        return result
    if command == "discover":
        from ..intent_search import discover_choices
        query = ns.query if ns.query is not None else ns.query_option
        if not query.strip():
            raise _CommandError("invalid_query", "请填写动作、状态或构图词，例如 回眸、屏息、螺旋楼梯。")
        return discover_choices(query, kind=ns.kind, dimension=ns.dimension, limit=ns.limit,
                                details=ns.details, profile=ns.profile)
    if command == "assets":
        return _asset_command(ns)
    if command == "art-plan":
        from ..art_plan import build_art_plan

        return build_art_plan(_read_object(ns.request))
    if command == "route":
        from ..art_routes import get_route, list_routes, recommend_route
        if ns.route_action == "list":
            return list_routes(profile=ns.profile, query=ns.query)
        if ns.route_action == "show":
            return get_route(ns.route_id)
        scene, request = _read_pair(ns.scene, ns.bindings) if ns.bindings else (_read_object(ns.scene), {})
        return recommend_route(scene, ns.route, request)
    if command == "style-preset":
        from ..style_preset_cli import dispatch_style_preset
        return dispatch_style_preset(ns, _read_object, _read_pair)
    if command == "relocate":
        from ..relocate import relocate_scene, relocation_requirements

        if ns.plan is None:
            return relocation_requirements(_read_object(ns.scene))
        scene, plan = _read_pair(ns.scene, ns.plan)
        return _checked_scene(relocate_scene(scene, plan), command)
    if command == "visual-cards":
        from ..visual_cards import get_visual_card, list_visual_cards

        return get_visual_card(ns.card_id) if ns.card_id is not None else list_visual_cards()
    if command == "frame-recipe":
        from ..frame_recipes import get_frame_recipe, list_frame_recipes, plan_frame_recipe

        if ns.frame_recipe_action == "list":
            return list_frame_recipes()
        if ns.frame_recipe_action == "show":
            return get_frame_recipe(ns.recipe_id)
        scene, params = _read_pair(ns.scene, ns.params)
        plan = plan_frame_recipe(scene, ns.recipe_id, params, ns.replace)
        return plan if ns.frame_recipe_action == "preview" else plan["scene"]
    if command == "light-study":
        from ..light_study import build_light_study

        return build_light_study(_read_object(ns.scene), mode=ns.mode)
    if command == "series-review":
        from ..series_receipt import review_series, series_review_plan

        if ns.receipt is None:
            if ns.artifact_root is not None:
                raise _CommandError("missing_series_receipt", "指定 --artifact-root 时亦须提供 --receipt。")
            return series_review_plan(_read_object(ns.series))
        series, receipt = _read_pair(ns.series, ns.receipt)
        return review_series(series, receipt, artifact_root=ns.artifact_root)
    if command == "reframe":
        from ..layout import reframe_plan

        scene = _checked_scene(_read_object(ns.scene), "reframe input")
        if ns.framing is not None:
            from ..workflow import revise_scene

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
        from ..optics import camera_report

        scene = _checked_scene(_read_object(ns.scene), "camera-report")
        return camera_report(scene["fields"])
    if command == "lighting-report":
        from ..global_look_controls import format_look_controls, split_look_controls
        from ..lighting import format_light_settings, format_light_visual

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
                            asset_catalog_path=ns.asset_catalog, require_coordination=ns.require_coordination)
    if command == "layout-map":
        scene = _checked_scene(_read_object(ns.scene), "layout-map")
        _require_report_capability(scene, "layout-map")
        entry = scene["fields"].get("layout", {})
        source_anchors = entry["value"]["anchors"]
        from ..frame_visibility import project_frame
        scene, _ = project_frame(scene)
        authored = scene["fields"].get("layout", {}).get("value") or {"anchors": []}
        ratio = scene["fields"].get("aspect_ratio", {}).get("value")
        result = {"layout_map_version": 1, "coordinate_system": "normalized xywh; top-left origin",
                "aspect_ratio": ratio,
                "regions": [{**item, "keep": item.get("keep", True)} for item in authored["anchors"]],
                "safe": authored.get("safe", {}), "reserved": authored.get("reserved", []),
                "relations": authored.get("relations", []), "attention": authored.get("attention", [])}
        from ..global_layout_controls import global_layout_report, layout_for_global_prompt

        authored_controls = global_layout_report(scene)
        if authored_controls or len(source_anchors) != len(authored["anchors"]) or authored != layout_for_global_prompt(scene):
            # Export the same frame that the compiler describes, not off-frame
            # working anchors or unprotected source coordinates as controls.
            projected = layout_for_global_prompt(scene)
            kept_ids = {item["id"] for item in projected.get("anchors", [])}
            result["excluded_region_ids"] = sorted(item["id"] for item in source_anchors
                                                  if item["id"] not in kept_ids)
            result["regions"] = [{**item, "keep": item.get("keep", True)} for item in projected.get("anchors", [])]
            if authored_controls:
                result["authored_controls"] = authored_controls
        return result
    if command == "audit-series":
        from ..series import audit_series

        if ns.baseline is not None and ns.series == ns.baseline == "-":
            raise _CommandError("ambiguous_stdin", "series and baseline cannot both read stdin")
        series = _read_json(ns.series)
        variation = baseline = None
        if isinstance(series, dict):
            from ..series_plan_contract import is_series_plan, stored_contract
            is_plan = is_series_plan(series)
            if set(series) != {"scenes"} and not is_plan:
                raise _CommandError("series_invalid", "expected a scene array, scenes object, or series-plan output")
            # Recompute from scenes and explicit policy; never trust saved reports/captions.
            if is_plan:
                try:
                    baseline, _ = stored_contract(series)
                except (ValueError, TypeError, RecursionError) as exc:
                    raise _CommandError("series_invalid", str(exc)) from exc
            if "variation" in series:
                if type(series["variation"]) is not dict:
                    raise _CommandError("invalid_variation_policy", "variation 须为显式配置对象")
                variation = series["variation"]
            series = series["scenes"]
        if ns.baseline:
            baseline = _checked_scene(_read_object(ns.baseline), "audit baseline")
        elif baseline is not None:
            baseline = _checked_scene(baseline, "audit stored baseline")
        return audit_series(series, baseline=baseline, variation=variation)
    if command == "method":
        return _method_command(ns)
    if command == "recommend":
        if getattr(ns,"preset",None):
            if ns.dimension is not None or ns.selections is not None or ns.params is not None or ns.subject is not None or ns.bundle or ns.limit is not None:
                raise _CommandError("invalid_recommend_options","--preset 不与手法、组合、主体或检索参数同用；选择 --bindings。")
            from ..style_presets import recommend_style_preset
            scene,request=_read_pair(ns.scene,ns.preset_bindings) if ns.preset_bindings else (_read_object(ns.scene),{})
            result=recommend_style_preset(scene,ns.preset,request)
            if ns.atlas:
                from ..atlas_recommendation import atlas_scheme
                result=atlas_scheme(scene,result,preset=True)
            if ns.out or ns.summary or ns.atlas:
                from ..flow_contract import seal_recommendations, recommendation_report_summary
                result=seal_recommendations(scene,result,source_path=ns.scene)
                if ns.out:
                    from ..intent_planner import write_new_json
                    write_new_json(ns.out,result)
                    return recommendation_report_summary(result,ns.out,ns.scene)
            return result
        if getattr(ns,"preset_bindings",None):
            if ns.method:
                command = ["ds", "recommend", ns.scene, "--method", ns.method, "--params", ns.preset_bindings]
                if ns.subject: command += ["--subject", ns.subject]
                if ns.bundle: command.append("--bundle")
                if ns.atlas: command.append("--atlas")
                if ns.out: command += ["--out", ns.out]
                raise _CommandError("invalid_recommend_options","--bindings 用于风格预设；单手法使用 --method ID --params 扁平JSON对象。", next_command=command)
            raise _CommandError("invalid_recommend_options","--bindings 需要 --preset；绑定单项手法时使用 --method ID --params。")
        from ..adaptive_parameters import recommend_parameters
        if ns.method:
            if ns.dimension is not None or ns.selections is not None or ns.limit is not None:
                raise _CommandError("invalid_recommend_options","--method 不与 --dimension/--selections/--limit 同用。")
            scene, selected = _read_pair(ns.scene,ns.params) if ns.params else (_read_object(ns.scene),{})
            result=recommend_parameters(ns.method,selected,scene=scene,subject=ns.subject,bundle=ns.bundle)
            if ns.atlas:
                from ..atlas_recommendation import atlas_method
                result = atlas_method(scene,ns.method,result,bundle=ns.bundle)
            from ..flow_contract import seal_recommendations, recommendation_report_summary
            sealed = seal_recommendations(scene,result,source_path=ns.scene,bundle=ns.bundle)
            if ns.out:
                from ..intent_planner import write_new_json
                write_new_json(ns.out,sealed)
                return recommendation_report_summary(sealed,ns.out,ns.scene)
            return sealed
        if ns.params is not None or ns.bundle:
            raise _CommandError("invalid_recommend_options","--params/--bundle 需要明确 --method。")
        from ..adaptive_recommendations import recommend_methods, recommend_scheme
        scene,selections=_read_pair(ns.scene,ns.selections) if ns.selections is not None else (_read_object(ns.scene),None)
        if selections is not None and ns.query is None and ns.dimension is None:
            if ns.subject is not None:
                raise _CommandError("invalid_recommend_options","组合主体须写在每条 selection 中。")
            result=recommend_scheme(scene,selections)
            if ns.atlas:
                from ..atlas_recommendation import atlas_scheme
                result=atlas_scheme(scene,result)
            # Preserve the legacy full API object for an unsealed plain
            # advisor read. Explicit --out/--summary or --atlas opts into
            # the same selectable report contract as a preset.
            if ns.out or ns.summary or ns.atlas:
                from ..flow_contract import seal_recommendations, recommendation_report_summary
                result=seal_recommendations(scene,result,source_path=ns.scene)
                if ns.out:
                    from ..intent_planner import write_new_json
                    write_new_json(ns.out,result)
                    return recommendation_report_summary(result,ns.out,ns.scene)
            return result
        result = recommend_methods(scene,query=ns.query,dimension=ns.dimension,subject=ns.subject,limit=6 if ns.limit is None else ns.limit,selections=selections,atlas=ns.atlas)
        from ..flow_contract import seal_recommendations, recommendation_report_summary
        sealed = seal_recommendations(scene,result,source_path=ns.scene)
        if ns.out:
            from ..intent_planner import write_new_json
            write_new_json(ns.out,sealed)
            return recommendation_report_summary(sealed,ns.out,ns.scene)
        return sealed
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
        from ..catalog import load_catalog

        loaded = _source_call(load_catalog, catalog_path)
        if command == "search":
            from ..catalog import search_catalog

            return search_catalog(loaded, ns.query, limit=ns.limit)
        from ..catalog import show_entry

        try:
            return show_entry(loaded, ns.id)
        except KeyError as exc:
            raise _CommandError("entry_not_found", f"资料目录没有该编号：{ns.id}。可用 method schema 查询内置手法。",
                                id=ns.id, next_command=runnable) from exc

    if command == "import-skill":
        from ..catalog import import_skill

        return _source_call(import_skill, ns.zip, ns.out,
                            original_pdf=ns.original_pdf, supplement_pdf=ns.supplement_pdf)

    if command == "schema":
        from ..compiler import scene_schema

        from ..inspection_views import schema_view
        return schema_view(scene_schema(), summary=getattr(ns,"summary",False), section=getattr(ns,"section",None))

    if command == "coordination":
        from ..production import coordination_report

        scene = _read_object(ns.scene)
        report = coordination_report(scene)
        if ns.director:
            from ..compiler import compile_scene
            from ..visual_director import build_visual_director

            compiled = compile_scene(scene, strict=False)
            report["director_plan"] = compiled.get("director_plan", build_visual_director({}))
        return report

    if command == "preflight":
        from ..render_preflight import preflight_render

        return preflight_render(*_read_pair(ns.scene, ns.backend), layout_policy=_layout_policy(ns.layout_control))

    if command == "resolutions":
        from ..delivery_contract import resolution_presets

        return resolution_presets(ns.ratio)

    if command == "confirm-intent":
        from ..flow_contract import confirm_intent
        from ..intent_planner import write_new_json
        scene = confirm_intent(_read_object(ns.scene))
        if ns.out:
            write_new_json(ns.out, scene)
            if not getattr(ns, "json", False):
                return _saved_scene_summary(scene, ns.out)
        return scene
    if command == "choose":
        from ..flow_contract import choose_candidate, choose_recommendation, intent_delivery_issue
        from ..intent_planner import write_new_json
        if ns.report == ns.scene == "-":
            raise _CommandError("stdin_conflict", "报告与来源场景至多一项从 stdin 读取。")
        report = _read_object(ns.report)
        if report.get("recommendation_report_version") == 1:
            if not ns.scene or ns.project or ns.accept_prose:
                raise _CommandError("recommendation_choose_source", "推荐选择需要 --scene 原规格；另存 --out，不确认原文或写历史。")
            scene = choose_recommendation(report, _read_object(ns.scene), identity=ns.id, number=ns.number, source_path=ns.scene)
        else:
            if report.get("candidate_report_version") != 1:
                raise _CommandError("choose_report_type", "这不是已保存的创作或可重放推荐报告；请用 create/recommend --out，旧单手法报告需重新推荐。")
            if ns.scene:
                raise _CommandError("choose_unused_scene", "创建候选已包含完整场景，不需要 --scene。")
            scene = choose_candidate(report, identity=ns.id, number=ns.number, accept_prose=ns.accept_prose)
        if ns.out:
            write_new_json(ns.out, scene)
        if ns.project:
            if intent_delivery_issue(scene, delivery=True):
                raise _CommandError("intent_confirmation_required", "待确认草稿不能存为已选历史；先确认原文。")
            import time
            ns.project.mkdir(parents=True, exist_ok=True)
            target = ns.project / f"ds-shot-{time.time_ns()}.json"
            write_new_json(str(target), scene)
            print(f"已选镜头保存至 {target}", file=sys.stderr)
        if not getattr(ns, "json", False) and (ns.out or ns.project):
            return _saved_scene_summary(scene, ns.out or str(target))
        return scene
    if command == "create":
        from ..create import create_portraits
        if ns.out and (ns.scene_only or ns.remember):
            raise _CommandError("create_output_conflict", "--out 保存候选报告；再用 choose 选择场景，不同时保存历史或 scene-only。")
        if ns.verbose and not ns.out:
            raise _CommandError("create_verbose", "--verbose 需配合 --out。")
        if len(ns.avoid) > 32 or ns.avoid.count("-") > 1 or (ns.scene_only and ns.count != 1):
            raise _CommandError("create_inputs", "最多 32 份历史场景，stdin 仅一次，--scene-only 仅限一个候选。")
        if ns.project is None and (ns.remember or ns.avoid_recent is not None):
            raise _CommandError("create_project", "历史操作需要 --project 目录。")
        if (ns.avoid_recent or 1) > 32 or (ns.remember and ns.count != 1):
            raise _CommandError("create_history", "--avoid-recent 至多 32，保存时请选择单一方案。")
        history = [_read_object(path) for path in ns.avoid]
        if ns.project is not None:
            if ns.project.exists() and not ns.project.is_dir():
                raise _CommandError("create_project", "项目路径须为目录。")
            limit = min(ns.avoid_recent or 10, 32-len(history))
            recent = sorted((p for p in ns.project.glob("ds-shot-*.json")
                             if not p.is_symlink() and p.is_file()), reverse=True)[:limit]
            history.extend(_read_object(str(p)) for p in recent)
        result = create_portraits(ns.text, count=ns.count, direction=ns.direction, closed=ns.closed_set,
                                  avoid=history)
        # A zero-candidate report is not a selectable or deliverable scene,
        # even if a producer reported a partial or ready status. Use the
        # same business-error protocol as an empty shot_options pool.
        if not result["options"]:
            from ..workflow import WorkflowError
            raise WorkflowError("shot_unavailable", "没有符合条件的候选，请检查简报和排除原因。", "select",
                                details={"excluded": result.get("excluded", []),
                                         "questions": result.get("questions", []),
                                         "shortfall": result.get("shortfall", ns.count)})
        if ns.accept_prose and result["delivery_status"] == "needs_confirmation":
            from ..flow_contract import confirm_intent
            for option in result["options"]:
                option["scene"] = confirm_intent(option["scene"])
                option["prompt_scope"] = "specification_ready"
            result["delivery_status"] = "ready"
        if ns.remember and result["delivery_status"] != "ready":
            raise _CommandError("intent_confirmation_required", "先明确确认待答项，再保存已选镜头。")
        if ns.remember:
            import time
            from ..intent_planner import write_new_json
            ns.project.mkdir(parents=True, exist_ok=True)
            target = ns.project / f"ds-shot-{time.time_ns()}.json"
            write_new_json(str(target), result["options"][0]["scene"])
            result["saved"] = str(target)
        if ns.out:
            from ..flow_contract import seal_report, candidate_summary
            from ..intent_planner import write_new_json
            seal_report(result)
            write_new_json(ns.out, result)
            return result if ns.verbose else candidate_summary(result, ns.out)
        return result["options"][0]["scene"] if ns.scene_only else result
    if command == "shot-options":
        from ..shot_options import shot_options
        if len(ns.avoid) > 32 or [ns.brief, *ns.avoid].count("-") > 1:
            raise _CommandError("shot_inputs", "最多比较 32 份历史场景，标准输入只能使用一次。")
        return shot_options(_read_object(ns.brief), avoid=[_read_object(path) for path in ns.avoid],
                            select=ns.select, closed=ns.closed_set, explore=ns.explore, expand=ns.expand)
    if command == "frame-review":
        from ..frame_review import frame_review_plan, review_frame

        if ns.previous is not None and ns.observed is None:
            raise _CommandError("review_previous", "--previous 需配合 --observed；量化对照另外指定 --measure-figures 或 --measure。")
        artifact_mode = ns.artifact_image is not None or ns.artifact_aspect is not None
        if (ns.previous_artifact_image is not None and (ns.previous is None or ns.artifact_image is None)
                or artifact_mode and ns.previous is not None and (ns.artifact_image is None or ns.previous_artifact_image is None)):
            raise _CommandError("review_previous_artifact", "图像绑定的前后轮对照须同时提供 --artifact-image 和 --previous-artifact-image。")
        if ns.backend is not None and ns.handoff is None:
            raise _CommandError("review_backend_requires_handoff", "--backend 需配合 --handoff，使用 compile 时保存的回执与原档案。")
        if sum(path == "-" for path in (ns.scene, ns.observed, ns.measure, ns.previous, ns.handoff, ns.backend)) > 1:
            raise _CommandError("stdin_conflict", "场景、交付回执、观察记录、量化配置、生成端档案至多一项从 stdin 读取。")
        measurements = "figures" if ns.measure_figures else (_read_object(ns.measure) if ns.measure else None)
        handoff = _read_object(ns.handoff) if ns.handoff is not None else None
        backend_profile = _read_object(ns.backend) if ns.backend is not None else None
        if ns.observed is None:
            return frame_review_plan(_read_object(ns.scene), measurements=measurements, handoff=handoff,
                                     backend_profile=backend_profile, artifact_image=ns.artifact_image, artifact_aspect=ns.artifact_aspect)
        scene, observations = _read_pair(ns.scene, ns.observed)
        if ns.previous is not None:
            from ..frame_review import compare_observations, review_frame_pair
            result, previous = review_frame_pair(scene, observations, _read_object(ns.previous),
                                                measurements=measurements, handoff=handoff,
                                                backend_profile=backend_profile, artifact_image=ns.artifact_image, previous_artifact_image=ns.previous_artifact_image,
                                                artifact_aspect=ns.artifact_aspect)
            if artifact_mode and any(row.get("observation_binding") != "local_digest_match" or row.get("artifact_issues")
                                     for row in (previous, result)):
                raise _CommandError("review_previous_artifact_unverified", "前后轮必须各自核对文件摘要及容器元数据后才比较。")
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
    if command == "manifest":
        from ..delivery_contract import audit_delivery, expected_manifest

        if ns.observed:
            scene, observed = _read_pair(ns.scene, ns.observed)
            return audit_delivery(_checked_scene(scene, "manifest"), observed)
        return expected_manifest(_checked_scene(_read_object(ns.scene), "manifest"))

    if command == "switch-direction":
        from ..directions import switch_direction
        return switch_direction(_read_object(ns.scene),ns.direction)

    if command == "directions":
        from ..directions import list_directions

        return list_directions(include_writes=ns.writes)

    if command == "draft":
        from ..compiler import validate_scene as validate_delivery_scene
        from ..draft import build_draft
        from ..directions import apply_direction

        if ns.asset_catalog and not ns.assets:
            raise _CommandError("asset_selection_required", "--asset-catalog 需与显式的 --assets 一起使用。")
        brief, asset_data = (_read_pair(ns.brief, ns.assets) if ns.assets else (_read_object(ns.brief), None))
        prepared = apply_direction(brief)

        def review(scene):
            return validate_delivery_scene(scene, delivery=True)

        result = build_draft(prepared, delivery_validator=review)
        if asset_data is not None:
            from ..assets import apply_assets, load_asset_catalog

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
            if ns.out is not None:
                ns.delivery = ns.require_coordination = ns.handoff = True
            if ns.handoff and ns.include_source:
                raise _CommandError("incompatible_output_options", "--handoff 或 --out 与 --include-source 不能同时使用。" if ns.out is not None
                                    else "--handoff 与 --include-source 不能同时使用。")
            if ns.handoff and ns.out is None and not getattr(ns, "json", False):
                raise _CommandError("handoff_json_required", "使用 --handoff 时须加 --json，避免丢失引用与投送诊断。")
            if ns.scene == ns.backend == "-":
                raise _CommandError("ambiguous_stdin", "场景和生成端规格不能同时从 stdin 读取。")
            policy = _layout_policy(ns.layout_control)
            if policy is not None:
                if not ns.backend:
                    raise _CommandError("layout_control_backend_required", "使用 --layout-control 时须提供 --backend。")
                if ns.out is None and not getattr(ns, "json", False):
                    raise _CommandError("layout_control_json_required", "使用 --layout-control 时须加 --json，保留结构化投送数据。")
        scene = _read_object(ns.scene)
        if command == "validate":
            from ..compiler import validate_scene

            result = (validate_scene(scene, delivery=True) if ns.delivery
                      else validate_scene(scene, strict=ns.strict))
            if ns.require_coordination:
                from ..frame_coordination import require_coordination
                result = require_coordination(result)
            if ns.summary:
                from ..diagnostic_output import validation_summary
                result = validation_summary(result, flags=tuple(flag for flag, active in (
                    ("--strict", ns.strict), ("--delivery", ns.delivery),
                    ("--require-coordination", ns.require_coordination)) if active))
            return result
        from ..compiler import _compile_with_projection

        result, frame = (_compile_with_projection(scene, delivery=True) if ns.delivery
                         else _compile_with_projection(scene, strict=True))
        if ns.require_coordination:
            from ..frame_coordination import require_coordination
            result = require_coordination(result)
        error = None
        backend_profile = None
        try:
            backend_profile = _read_object(ns.backend) if ns.backend else None
            result = _prepare_render_prompt(result, ns.prompt_style, backend_profile,
                                            layout_policy=policy, _frame=frame)
            if result.get("ok") and ns.max_chars is not None:
                actual = len(result["prompt"])
                if actual > ns.max_chars:
                    raise _CommandError("prompt_too_long", f"prompt has {actual} characters, limit is {ns.max_chars}",
                                        actual=actual, limit=ns.max_chars)
        except _CommandError as exc:
            if not ns.handoff or exc.status != 2:
                raise
            error = {**exc.data["error"], **({"preflight": exc.data["preflight"]} if "preflight" in exc.data else {})}
        if ns.handoff:
            from ..render.handoff_receipt import handoff_receipt
            receipt = handoff_receipt(result, scene, prompt_style=ns.prompt_style, delivery=ns.delivery,
                                      require_coordination=ns.require_coordination, layout_policy=policy, error=error, _frame=frame,
                                      backend_profile=backend_profile)
            if ns.out is not None and receipt["ok"]:
                if receipt["prompt_scope"] != "delivery_admitted":
                    raise _CommandError("handoff_delivery_scope", "此回执不是正式投送范围；未保存。")
                from ..intent_planner import write_new_json
                write_new_json(ns.out, receipt)
            return receipt
        if not result.get("ok") and not ns.include_source:
            from ..diagnostic_output import omit_compile_source
            result = omit_compile_source(result, scene)
        return result

    if command == "variants":
        scene, options = _read_pair(ns.scene, ns.options)
        from ..compiler import validate_scene
        from ..workflow import variants

        base_delivery = validate_scene(scene, delivery=True)["ok"]
        base_strict = base_delivery or validate_scene(scene, strict=True)["ok"]
        result = variants(scene, options, count=ns.count, seed=ns.seed, report=ns.report,
                          validator=lambda candidate: validate_scene(candidate, strict=base_strict, delivery=base_delivery))
        if ns.report:
            result["validation_mode"] = "delivery" if base_delivery else "strict" if base_strict else "draft_only"
            result["delivery_ready"] = bool(base_delivery and result["ok"])
        return result

    if command == "revise":
        from ..production import apply_production_patch, revise_with_production
        from ..workflow import revise_scene, scene_edit_receipt

        if not (ns.changes or ns.production):
            raise _CommandError("missing_changes", "请提供 --changes 或 --production。")
        if [ns.scene, ns.changes, ns.production].count("-") > 1:
            raise _CommandError("ambiguous_stdin", "修订输入至多一项可从 stdin 读取。")
        before = _read_object(ns.scene)
        changes = _read_object(ns.changes) if ns.changes else {}
        if ns.production and (ns.changes or ns.unlock):
            scene = revise_with_production(before, changes, _read_object(ns.production), unlock=ns.unlock)
        elif ns.changes or ns.unlock:
            scene = revise_scene(before, changes, unlock=ns.unlock)
        else:
            scene = apply_production_patch(before, _read_object(ns.production))
        scene = _checked_scene(scene, command)
        if ns.receipt:
            return scene_edit_receipt(before,scene,operation='revise',explicit_goal='goal' in changes)
        _warn_goal_change(before, scene, 'revise')
        return scene

    if command == "round":
        from ..rounds import start_round

        if sum(path == "-" for path in (ns.scene, ns.changes, ns.cast_decisions)) > 1:
            raise _CommandError("ambiguous_stdin", "新轮输入至多一项可从 stdin 读取。")
        scene, changes = (_read_pair(ns.scene, ns.changes) if ns.changes
                          else (_read_object(ns.scene), None))
        decisions = _read_object(ns.cast_decisions) if ns.cast_decisions else None
        return _checked_scene(start_round(scene, ns.goal, changes=changes, lock=ns.lock,
                                          cast_decisions=decisions), command)

    if command == "diff":
        before, after = _read_pair(ns.before, ns.after)
        from ..workflow import diff_scenes

        return diff_scenes(before, after)

    if command == "merge":
        base, overlay = _read_pair(ns.base, ns.overlay)
        from ..workflow import merge_scenes, scene_edit_receipt

        scene = _checked_scene(merge_scenes(base, overlay, preserve_goal=ns.preserve_goal,
                                            replace_goal=ns.replace_goal), command)
        ignored = not ns.replace_goal and "goal" in overlay and overlay["goal"] != base["goal"]
        if ns.receipt:
            return scene_edit_receipt(base, scene, operation='merge', explicit_goal=ns.replace_goal,
                                      ignored_overlay_goal=ignored)
        if ignored:
            print("overlay_goal_ignored: merge 未采用叠加层 goal；按字段叠加保留原目标。"
                  "若确认采用该目标，使用 --replace-goal；用 --receipt 查看变更回执。", file=sys.stderr)
        _warn_goal_change(base, scene, 'merge')
        return scene

    raise AssertionError(f"unhandled command: {command}")


def _saved_scene_summary(scene: dict, path: str) -> dict:
    """Point to the authoritative saved scene; never imply delivery admission."""
    from shlex import quote
    from ..flow_contract import intent_review

    review = intent_review(scene)
    pending = bool(review and (review["state"] != "accepted" or review["goal"] != scene.get("goal")))
    target = quote(path)
    if pending:
        confirmed = Path(path).with_name(Path(path).stem + "-confirmed.json")
        commands = [f"ds confirm-intent {target} --accept-prose --out {quote(str(confirmed))}"]
        note = "先核对待确认原文；只在确认保留原文后运行命令。有冲突先修订，再使用最新规格严格编译。"
    else:
        handoff = Path(path).with_name(Path(path).stem + "-handoff.json")
        commands = [f"ds compile {target} --out {quote(str(handoff))}"]
        note = "已保存规格，不表示已通过最终投送或成图验收；精修后以最新规格严格编译。"
    return {"view": "summary", "saved_scene": path, "goal": scene["goal"],
            "intent_state": "pending" if pending else "accepted" if review else "not_required",
            "questions": review["questions"] if pending else [],
            "next_commands": commands, "note": note, "actual_image": "not_inspected"}


def _saved_handoff_summary(receipt: dict, path: str, scene_path: str, backend_path: str | None = None) -> dict:
    from shlex import quote

    profile_arg = (f" --backend {quote(backend_path)}"
                   if backend_path and backend_path != "-" else "")
    commands = ([f"ds frame-review {quote(scene_path)} --handoff {quote(path)}{profile_arg} --json"]
                if scene_path != "-" and backend_path != "-" else [])
    preflight_present = "render_preflight" in receipt
    note = ("完整参考绑定、投送条件与审计保存在回执；有参考或结构化条件时不能仅投送 prompt。"
            "保留同一源场景；外部成图后用 --artifact-image 指定实际文件并录入观察复查。")
    if scene_path == "-":
        note += " 场景来自 stdin：请保留与编译时完全一致的源场景，另存文件后用于 frame-review。"
    if preflight_present or receipt["policy"]["layout_control"]:
        note += (" 保留 compile 使用的原始 backend profile；frame-review --backend 使用该档案重放预检。"
                 "省略档案将标记 FRAME_REVIEW_HANDOFF_PREFLIGHT_UNVERIFIED，不能直接确认 production_ready。"
                 "不能移除预检以绕过验收。")
        if backend_path == "-":
            note += " 原档案来自 stdin：请将完全相同的 JSON 另存文件，再作为 --backend 提供。"
    return {"view": "summary", "saved_handoff": path, "prompt_scope": receipt["prompt_scope"],
            "coordination_status": receipt["coordination_status"],
            "prompt": receipt["prompt"],
            "reference_count": len(receipt["refs"]),
            "layout_control": receipt["policy"]["layout_control"],
            "preflight_present": preflight_present,
            "warnings": [{key: issue[key] for key in ("code", "path", "message") if key in issue}
                         for issue in receipt["issues"] if issue.get("severity") == "warning"],
            "next_commands": commands, "actual_image": "not_inspected",
            "note": note}


def _warn_goal_change(before: dict, after: dict, operation: str) -> None:
    """Keep raw SceneSpec JSON reusable without silently replacing its goal."""
    if before.get("goal") == after.get("goal"):
        return
    hint = ("；如需禁止变更，使用 --preserve-goal。" if operation == "merge" else "。")
    print(f"goal_changed: {operation} 已修改原 goal；请核对创作目标。"
          f"使用 --receipt 查看变更前后及授权来源{hint}", file=sys.stderr)


def _emit_json(result: Any, stream) -> None:
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2), file=stream)


def main(argv: Sequence[str] | None = None) -> int:
    if sys.version_info[:2] != (3, 14):
        print("ds 需要 Python 3.14.x，请使用 python3.14 -m ds。", file=sys.stderr)
        return 2
    args = list(sys.argv[1:] if argv is None else argv)
    # Choose the error stream even if parsing fails before there is a namespace.
    plain_compile = bool(args and args[0] == "compile" and "--json" not in args)
    try:
        ns = _make_parser().parse_args(args)
        plain_compile = ns.command == "compile" and not getattr(ns, "json", False)
        result = _dispatch(ns)
        failure = ns.command in {"compile", "validate", "audit-series", "coordination", "preflight"} and not result.get("ok")
        if ns.command == "variants" and ns.report:
            failure = not result.get("ok")
        if ns.command == "series-review" and ns.receipt is not None:
            failure = not result.get("production_ready" if ns.strict_production else "ready")
        if ns.command in {"manifest", "frame-review"} and ns.observed:
            failure = not result.get("production_ready" if ns.command == "frame-review" and ns.strict_production else "ok")
        if ns.command == "audit-series" and "production" in result:
            failure = failure or not result["production"].get("ok")
        if ns.command == "audit-series" and ns.baseline is not None:
            failure = failure or not result.get("continuity", {}).get("ok")
        if ns.command == "recommend" and ns.summary and not ns.out:
            from ..flow_contract import recommendation_summary
            result = recommendation_summary(result)
        if ns.command == "create" and not ns.scene_only and not ns.out and not getattr(ns, "json", False):
            for question in result["questions"]:
                print(question["message"], file=sys.stderr)
            for warning in dict.fromkeys(note for item in result["options"]
                                         for note in item["policy"].get("portrait_warnings", [])):
                print(warning, file=sys.stderr)
            if result["shortfall"]:
                print(f"符合条件的方案仅 {len(result['options'])} 个。", file=sys.stderr)
            if result["delivery_status"] != "ready":
                print("待确认；使用 --json 查看草稿候选，或明确 --accept-prose。未输出投送提示词。", file=sys.stderr)
                return 2
            if result.get("saved"):
                print(f"已选镜头保存至 {result['saved']}", file=sys.stderr)
            print("\n\n".join(item["prompt"] for item in result["options"]))
            return 0
        if plain_compile and not failure:
            if ns.out is not None:
                _emit_json(_saved_handoff_summary(result, ns.out, ns.scene, ns.backend), sys.stdout)
                return 0
            if not (ns.delivery and ns.require_coordination):
                print("specification_preview：未启用完整投送与协调检查。正式投送请用 --out HANDOFF 或 --delivery --require-coordination。", file=sys.stderr)
            for issue in result.get("issues", []):
                if issue.get("severity") == "warning":
                    print(f"{issue.get('code', 'warning')} {issue.get('path', '')}: {issue.get('message', '')}", file=sys.stderr)
            print(result["prompt"])
            return 0
        if ns.command == "assets" and _asset_bare(ns) and not getattr(ns, "json", False):
            print(_plain_asset_guide(result))
            return 0
        if ns.command == "start" and not ns.example and not getattr(ns, "json", False):
            from ..onboarding import plain_guide
            print(plain_guide(result))
            return 0

        if not getattr(ns, "json", False) and not getattr(ns, "summary", False):
            if ns.command == "schema" and getattr(ns, "section", None) is None:
                print("当前为完整 schema；简洁浏览加 --summary，精确区段用 --section PATH。stdout 不变。", file=sys.stderr)
            elif (ns.command in {"assets", "method"} and
                  getattr(ns, "asset_action" if ns.command == "assets" else "method_action", None) == "coverage" and
                  getattr(ns, "dimension", None) is None):
                print("当前为完整覆盖报告；简洁浏览加 --summary，精确维度用 --dimension AXIS。stdout 不变。", file=sys.stderr)

        if result == [] and not getattr(ns, "json", False) and ns.command != "assets":
            query = getattr(ns, "query", "") if ns.command in {"method", "template"} else ""
            if query:
                import shlex
                print("当前筛选未找到候选；可跨维度查看：ds discover "
                      + shlex.quote(query) + " --json。未自动放宽筛选或修改场景。", file=sys.stderr)
                if ns.command == "method" and getattr(ns, "dimension", None):
                    from ..intent_search import discover_choices
                    try:
                        related = discover_choices(query, kind="method", dimension=ns.dimension,
                                                   details=False)["related_searches"]
                    except ValueError:
                        related = []  # A method-only dimension need not exist in asset discovery.
                    if related:
                        print("相关手法实际写入维度：" + "、".join(r["dimension"] for r in related)
                              + "；请明确切换筛选后查看。", file=sys.stderr)
        if failure and not (ns.command == "compile" and ns.include_source):
            from ..diagnostic_output import bound_failure
            result = bound_failure(result)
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
    from ..diagnostic_output import bound_failure
    _emit_json(bound_failure(error), sys.stderr if plain_compile else sys.stdout)
    return status
