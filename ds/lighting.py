"""Validate and describe an opt-in, camera-relative lighting plan.

Coordinates and settings are authored intentions. No light transport, exposure,
shadows, white balance, or rendered pixels are solved or measured by this module.
"""

from __future__ import annotations

from collections.abc import Collection
from math import isfinite
import re
from typing import Any

__all__ = [
    "format_light",
    "format_light_settings",
    "format_light_balance",
    "light_source_labels",
    "format_light_visual",
    "is_typed_light",
    "light_schema",
    "validate_light",
]

_BASE = "fields.light.value"
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
_TEXT_LIMIT = 800
_MAX_SOURCES = 24
_MAX_CHECKS = 16

_ROLES = {
    "key": "主光",
    "fill": "补光",
    "rim": "轮廓光",
    "background": "背景光",
    "practical": "画内实景灯",
}
_ROLE_ORDER = {role: i for i, role in enumerate(_ROLES)}

_MODIFIERS = {
    "bare": "裸光源",
    "softbox": "柔光箱",
    "diffusion": "扩散布或扩散面",
    "bounce": "反射面回光",
    "grid": "蜂巢限光",
    "snoot": "束光筒",
    "window": "窗面",
    "lampshade": "灯罩",
}
_QUALITIES = {
    "hard": "阴影边缘清晰而偏硬",
    "defined": "阴影边界可读，仍保留窄过渡",
    "soft": "阴影边缘柔和",
    "diffuse": "受光面过渡宽而漫散",
}
_FALLOFF = {
    "gentle": "离受照区域后缓慢退暗",
    "quick": "离受照区域后较快退暗",
    "localized": "亮区限在局部，不铺满环境",
}

_TARGET_CONTRACT = {
    "scene": ({"kind"}, {"kind"}),
    "subject": ({"kind", "id"}, {"kind", "id"}),
    "subjects": ({"kind", "ids"}, {"kind", "ids"}),
    "background": ({"kind"}, {"kind", "label"}),
    "prop": ({"kind", "label"}, {"kind", "label"}),
}
_TOP_FIELDS = {"lights", "description", "ambient", "reference_light", "checks"}
_SOURCE_FIELDS = {
    "id", "role", "target", "azimuth_deg", "elevation_deg", "label",
    "distance_m", "size_m", "relative_ev", "kelvin", "color", "modifier", "quality", "falloff",
}
_AMBIENT_FIELDS = {"description", "kelvin", "color"}
_ANGLE_FIELDS = ("azimuth_deg", "elevation_deg")
_NUMBERS = {
    "azimuth_deg": (-180, 180),
    "elevation_deg": (-90, 90),
    "distance_m": (0, 1000000),
    "size_m": (0, 1000000),
    "relative_ev": (-20, 20),
    "kelvin": (1000, 40000),
}
_NUMBER_LABEL = {
    "azimuth_deg": "方位角",
    "elevation_deg": "仰角",
    "distance_m": "到受照目标的距离",
    "size_m": "有效发光宽",
    "relative_ev": "相对曝光档意图",
    "kelvin": "参考色温",
}
_ROLE_ENUM_FIELDS = {
    "modifier": _MODIFIERS,
    "quality": _QUALITIES,
    "falloff": _FALLOFF,
}


