"""Shared trace and model-facing scene formatting, independent of compiler orchestration."""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any
from collections.abc import Callable

from ..core.scene_types import PromptBlock, Section

from ..facial_controls import face_prompt_parts, without_covered_mouth_facts
from ..wardrobe_controls import format_garment_palette
from ..relations import has_structured_gaze as _has_structured_gaze
from ..core.literal_text import _join_clauses, _join_model_clauses, _remaining_goal, _tidy_prose_boundaries
from ..person_labels import actor_display_names, cast_label
from ..core.scene_contract import (
    _ALIAS_RE, _BLOCK_LABELS, _CAMERA_PATHS, _CONSTRAINT_PATHS, _DIMENSIONS,
    _KEY_LABELS, _MODEL_LABELS, _PROSE_KEYS, _SUBJECT_ATTRS, _SUBJECT_PROMPT_LABELS,
    _SUBJECT_RE, _TYPED_CAMERA_PATHS, _VISUAL_DETAIL_PATHS, _VISUAL_SCENE_PATHS,
    _active, _field_label,
)


def _format_value(value: Any) -> str:
    if type(value) is str:
        return value
    if type(value) is list:
        return "、".join(
            f"（{_format_value(item)}）" if type(item) in (dict, list) else _format_value(item)
            for item in value
        )
    if type(value) is dict:
        return _join_clauses([
            f"{_KEY_LABELS.get(key, key)}：{_format_value(value[key])}"
            if type(value[key]) not in (list, dict)
            else f"{_KEY_LABELS.get(key, key)}：（{_format_value(value[key])}）"
            for key in sorted(value, key=lambda key: (_PROSE_KEYS.get(key, len(_PROSE_KEYS)), key))
        ])
    if type(value) is bool:
        return "是" if value else "否"
    if value is None:
        return "未指定"
    return json.dumps(value, allow_nan=False)


# This vocabulary is deliberately limited to observed visual property keys.
# Unknown authored keys and every nonempty scalar value stay literal.
_VISUAL_PROPERTY_LABELS = {
    "clothing_detail": {"collar": "领口", "shoulders": "肩部", "buttons": "纽扣"},
    "pose": {"stance": "站姿"},
    "framing": {"shot": "景别", "shot_size": "景别"},
    "camera.angle": {"vertical": "垂直机位", "horizontal": "水平方位"},
    "composition": {"arrangement": "布局方式"},
}

def _format_visual_value(value: Any, *, path: str = "") -> str:
    """Render nonempty authored visual properties without absent-value tokens.

    This is presentation only: None, empty text and recursively empty
    containers supply no visible fact. False, 0, unknown nonempty properties,
    literal quotations and every original source value are preserved.
    """
    if value is None:
        return ""
    if type(value) is str:
        return value if value.strip() else ""
    if type(value) is list:
        parts = []
        for item in value:
            if text := _format_visual_value(item, path=path):
                parts.append(f"（{text}）" if type(item) in (dict, list) else text)
        return "、".join(parts)
    if type(value) is dict:
        parts = []
        axis = path.rsplit(".", 1)[1] if _SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path) else path
        labels = _VISUAL_PROPERTY_LABELS.get(axis, {})
        for key in sorted(value, key=lambda key: (_PROSE_KEYS.get(key, len(_PROSE_KEYS)), key)):
            if text := _format_visual_value(value[key], path=path):
                label = labels.get(key, _KEY_LABELS.get(key, key))
                parts.append(f"{label}：（{text}）" if type(value[key]) in (list, dict) else f"{label}：{text}")
        return _join_model_clauses(parts)
    return _format_value(value)


def _continuity_for_prompt(value: Any) -> Any:
    if type(value) is not dict:
        return value
    return {
        key: [_field_label(path) for path in item]
        if key in ("locked_fields", "varied_fields")
        else item
        for key, item in value.items()
    }


