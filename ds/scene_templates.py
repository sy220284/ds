"""Opt-in composition recipes for a current SceneSpec, not an image analyser."""
from __future__ import annotations

from .onboarding import blocking_hint

from copy import deepcopy
from math import isfinite
import re
from typing import Any

from .validation.scene_validation import validate_scene
from .composition_guards import _hands
from .layout import LayoutError, _ratio
from .workflow import WorkflowError

__all__ = ["list_scene_templates", "get_scene_template", "plan_scene_template", "register_scene_templates"]

_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_REPLACE = ("composition.description", "framing.description", "layout.attention", "layout.anchors")
_WRITES = ("composition", "framing", "layout")
_PREFIX = {"spiral-stair-scale": "tpl-stair-", "remote-anchor-negative-space": "tpl-remote-",
           "split-waterline-continuity": "tpl-water"}
_SIDE = {"left": "左", "right": "右"}
_LIMBS = {"left_forearm": "左前臂", "right_forearm": "右前臂"}
# Mirrors the conventional scale aliases in series.py; only exact labels
# are classified, never arbitrary prose.
_FRAME_SCALE_KEYS = ("shot", "scale", "shot_size", "shot_scale", "distance_class", "size", "景别")
_FULL_FIGURE_INCOMPATIBLE = {
    "中全景", "七分身", "膝上景", "three quarter", "中景", "medium full shot", "medium shot", "close shot",
    "极特写", "大特写", "超近景", "特写", "脸部特写", "面部特写", "头肩", "头肩近景", "头像",
    "近景", "中近景", "半身", "上半身", "胸部以上", "close up", "closeup", "extreme close up",
    "headshot", "head and shoulders", "medium close up", "upper body", "chest up",
}


def _binding(kind: str, label: str) -> dict:
    return {"type": kind, "label": label, "required": True}


def _number(label: str, default: float, minimum: float, maximum: float) -> dict:
    return {"type": "number", "label": label, "default": default,
            "min": minimum, "max": maximum, "unit": "normalized_frame"}


def _choice(label: str, default: str, options: dict) -> dict:
    return {"type": "enum", "label": label, "default": default, "choices": options}


_ACTOR_PARAM = {"actor": _binding("subject_id", "当前场景中唯一的人物")}
_RECIPES = {
    "spiral-stair-scale": {
        "title": "建筑尺度旋梯与小人物（明确远景）",
        "parameters": {
            **_ACTOR_PARAM,
            "stair": _binding("object_id", "当前场景中能支撑人物的旋梯或环形阶道"),
            "actor_side": _choice("人物所在梯段", "left", _SIDE),
            "actor_height": _number("全身高度占画高", .12, .08, .20),
            "curve_direction": _choice("由近梯向远梯的旋向", "clockwise",
                                       {"clockwise": "顺时针", "counterclockwise": "逆时针"}),
        },
        "checks": [
            "从上层弧边顺着台阶读到较近梯段，能看到同一座阶梯的转折和层次。",
            "中部开口干净，栏线不横切人物；没有额外的高亮道具抢走注意力。",
            "人物保留全身，脚落在真实梯面，用较小体量交代建筑尺度。",
        ],
    },
    "remote-anchor-negative-space": {
        "title": "人物、引导线与远物留白",
        "parameters": {
            **_ACTOR_PARAM,
            "guide": _binding("object_id", "形成可见引导线的当前物件，如路径、栏杆或沙脊"),
            "target": _binding("object_id", "与引导线不同的当前远端物件"),
            "side": _choice("人物所在画面一侧", "right", _SIDE),
            "guide_origin": _choice("导线人物端", "hand", {"hand": "靠导线侧的手", "ground": "人物脚边地面"}),
            "target_y": _number("远物中心距画面上沿", .27, .20, .36),
            "target_height": _number("远物高度占画高", .12, .07, .20),
            "empty_height": _number("上方连续留白框的高度", .34, .24, .37),
        },
        "checks": [
            "依次看到完整人物、方向清楚的实体导线、独立可辨的远物；导线不是孤立装饰。",
            "两端不重叠、不相切，远物没有被裁掉或虚化成不可辨的一点。",
            "上方留白连续；没有凭空增加第三主体，也没有把观看动线当作人物视线。",
        ],
    },
    "split-waterline-continuity": {
        "title": "跨水线同一肢段连续",
        "parameters": {
            **_ACTOR_PARAM,
            "water": _binding("object_id", "当前场景中可见的稳定水面边界"),
            "limb": _choice("穿过水线的唯一肢段", "left_forearm", _LIMBS),
            "waterline_y": _number("水线距画面上沿", .48, .28, .72),
            "limb_x": _number("跨线处距画面左沿", .55, .22, .78),
            "refraction_shift": _number("水下段水平偏移量（向右为正）", .02, -.04, .04),
        },
        "checks": [
            "水线上下属于同一张画、同一个人、同一侧前臂；交界两端相接，掌腕位于水侧。",
            "穿水线的轮廓只发生轻微连续偏折，衣缘、肤色和手脚方向具有对应关系。",
            "倒影及水波不复制肢体或制造第二个人，水下轮廓仍可读。",
        ],
    },
}


def list_scene_templates() -> list[dict]:
    """List only registered recipes, with no inferred selection."""
    return [{"id": identity, "title": row["title"]} for identity, row in sorted(_RECIPES.items())]