def light_schema() -> dict[str, Any]:
    """Fresh JSON-safe description of the optional typed light field."""
    return {
        "legacy_accepted": True,
        "opt_in_key": "lights",
        "top_keys": sorted(_TOP_FIELDS),
        "required_keys": ["lights"],
        "max_lights": _MAX_SOURCES,
        "max_checks": _MAX_CHECKS,
        "light_keys": sorted(_SOURCE_FIELDS),
        "light_required_keys": ["id", "role", "target"],
        "angles": "每个光源填写一对 azimuth_deg 与 elevation_deg，只有画内实景灯可同时省略这两项。",
        "coordinates": (
            "以受照目标为中心、镜头所在方向（正前）为 0 度；正方位朝画面右侧，负方位朝画面左侧，"
            "正负 180 度均是正后方。仰角为正表示光从目标上方来，负值为下方。"
        ),
        "distance_and_size": (
            "distance_m 是发光面至目标的参考距离，size_m 是有效发光宽，单位米，须大于零。"
            "二者为摆位说明，不计算软硬、照度或衰减。"
        ),
        "reference": (
            "relative_ev 以 reference_light 所指的光源为唯一零档参照；参考光必须显式写 relative_ev:0。"
            "表达相对亮度意图，不给出实际照度或最终曝光。"
        ),
        "kelvin": "光源参考色温，不推断画面白平衡、显色偏差或实际颜色。",
        "ranges": {key: list(bounds) for key, bounds in _NUMBERS.items()},
        "roles": list(_ROLES),
        "modifiers": list(_MODIFIERS),
        "qualities": list(_QUALITIES),
        "falloff": list(_FALLOFF),
        "ambient_keys": sorted(_AMBIENT_FIELDS),
        "targets": {
            name: {"required": sorted(req), "allowed": sorted(keys)}
            for name, (req, keys) in _TARGET_CONTRACT.items()
        },
    }


def is_typed_light(value: Any) -> bool:
    """Recognize only explicit opt-in; earlier dicts and text remain unchanged."""
    return isinstance(value, dict) and "lights" in value


def _issue(code: str, path: str, message: str) -> dict[str, str]:
    return {"severity": "error", "code": code, "path": path, "message": message}


def _valid_text(value: Any) -> bool:
    if type(value) is not str or len(value) > _TEXT_LIMIT or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _id(value: Any) -> bool:
    return type(value) is str and bool(_ID.fullmatch(value))


def _extra(
    item: dict, allowed: Collection[str], path: str, issues: list[dict[str, str]]
) -> None:
    for key in sorted(item.keys() - allowed, key=repr):
        suffix = key if _valid_text(key) else "<无效键>"
        issues.append(_issue("LIGHT_UNKNOWN_KEY", f"{path}.{suffix}", "未知的布光字段。"))


def _text_fields(
    item: dict, keys: tuple[str, ...], path: str, issues: list[dict[str, str]]
) -> None:
    for key in keys:
        if key in item and not _valid_text(item[key]):
            issues.append(_issue(
                "LIGHT_INVALID_TEXT", f"{path}.{key}", f"请填写不超过 {_TEXT_LIMIT} 字符的非空 UTF-8 文本。",
            ))


def _numbers(
    item: dict, keys: Collection[str], path: str, issues: list[dict[str, str]]
) -> None:
    for key in keys:
        if key not in item:
            continue
        value = item[key]
        low, high = _NUMBERS[key]
        numeric = type(value) is int or (type(value) is float and isfinite(value))
        allowed_type = type(value) is int if key == "kelvin" else numeric
        exclusive = key in {"distance_m", "size_m"}
        if not allowed_type or not (low <= value <= high) or (exclusive and value == low):
            detail = f"大于 {low} 且不超过 {high}" if exclusive else f"在 {low} 到 {high} 之间"
            kind = "整数" if key == "kelvin" else "有限数值"
            issues.append(_issue(
                "LIGHT_INVALID_NUMBER", f"{path}.{key}", f"{_NUMBER_LABEL[key]}须为{detail}的{kind}。",
            ))


