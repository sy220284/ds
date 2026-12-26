"""Optional, authored physiological cues that can be seen in a single frame."""
from __future__ import annotations

from typing import Any

__all__ = ["physiology_value_problem", "format_physiology", "physiology_schema"]

_CHANNELS = {
    "flushing": "皮肤泛红",
    "sweat": "汗珠与汗痕",
    "breathing": "呼吸可见形态",
    "swallow": "吞咽可见形态",
    "eye_redness": "眼白泛红",
    "tear_film": "眼表泪膜",
    "pupil": "瞳孔状态",
    "tremor": "局部微动的静帧线索",
    "goosebumps": "皮肤立毛",
    "pallor": "皮肤泛白",
    "under_eye": "眼下状态",
}
_STRENGTHS = {"subtle": "轻微可辨", "moderate": "清楚可辨", "strong": "明显可辨"}
_CHANNEL_KEYS = {"region", "cue", "strength"}
_OPTIONAL_CHANNEL_KEYS = {"parts"}


def physiology_schema() -> dict[str, Any]:
    """Describe a sparse field: omissions produce neither defaults nor claims."""
    return {
        "field": "subjects.<id>.physiology",
        "alias": "character.physiology",
        "optional": True,
        "scope": "visible_single_frame",
        "value_forms": ["nonempty visible prose", "channels object"],
        "structured_shape": {
            "channels": {"<channel>": {
                "region": "非空部位或区域文字",
                "cue": "可见的静帧线索，非空文字",
                "strength": "subtle | moderate | strong",
                "parts": "可选：入画部位组，组间全部满足、组内任一可见",
            }},
        },
        "channels": dict(_CHANNELS),
        "strengths": list(_STRENGTHS),
        "strength_labels": dict(_STRENGTHS),
        "channel_strength_scope": "per_channel",
        "defaults": None,
        "boundary": "只呈现作者指定的可见线索；不由线索反推年龄、情绪、原因或诊断，也不由单帧断言速度、频率和时间阶段。",
        "browsing": "ds assets list --dimension physiology --summary --json；11个独立通道内选择区域、强度及静帧形态。无明确生理要求不会主动补入。",
    }


def _text(value: Any) -> bool:
    if type(value) is not str or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def physiology_value_problem(value: Any) -> str | None:
    """Check the authored shape, not the medical meaning of cue text."""
    if _text(value):
        return None
    if type(value) is not dict or set(value) != {"channels"}:
        return "填写非空的可见描述，或只包含 channels 的结构化对象。"
    channels = value["channels"]
    if type(channels) is not dict or not channels:
        return "channels 须包含至少一个已声明的生理表现通道。"
    if any(key not in _CHANNELS for key in channels):
        return "channels 含有未定义通道；请从 physiology schema 中选择。"
    for channel in _CHANNELS:
        if channel not in channels:
            continue
        row = channels[channel]
        if type(row) is not dict or not _CHANNEL_KEYS <= set(row) or set(row)-_CHANNEL_KEYS-_OPTIONAL_CHANNEL_KEYS:
            return f"channels.{channel} 须填写 region、cue、strength，可声明 parts。"
        if "parts" in row:
            from .frame_visibility import _PARTS
            groups=row["parts"]
            if (not isinstance(groups,list) or not groups or len(groups)>8 or
                any(not isinstance(group,list) or not group or len(group)>8 or
                    any(not isinstance(part,str) or part not in _PARTS for part in group) or
                    len(group)!=len(set(group)) for group in groups)):
                return f"channels.{channel}.parts 须为非空的已声明部位组。"

        for key in ("region", "cue"):
            if not _text(row[key]):
                return f"channels.{channel}.{key} 须为非空的可见描述文字。"
        if type(row["strength"]) is not str or row["strength"] not in _STRENGTHS:
            return f"channels.{channel}.strength 须为 subtle、moderate 或 strong。"
        from .physiology_families import physiology_parameter_carrier_problem
        if problem:=physiology_parameter_carrier_problem(channel,row):
            return f"channels.{channel}.parts：{problem}"
    return None


def format_physiology(value: Any) -> str:
    """Project declared values without adding facets, thresholds or explanations."""
    if physiology_value_problem(value) is not None:
        return ""
    if type(value) is str:
        return value
    channels = value["channels"]
    parts = []
    for key, label in _CHANNELS.items():
        if key not in channels:
            continue
        cue = channels[key]
        parts.append(f"{label}（{cue['region'].strip()}，{_STRENGTHS[cue['strength']]}）：{cue['cue'].strip()}")
    return "；".join(parts)


def physiology_channel_visible(scene: dict, actor: str, channel: str, row: dict) -> bool:
    """Only declared part groups are constraints; never infer from prose."""
    from .frame_visibility import motion_part_visible, explicit_body_part_exclusions
    parts=row.get("parts")
    if not isinstance(parts,list) or not parts:
        return True
    excluded=explicit_body_part_exclusions(scene,actor)
    if not all(any(motion_part_visible(scene,actor,part,explicit_excluded=excluded) for part in group)
               for group in parts):
        return False
    from .physiology_families import physiology_contact_conflict
    if physiology_contact_conflict(scene,actor,channel,row):return False
    if channel in ("pupil","eye_redness"):
        fields=scene.get("fields",{})
        for prefix in (f"subjects.{actor}.","character." if actor=="main" else ""):
            if not prefix:continue
            for axis,key in (("eyelids","state"),("gaze","lids"),("expression","lids")):
                entry=fields.get(prefix+axis,{})
                value=entry.get("value") if entry.get("status") in ("specified","inherited","variable") else None
                if isinstance(value,dict) and value.get(key)=="closed":return False
    return True
