"""Opt-in one-frame prose projection; the original compilation remains the trace."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from ..actor_applicability import actor_owners
from ..blocking_contract import describe_blocking, describe_shared_holds
from ..core.scene_contract import (
    APPEARANCE_AXES, BODY_MOTION_AXES, WARDROBE_AXES, SCENE_PRECISION_AXES, FACE_MOTION_AXES,
    _CAMERA_PATHS, _MODEL_LABELS, _SUBJECT_ATTRS, _SUBJECT_RE, _ALIAS_RE, _VISUAL_DETAIL_PATHS,
)
from .scene_render import _format_value as _legacy_format_value, _format_visual_value, _prompt_blocks, _continuity_for_prompt, _sections

# Retain the former imported private symbol for compatibility.
_format_value = _legacy_format_value
from ..core.literal_text import (
    _connected_clause_indices, _join_clauses, _join_model_clauses, _opening_clauses,
    _remaining_goal, _tidy_prose_boundaries,
)
from ..figure_scale import full_figure, figure_placement, literal_scale
from .model_visual_language import model_actor_names, compact_goal, dedup_style, concrete_visual_text, explicit_actor_id
from ..prompt_goal import _literal_goal_projection
from ..identity_contract import describe_identity
from ..person_labels import actor_display_names, cast_label
from ..lighting import format_light_settings
from ..production import describe_production
from ..spatial import format_spatial_relations, spatial_anchor_ids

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


def _authored_rows(view: Any, authored: Any, *, by_id: bool = False):
    """Yield source indices and values for rows that survived a model projection.

    IDs identify anchors, reserve regions, construction guides and light sources
    even when a view adjusts flags. Unnamed relations/clearances match complete
    exact records, consuming each occurrence at most once. Never invent a source
    array index based on the position of a row in the projected view.
    """
    if not isinstance(view, (list, tuple)) or not isinstance(authored, (list, tuple)):
        return
    if by_id:
        visible_ids = {row['id'] for row in view if isinstance(row, dict) and 'id' in row}
        for index, row in enumerate(authored):
            if isinstance(row, dict) and row.get('id') in visible_ids:
                yield index, row
    else:
        remaining = list(view)
        for index, row in enumerate(authored):
            if row in remaining:
                remaining.remove(row)
                yield index, row


def _layout_prose(layout: dict, source: dict | None = None, *, frame_layout: dict | None = None,
                  single_subject: str | None = None, shot_face: bool = False, actor_names: dict | None = None,
                  auto_layout: bool = False, explicit_figure: bool = False, explicit_figure_range: bool = False, explicit_face: bool = False,
                  explicit_face_range: bool = False, photo_geometry: dict | None = None,
                  photo_groups: dict | None = None, far_framing: bool = False) -> tuple[list[str], list[str], list[dict]]:
    """Separate visual instructions from exact anchor arithmetic and margins."""
    root = "fields.layout.value"
    source = layout if source is None else source
    frame_layout = layout if frame_layout is None else frame_layout
    anchors = layout["anchors"]
    from ..planned_visual_geometry import numeric_height_band, full_height_cue, position_cue, visible_box_margin_cue, hold_cue
    photo_geometry = photo_geometry or {}
    photo_groups = photo_groups or {}
    atlas_landmark = auto_layout and any(a["role"]=="地标完整可辨" for a in anchors)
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
    for index, item in _authored_rows(frame_layout.get("anchors", []), source.get("anchors", []), by_id=True):
        trace.append(_omitted(f"{root}.anchors.{index}.box", item["box"]))
    for item in anchors:
        label = names[item["id"]]
        w, h = item["box"][2:]
        planned = photo_geometry.get(item["id"])
        position = position_cue(item["box"]) if planned else _place(item["box"])
        height_band = numeric_height_band(item,planned) if planned else None
        def size_band(n):
            return "很小" if n < .12 else "较小" if n < .25 else "中等" if n < .45 else "较大" if n < .7 else "占大部"
        flags = ([position] if auto_layout else
                 [_place(item["box"]), f"横向占幅{size_band(w)}、纵向占幅{size_band(h)}"])
        if full_figure(item):
            from ..portrait_motion import LABELS
            if auto_layout:
                if explicit_figure:
                    size = f"人物{'仅' if h <= .2 else ''}占画高{h*100:.4g}%"
                elif explicit_figure_range:
                    size = "完整人物从头到脚入画，满足作者限定的画面占高"
                elif planned and (cue:=full_height_cue(item,planned)):
                    size = cue
                elif atlas_landmark:
                    from ..atlas_scene_plan import visual_height_cue
                    size = "人物从头到脚"+visual_height_cue(h)+"，完整且保留周围环境"
                elif h <= .12:
                    size = "人物是大面积环境中的极小身影，保持远景"
                elif h < .25:
                    size = "环境占画面绝大部分，完整人物为小尺度落点"
                elif h < .45:
                    size = "完整人物偏小，保留开阔的环境空间"
                elif h < .7:
                    size = "完整姿态与周围环境同时清楚可见"
                else:
                    size = "完整姿态占据画面大部分高度，上下保留自然边距"
                flags = [position, size]
                if planned and h <= .40 and (item.get("label") not in LABELS.values() or far_framing):
                    flags.append("保持当前远景，不为脸部细节拉近裁切")
            elif item.get("label") in LABELS.values():
                flags = [_place(item["box"]), f"人物轮廓占画宽{w:.1%}、画高{h:.1%}"]
            else:
                flags = [figure_placement(item["box"])]
        elif atlas_landmark and item["role"]=="地标完整可辨":
            from ..atlas_scene_plan import visual_height_cue
            cue = "占画高"+height_band if height_band else visual_height_cue(h)
            flags = [position, "地标完整轮廓"+cue+"，不缩为远处小点"]
        elif auto_layout and item["role"] == "人物大腿以上":
            flags = [position, "取景至大腿中下部，裁边避开膝关节，不显示脚部"]
            if height_band:
                flags.insert(1,"七分身可见轮廓占画高"+height_band)
        elif auto_layout and item["role"] == "人物上半身" and height_band:
            flags = [position,"上半身可见轮廓占画高"+height_band,"保留头顶与上半身，腰部以下不入画，不拉伸人体"]
        elif (shot_face or planned) and item["role"] == "面部" and item.get("subject") and item.get("keep", True):
            x, y, w, h = item["box"]
            if auto_layout:
                size = (f"面部占画高{h*100:.4g}%" if explicit_face else
                        "面部占画高"+height_band if height_band and not explicit_face_range else
                        "脸部占画面大部分高度" if h >= .70 else "脸部占画面大半高度" if h >= .55 else
                        "脸部约占画面一半高度" if h >= .45 else "脸部入画，周围留有空间")
                flags = [position, size+"（从发际线到下颌，不含外侧发丝）"]
                if shot_face:
                    flags.append("紧取脸部，肩部至多在下边缘少量入画，胸部不入画")
            else:
                flags = [f"面部占画高{h*100:.4g}%（从发际线到下颌，不含外侧发丝），"
                         f"面部中线距左边{(x+w/2)*100:.4g}%，发际线与下颌距上边{y*100:.4g}%、{(y+h)*100:.4g}%",
                         "紧取脸部，肩部至多在下边缘少量入画，胸部不入画"]
        if planned:
            flags.append(visible_box_margin_cue(item))
            if group := photo_groups.get(item["id"]):
                flags.append(hold_cue(group))
        if layer := _LAYERS.get(item.get("layer")):
            flags.append(layer)
        if "subject" in item and item["subject"] != single_subject:
            flags.append((actor_names or {}).get(item["subject"], f"主体 {item['subject']}"))
        keep = ("保留完整" if item.get("keep", True) else
                "关系锚点，取景保留" if item["id"] in linked else "可裁切")
        flags.append(keep if label == item["role"] else f"{item['role']}，{keep}")
        details.append(f"{label}（{'，'.join(flags)}）")
    if safe := layout.get("safe"):
        if "safe" in source:
            trace.append(_omitted(f"{root}.safe", source["safe"]))
        sides = "、".join(label for key, label in _POSITIONS.items() if safe.get(key, 0) > 0)
        if sides:
            details.append(f"{sides}方留边，必保元素不得侵入")
    for index, region in _authored_rows(layout.get("reserved", ()), source.get("reserved", ()), by_id=True):
        trace.append(_omitted(f"{root}.reserved.{index}.box", region["box"]))
    for region in layout.get("reserved", ()):
        details.append(f"{region['label']}（{_place(region['box'])}保持留空，必保元素不得侵入）")
    for index, relation in _authored_rows(layout.get("relations", ()), source.get("relations", ())):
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
_VISIBLE_FALLBACKS = {
    "face": "面部", "near-eye": "近侧眼",
    "foot-ground-contact": "脚底与地面接触处",
    "glass-pane": "玻璃面", "long_coat_hem": "长外套下摆",
}
_FRAMING_LISTS = ("visible", "excluded")
_CONTINUITY_LISTS = ("locked_fields", "varied_fields")


def _without_empty_optional_lists(value: dict, keys: tuple[str, ...]) -> dict:
    return {key: item for key, item in value.items()
            if not (key in keys and type(item) is list and len(item) == 0)}


def _visible_labels(raw: dict, scene: dict, *, names=None) -> dict:
    """Project only exact typed IDs with a known, unambiguous display label."""
    from ..frame_visibility import project_part_labels
    raw = project_part_labels(raw, scene, names=names)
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


def _framing_text(raw: Any, scene: dict, *, names=None) -> str:
    if type(raw) is not dict:
        return _format_visual_value(raw, path="framing")
    raw = _visible_labels(_without_empty_optional_lists(raw, _FRAMING_LISTS), scene, names=names)
    if "shot" not in raw:
        return _format_visual_value(raw, path="framing")
    # This is the known FramingSpec key, not a search and replace on scene prose.
    shot = _format_visual_value(raw["shot"])
    description = _format_visual_value(raw["description"]) if "description" in raw else ""
    other = {key: value for key, value in raw.items() if key not in ("shot", "description")}
    pieces = list(dict.fromkeys(part for part in (shot, description) if part))
    if other:
        pieces.append(_format_visual_value(other, path="framing"))
    return _join_clauses(pieces)


def _identity_text(scene: dict, identity: str, *, single_subject: bool = False, names: dict | None = None) -> list[str]:
    production = scene.get("production", {})
    cast = production.get("cast", {})
    if identity not in cast:
        return []
    scoped = {**scene, "production": {**production, "cast": {identity: cast[identity]}}}
    rows = describe_identity(scoped, names=actor_display_names(scene) if names is None else names)
    if single_subject and not cast[identity].get("label"):
        prefix = f"主体 {identity}的辨识细节："
        rows = ["辨识细节：" + row.removeprefix(prefix) if row.startswith(prefix) else row for row in rows]
    return rows


def _blocking_text(
    scene: dict, identity: str, group: str, names: dict | None = None,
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
    name = (actor_display_names(scene) if names is None else names).get(identity, f"主体 {identity}")
    return [line.removeprefix(name + "：") for line in describe_blocking(scoped, names=names)]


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
    clauses = list(_opening_clauses(goal))
    connected = _connected_clause_indices([clause for clause, _ in clauses])
    for index, (clause, end) in enumerate(clauses):
        if index in connected or clause not in comparable:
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


def _fold_generated_full_composition(scene, layout, spatial, raw, value, model, omissions):
    """Fold only an exact system position already witnessed by the actual box.

    The visible semantic layout is the authoritative position/extent sentence.
    Retain any authored, locked, named-method, crop or unproved effect prose.
    """
    from ..shot_language import shot_position
    from ..scene_visual_effects import effect_value
    fields=scene["fields"]
    source=fields.get("composition",{}).get("source","")
    if (not isinstance(raw,str) or value!=raw or not isinstance(source,str)
            or not source.startswith("shot:") or fields.get("layout",{}).get("source")!=source+":auto"):
        return value
    if not isinstance(layout,dict):
        return value
    figure=next((a for a in layout.get("anchors",[]) if a.get("id")=="figure" and a.get("keep",True) and full_figure(a)),None)
    if not figure:
        return value
    x,y,w,h=figure["box"]
    position=shot_position(source.removeprefix("shot:"),x+w/2)
    expected={"画面偏左的位置":"画面偏左","画面偏右的位置":"画面偏右",
              "画面中轴":"轮廓中心靠画面中轴","左侧三分线":"轮廓中心靠左侧三分线",
              "右侧三分线":"轮廓中心靠右侧三分线"}.get(position)
    prefix="人物位于"+position
    separation="轮廓与背景分离"
    edge="画面边缘避开关节"
    if (not expected or raw not in (prefix,prefix+"，"+separation,prefix+"。"+edge,prefix+"，"+separation+"。"+edge)
            or not any(line.startswith(figure["label"]) and expected in line for line in spatial)):
        return value
    def trace(piece, reason, path):
        omissions.append({"path":"fields.composition.value","reason":reason,
                          "value":piece,"represented_by":[path]})
    trace(prefix,"generated_position_already_rendered","layout")
    remaining=[]
    if separation in raw:
        # A complete, registered system-generated concrete relation must be
        # emitted on its own actual scene-effect axis, not just mentioned in
        # an arbitrary authored field. Never deduplicate against a negation.
        witnesses={"light":("人物轮廓与相邻背景分开","人物轮廓与相邻背景保持明暗差"),
                   "depth":("背景结构线与人物轮廓错开","人物与植被边界错开",
                            "人物轮廓落在植被较疏的区域","人物轮廓避开海天交界的切线",
                            "背景陈列关系与人物轮廓清楚分离")}
        covered=next((path for path,words in witnesses.items()
                      if fields.get(path,{}).get("source")=="default:atlas-quality-v1"
                      and effect_value(path,fields[path].get("value"))
                      and isinstance(model.get(path),str)
                      and any(word in model[path] for word in words)),None)
        if covered:
            trace(separation,"generated_figure_ground_already_rendered",covered)
        else:
            remaining.append(separation)
    if edge in raw:
        if min(x,y,1-x-w,1-y-h)>0 and any(line.startswith(figure["label"]) and "从头到脚入画" in line for line in spatial):
            trace(edge,"generated_full_capture_already_rendered","layout")
        else:
            remaining.append(edge)
    return "。".join(remaining)


def _trace(path: str, reason: str, value: Any) -> dict:
    return {"path": path, "reason": reason, "value": deepcopy(value)}


def _compact_light_names(scene: dict) -> dict:
    """Use one model-only, readable source namespace for every bound effect."""
    from ..lighting import compact_light_label
    entry = scene["fields"].get("light", {})
    value = entry.get("value")
    if not isinstance(value, dict) or "lights" not in value:
        return scene
    if all("label" in light for light in value["lights"]):
        return scene
    projected = deepcopy(scene)
    for light in projected["fields"]["light"]["value"]["lights"]:
        if "label" not in light:
            light["label"] = compact_light_label(light)
    return projected


def _compact_control_trace(layout: dict, source: dict) -> list[dict]:
    controls = layout.get("controls", {})
    authored_controls = source.get("controls", {})
    prefix = "fields.layout.value.controls"
    rows = []
    for index, geometry in _authored_rows(controls.get("geometry", []), authored_controls.get("geometry", []), by_id=True):
        for key in ("box", "at", "weights", "angle_deg"):
            if key in geometry:
                rows.append(_trace(f"{prefix}.geometry.{index}.{key}", "geometry_construction_metadata", geometry[key]))
    for index, clearance in _authored_rows(controls.get("outline_clearance", []), authored_controls.get("outline_clearance", [])):
        rows.append(_trace(f"{prefix}.outline_clearance.{index}.min_gap", "geometry_clearance_metadata", clearance["min_gap"]))
    # Crop authority and bindings are machine controls, never extra visual objects.
    if "crop" in controls and "crop" in authored_controls:
        rows.append(_trace(f"{prefix}.crop", "layout_crop_policy", authored_controls["crop"]))
    return rows


def _rows(compiled: Mapping[str, Any], *, compact: bool,
          semantic_trace: list[dict] | None = None,
          exact_layout_control: bool = False, professional: bool = False,
          _frame: tuple[Any, Any] | None = None) -> tuple[list[str], list[dict]]:
    from ..global_layout_controls import format_global_layout_controls, layout_for_global_prompt, project_global_framing
    from ..global_look_controls import split_look_controls

    from ..frame_visibility import compact_frame_view, project_frame

    authored_fields = compiled["scene"]["fields"]
    declared_owners = actor_owners(authored_fields)
    single_subject = next(iter(declared_owners)) if compact and len(declared_owners) == 1 else None
    projection = _frame if _frame is not None else project_frame(compiled["scene"])
    scene, frame_trace = compact_frame_view(compiled["scene"], projection) if compact else projection
    scopes = (frame_trace or {}).get("subject_scopes", {})
    source_fields = scene["fields"]
    subject_labels = {identity: ("画外人物" if identity == single_subject else f"画外主体 {identity}")
                      for identity, scope in scopes.items() if scope.get("mode") == "offscreen"}
    if single_subject is not None:
        subject_labels.setdefault(single_subject, "人物")
    if compact:
        scene = _compact_light_names(scene)
    fields = scene["fields"]
    names = model_actor_names(scene) if compact else actor_display_names(scene)
    # A sole unnamed visible actor already has an unambiguous person row.
    # Model-only part labels and blocking targets may use this same noun.
    # A stable explicit author reference or named cast is not gratuitous ID.
    single_names = ({single_subject: "人物"} if professional and single_subject is not None
                    and not cast_label(compiled["scene"], single_subject)
                    and not explicit_actor_id(compiled["scene"], single_subject) else None)
    blocking_names = names if compact and single_subject is None else single_names
    if compact and single_subject is None:
        # Source-local labels for typed bindings, not replacements in authored text.
        subject_labels.update({identity:name for identity, name in names.items() if identity not in subject_labels})
    sections, model = _sections(scene, subject_labels=subject_labels if compact and single_subject is None else None)
    # New projection is opt-in here so historical receipts can replay this
    # formatter without any semantic or textual change.
    semantic = semantic_trace is not None
    projected_methods: set[str] = set()
    if semantic_trace is not None:
        from ..method_parameter_receipts import trusted_method_renders
        from ..semantic_parameters import project_registered_field, project_registered_method
        from ..local_light_refinement import LOCAL_LIGHT_RECIPES
        from ..visual_locks import field_lock_owner
        for path, entry in source_fields.items():
            source=str(entry.get("source",""))
            light_layers=path=="light" and any(t.startswith("method:") and t.removeprefix("method:") in LOCAL_LIGHT_RECIPES
                                                for t in source.split(" + "))
            if (not source.startswith(("method:","intent:literal + method:")) and not light_layers) or not model.get(path):
                continue
            original=authored_fields.get(path,{})
            # A visible field must exactly match its source entry before any
            # numeric semantics are authorized; partial visibility is not proof.
            if original!=entry:
                continue
            selections=trusted_method_renders(compiled["scene"],path)
            if path in compiled["scene"].get("coherence",{}).get("fixed",{}):
                selections=[]
            target="subjects.main."+path.removeprefix("character.") if path.startswith("character.") else path
            raw=entry.get("value")
            literal=raw if isinstance(raw,str) else raw.get("description") if isinstance(raw,dict) else None
            locked=bool(field_lock_owner(compiled["scene"],path))
            for selection in selections or [None]:
                exact=literal
                if selection is not None and isinstance(literal,str):
                    replay,origins=selection
                    if source.startswith("intent:literal + method:") or light_layers:
                        # Each exact registered suffix has an independent origin
                        # and must still verify the full current field.
                        exact=replay["instruction"]
                    method=project_registered_method(replay,source_instruction=exact,parameter_sources=origins)
                else:
                    method=project_registered_field(entry,expected_target=target)
                text=model[path]
                applied=(method["status"]=="qualified" and isinstance(exact,str)
                         and isinstance(text,str) and text.count(exact)==1)
                if applied:
                    model[path]=text.replace(exact,method["instruction"],1)
                    projected_methods.add(path)
                for item in method["trace"]:
                    origin=(selection[1].get(item["parameter"],"unknown") if selection else "locked" if locked else "unknown")
                    fallback=({"action":"retain_exact","reason":method.get("reason","visible_instruction_not_exact")}
                              if not applied else {})
                    semantic_trace.append({"path":f"fields.{path}.value","parameter_source":origin,**item,**fallback})
                if not method["trace"] and method["status"]=="literal_fallback":
                    semantic_trace.append({"path":f"fields.{path}.value","value":exact,
                                           "action":"retain_exact","reason":method["reason"]})
    labels = {section["path"]: section["label"] for section in sections}
    production = describe_production(scene)
    layout = fields["layout"]["value"] if "layout" in model else None
    projected = layout_for_global_prompt(scene) if layout is not None else None
    authored_layout = authored_fields.get("layout", {}).get("value")
    from ..goal_claims import figure_height_claims
    from ..portrait_motion import face_claims
    layout_source = authored_fields.get("layout", {})
    quick_shot_source = (str(layout_source.get("source", "")).startswith("shot:")
                         and str(layout_source.get("source", "")).endswith(":auto"))
    auto_layout = (compact and quick_shot_source
                   and not layout_source.get("locked") and "layout" not in scene.get("coherence", {}).get("fixed", {}))
    from ..joint_geometry import design_height_claim
    figure_claims=figure_height_claims(compiled["scene"]) if auto_layout else []
    explicit_figure = any(c.height is not None for c in figure_claims)
    explicit_figure_range = any(design_height_claim(c.constraint) for c in figure_claims)
    face_limits = list(face_claims(compiled["scene"])) if auto_layout else []
    from ..planned_visual_geometry import is_auto_photo, photo_measurements
    from ..held_geometry import planning_group
    automatic_photo = auto_layout and is_auto_photo(compiled["scene"])
    explicit_face = any(lo == hi and (not automatic_photo or not text.startswith("头部")) for _,text,lo,hi in face_limits)
    # A head claim is not a face anchor. Preserve all author ranges literally
    # instead of adding a second conflicting automatic height range.
    explicit_face_range = any(lo != hi or text.startswith("头部") for _,text,lo,hi in face_limits)
    photo_geometry = (photo_measurements(compiled["scene"],projected["anchors"])["anchors"]
                      if automatic_photo and projected is not None else {})
    photo_groups = ({a["id"]:group for a in projected["anchors"] if (group:=planning_group(scene,a))}
                    if photo_geometry and projected is not None else {})
    priority, spatial, omissions = (_layout_prose(projected, source=authored_layout, frame_layout=layout,
                                                  single_subject=single_subject,
                                                  actor_names=names if compact else None,
                                                  auto_layout=auto_layout, explicit_figure=explicit_figure,
                                                  explicit_figure_range=explicit_figure_range, explicit_face=explicit_face,
                                                  explicit_face_range=explicit_face_range,
                                                  photo_geometry=photo_geometry, photo_groups=photo_groups,
                                                  far_framing=str(fields.get("framing",{}).get("value","")).startswith(("远景","环境大远景")),
                                                  shot_face=(
                                                      str(authored_fields.get("layout", {}).get("source", "")).startswith("shot:face-")
                                                      and authored_fields.get("framing", {}).get("value") in
                                                      ("面部特写", "面部特写，完整保留发际与下颌")))
                                    if projected is not None else ([], [], []))
    required_geometry: list[str] = []
    optics: dict[str, Any] | None = None
    if semantic_trace is not None:
        from ..semantic_geometry import project_geometry, project_optics
        geometry = project_geometry(compiled["scene"], visible_scene=scene,
                                    exact_layout_control=exact_layout_control)
        priority, spatial = geometry["priority"], geometry["details"]
        # Preserve existing extra group/crop semantics through the specialized
        # projection; retain exact authored geometry if backend cannot bind it.
        omissions = []
        required_geometry = geometry["required_literals"]
        semantic_trace.extend(geometry["trace"])
        optics = project_optics(compiled["scene"], visible_scene=scene)
        semantic_trace.extend(optics["trace"])
        # A literal optical value may use equivalent unit spelling (50mm
        # instead of 50.0 mm). Tell exact goal projection which verified
        # field representation will actually appear in the rendered rows.
        for witness in optics["trace"]:
            path = witness.get("path", "")
            if path.startswith("fields.camera.") and path.endswith(".value") and witness.get("precision") == "literal_required":
                field_path = path.removeprefix("fields.").removesuffix(".value")
                if field_path in model and witness.get("cue") in optics["required_literals"]:
                    model[field_path] = witness["cue"]
    rows: list[str] = []
    # Retain exact author locks as metadata and express the visible ones at the
    # affected field, not as a redundant detached list of machine labels.
    fixed = scene.get("coherence", {}).get("fixed", {})
    locks = {path for path, row in fields.items() if (row.get("locked") or path in fixed) and model.get(path) is not None} if compact else set()
    if compact:
        for path, entry in authored_fields.items():
            if entry.get("locked"):
                omissions.append(_trace(f"fields.{path}.locked", "field_lock_metadata", True))
        if layout is not None:
            omissions.extend(_compact_control_trace(layout, authored_layout))
    if semantic and compact:
        from ..assembly_vocabulary import covered_mood_projection
        if pair := covered_mood_projection(compiled["scene"]):
            model["mood"] = pair["projection"]
            omissions.append({**_trace("fields.mood.value", "reviewed_shared_effect_mechanism", pair["source_mood"]),
                              "represented_by": ["mood", "aesthetics"], "effect_family": pair["family"]})

    def caption(path: str, label: str) -> str:
        return f"保持{label}" if path in locks else label

    def actor_caption(label: str, identity: str) -> str:
        if identity == single_subject:
            return label
        name = names.get(identity, f"主体 {identity}")
        if compact and name not in (f"主体 {identity}", f"人物 {identity}"):
            return f"{label}（{name}）"
        return f"{label} {identity}"

    def person_path(identity: str, attribute: str) -> str:
        path = f"subjects.{identity}.{attribute}"
        return f"character.{attribute}" if identity == "main" and path not in fields else path

    def emit(label: str, *values: str | None, verbatim: bool = False) -> None:
        pieces = list(dict.fromkeys(value for value in values if value))
        if not pieces:
            return
        prose = _join_clauses(pieces) if verbatim else _join_model_clauses(pieces)
        rows.append(f"{label}：{prose if verbatim else _tidy_prose_boundaries(prose)}")

    goal, setting = model.get("goal"), model.get("scene")
    literal_open=any(row.get("source")=="create:open_brief" for row in compiled["scene"]["fields"].values())
    if literal_open:
        goal=compiled["scene"]["goal"]
    if not literal_open and goal and setting and type(fields.get("scene", {}).get("value")) is str:
        goal = _remaining_goal(goal, setting)
    if not literal_open and goal:
        goal = _trim_goal_overlap(goal, *(model[path] for path in ("composition", "framing")
                                          if model.get(path) and type(fields[path]["value"]) is str))
    from ..mature_prompt import mature_scene
    brief_source = quick_shot_source or mature_scene(compiled["scene"])
    def goal_caption(text):
        # Auto-create uses goal as the author's complete brief, not necessarily
        # the first visual reading point. A neutral residual keeps exact prose
        # without silently assigning it the same role as layout.attention.
        # The explicit first-read language and old manual authored contracts
        # retain their established caption.
        if brief_source and text:
            from ..frame_coordination import _LEAD
            from ..prompt_goal import _goal_clauses
            clauses = _goal_clauses(text)
            if not clauses or not _LEAD.fullmatch(clauses[0][0]):
                return "补充画面要求"
        return "视觉焦点"

    def quick_goal_rows(text):
        if not text:
            return []
        if goal_caption(text) != "视觉焦点" or not brief_source:
            return [goal_caption(text) + "：" + _tidy_prose_boundaries(text)]
        # Separate a leading explicit focal sequence from unrelated residual
        # prose while preserving literal connectors and clause order.
        import re
        from ..prompt_goal import _goal_clauses
        clauses = _goal_clauses(text)
        end = 1
        while end < len(clauses) and re.match(r"^(?:再看|然后看|其次看|最后看|第二眼看|再读)", clauses[end][0]):
            end += 1
        if end == len(clauses):
            return ["视觉焦点：" + _tidy_prose_boundaries(text)]
        focal = "".join(original for _, original in clauses[:end]).rstrip(" ，,；;。")
        residual = "".join(original for _, original in clauses[end:]).strip(" ，,；;。")
        return ["视觉焦点：" + _tidy_prose_boundaries(focal),
                *(["补充画面要求：" + _tidy_prose_boundaries(residual)] if residual else [])]

    # Build other rows first: while proving exact literal omission, keep one
    # combined goal line so neither residual nor focal clauses are mistaken
    # for independently emitted field evidence.
    if literal_open:
        rows.append("创作原文（优先）："+goal)
    else:
        emit(goal_caption(goal), goal)
    if single_subject and projected is None and not scopes.get(single_subject):
        emit("取景尺度", literal_scale(fields.get("framing", {}).get("value")))
    from ..composition_plan import has_reading_order, format_composition_plan
    if not has_reading_order(scene):
        # A sole auto-kept figure has a visual centre, not an ordered
        # itinerary. Express the same attention node at its actual spatial
        # instruction. Manual/locked attention and multiple anchors retain
        # their independent ordering row.
        if (professional and auto_layout and projected is not None
                and "layout" not in locks and "visual_priority" not in locks
                and len(projected.get("anchors", [])) == 1 and len(priority) == 1 and spatial):
            anchor = projected["anchors"][0]
            label = anchor.get("label")
            if (anchor.get("subject") and anchor.get("keep", True) and label
                    and projected.get("attention") == [anchor["id"]]
                    and priority[0] == "观画顺序：" + label and spatial[0].startswith(label + "：")):
                spatial[0] = label + "为视觉中心，" + spatial[0].removeprefix(label + "：")
                priority = []
                omissions.append({**_trace("fields.layout.value.attention", "single_anchor_priority_joined_to_layout", [anchor["id"]]),
                                  "represented_by": ["layout"]})
        if compact and priority and ("layout" in locks or source_fields.get("visual_priority", {}).get("locked")):
            rows.extend("保持" + row for row in priority)
        else:
            rows.extend(priority)
    elif compact and priority and source_fields.get("visual_priority", {}).get("locked") and model.get("visual_priority") is None:
        first = projected["attention"][0]
        emit("保持第一阅读点", next(item["label"] for item in projected["anchors"] if item["id"] == first))
    scene_display = _plain_display("scene", fields, model)
    if compact and scene_display and type(fields.get("product", {}).get("value")) is str:
        product = model.get("product")
        if product:
            remaining = _remaining_goal(scene_display, product)
            if remaining != scene_display:
                omissions.append({"path": "fields.scene.value", "reason": "exact_product_already_rendered",
                                  "value": scene_display, "represented_by": ["product"]})
                scene_display = remaining
    emit(caption("scene", "场景"), scene_display)
    visible_anchors = projected.get("anchors", []) if projected is not None else []
    sole_kept_figure = (len(visible_anchors) == 1 and full_figure(visible_anchors[0])
                        and visible_anchors[0].get("keep", True))
    for path in ("product", "composition", "framing", "depth", "occlusion"):
        if model.get(path) is not None:
            label = {"depth":"空间层次"}.get(path, _MODEL_LABELS.get(path, labels[path]))
            raw = fields[path]["value"]
            if path == "framing":
                raw = project_global_framing(scene, names=single_names)
            value = (_framing_text(raw, scene, names=single_names) if path == "framing" and type(raw) is dict
                     else _plain_display(path, fields, model))
            if (compact and path=="framing" and path not in locks and photo_groups
                    and str(fields[path].get("source","")).startswith("shot:")
                    and isinstance(raw,str) and isinstance(value,str)):
                # The exact system-generated held-object framing suffix is
                # already expressed by the visible group in layout. Never
                # remove author phrasing, changed text, or a locked scope.
                from ..held_geometry import large_overhead
                suffix="；伞面上方及两侧保留空间，人物和整把伞均完整入画"
                if (any(large_overhead(group["members"][1:]) for group in photo_groups.values())
                        and raw.endswith(suffix) and value.endswith(suffix)):
                    value=value[:-len(suffix)]
                    omissions.append({"path":"fields.framing.value","reason":"generated_joint_geometry_already_rendered",
                                      "value":suffix,"represented_by":["layout"]})
                suffix="，为随身物件留足边距"
                if raw.removesuffix("；伞面上方及两侧保留空间，人物和整把伞均完整入画").endswith(suffix) and value.endswith(suffix):
                    value=value[:-len(suffix)]
                    omissions.append({"path":"fields.framing.value","reason":"generated_joint_geometry_already_rendered",
                                      "value":suffix,"represented_by":["layout"]})
            if (professional and auto_layout and path == "framing" and path not in locks
                    and str(fields[path].get("source", "")).startswith("shot:")
                    and value == "全身，从头到脚完整入画"
                    and sole_kept_figure and any("从头到脚入画" in item for item in spatial)):
                # After proven joint-geometry suffix elision, the kept
                # full figure still carries this generated protection. Keep the scene field and exact
                # placement witness, not redundant model phrasing.
                value = "全身"
                omissions.append({**_trace("fields.framing.value", "generated_full_capture_already_rendered", "从头到脚完整入画"),
                                  "represented_by": ["layout"]})
            if compact and path == "composition" and isinstance(raw, dict) and "plan" in raw:
                value = format_composition_plan(scene, raw, lambda item: _format_visual_value(item, path="composition"), compact=True,
                                                omissions=omissions)
            elif compact and path == "composition" and path not in projected_methods and isinstance(value, str) and isinstance(raw, str):
                from ..method_prompt_projection import compact_method_composition
                # Prove the source recipe against its unchanged field text;
                # presentation cleanup may otherwise alter an author's slot.
                method_text, metadata = compact_method_composition(raw, fields[path].get("source"))
                if metadata:
                    value = method_text if fields[path].get("locked") else _deduplicate_adjacent(method_text)
                    omissions.extend(_trace("fields.composition.value", "registered_scaffold_metadata", row)
                                     for row in metadata)
            if (semantic and professional and auto_layout and single_subject and path=="composition"
                    and path not in locks and "layout" not in locks and projected is not None):
                value=_fold_generated_full_composition(scene, projected, spatial, raw, value, model, omissions)
            if auto_layout and path == "depth" and single_subject and path not in locks and value:
                from ..scene_visual_effects import effect_value
                depth = fields.get("depth",{})
                if depth.get("source") == "default:atlas-quality-v1" and effect_value("depth",depth.get("value")):
                    import re
                    source_text = "；".join(str(compiled["scene"].get("goal","")) if path == "goal" else
                                           str(authored_fields.get(path,{}).get("value","")) for path in ("goal","scene","negative","composition"))
                    if not re.search(r"行人|人群|路人|游客|人来人往|群众|背景人物|其他人",source_text):
                        value = _join_clauses([value,"不额外添加背景行人，留白不堆无关装饰"])
            emit(caption(path, label), value)
    for key, label in SCENE_PRECISION_AXES.items():
        emit(caption(key, label), model.get(key))
    if compact:
        emit(caption("layout", "布局与保护"), *spatial)
        figures = [a for a in layout.get("anchors", []) if full_figure(a)] if layout else []
        if auto_layout and len(figures) == 1:
            from ..portrait_motion import anatomy_plan
            if anatomy := anatomy_plan(scene, figures[0]["box"][3]):
                emit("人体比例", anatomy["prose"])
    if layout is not None and "controls" in layout:
        emit(caption("layout", "构图与视线控制"), format_global_layout_controls(scene, compact=compact, subject_labels=names if compact else None))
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
    def actor_identity(identity, parts):
        title = actor_caption("人物", identity)
        visible = [f"{caption(person_path(identity, key), _SUBJECT_ATTRS[key])}：{parts[key]}"
                   for key in ("appearance", "hair", "clothing") if key in parts]
        visible.extend(_identity_text(scene, identity, single_subject=identity == single_subject, names=names if compact else None))
        if cast_label(scene, identity) and not compact:
            name = names[identity]
            if visible:
                title += f"（{name}）"
            elif parts or scene.get("production", {}).get("blocking", {}).get("actors", {}).get(identity):
                visible.append(f"称呼：{name}")
        emit(title, *visible)
        for key, label in {**APPEARANCE_AXES, **WARDROBE_AXES}.items():
            emit(caption(person_path(identity, key), actor_caption(label, identity)), parts.get(key))


    def actor_motion(identity, parts):
        motion_keys = [key for key in ("pose", "action", "interaction") if key in parts]
        blocking = _blocking_text(scene, identity, "action", names=blocking_names)
        # One local authored predicate needs no second generic caption.
        # Keep axis and lock captions when multiple facts or other actors
        # require ownership separation.
        simple_motion = (professional and identity == single_subject and len(motion_keys) == 1
                         and person_path(identity, motion_keys[0]) not in locks and not blocking)
        emit(actor_caption("动作与接触", identity),
             *(parts[key] if simple_motion else f"{caption(person_path(identity, key), _SUBJECT_ATTRS[key])}：{parts[key]}"
               for key in motion_keys), *blocking)
        for axis, label in BODY_MOTION_AXES.items():
            path = person_path(identity, axis)
            content = parts.get(axis)
            if (compact and axis == "head_pose" and content and path not in locks
                    and fields.get(path, {}).get("source") == "intent:literal"):
                # The parser's standalone turn records contain a nonvisual
                # uncertainty marker. A motion witness can append prose
                # after that record, so suffix stripping on the assembled
                # string misses the marker. Match the exact source prefix
                # and preserve every subsequent physical cue.
                raw = fields[path].get("value")
                marker = "；具体转向未指定"
                if professional and isinstance(raw, str) and raw.endswith(marker):
                    from ..portrait_motion import _HEAD_TURN
                    import re
                    literal = raw.removesuffix(marker)
                    if (re.fullmatch(_HEAD_TURN, literal)
                            and "具体转向未指定" not in compiled["scene"].get("goal", "")
                            and raw == authored_fields.get(path, {}).get("value")
                            and (content == raw or content.startswith(raw + "；"))):
                        content = literal + content[len(raw):]
                        omissions.append(_trace(f"fields.{path}.value", "parser_uncertainty_metadata",
                                                marker[1:]))
                else:
                    content = content.removesuffix(marker)
                model[path] = content  # Goal de-duplication checks the visible rendering.
            emit(caption(path, actor_caption(label, identity)), content)
        gaze = parts.get("gaze")
        gaze_path = person_path(identity, "gaze")
        if (compact and gaze and gaze_path not in locks
                and fields.get(gaze_path, {}).get("source") == "default:atlas-quality-v1"
                and "视线自然落在画外明确方向，不直视镜头" in gaze
                and gaze.startswith("看向画外")):
            gaze = gaze.replace("视线自然落在画外明确方向，不直视镜头", "不直视镜头")
            omissions.append(_trace(f"fields.{gaze_path}.value.description", "redundant_generated_gaze", "视线自然落在画外明确方向"))
        if gaze and gaze_path in locks:
            gaze = "保持指定视线：" + gaze
        emit(actor_caption("视线", identity), gaze, *_blocking_text(scene, identity, "gaze", names=blocking_names))
        for axis, label in FACE_MOTION_AXES.items():
            emit(caption(person_path(identity, axis), actor_caption(label, identity)), parts.get(axis))
        expression = parts.get("expression")
        if expression and person_path(identity, "expression") in locks:
            expression = "保持指定神情：" + expression
        emit(actor_caption("神情", identity), expression,
             *_blocking_text(scene, identity, "expression", names=blocking_names))
        emit(caption(person_path(identity, "physiology"), actor_caption("即时生理状态", identity)), parts.get("physiology"))

    def shared():
        emit(caption("interaction", "互动与接触"), model.get("interaction"))
        emit("共同持物", *describe_shared_holds(scene, names=blocking_names))
    if compact:
        for identity, parts in people.items():
            actor_identity(identity, parts)
            actor_motion(identity, parts)
        shared()
    else:
        for identity, parts in people.items():
            actor_identity(identity, parts)
        shared()
        for identity, parts in people.items():
            actor_motion(identity, parts)

    readable_labels = {"light":"光线", "palette":"配色", "material":"材质", "texture":"纹理",
                       "style":"风格与媒介", "aesthetics":"审美目标"}
    grouped = {"material": ("texture", "材质与纹理"), "style": ("aesthetics", "风格与审美")}
    merged: set[str] = set()
    # A direction bundle is a single treatment, not five unrelated author
    # commands. Combine only identical-source, fixed, unedited string rows.
    # Explicit locks and mixed sources stay separate; no style value is
    # rewritten or dropped, and each remains fixed in SceneSpec.
    direction_order = ("style", "palette", "grading", "aesthetics", "mood")
    style_source = fields.get("style", {}).get("source")
    direction_group = tuple(
        key for key in direction_order
        if professional and str(style_source).startswith("direction:")
        and fields.get(key, {}).get("source") == style_source
        and key in fixed and isinstance(model.get(key), str)
        and model[key] == fields[key].get("value") == fixed[key]
        and not fields[key].get("locked")
    )
    # Context-specific palette/lighting may replace only part of a bundle.
    # Keep that independent value separate rather than splitting unchanged
    # style/aesthetic constraints into redundant headings.
    if not {"style", "aesthetics"}.issubset(direction_group):
        direction_group = ()
    direction_start = next((key for key in _VISUAL_DETAIL_PATHS if key in direction_group), None)
    for path in _VISUAL_DETAIL_PATHS:
        if model.get(path) is None or path in merged:
            continue
        if path == direction_start:
            label = ("保持统一的色彩与成像" if {"palette", "grading"}.intersection(direction_group)
                     else "保持统一的风格与审美")
            emit(label, *(model[key] if key != "mood" else "画面氛围：" + model[key]
                          for key in direction_group), verbatim=True)
            merged.update(direction_group)
            continue
        display = _plain_display(path, fields, model)
        # The historic compact alias intentionally approximated one explicit
        # contrast phrase. In the new formatter only known automatic light
        # proposals may weaken exact contrast, never author/unknown prose.
        soft_light = (fields[path].get("source") == "default:atlas-quality-v1"
                      or str(fields[path].get("source", "")).startswith("shot:")
                      and str(fields[path].get("source", "")).endswith(":auto"))
        if (compact and path not in locks and path not in projected_methods
                and type(fields[path]["value"]) is str and (not semantic or path != "light" or soft_light)):
            display, replaced = concrete_visual_text(path, display)
            for piece in replaced:
                omissions.append(_trace(f"fields.{path}.value", "visible_design_projection", piece))
        if compact and path == "light":
            from ..lighting import format_light_compact
            from ..global_look_controls import format_look_controls
            raw, _ = split_look_controls("light", fields[path]["value"])
            if isinstance(raw, dict) and "lights" in raw:
                # Only synthetic titles added by _compact_light_names are proof
                # of direction equivalence. In particular, an author label
                # identical to generated text cannot establish equivalence.
                generated_ids = frozenset(
                    light["id"] for light in source_fields["light"]["value"]["lights"]
                    if "label" not in light and "azimuth_deg" in light
                ) if professional else frozenset()
                display = _join_clauses([format_light_compact(raw, subject_labels=subject_labels, visual_only=True,
                                                             generated_direction_ids=generated_ids),
                                        *format_look_controls("light", fields[path]["value"], fields)])
                if raw.get("checks"):
                    omissions.append(_trace("fields.light.value.checks", "review_metadata", raw["checks"]))
        if compact and path in grouped and path not in locks:
            other, label = grouped[path]
            # Combine adjacent visual prose, not distinct typed dictionaries or
            # separately locked scopes. No fuzzy or numeric text deletion.
            if (other not in locks and type(fields[path]["value"]) is str
                    and type(fields.get(other, {}).get("value")) is str and model.get(other) is not None):
                second = _plain_display(other, fields, model)
                if display and second:
                    second, replaced = (concrete_visual_text(other, second) if other not in projected_methods else (second, []))
                    for piece in replaced:
                        omissions.append(_trace(f"fields.{other}.value", "visible_design_projection", piece))
                    if path == "style":
                        second, dropped = dedup_style(display, second, professional=professional)
                        for piece in dropped:
                            omissions.append({**_trace(f"fields.{other}.value", "exact_style_already_rendered", piece),
                                              "represented_by": ["style"]})
                    emit(label, display, second)
                    merged.add(other)
                    continue
        emit(caption(path, readable_labels.get(path, labels[path])), display)
    for row in production.get("环境与造型", []):
        # The look contract already emits one typed scope per descriptive line.
        rows.append(row)
    technical = []
    optical_paths = {"camera.sensor", "camera.lens_mm", "camera.equivalent_focal_mm", "camera.aperture",
                     "camera.orientation", "camera.focus_distance_m", "camera.circle_of_confusion_mm"}
    if optics is not None:
        technical.extend(row["cue"] for row in optics["rows"])
    for path in _CAMERA_PATHS:
        if model.get(path) is None:
            continue
        if semantic and path in optical_paths:
            continue
        if (professional and path == "camera.angle" and optics is not None
                and model[path] in optics["required_literals"]):
            # The exact angle is emitted once under hard constraints, not
            # simultaneously as a softer technical line. The hard row still
            # proves literal goal projection on this same camera axis.
            continue
        if compact and path == "camera.circle_of_confusion_mm":
            omissions.append(_trace(f"fields.{path}.value", "optical_calculation_metadata", fields[path]["value"]))
            continue
        technical.append(f"{caption(path, _MODEL_LABELS.get(path, labels[path]))}：{model[path]}")
    from ..scene_context import nonphotographic_medium
    technical_label = "画面参数" if nonphotographic_medium(fields) else "拍摄参数"
    emit(technical_label, *technical, *production.get("成像意图", []))
    if not compact and layout is not None:
        emit("位置参数", model["layout"])
    light = source_fields.get("light", {}).get("value")
    if isinstance(light, dict) and "lights" in light:
        if compact:
            authored_light = authored_fields["light"]["value"]
            if "reference_light" in light and "reference_light" in authored_light:
                omissions.append(_trace("fields.light.value.reference_light", "lighting_balance_metadata", authored_light["reference_light"]))
            for index, source in _authored_rows(light["lights"], authored_light["lights"], by_id=True):
                for key in ("azimuth_deg", "elevation_deg", "distance_m", "size_m", "relative_ev"):
                    if key in source:
                        reason = "lighting_balance_metadata" if key == "relative_ev" else "lighting_setup_metadata"
                        exact_path = f"fields.light.value.lights.{index}.{key}"
                        omissions.append(_trace(exact_path, reason, source[key]))
                        if semantic_trace is not None:
                            semantic_trace.append({"path": exact_path, "value": source[key],
                                "source": authored_fields["light"].get("source"), "precision": "exact_internal",
                                "reason": reason, "locked": "light" in locks})
        else:
            emit("灯位参数", format_light_settings(split_look_controls("light", light)[0]))

    emit(caption("negative", "排除项"), model.get("negative"), verbatim=True)
    continuity = fields.get("continuity", {}).get("value")
    if compact:
        if type(continuity) is dict:
            # Original continuity locks remain in the receipt even when all
            # their visible values have been removed by frame projection.
            visible = {key: value for key, value in continuity.items() if key not in _CONTINUITY_LISTS}
            authored_continuity = authored_fields.get("continuity", {}).get("value", {})
            for key in _CONTINUITY_LISTS:
                if key in authored_continuity:
                    omissions.append(_trace(f"fields.continuity.value.{key}", "continuity_control_metadata", authored_continuity[key]))
            emit(caption("continuity", "连续性"), _format_visual_value(visible) if visible else None, verbatim=True)
        else:
            emit(caption("continuity", "连续性"), model.get("continuity"), verbatim=True)
    else:
        # Keep the historical layered output byte-for-byte compatible.
        constraints = {**model, "negative": None}
        if constraints.get("continuity") is not None and type(continuity) is dict:
            normalized = _without_empty_optional_lists(continuity, _CONTINUITY_LISTS)
            if normalized != continuity:
                constraints["continuity"] = _format_visual_value(_continuity_for_prompt(normalized)) or None
        tail = next((block["text"] for block in _prompt_blocks(
            sections, constraints, fields, scene_spec=scene,
        ) if block["id"] == "constraints"), None)
        emit("连续性与锁定", tail, verbatim=True)
    emit("参考编辑范围", *production.get("参考编辑范围", []))
    emit("交付要求", *production.get("输出要求", []), verbatim=True)
    exact: list[str] = []
    if semantic:
        # Put actual exact optical/hard geometry witnesses in the rendered
        # remainder before proving that a complete author compound repeats
        # existing fields. Otherwise "50mm平视自然光" is needlessly repeated.
        # Never equate a textual occurrence elsewhere (e.g. a sign
        # displaying "50mm") with an actual camera/geometry requirement.
        exact = list(dict.fromkeys([*required_geometry, *([] if optics is None else optics["required_literals"])]))
        emit("必须遵守的精确约束", *(x for x in exact if not literal_open or x not in goal), verbatim=True)
    goal_omissions = []
    if goal and not literal_open:
        # Project only after rows exist: invisible/not-rendered facts cannot
        # justify removal from the creative brief.
        rest = rows[1:] if rows and rows[0].startswith(("视觉焦点：", "补充画面要求：")) else rows
        reduced, goal_omissions = _literal_goal_projection(goal, fields, model, "\n".join(rest),
                                                          declared_fields=compiled["scene"]["fields"], professional=professional)
        if semantic and reduced and required_geometry:
            from ..prompt_goal import _exact_figure_goal_projection
            reduced, represented = _exact_figure_goal_projection(reduced, required_geometry, "\n".join(rest))
            goal_omissions.extend(represented)
        solo_anchors = [a for a in layout.get("anchors", []) if a.get("subject")] if layout else []
        if auto_layout and reduced and len(solo_anchors) == 1:
            # An exact, affirmative standalone source claim can be represented
            # once by the admitted layout. Never omit a range, connected clause,
            # question or unrelated numeric text.
            from ..prompt_goal import _goal_clauses
            from ..core.literal_text import _connected_clause_indices
            a = solo_anchors[0]
            height = a["box"][3]
            geometry_scene = {"goal": reduced}
            proven = set()
            rendered_rest = "\n".join(rest)
            if full_figure(a) and f"占画高{height*100:.4g}%" in rendered_rest:
                proven.update(c.text for c in figure_height_claims(geometry_scene)
                              if c.height is not None and abs(c.height-height) < 1e-8)
            elif a["role"] == "面部" and f"面部占画高{height*100:.4g}%" in rendered_rest:
                proven.update(text for _, text, lo, hi in face_claims(geometry_scene)
                              if lo == hi and abs(lo-height) < 1e-8)
            if proven:
                clauses = _goal_clauses(reduced)
                connected = _connected_clause_indices([clause for clause, _ in clauses])
                retained = []
                for i, (clause, original) in enumerate(clauses):
                    if (clause in proven and i not in connected
                            and not original.rstrip().endswith(("?", "？", "!", "！"))):
                        goal_omissions.append({"path":"goal","reason":"exact_literal_already_rendered",
                                               "value":clause,"represented_by":["layout"]})
                    else:
                        retained.append(original)
                reduced = "".join(retained).strip(" ，,；;。")
        if compact and reduced:
            reduced, extra_omissions = compact_goal(reduced, fields, model, "\n".join(rest), names, professional=professional)
            goal_omissions.extend(extra_omissions)
        if goal_omissions or brief_source:
            rows = quick_goal_rows(reduced) + rest
            omissions.extend(goal_omissions)
    return rows, omissions if compact else goal_omissions


def layered_prompt(compiled: Mapping[str, Any], *, compact: bool = False) -> dict[str, Any]:
    """Produce one semantic category per row without editing the full machine trace."""
    if not compiled.get("ok") or not isinstance(compiled.get("prompt"), str):
        return dict(compiled)
    rows, omissions = _rows(compiled, compact=compact)
    output = "\n".join(rows)
    from .director_projection import director_prompt_row

    if (row := director_prompt_row(compiled.get("director_plan"), output)):
        rows.append(row)
        output = "\n".join(rows)
    return {
        **compiled,
        "prompt": output,
        "prompt_style": "compact" if compact else "layered",
        "prompt_projection": {
            "version": 3 if compact else 1,
            "full_characters": len(compiled["prompt"]),
            "compact_characters": len(output),
            "omitted": omissions,
            "lines": rows,
        },
    }


def compact_prompt(compiled: Mapping[str, Any]) -> dict[str, Any]:
    """Compact visible language with exact controls retained as machine trace."""
    return layered_prompt(compiled, compact=True)