def _validate_target(
    target: Any, path: str, declared: set[str] | None, issues: list[dict[str, str]]
) -> None:
    if not isinstance(target, dict):
        issues.append(_issue("LIGHT_INVALID_TARGET", path, "受照目标须为带 kind 的对象。"))
        return
    kind = target.get("kind")
    if type(kind) is not str or kind not in _TARGET_CONTRACT:
        issues.append(_issue(
            "LIGHT_INVALID_TARGET", f"{path}.kind", "受照对象须为单人、多人、背景、道具或全场。",
        ))
        return
    required, allowed = _TARGET_CONTRACT[kind]
    _extra(target, allowed, path, issues)
    for key in sorted(required - target.keys()):
        issues.append(_issue("LIGHT_INVALID_TARGET", f"{path}.{key}", "该受照目标缺少必填属性。"))
    _text_fields(target, ("label",), path, issues)
    if kind == "subject" and "id" in target:
        identity = target["id"]
        if not _id(identity):
            issues.append(_issue("LIGHT_INVALID_TARGET", f"{path}.id", "主体 ID 必须使用有效的小写标识。"))
        elif declared is not None and identity not in declared:
            issues.append(_issue("LIGHT_UNKNOWN_SUBJECT", f"{path}.id", f"受照主体未声明：{identity}。"))
    elif kind == "subjects" and "ids" in target:
        names = target["ids"]
        if not isinstance(names, list) or not (2 <= len(names) <= 32):
            issues.append(_issue("LIGHT_INVALID_TARGET", f"{path}.ids", "多个受照主体须填写 2 到 32 个主体 ID。"))
            return
        seen: set[str] = set()
        for index, identity in enumerate(names):
            item_path = f"{path}.ids.{index}"
            if not _id(identity):
                issues.append(_issue("LIGHT_INVALID_TARGET", item_path, "主体 ID 必须使用有效的小写标识。"))
                continue
            if identity in seen:
                issues.append(_issue("LIGHT_DUPLICATE_TARGET_SUBJECT", item_path, f"受照主体重复：{identity}。"))
            if declared is not None and identity not in declared:
                issues.append(_issue("LIGHT_UNKNOWN_SUBJECT", item_path, f"受照主体未声明：{identity}。"))
            seen.add(identity)


def _validate_ambient(value: Any, issues: list[dict[str, str]]) -> None:
    path = f"{_BASE}.ambient"
    if not isinstance(value, dict) or not value:
        issues.append(_issue("LIGHT_INVALID_AMBIENT", path, "环境光须明确描述、参考色温或颜色中的至少一项。"))
        return
    _extra(value, _AMBIENT_FIELDS, path, issues)
    _text_fields(value, ("description", "color"), path, issues)
    _numbers(value, ("kelvin",), path, issues)


def _validate_checks(value: Any, issues: list[dict[str, str]]) -> None:
    path = f"{_BASE}.checks"
    if not isinstance(value, list) or len(value) > _MAX_CHECKS:
        issues.append(_issue("LIGHT_INVALID_CHECKS", path, f"复核项须为不超过 {_MAX_CHECKS} 条文本的数组。"))
        return
    for index, item in enumerate(value):
        if not _valid_text(item):
            issues.append(_issue("LIGHT_INVALID_TEXT", f"{path}.{index}", "画面复核项须为非空 UTF-8 文本。"))


