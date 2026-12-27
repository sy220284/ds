"""Opt-in single-image placement contracts, backed only by authored 2D boxes."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from math import hypot, isfinite
import re
from typing import Any

from .spatial import spatial_anchor_ids
from .global_scene_controls import story_cue_anchor_ids
from . import layout_geometry, layout_grouping

_BASE = "fields.layout.value.controls"
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_REF = re.compile(r"(?:reflection:)?(?:subject|object):([a-z0-9][a-z0-9_-]{0,47})\Z")
_ACTOR = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.[^.]+\Z")
_ACTIVE = ("specified", "inherited", "variable")
_EPS = 1e-9
_CAMERA = "camera:lens"
_SIDE = {"left": "左", "right": "右", "up": "上", "down": "下"}
_DIRECTIONS = {**_SIDE, "up_left": "左上", "up_right": "右上", "down_left": "左下", "down_right": "右下"}
_OFFSCREEN = {f"offscreen:{side}": side for side in _SIDE}


def global_layout_controls_schema() -> dict:
    return {
        "field": _BASE,
        "optional": True,
        "bindings": "anchor ID -> subject:<id>, object:<id>, reflection:subject:<id>, or reflection:object:<id>",
        "gaze": {
            "items": {"actor": "subject ID", "origin": "anchor bound to that subject's eye area",
                      "target": "typed entity/reflection, camera:lens, or offscreen:left|right|up|down",
                      "anchor?": "in-frame anchor with the exact target binding; forbidden for camera and off-screen",
                      "direction?": list(_DIRECTIONS)},
            "direction_space": "screen, not actor anatomical direction; no screen direction for camera:lens",
        },
        "outline_clearance": "array of {a,b,min_gap}; min_gap in normalized xy, >0 and <=1",
        "crop": {
            "keep?": "complete anchors protected in addition to existing keep/relations/attention",
            "allow_crop?": "if present, whitelist of optional anchors that may clip/drop; explicit exclusions still apply",
            "allow_shift?": "false forces a centered crop; defaults to baseline behavior when omitted",
            "max_scale?": "finite number >=1; limits normalized crop magnification 1/min(viewport.w,viewport.h)",
        },
        "geometry_guides": layout_geometry.schema(),
        "grouping": layout_grouping.schema(),
        "geometry": "authored boxes only; no pixel, 3D gaze or mirror-ray analysis",
    }


def _mapping(value: Any) -> dict:
    return value if type(value) is dict else {}


def _array(value: Any) -> list:
    return value if type(value) is list else []


def _text(value: Any) -> str:
    return value if type(value) is str else ""


def _id(value: Any) -> bool:
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _val(fields: dict, path: str) -> Any:
    entry = _mapping(fields.get(path))
    return entry.get("value") if entry.get("status") in _ACTIVE else None


def _issue(code: str, path: str, message: str) -> dict:
    return {"severity": "error", "code": f"LAYOUT_CONTROL_{code}", "path": path, "message": message}


def _structure(scene: Any) -> tuple[dict, dict, dict, dict, set[str], dict]:
    scene = _mapping(scene)
    fields = _mapping(scene.get("fields"))
    layout = _mapping(_val(fields, "layout"))
    anchors = {item["id"]: item for item in _array(layout.get("anchors"))
               if type(item) is dict and _id(item.get("id"))}
    blocking = _mapping(_mapping(scene.get("production")).get("blocking"))
    subjects = {found[1] for path in fields if isinstance(path, str) and (found := _ACTOR.fullmatch(path))}
    if any(isinstance(path, str) and path.startswith("character.") for path in fields):
        subjects.add("main")
    return fields, layout, anchors, blocking, subjects, _mapping(layout.get("controls"))


def _bindings(anchors: dict, controls: dict) -> dict[str, str]:
    direct = {name: f"subject:{item['subject']}" for name, item in anchors.items() if _id(item.get("subject"))}
    return {**direct, **{name: target for name, target in _mapping(controls.get("bindings")).items()
                         if name in anchors and _REF.fullmatch(_text(target))}}


def _known_target(target: str, subjects: set[str], objects: dict, bindings: dict) -> bool:
    if not _REF.fullmatch(target):
        return False
    kind, identity = target.removeprefix("reflection:").split(":")
    if kind == "subject":
        return identity in subjects
    # A typed, labelled box may declare an object when no production object table is needed.
    return identity in objects or any(value.removeprefix("reflection:") == f"object:{identity}"
                                      for value in bindings.values())


def _token_anchors(token: Any, anchors: dict, bindings: dict) -> set[str]:
    token = _text(token)
    if token.startswith("anchor:"):
        identity = token.removeprefix("anchor:")
        return {identity} if identity in anchors else set()
    if token in anchors:
        return {token}
    if _REF.fullmatch(token):
        return {identity for identity, bind in bindings.items() if bind == token}
    return set()


def _framing_anchors(fields: dict, anchors: dict, bindings: dict, *, anchor_only: bool = False) -> tuple[set[str], set[str]]:
    framing = _mapping(_val(fields, "framing"))
    # Legacy framing contains free labels and offscreen cast IDs. Only anchor:
    # is unambiguously a layout constraint without the controls extension.
    return tuple(set().union(*(_token_anchors(token, anchors, bindings)
                               for token in [*_array(framing.get(key)), *_array(_mapping(framing.get("controls")).get(key))]
                               if not anchor_only or _text(token).startswith("anchor:")))
                 for key in ("visible", "excluded"))


def _declared_entity_tokens(fields: dict, side: str) -> set[str]:
    framing = _mapping(_val(fields, "framing"))
    return {token for token in [*_array(framing.get(side)), *_array(_mapping(framing.get("controls")).get(side))] if _REF.fullmatch(_text(token))}


def _references(controls: dict, anchors: dict) -> set[str]:
    uses = [entry.get(key) for entry in _array(controls.get("gaze")) if type(entry) is dict for key in ("origin", "anchor")]
    uses += [entry.get(key) for entry in _array(controls.get("outline_clearance")) if type(entry) is dict for key in ("a", "b")]
    return {item for item in uses if _id(item) and item in anchors} | layout_grouping.references(controls, anchors)


def _numbers(value: Any) -> bool:
    if type(value) is int:
        return True
    return type(value) is float and isfinite(value)


def _edges(item: Any) -> tuple[float, float, float, float] | None:
    box = _mapping(item).get("box")
    if type(box) is not list or len(box) != 4 or not all(_numbers(n) and 0 <= n <= 1 for n in box):
        return None
    x, y, w, h = box
    return (x, y, x + w, y + h) if min(w, h) > _EPS and max(x + w, y + h) <= 1 + _EPS else None


def _gaze_geometry(origin: Any, target: Any, direction: str) -> str:
    a, b = _edges(origin), _edges(target)
    if a is None or b is None or direction not in _DIRECTIONS:
        return "not_assessed"
    movements = {"left": (a[0] - b[2], b[0] - a[2]), "right": (b[0] - a[2], a[0] - b[2]),
                 "up": (a[1] - b[3], b[1] - a[3]), "down": (b[1] - a[3], a[1] - b[3])}
    checks = [movements[side] for side in direction.split("_")]
    if any(reverse > _EPS for _, reverse in checks):
        return "conflicting_boxes"
    if all(forward > _EPS for forward, _ in checks):
        return "supported_by_boxes"
    return "indeterminate_boxes"


def _outline_gap(first: Any, second: Any) -> float | None:
    a, b = _edges(first), _edges(second)
    if a is None or b is None:
        return None
    return hypot(max(0.0, a[0] - b[2], b[0] - a[2]), max(0.0, a[1] - b[3], b[1] - a[3]))


def _existing_gaze(fields: dict, blocking: dict, actor: str, subjects: set[str], objects: dict) -> list[tuple[str, str]]:
    prefix = "character" if actor == "main" and not any(path.startswith("subjects.main.") for path in fields if type(path) is str) else f"subjects.{actor}"
    actor_path = f"{prefix}.gaze"
    local = _val(fields, actor_path)
    common = _mapping(_mapping(_val(fields, "interaction")).get("gaze_targets"))
    blocked = _mapping(_mapping(_mapping(blocking.get("actors")).get(actor)).get("gaze"))
    found = [(actor_path, _mapping(local).get("target") if type(local) is dict else local),
             (f"interaction.gaze_targets.{actor}", common.get(actor)),
             (f"production.blocking.actors.{actor}.gaze.target", blocked.get("target"))]
    result = []
    for path, raw in found:
        raw = _text(raw)
        if raw in ("镜头", _CAMERA):
            result.append((path, _CAMERA))
        elif raw in subjects:
            result.append((path, f"subject:{raw}"))
        elif raw in _OFFSCREEN or _REF.fullmatch(raw):
            result.append((path, raw))
        elif raw:
            known = [identity for identity, item in objects.items() if _mapping(item).get("label") == raw]
            if len(known) == 1:
                result.append((path, f"object:{known[0]}"))
    return result


def _key_errors(body: dict, allowed: set[str], path: str) -> list[dict]:
    return [_issue("UNKNOWN_KEY", f"{path}.{key}", "此单图布局控制项未定义。")
            for key in sorted(body.keys() - allowed, key=repr)]


def layout_gaze_actor_ids(fields: Any) -> set[str]:
    """Actors with typed routes can satisfy ordinary per-subject gaze coverage."""
    raw = _mapping(_val(_mapping(fields), "layout"))
    if "controls" not in raw:
        return set()
    _, _, _, _, subjects, controls = _structure({"fields": fields})
    result = set()
    for route in _array(controls.get("gaze")):
        if type(route) is not dict:
            continue
        actor, origin, target = (_text(route.get(key)) for key in ("actor", "origin", "target"))
        if actor in subjects and _id(origin) and (target == _CAMERA or target in _OFFSCREEN or _REF.fullmatch(target)):
            result.add(actor)
    return result


def _validate_gaze(controls: dict, anchors: dict, bindings: dict, fields: dict, blocking: dict,
                   subjects: set[str], objects: dict, excluded: set[str]) -> list[dict]:
    from .face_guards import _actor_facts

    routes = controls.get("gaze", [])
    base = f"{_BASE}.gaze"
    if type(routes) is not list or len(routes) > 32:
        return [_issue("INVALID_GAZE", base, "视线控制须为不超过 32 条的数组。")]
    issues, actors = [], set()
    for index, route in enumerate(routes):
        path = f"{base}.{index}"
        if type(route) is not dict:
            issues.append(_issue("INVALID_GAZE", path, "需写明主体、起点与注视目标。"))
            continue
        issues.extend(_key_errors(route, {"actor", "origin", "target", "anchor", "direction"}, path))
        actor, origin, target = (_text(route.get(key)) for key in ("actor", "origin", "target"))
        endpoint, direction = _text(route.get("anchor")), _text(route.get("direction"))
        actor_ok = actor in subjects
        if not actor_ok:
            issues.append(_issue("GAZE_ACTOR", f"{path}.actor", "视线主体须为已声明人物。"))
        elif actor in actors:
            issues.append(_issue("GAZE_DUPLICATE", f"{path}.actor", "同一主体的同一帧只需一条布局视线。"))
        else:
            actors.add(actor)
        from .figure_scale import is_eye_region_anchor, eye_region_visible
        origin_box = anchors.get(origin, {})
        if (not origin or bindings.get(origin) not in {f"subject:{actor}", f"reflection:subject:{actor}"}
                or not is_eye_region_anchor(origin_box)
                or not eye_region_visible({"fields": fields}, actor, origin_box)):
            issues.append(_issue("GAZE_ORIGIN", f"{path}.origin", "起点须引用绑定该人物的眼部布局锚点。"))
        target_ok = target == _CAMERA or target in _OFFSCREEN or _known_target(target, subjects, objects, bindings)
        if not target_ok:
            issues.append(_issue("GAZE_TARGET", f"{path}.target", "请引用已声明实体、倒影、拍摄镜头或指定画外方向。"))
        if "anchor" in route:
            if target == _CAMERA or target in _OFFSCREEN:
                issues.append(_issue("GAZE_ENDPOINT", f"{path}.anchor", "镜头和画外目标没有可绑定的画内终点。"))
            elif not endpoint or endpoint == origin or bindings.get(endpoint) != target:
                issues.append(_issue("GAZE_BINDING", f"{path}.anchor", "终框须绑定同一个注视目标，反射锚点与实体不得混用。"))
        if "direction" in route:
            if (direction not in _DIRECTIONS or target == _CAMERA
                    or (target in _OFFSCREEN and _OFFSCREEN[target] not in direction.split("_"))
                    or _gaze_geometry(anchors.get(origin), anchors.get(endpoint), direction) == "conflicting_boxes"):
                issues.append(_issue("GAZE_DIRECTION", f"{path}.direction", "画面方向与目标类型或已声明的框位冲突。"))
        if actor_ok and target_ok:
            prefix = "character" if actor == "main" and not any(
                p.startswith("subjects.main.") for p in fields if type(p) is str
            ) else f"subjects.{actor}"
            blocking_path = f"production.blocking.actors.{actor}.gaze"
            blocked_gaze = _mapping(_mapping(blocking.get("actors")).get(actor)).get("gaze")
            eye_facts = _actor_facts(fields, prefix, blocked_gaze, blocking_path)
            if eye_facts["closed_eyes"]:
                issues.append({**_issue("GAZE_EYELIDS_CONFLICT", f"{path}.target", "已声明双眼闭合，不应在同一帧注视外部目标。"),
                               "related_paths": sorted(eye_facts["closed_eyes"])})
            for source, existing in _existing_gaze(fields, blocking, actor, subjects, objects):
                if existing != target:
                    issues.append({**_issue("GAZE_TARGET_CONFLICT", f"{path}.target", "同一人物的布局视线和已有视线目标不一致。"),
                                   "related_path": source})
        if endpoint and endpoint in excluded:
            issues.append(_issue("VISIBILITY_CONFLICT", f"{path}.anchor", "视线终点指定要入画，但景别要求该锚点出画。"))
    return issues


def _clearance_issues(controls: dict, anchors: dict) -> list[dict]:
    base = f"{_BASE}.outline_clearance"
    entries = controls.get("outline_clearance", [])
    if type(entries) is not list or len(entries) > 64:
        return [_issue("INVALID_OUTLINE_LIST", base, "轮廓间隔须为不超过 64 条的数组。")]
    issues, seen = [], set()
    for index, item in enumerate(entries):
        path = f"{base}.{index}"
        if type(item) is not dict:
            issues.append(_issue("INVALID_OUTLINE", path, "轮廓间隔需要 a、b、min_gap。"))
            continue
        issues.extend(_key_errors(item, {"a", "b", "min_gap"}, path))
        a, b = (_text(item.get(key)) for key in ("a", "b"))
        if a not in anchors or b not in anchors or a == b:
            issues.append(_issue("UNKNOWN_ANCHOR", path, "须引用两个不同的现有布局锚点。"))
            continue
        key = tuple(sorted((a, b)))
        if key in seen:
            issues.append(_issue("DUPLICATE_OUTLINE", path, "这对锚点的轮廓间隔已声明。"))
            continue
        seen.add(key)
        minimum = item.get("min_gap")
        if not _numbers(minimum) or not 0 < minimum <= 1:
            issues.append(_issue("INVALID_OUTLINE_GAP", f"{path}.min_gap", "使用大于 0、不超过 1 的归一化距离。"))
            continue
        gap = _outline_gap(anchors[a], anchors[b])
        if gap is not None and gap + _EPS < minimum:
            issues.append(_issue("OUTLINE_CLEARANCE", path, "已声明的两个轮廓框相切、重叠或间隔不足。"))
    return issues


def _crop_issues(controls: dict, anchors: dict, required: set[str]) -> tuple[list[dict], set[str]]:
    base = f"{_BASE}.crop"
    if "crop" not in controls:
        return [], set()
    if type(controls["crop"]) is not dict:
        return [_issue("INVALID_CROP", base, "裁切许可须为对象。")], set()
    crop = controls["crop"]
    issues = _key_errors(crop, {"keep", "allow_crop", "allow_shift", "max_scale"}, base)
    if "allow_shift" in crop and type(crop["allow_shift"]) is not bool:
        issues.append(_issue("CROP_SHIFT", f"{base}.allow_shift", "须用布尔值说明是否允许移动裁切框。"))
    if "max_scale" in crop and (not _numbers(crop["max_scale"]) or not 1 <= crop["max_scale"] <= 1 / _EPS):
        issues.append(_issue("CROP_SCALE", f"{base}.max_scale", "裁切放大上限须为 1 至 10 亿的有限数值。"))
    declared: dict[str, set[str]] = {"keep": set(), "allow_crop": set()}
    for key in declared:
        raw = crop.get(key, [])
        path = f"{base}.{key}"
        if type(raw) is not list or len(raw) > 64:
            issues.append(_issue("INVALID_CROP_LIST", path, "须为不超过 64 个锚点 ID 的数组。"))
            continue
        for index, name in enumerate(raw):
            if not _id(name) or name not in anchors:
                issues.append(_issue("UNKNOWN_ANCHOR", f"{path}.{index}", "裁切清单须引用现有锚点 ID。"))
            elif name in declared[key]:
                issues.append(_issue("DUPLICATE_CROP_ANCHOR", f"{path}.{index}", "同一锚点不能重复列入裁切清单。"))
            else:
                declared[key].add(name)
    protected = required | declared["keep"]
    for name in sorted(declared["allow_crop"] & protected):
        label = _display_label(name, anchors) or name
        issues.append(_issue("CROP_KEEP_CONFLICT", f"{base}.allow_crop", f"「{label}」已被明确保留，不可授权裁切。"))
    return issues, declared["keep"]


def validate_global_layout(scene: Any) -> list[dict]:
    fields, layout, anchors, blocking, subjects, controls = _structure(scene)
    if not layout:
        return []
    if "controls" in layout and (type(layout["controls"]) is not dict or not controls):
        return [_issue("INVALID_OBJECT", _BASE, "单图布局控制须为非空对象。")]
    issues = _key_errors(controls, {"bindings", "gaze", "outline_clearance", "crop", "geometry", "grouping"}, _BASE)
    if "bindings" in controls and (type(controls["bindings"]) is not dict or len(controls["bindings"]) > 64):
        issues.append(_issue("INVALID_BINDINGS", f"{_BASE}.bindings", "使用不超过 64 个锚点到实体的绑定。"))
    objects, bound = _mapping(blocking.get("objects")), _bindings(anchors, controls)
    for name, raw in _mapping(controls.get("bindings")).items():
        target, path = _text(raw), f"{_BASE}.bindings.{name}"
        if name not in anchors:
            issues.append(_issue("UNKNOWN_ANCHOR", path, "绑定键须是现有锚点 ID。"))
        if not _known_target(target, subjects, objects, bound):
            issues.append(_issue("BINDING_TARGET", path, "绑定须为已声明主体或物件（含显式倒影），不接受镜头或画外目标。"))
        anchor_subject = _mapping(anchors.get(name)).get("subject")
        if _id(anchor_subject) and target.removeprefix("reflection:") != f"subject:{anchor_subject}":
            issues.append(_issue("BINDING_SUBJECT", path, "该锚点已绑定另一主体，不可用不同实体覆盖。"))
    raw_framing = _mapping(_val(fields, "framing"))
    for side in ("visible", "excluded"):
        for index, token in enumerate(_array(raw_framing.get(side))):
            if not _text(token).startswith("anchor:"):
                continue
            identity = token.removeprefix("anchor:")
            # In an output crop, an explicit exclusion can successfully become out of frame.
            if not _id(identity) or (side == "visible" and identity not in anchors):
                issues.append(_issue("UNKNOWN_ANCHOR", f"fields.framing.value.{side}.{index}",
                                     "anchor: 须使用有效锚点 ID，入画项须具备现有锚点。"))
    visible, excluded = _framing_anchors(fields, anchors, bound, anchor_only="controls" not in layout)
    base_keep = {name for name, item in anchors.items() if item.get("keep", True) is True}
    references = _references(controls, anchors) | (story_cue_anchor_ids(fields, objects=objects) & anchors.keys())
    crop_issues, crop_keep = _crop_issues(controls, anchors, base_keep | spatial_anchor_ids(layout) | references | visible)
    issues.extend(crop_issues)
    both = (visible | base_keep | spatial_anchor_ids(layout) | references | crop_keep) & excluded
    if both:
        labels = "、".join(_text(anchors[name].get("label")) or name for name in sorted(both))
        issues.append(_issue("VISIBILITY_CONFLICT", "fields.framing.value.excluded", f"「{labels}」同时被要求入画保留和出画。"))
    elif anchors and excluded == anchors.keys():
        issues.append(_issue("NO_VISIBLE_ANCHORS", "fields.layout.value.anchors",
                             "当前布局的所有标注都已设为出画；请添加一个画内锚点，或省略画内位置编排。"))
    for target in sorted(_declared_entity_tokens(fields, "visible") & _declared_entity_tokens(fields, "excluded")):
        if not _token_anchors(target, anchors, bound):
            issues.append(_issue("VISIBILITY_CONFLICT", "fields.framing.value.excluded", "同一明确实体同时列于入画与出画清单。"))
            break
    issues.extend(_validate_gaze(controls, anchors, bound, fields, blocking, subjects, objects, excluded))
    issues.extend(_clearance_issues(controls, anchors))
    issues.extend(layout_geometry.validate(controls, fields))
    issues.extend(layout_grouping.validate(controls, fields, anchors))
    return sorted(issues, key=lambda item: (item["path"], item["code"], item.get("related_path", "")))


def frame_fit_issues(scene: dict) -> list[dict]:
    """Check the *current* frame after shape validation, not a future crop."""
    fields, layout, anchors, blocking, _, controls = _structure(scene)
    objects = _mapping(blocking.get("objects"))
    if not anchors:
        return []
    protected, _ = _protected(fields, layout, anchors, controls, anchor_only="controls" not in layout, objects=objects)
    required = protected | spatial_anchor_ids(layout)
    safe = layout.get("safe", {})
    issues = []
    for i, (name, row) in enumerate(anchors.items()):
        if not row.get("keep", True) and name not in required:
            continue
        x, y, w, h = row["box"]
        path = f"fields.layout.value.anchors.{i}.box"
        for side, gap in (("left", x), ("top", y), ("right", 1-x-w), ("bottom", 1-y-h)):
            if gap + _EPS < safe.get(side, 0):
                issues.append(_issue("SAFE_MARGIN", path, f"{name} 的 {side} 留边 {gap:.2%} 小于 {safe[side]:.2%}。"))
        for zone in layout.get("reserved", []):
            a, b, width, height = zone["box"]
            dx = min(x+w, a+width) - max(x, a)
            dy = min(y+h, b+height) - max(y, b)
            if min(dx, dy) > _EPS:
                issues.append(_issue("RESERVED_CONFLICT", path,
                                    f"{name} 侵入留白 {zone['id']}，交叠占留白框 {dx*dy/(width*height):.2%}。"))
    return issues


def _display_label(name: Any, anchors: dict) -> str:
    return " ".join(_text(_mapping(anchors.get(_text(name))).get("label")).split())


def layout_object_labels(scene: Any) -> dict[str, str | None]:
    """Return exact object bindings and any unambiguous direct anchor label."""
    _, _, anchors, _, _, controls = _structure(scene)
    names: dict[str, set[str]] = {}
    for anchor_id, target in _bindings(anchors, controls).items():
        direct = target.removeprefix("reflection:")
        if not direct.startswith("object:"):
            continue
        labels = names.setdefault(direct.removeprefix("object:"), set())
        if target == direct and (label := _display_label(anchor_id, anchors)):
            labels.add(label)
    return {identity: next(iter(labels)) if len(labels) == 1 else None
            for identity, labels in names.items()}


def _target_label(target: str, anchors: dict, bindings: dict, blocking: dict, actor_names: dict) -> str:
    if target == _CAMERA:
        return "拍摄镜头"
    if target in _OFFSCREEN:
        side = _OFFSCREEN[target]
        return "画外" + _SIDE[side] + ("侧" if side in ("left", "right") else "方")
    for identity, value in bindings.items():
        if value == target and (label := _display_label(identity, anchors)):
            return label
    kind, sep, identity = target.removeprefix("reflection:").partition(":")
    if not sep:
        return ""
    if kind == "object":
        original = _text(_mapping(_mapping(blocking.get("objects")).get(identity)).get("label")) or "所绑定物件"
    else:
        original = actor_names.get(identity, f"主体 {identity}")
    return f"{original}的倒影" if target.startswith("reflection:") else original


def project_global_framing(scene: Any, *, names=None) -> Any:
    """Return original framing or a human-labelled copy of its explicit lists."""
    from .frame_visibility import project_part_labels

    fields, layout, anchors, blocking, _, controls = _structure(scene)
    value = _val(fields, "framing")
    if not anchors or type(value) is not dict:
        return project_part_labels(value, scene, names=names)
    bindings = _bindings(anchors, controls)
    from .person_labels import actor_display_names

    actor_names = actor_display_names(_mapping(scene)) if names is None else names
    remaining = deepcopy(value)
    for side in ("visible", "excluded"):
        if type(value.get(side)) is not list:
            continue
        display_labels: list = []
        for raw in value[side]:
            if "controls" not in layout and not _text(raw).startswith("anchor:"):
                display_labels.append(raw)
                continue
            candidates = _token_anchors(raw, anchors, bindings)
            if candidates:
                labels = [_display_label(identity, anchors) for identity in sorted(candidates)]
            elif _REF.fullmatch(_text(raw)):
                labels = [_target_label(raw, anchors, bindings, blocking, actor_names)]
            elif _text(raw).startswith("anchor:") and _id(raw.removeprefix("anchor:")):
                labels = [f"已标注出画的锚点「{raw.removeprefix('anchor:')}」"]
            else:
                labels = [raw]
            for label in labels:
                if label not in display_labels:
                    display_labels.append(label)
        remaining[side] = display_labels
    return project_part_labels(remaining, scene, names=names)


def _protected(fields: dict, layout: dict, anchors: dict, controls: dict, *, anchor_only: bool = False, objects: dict | None = None) -> tuple[set[str], set[str]]:
    visible, excluded = _framing_anchors(fields, anchors, _bindings(anchors, controls), anchor_only=anchor_only)
    crop = _mapping(controls.get("crop"))
    explicit_keep = {name for name in _array(crop.get("keep")) if _id(name) and name in anchors}
    if type(crop.get("allow_crop")) is list:
        explicit_keep |= anchors.keys() - {name for name in crop["allow_crop"] if _id(name)} - excluded
    story = story_cue_anchor_ids(fields, objects=objects) & anchors.keys()
    return _references(controls, anchors) | visible | explicit_keep | story, excluded


def layout_for_global_prompt(scene: Any) -> dict:
    """Copy legacy shape for formatting; make extension-protected anchors visible there."""
    fields, layout, anchors, blocking, _, controls = _structure(scene)
    objects = _mapping(blocking.get("objects"))
    opt_in, excluded = _protected(fields, layout, anchors, controls, anchor_only="controls" not in layout, objects=objects)
    edits = _array(_mapping(_mapping(scene).get("production")).get("reference_edits"))
    bindings = _bindings(anchors, controls)
    for row in edits:
        if type(row) is dict and row.get("policy") == "remove" and type(row.get("target")) is str:
            excluded |= _token_anchors(row["target"], anchors, bindings)
    if "controls" not in layout and not opt_in and not excluded:
        return layout
    visual = deepcopy(layout)
    visual.pop("controls", None)
    visual["anchors"] = [item for item in _array(visual.get("anchors"))
                         if _text(_mapping(item).get("id")) not in excluded]
    for key in ("attention", "relations"):
        if key in visual:
            visual[key] = [row for row in visual[key] if (row not in excluded if isinstance(row, str) else
                           not any(row.get(ref) in excluded for ref in ("a","b","anchor","target")))]
    for item in visual["anchors"]:
        if type(item) is dict and _text(item.get("id")) in opt_in:
            item["keep"] = True
    return visual


def format_global_layout_controls(scene: Any, *, compact: bool = False, subject_labels: dict[str, str] | None = None) -> str:
    fields, layout, anchors, blocking, _, controls = _structure(scene)
    if "controls" not in layout:
        return ""
    bindings, clauses = _bindings(anchors, controls), []
    from .person_labels import actor_display_names

    actor_names = actor_display_names(_mapping(scene)) if subject_labels is None else subject_labels
    for route in _array(controls.get("gaze")):
        if type(route) is not dict or not (origin := _display_label(route.get("origin"), anchors)):
            continue
        target = _text(route.get("target"))
        label = _display_label(route.get("anchor"), anchors) or _target_label(target, anchors, bindings, blocking, actor_names)
        if not label:
            continue
        direction = _DIRECTIONS.get(_text(route.get("direction")))
        suffix = f"（画面{direction}方）" if direction and target not in _OFFSCREEN else ""
        clauses.append(f"{origin}的视线指向{label}{suffix}")
    for item in _array(controls.get("outline_clearance")):
        if type(item) is not dict or not _numbers(item.get("min_gap")) or not 0 < item["min_gap"] <= 1:
            continue
        a, b = (_display_label(item.get(key), anchors) for key in ("a", "b"))
        if a and b:
            if compact:
                gap = "细窄但可见的" if item['min_gap'] < .05 else "清楚的" if item['min_gap'] < .2 else "明显宽阔的"
                clauses.append(f"{a}与{b}的轮廓之间保留{gap}空隙，不相切")
            else:
                gap = f"{item['min_gap']*100:.2f}".rstrip("0").rstrip(".")
                ratio = f"{gap}%" if gap and gap != "0" else "不足 0.01%"
                clauses.append(f"{a}与{b}的轮廓框至少间隔 {ratio} 的归一化距离，不相切")
    clauses.extend(layout_geometry.format_clauses(controls, fields, compact=compact))
    clauses.extend(layout_grouping.format_clauses(controls, fields, anchors))
    return "；".join(clauses) + ("。" if clauses else "")


def global_layout_report(scene: Any) -> dict:
    """Machine report about evidence in the authored frame only."""
    fields, layout, anchors, blocking, _, controls = _structure(scene)
    objects = _mapping(blocking.get("objects"))
    if "controls" not in layout and not story_cue_anchor_ids(fields, objects=objects):
        return {}
    protected, _ = _protected(fields, layout, anchors, controls, objects=objects)
    required = protected | spatial_anchor_ids(layout) | {name for name in anchors if anchors[name].get("keep", True) is True}
    routes = []
    for route in _array(controls.get("gaze")):
        if type(route) is not dict:
            continue
        origin, end, direction = (_text(route.get(key)) for key in ("origin", "anchor", "direction"))
        routes.append({**deepcopy(route), "geometry": _gaze_geometry(anchors.get(origin), anchors.get(end), direction)})
    return {"controls": deepcopy(controls), "gaze": routes, "required_anchor_ids": sorted(required),
            "actual_image": "not_inspected",
            **({"geometry_guides": layout_geometry.guides(controls, fields)} if "geometry" in controls else {}),
            **({"perceptual_groups": layout_grouping.report(controls, fields, anchors)} if "grouping" in controls else {})}


def reframe_global_layout(scene: dict, ratio: str, planner: Callable[[dict, str], dict]) -> dict:
    """Apply the baseline geometric planner under explicit single-image constraints."""
    from .layout import LayoutError, _ratio

    fields, layout, anchors, blocking, _, controls = _structure(scene)
    objects = _mapping(blocking.get("objects"))
    has_controls = "controls" in layout
    if not has_controls and not story_cue_anchor_ids(fields, objects=objects):
        return planner(scene, ratio)
    issues = validate_global_layout(scene)
    if issues:
        raise LayoutError("REFRAME_GLOBAL_LAYOUT_INVALID", "先修正单图布局控制。", _BASE, {"issues": issues})
    if "geometry" in controls:
        target = _ratio(ratio, "target_ratio")
        source = _ratio(_val(fields, "aspect_ratio"), "fields.aspect_ratio.value")
        if source != target:
            raise LayoutError("REFRAME_GEOMETRY_REDESIGN_REQUIRED", "改变画幅前请重新设计显式构图几何，避免裁切暗改几何意图。", f"{_BASE}.geometry")
    must_keep, excluded = _protected(fields, layout, anchors, controls, objects=objects)
    original_framing = fields.get("framing")
    working = deepcopy(scene)
    working_fields = working["fields"]
    working_fields["layout"]["value"].pop("controls", None)
    # Re-use the old solver's geometry, locks, orientations and exclusions.
    if must_keep or excluded:
        original_value = _val(fields, "framing")
        temporary = deepcopy(_mapping(original_value))
        if isinstance(original_value, str):
            temporary["description"] = original_value
        temporary["visible"] = sorted(must_keep)
        temporary["excluded"] = sorted(excluded)
        working_fields["framing"] = {**_mapping(original_framing), "status": "specified", "value": temporary}
    plan = planner(working, ratio)
    viewport = plan["viewport"]
    magnification = 1 / min(viewport["w"], viewport["h"])
    crop = _mapping(controls.get("crop"))
    if "max_scale" in crop and magnification > crop["max_scale"] + _EPS:
        raise LayoutError("REFRAME_LAYOUT_SCALE_EXCEEDED", "目标画幅所需裁切放大超过授权上限。", f"{_BASE}.crop.max_scale",
                          {"required_scale": magnification, "allowed_scale": crop["max_scale"]})
    if crop.get("allow_shift") is False and any(abs(viewport[k] - (1 - viewport[s]) / 2) > _EPS
                                                for k, s in (("x", "w"), ("y", "h"))):
        raise LayoutError("REFRAME_LAYOUT_SHIFT_FORBIDDEN", "此构图需要偏移裁切框才能保住指定内容，但只允许中心裁切。", f"{_BASE}.crop.allow_shift",
                          {"required_viewport": viewport})
    result = plan["scene"]
    result_fields = result["fields"]
    if "framing" in fields:
        result_fields["framing"] = deepcopy(original_framing)
    else:
        result_fields.pop("framing", None)
    restored = deepcopy(controls)
    dropped = set(plan["dropped_anchor_ids"])
    if "bindings" in restored:
        restored["bindings"] = {name: target for name, target in restored["bindings"].items() if name not in dropped}
    if type(restored.get("crop")) is dict and "allow_crop" in restored["crop"]:
        restored["crop"]["allow_crop"] = [name for name in restored["crop"]["allow_crop"] if name not in dropped]
    if has_controls:
        result_fields["layout"]["value"]["controls"] = restored
    issues = validate_global_layout(result)
    if issues:
        raise LayoutError("REFRAME_GLOBAL_LAYOUT_CONFLICT", "目标画幅破坏了已声明的单图布局约束。", _BASE, {"issues": issues})
    plan["layout_controls"] = {"magnification": magnification, "actual_image": "not_inspected"}
    return plan
