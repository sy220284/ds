"""Independent appearance axes and their explicit SceneSpec lock owners."""
from __future__ import annotations

import re
from collections.abc import Mapping

from .wardrobe_controls import WARDROBE_AXES
from .static_appearance import (
    STATIC_APPEARANCE_AXES, STATIC_APPEARANCE_ALIASES,
    STATIC_APPEARANCE_UMBRELLAS, STATIC_APPEARANCE_CAST,
)

APPEARANCE_AXES = {
    **STATIC_APPEARANCE_AXES,
    "face_shape": "脸型与骨相轮廓",
    "eye_shape": "基础眼型",
    "brow_shape": "基础眉形",
    "nose_shape": "基础鼻型",
    "lip_shape": "基础唇形",
    "iris_color": "虹膜颜色",
    "skin_tone": "肤色深浅与底调",
    "skin_finish": "皮肤微质感",
    "skin_detail": "皮肤局部标记",
    "hair_style": "发型结构",
    "hair_color": "发色",
}
APPEARANCE_ALIASES = {
    **STATIC_APPEARANCE_ALIASES,
    "face_shape": ("脸型", "面部轮廓", "骨相"),
    "eye_shape": ("眼型", "眼睛形状"),
    "brow_shape": ("眉形", "眉型", "眉毛"),
    "nose_shape": ("鼻型", "鼻形", "鼻子"),
    "lip_shape": ("唇形", "唇型", "嘴唇"),
    "iris_color": ("虹膜", "瞳色", "眼睛颜色", "虹膜色"),
    "skin_tone": ("肤色", "肤色底调", "肤色深浅"),
    "skin_finish": ("肤质", "皮肤质感", "皮肤质地", "毛孔", "皮肤粗糙度", "皮肤润度"),
    "skin_detail": ("雀斑", "局部标记"),
    "hair_style": ("发型细化", "发长", "长度", "刘海", "发型轮廓", "长短"),
    "hair_color": ("头发颜色", "发色底调", "挑染", "发根过渡"),
}

_DETAIL_RULE_ID = "atl-24-c3831e358467"
_SUBJECT_PATH = re.compile(r"(subjects\.([a-z0-9][a-z0-9_-]{0,47})|character)\.([a-z_]+)")
_FACIAL_STRUCTURE = ("face_shape", "eye_shape", "brow_shape", "nose_shape", "lip_shape")
_UMBRELLA = {
    **STATIC_APPEARANCE_UMBRELLAS,
    **dict.fromkeys(_FACIAL_STRUCTURE, "appearance"),
    **dict.fromkeys(WARDROBE_AXES, "clothing"),
    "iris_color": "appearance", "skin_tone": "appearance", "skin_finish": "appearance",
    "skin_detail": "appearance", "hair_style": "hair", "hair_color": "hair",
}
_CAST_AXIS = {
    **STATIC_APPEARANCE_CAST,
    # Broad authored text cannot isolate a single protected identity feature.
    # Transient expression, physiology and surface finish are independent.
    "appearance": ("face", "body", "marks"),
    "hair": ("hair",),
    **dict.fromkeys(_FACIAL_STRUCTURE, ("face",)),
    "iris_color": ("face",),
    "skin_tone": ("face", "body"),
    "skin_detail": ("marks",),
    "hair_style": ("hair",),
    "hair_color": ("hair",),
}


def is_appearance_axis(path: str) -> bool:
    match = _SUBJECT_PATH.fullmatch(path)
    return bool(match and match[3] in APPEARANCE_AXES)


def no_added_marks(rule: dict) -> bool:
    """The old marks rule's off mode does not change any authored identity."""
    return disabled_marks_instruction(rule.get("id"), rule.get("parameters", {})) is not None


def disabled_marks_instruction(method_id: str | None, parameters: Mapping) -> str | None:
    if method_id == _DETAIL_RULE_ID and parameters.get("pattern") in ("无", "none"):
        return "保留已明确的局部标记和原有皮肤微质感，不新增局部标记。"
    return None


def may_clear_marks(entry: Mapping) -> bool:
    """Only our own prior selection can be reset by the off selector."""
    return entry.get("source") == f"method:{_DETAIL_RULE_ID}"


def appearance_lock_owner(scene: Mapping, path: str) -> str | None:
    """Return a distinct protected owner, not the path's own ordinary lock."""
    match = _SUBJECT_PATH.fullmatch(path)
    if not match:
        return None
    head, subject, axis = match.groups()
    fields = scene.get("fields", {})
    if not isinstance(fields, Mapping):
        return None
    coherence = scene.get("coherence", {})
    fixed_fields = coherence.get("fixed", {}) if isinstance(coherence, Mapping) else {}
    def fixed_detail_owner(owner: str, knob: str) -> bool:
        return (knob in _FACIAL_STRUCTURE or knob in WARDROBE_AXES or knob in STATIC_APPEARANCE_AXES) and isinstance(fixed_fields, Mapping) and owner in fixed_fields

    if axis in _UMBRELLA:
        umbrella = f"{head}.{_UMBRELLA[axis]}"
        if fields.get(umbrella, {}).get("locked") is True or fixed_detail_owner(umbrella, axis):
            return umbrella
    else:
        # A broad legacy action must not bypass a narrower, explicit field lock.
        for knob, umbrella in _UMBRELLA.items():
            candidate = f"{head}.{knob}"
            if umbrella == axis and (
                fields.get(candidate, {}).get("locked") is True or fixed_detail_owner(candidate, knob)
            ):
                return candidate
    if axis not in _CAST_AXIS:
        return None

    production = scene.get("production", {})
    cast = production.get("cast", {}) if isinstance(production, Mapping) else {}
    owner = subject or "main"
    identity = cast.get(owner, {}) if isinstance(cast, Mapping) else {}
    if not isinstance(identity, Mapping):
        return None
    fixed = identity.get("fixed", [])
    allowed = identity.get("approved_changes")
    for dimension in _CAST_AXIS[axis]:
        if isinstance(fixed, list) and dimension in fixed:
            return f"production.cast.{owner}.{dimension}"
        if isinstance(allowed, list) and dimension in identity and dimension not in allowed:
            return f"production.cast.{owner}.{dimension}"
    return None
