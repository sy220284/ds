"""Authored normalized layout and safe crop plans. No image pixels are read or changed."""

from __future__ import annotations

from collections.abc import Collection
from copy import deepcopy
from fractions import Fraction
import re
from typing import Any

from .spatial import format_spatial_relations, spatial_anchor_ids, validate_spatial_relations

__all__ = ["LayoutError", "format_layout", "reframe_plan", "reframe_scene", "validate_layout"]

_EPS = 1e-9
_BASE = "fields.layout.value"
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
_RATIO = re.compile(r"([1-9][0-9]{0,5}):([1-9][0-9]{0,5})")
_SIDES = ("left", "right", "top", "bottom")
_SIDE_NAMES = dict(zip(_SIDES, ("左", "右", "上", "下")))
_LAYERS = {"foreground": "前景", "midground": "中景", "background": "后景"}
_ACTIVE = ("specified", "inherited", "variable")
_HORIZONTAL = re.compile(r"横幅|横屏|横构图|宽屏|宽画幅")
_VERTICAL = re.compile(r"竖幅|竖屏|竖构图|纵向画幅|竖画幅")
_RATIO_IN_TEXT = re.compile(r"(?<![0-9])([1-9][0-9]{0,5})[:：∶]([1-9][0-9]{0,5})(?![0-9])")


class LayoutError(ValueError):
    """A machine-readable input or feasibility error for a layout operation."""

    def __init__(
        self, code: str, message: str, path: str | None = None, details: dict | None = None
    ) -> None:
        self.code = code
        self.path = path
        self.details = details or {}
        super().__init__(message)


def _issue(code: str, path: str, message: str, severity: str = "error") -> dict[str, str]:
    return {"severity": severity, "code": code, "path": path, "message": message}


def _unit_number(value: Any) -> bool:
    return type(value) in (int, float) and -_EPS <= value <= 1 + _EPS


