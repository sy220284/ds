"""Small, opt-in sets of compatible visual choices for photographic drafts."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .workflow import WorkflowError

_DIRECTIONS = {
    "natural-snapshot": {
        "label": "真实生活抓拍",
        "fields": {
            "style": "真实生活摄影，保留日常抓拍的自然纹理，后期克制",
            "aesthetics": "真实动作与生活痕迹优先，装饰和特效不抢主体",
            "light": "沿用场景中可解释的自然光和环境反射，亮暗自然过渡",
            "palette": "物体本色为主，主色低到中饱和，少量局部色作强调",
        },
    },
    "natural-raw": {
        "label": "自然单反 RAW 感",
        "fields": {
            "style": "自然摄影，单反 RAW 直出般的层次，保留皮肤与真实表面细纹",
            "aesthetics": "自然细节优先，主体与环境明暗分离，不靠过度美颜和锐化",
            "light": "以场景可解释的主光塑形，暗部用柔和反射保留细节，亮部过渡平滑",
            "palette": "白平衡自然，基础物色稳定，冷暖对比只服务于构图焦点",
        },
    },
    "controlled-editorial": {
        "label": "精细商业摄影",
        "fields": {
            "style": "精细商业摄影，边缘与材质过渡受控，主体清楚，画面完整",
            "aesthetics": "视觉主次明确，用不同材质的反光差和细节密度表达质感",
            "light": "单一主光方向形成稳定明暗，使用克制的补光与分离光，高光保留细节",
            "palette": "主色和次色有明确面积分工，强调色集中在主体关键位置",
        },
    },
}
_FIXED = ("style", "aesthetics")


def list_directions() -> list[dict[str, Any]]:
    return [{"id": key, **deepcopy(item), "fixed_paths": list(_FIXED)}
            for key, item in _DIRECTIONS.items()]


def apply_direction(brief: dict[str, Any]) -> dict[str, Any]:
    """Seed four authored axes only after an explicit, discoverable choice."""
    if "direction" not in brief:
        return brief
    result = deepcopy(brief)
    identity = result.pop("direction")
    if not isinstance(identity, str) or identity not in _DIRECTIONS:
        raise WorkflowError("unknown_direction", "请选择 directions 中的预设 ID，或不填写 direction。", "direction")
    fields = result.setdefault("fields", {})
    policy = result.setdefault("coherence", {})
    if not isinstance(fields, dict) or not isinstance(policy, dict):
        raise WorkflowError("invalid_direction_input", "预设需要对象形式的 fields 和 coherence。", "direction")
    fixed = policy.setdefault("fixed", {})
    if not isinstance(fixed, dict):
        raise WorkflowError("invalid_direction_input", "风格基准 fixed 应为字段映射。", "coherence.fixed")
    for path, value in _DIRECTIONS[identity]["fields"].items():
        existing = fields.get(path)
        if path in _FIXED:
            if path in fields and (not isinstance(existing, dict) or existing.get("value") != value):
                raise WorkflowError("direction_field_conflict",
                                    "已指定的表现方向与预设不同；选择匹配预设或保留自定义方向，不自动混合。", path)
            if path in fixed and fixed[path] != value:
                raise WorkflowError("direction_field_conflict",
                                    "已有风格基准与所选预设不同；请保留一种明确方向。", path)
            fixed[path] = value
        if path not in fields:
            fields[path] = {"value": value, "status": "specified", "source": f"direction:{identity}"}
    return result
