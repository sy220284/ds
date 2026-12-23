"""Optional authored environment, wardrobe and palette contract for SceneSpec.

Only explicit wind tags participate in wind checks. There is no image
inspection, drape calculation, or inference from natural-language movement.
"""

from __future__ import annotations

import re
from typing import Any

from .wardrobe_items import CONSTRUCTION, GARMENT_TEXT, ACCESSORY_TEXT, LOCATIONS

__all__ = ["describe_look", "look_schema", "validate_look"]

_BASE = "production.look"
_MISSING = object()
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
_SUBJECT = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.[a-z][a-z0-9_]*")
_ROLE = {"dominant": "主色", "secondary": "辅色", "accent": "点色", "neutral": "中性色"}
_STRENGTH = {"light": "微风", "moderate": "中等风", "strong": "强风"}
_DIRECTION = {
    "left_to_right": "由画面左向右",
    "right_to_left": "由画面右向左",
    "front_to_back": "由镜头一侧向画面深处",
    "back_to_front": "由背景方向向镜头一侧",
    "front_left_to_back_right": "由画面左前方吹向右后方",
    "front_right_to_back_left": "由画面右前方吹向左后方",
    "back_left_to_front_right": "由画面左后方吹向右前方",
    "back_right_to_front_left": "由画面右后方吹向左前方",
}
_WIND_PATH = f"{_BASE}.environment.wind"
_GARMENT_PROPERTIES = (
    ("cut", "版型"),
    ("material", "材质"),
    ("pattern", "纹样"),
    ("colors", "局部色"),
    ("wind_response", "受风"),
    ("motion", "动作造成"),
    *GARMENT_TEXT.items(),
    ("construction", "结构"),
)


def look_schema() -> dict[str, Any]:
    return {
        "path": _BASE,
        "environment": {
            "optional_fields": ["time", "weather", "wind"],
            "wind": {
                "states": ["still", "present"],
                "directions": list(_DIRECTION),
                "strengths": list(_STRENGTH),
                "coordinate_system": "按画面及镜头方向。present 时声明方向，still 时不带方向或强度。",
            },
        },
        "palette": {
            "type": "color_id → {color:文本, role:枚举, region?:文本}",
            "roles": list(_ROLE),
        },
        "subjects": {
            "type": "已声明主体 ID → 造型",
            "optional_fields": ["garments", "accessories", "hair_wind_response", "hair_motion"],
            "garment_required": ["id", "region"],
            "garment_optional": [name for name, _ in _GARMENT_PROPERTIES],
            "local_colors": "服装或配饰部位名 → palette 中的色 ID",
            "construction": dict(CONSTRUCTION),
            "accessory_locations": dict(LOCATIONS),
            "accessory_required": ["id", "location", "state"],
            "accessory_optional": [*ACCESSORY_TEXT, "count", "colors"],
        },
        "wind_scope": (
            "发丝与衣料的 wind_response 使用同一已声明环境风。"
            "motion 与 hair_motion 单独描述主体动作，不当作吹风。"
        ),
    }


def _lookup(scene: Any) -> Any:
    production = scene.get("production") if type(scene) is dict else None
    return production.get("look", _MISSING) if type(production) is dict else _MISSING


def _issue(code: str, path: str, message: str, *related: str) -> dict[str, Any]:
    return {"severity": "error", "code": code, "path": path, "message": message,
            "related_paths": sorted(set(related) - {path})}


def _text(value: Any) -> bool:
    if type(value) is not str or not value.strip() or len(value) > 512:
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _id(value: Any) -> bool:
    return type(value) is str and bool(_ID.fullmatch(value))


def _path(parent: str, key: Any) -> str:
    return f"{parent}.{key if _text(key) else '<无效键>'}"


def _extra(item: dict, allowed: set[str], path: str, errors: list[dict]) -> None:
    for key in item.keys() - allowed:
        errors.append(_issue("LOOK_UNKNOWN_KEY", _path(path, key), "未知的造型属性。"))