def get_scene_template(identity: str) -> dict:
    """Expose exact input types, ranges, scope and visible quality checks."""
    row = _RECIPES.get(identity) if isinstance(identity, str) else None
    if row is None:
        raise WorkflowError("template_unknown", "请从 ds template list 选择模板 ID。", "template")
    return deepcopy({
        "id": identity, **row, "actor_count": row.get("actor_count", 1), "write_fields": list(_WRITES),
        "framing_policy": row.get("framing_policy", "partial" if identity == "split-waterline-continuity" else "full_figure"),
        "replaceable": list(_REPLACE),
        "requires": ["fields.aspect_ratio", "production.blocking.objects"],
        "scope": "authored_single_frame",
        "actual_image": "not_inspected",
    })


def _args(schema: dict, supplied: Any) -> dict:
    if type(supplied) is not dict:
        raise WorkflowError("template_parameter", "参数文件须为 JSON 对象。", "params")
    if unknown := sorted(supplied.keys() - schema.keys(), key=repr):
        raise WorkflowError("template_parameter", "参数未登记；请查看 template show。", f"params.{unknown[0]}")
    result = {}
    for name, spec in schema.items():
        path, kind = f"params.{name}", spec["type"]
        if spec.get("required") and name not in supplied:
            raise WorkflowError("template_parameter", "请填写当前场景中已声明的 ID。", path)
        value = supplied.get(name, spec.get("default"))
        if kind in {"subject_id", "object_id"}:
            valid = isinstance(value, str) and _ID.fullmatch(value) is not None
        elif kind == "number":
            valid = (type(value) in (int, float) and spec["min"] <= value <= spec["max"]
                     and isfinite(value))
        else:
            valid = isinstance(value, str) and value in spec["choices"]
        if not valid:
            raise WorkflowError("template_parameter", "参数类型、选项或范围不符；请查看 template show。", path)
        result[name] = value
    return result


def _check_scene(scene: Any, code: str) -> None:
    result = validate_scene(scene)
    if not result["ok"]:
        errors = [row for row in result["issues"] if row["severity"] == "error"]
        raise WorkflowError(code, errors[0]["message"], errors[0]["path"], details={"issues": errors})


def _frame_excluded(framing: dict) -> list:
    nested = framing.get("controls", {})
    return [*framing.get("excluded", []),
            *(nested.get("excluded", []) if isinstance(nested, dict) and isinstance(nested.get("excluded"), list) else [])]


def _bind(scene: dict, template: dict, params: dict) -> dict:
    fields = scene["fields"]
    from .actor_applicability import scene_actor_ids, actor_count_matches
    subjects = scene_actor_ids(scene)
    if params["actor"] not in subjects:
        raise WorkflowError("template_binding", "人物 ID 不在当前 SceneSpec；使用 fields 中已声明主体。", "params.actor")
    if not actor_count_matches(subjects, {"min_actors": template["actor_count"],
                                         "max_actors": template["actor_count"]}):
        raise WorkflowError("template_actor_count", "此模板只接受明确的单人场景，不会删减或新增人物。", "params.actor")
    objects = scene.get("production", {}).get("blocking", {}).get("objects", {})
    selected = {}
    for key, spec in template["parameters"].items():
        if spec["type"] != "object_id":
            continue
        identity = params[key]
        if identity not in objects:
            raise WorkflowError("template_binding", "物件 ID 未声明；先补 production.blocking.objects。" + blocking_hint(), f"params.{key}")
        framing = fields.get("framing", {}).get("value")
        if isinstance(framing, dict) and "object:" + identity in _frame_excluded(framing):
            raise WorkflowError("template_framing_conflict", "模板需要的已绑定物件被指定出画，请先调整取景。", "framing.excluded")
        selected[key] = objects[identity]
    if "stair" in selected:
        if selected["stair"]["kind"] != "support":
            raise WorkflowError("template_binding", "旋梯是脚下承重位置，请将该物件声明为 support。", "params.stair")
        block_actor = scene.get("production", {}).get("blocking", {}).get("actors", {}).get(params["actor"], {})
        if (block_actor.get("airborne") or block_actor.get("phase") == "airborne"
                or block_actor.get("support", {}).get("target", "object:" + params["stair"]) != "object:" + params["stair"]):
            raise WorkflowError("template_binding", "人物现有支撑关系与旋梯不符；先调整动作调度。", "params.stair")
    if "guide" in selected and params["guide"] == params["target"]:
        raise WorkflowError("template_binding", "导线和远物请绑定不同的已有物件。", "params.target")
    return {key: " ".join(row["label"].split()) for key, row in selected.items()}


def _anchor(identity: str, label: str, box: list, role: str, layer: str, actor: str | None = None) -> dict:
    return {"id": identity, "label": label[:160], "box": [round(v, 6) for v in box], "role": role,
            "layer": layer, "keep": True, **({"subject": actor} if actor else {})}


def _reserve(identity: str, label: str, box: list) -> dict:
    return {"id": identity, "label": label, "box": box}


def _relation(kind: str, a: str, b: str) -> dict:
    return {"kind": kind, "a": a, "b": b}


def _values(text: str, frame: str, anchors: list, attention: list, bindings: dict, *,
            geometry: list | None = None, visible: list | None = None, **layout_parts) -> dict:
    return {
        "composition": {"description": text},
        "framing": {"description": frame, "visible": ["anchor:" + row["id"] for row in anchors] + (visible or [])},
        "layout": {"anchors": anchors, "attention": attention,
                   "controls": {"bindings": bindings, **({"geometry": geometry} if geometry else {})}, **layout_parts},
    }