def validate_light(
    value: Any, subject_ids: Collection[str] | None = None
) -> list[dict[str, str]]:
    """Validate declarations only; old light values do not opt in to this schema."""
    if not is_typed_light(value):
        return []
    declared = None if subject_ids is None else set(subject_ids)
    issues: list[dict[str, str]] = []
    _extra(value, _TOP_FIELDS, _BASE, issues)
    _text_fields(value, ("description",), _BASE, issues)
    if "ambient" in value:
        _validate_ambient(value["ambient"], issues)
    if "checks" in value:
        _validate_checks(value["checks"], issues)

    items = value["lights"]
    if not isinstance(items, list) or not 1 <= len(items) <= _MAX_SOURCES:
        return issues + [_issue("LIGHT_INVALID_LIST", f"{_BASE}.lights", f"光源须为包含 1 到 {_MAX_SOURCES} 项的数组。")]

    light_records: dict[str, tuple[int, dict]] = {}
    has_ev = False
    for index, light in enumerate(items):
        path = f"{_BASE}.lights.{index}"
        if not isinstance(light, dict):
            issues.append(_issue("LIGHT_INVALID_SOURCE", path, "光源须为含 id、role 和 target 的对象。"))
            continue
        _extra(light, _SOURCE_FIELDS, path, issues)
        _text_fields(light, ("label", "color"), path, issues)
        identity = light.get("id")
        if not _id(identity):
            issues.append(_issue("LIGHT_INVALID_ID", f"{path}.id", "光源 ID 必须使用有效的小写标识。"))
        elif identity in light_records:
            issues.append(_issue("LIGHT_DUPLICATE_ID", f"{path}.id", f"光源 ID 重复：{identity}。"))
        else:
            light_records[identity] = (index, light)
        role = light.get("role")
        if type(role) is not str or role not in _ROLES:
            issues.append(_issue("LIGHT_INVALID_ROLE", f"{path}.role", "请选择主、补、轮廓、背景或画内实景灯。"))

        angles = [key for key in _ANGLE_FIELDS if key in light]
        if len(angles) != 2 and (angles or role != "practical"):
            issues.append(_issue(
                "LIGHT_MISSING_ANGLES", path, "方位角和仰角须成对出现；只有画内实景灯可同时省略。",
            ))
        _numbers(light, _NUMBERS, path, issues)
        for key, options in _ROLE_ENUM_FIELDS.items():
            if key in light and (type(light[key]) is not str or light[key] not in options):
                issues.append(_issue("LIGHT_INVALID_MODE", f"{path}.{key}", f"请选用下列代码：{'、'.join(options)}。"))
        has_ev |= "relative_ev" in light
        _validate_target(light.get("target"), f"{path}.target", declared, issues)

    ref_path = f"{_BASE}.reference_light"
    if "reference_light" not in value and has_ev:
        issues.append(_issue("LIGHT_EV_REFERENCE_REQUIRED", ref_path, "填写相对档位时必须声明唯一的参考光源 ID。"))
    if "reference_light" in value:
        reference = value["reference_light"]
        if not _id(reference):
            issues.append(_issue("LIGHT_INVALID_ID", ref_path, "参考光须使用有效的光源 ID。"))
        elif reference not in light_records:
            issues.append(_issue("LIGHT_UNKNOWN_REFERENCE", ref_path, f"没有 ID 为 {reference} 的光源。"))
        else:
            index, record = light_records[reference]
            ev = record.get("relative_ev")
            if type(ev) not in (int, float) or ev != 0:
                issues.append(_issue(
                    "LIGHT_REFERENCE_NOT_ZERO", f"{_BASE}.lights.{index}.relative_ev",
                    "参考光须显式填写 relative_ev: 0，其余相对档位才具有共同基准。",
                ))
    return issues


def _checked(value: Any) -> None:
    issues = validate_light(value)
    if issues:
        raise ValueError(f"{issues[0]['path']}：{issues[0]['message']}")