def _format_gaze_projection(path: str, raw: Any, projection: Any) -> str | None:
    if projection is None:
        return None
    if type(raw) is not dict or type(projection) is not dict:
        return _format_visual_value(projection)
    if path.endswith(".gaze") and "target" in raw:
        key = next(iter(projection), "")
        if key.endswith("视线目标") and key not in raw:
            other = {name: item for name, item in projection.items() if name != key}
            description = other.pop("description", None)
            parts = [f"看向{projection[key]}"]
            if description:
                parts.append(description)
            if other:
                parts.append(_format_visual_value(other))
            return _join_model_clauses(parts)
    elif path == "interaction" and "gaze_targets" in raw:
        key = next((name for name in projection if name not in raw and name.endswith("视线关系")), None)
        if key is not None:
            other = {name: item for name, item in projection.items() if name != key}
            return _join_model_clauses([_format_visual_value(other), projection[key]])
    return _format_visual_value(projection)


_FRAME_COLOR_LANGUAGE = {
    "black_and_white": "全幅黑白，不加局部色",
    "grayscale": "全幅只用灰阶",
    "full_color": "全幅保留彩色",
}
_FRAME_MEDIUM_LANGUAGE = {
    "photography": "整幅呈现为摄影作品",
    "illustration": "整幅呈现为插画",
    "3d": "整幅呈现为三维渲染",
}


def _format_global_visual_modes(path: str, value: Any,
                                formatter: Callable[[Any], str] = _format_value) -> str:
    if not isinstance(value, dict) or value.get("scope") != "whole_frame":
        return formatter(value)
    translated = []
    for key, labels, axes in (
        ("color_mode", _FRAME_COLOR_LANGUAGE, {"style", "palette"}),
        ("render_medium", _FRAME_MEDIUM_LANGUAGE, {"style", "aesthetics", "post"}),
    ):
        mode = value.get(key)
        if path in axes and isinstance(mode, str) and mode in labels:
            translated.append((key, labels[mode]))
    if not translated:
        return formatter(value)
    kept = {key: item for key, item in value.items() if key not in {k for k, _ in translated} | {"scope"}}
    return _join_clauses([label for _, label in translated] + ([formatted] if (formatted := formatter(kept)) else []))