def _spiral(p: dict, names: dict, aspect: float) -> dict:
    stair, actor, size = names["stair"], p["actor"], p["actor_height"]
    upper, lower, figure = "tpl-stair-upper", "tpl-stair-landing", "tpl-stair-person"
    x = .18 if p["actor_side"] == "left" else .82
    width = size * .42 / aspect
    anchors = [
        _anchor(upper, stair + "的远层弧边", [.12, .12, .76, .16], "连续弧形引导线", "background"),
        _anchor(lower, stair + "的近侧承重梯段", [.09, .76, .82, .14], "台阶曲线与落脚面", "midground"),
        _anchor(figure, "梯面上完整的单人轮廓", [x - width / 2, .76 - size, width, size],
                "人物尺度标尺", "midground", actor),
    ]
    return _values(
        f"以「{stair}」的连续旋梯弧线为构图主轴：从远层弧边绕开中部开口，接到近侧承重梯段，"
        f"再读到画面{_SIDE[p['actor_side']]}侧单人。人物全身约占画高 {size:.0%}，脚落在梯面，栏线避开头部。",
        "环境尺度取景，远层弧边、近侧梯段和完整人物同框，空心区保持连贯。",
        anchors, [upper, lower, figure], {upper: f"object:{p['stair']}", lower: f"object:{p['stair']}",
                                          figure: f"subject:{actor}"},
        geometry=[{"id": "tpl-stair-curve", "kind": "spiral_curve", "turns": 1.5,
                   "rotation_deg": 90, "clockwise": p["curve_direction"] == "clockwise",
                   "box": [.09, .12, .82, .68]}],
        reserved=[_reserve("tpl-stair-open-center", "旋梯中心开口与连续负形", [.35, .34, .30, .27])],
        relations=[_relation("in_front_of", lower, upper), _relation("touch", figure, lower)],
    )


def _remote(p: dict, names: dict, aspect: float) -> dict:
    guide, object_name, actor = names["guide"], names["target"], p["actor"]
    figure, path, target = "tpl-remote-person", "tpl-remote-guide", "tpl-remote-target"
    lhs = p["side"] == "left"
    x_actor, x_target = (.185, .815) if lhs else (.815, .185)
    figure_width = .09 / aspect
    size, target_y = p["target_height"], p["target_y"]
    hand = p["guide_origin"] == "hand"
    start_x = x_actor + ((.33 if lhs else -.33) * figure_width if hand else 0)
    start_y = .64 + .18 * .34 if hand else .82
    guide_x, guide_y = (start_x + x_target) / 2, (target_y + start_y) / 2
    origin = "人物靠导线侧的手" if hand else "人物脚边地面"
    anchors = [
        _anchor(figure, "前部完整单人", [x_actor - figure_width / 2, .64, figure_width, .18], "第一视觉锚点", "foreground", actor),
        _anchor(path, guide + "的清晰导向段", [guide_x - .05, guide_y - .05, .10, .10], "串起两端的实体引导线", "midground"),
        _anchor(target, object_name, [x_target - .045, target_y - size / 2, .09, size], "远端第二实体锚点", "background"),
    ]
    return _values(
        f"人物在画面{_SIDE[p['side']]}下侧，远端「{object_name}」在对侧上方。"
        f"先读完整人物，再沿从{origin}接至远物中心的细导线「{guide}」，看清该远物；"
        "两个实体锚点彼此分离，导线承担视觉连接而不成为第三个主角，上方保留连续大片留白。",
        f"环境取景，把人物、可见导线「{guide}」与远端目标「{object_name}」收入同一画面，远物仍清楚可辨。",
        anchors, [figure, path, target], {figure: f"subject:{actor}", path: f"object:{p['guide']}",
                                          target: f"object:{p['target']}"},
        geometry=[{"id": path, "kind": "finite_diagonal", "diagonal": "up" if lhs else "down",
                   "box": [round(min(start_x, x_target), 6), target_y, round(abs(start_x - x_target), 6),
                           round(start_y - target_y, 6)]}],
        reserved=[_reserve("tpl-remote-upper-empty", "连续低干扰的上部留白",
                           [.05 if lhs else .47, .03, .48, p["empty_height"]])],
        relations=[_relation("no_overlap", figure, target), _relation("in_front_of", figure, path),
                   _relation("in_front_of", path, target)],
    )


def guide_issues(scene: dict) -> list[dict]:
    """Validate dependent endpoints of the remote and corridor template guides."""
    from .layout_geometry import guides
    fields = scene["fields"]
    entry = fields.get("layout", {})
    layout = entry.get("value")
    if not isinstance(layout, dict) or not layout.get("controls", {}).get("geometry"):
        return []
    anchors = {a["id"]: a["box"] for a in layout["anchors"]}
    issues = []
    for i, guide in enumerate(guides(layout["controls"], fields)):
        if guide["kind"] != "finite_diagonal":
            continue
        if guide["id"] == "tpl-remote-guide":
            required = ("tpl-remote-person", "tpl-remote-target", "tpl-remote-guide")
        elif guide["id"] in ("tpl-corridor-inner", "tpl-corridor-outer"):
            required = ("tpl-corridor-vanishing",)
        else:
            continue
        line = guide["paths"][0]
        for key in required:
            if key not in anchors:
                continue
            x, y, w, h = anchors[key]
            points = line
            if key == "tpl-remote-guide":
                points = [[(a+b)/2 for a, b in zip(*line)]]
            if not any(x-1e-6 <= px <= x+w+1e-6 and y-1e-6 <= py <= y+h+1e-6 for px, py in points):
                issues.append({"code": "TEMPLATE_GUIDE_DETACHED", "severity": "error",
                               "path": f"fields.layout.value.controls.geometry.{i}",
                               "message": f"导线 {guide['id']} 与 {key} 脱离，请同时修订导线和锚点。"})
    return issues