def _texts(item: dict, names: tuple[str, ...], path: str, errors: list[dict]) -> None:
    for name in names:
        if name in item and not _text(item[name]):
            errors.append(_issue("LOOK_INVALID_TEXT", f"{path}.{name}", "须填写非空、最多 512 字符的 UTF-8 文本。"))


def _declared_subjects(scene: dict) -> set[str]:
    fields = scene.get("fields")
    if type(fields) is not dict:
        return set()
    result = {
        match[1] for key in fields
        if type(key) is str and (match := _SUBJECT.fullmatch(key))
    }
    if any(type(key) is str and key.startswith("character.") for key in fields):
        result.add("main")
    return result


def _environment(value: Any, errors: list[dict]) -> str | None:
    root = f"{_BASE}.environment"
    if type(value) is not dict or not value:
        errors.append(_issue("LOOK_INVALID_ENVIRONMENT", root, "环境至少填写时段、天气或风况之一。"))
        return None
    _extra(value, {"time", "weather", "wind"}, root, errors)
    _texts(value, ("time", "weather"), root, errors)
    if "wind" not in value:
        return None
    wind = value["wind"]
    if type(wind) is not dict:
        errors.append(_issue("LOOK_INVALID_WIND", _WIND_PATH, "风况须包含 state。"))
        return "invalid"
    _extra(wind, {"state", "direction", "strength"}, _WIND_PATH, errors)
    state = wind.get("state")
    if state not in ("still", "present"):
        errors.append(_issue("LOOK_INVALID_WIND", f"{_WIND_PATH}.state", "风况只可写 still 或 present。"))
        return "invalid"
    if state == "still":
        for key in ("direction", "strength"):
            if key in wind:
                errors.append(_issue("LOOK_STILL_WIND_DETAIL", f"{_WIND_PATH}.{key}", "无风不能指定方向或强度。"))
    else:
        direction = wind.get("direction")
        if type(direction) is not str or direction not in _DIRECTION:
            errors.append(_issue("LOOK_WIND_DIRECTION", f"{_WIND_PATH}.direction", "有风时须从画面风向选项中明确一项。"))
        if "strength" in wind and (type(wind["strength"]) is not str or wind["strength"] not in _STRENGTH):
            errors.append(_issue("LOOK_WIND_STRENGTH", f"{_WIND_PATH}.strength", "风力只可写 light、moderate 或 strong。"))
    return state


def _palette(value: Any, errors: list[dict]) -> set[str]:
    path = f"{_BASE}.palette"
    if type(value) is not dict or not 1 <= len(value) <= 32:
        errors.append(_issue("LOOK_INVALID_PALETTE", path, "色板须为含 1 到 32 色的色 ID 对象。"))
        return set()
    refs: set[str] = set()
    for key, item in value.items():
        here = _path(path, key)
        if not _id(key):
            errors.append(_issue("LOOK_INVALID_COLOR_ID", here, "色 ID 只允许小写字母、数字、下划线与连接号。"))
            continue
        refs.add(key)
        if type(item) is not dict:
            errors.append(_issue("LOOK_INVALID_COLOR", here, "颜色须包含 color 与 role。"))
            continue
        _extra(item, {"color", "role", "region"}, here, errors)
        _texts(item, ("region",), here, errors)
        if not _text(item.get("color")):
            errors.append(_issue("LOOK_INVALID_COLOR", f"{here}.color", "请填写可见色名或色值。"))
        role = item.get("role")
        if type(role) is not str or role not in _ROLE:
            errors.append(_issue("LOOK_INVALID_COLOR_ROLE", f"{here}.role", "颜色角色只可写 dominant、secondary、accent 或 neutral。"))
    return refs


def _require_wind(path: str, wind: str | None, errors: list[dict]) -> None:
    if wind is None:
        errors.append(_issue("LOOK_WIND_UNDECLARED", path, "受风变化需要共同的环境风况；主体自身运动请使用 motion。", _WIND_PATH))
    elif wind == "still":
        errors.append(_issue("LOOK_WIND_DISABLED", path, "环境写为无风，不能再给衣料或头发安排受风变化。", _WIND_PATH))


