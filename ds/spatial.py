"""Opt-in relations between authored layout boxes, not inferred image geometry."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection
from math import hypot
from typing import Any

__all__ = ["format_spatial_relations", "spatial_anchor_ids", "validate_spatial_relations"]

_BASE = "fields.layout.value"
_EPS = 1e-9
_RELATIONS = {"in_front_of", "occludes", "left_of", "no_overlap", "touch"}
_SYMMETRIC = {"no_overlap", "touch"}
_DEPTH = {"foreground": 0, "midground": 1, "background": 2}


def _issue(code: str, path: str, message: str) -> dict[str, str]:
    return {"severity": "error", "code": code, "path": path, "message": message}


def _anchors(layout: dict) -> dict[str, dict]:
    raw = layout.get("anchors")
    return {
        item["id"]: item for item in raw
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    } if isinstance(raw, list) else {}


def _members(value: Any, anchors: dict) -> bool:
    return isinstance(value, str) and value in anchors


def _items(layout: Any, key: str) -> list:
    value = layout.get(key) if isinstance(layout, dict) else None
    return value if isinstance(value, list) else []


def _kind(relation: dict) -> str | None:
    kind = relation.get("kind")
    return kind if isinstance(kind, str) and kind in _RELATIONS else None


def spatial_anchor_ids(layout: Any) -> frozenset[str]:
    """Return referenced anchors to retain when transforming a validated layout."""
    if not isinstance(layout, dict):
        return frozenset()
    anchors = _anchors(layout)
    linked = {name for name in _items(layout, "attention") if _members(name, anchors)}
    for rule in _items(layout, "relations"):
        if isinstance(rule, dict) and _kind(rule):
            a, b = rule.get("a"), rule.get("b")
            if _members(a, anchors) and _members(b, anchors) and a != b:
                linked.update((a, b))
    return frozenset(linked)


def _edges(item: dict) -> tuple[float, float, float, float] | None:
    box = item.get("box")
    if not isinstance(box, list) or len(box) != 4 or not all(
        type(v) in (int, float) and -_EPS <= v <= 1 + _EPS for v in box
    ):
        return None
    x, y, w, h = box
    if w <= _EPS or h <= _EPS or x + w > 1 + _EPS or y + h > 1 + _EPS:
        return None  # The layout validator reports the malformed geometry.
    return x, y, x + w, y + h


def _geometry(
    kind: str, first: dict, second: dict, tolerance: float, path: str
) -> dict[str, str] | None:
    if kind in ("in_front_of", "occludes"):
        layers = first.get("layer"), second.get("layer")
        if any(not isinstance(layer, str) or layer not in _DEPTH for layer in layers):
            return _issue("SPATIAL_DEPTH_REQUIRED", path, "前后或遮挡关系需要两端分别声明前景、中景或后景。")
        if _DEPTH[layers[0]] >= _DEPTH[layers[1]]:
            return _issue("SPATIAL_RELATION_UNSATISFIED", path, "关系中的 a 须在比 b 更靠前的已声明空间层。")
        if kind == "in_front_of":
            return None

    a, b = _edges(first), _edges(second)
    if a is None or b is None:
        return None
    lapx = min(a[2], b[2]) - max(a[0], b[0])
    lapy = min(a[3], b[3]) - max(a[1], b[1])
    eps_tol = tolerance + _EPS
    if kind == "left_of" and a[2] > b[0] + eps_tol:
        problem = "a 的右边缘应位于 b 的左边缘之前。"
    elif kind == "no_overlap" and lapx > eps_tol and lapy > eps_tol:
        problem = "两锚点框重叠超出容差。"
    elif kind == "touch" and (
        hypot(max(0., -lapx), max(0., -lapy)) > eps_tol or min(lapx, lapy) > eps_tol
    ):
        problem = "两锚点框应边缘相接，不能明显隔开或深度叠压。"
    elif kind == "occludes" and min(lapx, lapy) <= eps_tol:
        problem = "遮挡设计需要前后锚点框有重合区域。"
    else:
        if kind == "occludes" and second.get("keep", True) and (
            a[0] <= b[0] + _EPS and a[1] <= b[1] + _EPS
            and a[2] >= b[2] - _EPS and a[3] >= b[3] - _EPS
        ):
            return _issue("SPATIAL_REQUIRED_BOX_COVERED", path, "a 的框覆盖了整个必保锚点 b，请调整遮挡或给 b 留可见位置。")
        return None
    return _issue("SPATIAL_RELATION_UNSATISFIED", path, problem)


def _union_covers(target: dict, occluders: list[dict]) -> bool:
    """Check union coverage in the authored rectangle model, never pixel masks."""
    b = _edges(target)
    if b is None:
        return False
    clipped = []
    for row in occluders:
        a = _edges(row)
        if a is None:
            continue
        x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
        if x1 > x0 and y1 > y0:
            clipped.append((x0, y0, x1, y1))
    # Every vertical strip has an unchanged covering set. Merge intervals
    # before checking it, so overlap between occluders is never counted twice.
    edges = sorted({b[0], b[2], *(x for row in clipped for x in (row[0], row[2]))})
    for left, right in zip(edges, edges[1:]):
        if right - left <= _EPS:
            continue
        intervals = sorted((y0, y1) for x0, y0, x1, y1 in clipped if x0 <= left and right <= x1)
        covered = b[1]
        for start, end in intervals:
            if start > covered + _EPS:
                break
            covered = max(covered, end)
        if covered < b[3] - _EPS:
            return False
    return True


def _reachable(edges: dict[str, set[str]], start: str, target: str) -> bool:
    """Reachability in one declared direction axis; bounded by relation count."""
    pending = [start]
    visited = set()
    while pending:
        node = pending.pop()
        if node == target:
            return True
        if node not in visited:
            visited.add(node)
            pending.extend(edges.get(node, ()))
    return False


def validate_spatial_relations(
    layout: Any, subject_ids: Collection[str] | None = None
) -> list[dict[str, str]]:
    """Check authored declarations; subject binding itself belongs to layout validation."""
    if not isinstance(layout, dict):
        return []
    anchors = _anchors(layout)
    issues = []
    attention = layout.get("attention", [])
    attention_path = f"{_BASE}.attention"
    if not isinstance(attention, list) or len(attention) > 32:
        issues.append(_issue("SPATIAL_INVALID_ATTENTION", attention_path, "注意力顺序须为不超过 32 个锚点 ID 的数组。"))
    else:
        named = set()
        for index, identity in enumerate(attention):
            path = f"{attention_path}.{index}"
            if not _members(identity, anchors):
                issues.append(_issue("SPATIAL_UNKNOWN_ANCHOR", path, "注意力顺序须引用现有锚点 ID。"))
            elif identity in named:
                issues.append(_issue("SPATIAL_DUPLICATE_ATTENTION", path, "同一锚点在注意力顺序中不能重复。"))
            else:
                named.add(identity)

    rules = layout.get("relations", [])
    rule_path = f"{_BASE}.relations"
    if not isinstance(rules, list) or len(rules) > 64:
        return issues + [_issue("SPATIAL_INVALID_RELATIONS", rule_path, "空间关系须为不超过 64 项的数组。")]
    seen: set[tuple[str, str, str]] = set()
    # Direction order and depth order are different axes. A reversal across
    # these axes is legal; a cycle on either axis is not, however wide a
    # geometric tolerance the author has allowed.
    orders: dict[str, dict[str, set[str]]] = {"horizontal": {}, "depth": {}}
    occlusions: dict[str, list[tuple[str, dict]]] = {}
    for index, rule in enumerate(rules):
        path = f"{rule_path}.{index}"
        if not isinstance(rule, dict):
            issues.append(_issue("SPATIAL_INVALID_RELATION", path, "空间关系须为包含 kind、a、b 的对象。"))
            continue
        previous = len(issues)
        for key in sorted(rule.keys() - {"kind", "a", "b", "tolerance"}, key=repr):
            issues.append(_issue("SPATIAL_UNKNOWN_KEY", f"{path}.{key}", "未知的关系属性。"))
        kind = _kind(rule)
        if kind is None:
            choices = "、".join(sorted(_RELATIONS))
            issues.append(_issue("SPATIAL_INVALID_KIND", f"{path}.kind", f"关系类型仅支持 {choices}。"))
        tolerance = rule.get("tolerance", 0)
        if (
            type(tolerance) not in (int, float) or not 0 <= tolerance <= 0.1
            or (kind == "in_front_of" and "tolerance" in rule)
        ):
            issues.append(_issue("SPATIAL_INVALID_TOLERANCE", f"{path}.tolerance", "容差须在 0 到 0.1；前后层次不使用容差。"))
        a, b = rule.get("a"), rule.get("b")
        for key, name in (("a", a), ("b", b)):
            if not _members(name, anchors):
                issues.append(_issue("SPATIAL_UNKNOWN_ANCHOR", f"{path}.{key}", "关系端点须引用现有锚点 ID。"))
        if len(issues) != previous:
            continue
        if a == b:
            issues.append(_issue("SPATIAL_SELF_RELATION", path, "同一锚点不能作为关系的两个端点。"))
            continue
        u, v = sorted((a, b)) if kind in _SYMMETRIC else (a, b)
        key = (kind, u, v)
        if key in seen:
            issues.append(_issue("SPATIAL_DUPLICATE_RELATION", path, "同一对锚点的同类关系只需声明一次。"))
            continue
        axis = "horizontal" if kind == "left_of" else "depth" if kind in ("in_front_of", "occludes") else None
        if axis is not None:
            edges = orders[axis]
            if _reachable(edges, b, a):
                issues.append(_issue("SPATIAL_RELATION_CYCLE", path, "同一方向轴上的空间关系形成循环；容差不能让相反顺序同时成立。"))
            edges.setdefault(a, set()).add(b)
        pair = tuple(sorted((a, b)))
        if ((kind == "occludes" and ("no_overlap", *pair) in seen)
                or (kind == "no_overlap" and (("occludes", a, b) in seen or ("occludes", b, a) in seen))):
            issues.append(_issue("SPATIAL_RELATION_CONFLICT", path, "同一对锚点不能同时要求不重叠和遮挡；请选择符合构图意图的关系。"))
        seen.add(key)
        failure = _geometry(kind, anchors[a], anchors[b], tolerance, path)
        if failure:
            issues.append(failure)
        elif kind == "occludes":
            occlusions.setdefault(b, []).append((path, anchors[a]))
    # Explicitly optional covered background can be useful; an attention
    # target is not optional even when the raw box has keep=false.
    attention_ids = {name for name in attention if _members(name, anchors)} if isinstance(attention, list) else set()
    for target, rows in occlusions.items():
        if not (anchors[target].get("keep", True) or target in attention_ids):
            continue
        if _union_covers(anchors[target], [row for _, row in rows]):
            issues.append(_issue("SPATIAL_REQUIRED_BOX_COVERED", rows[0][0],
                                 "已声明遮挡框的并集覆盖整个必保锚点；请为它保留可见位置。"))
    return issues


def format_spatial_relations(layout: Any) -> str:
    """Render optional typed relationships as readable visual instructions."""
    if not isinstance(layout, dict):
        return ""
    anchors = _anchors(layout)
    names = {
        identity: " ".join(label.split()) if isinstance(label := item.get("label"), str) and label.strip()
        else identity for identity, item in anchors.items()
    }
    count = Counter(names.values())
    names = {identity: f"{name}（{identity}）" if count[name] > 1 else name
             for identity, name in names.items()}
    clauses = []
    for rule in _items(layout, "relations"):
        if not isinstance(rule, dict):
            continue
        kind = _kind(rule)
        a, b = rule.get("a"), rule.get("b")
        if kind is None or not (_members(a, anchors) and _members(b, anchors)) or a == b:
            continue
        first, second = names[a], names[b]
        clauses.append({
            "in_front_of": f"{first}位于{second}前方",
            "occludes": f"{first}位于{second}前方，遮住两者轮廓相交的部分",
            "left_of": f"{first}整体位于{second}左侧",
            "no_overlap": f"{first}和{second}轮廓不重叠",
            "touch": f"{first}与{second}的边缘接触，不明显叠压",
        }[kind])
    attention = [names[identity] for identity in _items(layout, "attention")
                 if _members(identity, anchors)]
    if attention:
        clauses.append("先看" + attention[0] + "".join("，再看" + name for name in attention[1:]))
    return "；".join(clauses) + ("。" if clauses else "")