def _waterline(p: dict, names: dict, _aspect: float) -> dict:
    water, limb, actor = names["water"], _LIMBS[p["limb"]], p["actor"]
    upper, line, lower, hand = "tpl-water-upper", "tpl-waterline", "tpl-water-lower", "tpl-water-hand"
    hand_label = "左手" if p["limb"] == "left_forearm" else "右手"
    y, x, shift = p["waterline_y"], p["limb_x"], p["refraction_shift"]
    anchors = [
        _anchor(upper, "水线上方的" + limb + "轮廓", [x - .07, y - .18, .14, .18],
                "同一肢段的露出部分", "midground", actor),
        _anchor(line, water + "的交界带", [.09, y - .012, .82, .024], "跨界接续位置", "midground"),
        _anchor(lower, "同一" + limb + "的水下轮廓", [x - .07 + shift, y, .14, .20],
                "同一肢段的浸水部分", "midground", actor),
        _anchor(hand, "水下接在同一前臂末端的" + hand_label, [x - .06 + shift, y + .20, .12, .06],
                "同一侧腕掌的可见轮廓", "midground", actor),
    ]
    offset = ("对齐，不添加偏移" if not shift else
              f"相对水上段向{'右' if shift > 0 else '左'}轻微偏移，约占画宽 {abs(shift):.1%}")
    return _values(
        f"利用「{water}」把同一画面分出水上与水下。当前人物的{limb}穿过水线，上下两段共用同一交界；"
        f"水下段{offset}，交界处保持轮廓、衣缘与前臂方向的连续关系，手与对应前臂自然接续。",
        f"一个连贯画面保留{limb}水上段、交界和水下段，{hand_label}与腕部完整在水下；不切成拼图，不把倒影当作额外人物或肢体。",
        anchors, [upper, line, lower, hand], {upper: f"subject:{actor}", line: f"object:{p['water']}",
                                              lower: f"subject:{actor}", hand: f"subject:{actor}"},
        visible=[hand_label],
        relations=[_relation("touch", upper, lower), _relation("touch", lower, hand)],
    )


_BUILD = {"spiral-stair-scale": _spiral, "remote-anchor-negative-space": _remote,
          "split-waterline-continuity": _waterline}


def _require_visible_parts(scene: dict, actor: str, parts: list | tuple, *, full_figure: bool = False) -> None:
    """Respect the explicit frame-local projection without editing that policy.

    Missing/full scope leaves legacy templates unchanged. Partial is an exclusive
    list, whereas framing.visible is only a requirement and is not used here.
    """
    framing = scene["fields"].get("framing", {}).get("value")
    if not isinstance(framing, dict):
        return
    scopes = framing.get("subject_visibility", {})
    scope = scopes.get(actor, {}) if isinstance(scopes, dict) else {}
    if not isinstance(scope, dict):
        return  # Scene validation owns malformed declarations.
    path = f"framing.subject_visibility.{actor}"
    if scope.get("mode") == "offscreen":
        raise WorkflowError("template_framing_conflict", "模板需要该人物或其局部入画，但本镜已指定整人出画。", path)
    if scope.get("mode") != "partial":
        return
    if full_figure:
        raise WorkflowError("template_framing_conflict", "模板需要完整人物，而本镜只允许局部入画；请先调整本镜可见范围。", path)
    # Same elementary groups as frame_visibility; intentionally no body/identity
    # inference and no assumption that an arm automatically includes a hand.
    groups = {"hands": {"left_hand", "right_hand"}, "arms": {"left_arm", "right_arm"},
              "feet": {"left_foot", "right_foot"}, "eyes": {"left_eye", "right_eye"},
              "face": {"eyes", "left_eye", "right_eye", "brows", "nose", "mouth"},
              "cuffs": {"left_cuff", "right_cuff"}, "clothing": {"cuffs", "left_cuff", "right_cuff"}}
    def expand(items):
        return set(items) | {part for item in items for part in groups.get(item, ())}
    allowed = expand(scope.get("parts", []))
    needed = expand(parts)
    # A grouped requirement can be met by its individual explicit leaf parts.
    needed -= {group for group, children in groups.items() if group in needed and children <= allowed}
    if missing := sorted(needed - allowed):
        raise WorkflowError("template_framing_conflict", "本镜可见范围没有包含模板所需部位：" + "、".join(missing) + "。", path + ".parts")


def _check_framing(scene: dict, identity: str, args: dict) -> None:
    framing = scene["fields"].get("framing", {}).get("value")
    if isinstance(framing, str):
        framing = {"shot": framing}
    if not isinstance(framing, dict):
        return
    actor = args["actor"]
    template = get_scene_template(identity)
    required = [part.format(**args) for part in template.get("required_parts", [])]
    if identity == "split-waterline-continuity":
        side = args["limb"].split("_", 1)[0]
        required += [side + "_arm", side + "_hand"]
    _require_visible_parts(scene, actor, required, full_figure=template["framing_policy"] == "full_figure")
    excluded = _frame_excluded(framing)
    owners = {f"subjects.{actor}", "character"} if actor == "main" else {f"subjects.{actor}"}
    code = "template_framing_conflict"
    if any(item in owners or item in {f"subject:{actor}", f"actor:{actor}"} for item in excluded):
        raise WorkflowError(code, "模板人物已被明确指定出画，请先调整主体取景。", "framing.excluded")
    if get_scene_template(identity)["framing_policy"] == "full_figure":
        for key in _FRAME_SCALE_KEYS:
            shot = framing.get(key)
            if isinstance(shot, str) and re.sub(r"[-_\s]+", " ", shot.strip().casefold()) in _FULL_FIGURE_INCOMPATIBLE:
                raise WorkflowError(code, "模板需要完整人物和环境。请先显式改当前景别，不能只替换取景说明。",
                                    "framing." + key)
        feet = {"feet", "left_foot", "right_foot", "left-foot", "right-foot",
                "脚", "双脚", "左脚", "右脚", "足部"}
        feet |= {"head", "头", "头部", "legs", "left_leg", "right_leg", "双腿", "腿", "左腿", "右腿"}
        feet |= {f"{owner}.{part}" for owner in owners for part in ("feet", "left_foot", "right_foot", "head", "legs", "left_leg", "right_leg")}
        if any(item in feet for item in excluded):
            raise WorkflowError(code, "模板需要完整人物和可见落脚点，但头、腿或脚已被指定出画。", "framing.excluded")
    if identity == "remote-anchor-negative-space" and args["guide_origin"] == "hand":
        blocked_hands = {side for item in excluded for owner, side in _hands(item) if owner in owners or owner == "*"}
        if blocked_hands == {"left", "right"}:
            raise WorkflowError(code, "手部导线需要至少一只手入画；请调整裁切或选 guide_origin=ground。",
                                "framing.excluded")
    if identity == "split-waterline-continuity":
        side = args["limb"].split("_", 1)[0]
        # Only match explicit part identifiers; do not guess prose equivalence.
        blocked = {args["limb"], args["limb"].replace("_", "-"), _LIMBS[args["limb"]], "前臂", "双前臂", "forearms"}
        blocked |= {f"{owner}.{args['limb']}" for owner in owners}
        if any(item in blocked for item in excluded):
            raise WorkflowError(code, f"模板要求{_SIDE[side]}前臂穿过水线，但该部位已指定出画。", "framing.excluded")


