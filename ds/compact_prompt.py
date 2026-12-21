"""Opt-in one-frame prose projection; the original compilation remains the trace."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from typing import Any

from .blocking_contract import describe_blocking
from .appearance_controls import APPEARANCE_AXES
from .compiler import (
    _CAMERA_PATHS, _MODEL_LABELS, _SUBJECT_ATTRS, _SUBJECT_RE, _ALIAS_RE,
    _VISUAL_DETAIL_PATHS, _format_value, _join_clauses, _prompt_blocks,
    _remaining_goal, _sections, _tidy_prose_boundaries,
)
from .identity_contract import describe_identity
from .lighting import format_light_settings
from .production import describe_production
from .spatial import format_spatial_relations

__all__ = ["compact_prompt", "layered_prompt"]

_POSITIONS = {"left": "左", "right": "右", "top": "上", "bottom": "下"}
_LAYERS = {"foreground": "前景", "midground": "中景", "background": "后景"}


def _place(box: list[float]) -> str:
    """Keep broad authored placement, not a false claim of pixel precision."""
    x, y, width, height = box
    cx, cy = x + width / 2, y + height / 2
    horizontal = "偏左" if cx < .45 else "偏右" if cx > .55 else ""
    vertical = "靠上" if cy < .32 else "靠下" if cy > .68 else ""
    return f"画面{'、'.join(item for item in (horizontal, vertical) if item) or '中央'}"


def _omitted(path: str, value: Any) -> dict[str, Any]:
    return {"path": path, "reason": "exact_placement_metadata", "value": deepcopy(value)}


def _layout_prose(layout: dict) -> tuple[list[str], list[str], list[dict]]:
    """Separate visual instructions from exact anchor arithmetic and margins."""
    root = "fields.layout.value"
    anchors = layout["anchors"]
    name_counts = Counter(item["label"] for item in anchors)
    names = {
        item["id"]: f"{item['label']}（{item['id']}）"
        if name_counts[item["label"]] > 1 else item["label"]
        for item in anchors
    }
    attention = [names[key] for key in layout.get("attention", ())]
    priority = ["观画顺序：" + " → ".join(attention)] if attention else []
    details, trace = [], []
    for index, item in enumerate(anchors):
        trace.append(_omitted(f"{root}.anchors.{index}.box", item["box"]))
        label = names[item["id"]]
        flags = [_place(item["box"])]
        if layer := _LAYERS.get(item.get("layer")):
            flags.append(layer)
        if "subject" in item:
            flags.append(f"主体 {item['subject']}")
        flags.append(f"{item['role']}，" + ("保留完整" if item.get("keep", True) else "可裁切"))
        details.append(f"{label}（{'，'.join(flags)}）")
    if safe := layout.get("safe"):
        trace.append(_omitted(f"{root}.safe", safe))
        sides = "、".join(label for key, label in _POSITIONS.items() if safe.get(key, 0) > 0)
        if sides:
            details.append(f"{sides}方留边，必保元素不得侵入")
    for index, region in enumerate(layout.get("reserved", ())):
        trace.append(_omitted(f"{root}.reserved.{index}.box", region["box"]))
        details.append(f"{region['label']}（{_place(region['box'])}保持留空，必保元素不得侵入）")
    for index, relation in enumerate(layout.get("relations", ())):
        if "tolerance" in relation:
            trace.append(_omitted(f"{root}.relations.{index}.tolerance", relation["tolerance"]))
    relation_text = format_spatial_relations({**layout, "attention": []})
    if relation_text:
        details.append(relation_text)
    return priority, details, trace


_CANONICAL_VISIBILITY = {
    "mirror": "镜面",
    "capture-phone": "实际拍摄手机",
    "reflected-capture-phone": "拍摄手机的镜中倒影",
}


def _visible_labels(raw: dict, scene: dict) -> dict:
    """Project only exact typed IDs with a known, unambiguous display label."""
    typed = ("visible", "excluded")
    ids = {name for key in typed if isinstance(raw.get(key), list)
           for name in raw[key] if isinstance(name, str)}
    if not ids:
        return raw

    labels: dict[str, set[str]] = {}

    def remember(identity: Any, label: Any) -> None:
        if isinstance(identity, str) and identity in ids and isinstance(label, str) and label.strip():
            labels.setdefault(identity, set()).add(label.strip())

    layout = scene["fields"].get("layout", {})
    if layout.get("status") in ("specified", "inherited", "variable"):
        for anchor in layout["value"].get("anchors", ()):
            remember(anchor.get("id"), anchor.get("label"))

    objects = scene.get("production", {}).get("blocking", {}).get("objects", {})
    for identity, item in objects.items():
        remember(identity, item.get("label"))

    candidates = {}
    for identity in ids:
        if identity in _CANONICAL_VISIBILITY:
            candidates[identity] = _CANONICAL_VISIBILITY[identity]
        elif len(options := labels.get(identity, set())) == 1:
            candidates[identity] = next(iter(options))
        else:
            candidates[identity] = identity
    counts = Counter(candidates.values())
    replacements = {
        identity: label if counts[label] == 1 else (
            f"{label}（{identity}）" if identity in _CANONICAL_VISIBILITY else identity
        )
        for identity, label in candidates.items()
    }
    return {**raw, **{
        key: [replacements.get(value, value) if isinstance(value, str) else value for value in raw[key]]
        for key in typed if isinstance(raw.get(key), list)
    }}


def _framing_text(raw: Any, scene: dict) -> str:
    if type(raw) is not dict:
        return _format_value(raw)
    raw = _visible_labels(raw, scene)
    if "shot" not in raw:
        return _format_value(raw)
    # This is the known FramingSpec key, not a search and replace on scene prose.
    shot = _format_value(raw["shot"])
    description = _format_value(raw["description"]) if "description" in raw else ""
    other = {key: value for key, value in raw.items() if key not in ("shot", "description")}
    pieces = list(dict.fromkeys(part for part in (shot, description) if part))
    if other:
        pieces.append(_format_value(other))
    return _join_clauses(pieces)


def _identity_text(scene: dict, identity: str) -> list[str]:
    production = scene.get("production", {})
    cast = production.get("cast", {})
    if identity not in cast:
        return []
    scoped = {**scene, "production": {**production, "cast": {identity: cast[identity]}}}
    return describe_identity(scoped)


def _blocking_text(
    scene: dict, identity: str, group: str,
) -> list[str]:
    production = scene.get("production", {})
    blocking = production.get("blocking", {})
    actor = blocking.get("actors", {}).get(identity, {})
    if group == "action":
        selected = {key: value for key, value in actor.items() if key != "gaze"}
    else:
        gaze = actor.get("gaze", {})
        focus = {key: value for key, value in gaze.items()
                 if (key == "mouth") == (group == "expression")}
        # The same registered target may be stated in both typed sources.
        # Deduplicate only by exact reference or exact registered object label.
        if group == "gaze" and "target" in focus:
            fields = scene["fields"]
            previous = fields.get(f"subjects.{identity}.gaze", fields.get("character.gaze", {}))
            authored = previous.get("value")
            if previous.get("status") in {"specified", "inherited", "variable"} and isinstance(authored, dict):
                target = focus["target"]
                object_label = blocking.get("objects", {}).get(target.removeprefix("object:"), {}).get("label") if target.startswith("object:") else None
                if authored.get("target") == target or (object_label is not None and authored.get("target") == object_label):
                    focus.pop("target")
        selected = {"gaze": focus} if focus else {}
    if not selected:
        return []
    scoped = {**scene, "production": {**production, "blocking": {
        **blocking, "actors": {identity: selected},
    }}}
    return [line.removeprefix(f"主体 {identity}：") for line in describe_blocking(scoped)]


def _rows(compiled: dict, *, compact: bool) -> tuple[list[str], list[dict]]:
    scene = compiled["scene"]
    fields = scene["fields"]
    sections, model = _sections(scene)
    labels = {section["path"]: section["label"] for section in sections}
    production = describe_production(scene)
    layout = fields["layout"]["value"] if "layout" in model else None
    priority, spatial, omissions = _layout_prose(layout) if layout is not None else ([], [], [])
    rows: list[str] = []

    def emit(label: str, *values: str | None, verbatim: bool = False) -> None:
        pieces = list(dict.fromkeys(value for value in values if value))
        if not pieces:
            return
        prose = _join_clauses(pieces)
        rows.append(f"{label}：{prose if verbatim else _tidy_prose_boundaries(prose)}")

    goal, setting = model.get("goal"), model.get("scene")
    if goal and setting and type(fields.get("scene", {}).get("value")) is str:
        goal = _remaining_goal(goal, setting)
    emit("视觉焦点", goal)
    rows.extend(priority)
    emit("场景", setting)
    for path in ("product", "composition", "framing", "depth", "occlusion"):
        if model.get(path) is not None:
            label = {"depth":"空间层次"}.get(path, _MODEL_LABELS.get(path, labels[path]))
            value = _framing_text(fields[path]["value"], scene) if path == "framing" else model[path]
            emit(label, value)
    if compact:
        emit("布局与保护", *spatial)
    emit("镜头状态", *production.get("镜头状态", []))

    people: dict[str, dict[str, str]] = {}
    # A declared actor can have only typed cast/blocking facts in a draft.
    for path in fields:
        subject = _SUBJECT_RE.fullmatch(path)
        if subject or _ALIAS_RE.fullmatch(path):
            people.setdefault(subject[1] if subject else "main", {})
    for path, content in model.items():
        subject = _SUBJECT_RE.fullmatch(path)
        alias = _ALIAS_RE.fullmatch(path)
        if subject or alias:
            identity, attribute = (subject[1], subject[2]) if subject else ("main", alias[1])
            if content is not None:
                people.setdefault(identity, {})[attribute] = content
    for identity, parts in people.items():
        emit(f"人物 {identity}", *(f"{_SUBJECT_ATTRS[key]}：{parts[key]}"
             for key in ("appearance", "hair", "clothing") if key in parts), *_identity_text(scene, identity))
        for key, caption in APPEARANCE_AXES.items():
            emit(f"{caption} {identity}", parts.get(key))

    emit("互动与接触", model.get("interaction"))
    for identity, parts in people.items():
        emit(f"动作与接触 {identity}", *(f"{_SUBJECT_ATTRS[key]}：{parts[key]}"
             for key in ("pose", "action", "interaction") if key in parts), *_blocking_text(scene, identity, "action"))
        emit(f"视线 {identity}", parts.get("gaze"), *_blocking_text(scene, identity, "gaze"))
        smile = f"笑容：{parts['smile']}" if "smile" in parts else None
        emit(f"神情 {identity}", parts.get("expression"), smile,
             *_blocking_text(scene, identity, "expression"))

    readable_labels = {"light":"光线", "palette":"配色", "material":"材质", "texture":"纹理",
                       "style":"风格与媒介", "aesthetics":"审美目标"}
    for path in _VISUAL_DETAIL_PATHS:
        if model.get(path) is not None:
            emit(readable_labels.get(path, labels[path]), model[path])
    for row in production.get("环境与造型", []):
        # The look contract already emits one typed scope per descriptive line.
        rows.append(row)
    technical = [
        f"{_MODEL_LABELS.get(path, labels[path])}：{model[path]}"
        for path in _CAMERA_PATHS if model.get(path) is not None
    ]
    emit("拍摄参数", *technical, *production.get("成像意图", []))
    if not compact and layout is not None:
        emit("位置参数", model["layout"])
    light = fields.get("light", {}).get("value")
    if isinstance(light, dict) and "lights" in light:
        emit("灯位参数", format_light_settings(light))

    emit("排除项", model.get("negative"), verbatim=True)
    # Reuse the canonical continuity/lock paragraph, without the already isolated exclusions.
    tail = next((block["text"] for block in _prompt_blocks(
        sections, {**model, "negative": None}, fields,
    ) if block["id"] == "constraints"), None)
    emit("连续性与锁定", tail, verbatim=True)
    emit("交付要求", *production.get("输出要求", []), verbatim=True)
    return rows, omissions if compact else []


def layered_prompt(compiled: dict, *, compact: bool = False) -> dict:
    """Produce one semantic category per row without editing the full machine trace."""
    if not compiled.get("ok") or not isinstance(compiled.get("prompt"), str):
        return dict(compiled)
    rows, omissions = _rows(compiled, compact=compact)
    output = "\n".join(rows)
    return {
        **compiled,
        "prompt": output,
        "prompt_style": "compact" if compact else "layered",
        "prompt_projection": {
            "version": 1,
            "full_characters": len(compiled["prompt"]),
            "compact_characters": len(output),
            "omitted": omissions,
            "lines": rows,
        },
    }


def compact_prompt(compiled: dict) -> dict:
    """Shorten a layered projection by moving exact placement numbers to its trace."""
    return layered_prompt(compiled, compact=True)