def _garments(value: Any, path: str, wind: str | None, palette: set[str], errors: list[dict]) -> None:
    if type(value) is not list or not 1 <= len(value) <= 16:
        errors.append(_issue("LOOK_INVALID_GARMENTS", path, "服装须为包含 1 到 16 件的数组。"))
        return
    garment_ids: set[str] = set()
    for index, garment in enumerate(value):
        here = f"{path}.{index}"
        if type(garment) is not dict:
            errors.append(_issue("LOOK_INVALID_GARMENT", here, "服装须是含 id 与 region 的对象。"))
            continue
        keys = {key for key, _ in _GARMENT_PROPERTIES}
        _extra(garment, {"id", "region", *keys}, here, errors)
        gid = garment.get("id")
        if not _id(gid):
            errors.append(_issue("LOOK_INVALID_GARMENT_ID", f"{here}.id", "每件服装须有有效的小写 ID。"))
        elif gid in garment_ids:
            errors.append(_issue("LOOK_DUPLICATE_GARMENT", f"{here}.id", "同一主体的服装 ID 不能重复。"))
        else:
            garment_ids.add(gid)
        if not _text(garment.get("region")):
            errors.append(_issue("LOOK_INVALID_GARMENT_REGION", f"{here}.region", "请明确服装所在区域，例如上身或领口。"))
        _texts(garment, ("cut", "material", "pattern", "wind_response", "motion", *GARMENT_TEXT), here, errors)
        if "kind" in garment and garment["kind"] not in ("garment", "footwear", "hosiery"):
            errors.append(_issue("LOOK_INVALID_GARMENT_KIND", f"{here}.kind", "服装类别只可写 garment、footwear、hosiery。"))
        if "construction" in garment:
            construction = garment["construction"]
            if type(construction) is not dict or not construction:
                errors.append(_issue("LOOK_INVALID_CONSTRUCTION", f"{here}.construction", "结构须为已定义部位到文本的对象，见 wardrobe schema。"))
            else:
                kind = garment.get("kind", "garment")
                allowed = ({"shoe_type", "toe", "sole", "opening", "fastening", "shaft"} if kind == "footwear"
                           else {"sock_length"} if kind == "hosiery"
                           else {"collar", "sleeve", "waist", "hem", "skirt", "closure", "pocket"})
                _extra(construction, allowed, f"{here}.construction", errors)
                _texts(construction, tuple(allowed), f"{here}.construction", errors)
        if not (keys - {"kind"}).intersection(garment):
            errors.append(_issue("LOOK_EMPTY_GARMENT", here, "请填写至少一项可见的服装细节。"))
        if "wind_response" in garment and _text(garment["wind_response"]):
            _require_wind(f"{here}.wind_response", wind, errors)
        if "colors" not in garment:
            continue
        local = garment["colors"]
        color_path = f"{here}.colors"
        if type(local) is not dict or not 1 <= len(local) <= 16:
            errors.append(_issue("LOOK_INVALID_LOCAL_COLORS", color_path, "局部配色须是服装部位名到色板 ID 的对象。"))
            continue
        for part, color_id in local.items():
            current = _path(color_path, part)
            if not _text(part):
                errors.append(_issue("LOOK_INVALID_COLOR_REGION", current, "局部颜色必须指明服装部位。"))
            if not _id(color_id) or color_id not in palette:
                errors.append(_issue("LOOK_UNKNOWN_COLOR", current, "局部配色引用了未声明的色板 ID。", f"{_BASE}.palette"))