def _valid_text(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _slug(value: Any) -> bool:
    return isinstance(value, str) and bool(_ID.fullmatch(value))


def _box_valid(box: Any) -> bool:
    if not isinstance(box, list) or len(box) != 4 or not all(_unit_number(v) for v in box):
        return False
    x, y, w, h = box
    return w > _EPS and h > _EPS and x + w <= 1 + _EPS and y + h <= 1 + _EPS


def _extra(value: dict, allowed: set[str], path: str) -> list[dict[str, str]]:
    return [
        _issue("LAYOUT_UNKNOWN_KEY", f"{path}.{key}", "此布局属性未定义。")
        for key in sorted(set(value) - allowed, key=repr)
    ]


def validate_layout(
    value: Any, subject_ids: Collection[str] | None = None
) -> list[dict[str, str]]:
    """Validate the geometry/labels; optional IDs verify subject bindings.

    This checks authored layout, not the pixels or the suitability of a new crop.
    """
    if not isinstance(value, dict):
        return [_issue("LAYOUT_INVALID_OBJECT", _BASE, "布局须为包含 anchors 的对象。")]
    issues = _extra(value, {"anchors", "safe", "reserved", "relations", "attention", "controls"}, _BASE)
    seen: set[str] = set()
    for kind, lower, upper in (("anchors", 1, 64), ("reserved", 0, 16)):
        if kind == "reserved" and kind not in value:
            continue
        items = value.get(kind)
        path = f"{_BASE}.{kind}"
        if not isinstance(items, list) or not lower <= len(items) <= upper:
            issues.append(_issue("LAYOUT_INVALID_LIST", path, f"需要 {lower} 至 {upper} 个布局对象。"))
            continue
        is_anchor = kind == "anchors"
        allowed = {"id", "label", "box"}
        if is_anchor:
            allowed |= {"role", "keep", "layer", "subject"}
        for pos, item in enumerate(items):
            loc = f"{path}.{pos}"
            if not isinstance(item, dict):
                issues.append(_issue("LAYOUT_INVALID_OBJECT", loc, "布局条目须为对象。"))
                continue
            issues.extend(_extra(item, allowed, loc))
            identity = item.get("id")
            if not _slug(identity):
                issues.append(_issue("LAYOUT_INVALID_ID", f"{loc}.id", "ID 需为 1 至 48 字符的小写英文、数字、短横线或下划线，以字母或数字开头。"))
            elif identity in seen:
                issues.append(_issue("LAYOUT_DUPLICATE_ID", f"{loc}.id", f"布局 ID {identity} 重复。"))
            else:
                seen.add(identity)
            for key in (("label", "role") if is_anchor else ("label",)):
                if not _valid_text(item.get(key)):
                    issues.append(_issue("LAYOUT_INVALID_TEXT", f"{loc}.{key}", "需要 1 至 160 字符的有效文本。"))
            if not _box_valid(item.get("box")):
                issues.append(_issue("LAYOUT_INVALID_BOX", f"{loc}.box", "框须为画面内的 [x, y, 宽, 高]，取值 0 至 1，宽高为正。"))
            if "keep" in item and type(item["keep"]) is not bool:
                issues.append(_issue("LAYOUT_INVALID_KEEP", f"{loc}.keep", "keep 须为布尔值。"))
            if "layer" in item and item["layer"] not in tuple(_LAYERS):
                issues.append(_issue("LAYOUT_INVALID_LAYER", f"{loc}.layer", "层次须为 foreground、midground 或 background。"))
            if "subject" in item:
                name = item["subject"]
                if not _slug(name):
                    issues.append(_issue("LAYOUT_INVALID_SUBJECT", f"{loc}.subject", "绑定主体须使用有效主体 ID。"))
                elif subject_ids is not None and name not in subject_ids:
                    issues.append(_issue("LAYOUT_UNKNOWN_SUBJECT", f"{loc}.subject", f"未声明主体 {name}。"))

    if "safe" in value:
        margins = value["safe"]
        loc = f"{_BASE}.safe"
        if not isinstance(margins, dict):
            issues.append(_issue("LAYOUT_INVALID_SAFE", loc, "安全留边须为对象。"))
        else:
            issues.extend(_extra(margins, set(_SIDES), loc))
            for side in _SIDES:
                if side in margins and not _unit_number(margins[side]):
                    issues.append(_issue("LAYOUT_INVALID_SAFE", f"{loc}.{side}", "安全留边须为 0 至 1 之间的数值。"))
            for first, second in (("left", "right"), ("top", "bottom")):
                one, two = margins.get(first, 0), margins.get(second, 0)
                if _unit_number(one) and _unit_number(two) and one + two >= 1 - _EPS:
                    issues.append(_issue("LAYOUT_INVALID_SAFE", loc, f"{_SIDE_NAMES[first]}、{_SIDE_NAMES[second]}留边合计须小于 1。"))
    if not issues:
        issues.extend(validate_spatial_relations(value, subject_ids))
    return issues


def _unit(v: float) -> float:
    return min(1.0, max(0.0, v))


def _percent(value: float) -> str:
    bounded = _unit(value)
    if 0 < bounded < 0.0005:
        return "不足 0.1%"
    return f"{100 * bounded:.1f}".rstrip("0").rstrip(".") + "%"


def _formatted_box(box: list[float]) -> str:
    return "、".join(f"{key} {_percent(value)}" for key, value in zip(("左", "上", "宽", "高"), box))


def _short(text: str) -> str:
    return " ".join(text.split())


def format_layout(value: Any) -> str:
    """Show boxes as percentages for use in prompts, not raw JSON or pixels."""
    issues = validate_layout(value)
    if issues:
        raise LayoutError("LAYOUT_INVALID", "无法描述无效布局。", _BASE, {"issues": issues})
    lines = []
    linked_ids = spatial_anchor_ids(value)
    for item in value["anchors"]:
        subject = f"主体 {item['subject']}；" if "subject" in item else ""
        layer = f"{_LAYERS[item['layer']]}；" if "layer" in item else ""
        if item.get("keep", True):
            keep = "保留完整"
        elif item["id"] in linked_ids:
            keep = "关系锚点，取景保留"
        else:
            keep = "可裁切"
        lines.append(
            f"{_short(item['label'])}（{subject}{layer}{_short(item['role'])}，"
            f"{_formatted_box(item['box'])}，{keep}）"
        )
    if value.get("safe"):
        safe = value["safe"]
        parts = "、".join(f"{_SIDE_NAMES[k]} {_percent(safe[k])}" for k in _SIDES if k in safe)
        lines.append(f"必须保留的元素遵守安全留边：{parts}")
    for item in value.get("reserved", []):
        lines.append(f"{_short(item['label'])}（{_formatted_box(item['box'])}；必保元素不得侵入）")
    if relation_text := format_spatial_relations(value):
        lines.append(relation_text)
    text = "；".join(line.rstrip("。") for line in lines)
    return f"以下框位为近似值，画面左上角为原点：{text}。"


def _ratio(value: Any, path: str) -> Fraction:
    match = _RATIO.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise LayoutError("REFRAME_INVALID_RATIO", "画幅须为两个正整数，例如 9:16。", path)
    return Fraction(int(match[1]), int(match[2]))


def _entry(fields: dict, path: str, missing_code: str, instruction: str) -> dict:
    entry = fields.get(path)
    if not isinstance(entry, dict) or entry.get("status") not in _ACTIVE:
        raise LayoutError(missing_code, instruction, f"fields.{path}")
    return entry


def _bounds(box: list[float], axis: int) -> tuple[float, float]:
    return _unit(box[axis]), _unit(box[axis] + box[axis + 2])


def _overlap(a: tuple[float, float], b: tuple[float, float], eps: float) -> bool:
    return min(a[1], b[1]) - max(a[0], b[0]) > eps


def _subtract(
    ranges: list[tuple[float, float]], left: float, right: float, eps: float
) -> list[tuple[float, float]]:
    updated = []
    for lo, hi in ranges:
        if right <= lo + eps or left >= hi - eps:
            updated.append((lo, hi))
            continue
        if left >= lo - eps:
            updated.append((lo, min(hi, max(lo, left))))
        if right <= hi + eps:
            updated.append((min(hi, max(lo, right)), hi))
    return updated


def _keep_an_optional_anchor(
    anchors: list[dict], axis: int, viewport_span: float, offset: float,
    intervals: list[tuple[float, float]],
) -> float:
    """Move an otherwise empty crop toward an explicitly authored optional mark."""
    bounds = [_bounds(item["box"], axis) for item in anchors]
    eps = _EPS * viewport_span
    if any(_overlap(rect, (offset, offset + viewport_span), eps) for rect in bounds):
        return offset
    whole, partial = [], []
    for a, b in bounds:
        for start, end in intervals:
            lo, hi = max(start, b - viewport_span), min(end, a)
            if lo <= hi:
                whole.append(min(max(offset, lo), hi))
            mid = min(end, max(start, a + (b - a - viewport_span) / 2.0))
            covered = min(b, mid + viewport_span) - max(a, mid)
            partial.append((covered, mid))
    if whole:
        return min(whole, key=lambda start: (abs(start - offset), start))
    return min(partial, default=(0.0, offset),
               key=lambda item: (-item[0], abs(item[1] - offset), item[1]))[1]


def _framing_anchor_ids(fields: dict, layout: dict) -> tuple[set[str], set[str]]:
    entry = fields.get("framing")
    if not isinstance(entry, dict) or entry.get("status") not in _ACTIVE:
        return set(), set()
    value = entry.get("value")
    if not isinstance(value, dict):
        return set(), set()
    # Typed framing tokens are part of the scene contract even when the
    # author has not opted into additional layout.controls. Resolve them with
    # the same anchor/entity rules used by the structured layout handoff.
    from .global_layout_controls import _bindings, _token_anchors

    anchors = {item["id"]: item for item in layout["anchors"]}
    bindings = _bindings(anchors, layout.get("controls", {}))

    def names(key: str) -> set[str]:
        items = value.get(key)
        if not isinstance(items, list):
            return set()
        return set().union(*(_token_anchors(item, anchors, bindings) for item in items))

    return names("visible"), names("excluded")


def _margin_advice(
    items: list[dict], axis: int, frame_span: float, head: float, tail: float
) -> dict[str, Any]:
    leading, trailing = (("left", "right"), ("top", "bottom"))[axis]
    bounds = [(item["id"], *_bounds(item["box"], axis)) for item in items]
    first = min(pos for _, pos, _ in bounds)
    last = max(pos for _, _, pos in bounds)
    span = last - first
    space = 1.0 - head - tail
    available = frame_span * space
    needed = span / space
    max_span = min(1.0, first / head if head else 1.0, (1.0 - last) / tail if tail else 1.0)
    head_ids = [name for name, start, _ in bounds if start <= first + _EPS]
    tail_ids = [name for name, _, end in bounds if end >= last - _EPS]
    alternatives = []
    if needed <= max_span + _EPS:
        alternatives.append("adjust_target_ratio")
    if (head or tail) and span <= frame_span + _EPS:
        alternatives.append("reduce_safe_margins")
    elif (head or tail) and not alternatives and frame_span < 1.0:
        alternatives.append("adjust_target_ratio_and_margins")
    advice = {
        "action": "reblock",
        "axis": "xy"[axis],
        "anchor_ids": list(dict.fromkeys(head_ids + tail_ids)),
        "required_span": span,
        "available_span": available,
        "alternatives": alternatives,
    }
    if span > available + _EPS * frame_span:
        return {**advice, "reason": "required_span", "minimum_viewport_span": needed}
    sides, limiting = [], []
    if first < frame_span * head - _EPS * frame_span:
        sides.append(leading)
        limiting.extend(head_ids)
    if last > 1.0 - frame_span * tail + _EPS * frame_span:
        sides.append(trailing)
        limiting.extend(tail_ids)
    return {**advice, "reason": "edge_margin", "sides": sides,
            "anchor_ids": list(dict.fromkeys(limiting)) or advice["anchor_ids"]}


def _locked(fields: dict, path: str) -> bool:
    if fields[path].get("locked") is True:
        return True
    continuity = fields.get("continuity")
    value = continuity.get("value") if isinstance(continuity, dict) else None
    declared = value.get("locked_fields") if isinstance(value, dict) else None
    return isinstance(declared, list) and any(
        isinstance(key, str) and (key == path or key.startswith(path + ".")) for key in declared
    )


def _changed(entry: dict, value: Any) -> None:
    entry["value"] = value
    if entry["status"] == "inherited":
        entry["status"] = "specified"
    entry.pop("source", None)


def _orientation_warnings(fields: dict, ratio: Fraction) -> list[dict[str, str]]:
    warnings = []
    for path in ("framing", "composition"):
        entry = fields.get(path)
        if not isinstance(entry, dict) or entry.get("status") not in _ACTIVE:
            continue
        text = entry.get("value")
        if isinstance(text, dict):
            text = "，".join(v for v in text.values() if isinstance(v, str))
        if not isinstance(text, str):
            continue
        conflict = (ratio < 1 and _HORIZONTAL.search(text)) or (ratio > 1 and _VERTICAL.search(text))
        explicit_other = any(
            Fraction(int(match[1]), int(match[2])) != ratio for match in _RATIO_IN_TEXT.finditer(text)
        )
        if conflict or explicit_other:
            message = "原有构图文字可能仍描述其他画幅；核对并按需改写。"
            if _locked(fields, path):
                message += " 该字段已锁定，未自动改动。"
            warnings.append(_issue("REFRAME_ORIENTATION_TEXT", f"fields.{path}", message, "warning"))
    return warnings


def _reframe_geometry_plan(scene: dict, ratio: str) -> dict[str, Any]:
    """Return a normalized largest crop plan, preserving must-keep authored boxes.

    The viewport is in the source frame; box coordinates in result.scene are
    relative to the output. Margins and reserved boxes already refer to output.
    """
    target = _ratio(ratio, "target_ratio")
    if not isinstance(scene, dict) or not isinstance(scene.get("fields"), dict):
        raise LayoutError("REFRAME_INVALID_SCENE", "需要包含 fields 的场景规格。", "fields")
    fields = scene["fields"]
    aspect = _entry(fields, "aspect_ratio", "REFRAME_RATIO_REQUIRED", "需先指定原画面的画幅。")
    source = _ratio(aspect.get("value"), "fields.aspect_ratio.value")
    source_layout = _entry(fields, "layout", "REFRAME_LAYOUT_REQUIRED", "需先标注关键构图框，再计算裁切。")
    value = source_layout.get("value")
    subject_ids = {
        key.split(".")[1] for key in fields
        if isinstance(key, str) and key.startswith("subjects.") and len(key.split(".")) == 3
    }
    if any(isinstance(key, str) and key.startswith("character.") for key in fields):
        subject_ids.add("main")
    issues = validate_layout(value, subject_ids)
    if issues:
        raise LayoutError("REFRAME_INVALID_LAYOUT", "布局待修正，未改变画面规格。", _BASE, {"issues": issues})
    changing = source != target
    if changing:
        for path in ("aspect_ratio", "layout"):
            if _locked(fields, path):
                raise LayoutError("REFRAME_LOCKED_FIELD", "此字段已锁定；先显式调整锁定再重新取景。", f"fields.{path}")

    crop = min(1.0, float(target / source)), min(1.0, float(source / target))
    if min(crop) <= _EPS:
        raise LayoutError("REFRAME_EXTREME_RATIO", "目标比例过窄，无法稳定计算有效裁切框。", "target_ratio")
    moving = 0 if crop[0] < 1.0 else 1
    fixed = 1 - moving
    eps = _EPS * crop[moving]
    visible_ids, excluded_ids = _framing_anchor_ids(fields, value)
    required_ids = spatial_anchor_ids(value) | visible_ids
    keep = [item for item in value["anchors"] if item.get("keep", True) or item["id"] in required_ids]
    conflicting_ids = [item["id"] for item in keep if item["id"] in excluded_ids]
    if conflicting_ids:
        raise LayoutError(
            "REFRAME_VISIBILITY_CONFLICT",
            "同一批锚点既要求留在画内，又在出画清单中；先明确取景要求。",
            "fields.framing",
            {"recommendation": {"action": "clarify_visibility", "reason": "visibility_conflict",
                                "anchor_ids": conflicting_ids}},
        )
    reserves = value.get("reserved", [])
    margins = value.get("safe", {})
    details = {"required_anchor_ids": [a["id"] for a in keep], "reserved_ids": []}

    def no_fit(reason: str, recommendation: dict) -> LayoutError:
        return LayoutError(
            "REFRAME_NO_SAFE_CROP",
            f"{reason}；没有修改原场景，请按阻塞原因调整锚点、留空或画幅。",
            _BASE,
            {**details, "recommendation": recommendation},
        )

    origin = [0.0, 0.0]
    intervals: list[tuple[float, float]] = []
    for axis in (0, 1):
        dimension = crop[axis]
        limit = 1.0 - dimension
        head, tail = (("left", "right"), ("top", "bottom"))[axis]
        lo = 0.0
        hi = limit
        leading = _unit(margins.get(head, 0))
        trailing = _unit(margins.get(tail, 0))
        for item in keep:
            a, b = _bounds(item["box"], axis)
            lo = max(lo, b - dimension * (1.0 - trailing))
            hi = min(hi, a - dimension * leading)
        if lo > hi + _EPS * dimension:
            recommendation = _margin_advice(keep, axis, dimension, leading, trailing)
            message = ("必保元素的跨度超过目标画幅内可用空间"
                       if recommendation["reason"] == "required_span"
                       else "必保元素靠近原框边缘，无法满足目标安全留边")
            raise no_fit(message, recommendation)
        if axis == moving:
            lo, hi = min(limit, lo), max(0, hi)
            if lo > hi:
                lo = hi = (lo + hi) / 2.0
            intervals = [(lo, hi)]

    reserved_anchor_ids = []
    for reserved in reserves:
        for item in keep:
            fixed_bounds = tuple(v * crop[fixed] for v in _bounds(reserved["box"], fixed))
            if not _overlap(_bounds(item["box"], fixed), fixed_bounds, _EPS * crop[fixed]):
                continue
            a, b = _bounds(item["box"], moving)
            r0, r1 = _bounds(reserved["box"], moving)
            constrained = _subtract(intervals, a - crop[moving] * r1, b - crop[moving] * r0, eps)
            if constrained != intervals:
                if reserved["id"] not in details["reserved_ids"]:
                    details["reserved_ids"].append(reserved["id"])
                if item["id"] not in reserved_anchor_ids:
                    reserved_anchor_ids.append(item["id"])
            intervals = constrained
            if not intervals:
                raise no_fit("必保元素无法避开指定留空区", {
                    "action": "reblock", "reason": "reserved_conflict",
                    "anchor_ids": reserved_anchor_ids, "reserved_ids": details["reserved_ids"],
                    "alternatives": ["move_reserved_zone", "adjust_target_ratio"],
                })

    excluded_in_fit = []
    for item in value["anchors"]:
        if item["id"] not in excluded_ids:
            continue
        a, b = _bounds(item["box"], moving)
        constrained = _subtract(intervals, a - crop[moving], b, eps)
        if constrained != intervals:
            excluded_in_fit.append(item["id"])
        intervals = constrained
        if not intervals:
            raise no_fit("无法让指定出画锚点消失而不破坏保留范围", {
                "action": "reblock", "reason": "excluded_anchor_visible",
                "anchor_ids": excluded_in_fit, "alternatives": ["adjust_target_ratio"],
            })

    center = (1.0 - crop[moving]) / 2.0
    origin[moving] = min(
        (min(max(center, lo), hi) for lo, hi in intervals), key=lambda p: (abs(p - center), p)
    )
    if changing and not keep:
        optional = [item for item in value["anchors"] if item["id"] not in excluded_ids]
        origin[moving] = _keep_an_optional_anchor(
            optional, moving, crop[moving], origin[moving], intervals
        )
    dropped, clipped, anchors = [], [], []
    warnings = _orientation_warnings(fields, target) if changing else []
    result = deepcopy(scene)
    if changing:
        for item in value["anchors"]:
            bbox: list[float] = []
            edge_used = False
            for axis in (0, 1):
                a, b = _bounds(item["box"], axis)
                first = (a - origin[axis]) / crop[axis]
                last = (b - origin[axis]) / crop[axis]
                edge_used |= first < -_EPS or last > 1 + _EPS
                bbox.extend((_unit(first), _unit(last)))
            x0, x1, y0, y1 = bbox
            visible = x1 - x0 > _EPS and y1 - y0 > _EPS
            if visible and item["id"] in excluded_ids:
                raise no_fit("裁切仍包含指定出画锚点", {
                    "action": "reblock", "reason": "excluded_anchor_visible",
                    "anchor_ids": [item["id"]], "alternatives": ["adjust_target_ratio"],
                })
            if not visible:
                if item.get("keep", True) or item["id"] in required_ids:
                    raise no_fit("裁切无法完整保留必保元素", {
                        "action": "reblock", "reason": "anchor_clip",
                        "anchor_ids": [item["id"]], "alternatives": ["adjust_target_ratio"],
                    })
                dropped.append(item["id"])
                continue
            if edge_used:
                clipped.append(item["id"])
            box = [x0, y0, x1 - x0, y1 - y0]
            anchors.append({**deepcopy(item), "box": box})
            if not item.get("keep", True):
                for reserved in reserves:
                    if all(_overlap(_bounds(box, axis), _bounds(reserved["box"], axis), _EPS)
                           for axis in (0, 1)):
                        warnings.append(_issue(
                            "REFRAME_OPTIONAL_RESERVED", _BASE,
                            f"可选元素 {item['id']} 的位置靠进留空区 {reserved['id']}；需在成图中另行核实。",
                            "warning",
                        ))
        if not anchors:
            raise no_fit("目标裁切框未留下任何可见锚点", {
                "action": "reblock", "reason": "no_visible_anchors",
                "anchor_ids": [item["id"] for item in value["anchors"]],
                "alternatives": ["adjust_target_ratio"],
            })
        new_layout = deepcopy(value)
        new_layout["anchors"] = anchors
        relation_issues = validate_spatial_relations(new_layout, subject_ids)
        if relation_issues:
            raise LayoutError("REFRAME_RELATION_CONFLICT",
                              "新画幅会破坏已声明的主体关系；请重新摆位或调整关系阈值。",
                              _BASE, {"issues": relation_issues, "recommendation": {
                                  "action": "reblock", "reason": "relation_conflict",
                                  "alternatives": ["adjust_relation_tolerance", "adjust_target_ratio"],
                              }})
        _changed(result["fields"]["layout"], new_layout)
        _changed(result["fields"]["aspect_ratio"], ratio)

    return {
        "kind": "crop" if changing else "identity",
        "scene": result,
        "viewport": dict(zip(("x", "y", "w", "h"), (*origin, *crop))),
        "source_ratio": aspect["value"],
        "target_ratio": ratio,
        "dropped_anchor_ids": dropped,
        "clipped_anchor_ids": clipped,
        "warnings": warnings,
    }


def reframe_plan(scene: dict, ratio: str) -> dict[str, Any]:
    """Plan the crop, honoring opt-in authored visibility and crop controls."""
    from .global_layout_controls import reframe_global_layout

    plan = reframe_global_layout(scene, ratio, _reframe_geometry_plan)
    original = scene.get("fields",{}).get("layout",{})
    source = original.get("source","")
    from .shot_language import requires_carrier
    composition = scene.get("fields",{}).get("composition",{}).get("value")
    if (plan["kind"] == "crop" and isinstance(source,str) and source.startswith("shot:") and
            (requires_carrier(composition) or any(a.get("id")=="landmark" for a in original.get("value",{}).get("anchors",[])))):
        # These are still the same prospective visual regions, explicitly
        # reframed rather than measured. Retain the specialized review path.
        plan["scene"]["fields"]["layout"]["source"] = source if ":reframed" in source else source.removesuffix(":auto") + ":reframed" + (":auto" if source.endswith(":auto") else "")
        from .atlas_scene_plan import validate_atlas_scene_plan
        if issues := validate_atlas_scene_plan(plan["scene"]):
            raise LayoutError("REFRAME_ATLAS_REDESIGN_REQUIRED", "目标画幅无法保留原构图的实际结构或地标，请重新规划取景。", _BASE, {"issues":issues})
    from .default_lifecycle import reconcile_default_lifecycle
    removed = reconcile_default_lifecycle(scene, plan["scene"], explicit_paths=("aspect_ratio", "layout"))
    if removed:
        plan["default_reconciled"] = removed
    return plan


def reframe_scene(scene: dict, ratio: str) -> dict:
    """Return an independent reframed specification, without crop-plan metadata."""
    return reframe_plan(scene, ratio)["scene"]
