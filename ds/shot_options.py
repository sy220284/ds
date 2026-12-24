"""Explicit exploration of alternative solo portrait shots from one open brief."""
from copy import deepcopy
import re

from .goal_claims import goal_pieces

from .directions import apply_direction, list_directions
from .draft import build_draft
from .frame_coordination import require_coordination
from .global_scene_controls import effective_projection_model
from .layout import _ratio
from .scene_context import nonphotographic_medium
from .scene_validation import validate_scene
from .series import audit_series
from .workflow import WorkflowError

# Relative figure center and height; angles describe view, not actor movement.
_SHOTS = {
    "wide-left": (1/3, 2/3, .12, "环境大远景", "从远处略高的位置俯看", 35),
    "center-low": (.5, .53, .55, "全景", "低机位略向上仰拍", 28),
    "high-right": (2/3, .4, .28, "远景", "高机位斜俯视，展开地面层次", 50),
}
_CLOSED = "只呈现已声明的人物、物件与环境，不额外添加交通工具、装饰性前景或边角遮挡物。"
_AUTO = ("eastern-ink-space", "graphic-high-chroma", "noir-neon")


def _entry(value, source):
    return {"value": value, "status": "specified", "source": source}


def _expanded_shots():
    """Vary scale and breathing room independently, in normalized frame space."""
    shots = dict(_SHOTS)
    for side, x in (("left", 1/3), ("center", .5), ("right", 2/3)):
        for key, height, top, framing, lens in (
            ("portrait", .84, .06, "全身", 50),
            ("environment", .38, .35, "远景", 35),
            ("waist", .80, .08, "半身", 70),
            ("face", .62, .12, "面部特写", 85),
        ):
            shots[f"{key}-{side}"] = (x, top + height/2, height, framing, "平视", lens)
    return shots


def _candidate(prepared, owner, shot, ratio, closed, params):
    brief = deepcopy(prepared)
    fields = brief.setdefault("fields", {})
    fixed = brief.get("coherence", {}).get("fixed", {})
    source = "shot:" + shot
    x, y, h, scale, angle, lens = params
    crop = scale in ("半身", "面部特写")
    role = {"半身": "人物上半身", "面部特写": "面部"}.get(scale, "人物全身")
    width = h * {"半身": .64, "面部特写": .72}.get(scale, .42) / ratio
    if width / 2 > min(x, 1-x):
        raise WorkflowError("shot_width", "当前画幅放不下该人物框。", "aspect_ratio")
    anchor = {"id": "figure", "subject": owner, "label": role, "role": role,
              "box": [x-width/2, y-h/2, width, h], "keep": True}
    where = ("左下三分点" if shot == "wide-left" else "画面中轴" if x == .5
             else "左侧三分线" if x < .5 else "右侧三分线")
    writes = {"layout": {"anchors": [anchor]}, "composition": f"人物位于{where}，轮廓与背景分离",
              "framing": f"{scale}，从头到脚完整入画，为随身物件留足边距"}
    if not any(p.endswith((".hand_gesture", ".action", ".pose")) for p in fields):
        writes["framing"] = f"{scale}，从头到脚完整入画"
    if crop:
        writes["composition"] += "，视线附近保留干净空间"
        writes["framing"] = "半身，腰部附近自然裁切，保留头顶" if scale == "半身" else "面部特写，完整保留发际与下颌"
        # A visible crop must never be used as a full-body measurement.
        if any(p.endswith((".hand_gesture", ".action", ".pose")) and r.get("value")
               for p, r in fields.items()):
            raise WorkflowError("shot_action", "已写动作需要完整入画，暂不自动裁切。", "framing")
    if fields.get("style", {}).get("source") == "direction:natural-snapshot":
        if crop:
            writes["composition"] += "。背景亮斑避开脸部边缘"
        elif h <= .4:
            writes["composition"] += "。用环境线条引向人物，脚底贴合地面"
        else:
            writes["composition"] += "。画面边缘避开关节"
    for path in ("framing", "composition"):
        if path in fields:
            writes.pop(path)
    if "camera.angle" not in fields:
        writes["camera.angle"] = angle
    if "camera.lens_mm" not in fields:
        if "camera.lens_mm" in fixed or "camera.lens_mm" in brief.get("prepare", []):
            raise WorkflowError("shot_protected", "保留焦距待定或固定状态。", "camera.lens_mm")
        if nonphotographic_medium(fields) or effective_projection_model(fields) in ("orthographic", "oblique"):
            fields["camera.lens_mm"] = {"status": "not_applicable", "value": None, "source": source}
        else:
            writes["camera.lens_mm"] = lens
    if closed:
        negative = fields.get("negative")
        if negative is not None and (negative.get("locked") or not isinstance(negative.get("value"), str)):
            raise WorkflowError("shot_protected", "现有排除项不可追加，请明确修订。", "negative")
        writes["negative"] = (negative["value"].rstrip("。") + "。" if negative else "") + _CLOSED
    for path, value in writes.items():
        if path in fixed or path in brief.get("prepare", []):
            raise WorkflowError("shot_protected", "不能替换已固定或待定的字段。", path)
        if path == "negative" and path in fields:
            fields[path] = {**fields[path], "value": value, "source": fields[path].get("source", "brief") + " + closed-set"}
        else:
            fields[path] = _entry(value, source)
    scene = build_draft(brief)["scene"]
    checked = require_coordination(validate_scene(scene, delivery=True))
    if not checked["ok"]:
        raise WorkflowError("shot_incomplete", "候选未通过交付检查。", "fields",
                            details={"issues": [i for i in checked["issues"] if i["severity"] == "error"][:6]})
    return scene