def _sections(scene: Mapping[str, Any], *, subject_labels: dict[str, str] | None = None) -> tuple[list[Section], dict[str, str | None]]:
    """Keep one trace row per active input; normalize only model-facing representations."""
    from ..action_stages import field_stage_text, frame_stage_text, has_field_stage
    from ..global_layout_controls import layout_for_global_prompt, project_global_framing
    from ..global_look_controls import format_look_controls, split_look_controls
    from ..global_scene_controls import format_global_scene, split_scene_controls

    fields = scene["fields"]
    result: list[Section] = []
    model_text: dict[str, str | None] = {}
    identities = sorted({match[1] for path in fields if (match := _SUBJECT_RE.fullmatch(path))})
    gaze_handler = None
    object_labels = {}
    display_labels = {}
    object_aliases = {}
    if _has_structured_gaze(fields) or subject_labels is not None:
        from ..relations import gaze_object_labels, gaze_object_display_labels, gaze_object_aliases, prepare_gaze_prompt_value

        gaze_handler = prepare_gaze_prompt_value
        object_labels = gaze_object_labels(scene)
        display_labels = gaze_object_display_labels(scene)
        object_aliases = gaze_object_aliases(scene)
    gaze_subjects = set(identities)
    if any(_ALIAS_RE.fullmatch(path) for path in fields):
        gaze_subjects.add("main")

    def append(path: str, label: str) -> None:
        item = fields.get(path)
        if path != "goal" and not _active(item):
            return
        value = scene["goal"] if path == "goal" else item["value"]
        supplements = []
        visual: str | None = None

        def visible_value(item: Any) -> str:
            return _format_visual_value(item, path=path)

        if path != "goal":
            original = value
            value, _ = split_look_controls(path, value)
            value, _ = split_scene_controls(path, value)
            duty_objects = {key:row["label"] for key,row in scene.get("production",{}).get("blocking",{}).get("objects",{}).items()}
            supplements = format_look_controls(path, original, fields, object_labels=duty_objects) + format_global_scene(
                path, original, fields, object_labels=duty_objects)
            if path=="palette":
                from ..palette_relations import split_palette_relations,format_palette_relations
                value,_=split_palette_relations(value)
                supplements+=format_palette_relations(dict(scene),original)
        if path.endswith((".action", ".pose", ".expression", ".hand_gesture", ".head_pose")):
            from ..portrait_motion import shot_cue
            if cue := shot_cue(path, value, scene):
                supplements.append(cue)
        if path == "composition":
            from ..shot_language import method_for_frame
            if method := method_for_frame(fields,goal=scene.get("goal")):
                supplements.append(method["instruction"])
        if path == "light":
            from ..shot_language import light_detail
            if detail := light_detail(fields):
                supplements.append(detail)
        if path == "goal":
            focus = frame_stage_text(scene)
            text = _join_clauses([value, focus]) if focus else _format_value(value)
        elif has_field_stage(path, value):
            visible = {key: item for key, item in value.items() if key != "action_stage"}
            description = visible.pop("description", None)
            parts = [description] if isinstance(description, str) and description.strip() else []
            if description is not None and not isinstance(description, str):
                visible["description"] = description
            if visible:
                parts.append(_format_value(visible))
            cue = field_stage_text(scene, path, value["action_stage"])
            text = _join_clauses(parts + ([cue] if cue else []))
            visual = _join_model_clauses(([description] if isinstance(description, str) and description.strip() else [])
                                         + [visible_value(visible)] + ([cue] if cue else []))
            if not text:
                return  # This exact phase is already projected by the active action row.
        elif (_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path)) and (
            facial := face_prompt_parts(path.rsplit(".", 1)[1], value, item.get("source", ""))
        ) is not None:
            phrases, other = facial
            axis=path.rsplit(".",1)[1]
            if axis in ("brow_expression","cheek_expression","jaw_expression"):
                from ..method_parameter_receipts import trusted_method_render
                from ..local_facial_controls import method_local_value
                if receipt := trusted_method_render(dict(scene),path):
                    replay,_=receipt
                    if method_local_value(replay)==value:
                        # The original method recipe already expresses this
                        # exact typed state plus its finer local evidence.
                        phrases,other=[replay["instruction"]],{}
            text = _join_clauses(phrases + ([_format_value(other)] if other else []))
            # The actual visible scene contains its canonical mouth entry. Keep
            # complete trace prose but do not emit duplicate typed mouth facts.
            if path.endswith('.expression'):
                from ..expression_families import without_covered_local_facts
                prefix=path.rsplit('.',1)[0]+'.'
                local={axis:fields[prefix+axis]['value'] for axis in
                       ('brow_expression','cheek_expression','jaw_expression')
                       if _active(fields.get(prefix+axis))}
                reduced=without_covered_local_facts(value,item.get('source',''),local)
                mouth=fields.get(prefix+'mouth_expression')
                if _active(mouth):
                    reduced=without_covered_mouth_facts(reduced,mouth.get('value'))
                if reduced!=value:
                    reduced_facial=face_prompt_parts('expression',reduced,item.get('source',''))
                    if reduced_facial is not None:
                        phrases,other=reduced_facial
                    elif isinstance(reduced,dict):
                        phrases,other=[],reduced
                    else:
                        phrases,other=([reduced] if isinstance(reduced,str) and reduced else []),{}
            visual = _join_model_clauses(phrases + [visible_value(other)])
        elif (_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path)) and path.endswith(".physiology"):
            from ..physiology import format_physiology

            text = format_physiology(value)
        elif (_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path)) and path.endswith(".garment_palette"):
            text = format_garment_palette(value, fields)
            from ..wardrobe_precision_vocabulary import default_palette_projection
            from ..visual_locks import direct_lock_owner
            visual = None if direct_lock_owner(dict(scene),path) else default_palette_projection(item,fields)
        elif path == "composition" and isinstance(value, dict) and "plan" in value:
            from ..composition_plan import format_composition_plan
            text = format_composition_plan(scene, value, _format_value)
            visual = format_composition_plan(scene, value, visible_value)
        elif path == "visual_priority":
            from ..frame_coordination import priority_anchor
            from ..global_layout_controls import _structure
            _, _, known, _, _, _ = _structure(scene)
            focus = priority_anchor(value, known)
            text = known[focus]["label"] if isinstance(value, dict) and focus in known else _format_value(value)
            visual = known[focus]["label"] if isinstance(value, dict) and focus in known else visible_value(value)
        elif path == "layout":
            from ..layout import format_layout

            from ..composition_plan import has_reading_order
            projected = layout_for_global_prompt(scene)
            if has_reading_order(scene):
                projected = {**projected, "attention": []}
            text = format_layout(projected) if projected.get("anchors") else ""
        elif path == "framing":
            projected_framing = project_global_framing(scene)
            text = _format_global_visual_modes(path, projected_framing)
            visual = _format_global_visual_modes(path, projected_framing, visible_value)
        elif path in _TYPED_CAMERA_PATHS:
            from ..optics import format_camera_field

            text = format_camera_field(path, value)
        elif path == "light" and type(value) is dict and "lights" in value:
            from ..lighting import format_light

            text = format_light(value)
        elif path == "grading" and isinstance(value, dict) and "camera_look" in value:
            from ..camera_look import format_camera_look

            look = format_camera_look(dict(scene), value)
            grain = {"grain": value["grain"]} if "grain" in value else {}
            text = _join_clauses([look, *([_format_value(grain)] if grain else [])])
            visual = _join_model_clauses([look, visible_value(grain)])
        elif supplements and (value is None or value == {}):
            text = ""
        else:
            text = _format_global_visual_modes(path, value)
            visual = _format_global_visual_modes(path, value, visible_value)
        if path == "camera.lens_mm":
            text += " mm"
            if visual:
                visual += " mm"
        elif path == "camera.aperture":
            text = "f/" + text
            if visual:
                visual = "f/" + visual
        text = _join_clauses([part for part in (text, *supplements) if part])
        visual_text = text if visual is None else _join_model_clauses([visual, *supplements])
        if path != "goal" and isinstance(value,str):
            from ..adaptive_bindings import project_registered_binding_text
            projected = project_registered_binding_text(dict(scene),path,value,item.get("source"))
            if projected != value:
                visual_text = _join_model_clauses([visible_value(projected), *supplements])
        result.append({"path": path, "label": label, "text": text})

        if path == "light" and type(value) is dict and "lights" in value:
            from ..lighting import format_light_visual

            model_text[path] = _join_clauses([part for part in (format_light_visual(value), *supplements) if part])
        elif path == "visual_priority":
            from ..frame_coordination import priority_anchor
            from ..global_layout_controls import _structure
            _, layout, known, _, _, _ = _structure(scene)
            order = layout.get("attention", [])
            focus = priority_anchor(value, known)
            # Suppress only a literal alias (no other authored wording).
            exact = focus in known and (value == {"anchor":focus} or value == {"anchor":"anchor:"+focus}
                    or value in (known[focus]["label"], "anchor:"+focus))
            model_text[path] = None if exact and order and focus == order[0] else visual_text or None
        elif path == "continuity":
            model_text[path] = _format_visual_value(_continuity_for_prompt(value)) or None
        elif gaze_handler is not None and (path == "interaction" or path.endswith(".gaze")):
            prepared = gaze_handler(path, value, fields, gaze_subjects, object_labels, subject_labels, display_labels, object_aliases)
            model_text[path] = _format_gaze_projection(path, value, prepared)
        else:
            model_text[path] = visual_text or None

    for path in _VISUAL_SCENE_PATHS:
        append(path, _field_label(path))
    append("interaction", _DIMENSIONS["interaction"])
    for identity in identities:
        for attr, label in _SUBJECT_ATTRS.items():
            append(f"subjects.{identity}.{attr}", f"主体 {identity} · {label}")
    for attr, label in _SUBJECT_ATTRS.items():
        append(f"character.{attr}", f"主体 · {label}")
    for path in (*_VISUAL_DETAIL_PATHS, *_CAMERA_PATHS, "layout", *_CONSTRAINT_PATHS):
        append(path, _field_label(path))
    return result, model_text