def _accessories(value, path, palette, errors):
    if type(value) is not list or not 1 <= len(value) <= 24:
        errors.append(_issue("LOOK_INVALID_ACCESSORIES", path, "配饰须为 1–24 个项目的数组。"))
        return
    ids, occupied = set(), {}
    for index, item in enumerate(value):
        here = f"{path}.{index}"
        if type(item) is not dict:
            errors.append(_issue("LOOK_INVALID_ACCESSORY", here, "配饰须包含 id、location、state。")); continue
        _extra(item, {"id","location","state","count","colors",*ACCESSORY_TEXT}, here, errors)
        identity = item.get("id")
        if not _id(identity) or identity in ids:
            errors.append(_issue("LOOK_INVALID_ACCESSORY_ID", here+".id", "配饰 ID 须有效且不重复。"))
        else: ids.add(identity)
        location = item.get("location")
        if type(location) is not str or location not in LOCATIONS:
            errors.append(_issue("LOOK_INVALID_ACCESSORY_LOCATION", here+".location", "请从 wardrobe schema 的位置选项选择。"))
        else:
            slots = ["left_ear", "right_ear"] if location == "both_ears" else [location]
            for slot in slots:
                if slot in occupied:
                    errors.append(_issue("LOOK_ACCESSORY_LOCATION_CONFLICT", here+".location", "同一位置已有配饰或明确无配饰；请调整现有项目，而非覆盖或叠加。",occupied[slot]))
                occupied[slot]=here
        if item.get("state") not in ("present", "absent"):
            errors.append(_issue("LOOK_INVALID_ACCESSORY_STATE", here+".state", "state 只可为 present 或 absent。"))
        if item.get("state") == "present" and not set(ACCESSORY_TEXT).intersection(item):
            errors.append(_issue("LOOK_EMPTY_ACCESSORY", here, "佩戴中的配饰至少填写名称、形状或材质等可见细节。"))
        _texts(item, tuple(ACCESSORY_TEXT), here, errors)
        if "count" in item and (type(item["count"]) is not int or not 1 <= item["count"] <= 16):
            errors.append(_issue("LOOK_INVALID_ACCESSORY_COUNT", here+".count", "数量须为 1–16 的整数；不佩戴请用 state:absent。"))
        if "colors" in item:
            colors = item["colors"]
            if type(colors) is not dict or not 1 <= len(colors) <= 16:
                errors.append(_issue("LOOK_INVALID_LOCAL_COLORS", here+".colors", "配饰局部配色须为部位到已声明色板 ID 的对象。"))
            else:
                for region, color in colors.items():
                    if not _text(region) or not _id(color) or color not in palette:
                        errors.append(_issue("LOOK_UNKNOWN_COLOR", here+".colors", "请明确配饰部位并引用已声明色板 ID。"))


def _subjects(value: Any, declared: set[str], wind: str | None, palette: set[str], errors: list[dict]) -> None:
    path = f"{_BASE}.subjects"
    if type(value) is not dict or not 1 <= len(value) <= 32:
        errors.append(_issue("LOOK_INVALID_SUBJECTS", path, "主体造型须为含 1 到 32 人的 ID 对象。"))
        return
    for key, item in value.items():
        here = _path(path, key)
        if not _id(key) or key not in declared:
            errors.append(_issue("LOOK_UNKNOWN_SUBJECT", here, "造型须绑定场景中已声明的主体 ID。", "fields"))
        if type(item) is not dict or not item:
            errors.append(_issue("LOOK_INVALID_SUBJECT", here, "主体须填写服装、头发受风或自身动作中的一项。"))
            continue
        _extra(item, {"garments", "accessories", "hair_wind_response", "hair_motion"}, here, errors)
        _texts(item, ("hair_wind_response", "hair_motion"), here, errors)
        if "hair_wind_response" in item and _text(item["hair_wind_response"]):
            _require_wind(f"{here}.hair_wind_response", wind, errors)
        if "garments" in item:
            _garments(item["garments"], f"{here}.garments", wind, palette, errors)
        if "accessories" in item:
            _accessories(item["accessories"], f"{here}.accessories", palette, errors)
        garment_ids = {x.get("id") for x in item.get("garments", []) if type(x) is dict and _id(x.get("id"))} if type(item.get("garments", [])) is list else set()
        if type(item.get("accessories")) is list:
            for index, accessory in enumerate(item["accessories"]):
                if type(accessory) is dict and _id(accessory.get("id")) and accessory["id"] in garment_ids:
                    errors.append(_issue("LOOK_DUPLICATE_ITEM", f"{here}.accessories.{index}.id", "同一主体服装与配饰的项目 ID 也不能重复。"))


