"""Frame-local performance controls: shape and visual identity live elsewhere."""
from __future__ import annotations

from typing import Any

FACE_MOTION_AXES = {
    "gaze_expression": "眼神表现",
    "eyelids": "眼睑状态",
    "brow_expression": "动态眉态",
    "cheek_expression": "面颊反应",
    "mouth_expression": "嘴唇与嘴角状态",
    "jaw_expression": "下颌状态",
}
FACE_MOTION_ALIASES = {
    "gaze_expression": ("眼神状态", "目光质感", "眼神力度"),
    "eyelids": ("眼睑", "眼皮", "眨眼", "眼睑开合"),
    "brow_expression": ("动态眉", "眉肌", "眉毛动作"),
    "cheek_expression": ("脸颊", "面颊变化", "颊肌"),
    "mouth_expression": ("嘴角", "唇态", "嘴部状态", "嘴唇动态", "口部状态"),
    "jaw_expression": ("下颌张力", "下巴状态", "下颌放松"),
}
EYE_STATES = {"open":"眼睁开", "half_open":"眼睑半开", "closed":"眼睑闭合", "blinking":"眨眼瞬间"}
MOUTH_STATES = {"closed":"嘴唇闭合", "pressed":"嘴唇轻抿", "parted":"嘴唇微启", "smile":"带笑意"}

_TYPED_KEYS = {
    "eyelids": {"state", "description"},
    "mouth_expression": {"state", "teeth_visible", "description"},
}
_FACT_KEYS = {"lids", "mouth", "teeth_visible"}


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def face_value_problem(axis: str, value: Any) -> str | None:
    if axis in FACE_MOTION_AXES and isinstance(value, str):
        return None  # Legacy-friendly visible prose; do not infer hidden properties.
    if axis in _TYPED_KEYS:
        if not isinstance(value, dict) or not value or set(value) - _TYPED_KEYS[axis]:
            return "须为可见描述，或只使用本维度声明的 state、description 等结构化键。"
        states = EYE_STATES if axis == "eyelids" else MOUTH_STATES
        if "state" not in value and not any(k in value for k in ("description", "teeth_visible")):
            return "请指定状态、可见描述或露齿情况。"
        if "state" in value and (not isinstance(value["state"], str) or value["state"] not in states):
            return f"state 须为 {'、'.join(states)}。"
    elif axis in FACE_MOTION_AXES:
        return "请用一段清楚的可见描述。"
    elif axis in ("expression", "smile") and isinstance(value, dict) and _FACT_KEYS & value.keys():
        for key, states in (("lids", EYE_STATES), ("mouth", MOUTH_STATES)):
            if key in value and (not isinstance(value[key], str) or value[key] not in states):
                return f"{key} 须为 {'、'.join(states)}。"
    else:
        return None
    if "teeth_visible" in value and type(value["teeth_visible"]) is not bool:
        return "teeth_visible 须为布尔值。"
    if "description" in value and not _text(value["description"]):
        return "description 须为非空的可见描述。"
    return None


def face_prompt_parts(axis: str, value: Any, source: str = "") -> tuple[list[str], dict] | None:
    """Translate typed facts, keep author's prose, and return unrelated legacy keys."""
    if not isinstance(value, dict):
        return None
    if axis not in _TYPED_KEYS and not (axis in ("expression", "smile") and (
        _FACT_KEYS & value.keys() or (source.startswith("asset:emotion-") and _text(value.get("description")))
    )):
        return None
    facts = dict(value)
    desc = facts.pop("description", None)
    pieces = [desc] if desc else []
    keys = [("state", EYE_STATES if axis == "eyelids" else MOUTH_STATES)] if axis in _TYPED_KEYS else [
        ("lids", EYE_STATES), ("mouth", MOUTH_STATES),
    ]
    for key, labels in keys:
        if key in facts:
            state = labels[facts.pop(key)]
            if not desc or state not in desc:
                pieces.append(state)
    if "teeth_visible" in facts:
        phrase = "可见牙齿" if facts.pop("teeth_visible") else "不露齿"
        if not desc or phrase not in desc:
            pieces.append(phrase)
    return pieces, facts