def _overlap(a: list, b: list) -> bool:
    return all(min(a[i] + a[i+2], b[i] + b[i+2]) - max(a[i], b[i]) > 1e-8 for i in (0, 1))


def _layout_fit(value: dict, changed: dict) -> None:
    """Reject new conflicts with authored safe areas instead of deleting old anchors."""
    new_anchors = {item["id"] for item in changed["anchors"]}
    new_reserves = {item["id"] for item in changed.get("reserved", [])}
    for anchor in value["anchors"]:
        box, identity = anchor["box"], anchor["id"]
        needed = anchor.get("keep", True) or identity in value.get("attention", ())
        if not needed:
            continue
        if identity in new_anchors:
            safe = value.get("safe", {})
            if (box[0] < safe.get("left", 0) or box[1] < safe.get("top", 0)
                    or box[0] + box[2] > 1 - safe.get("right", 0) + 1e-8
                    or box[1] + box[3] > 1 - safe.get("bottom", 0) + 1e-8):
                raise WorkflowError("template_geometry_conflict", "模板入画框碰到已设置的安全留边；调整留边或换模板。",
                                    f"layout.anchors.{identity}")
        for reserve in value.get("reserved", []):
            if ((identity in new_anchors or reserve["id"] in new_reserves)
                    and _overlap(box, reserve["box"])):
                raise WorkflowError("template_geometry_conflict", "保留锚点碰到留白区；先复核锚点和空白位置。",
                                    f"layout.anchors.{identity}", details={"reserved": reserve["id"]})


def _merge(old: Any, new: Any, path: str, replace: set[str], used: set[str]) -> Any:
    if old == new:
        return old
    if isinstance(old, dict) and isinstance(new, dict):
        result = deepcopy(old)
        for key, value in new.items():
            result[key] = _merge(old[key], value, f"{path}.{key}", replace, used) if key in old else deepcopy(value)
        return result
    if path in {"framing.visible", "layout.relations"}:
        return old + [deepcopy(row) for row in new if row not in old]
    if path in {"layout.anchors", "layout.reserved", "layout.controls.geometry"}:
        result = deepcopy(old)
        by_id = {row["id"]: row for row in old}
        for row in new:
            identity = row["id"]
            if identity not in by_id:
                if path == "layout.anchors":
                    from .figure_scale import full_figure
                    conflicting = [existing for existing in result if full_figure(row) and full_figure(existing)
                                   and existing.get("subject") == row.get("subject")]
                    if conflicting:
                        if path not in replace:
                            raise WorkflowError("template_figure_conflict", "同一人物已有完整人物框；预览后使用 --replace layout.anchors 明确替换该人物框。", path)
                        used.add(path)
                        result = [existing for existing in result if existing not in conflicting]
                result.append(deepcopy(row))
            elif by_id[identity] != row:
                raise WorkflowError("template_conflict", "已有同名布局锚点且框位不同；请先复核原锚点或在新一轮另行编排。",
                                    f"{path}.{identity}")
        return result
    if path in replace:
        used.add(path)
        return deepcopy(new)
    message = ("已有内容不同；预览后如确需修改，请显式使用 --replace " + path + "。"
               if path in _REPLACE else "已有内容与模板冲突；请先在当前场景中逐项协调。")
    raise WorkflowError("template_conflict", message, path,
                        details={"before": deepcopy(old), "proposed": deepcopy(new)})