def _layout_preview(layout: dict, *, needs_position: bool) -> str:
    """Summarize a few visible anchors; preserve every exact box in the parameter block."""
    anchors = layout["anchors"]
    retained = [item for item in anchors if item.get("keep", True)]
    attention = layout.get("attention", [])
    by_id = {item["id"]: item for item in anchors}
    shown = [by_id[key] for key in attention if key in by_id] or retained or anchors
    names = []
    for item in shown[:3]:
        label = " ".join(item["label"].split())
        label = label if len(label) <= 16 else label[:15] + "…"
        if needs_position:
            x, y, width, height = item["box"]
            center_x, center_y = x + width / 2, y + height / 2
            horizontal = "左" if center_x < 1/3 else "右" if center_x > 2/3 else "中"
            vertical = "上" if center_y < 1/3 else "下" if center_y > 2/3 else "中"
            position = "中央" if horizontal == vertical == "中" else vertical + horizontal
            label = f"{label}（{position}）"
        names.append(label)
    overflow = f"等 {len(shown)} 处" if len(shown) > len(names) else ""
    prefix = "观画顺序" if attention else "关键入画" if retained else "位置要点"
    connector = " → " if attention else "、"
    return f"{prefix}：{connector.join(names)}{overflow}"


def _prompt_blocks(
    sections: list[Section],
    model_text: dict[str, str | None],
    fields: dict,
    *, scene_spec: dict | None = None,
) -> list[PromptBlock]:
    blocks: list[PromptBlock] = []
    by_path = {section["path"]: section for section in sections}

    def block(block_id: str, paths: list[str], parts: list[str], separator: str = "；") -> None:
        if parts:
            blocks.append({
                "id": block_id, "label": _BLOCK_LABELS[block_id],
                "text": _tidy_prose_boundaries(_join_model_clauses(parts, separator)), "paths": paths,
            })

    def labeled(paths: tuple[str, ...]) -> tuple[list[str], list[str]]:
        present = [path for path in paths if path in by_path]
        parts = []
        for path in present:
            text = model_text[path]
            if text is not None:
                label = _MODEL_LABELS.get(path, by_path[path]["label"])
                parts.append(f"{label}：{text}")
        return present, parts

    # Keep raw trace order stable while the model sees the scene before direction.
    paths = [path for path in _VISUAL_SCENE_PATHS if path in by_path]
    _, details = labeled(_VISUAL_SCENE_PATHS[2:])
    scene = model_text.get("scene")
    goal = model_text.get("goal")
    if goal is not None and scene is not None and type(fields["scene"]["value"]) is str:
        goal = _remaining_goal(goal, scene)
    parts = ([scene] if scene is not None else []) + ([f"方向：{goal}"] if goal else []) + details
    if "layout" in by_path:
        from ..global_layout_controls import format_global_layout_controls, layout_for_global_prompt

        owned_scene = scene_spec if scene_spec is not None else {"fields": fields}
        projected = layout_for_global_prompt(owned_scene)
        from ..composition_plan import has_reading_order
        if projected.get("anchors") and not has_reading_order(owned_scene):
            parts.append(_layout_preview(projected, needs_position="composition" not in by_path))
        controls_text = format_global_layout_controls(owned_scene)
        if controls_text:
            parts.append(controls_text)
            paths.append("layout")
    block("visual_scene", paths, parts)

    by_subject: dict[str, list[str]] = {}
    seen_subject_paths = []
    subject_body = []
    if "interaction" in by_path:
        seen_subject_paths.append("interaction")
        if model_text["interaction"] is not None:
            subject_body.append(f"关系：{model_text['interaction']}")
    for path in by_path:
        match = _SUBJECT_RE.fullmatch(path)
        alias = _ALIAS_RE.fullmatch(path)
        if not (match or alias):
            continue
        if match is not None:
            identity, attr = match[1], match[2]
        else:
            assert alias is not None
            identity, attr = "主体", alias[1]
        seen_subject_paths.append(path)
        text = model_text[path]
        if text is not None:
            label = _SUBJECT_PROMPT_LABELS.get(attr)
            by_subject.setdefault(identity, []).append(f"{label}：{text}" if label else text)
    person_scene = scene_spec if scene_spec is not None else {"fields": fields}
    names = actor_display_names(person_scene)
    for identity, details in by_subject.items():
        actor = "main" if identity == "主体" else identity
        name = names.get(actor)
        heading = f"{identity}（{name}）" if name and cast_label(person_scene, actor) else identity
        subject_body.append(f"{heading}：{_join_model_clauses(details)}")
    block("subjects", seen_subject_paths, subject_body, "。")

    paths, parts = labeled(_VISUAL_DETAIL_PATHS)
    block("visual_details", paths, parts)
    paths, parts = labeled(_CAMERA_PATHS)
    if "layout" in by_path and (detail := model_text.get("layout")):
        paths.append("layout")
        parts = [f"{_join_clauses(parts)}\n位置参数：{detail}"] if parts else [detail]
    light_value = fields.get("light", {}).get("value")
    if "light" in by_path and type(light_value) is dict and "lights" in light_value:
        from ..global_look_controls import split_look_controls
        from ..lighting import format_light_settings

        settings = format_light_settings(split_look_controls("light", light_value)[0])
        if settings:
            parts = [f"{_join_clauses(parts)}\n灯位参数：{settings}"] if parts else [f"灯位参数：{settings}"]
    block("camera", paths, parts)

    paths, parts = labeled(_CONSTRAINT_PATHS)
    continuity = fields.get("continuity")
    represented_locks = set()
    if continuity is not None and _active(continuity) and type(continuity["value"]) is dict:
        represented_locks.update(continuity["value"].get("locked_fields", []))
    fixed = [
        _field_label(path) for path in by_path
        if fields.get(path, {}).get("locked") and path not in represented_locks
    ]
    if fixed:
        parts.append(f"保持不变：{'、'.join(fixed)}")
    block("constraints", paths, parts)
    return blocks


_PRODUCTION_BLOCKS = {
    "visual_scene": ("镜头状态",),
    "subjects": ("人物设定", "动作与接触"),
    "visual_details": ("环境与造型",),
    "camera": ("成像意图",),
    "constraints": ("参考编辑范围", "输出要求"),
}


def _assembled_prompt(blocks: list[PromptBlock], production_text: dict[str, list[str]]) -> str | None:
    if not blocks:
        return None
    ordered = {block["id"]: f"{block['label']}：{block['text']}" for block in blocks}
    lines = []
    for block in _BLOCK_LABELS:
        if block in ordered:
            lines.append(ordered[block])
        for title in _PRODUCTION_BLOCKS.get(block, ()):
            if production_text.get(title):
                lines.append(f"{title}：{_join_model_clauses(production_text[title])}")
    return "\n".join(lines)
