"""Opt-in sets of compatible visual language, independent of identity and shot choices."""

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
    "hard-light-low-key": {
        "label": "硬光低调摄影",
        "fixed_paths": ("style", "aesthetics", "palette"),
        "fields": {
            "style": "硬光低调摄影，以清晰的明暗切面与真实表面反射建立体积",
            "aesthetics": "暗部大形保持完整，关键动作落在有限亮区，硬边与柔过渡各有层次",
            "light": "小面积主光形成边界清楚的投影，暗侧保留少量环境反射；主光位置随行动调度",
            "palette": "炭黑与深冷灰占大面，暖铜只占局部受光物件；有限亮区保持自然物色与可辨层次",
        },
    },
    "graphic-high-chroma": {
        "label": "高饱和图形插画",
        "fixed_paths": ("style", "aesthetics", "palette"),
        "fields": {
            "style": "高饱和图形插画，用完整色块、明确轮廓与少量形内线条组织画面",
            "aesthetics": "先用大形和负形讲清动作，细节聚集在叙事焦点，边缘节奏有疏有密",
            "light": "明暗概括为统一方向的两至三级色面，投影跟随对象结构，不叠加摄影镜头炫光",
            "palette": "钴蓝为主色，朱红为次色，明黄作为小面积焦点；用少量纸白隔开高纯度色块",
            "material": "用哑光不透明色块区分布面与硬质表面：布边柔弯，硬物保留利落切角",
            "texture": "大色面保持平整；关键接触处只用少量轮廓转折、折线与短投影交代形体",
        },
    },
    "documentary-monochrome": {
        "label": "黑白纪实摄影",
        "fixed_paths": ("style", "aesthetics", "palette"),
        "fields": {
            "style": "黑白纪实摄影，以可读的行动瞬间、灰阶与真实环境细节构成叙事",
            "aesthetics": "保留现场关系与使用痕迹，通过明度分离主体，颗粒只作细微表面而非装饰",
            "light": "沿用现场可解释的光向，关键动作处亮暗清楚，高光和阴影都保留层次",
            "palette": "纯黑白灰阶，无局部彩色或色调染色；相邻对象用明度和纹理区分",
        },
    },
    "eastern-ink-space": {
        "label": "东方留白水墨",
        "fixed_paths": ("style", "aesthetics", "palette"),
        "fields": {
            "style": "东方留白水墨，以笔锋转折、墨色浓淡、干湿渗化和纸面留白表现形体",
            "aesthetics": "实处交代行动，虚处连接空间；疏密、断续与负形形成节奏，留白不自动绑定人物位置",
            "light": "以墨阶和纸面亮部概括统一明暗关系，受光侧疏淡、背光侧凝聚，不套用摄影轮廓灯",
            "palette": "纸白与五阶墨色为主体，淡赭仅用于少量环境笔触；不自动添加印章、题字或彩色边框",
            "material": "吸墨纸面与水墨：墨色浓处积墨，浅处透出纸地，边缘保留自然渗化",
            "texture": "粗糙边缘点到即止地留干笔飞白，远面用一层淡洗，纸白不铺满颗粒",
        },
    },
}
_FIXED = ("style", "aesthetics")


def list_directions() -> list[dict[str, Any]]:
    return [{"id": key, **deepcopy(item), "fixed_paths": list(item.get("fixed_paths", _FIXED))}
            for key, item in _DIRECTIONS.items()]


def apply_direction(brief: dict[str, Any]) -> dict[str, Any]:
    """Seed an explicitly selected direction without replacing authored surface choices."""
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
    fixed_paths = _DIRECTIONS[identity].get("fixed_paths", _FIXED)
    for path, value in _DIRECTIONS[identity]["fields"].items():
        existing = fields.get(path)
        if path in fixed_paths:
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