def plan_scene_template(scene: Any, identity: str, supplied: Any, replace: tuple | list = ()) -> dict:
    """Return the exact new SceneSpec used by both preview and apply, atomically."""
    template = get_scene_template(identity)
    args = _args(template["parameters"], supplied)
    if (type(replace) not in (tuple, list) or any(type(p) is not str or p not in _REPLACE for p in replace)
            or len(set(replace)) != len(replace)):
        raise WorkflowError("template_replace", "只可指定 template show 中的精确替换路径，且不能重复。", "replace")
    _check_scene(scene, "template_invalid_input")
    try:
        aspect = float(_ratio(scene["fields"].get("aspect_ratio", {}).get("value"), "fields.aspect_ratio"))
    except LayoutError as exc:
        raise WorkflowError("template_ratio", "请先指定当前画面的宽高比。", exc.path) from exc
    if not .5 <= aspect <= 2.5:
        raise WorkflowError("template_ratio", "当前构图模板适用于宽高比 1:2 至 5:2。", "fields.aspect_ratio")
    layout = scene["fields"].get("layout", {}).get("value") or {}
    anchors = layout.get("anchors", [])
    for other, prefix in _PREFIX.items():
        if other != identity and any(item["id"].startswith(prefix) for item in anchors):
            raise WorkflowError("template_existing_recipe", "布局已有另一模板。请回到未套用模板的原场景，或先逐项移除原模板构图。",
                                "layout.anchors", details={"existing_template": other})
    _check_framing(scene, identity, args)
    names = _bind(scene, template, args)
    if identity in _CHECK:
        _CHECK[identity](scene, args)
    payload = _BUILD[identity](args, names, aspect)
    result = deepcopy(scene)
    used: set[str] = set()
    changes = []
    fixed = scene.get("coherence", {}).get("fixed", {})
    for path in _WRITES:
        before = scene["fields"].get(path)
        new = payload[path]
        if (before and before.get("locked") or path in fixed) and (before is None or before["status"] == "unknown"):
            raise WorkflowError("template_locked", "字段已固定；模板不能填充或解锁该字段。", path)
        if before is None or before["status"] == "unknown":
            after = {"status": "specified", "value": new, "source": f"template:{identity}"}
        elif before["status"] == "not_applicable":
            raise WorkflowError("template_not_applicable", "字段已标为不适用；请先重新确认适用性。", path)
        else:
            previous = before["value"]
            merge_value = {"description": previous} if isinstance(previous, str) and path != "layout" else previous
            frozen = before.get("locked") or path in fixed
            try:
                merged = _merge(merge_value, new, path, set() if frozen else set(replace), used)
            except WorkflowError as exc:
                if not frozen:
                    raise
                raise WorkflowError("template_locked", "字段已锁定；请在新一轮按要求重设，不由模板解锁。", path) from exc
            if frozen:
                if merged == merge_value:
                    continue
                raise WorkflowError("template_locked", "字段已锁定；模板不能在其中添加内容。", path)
            after = {**deepcopy(before), "value": merged}
        if after != before:
            changes.append({"path": path, "before": deepcopy(before), "after": deepcopy(after)})
            result["fields"][path] = after
    if unused := sorted(set(replace) - used):
        raise WorkflowError("template_replace", "没有需替换的现有值；移除无效的 --replace 参数再试。", unused[0])
    _layout_fit(result["fields"]["layout"]["value"], payload["layout"])
    from .scene_context import reconcile_field_edits
    reconcile_field_edits(scene, result)
    _check_scene(result, "template_invalid_result")
    return {"template": identity, "parameters": args, "changes": changes, "checks": template["checks"],
            "actual_image": "not_inspected", "scene": result}


_CHECK: dict = {}


def register_scene_templates(recipes: dict, builders: dict | None = None,
                             validators: dict | None = None) -> None:
    """Register built-in recipe modules, never load arbitrary user/plugin code.

    A recipe uses the existing parameter schema; it may carry ``builder`` and
    ``check_scene`` callables or receive them in the parallel dictionaries.
    ``prefix`` owns its generated anchor IDs and prevents stacking recipes.
    Validators raise WorkflowError before any proposed scene is returned.
    All recipes stay single-actor and may only write composition/framing/layout.
    """
    pending = []
    for identity, source in recipes.items():
        row = dict(source)
        builder = row.pop("builder", (builders or {}).get(identity))
        validator = row.pop("check_scene", (validators or {}).get(identity))
        prefix = row.pop("prefix", None)
        if (not isinstance(identity, str) or not _ID.fullmatch(identity) or identity in _RECIPES
                or not callable(builder) or (validator is not None and not callable(validator))
                or not isinstance(prefix, str) or not prefix.startswith("tpl-") or not _ID.fullmatch(prefix)
                or any(prefix.startswith(old) or old.startswith(prefix) for old in _PREFIX.values())
                or any(prefix.startswith(old[2]) or old[2].startswith(prefix) for old in pending)
                or row.get("actor_count", 1) != 1 or row.get("actor_parameters", ["actor"]) != ["actor"]
                or row.get("framing_policy", "partial") not in {"partial", "full_figure"}):
            raise ValueError("Invalid or duplicate built-in scene recipe")
        row.setdefault("framing_policy", "partial")
        pending.append((identity, row, prefix, builder, validator))
    for identity, row, prefix, builder, validator in pending:
        _RECIPES[identity], _PREFIX[identity], _BUILD[identity] = row, prefix, builder
        if validator is not None:
            _CHECK[identity] = validator


def _container_check(scene: dict, p: dict) -> None:
    angle = scene["fields"].get("camera.angle", {}).get("value")
    if isinstance(angle, str):
        angle = {"viewpoint": angle}
    if isinstance(angle, dict):
        incompatible = {"outside", "external", "container exterior", "exterior", "容器外", "容器外部", "外部", "背面", "背后", "rear", "rear view", "back view"}
        for key in ("viewpoint", "position", "location", "机位位置", "视点", "horizontal"):
            value = angle.get(key)
            if isinstance(value, str) and re.sub(r"[-_\s]+", " ", value.strip().casefold()) in incompatible:
                raise WorkflowError("template_framing_conflict", "当前明确机位与容器内部向外看清人物面部冲突，请先调整机位。", "camera.angle." + key)
    framing = scene["fields"].get("framing", {}).get("value")
    if isinstance(framing, str):
        framing = {"shot": framing}
    if not isinstance(framing, dict):
        return
    actor = p["actor"]
    owners = {f"subjects.{actor}", "character"} if actor == "main" else {f"subjects.{actor}"}
    hidden = {"face", "head", "脸", "脸部", "面部", "头", "头部", "eyes", "眼睛", "双眼"}
    hidden |= {f"{owner}.{part}" for owner in owners for part in ("face", "head", "eyes")}
    if any(item in hidden for item in _frame_excluded(framing)):
        raise WorkflowError("template_framing_conflict", "容器内视角需要看清开口外的人脸，但脸或头已被指定出画。", "framing.excluded")
    full = {"full shot", "full body", "wide shot", "long shot", "extreme long shot", "全景", "全身", "远景", "极远景"}
    for key in _FRAME_SCALE_KEYS:
        shot = framing.get(key)
        if isinstance(shot, str) and re.sub(r"[-_\s]+", " ", shot.strip().casefold()) in full:
            raise WorkflowError("template_framing_conflict", "容器内窥视模板保留脸和局部上身，不能同时承诺已有全身远景。", "framing." + key)