def validate_look(scene: Any) -> list[dict[str, Any]]:
    """Validate the optional look without changing other scene instructions."""
    look = _lookup(scene)
    if look is _MISSING:
        return []
    if type(look) is not dict or not look:
        return [_issue("LOOK_INVALID_CONTRACT", _BASE, "造型规格须填写环境、色板或主体造型中的一项。")]
    errors: list[dict] = []
    _extra(look, {"environment", "palette", "subjects"}, _BASE, errors)
    wind = _environment(look["environment"], errors) if "environment" in look else None
    palette = _palette(look["palette"], errors) if "palette" in look else set()
    if "subjects" in look:
        _subjects(look["subjects"], _declared_subjects(scene), wind, palette, errors)
    return sorted(errors, key=lambda issue: (issue["path"], issue["code"], issue["message"]))


def describe_look(scene: Any) -> list[str]:
    """Describe the validated visible look. No numeric airflow or rendering inference."""
    look = _lookup(scene)
    if look is _MISSING:
        return []
    if errors := validate_look(scene):
        raise ValueError(f"{errors[0]['path']}：{errors[0]['message']}")
    from .wardrobe_facts import visible_wardrobe
    look, _ = visible_wardrobe(scene)
    parts: list[str] = []
    if environment := look.get("environment"):
        conditions = [environment[key] for key in ("time", "weather") if key in environment]
        if wind := environment.get("wind"):
            if wind["state"] == "still":
                conditions.append("环境无风")
            else:
                conditions.append(f"{_STRENGTH.get(wind.get('strength'), '风')}{_DIRECTION[wind['direction']]}")
        parts.append(f"环境：{'，'.join(conditions)}")
    palette = look.get("palette", {})
    if palette:
        role_order = {name: n for n, name in enumerate(_ROLE)}
        colors = []
        for key in sorted(palette, key=lambda key: (role_order[palette[key]["role"]], key)):
            color = palette[key]
            zone = f"（用于{color['region']}）" if "region" in color else ""
            colors.append(f"{_ROLE[color['role']]}{color['color']}{zone}")
        parts.append(f"色板：{'，'.join(colors)}")
    for identity, item in sorted(look.get("subjects", {}).items()):
        for garment in item.get("garments", []):
            details = []
            for name, label in _GARMENT_PROPERTIES:
                if name not in garment:
                    continue
                value = garment[name]
                if name == "colors":
                    value = "、".join(f"{region}{palette[key]['color']}" for region, key in sorted(value.items()))
                elif name == "construction":
                    value = "、".join(f"{CONSTRUCTION[key]}：{text}" for key, text in value.items())
                elif name == "kind":
                    value = {"garment":"衣装", "footwear":"鞋履", "hosiery":"袜类"}[value]
                details.append(f"{label}：{value}")
            parts.append(f"主体 {identity} 服装（{garment['region']}）：{'；'.join(details)}")
        for accessory in item.get("accessories", []):
            location = LOCATIONS[accessory["location"]]
            if accessory["state"] == "absent":
                parts.append(f"主体 {identity} {location}不佩戴配饰")
                continue
            details = [f"{label}：{accessory[key]}" for key, label in ACCESSORY_TEXT.items() if key in accessory]
            if "count" in accessory:
                details.append(f"数量：{accessory['count']}")
            if "colors" in accessory:
                details.append("局部色：" + "、".join(f"{region}{palette[key]['color']}" for region,key in accessory["colors"].items()))
            parts.append(f"主体 {identity} 配饰（{location}）：{'；'.join(details)}")
        hair = [f"{label}：{item[name]}" for name, label in
                (("hair_wind_response", "受风"), ("hair_motion", "动作造成")) if name in item]
        if hair:
            parts.append(f"主体 {identity} 头发：{'；'.join(hair)}")
    return parts