def _legacy_format(value: Any) -> str:
    """Best-effort direct use; compiler retains its original legacy formatting."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "；".join(
            f"{key}：{item}" for key, item in value.items()
            if _valid_text(key) and type(item) in (str, int, float, bool)
        )
    return ""


def _ordered(sources: list[dict]) -> list[dict]:
    return sorted(sources, key=lambda item: _ROLE_ORDER[item["role"]])


def light_source_labels(value: Any) -> dict[str, str]:
    """One readable, unique source name for rig, parameters and bound effects.

    Source IDs remain internal when the rig supplies enough context for names.
    Tolerate partial records here: validators own malformed-rig diagnostics.
    """
    from collections import Counter
    sources = value.get("lights") if isinstance(value, dict) else None
    if not isinstance(sources, list):
        return {}
    base = {}
    for index, light in enumerate(sources, 1):
        if not isinstance(light, dict) or not _id(light.get("id")):
            continue
        role = light.get("role")
        role = _ROLES.get(role, "光源") if isinstance(role, str) else "光源"
        label = light.get("label")
        if _valid_text(label):
            title = label.strip()
            if role != "光源" and role not in title:
                title = f"{role} {title}"
        else:
            azimuth, elevation = light.get("azimuth_deg"), light.get("elevation_deg")
            if (type(azimuth) in (int, float) and -180 <= azimuth <= 180
                    and type(elevation) in (int, float) and -90 <= elevation <= 90):
                title = f"{role}（方位 {azimuth:g}°，仰角 {elevation:g}°）"
            else:
                title = f"{role}（灯组第 {index} 项）"
        base[light["id"]] = (title, index)
    counts = Counter(title for title, _ in base.values())
    reserved = set(counts)
    result = {}
    for identity, (title, index) in base.items():
        if counts[title] > 1:
            suffix = f"（灯组第 {index} 项）"
            unique = title + suffix
            while unique in reserved:
                unique += suffix
            title = unique
            reserved.add(title)
        result[identity] = title
    return result


def _target_label(target: dict) -> str:
    kind = target["kind"]
    if kind == "subject":
        return f"主体 {target['id']}"
    if kind == "subjects":
        return f"主体 {'、'.join(target['ids'])}"
    if kind == "scene":
        return "全场"
    label = target.get("label")
    return ("背景" if kind == "background" else "道具") + (f"「{label}」" if label else "")


def _direction_parts(azimuth: float, elevation: float) -> tuple[str, str | None]:
    """Qualitative labels for the visual passage; explicitly authored angles are kept late."""
    if elevation == 90:
        return "正上方", None
    if elevation == -90:
        return "正下方", None

    extent = abs(azimuth)
    side = "右" if azimuth >= 0 else "左"
    if extent < 15:
        direction = "镜头前侧"
    elif extent < 75:
        direction = f"画面{side}前方"
    elif extent <= 105:
        direction = f"画面{side}侧"
    elif extent <= 165:
        direction = f"画面{side}后方"
    else:
        direction = "正后方"
    if elevation > 0:
        return direction, "高于受照目标"
    if elevation < 0:
        return direction, "低于受照目标"
    return direction, "与受照目标同高"


def _local_direction(azimuth: float, elevation: float) -> str:
    direction, height = _direction_parts(azimuth, elevation)
    return f"{direction}，{height}" if height else direction


def _clauses(parts: list[str]) -> str:
    result = ""
    for part in parts:
        if result and not result.rstrip().endswith(("。", "；", "！", "？", ".", ";", "!", "?")):
            result += "；"
        result += part
    return result


def _visual(value: dict, *, compact: bool = False, subject_labels: dict | None = None, visual_only: bool = False, generated_direction_ids: frozenset[str] = frozenset()) -> str:
    parts = [value["description"]] if "description" in value else []
    names = light_source_labels(value)
    for light in _ordered(value["lights"]):
        target = light['target']
        label = _target_label(target)
        if compact and subject_labels:
            if target['kind'] == 'subject':
                label = subject_labels.get(target['id'], label)
            elif target['kind'] == 'subjects':
                label = '、'.join(subject_labels.get(identity, f"主体 {identity}") for identity in target['ids'])
        section = [f"照向{label}"]
        if "azimuth_deg" in light:
            # The synthetic display name already exactly represents both
            # qualitative direction facts. Keep authored titles untouched:
            # their prose does not prove a physical direction.
            if light["id"] not in generated_direction_ids:
                direction, height = _direction_parts(light['azimuth_deg'], light['elevation_deg'])
                section.append(f"由{direction}照入")
                if height:
                    section.append(f"光源{height}")
        elif light["role"] == "practical":
            section.append("发光体在画内可见")
        if "modifier" in light:
            section.append(f"以{_MODIFIERS[light['modifier']]}塑形")
        if "quality" in light:
            section.append(_QUALITIES[light["quality"]])
        if "color" in light:
            section.append(f"光色为{light['color']}")
        if "falloff" in light:
            section.append(_FALLOFF[light["falloff"]])
        if compact:
            if "kelvin" in light:
                section.append(f"参考色温 {_number_text(light['kelvin'])} K")
            if "relative_ev" in light:
                ev = light['relative_ev']
                reference = names[value['reference_light']]
                if light['id'] == value['reference_light']:
                    if not visual_only:
                        section.append("作为相对亮度基准")
                elif ev == 0:
                    section.append(f"照明强弱意图与{reference}相当")
                else:
                    # EV difference is a declared relative exposure intent, not
                    # a measurement of emitted light or resulting image pixels.
                    strength = "较强" if ev > 0 else "较弱"
                    ratio = 2 ** ev
                    if abs(ev) < .1:
                        section.append(f"照明意图略{'强' if ev > 0 else '弱'}于{reference}")
                    elif ratio < .001 or ratio > 1000:
                        section.append(f"照明意图远{'强' if ev > 0 else '弱'}于{reference}")
                    elif visual_only:
                        degree = "略" if abs(ev) < .5 else "明显" if abs(ev) >= 1.5 else ""
                        section.append(f"光照强度比{reference}{degree}{strength}")
                    elif ev > 0:
                        section.append(f"比{reference}{strength}，相对亮度意图约为其 {ratio:.3g} 倍")
                    else:
                        section.append(f"比{reference}{strength}，相对亮度意图约为其 {ratio*100:.3g}%")
        parts.append(f"{names[light['id']]}：{'，'.join(section)}")
    if ambient := value.get("ambient"):
        metadata = [ambient[key] for key in ("description", "color") if key in ambient]
        if metadata:
            parts.append(f"环境光：{_clauses(metadata)}")
        # Color temperature is a source reference, not a prediction of hue.
        if compact and "kelvin" in ambient:
            parts.append(f"环境光参考色温 {_number_text(ambient['kelvin'])} K")
    if not compact:
        for check in value.get("checks", []):
            parts.append(f"复核：{check}")
    return _clauses(parts)


def _number_text(value: int | float, *, signed: bool = False) -> str:
    if value == 0:
        return "0"
    # Keep significant supplied values instead of imposing pixel-like rounding.
    text = str(value)
    if isinstance(value, float) and text.endswith(".0"):
        text = text[:-2]
    return f"+{text}" if signed and value > 0 else text


def _settings(value: dict, *, balance_only: bool = False) -> str:
    parts = []
    names = light_source_labels(value)
    reference = value.get("reference_light")
    if reference:
        title = names[reference]
        parts.append(f"档位参照：{title}；相对档位是以该光源为零点的亮度意图，不预估成图实际曝光")
    for light in _ordered(value["lights"]):
        params = []
        if not balance_only and "azimuth_deg" in light:
            params.append(f"方位 {_number_text(light['azimuth_deg'], signed=True)}°")
            params.append(f"仰角 {_number_text(light['elevation_deg'], signed=True)}°")
        if not balance_only and "distance_m" in light:
            params.append(f"距受照目标 {_number_text(light['distance_m'])} m")
        if not balance_only and "size_m" in light:
            params.append(f"有效发光宽 {_number_text(light['size_m'])} m")
        if "kelvin" in light:
            params.append(f"参考色温 {_number_text(light['kelvin'])} K")
        if "relative_ev" in light:
            params.append(f"{'相对亮度' if balance_only else '相对档位'} {_number_text(light['relative_ev'], signed=True)} EV")
        if params:
            parts.append(f"{names[light['id']]}：{'，'.join(params)}")
    if (ambient := value.get("ambient")) and "kelvin" in ambient:
        parts.append(f"环境光参考色温 {_number_text(ambient['kelvin'])} K")
    return _clauses(parts)


def format_light_visual(value: Any) -> str:
    """Return natural visual directions; no computed brightness or inferred hue."""
    if not is_typed_light(value):
        return _legacy_format(value)
    _checked(value)
    return _visual(value)


def format_light_compact(value: Any, *, subject_labels: dict | None = None, visual_only: bool = False, generated_direction_ids: frozenset[str] = frozenset()) -> str:
    """Render visible direction, color reference and relative illumination intent once."""
    if not is_typed_light(value):
        return _legacy_format(value)
    _checked(value)
    return _visual(value, compact=True, subject_labels=subject_labels, visual_only=visual_only,
                   generated_direction_ids=generated_direction_ids)


def compact_light_label(light: dict) -> str:
    """Name an unnamed source in a model-only copy without raw angle notation."""
    if "azimuth_deg" not in light:
        return "画内实景灯"
    direction = _local_direction(light['azimuth_deg'], light['elevation_deg'])
    return direction.replace("画面", "").replace("，高于受照目标", "高位").replace(
        "，低于受照目标", "低位").replace("，与受照目标同高", "同高")


def format_light_settings(value: Any) -> str:
    """Return the literal typed settings for late placement in a prompt."""
    if not is_typed_light(value):
        return ""
    _checked(value)
    return _settings(value)


def format_light_balance(value: Any) -> str:
    """Only the authored relative illumination and color references, not setup."""
    if not is_typed_light(value):
        return ""
    _checked(value)
    return _settings(value, balance_only=True)


def format_light(value: Any) -> str:
    """Return all declared visual and technical guidance in a traceable text."""
    if not is_typed_light(value):
        return _legacy_format(value)
    _checked(value)
    visual, settings = _visual(value), _settings(value)
    return f"{visual}\n灯光参数：{settings}" if settings else visual