def _support_check(scene: dict, p: dict) -> None:
    key = "corridor" if "corridor" in p else "stair"
    blocking = scene.get("production", {}).get("blocking", {})
    obj = blocking["objects"][p[key]]
    actor = blocking.get("actors", {}).get(p["actor"], {})
    if obj["kind"] != "support":
        raise WorkflowError("template_binding", "完整人物需要当前通道或阶梯作为承重面；物件 kind 应为 support。", f"params.{key}")
    if (actor.get("airborne") or actor.get("phase") == "airborne"
            or actor.get("support", {}).get("target", "object:" + p[key]) != "object:" + p[key]):
        raise WorkflowError("template_binding", "人物已声明的支撑与当前通道或阶梯不符；请先调整调度。", f"params.{key}")


def _container(p: dict, names: dict, aspect: float) -> dict:
    actor, container = p["actor"], names["container"]
    x, y, w, h = (1-p["opening_width"])/2, .12, p["opening_width"], p["opening_height"]
    fh = p["face_height"]
    fw = min(fh * .72 / aspect, w * .45)
    face_y = y + .055
    torso_y = face_y + fh * .92
    torso_w = min(fw * 2.1, w * .8)
    opening, face, torso = "tpl-container-opening", "tpl-container-face", "tpl-container-torso"
    rim, lid, left, right = ["tpl-container-" + name for name in ("rim", "lid", "left-wall", "right-wall")]
    anchors = [
        _anchor(opening, container + "的可见开口", [x, y, w, h], "朝向外部的开口边界", "background"),
        _anchor(face, "开口外清楚可读的同一人物面部", [.5-fw/2, face_y, fw, fh], "第一视觉焦点", "midground", actor),
        _anchor(torso, "开口外被近侧边缘部分遮住的上身", [.5-torso_w/2, torso_y, torso_w, y+h+.045-torso_y], "面部下方的同一人物局部", "midground", actor),
        _anchor(lid, container + "的内侧上边缘", [x, y-.045, w, .045], "上部内框", "foreground"),
        _anchor(left, container + "的左内壁", [x-.055, y, .055, h+.055], "近景左侧厚度", "foreground"),
        _anchor(right, container + "的右内壁", [x+w, y, .055, h+.055], "近景右侧厚度", "foreground"),
        _anchor(rim, container + "的近侧口沿", [x, y+h, w, .055], "遮住上身下缘的近景边界", "foreground"),
    ]
    bindings = {a["id"]: (f"subject:{actor}" if a.get("subject") else f"object:{p['container']}") for a in anchors}
    return _values(
        f"视点位于当前「{container}」内部，向开口外看。内壁、内侧上缘和近侧口沿构成有厚度的前景框，"
        "人物脸部在开口内完整可读；近侧口沿只遮住上身下缘，不切过眼睛、鼻口或下巴。人物仍在容器外，不是缩小后装进容器。",
        "单帧容器内视角，保留开口、内壁、近侧口沿及外部人物脸和局部上身；不要求人物全身入画。",
        anchors, [face, rim, opening], bindings,
        visible=["脸部"],
        relations=[_relation("occludes", rim, torso)] +
                  [_relation("no_overlap", edge, face) for edge in (lid, left, right, rim)] +
                  [_relation("in_front_of", edge, face) for edge in (lid, left, right, rim)],
    )


def _mirror_box(box: list, mirrored: bool) -> list:
    return [round(1-box[0]-box[2], 6), *box[1:]] if mirrored else box


def _corridor(p: dict, names: dict, aspect: float) -> dict:
    actor, corridor, h = p["actor"], names["corridor"], p["actor_height"]
    mirrored = p["actor_side"] == "right"
    width = h * .36 / aspect
    vx, vy = .73, p["vanishing_y"]
    person, route, vanishing = "tpl-corridor-person", "tpl-corridor-route", "tpl-corridor-vanishing"
    rows = [(person, "偏侧完整单人轮廓", [.25-width/2,.88-h,width,h], "第一视觉焦点", "foreground", actor),
            (route, corridor + "的未被人物挡住的连续通道", [.5,vy-.03,.44,.93-vy], "可见通道与两侧收束边", "midground", None),
            (vanishing, corridor + "的可见远端收束处", [vx-.025,vy-.025,.05,.05], "偏轴透视终点", "background", None)]
    anchors = [_anchor(i,l,_mirror_box(b,mirrored),r,layer,who) for i,l,b,r,layer,who in rows]
    geometry = []
    for suffix, sx in (("inner",.51),("outer",.94)):
        box = [min(sx,vx),vy,abs(vx-sx),.90-vy]
        diagonal = "up" if sx<vx else "down"
        if mirrored: diagonal = "down" if diagonal == "up" else "up"
        geometry.append({"id":"tpl-corridor-"+suffix,"kind":"finite_diagonal", "box":_mirror_box(box,mirrored), "diagonal":diagonal})
    return _values(
        f"「{corridor}」中采用偏轴的完整单人环境构图：人物在画面{_SIDE[p['actor_side']]}侧，"
        f"全身约占画高 {h:.0%}，脚底与当前通道地面接触；对侧通道两条透视边收束到可见远端。"
        "人物与远端收束处错开，身体不堵住连续的地面通路；不是人物与建筑中轴重合的对称摆拍。",
        "保留完整人物、脚下地面、通道近端和远端收束位置；地面动线连续可读。",
        anchors, [person, route, vanishing], {person:f"subject:{actor}",route:f"object:{p['corridor']}",vanishing:f"object:{p['corridor']}"},
        geometry=geometry,visible=["双脚"],
        relations=[_relation("no_overlap",person,route),_relation("no_overlap",person,vanishing),_relation("in_front_of",route,vanishing)],
    )


