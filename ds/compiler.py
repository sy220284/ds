"""Validate and compile a local SceneSpec without guessing omitted details."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator
from typing import Any

from .appearance_controls import APPEARANCE_AXES
from .person_defaults import AGE, GENDER, HAIR, discard_default_hair, preset_fields
from .body_motion import BODY_MOTION_AXES
from .wardrobe_controls import WARDROBE_AXES, format_garment_palette, garment_palette_problem
from .scene_precision import SCENE_PRECISION_AXES, VISUAL_REFERENCE_AXES
from .facial_controls import FACE_MOTION_AXES, face_prompt_parts, face_value_problem

__all__ = ["compile_scene", "scene_schema", "validate_scene"]

_ACTIVE = ("specified", "inherited", "variable")
_STATUSES = (*_ACTIVE, "unknown", "not_applicable")
_PROFILES = ("portrait", "scene", "product")
_REQUIRED_TOP_KEYS = ("schema_version", "goal", "profile", "fields")
_TOP_KEYS = (*_REQUIRED_TOP_KEYS, "refs", "coherence", "production", "provenance", "detail_level")
_REF_ROLES = ("identity", "clothing", "composition", "light", "style", "material", "pose", "other",
              "body", "hair", "expression", "scene", "camera", "edit_base")
_ENTRY_KEYS = ("value", "status", "source", "locked")

# Insertion order is the presentation order, not a dependency on input order.
_SUBJECT_ATTRS = {
    "appearance": "外貌",
    **APPEARANCE_AXES,
    "hair": "发型",
    "clothing": "服装",
    **WARDROBE_AXES,
    "pose": "姿态与重心",
    **BODY_MOTION_AXES,
    "action": "动作",
    "expression": "神态",
    **FACE_MOTION_AXES,
    "physiology": "即时生理状态",
    "smile": "笑容",
    "gaze": "视线",
    "interaction": "交互动作",
}
_REQUIRED_SUBJECT_ATTRS = {"appearance": False, "hair": True, "clothing": True, "pose": True, "expression": True, "gaze": True}
_OPTIONAL_SUBJECT_ATTRS = ("action", "smile", "physiology", *APPEARANCE_AXES, *FACE_MOTION_AXES, *BODY_MOTION_AXES, *WARDROBE_AXES)
_EARLY = {
    "product": "物品",
    "scene": "场景",
}
_DIMENSIONS = {
    "interaction": "主体关系",
    "continuity": "连续性",
    "composition": "构图与动线",
    **SCENE_PRECISION_AXES,
    "framing": "景别与裁切",
    "aspect_ratio": "画幅",
    "camera.angle": "机位角度",
    "camera.lens_mm": "焦距",
    "camera.distance": "拍摄距离",
    "camera.aperture": "光圈",
    "camera.sensor": "感光面尺寸",
    "camera.focus_distance_m": "实际对焦距离",
    "camera.orientation": "偏航、俯仰与横滚",
    "camera.circle_of_confusion_mm": "容许弥散圈",
    "depth": "空间层次",
    "occlusion": "遮挡关系",
    "focus": "对焦与景深",
    "layout": "构图锚点",
    "motion": "快门与动感",
    "light": "光线",
    "palette": "配色",
    **VISUAL_REFERENCE_AXES,
    "material": "材质",
    "texture": "表面质感",
    "style": "表现风格",
    "aesthetics": "审美目标",
    "mood": "情绪基调",
    "grading": "影调与调色",
    "post": "合成与后期",
    "negative": "排除项",
}
_BASE_REQUIRED = {
    "scene": False,
    "composition": False,
    "framing": False,
    "aspect_ratio": False,
    "palette": False,
    "style": False,
    "light": False,
    "aesthetics": True,
    "material": True,
    "texture": True,
    "camera.lens_mm": True,
    "camera.angle": True,
}
_CORE_REQUIRED = {key: False for key in ("scene", "composition", "framing", "aspect_ratio", "style")}
_COMMON_PATHS = {**_EARLY, **_DIMENSIONS}
_VISUAL_SCENE_PATHS = (
    "goal", "scene", "product", "composition", "depth", "occlusion", "framing", *SCENE_PRECISION_AXES,
)
_VISUAL_DETAIL_PATHS = (
    "light", "palette", *VISUAL_REFERENCE_AXES, "material", "texture", "style", "aesthetics", "mood", "grading", "focus", "motion", "post",
)
_TYPED_CAMERA_PATHS = ("camera.sensor", "camera.focus_distance_m", "camera.orientation", "camera.circle_of_confusion_mm")
_CAMERA_PATHS = ("aspect_ratio", "camera.angle", "camera.lens_mm", "camera.distance", "camera.aperture", *_TYPED_CAMERA_PATHS)
_CONSTRAINT_PATHS = ("negative", "continuity")
_BLOCK_LABELS = {
    "visual_scene": "画面",
    "subjects": "人物",
    "visual_details": "光色与质感",
    "camera": "拍摄参数",
    "constraints": "限制",
}
_MODEL_LABELS = {
    "composition": "构图",
    "depth": "空间",
    "negative": "排除",
    "camera.angle": "机位",
}
_PROSE_KEYS = {
    key: index for index, key in enumerate((
        "description", "tone", "tonal_scale", "black_point", "white_point", "colour_treatment", "grain",
        "foreground", "midground", "background", "direction", "quality",
        "intensity", "position", "participants", "visible", "excluded", "locked_fields", "varied_fields",
    ))
}
_SUBJECT_PROMPT_LABELS = {
    **APPEARANCE_AXES,
    **FACE_MOTION_AXES,
    "physiology": "即时生理状态",
    **BODY_MOTION_AXES,
    **WARDROBE_AXES,
    "clothing": "服装", "pose": "姿态与重心", "action": "动作",
    "expression": "神态", "smile": "笑容", "gaze": "视线", "interaction": "交互",
}
_SUBJECT_ID = r"[a-z0-9][a-z0-9_-]{0,47}"
_SUBJECT_RE = re.compile(rf"subjects\.({_SUBJECT_ID})\.({'|'.join(_SUBJECT_ATTRS)})")
_ALIAS_RE = re.compile(rf"character\.({'|'.join(_SUBJECT_ATTRS)})")
_ASPECT_RE = re.compile(r"[1-9][0-9]{0,5}:[1-9][0-9]{0,5}")
# 画幅数值上限：每边像素单位与宽高比的合理边界，格式合法但数值荒谬时拒绝。
_ASPECT_MAX_SIDE = 10000
_ASPECT_MAX_RATIO = 100
_KEY_LABELS = {
    "description": "画面描述",
    "tone": "读感",
    "tonal_scale": "整体影调",
    "black_point": "黑位",
    "white_point": "白位",
    "colour_treatment": "色彩处理",
    "grain": "颗粒",
    "direction": "方向",
    "quality": "光质",
    "participants": "主体",
    "intensity": "强度",
    "position": "位置",
    "foreground": "前景",
    "midground": "中景",
    "background": "背景",
    "visible": "需入画",
    "excluded": "需出画",
    "locked_fields": "固定字段",
    "varied_fields": "变化字段",
}


def scene_schema() -> dict[str, Any]:
    """Return the SceneSpec v1 machine-readable contract used by the CLI."""
    from .coherence import coherence_schema
    from .composition_plan import composition_plan_schema
    from .frame_visibility import visibility_schema
    from .production import production_schema

    from .physiology import physiology_schema
    from .global_layout_controls import global_layout_controls_schema
    from .global_look_controls import global_look_controls_schema
    from .global_scene_controls import global_scene_controls_schema

    return {
        "schema_version": 1,
        "top_level_keys": list(_TOP_KEYS),
        "required_top_level_keys": list(_REQUIRED_TOP_KEYS),
        "refs": {
            "type": "array",
            "required_record_keys": ["id", "role"],
            "optional_record_keys": ["subject", "path", "note"],
            "roles": list(_REF_ROLES),
            "id_unique": True,
            "prompt": False,
            "dereferenced": False,
        },
        "coherence": {**coherence_schema(), "prompt": False},
        "production": production_schema(),
        "delivery": {
            "strict": True,
            "requires_explicit_product_identity": True,
            "validates_reference_subjects": True,
        },
        "profiles": list(_PROFILES),
        "detail_levels": {"core": "Only composition-critical inputs; authored optional values are preserved and validated", "professional": "Original full explicit coverage (default)"},
        "provenance": {"original_goal": "Original request retained on revision; never rendered", "goal_review": "Exact prior palette fragments awaiting explicit goal correction"},
        # Only `draft` uses this placeholder policy when no subjects are supplied.
        # A supplied SceneSpec is never rewritten by validation or compilation.
        "draft_subject_defaults": {"portrait": ["a"], "scene": [], "product": []},
        "person_defaults": {"age": AGE, "gender": GENDER, "hair": HAIR,
                            "policy": "omitted fields only; preserve explicit values, unknown and not_applicable"},
        "field_entry": {
            "keys": list(_ENTRY_KEYS),
            "active_statuses": list(_ACTIVE),
            "inactive_statuses": ["unknown", "not_applicable"],
            "lockable_statuses": ["specified", "inherited"],
            "renderable_value": "nonempty UTF-8 JSON value",
        },
        "dimensions": dict(_COMMON_PATHS),
        "composition_plan": composition_plan_schema(),
        "global_controls": {
            "layout": global_layout_controls_schema(),
            "look": global_look_controls_schema(),
            "scene": global_scene_controls_schema(),
        },
        "required": {
            "core": sorted(_CORE_REQUIRED),
            "conditional_camera": "Confirmed nonphotographic media do not require lens or camera angle; supplied camera values remain validated",
            "all_profiles": {
                "with_value": sorted(path for path, na in _BASE_REQUIRED.items() if not na),
                "or_not_applicable": sorted(path for path, na in _BASE_REQUIRED.items() if na),
            },
            "product_with_value": ["material", "texture"],
            "portrait_min_subjects": 1,
            "each_declared_subject_with_value": [
                attr for attr, allow_na in _REQUIRED_SUBJECT_ATTRS.items() if not allow_na
            ],
            "each_declared_subject_or_not_applicable": [
                attr for attr, allow_na in _REQUIRED_SUBJECT_ATTRS.items() if allow_na
            ],
            "multiple_subjects": "interaction or an interaction entry for each subject",
            "expression_alternative": "If general expression is absent, any active authored facial motion axis can stand in for it.",
        },
        "subject_path_pattern": rf"^{_SUBJECT_RE.pattern}$",
        "single_subject_alias_pattern": rf"^{_ALIAS_RE.pattern}$",
        "subject_attributes": dict(_SUBJECT_ATTRS),
        "optional_subject_attributes": list(_OPTIONAL_SUBJECT_ATTRS),
        "physiology": physiology_schema(),
        "frame_visibility": visibility_schema(),
        "special_value_types": {
            "aspect_ratio": rf"^{_ASPECT_RE.pattern}$",
            "camera.lens_mm": "positive JSON number in mm",
            "camera.aperture": "positive JSON f-number",
            "camera.sensor": "{width_mm,height_mm,name?}; explicit active area in mm",
            "camera.focus_distance_m": "positive number in metres, distinct from focal length",
            "camera.orientation": "{yaw_deg?,pitch_deg?,roll_deg?}; camera orientation, not subject gaze",
            "camera.circle_of_confusion_mm": "positive optional criterion in mm",
            "light": "legacy visible description, or typed rig with lights and optional reference_light",
            "subjects.*.eyelids": "visible prose or {state?: open|half_open|closed|blinking, description?: text}",
            "subjects.*.mouth_expression": "visible prose or {state?: closed|pressed|parted|smile, teeth_visible?: bool, description?: text}",
            "subjects.*.garment_palette": "garment-only {colors:[{color,region,hex?,percent?,role?}],description?}; supplied percentages sum to 100",
            "subjects.*.expression": "visible prose or {description?, lids?: eyelid state, mouth?: mouth state, teeth_visible?: bool}",
            "mood": "visible emotional reading and evidence; free text or {tone,description?,intensity?}",
            "grading": "visible tonal and colour response; free text or {tonal_scale?,black_point?,white_point?,colour_treatment?,grain?,description?}",
        },
        "prompt_block_order": list(_BLOCK_LABELS),
        "layout": {
            "field": "layout",
            "coordinates": "0–1 box [x, y, w, h], x increases rightward, y downward",
            "anchors": "array of {id,label,role,box,keep?,layer?,subject?}",
            "safe": "optional {left,right,top,bottom} insets",
            "reserved": "optional array of {id,label,box} clear areas",
        },
        "structured_rules": {
            "interaction.participants": "array of distinct, declared subject IDs; accompany with visible action",
            "interaction.gaze_targets": "map from declared subject ID to an exact gaze target",
            "subject.gaze": "optional {target,description?}; subject:<id> references a person; camera:lens (or 镜头) identifies the lens",
            "framing": "visible and excluded identifiers must not intersect",
            "continuity": (
                "locked_fields must reference entries with locked=true; varied_fields must reference "
                "unlocked variable entries; the two sets cannot overlap"
            ),
        },
    }


def _issue(code: str, path: str, message: str, *, severity: str = "error") -> dict[str, str]:
    return {"severity": severity, "code": code, "path": path, "message": message}


def _is_text(value: Any) -> bool:
    if type(value) is not str:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _sorted_keys(value: dict) -> list[str]:
    return sorted(key for key in value if _is_text(key))


def _clone_json(value: Any, depth: int = 0) -> Any:
    """Validate structured input and copy without retaining references."""
    if depth > 32:
        raise ValueError("值嵌套超过 32 层，或存在循环引用。")
    if value is None or type(value) is bool:
        return value
    if _is_text(value):
        return value
    if type(value) is int and value.bit_length() <= 4096:
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if type(value) is list:
        return [_clone_json(item, depth + 1) for item in value]
    if type(value) is dict:
        keys = _sorted_keys(value)
        if len(keys) != len(value):
            raise ValueError("对象键须为有效的 UTF-8 字符串。")
        return {key: _clone_json(value[key], depth + 1) for key in keys}
    raise ValueError("值须为有限数字或其他有效的 UTF-8 JSON 数据。")


def _reference_metadata(raw: Any, issues: list[dict[str, str]]) -> list[dict] | None:
    if type(raw) is not list:
        issues.append(_issue("INVALID_REFS", "refs", "refs 须为引用记录数组。"))
        return None
    try:
        refs = _clone_json(raw)
    except ValueError as error:
        issues.append(_issue("INVALID_REFS", "refs", str(error)))
        return None

    seen: set[str] = set()
    for index, record in enumerate(refs):
        path = f"refs[{index}]"
        if type(record) is not dict:
            issues.append(_issue("INVALID_REFS", path, "引用须为含 id、role 的对象。"))
            continue
        identity = record.get("id")
        role = record.get("role")
        if not _is_text(identity) or not identity or identity.strip() != identity:
            issues.append(_issue("INVALID_REFS", path, "引用 id 须为非空字符串，且首尾无空格。"))
        elif identity in seen:
            issues.append(_issue("INVALID_REFS", path, "引用 id 不得重复。"))
        else:
            seen.add(identity)
        if type(role) is not str or role not in _REF_ROLES:
            issues.append(_issue("INVALID_REFS", path, f"引用 role 须为 {', '.join(_REF_ROLES)}。"))
        if any(key not in ("id", "role", "subject", "path", "note") for key in record):
            issues.append(_issue("INVALID_REFS", path, "引用只支持 id、role、subject、path、note。"))
        for key in ("subject", "path", "note"):
            if key in record and not _is_text(record[key]):
                issues.append(_issue("INVALID_REFS", path, f"引用的 {key} 须为 UTF-8 字符串。"))
    return refs


def _meaningful(value: Any) -> bool:
    if type(value) is str:
        return bool(value.strip())
    if type(value) is list:
        return any(_meaningful(item) for item in value)
    if type(value) is dict:
        return any(_meaningful(item) for item in value.values())
    return value is not None


def _active(entry: dict[str, Any] | None) -> bool:
    return entry is not None and entry["status"] in _ACTIVE


def _field_entry(path: str, raw: Any, issues: list[dict[str, str]]) -> dict | None:
    if type(raw) is not dict:
        issues.append(_issue("INVALID_FIELD", path, "字段须为含 status 和 value 的对象。"))
        return None

    keys = _sorted_keys(raw)
    if len(keys) != len(raw) or any(key not in _ENTRY_KEYS for key in keys):
        issues.append(_issue("INVALID_FIELD", path, "字段只支持 value、status、source、locked。"))
        return None
    status = raw.get("status")
    if type(status) is not str or status not in _STATUSES:
        issues.append(_issue("INVALID_STATUS", path, f"status 须为 {', '.join(_STATUSES)}。"))
        return None
    if "source" in raw and (not _is_text(raw["source"]) or not raw["source"].strip()):
        issues.append(_issue("INVALID_SOURCE", path, "source 须为非空 UTF-8 字符串。"))
        return None
    if "locked" in raw and type(raw["locked"]) is not bool:
        issues.append(_issue("INVALID_LOCK", path, "locked 须为布尔值。"))
        return None
    if raw.get("locked") and status not in ("specified", "inherited"):
        issues.append(_issue("LOCK_CONFLICT", path, "仅有具体值的指定或继承字段可以锁定。"))
        return None

    value = raw.get("value")
    if status not in _ACTIVE:
        if value is not None:
            issues.append(_issue("STATUS_VALUE_CONFLICT", path, "未决定或不适用状态不得携带画面值。"))
            return None
    else:
        try:
            value = _clone_json(value)
        except ValueError as error:
            issues.append(_issue("INVALID_VALUE", path, str(error)))
            return None
        subject_path = _SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path)
        if subject_path and (problem := face_value_problem(path.rsplit(".", 1)[1], value)):
            issues.append(_issue("FACE_INVALID_VALUE", path, problem))
            return None
        if subject_path and path.endswith(".physiology"):
            from .physiology import physiology_value_problem

            if problem := physiology_value_problem(value):
                issues.append(_issue("PHYSIOLOGY_INVALID_VALUE", path, problem))
                return None
        if not _meaningful(value):
            issues.append(_issue("EMPTY_VALUE", path, "有效状态需要非空画面值；待定请用 unknown。"))
            return None
        if subject_path and path.endswith(".garment_palette") and (problem := garment_palette_problem(value)):
            issues.append(_issue("GARMENT_PALETTE_VALUE", path, problem))
            return None
        if path in ("camera.lens_mm", "camera.aperture"):
            if type(value) not in (int, float) or value <= 0:
                issues.append(_issue("INVALID_VALUE", path, "焦距、光圈数值须为正数。"))
                return None
        if path == "aspect_ratio" and (type(value) is not str or not _ASPECT_RE.fullmatch(value)):
            issues.append(_issue("INVALID_ASPECT_RATIO", path, "填两个正整数，以冒号分隔，例如 3:2。"))
            return None
        if path == "aspect_ratio":
            # 格式合法仍须数值合理：拦 99999:1 这类格式对、数值荒谬的透传。
            w, h = (int(part) for part in value.split(":"))
            if max(w, h) > _ASPECT_MAX_SIDE or max(w, h) / min(w, h) > _ASPECT_MAX_RATIO:
                issues.append(_issue(
                    "INVALID_ASPECT_RATIO", path,
                    f"画幅每边至多 {_ASPECT_MAX_SIDE}，宽高比至多 {_ASPECT_MAX_RATIO}:1；请填真实输出需求。"))
                return None

    entry = {"value": value, "status": status}
    for key in ("source", "locked"):
        if key in raw:
            entry[key] = raw[key]
    return entry


def _known_path(path: str) -> bool:
    return path in _COMMON_PATHS or bool(_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path))


def _identifiers(value: Any, key: str, path: str, issues: list[dict[str, str]]) -> set[str]:
    if type(value) is not list or any(type(item) is not str or not item.strip() for item in value):
        issues.append(_issue("INVALID_RELATION", path, f"{key} 须为非空标识组成的数组。"))
        return set()
    if len(set(value)) != len(value):
        issues.append(_issue("INVALID_RELATION", path, f"{key} 不得重复。"))
    return set(value)


def _check_relations(fields: dict, subject_ids: set[str], issues: list[dict[str, str]]) -> None:
    common = fields.get("interaction")
    common_na = common is not None and common["status"] == "not_applicable"
    for path, entry in fields.items():
        if not _active(entry):
            continue
        subject = _SUBJECT_RE.fullmatch(path)
        alias = _ALIAS_RE.fullmatch(path)
        local_interaction = (
            (subject and subject[2] == "interaction") or (alias and alias[1] == "interaction")
        )
        if common_na and local_interaction:
            issues.append(_issue("INTERACTION_CONFLICT", path, "全局交互标为不适用，但主体写有交互。"))
        value = entry["value"]
        if type(value) is not dict:
            continue

        if (path == "interaction" or local_interaction) and "participants" in value:
            named = _identifiers(value["participants"], "participants", path, issues)
            if not any(_meaningful(item) for key, item in value.items() if key != "participants"):
                issues.append(_issue("MISSING_VISIBLE_RELATION", path, "列出主体时，也要说明可见的动作或关系。"))
            unknown = sorted(named - subject_ids)
            if unknown:
                issues.append(_issue("UNDECLARED_SUBJECT", path, f"交互引用了未声明的主体：{', '.join(unknown)}。"))
            elif path == "interaction" and len(named) < 2:
                issues.append(_issue("INVALID_RELATION", path, "全局交互的 participants 至少列两个主体。"))
            elif local_interaction and (subject[1] if subject else "main") not in named:
                issues.append(_issue("INVALID_RELATION", path, "主体交互的 participants 须包含该主体。"))

        if path == "framing":
            visible = _identifiers(value["visible"], "visible", path, issues) if "visible" in value else set()
            excluded = _identifiers(value["excluded"], "excluded", path, issues) if "excluded" in value else set()
            if visible & excluded:
                issues.append(_issue("FRAMING_CONFLICT", path, f"入画和出画要求冲突：{', '.join(sorted(visible & excluded))}。"))

        if path == "continuity":
            fixed = _identifiers(value["locked_fields"], "locked_fields", path, issues) if "locked_fields" in value else set()
            varied = _identifiers(value["varied_fields"], "varied_fields", path, issues) if "varied_fields" in value else set()
            undefined = sorted((fixed | varied) - fields.keys())
            if undefined:
                issues.append(_issue("UNDECLARED_FIELD", path, f"连续性引用了未定义的字段：{', '.join(undefined)}。"))
            actual_locks = {key for key, field in fields.items() if field.get("locked", False)}
            lock_mismatch = sorted((fixed & fields.keys()) - actual_locks)
            if lock_mismatch:
                issues.append(_issue(
                    "CONTINUITY_LOCK_MISMATCH", path,
                    f"连续性写为固定，但字段记录未设 locked=true：{', '.join(lock_mismatch)}。",
                ))
            conflicting = (fixed | actual_locks) & varied
            if conflicting:
                issues.append(_issue(
                    "CONTINUITY_CONFLICT", path,
                    f"固定字段与变化字段冲突：{', '.join(sorted(conflicting))}。",
                ))
            variation_mismatch = sorted(
                key for key in (varied & fields.keys()) - conflicting
                if fields[key]["status"] != "variable"
            )
            if variation_mismatch:
                issues.append(_issue(
                    "CONTINUITY_VARIATION_MISMATCH", path,
                    f"连续性写为变化，但字段记录未设 status=variable：{', '.join(variation_mismatch)}。",
                ))


def _requirements(profile: str, fields: dict, members: set[str], aliased: bool, detail_level: str = "professional") -> dict[str, bool]:
    from .scene_context import nonphotographic_medium
    core = detail_level == "core"
    required = dict(_CORE_REQUIRED if core else _BASE_REQUIRED)
    if nonphotographic_medium(fields):
        required.pop("camera.lens_mm", None)
        required.pop("camera.angle", None)
    from .global_scene_controls import effective_projection_model
    if effective_projection_model(fields) in ("orthographic", "oblique"):
        # A strict parallel view is not defined by a physical focal length.
        required.pop("camera.lens_mm", None)
    if profile == "product":
        if core:
            required["product"] = False
        else:
            required.update(material=False, texture=False)
    if profile == "portrait" and not (members or aliased):
        required["subjects"] = False
    prefixes = [f"subjects.{key}." for key in sorted(members)]
    if aliased:
        prefixes.append("character.")
    from .global_layout_controls import layout_gaze_actor_ids

    layout_gaze = layout_gaze_actor_ids(fields)
    for prefix in prefixes:
        actor = "main" if prefix == "character." else prefix.split(".")[1]
        for attr, allow_na in _REQUIRED_SUBJECT_ATTRS.items():
            if core and attr != "appearance":
                continue
            if attr == "hair" and prefix + attr not in fields and any(
                _active(fields.get(prefix + axis)) for axis in ("hair_style", "hair_topology")
            ):
                continue
            if attr == "gaze" and prefix + attr not in fields and actor in layout_gaze:
                continue
            if attr == "expression" and prefix + attr not in fields and any(
                _active(fields.get(prefix + axis)) for axis in FACE_MOTION_AXES
            ):
                continue  # An authored facial channel can replace a redundant general description.
            required[prefix + attr] = allow_na
    if len(members) > 1:
        common = fields.get("interaction")
        if not all(
            (item := fields.get(f"subjects.{key}.interaction")) is not None
            and item["status"] != "unknown"
            for key in members
        ):
            required["interaction"] = True
        if _active(common) and type(common["value"]) is dict:
            participants = common["value"].get("participants")
            if type(participants) is list and all(type(item) is str for item in participants):
                for key in members - set(participants):
                    required[f"subjects.{key}.interaction"] = True
    return required


def _assess(scene: Any, strict: bool, delivery: bool = False) -> tuple[dict, dict | None]:
    from .global_layout_controls import validate_global_layout
    from .global_look_controls import split_look_controls, validate_global_look
    from .global_scene_controls import validate_global_scene

    issues: list[dict[str, str]] = []
    fields: dict = {}
    requirements: dict = {}
    shape_ok = False
    refs = None
    production = None

    if type(scene) is not dict:
        issues.append(_issue("INVALID_SCENE", "$", "场景规格须为 JSON 对象。"))
    else:
        keys = _sorted_keys(scene)
        for key in keys:
            if key not in _TOP_KEYS:
                issues.append(_issue("UNKNOWN_KEY", key, "不支持的顶层字段。"))
        if len(keys) != len(scene):
            issues.append(_issue("INVALID_SCENE", "$", "顶层键须为有效的 UTF-8 字符串。"))
        if type(scene.get("schema_version")) is not int or scene["schema_version"] != 1:
            issues.append(_issue("SCHEMA_VERSION", "schema_version", "仅支持整数版本 1。"))
        goal = scene.get("goal")
        if not _is_text(goal) or not goal.strip():
            issues.append(_issue("INVALID_GOAL", "goal", "需要非空 UTF-8 画面目标。"))
        from .scene_context import provenance_issues
        issues.extend(provenance_issues(scene))
        detail_level = scene.get("detail_level", "professional")
        if detail_level not in ("core", "professional"):
            issues.append(_issue("INVALID_DETAIL_LEVEL", "detail_level", "detail_level 须为 core 或 professional。"))
        profile = scene.get("profile")
        profile_valid = type(profile) is str and profile in _PROFILES
        if not profile_valid:
            issues.append(_issue("INVALID_PROFILE", "profile", "profile 须为 portrait、scene 或 product。"))
        if "refs" in scene:
            refs = _reference_metadata(scene["refs"], issues)
        raw_fields = scene.get("fields")
        if type(raw_fields) is not dict:
            issues.append(_issue("INVALID_FIELDS", "fields", "fields 须为按照字段路径索引的对象。"))
        else:
            paths = _sorted_keys(raw_fields)
            if len(paths) != len(raw_fields):
                issues.append(_issue("INVALID_FIELD_PATH", "fields", "路径须为有效的 UTF-8 字符串。"))
            subject_ids: set[str] = set()
            aliases = False
            for path in paths:
                if not _known_path(path):
                    issues.append(_issue("UNKNOWN_PATH", path, "不支持的字段路径；请查阅场景规格。"))
                    continue
                match = _SUBJECT_RE.fullmatch(path)
                if match:
                    subject_ids.add(match[1])
                elif _ALIAS_RE.fullmatch(path):
                    aliases = True
                normalized = _field_entry(path, raw_fields[path], issues)
                if normalized is not None:
                    fields[path] = normalized
            if aliases and subject_ids:
                issues.append(_issue("AMBIGUOUS_SUBJECT", "character", "单主体别名不得与 subjects.<id> 字段混用。"))
            if not issues:
                prefixes = [f"subjects.{name}." for name in subject_ids] + (["character."] if aliases else [])
                discard_default_hair(fields, scene)
                fields.update(preset_fields(fields, prefixes, scene))
            shape_ok = not issues
            requirements = _requirements(profile, fields, subject_ids, aliases, detail_level) if profile_valid else {}
            declared_subject_ids = subject_ids | ({"main"} if aliases else set())
            _check_relations(fields, declared_subject_ids, issues)
            if any(_active(fields.get(key)) for key in _TYPED_CAMERA_PATHS):
                from .optics import validate_camera

                issues.extend(validate_camera(fields))
            light = fields.get("light")
            if _active(light) and type(light["value"]) is dict and "lights" in light["value"]:
                from .lighting import validate_light

                issues.extend(validate_light(split_look_controls("light", light["value"])[0], subject_ids=declared_subject_ids))
            layout = fields.get("layout")
            if _active(layout):
                from .layout import validate_layout

                issues.extend(validate_layout(layout["value"], subject_ids=declared_subject_ids))
            if _has_structured_gaze(fields):
                from .relations import check_gaze_relations, gaze_object_labels

                issues.extend(check_gaze_relations(fields, declared_subject_ids, gaze_object_labels(scene)))

            from .coherence import validate_coherence
            from .readiness import validate_readiness, validate_spatial_contract

            if "coherence" in scene and scene["coherence"] is None:
                issues.append(_issue("COHERENCE_INVALID_POLICY", "coherence", "风格基准须为对象。"))
            issues.extend(validate_coherence(fields, scene.get("coherence")))
            checked_scene = {"profile": profile, "fields": fields, "refs": refs or []}
            if "coherence" in scene:
                checked_scene["coherence"] = scene["coherence"]
            if "production" in scene:
                from .production import validate_production

                try:
                    production = _clone_json(scene["production"])
                    checked_scene["production"] = production
                except ValueError:
                    issues.append(_issue("INVALID_PRODUCTION", "production", "制作规格需要有效的 JSON。"))
                else:
                    issues.extend(validate_production(checked_scene))
            else:
                from .action_stages import validate_action_stages

                issues.extend(validate_action_stages(checked_scene))
            from .spatial_perception import validate_selected_methods
            issues.extend(validate_selected_methods(fields))
            issues.extend(validate_global_scene(fields, subject_ids=declared_subject_ids))
            issues.extend(validate_global_look(fields))
            issues.extend(validate_global_layout(checked_scene))
            if not any(i["severity"] == "error" for i in issues):
                from .global_layout_controls import frame_fit_issues
                from .scene_templates import guide_issues
                # Permit editing a source frame before cropping; never export an invalid fit.
                composition = fields.get("composition", {}).get("value")
                if strict or delivery or (isinstance(composition, dict) and "plan" in composition):
                    issues.extend(frame_fit_issues(checked_scene))
                issues.extend(guide_issues(checked_scene))
            from .composition_plan import validate_composition_plan
            issues.extend(validate_composition_plan(checked_scene))
            from .frame_visibility import validate_frame_visibility

            issues.extend(validate_frame_visibility(checked_scene))
            if not any(row["severity"] == "error" for row in issues):
                from .frame_coordination import validate_frame_coordination
                issues.extend(validate_frame_coordination(checked_scene))

            from .face_guards import validate_face_guards

            issues.extend(validate_face_guards(fields, production))
            if delivery:
                if "production" in checked_scene:
                    from .production import references_for_delivery

                    checked_scene["refs"] = references_for_delivery(checked_scene)
                issues.extend(validate_readiness(checked_scene))
            else:
                issues.extend(validate_spatial_contract(fields))

    derived = {}
    if shape_ok and not any(row["severity"] == "error" for row in issues):
        from .wardrobe_facts import wardrobe_coverage
        derived = wardrobe_coverage(scene)
        if scene.get("profile") == "product":
            # A person's garment is not evidence about the product's substance.
            derived.pop("material", None)
            derived.pop("texture", None)
        derived = {path: sources for path, sources in derived.items()
                   if path in requirements and (path not in fields or fields[path]["status"] == "unknown")}
    missing: list[str] = []
    invalid_paths = {issue["path"] for issue in issues}
    for path, allow_na in sorted(requirements.items()):
        if path in derived:
            continue
        item = fields.get(path)
        if _active(item) or (allow_na and item is not None and item["status"] == "not_applicable"):
            continue
        missing.append(path)
        if path in invalid_paths:
            continue
        issue_code = "MISSING_REQUIRED"
        message = "请明确画面值；如无关，可标为 not_applicable。" if allow_na else "请明确画面值。"
        if path == "subjects":
            message = "人像需要至少一个 subjects.<id>.<attr> 主体。"
        elif path == "interaction":
            message = "请说明全局交互，或为每个主体单独交代交互。"
        if item is not None and item["status"] == "not_applicable":
            issue_code = "REQUIRED_NOT_APPLICABLE"
        issues.append(_issue(issue_code, path, message, severity="error" if strict else "warning"))

    bins = {status: [path for path, item in fields.items() if item["status"] == status] for status in _STATUSES}
    coverage = {
        "required": sorted(requirements),
        "missing": missing,
        "resolved": sorted(path for path, item in fields.items() if _active(item)),
        "not_applicable": bins["not_applicable"],
        "unknown": bins["unknown"],
        "by_status": bins,
        **({"derived": derived} if derived else {}),
    }
    issues.sort(key=lambda row: (row["path"], row["severity"], row["code"], row["message"]))
    normalized_scene = (
        {"schema_version": 1, "goal": scene["goal"], "profile": scene["profile"], "fields": fields}
        if shape_ok
        else None
    )
    if normalized_scene is not None:
        for key in ("provenance", "detail_level"):
            if key in scene:
                normalized_scene[key] = _clone_json(scene[key])
    if normalized_scene is not None and refs is not None:
        normalized_scene["refs"] = refs
    if normalized_scene is not None and "coherence" in scene:
        try:
            normalized_scene["coherence"] = _clone_json(scene["coherence"])
        except ValueError:
            normalized_scene = None
    if normalized_scene is not None and "production" in scene and production is not None:
        normalized_scene["production"] = production
    from .frame_coordination import coordination_status
    return {"ok": not any(row["severity"] == "error" for row in issues), "issues": issues, "coverage": coverage,
            "coordination_status": coordination_status(issues)}, normalized_scene


def validate_scene(scene: Any, strict: bool = False, *, delivery: bool = False) -> dict[str, Any]:
    """Check type, modality coverage and explicitly structured conflicts."""
    from .capabilities import capability_readiness

    result, normalized = _assess(scene, strict or delivery, delivery)
    baseline = _assess(scene, False)[0] if delivery else result
    result['capabilities'] = capability_readiness(normalized or scene, result, baseline)
    return result


def _has_structured_gaze(fields: dict) -> bool:
    from .relations import CAMERA_GAZE_TARGET

    return any(
        _active(item) and (
            (path.endswith(".gaze") and (
                type(item["value"]) is dict or item["value"] == CAMERA_GAZE_TARGET
            ))
            or (path == "interaction" and type(item["value"]) is dict and "gaze_targets" in item["value"])
        )
        for path, item in fields.items()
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


def _field_label(path: str) -> str:
    subject = _SUBJECT_RE.fullmatch(path)
    if subject:
        return f"{subject[1]} 的{_SUBJECT_ATTRS[subject[2]]}"
    alias = _ALIAS_RE.fullmatch(path)
    if alias:
        return f"主体的{_SUBJECT_ATTRS[alias[1]]}"
    return {"goal": "画面目标", **_COMMON_PATHS}.get(path, path)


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
        return _format_value(projection)
    if path.endswith(".gaze") and "target" in raw:
        key = next(iter(projection), "")
        if key.endswith("视线目标") and key not in raw:
            other = {name: item for name, item in projection.items() if name != key}
            description = other.pop("description", None)
            parts = [f"看向{projection[key]}"]
            if description is not None:
                parts.append(description)
            if other:
                parts.append(_format_value(other))
            return _join_clauses(parts)
    elif path == "interaction" and "gaze_targets" in raw:
        key = next((name for name in projection if name not in raw and name.endswith("视线关系")), None)
        if key is not None:
            other = {name: item for name, item in projection.items() if name != key}
            return _join_clauses([_format_value(other), projection[key]]) if other else projection[key]
    return _format_value(projection)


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


def _format_global_visual_modes(path: str, value: Any) -> str:
    if not isinstance(value, dict) or value.get("scope") != "whole_frame":
        return _format_value(value)
    translated = []
    for key, labels, axes in (
        ("color_mode", _FRAME_COLOR_LANGUAGE, {"style", "palette"}),
        ("render_medium", _FRAME_MEDIUM_LANGUAGE, {"style", "aesthetics", "post"}),
    ):
        mode = value.get(key)
        if path in axes and isinstance(mode, str) and mode in labels:
            translated.append((key, labels[mode]))
    if not translated:
        return _format_value(value)
    kept = {key: item for key, item in value.items() if key not in {k for k, _ in translated} | {"scope"}}
    return _join_clauses([label for _, label in translated] + ([_format_value(kept)] if kept else []))


def _sections(scene: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, str | None]]:
    """Keep one trace row per active input; normalize only model-facing representations."""
    from .action_stages import field_stage_text, frame_stage_text, has_field_stage
    from .global_layout_controls import layout_for_global_prompt, project_global_framing
    from .global_look_controls import format_look_controls, split_look_controls
    from .global_scene_controls import format_global_scene, split_scene_controls

    fields = scene["fields"]
    result: list[dict[str, str]] = []
    model_text: dict[str, str | None] = {}
    identities = sorted({match[1] for path in fields if (match := _SUBJECT_RE.fullmatch(path))})
    gaze_handler = None
    object_labels = {}
    if _has_structured_gaze(fields):
        from .relations import gaze_object_labels, prepare_gaze_prompt_value

        gaze_handler = prepare_gaze_prompt_value
        object_labels = gaze_object_labels(scene)
    gaze_subjects = set(identities)
    if any(_ALIAS_RE.fullmatch(path) for path in fields):
        gaze_subjects.add("main")

    def append(path: str, label: str) -> None:
        item = fields.get(path)
        if path != "goal" and not _active(item):
            return
        value = scene["goal"] if path == "goal" else item["value"]
        supplements = []
        if path != "goal":
            original = value
            value, _ = split_look_controls(path, value)
            value, _ = split_scene_controls(path, value)
            duty_objects = {key:row["label"] for key,row in scene.get("production",{}).get("blocking",{}).get("objects",{}).items()}
            supplements = format_look_controls(path, original, fields) + format_global_scene(
                path, original, fields, object_labels=duty_objects)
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
            if not text:
                return  # This exact phase is already projected by the active action row.
        elif (_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path)) and (
            facial := face_prompt_parts(path.rsplit(".", 1)[1], value, item.get("source", ""))
        ) is not None:
            phrases, other = facial
            text = _join_clauses(phrases + ([_format_value(other)] if other else []))
        elif (_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path)) and path.endswith(".physiology"):
            from .physiology import format_physiology

            text = format_physiology(value)
        elif (_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path)) and path.endswith(".garment_palette"):
            text = format_garment_palette(value, fields)
        elif path == "composition" and isinstance(value, dict) and "plan" in value:
            from .composition_plan import format_composition_plan
            text = format_composition_plan(scene, value, _format_value)
        elif path == "visual_priority":
            from .frame_coordination import priority_anchor
            from .global_layout_controls import _structure
            _, _, known, _, _, _ = _structure(scene)
            focus = priority_anchor(value, known)
            text = known[focus]["label"] if isinstance(value, dict) and focus in known else _format_value(value)
        elif path == "layout":
            from .layout import format_layout

            from .composition_plan import has_reading_order
            projected = layout_for_global_prompt(scene)
            if has_reading_order(scene):
                projected = {**projected, "attention": []}
            text = format_layout(projected)
        elif path == "framing":
            text = _format_global_visual_modes(path, project_global_framing(scene))
        elif path in _TYPED_CAMERA_PATHS:
            from .optics import format_camera_field

            text = format_camera_field(path, value)
        elif path == "light" and type(value) is dict and "lights" in value:
            from .lighting import format_light

            text = format_light(value)
        elif supplements and (value is None or value == {}):
            text = ""
        else:
            text = _format_global_visual_modes(path, value)
        if path == "camera.lens_mm":
            text += " mm"
        elif path == "camera.aperture":
            text = "f/" + text
        text = _join_clauses([part for part in (text, *supplements) if part])
        result.append({"path": path, "label": label, "text": text})

        if path == "light" and type(value) is dict and "lights" in value:
            from .lighting import format_light_visual

            model_text[path] = _join_clauses([part for part in (format_light_visual(value), *supplements) if part])
        elif path == "visual_priority":
            from .frame_coordination import priority_anchor
            from .global_layout_controls import _structure
            _, layout, known, _, _, _ = _structure(scene)
            order = layout.get("attention", [])
            focus = priority_anchor(value, known)
            # Suppress only a literal alias (no other authored wording).
            exact = focus in known and (value == {"anchor":focus} or value == {"anchor":"anchor:"+focus}
                    or value in (known[focus]["label"], "anchor:"+focus))
            model_text[path] = None if exact and order and focus == order[0] else text
        elif path == "continuity":
            model_text[path] = _format_value(_continuity_for_prompt(value))
        elif gaze_handler is not None and (path == "interaction" or path.endswith(".gaze")):
            prepared = gaze_handler(path, value, fields, gaze_subjects, object_labels)
            model_text[path] = _format_gaze_projection(path, value, prepared)
        else:
            model_text[path] = text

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


def _join_clauses(parts: list[str], separator: str = "；") -> str:
    """Combine clauses without rewriting an input sentence or duplicating punctuation."""
    rendered: list[str] = []
    for part in parts:
        if rendered and not rendered[-1].rstrip().endswith(("。", "；", "！", "？", ";", "!", "?")):
            rendered.append(separator)
        rendered.append(part)
    return "".join(rendered)


_PROSE_LITERALS = {
    "“": "”", "‘": "’", "「": "」", "『": "』", "《": "》", '"': '"', "'": "'", "`": "`",
}
_PROSE_BRACKETS = {"（": "）", "【": "】", "〔": "〕", "(": ")", "[": "]", "{": "}"}


def _unquoted_characters(text: str) -> Iterator[tuple[int, str]]:
    """Visit boundaries outside literal text and parenthetical detail."""
    stack: list[str] = []
    literal = ""
    escaped = False
    for index, char in enumerate(text):
        if literal:
            if char == literal and not escaped:
                literal = ""
            escaped = char == "\\" and not escaped
            continue
        if char == "'" and 0 < index < len(text) - 1 and (
            text[index - 1].isascii() and text[index - 1].isalnum()
            and text[index + 1].isascii() and text[index + 1].isalnum()
        ):
            continue  # e.g. O'Neil does not open a quoted passage.
        if char in _PROSE_LITERALS:
            literal = _PROSE_LITERALS[char]
        elif stack and char == stack[-1]:
            stack.pop()
        elif char in _PROSE_BRACKETS:
            stack.append(_PROSE_BRACKETS[char])
        elif not stack:
            yield index, char


def _opening_clauses(text: str) -> Iterator[tuple[str, int]]:
    """Yield literal clause keys and end offsets, ignoring neutral end marks."""
    start = 0
    for index, char in _unquoted_characters(text):
        if char not in "。；！？":
            continue
        end = index + 1
        # A question or exclamation can carry intent; don't fold it into a statement.
        key = text[start:index if char in "。；" else end].strip()
        yield key, end
        start = end
    if start < len(text):
        yield text[start:].strip(), len(text)


def _remaining_goal(goal: str, scene: str) -> str:
    """Remove only identical initial clauses; never guess semantic equivalence."""
    if goal.strip() == scene.strip():
        return ""
    end = 0
    for (goal_clause, offset), (scene_clause, _) in zip(_opening_clauses(goal), _opening_clauses(scene)):
        if not goal_clause or goal_clause != scene_clause:
            break
        end = offset
    return goal[end:].lstrip(" \t\r\n；;") if end else goal


def _tidy_prose_boundaries(text: str) -> str:
    """Suppress semicolons after sentence punctuation outside literal passages."""
    if not any(ch in text for ch in "；;"):
        return text
    omit: set[int] = set()
    previous_index = -1
    after_stop = False
    for index, char in _unquoted_characters(text):
        if index != previous_index + 1:
            after_stop = False  # A literal or parenthetical passage interrupted the boundary.
        if char in "；;" and after_stop:
            omit.add(index)
        elif char not in " \t":
            after_stop = char in "。！？!?"
        previous_index = index
    return "".join(char for index, char in enumerate(text) if index not in omit) if omit else text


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
    sections: list[dict[str, str]],
    model_text: dict[str, str | None],
    fields: dict,
    *, scene_spec: dict | None = None,
) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    by_path = {section["path"]: section for section in sections}

    def block(block_id: str, paths: list[str], parts: list[str], separator: str = "；") -> None:
        if parts:
            blocks.append({
                "id": block_id, "label": _BLOCK_LABELS[block_id],
                "text": _tidy_prose_boundaries(_join_clauses(parts, separator)), "paths": paths,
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
        from .global_layout_controls import format_global_layout_controls, layout_for_global_prompt

        owned_scene = scene_spec if scene_spec is not None else {"fields": fields}
        projected = layout_for_global_prompt(owned_scene)
        from .composition_plan import has_reading_order
        if not has_reading_order(owned_scene):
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
        identity, attr = (match[1], match[2]) if match else ("主体", alias[1])
        seen_subject_paths.append(path)
        text = model_text[path]
        if text is not None:
            label = _SUBJECT_PROMPT_LABELS.get(attr)
            by_subject.setdefault(identity, []).append(f"{label}：{text}" if label else text)
    for identity, details in by_subject.items():
        subject_body.append(f"{identity}：{_join_clauses(details)}")
    block("subjects", seen_subject_paths, subject_body, "。")

    paths, parts = labeled(_VISUAL_DETAIL_PATHS)
    block("visual_details", paths, parts)
    paths, parts = labeled(_CAMERA_PATHS)
    if "layout" in by_path:
        paths.append("layout")
        detail = model_text["layout"]
        parts = [f"{_join_clauses(parts)}\n位置参数：{detail}"] if parts else [detail]
    light_value = fields.get("light", {}).get("value")
    if "light" in by_path and type(light_value) is dict and "lights" in light_value:
        from .global_look_controls import split_look_controls
        from .lighting import format_light_settings

        settings = format_light_settings(split_look_controls("light", light_value)[0])
        if settings:
            parts = [f"{_join_clauses(parts)}\n灯位参数：{settings}"] if parts else [f"灯位参数：{settings}"]
    block("camera", paths, parts)

    paths, parts = labeled(_CONSTRAINT_PATHS)
    continuity = fields.get("continuity")
    represented_locks = set()
    if _active(continuity) and type(continuity["value"]) is dict:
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


def _assembled_prompt(blocks: list[dict], production_text: dict[str, list[str]]) -> str | None:
    if not blocks:
        return None
    ordered = {block["id"]: f"{block['label']}：{block['text']}" for block in blocks}
    lines = []
    for block in _BLOCK_LABELS:
        if block in ordered:
            lines.append(ordered[block])
        for title in _PRODUCTION_BLOCKS.get(block, ()):
            if production_text.get(title):
                lines.append(f"{title}：{'；'.join(production_text[title])}")
    return "\n".join(lines)


def compile_scene(scene: Any, strict: bool = True, *, delivery: bool = False) -> dict[str, Any]:
    """Compile visual-first Chinese prose without discarding active fields."""
    result, normalized_scene = _assess(scene, strict or delivery, delivery)
    sections, blocks = [], []
    production_text = {}
    frame_projection = None
    goal_omissions = []
    if result["ok"] and normalized_scene is not None:
        from .frame_visibility import project_frame

        visible_scene, frame_projection = project_frame(normalized_scene)
        visible_sections, model_text = _sections(visible_scene)
        sections = _sections(normalized_scene)[0] if frame_projection is not None else visible_sections
        blocks = _prompt_blocks(visible_sections, model_text, visible_scene["fields"], scene_spec=visible_scene)
        if "production" in normalized_scene:
            from .production import describe_production

            production_text = describe_production(visible_scene)
        # All output modes share exact, model-only quick-plan cleanup. Use
        # the actual remaining output as evidence, never raw/hidden fields.
        from .prompt_goal import _literal_goal_projection
        if goal := model_text.get("goal"):
            rest = _prompt_blocks(visible_sections, {**model_text, "goal": None},
                                  visible_scene["fields"], scene_spec=visible_scene)
            projected_goal, goal_omissions = _literal_goal_projection(
                goal, visible_scene["fields"], model_text, _assembled_prompt(rest, production_text),
                declared_fields=normalized_scene["fields"])
            if goal_omissions:
                blocks = _prompt_blocks(visible_sections, {**model_text, "goal": projected_goal},
                                        visible_scene["fields"], scene_spec=visible_scene)
    return {
        **result,
        "prompt": _assembled_prompt(blocks, production_text),
        "sections": sections,
        "prompt_blocks": blocks,
        "scene": normalized_scene,
        **({"goal_projection": {"omitted": goal_omissions}} if goal_omissions else {}),
        **({"frame_projection": frame_projection} if frame_projection is not None else {}),
    }
