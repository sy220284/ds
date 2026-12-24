"""Opt-in one-frame prose projection; the original compilation remains the trace."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from typing import Any

from .blocking_contract import describe_blocking, describe_shared_holds
from .appearance_controls import APPEARANCE_AXES
from .body_motion import BODY_MOTION_AXES
from .wardrobe_controls import WARDROBE_AXES
from .scene_precision import SCENE_PRECISION_AXES
from .facial_controls import FACE_MOTION_AXES
from .compiler import (
    _CAMERA_PATHS, _MODEL_LABELS, _SUBJECT_ATTRS, _SUBJECT_RE, _ALIAS_RE,
    _VISUAL_DETAIL_PATHS, _format_value, _join_clauses, _prompt_blocks,
    _continuity_for_prompt, _opening_clauses, _remaining_goal, _sections, _tidy_prose_boundaries,
)
from .prompt_goal import _literal_goal_projection
from .identity_contract import describe_identity
from .lighting import format_light_settings
from .production import describe_production
from .spatial import format_spatial_relations, spatial_anchor_ids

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


def _layout_prose(layout: dict, source: dict | None = None) -> tuple[list[str], list[str], list[dict]]:
    """Separate visual instructions from exact anchor arithmetic and margins."""
    root = "fields.layout.value"
    anchors = layout["anchors"]
    linked = spatial_anchor_ids(layout)
    name_counts = Counter(item["label"] for item in anchors)
    names = {
        item["id"]: f"{item['label']}（{item['id']}）"
        if name_counts[item["label"]] > 1 else item["label"]
        for item in anchors
    }
    attention = [names[key] for key in layout.get("attention", ())]
    priority = ["观画顺序：" + " → ".join(attention)] if attention else []
    details, trace = [], []
    for index, item in enumerate((source or layout)["anchors"]):
        trace.append(_omitted(f"{root}.anchors.{index}.box", item["box"]))
    for item in anchors:
        label = names[item["id"]]
        w, h = item["box"][2:]
        def size_band(n):
            return "很小" if n < .12 else "较小" if n < .25 else "中等" if n < .45 else "较大" if n < .7 else "占大部"
        flags = [_place(item["box"]), f"横向占幅{size_band(w)}、纵向占幅{size_band(h)}"]
        if layer := _LAYERS.get(item.get("layer")):
            flags.append(layer)
        if "subject" in item:
            flags.append(f"主体 {item['subject']}")
        keep = ("保留完整" if item.get("keep", True) else
                "关系锚点，取景保留" if item["id"] in linked else "可裁切")
        flags.append(f"{item['role']}，{keep}")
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


# These compact labels come from exact catalog vocabulary. An unambiguous
# owner-provided anchor/object label takes priority over these fallbacks.
_VISIBLE_FALLBACKS = {"face": "面部", "near-eye": "近侧眼"}
_FRAMING_LISTS = ("visible", "excluded")
_CONTINUITY_LISTS = ("locked_fields", "varied_fields")


def _without_empty_optional_lists(value: dict, keys: tuple[str, ...]) -> dict:
    return {key: item for key, item in value.items()
            if not (key in keys and type(item) is list and len(item) == 0)}


def _visible_labels(raw: dict, scene: dict) -> dict:
    """Project only exact typed IDs with a known, unambiguous display label."""
    from .frame_visibility import project_part_labels
    raw = project_part_labels(raw, scene)
    typed = _FRAMING_LISTS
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
        elif options := labels.get(identity):
            candidates[identity] = next(iter(options)) if len(options) == 1 else identity
        else:
            candidates[identity] = _VISIBLE_FALLBACKS.get(identity, identity)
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
    raw = _visible_labels(_without_empty_optional_lists(raw, _FRAMING_LISTS), scene)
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
    # A per-person row must not revalidate the two-owner contract after scoping
    # away its other actor. Shared instructions are projected once below.
    individual = {key:value for key,value in blocking.items() if key != "shared_holds"}
    scoped = {**scene, "production": {**production, "blocking": {
        **individual, "actors": {identity: selected},
    }}}
    cast = production.get("cast", {})
    record = cast.get(identity, {}) if isinstance(cast, dict) else {}
    label = record.get("label") if isinstance(record, dict) else None
    name = " ".join(label.split()) if isinstance(label, str) and label.strip() else f"主体 {identity}"
    return [line.removeprefix(name + "：") for line in describe_blocking(scoped)]


# Old sample-only instructions. Suppress only a whole unattributed and unlocked
# field containing the exact placeholder, never a substring in creative prose.
_VISUAL_PLACEHOLDERS = {
    "material": "根据画面中实际可见物体表现材质",
    "texture": "保留人物衣物和关键道具的表面层次",
}
# Repetition within a plain, unscoped visual display can be redundant. Preserve
# clauses containing literal text, polarity, time/order or other labels, and
# never compare subject rows or production instructions with one another.
_SCOPE_MARKS = "“”‘’「」『』《》`\"'（）()【】〔〕[]{}：:，、,\r\n？！?!"
_CONTEXT_CUES = ("不", "未", "无", "勿", "别", "禁止", "没有", "先", "再", "随后", "然后",
                 "之后", "依次", "分别", "每次", "重复", "但", "仅", "只", "除")


def _unscoped_clause(clause: str) -> bool:
    return bool(clause) and not any(ch in clause for ch in _SCOPE_MARKS) and not any(
        cue in clause for cue in _CONTEXT_CUES
    )


def _deduplicate_adjacent(text: str) -> str:
    if not any(boundary in text for boundary in "。；"):
        return text
    seen = ""
    start = 0
    pieces = []
    for clause, end in _opening_clauses(text):
        if clause != seen or not _unscoped_clause(clause):
            pieces.append(text[start:end])
        seen = clause
        start = end
    return "".join(pieces)


def _trim_goal_overlap(goal: str, *display: str) -> str:
    # Match only a leading open instruction, not a later qualification or echo.
    comparable = {clause for value in display for clause, _ in _opening_clauses(value)
                  if _unscoped_clause(clause)}
    offset = 0
    for clause, end in _opening_clauses(goal):
        if clause not in comparable:
            break
        offset = end
    return goal[offset:].lstrip(" \t\r\n") if offset else goal


def _plain_display(path: str, fields: dict, model: dict) -> str | None:
    entry = fields.get(path, {})
    raw, text = entry.get("value"), model.get(path)
    if type(raw) is not str or text is None or entry.get("locked"):
        return text
    if path in _VISUAL_PLACEHOLDERS and not entry.get("source"):
        # A neutral terminal period is presentation, not part of the phrase.
        if raw.strip().removesuffix("。") == _VISUAL_PLACEHOLDERS[path]:
            return None
    # Presentation cleanup is scoped to scene/shot prose. Preserve full
    # authored visual-detail instructions (including post) for prompt budgets.
    return _deduplicate_adjacent(text) if path in {"scene", "composition", "framing"} else text


def _rows(compiled: dict, *, compact: bool) -> tuple[list[str], list[dict]]:
    from .global_layout_controls import format_global_layout_controls, layout_for_global_prompt, project_global_framing
    from .global_look_controls import split_look_controls

    from .frame_visibility import project_frame

    scene, _ = project_frame(compiled["scene"])
    fields = scene["fields"]
    sections, model = _sections(scene)
    labels = {section["path"]: section["label"] for section in sections}
    production = describe_production(scene)
    layout = fields["layout"]["value"] if "layout" in model else None
    projected = layout_for_global_prompt(scene) if layout is not None else None
    priority, spatial, omissions = _layout_prose(projected, source=layout) if projected is not None else ([], [], [])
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
    if goal:
        goal = _trim_goal_overlap(goal, *(model[path] for path in ("composition", "framing")
                                          if model.get(path) and type(fields[path]["value"]) is str))
    emit("视觉焦点", goal)
    from .composition_plan import has_reading_order, format_composition_plan
    if not has_reading_order(scene):
        rows.extend(priority)
    scene_display = _plain_display("scene", fields, model)
    if compact and scene_display and type(fields.get("product", {}).get("value")) is str:
        product = model.get("product")
        if product:
            remaining = _remaining_goal(scene_display, product)
            if remaining != scene_display:
                omissions.append({"path": "fields.scene.value", "reason": "exact_product_already_rendered",
                                  "value": scene_display, "represented_by": ["product"]})
                scene_display = remaining
    emit("场景", scene_display)
    for path in ("product", "composition", "framing", "depth", "occlusion"):
        if model.get(path) is not None:
            label = {"depth":"空间层次"}.get(path, _MODEL_LABELS.get(path, labels[path]))
            raw = fields[path]["value"]
            if path == "framing":
                raw = project_global_framing(scene)
            value = (_framing_text(raw, scene) if path == "framing" and type(raw) is dict
                     else _plain_display(path, fields, model))
            if compact and path == "composition" and isinstance(raw, dict) and "plan" in raw:
                value = format_composition_plan(scene, raw, _format_value, compact=True)
            emit(label, value)
    for key, label in SCENE_PRECISION_AXES.items():
        emit(label, model.get(key))
    if compact:
        emit("布局与保护", *spatial)
    if layout is not None and "controls" in layout:
        emit("构图与视线控制", format_global_layout_controls(scene))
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
        for key, caption in {**APPEARANCE_AXES, **WARDROBE_AXES}.items():
            emit(f"{caption} {identity}", parts.get(key))

    emit("互动与接触", model.get("interaction"))
    emit("共同持物", *describe_shared_holds(scene))
    for identity, parts in people.items():
        emit(f"动作与接触 {identity}", *(f"{_SUBJECT_ATTRS[key]}：{parts[key]}"
             for key in ("pose", "action", "interaction") if key in parts), *_blocking_text(scene, identity, "action"))
        for axis, label in BODY_MOTION_AXES.items():
            emit(f"{label} {identity}", parts.get(axis))
        emit(f"视线 {identity}", parts.get("gaze"), *_blocking_text(scene, identity, "gaze"))
        for axis, label in FACE_MOTION_AXES.items():
            emit(f"{label} {identity}", parts.get(axis))
        smile = f"笑容：{parts['smile']}" if "smile" in parts else None
        emit(f"神情 {identity}", parts.get("expression"), smile,
             *_blocking_text(scene, identity, "expression"))
        emit(f"即时生理状态 {identity}", parts.get("physiology"))

    readable_labels = {"light":"光线", "palette":"配色", "material":"材质", "texture":"纹理",
                       "style":"风格与媒介", "aesthetics":"审美目标"}
    for path in _VISUAL_DETAIL_PATHS:
        if model.get(path) is not None:
            display = _plain_display(path, fields, model)
            if compact and path == "light":
                from .lighting import format_light_visual, format_light_balance
                from .global_look_controls import format_look_controls
                raw, _ = split_look_controls("light", fields[path]["value"])
                if isinstance(raw, dict) and "lights" in raw:
                    visual = {k:v for k,v in raw.items() if k != "checks"}
                    # Relative intensity/temperature are appearance cues; do not
                    # infer actual exposure or hue from them.
                    balance = format_light_balance(raw) if not fields[path].get("locked") else ""
                    if raw.get("checks"):
                        omissions.append({"path":"fields.light.value.checks","reason":"review_metadata","value":deepcopy(raw["checks"])})
                    display = _join_clauses([format_light_visual(visual), balance,
                                            *format_look_controls("light", fields[path]["value"], fields)])
            emit(readable_labels.get(path, labels[path]), display)
    for row in production.get("环境与造型", []):
        # The look contract already emits one typed scope per descriptive line.
        rows.append(row)
    technical = [
        f"{_MODEL_LABELS.get(path, labels[path])}：{model[path]}"
        for path in _CAMERA_PATHS if model.get(path) is not None
    ]
    from .scene_context import nonphotographic_medium
    technical_label = "画面参数" if nonphotographic_medium(fields) else "拍摄参数"
    emit(technical_label, *technical, *production.get("成像意图", []))
    if not compact and layout is not None:
        emit("位置参数", model["layout"])
    light = fields.get("light", {}).get("value")
    if isinstance(light, dict) and "lights" in light:
        settings = format_light_settings(split_look_controls("light", light)[0])
        if compact and not fields["light"].get("locked"):
            for index, source in enumerate(light["lights"]):
                for key in ("azimuth_deg", "elevation_deg", "distance_m", "size_m"):
                    # Unnamed sources use their exact angles in the shared
                    # display name; those authored values already appear.
                    if key in ("azimuth_deg", "elevation_deg") and "label" not in source:
                        continue
                    if key in source:
                        omissions.append({"path":f"fields.light.value.lights.{index}.{key}",
                                          "reason":"lighting_setup_metadata","value":deepcopy(source[key]),
                                          **({"represented_by":["light.visual"]} if key in ("azimuth_deg", "elevation_deg") else {})})
        else:
            emit("灯位参数", settings)

    emit("排除项", model.get("negative"), verbatim=True)
    # Reuse the canonical continuity/lock paragraph, without the already isolated exclusions.
    constraints = {**model, "negative": None}
    continuity = fields.get("continuity", {}).get("value")
    if constraints.get("continuity") is not None and type(continuity) is dict:
        normalized = _without_empty_optional_lists(continuity, _CONTINUITY_LISTS)
        if normalized != continuity:
            constraints["continuity"] = _format_value(_continuity_for_prompt(normalized)) or None
    tail = next((block["text"] for block in _prompt_blocks(
        sections, constraints, fields, scene_spec=scene,
    ) if block["id"] == "constraints"), None)
    emit("连续性与锁定", tail, verbatim=True)
    emit("参考编辑范围", *production.get("参考编辑范围", []))
    emit("交付要求", *production.get("输出要求", []), verbatim=True)
    goal_omissions = []
    if goal:
        # Project only after rows exist: invisible/not-rendered facts cannot
        # justify removal from the creative brief.
        rest = rows[1:] if rows and rows[0].startswith("视觉焦点：") else rows
        reduced, goal_omissions = _literal_goal_projection(goal, fields, model, "\n".join(rest),
                                                          declared_fields=compiled["scene"]["fields"])
        if goal_omissions:
            rows = (["视觉焦点：" + _tidy_prose_boundaries(reduced)] if reduced else []) + rest
            omissions.extend(goal_omissions)
    return rows, omissions if compact else goal_omissions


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
            "version": 2 if compact else 1,
            "full_characters": len(compiled["prompt"]),
            "compact_characters": len(output),
            "omitted": omissions,
            "lines": rows,
        },
    }


def compact_prompt(compiled: dict) -> dict:
    """Shorten a layered projection by moving exact placement numbers to its trace."""
    return layered_prompt(compiled, compact=True)