def _open_stair(p: dict, names: dict, aspect: float) -> dict:
    stair, actor, h = names["stair"], p["actor"], p["actor_height"]
    mirrored = p["actor_side"] == "right"
    width = h * .42 / aspect
    person, arc, landing = "tpl-open-stair-person", "tpl-open-stair-curve", "tpl-open-stair-landing"
    anchors = [
        _anchor(person,"近处较大完整人物",_mirror_box([.30-width/2,.92-h,width,h],mirrored),"可辨动作与神情的主体","foreground",actor),
        _anchor(arc,stair+"的开口半圈弧边",_mirror_box([.06,.14,.70,.78],mirrored),"开放曲线而非多层旋井","background"),
        _anchor(landing,stair+"的可见落脚阶面",_mirror_box([.08,.92,.60,.07],mirrored),"脚下承重面","midground"),
    ]
    return _values(
        f"在「{stair}」以开放半圈弧形台阶引出近处人物：人物位于画面{_SIDE[p['actor_side']]}侧，"
        f"全身约占画高 {h:.0%}，人物动作和神情有可读尺度。台阶转弯后向对侧的开敞背景释放空间，"
        "对侧上方以已有环境或色块作对角配重，不生成多层旋井，不用中央小人充当建筑比例尺；若内外扶手可见则错开，台阶边线避开眼睛，鞋尖完整，脚落在当前阶面。",
        "较近的完整人物与开放曲梯同框，保留落脚阶面和一侧开敞空间，不裁断脚部。",
        anchors,[person,arc,landing],{person:f"subject:{actor}",arc:f"object:{p['stair']}",landing:f"object:{p['stair']}"},
        geometry=[{"id":"tpl-open-stair-arc","kind":"spiral_curve","turns":.5,"rotation_deg":90,
                   "clockwise":not mirrored,"box":_mirror_box([.06,.14,.70,.78],mirrored)}],
        reserved=[_reserve("tpl-open-stair-clear","曲梯开口侧的低干扰空间",_mirror_box([.79,.14,.17,.64],mirrored))],
        visible=["双脚"],relations=[_relation("touch",person,landing),_relation("in_front_of",person,arc)],
    )


register_scene_templates({
    "inside-container-viewpoint": {
        "title":"从容器内部向外看", "prefix":"tpl-container-", "framing_policy":"partial",
        "required_parts":["face", "torso"],
        "parameters":{**_ACTOR_PARAM,"container":_binding("object_id","当前场景中有可见开口的容器"),
                      "opening_width":_number("开口宽度占画宽",.72,.58,.84),
                      "opening_height":_number("开口高度占画高",.62,.46,.68),
                      "face_height":_number("面部高度占画高",.20,.16,.26)},
        "checks":["视点确实处在容器内部，前景边缘有厚度，不是普通正面人像加边框。",
                  "人物仍在容器外；开口内眼鼻口下巴完整，口沿只遮住局部上身。",
                  "内壁、开口、人物使用一致空间关系，无遮挡贴脸或额外人物。"],
        "builder":_container,"check_scene":_container_check},
    "off-center-corridor": {
        "title":"偏侧全身与可见通道", "prefix":"tpl-corridor-", "framing_policy":"full_figure",
        "parameters":{**_ACTOR_PARAM,"corridor":_binding("object_id","当前场景中承重的廊道或通路"),
                      "actor_side":_choice("人物一侧","left",_SIDE),
                      "actor_height":_number("全身高度占画高",.58,.45,.66),
                      "vanishing_y":_number("透视收束点距画顶",.43,.35,.50)},
        "checks":["完整人物偏于一侧，远端收束点在对侧，不被身体挡住。",
                  "脚下地面与远端通路连续，近远透视边同向收束。",
                  "保留当前天气和材质，没有因样例擅加降雨、积水或倒影。"],
        "builder":_corridor,"check_scene":_support_check},
    "open-curve-stair-close": {
        "title":"环境人像：近人物与开放曲梯", "prefix":"tpl-open-stair-", "framing_policy":"full_figure",
        "parameters":{**_ACTOR_PARAM,"stair":_binding("object_id","当前场景中承重的开放曲梯"),
                      "actor_side":_choice("人物与曲梯所在一侧","right",_SIDE),
                      "actor_height":_number("全身高度占画高",.55,.45,.65)},
        "checks":["人物有足够大小呈现神情和动作，保留完整脚部与真实落脚点。",
                  "构图是开放半圈转弯，开口侧环境可读，不误成多层旋梯井。",
                  "内外栏线若可见则错开，避开眼睛；鞋尖完整，对侧上方保留已有环境形成对角配重，保持当前地点、光色和人物。"],
        "builder":_open_stair,"check_scene":_support_check},
})

# Relationship recipes are registered, never automatically applied to a scene.
from .red_relationship_templates import RECIPES as _RED_RECIPES, BUILD as _RED_BUILD, CHECK as _RED_CHECK
register_scene_templates(_RED_RECIPES, _RED_BUILD, _RED_CHECK)