def _same_shot(prior, scene):
    # A missing pose prevents a series-level identity judgment. The shot
    # itself can still repeat exactly, even in a minimal core portrait.
    axes = ("aspect_ratio", "layout", "framing", "composition", "camera.angle", "camera.lens_mm")
    if all(prior["fields"].get(k, {}).get("value") == scene["fields"][k]["value"] for k in axes):
        return True
    return audit_series([prior, scene])["pairs"][0]["kind"] in ("near", "exact")


def shot_options(brief, *, avoid=(), select=None, closed=False, explore=(), expand=False):
    """Offer alternatives only on explicit request, never replace authored framing."""
    if select is not None and (not isinstance(select, str) or not select.strip()):
        raise WorkflowError("shot_id", "候选 ID 不能为空。", "select")
    if not isinstance(brief, dict):
        raise WorkflowError("shot_brief", "使用 JSON 简报对象。", "brief")
    if not isinstance(brief.get("fields", {}), dict):
        raise WorkflowError("shot_fields", "fields 必须为路径到记录的对象。", "fields")
    # Explicit unknowns remain reserved. Only planner-scaffolded slots are open.
    brief = deepcopy(brief)
    for path in ("composition", "framing", "style"):
        if brief.get("fields", {}).get(path) == {"status": "unknown", "value": None, "source": "plan:open"}:
            del brief["fields"][path]
    original = apply_direction(brief)
    base = build_draft(original)["scene"]
    fields = original.get("fields", {})
    owners = {p.split(".")[1] for p in base["fields"] if p.startswith("subjects.")}
    if any(p.startswith("character.") for p in base["fields"]):
        owners.add("main")
    if base["profile"] != "portrait" or len(owners) != 1:
        raise WorkflowError("shot_subject", "需要单人肖像简报。", "subjects")
    pinned = {}
    for path in ("layout", "framing", "composition"):
        if path in fields:
            value = fields[path].get("value")
            if expand and isinstance(value, str) and (
                    (path == "framing" and value in ("半身", "全身", "全景", "面部特写", "远景"))
                    or (path == "composition" and value in ("人物居中", "主体居中", "中心构图"))):
                pinned[path] = value
                continue
            raise WorkflowError("shot_protected", "请使用未指定布局、构图和景别的简报。", path)
    if not fields.get("aspect_ratio", {}).get("value"):
        raise WorkflowError("shot_ratio", "明确画幅后再计算人物框。", "fields.aspect_ratio")
    ratio = float(_ratio(fields.get("aspect_ratio", {}).get("value"), "fields.aspect_ratio"))
    for index, prior in enumerate(avoid):
        if not validate_scene(prior, strict=True)["ok"]:
            raise WorkflowError("shot_history", "历史场景需要通过严格检查。", f"avoid.{index}")
    options, excluded = [], []
    styled = "direction" in brief or "style" in fields
    if explore and (styled or len(explore) > 8 or len(set(explore)) != len(explore)
                    or set(explore) - {row["id"] for row in list_directions()}):
        raise WorkflowError("shot_directions", "在未指定风格的简报上选择一至八个不重复的内置方向。", "explore")
    directions = (brief.get("direction"),) if styled else (explore or _AUTO)
    shots = _expanded_shots() if expand else _SHOTS
    if expand:
        for _, text in goal_pieces(base):
            match = re.fullmatch(r"人物(?:全身|从头到脚)?(?:只|仅)?占画高([0-9]{1,3}(?:[.][0-9]+)?)%", text)
            if match and .01 <= (h := float(match[1])/100) <= .98:
                for side, x in (("left", 1/3), ("center", .5), ("right", 2/3)):
                    shots["scale-"+side] = (x, min(.95-h/2, 2/3) if h < .5 else .5, h,
                                           "远景" if h < .4 else "全身", "平视", 35 if h < .4 else 50)
    for direction in directions:
        for shot, params in shots.items():
            name = f"{direction or 'custom'}/{shot}"
            if select and name != select:
                continue
            try:
                if ("framing" in pinned and pinned["framing"] != params[3]
                        or "composition" in pinned and params[0] != .5):
                    raise WorkflowError("shot_pinned", "与指定景别或构图不符。", "fields")
                if direction == "isometric-diorama" and shot != "high-right":
                    raise WorkflowError("shot_projection", "等距微缩场景仅推荐高位斜俯视。", "camera.angle")
                prepared = original if styled else apply_direction({**brief, "direction": direction})
                scene = _candidate(prepared, next(iter(owners)), shot, ratio, closed, params)
            except ValueError as exc:
                excluded.append({"id": name, "reason": getattr(exc, "code", "invalid_shot"),
                                 "message": str(exc), "details": getattr(exc, "details", None)})
                continue
            matches = [i for i, prior in enumerate(avoid)
                       if _same_shot(prior, scene)]
            if matches:
                excluded.append({"id": name, "reason": "similar_shot", "history_indices": matches})
                continue
            if select:
                return scene
            values = scene["fields"]
            options.append({"id": name, "box": values["layout"]["value"]["anchors"][0]["box"],
                            **{p: values[p]["value"] for p in ("framing", "composition", "camera.angle", "camera.lens_mm")}})
    if not options:
        raise WorkflowError("shot_unavailable", "没有符合条件的候选，请检查所选 ID、简报和历史。",
                            "select", details={"excluded": excluded})
    return {"options": options, "excluded": excluded, "actual_image": "not_inspected"}
