"""Single-frame, opt-in global look controls on the existing SceneSpec fields."""
from __future__ import annotations

import re
from typing import Any

CONTROL_FIELDS = frozenset(("light", "palette", "material", "texture", "style", "post"))
_ACTIVE = ("specified", "inherited", "variable")
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_ZONE = {"lit": "受光区", "shade": "暗区", "transition": "明暗过渡区"}
_LIGHT_ROLE = {"key": "主光", "fill": "补光", "rim": "轮廓光", "background": "背景光", "practical": "实景灯"}
_EDGE = {"hard": "硬边", "defined": "边界清楚", "soft": "柔边", "diffuse": "漫散边缘"}
_REFLECTION = {"mirror": "镜面反射", "specular": "定向高光", "diffuse": "漫反射", "colored_bounce": "有色反光"}
_COLOR = {"object": "固有色", "light": "光源色", "ambient": "环境光色", "reflection": "反射色"}
_TINT = {"neutral": "中性偏色", "green": "偏绿", "magenta": "偏洋红"}
_MEDIUM = {"photography": "摄影", "illustration": "插画", "3d": "三维渲染", "ink": "水墨",
           "collage": "拼贴", "vector": "矢量图形"}
_POST = {"exposure": "曝光调整", "contrast": "反差调整", "saturation": "饱和度调整",
         "sharpen": "锐化", "denoise": "降噪", "grain": "颗粒", "blur": "柔化或模糊",
         "composite": "局部合成"}
_STRENGTH = {"subtle": "轻微", "moderate": "适中", "strong": "明显"}
_WHOLE = {"whole_frame", "whole frame", "全局", "整幅", "整幅画面", "全画面", "整个画面", "整张"}
_TYPES = {
    "light": {
        "zones": (("region", "role"), {"region": "text", "role": _ZONE, "source_light": "id", "description": "text"}),
        "shadows": (("caster", "receiver"), {"caster": "text", "receiver": "text", "source_light": "id",
                                               "direction": "text", "edge": _EDGE, "description": "text"}),
        "reflections": (("source", "receiver", "kind"), {"source": "text", "receiver": "text", "kind": _REFLECTION,
                                                           "source_light": "id", "color": "text", "description": "text"}),
    },
    "palette": {
        "colors": (("kind", "region", "color"), {"kind": _COLOR, "region": "text", "color": "text",
                                                  "source_light": "id", "description": "text"}),
        "white_balance": ((), {"kelvin": "kelvin", "tint": _TINT, "description": "text"}),
    },
    "material": {
        "surfaces": (("id", "region", "material"), {"id": "id", "region": "text", "material": "text",
                                                     "finish": "text", "roughness": "unit", "opacity": "unit",
                                                     "reflectivity": "unit", "description": "text"}),
    },
    "texture": {
        "surfaces": ((), {"surface_id": "id", "region": "text", "pattern": "text", "scale": "text",
                          "direction": "text", "density": "text", "detail": "text"}),
    },
    "style": {
        "regions": (("region",), {"region": "text", "medium": _MEDIUM, "rendering": "text",
                                 "linework": "text", "edge": "text", "detail": "text"}),
    },
    "post": {
        "regions": (("region", "adjustments"), {"region": "text", "adjustments": "adjustments"}),
    },
}
_ADJUSTMENT = {"kind": _POST, "strength": _STRENGTH, "description": "text"}
_MAX_ROWS = 24
_MAX_ADJUST = 8


def global_look_controls_schema() -> dict[str, Any]:
    def key_schema(spec: Any) -> Any:
        if isinstance(spec, dict):
            return {"enum": list(spec)}
        if spec == "unit":
            return {"type": "number", "min": 0, "max": 1, "unit": "相对应的创作参考量，不是实物测量值"}
        if spec == "kelvin":
            return {"type": "number", "min": 1000, "max": 40000, "unit": "K"}
        if spec == "adjustments":
            return {"type": "array", "min": 1, "max": _MAX_ADJUST, "required": ["kind"],
                    "keys": {key: key_schema(value) for key, value in _ADJUSTMENT.items()}}
        if spec == "id":
            return {"type": "string", "pattern": _ID.pattern}
        return {"type": "string", "min_length": 1, "max_length": 400}

    return {
        "opt_in_key": "controls",
        "defaults": None,
        "fields": {
            path: {key: {**({"type": "object"} if key == "white_balance"
                            else {"type": "array", "min": 1, "max": _MAX_ROWS}),
                         "required": list(required),
                         "keys": {name: key_schema(kind) for name, kind in props.items()}}
                   for key, (required, props) in controls.items()}
            for path, controls in _TYPES.items()
        },
        "bindings": {
            "source_light": "显式选用时，引用同镜已声明 light.lights 的 ID；与色值和白平衡分别控制。",
            "texture_surface": "每项须在 material.controls.surfaces 的 surface_id 和显式 region 中二选一，并给至少一项可见纹理。",
            "style_post_scope": "局部 region 与整幅媒介、主配色不同；整幅修改仍使用原有字段。",
        },
    }


def split_look_controls(path: str, value: Any) -> tuple[Any, Any]:
    """Separate the opt-in part before calling legacy renderers/validators."""
    if path in CONTROL_FIELDS and isinstance(value, dict) and "controls" in value:
        return {key: val for key, val in value.items() if key != "controls"}, value["controls"]
    return value, None


def _text(value: Any) -> bool:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 400:
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _valid(value: Any, kind: Any) -> bool:
    if isinstance(kind, dict):
        return isinstance(value, str) and value in kind
    if kind == "text":
        return _text(value)
    if kind == "id":
        return isinstance(value, str) and bool(_ID.fullmatch(value))
    if kind == "unit":
        return type(value) in (float, int) and 0 <= value <= 1
    if kind == "kelvin":
        return type(value) in (float, int) and 1000 <= value <= 40000
    if kind == "adjustments":
        return isinstance(value, list) and 1 <= len(value) <= _MAX_ADJUST
    return False


def _issue(path: str, message: str, code: str = "GLOBAL_LOOK_INVALID") -> dict[str, str]:
    return {"severity": "error", "code": code, "path": path, "message": message}


def _row_issue(node: Any, required: tuple, props: dict, where: str) -> list[dict]:
    if not isinstance(node, dict) or not node:
        return [_issue(where, "此视觉控制项需要非空对象。")]
    errors = [_issue(f"{where}.{key}", "此视觉控制项缺少必填属性。") for key in required if key not in node]
    for key, value in node.items():
        if key not in props:
            errors.append(_issue(f"{where}.{key}", "此视觉控制项不支持该属性。"))
        elif not _valid(value, props[key]):
            errors.append(_issue(f"{where}.{key}", "此视觉控制项的值不符合已声明类型或范围。"))
    return errors


def _shape_issues(path: str, raw: Any) -> list[dict]:
    where = f"fields.{path}.value.controls"
    if not isinstance(raw, dict) or not raw:
        return [_issue(where, "controls 须为非空对象。")]
    allowed = _TYPES[path]
    errors = []
    for key, values in raw.items():
        at = f"{where}.{key}"
        if key not in allowed:
            errors.append(_issue(at, "此字段没有此视觉控制组。"))
            continue
        required, props = allowed[key]
        if key == "white_balance":
            errors.extend(_row_issue(values, required, props, at))
            continue
        if not isinstance(values, list) or not 1 <= len(values) <= _MAX_ROWS:
            errors.append(_issue(at, f"每组需要 1 至 {_MAX_ROWS} 项明确控制。"))
            continue
        for index, row in enumerate(values):
            p = f"{at}.{index}"
            invalid = _row_issue(row, required, props, p)
            if invalid:
                errors.extend(invalid)
                continue
            if path == "texture":
                if ("surface_id" in row) == ("region" in row):
                    errors.append(_issue(p, "纹理须在已声明表面 ID 和自定部位中二选一。"))
                if not any(name in row for name in ("pattern", "scale", "direction", "density", "detail")):
                    errors.append(_issue(p, "请补至少一项可见纹理描述。"))
            if path in {"style", "post"} and row["region"].strip().casefold() in _WHOLE:
                errors.append(_issue(f"{p}.region", "此处只定义局部；整幅调整使用原有字段而非局部 controls。"))
            if path == "style" and len(row) == 1:
                errors.append(_issue(p, "定义局部风格时还需写明媒介或可见风格差异。"))
            if path == "post":
                for position, step in enumerate(row["adjustments"]):
                    errors.extend(_row_issue(step, ("kind",), _ADJUSTMENT, f"{p}.adjustments.{position}"))
            if path == "palette" and row["kind"] == "object" and "source_light" in row:
                errors.append(_issue(f"{p}.source_light", "固有色不绑定发光源；请以另一条光源色或反射色说明。"))
    return errors


def _active(fields: Any, path: str) -> Any:
    entry = fields.get(path) if isinstance(fields, dict) else None
    return entry.get("value") if isinstance(entry, dict) and entry.get("status") in _ACTIVE else None


def _member_labels(fields: dict, path: str, value: Any = None) -> dict[str, str]:
    if value is None:
        value = _active(fields, path)
    base, c = split_look_controls(path, value)
    if path == "light":
        rows, key = (base.get("lights", []) if isinstance(base, dict) else []), "label"
    else:
        rows, key = (c.get("surfaces", []) if isinstance(c, dict) else []), "region"
    if not isinstance(rows, list):
        return {}
    labels = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not _valid(row.get("id"), "id"):
            continue
        if _text(row.get(key)):
            labels[row["id"]] = row[key].strip()
        elif path == "light":
            role = row.get("role")
            role_label = _LIGHT_ROLE.get(role, "光源") if isinstance(role, str) else "光源"
            azimuth, elevation = row.get("azimuth_deg"), row.get("elevation_deg")
            if (type(azimuth) in (int, float) and -180 <= azimuth <= 180
                    and type(elevation) in (int, float) and -90 <= elevation <= 90):
                role_label += f"（方位 {azimuth:g}°，仰角 {elevation:g}°）"
            else:
                role_label += f"（灯组第 {index + 1} 项）"
            labels[row["id"]] = role_label
    return labels


def validate_global_look(fields: Any) -> list[dict[str, str]]:
    """Validate only authored facts; same region names are compared exactly."""
    errors = []
    active = {}
    for path in _TYPES:
        entry = _active(fields, path)
        if isinstance(entry, dict) and "controls" in entry:
            errors.extend(_shape_issues(path, entry["controls"]))
            active[path] = entry["controls"]
    if errors:
        return errors  # No semantic guesses from malformed controls.
    sources = _member_labels(fields, "light")
    surfaces = _member_labels(fields, "material")
    for path, controls in active.items():
        where = f"fields.{path}.value.controls"
        for group, rows in controls.items():
            if not isinstance(rows, list):
                continue
            seen = {}
            for index, row in enumerate(rows):
                p = f"{where}.{group}.{index}"
                if "source_light" in row and row["source_light"] not in sources:
                    errors.append(_issue(f"{p}.source_light", "光源 ID 需来自本镜的已声明灯组。", "GLOBAL_LOOK_UNKNOWN_LIGHT"))
                if path == "texture" and "surface_id" in row and row["surface_id"] not in surfaces:
                    errors.append(_issue(f"{p}.surface_id", "纹理表面 ID 未在本镜材质控制中声明。", "GLOBAL_LOOK_UNKNOWN_SURFACE"))
                if path == "material":
                    if row["id"] in seen:
                        errors.append(_issue(f"{p}.id", "一个材质表面 ID 只能登记一次。", "GLOBAL_LOOK_CONFLICT"))
                    seen[row["id"]] = True
                if path == "light" and group == "zones" and "source_light" in row:
                    pair = row["region"].strip(), row["source_light"]
                    role = row["role"]
                    if role in {"lit", "shade"} and seen.get(pair, set()) & ({"lit", "shade"} - {role}):
                        errors.append(_issue(p, "同一亮暗分区对同一光源不能同时明确指定为直照和暗区。", "GLOBAL_LOOK_CONFLICT"))
                    seen.setdefault(pair, set()).add(role)
                if path == "post":
                    adjustments = set()
                    for j, item in enumerate(row["adjustments"]):
                        if item["kind"] in adjustments:
                            errors.append(_issue(f"{p}.adjustments.{j}.kind", "同一局部的同一后期操作只写一次。", "GLOBAL_LOOK_CONFLICT"))
                        adjustments.add(item["kind"])
    return errors


def _row_prose(row: dict, mapping: dict) -> list[str]:
    return [f"{label}：{row[key].strip()}" for key, label in mapping.items() if key in row]


def _unit_prose(row: dict) -> list[str]:
    out = []
    for key, label, tiers in (
        ("roughness", "粗糙度", ("偏光滑", "中等起伏", "偏粗糙")),
        ("opacity", "不透光程度", ("偏透", "半透", "偏不透明")),
        ("reflectivity", "反光强度", ("弱反射", "适度反射", "强反射")),
    ):
        if key in row:
            value = row[key]
            tier = tiers[0 if value < .34 else 1 if value < .67 else 2]
            out.append(f"{label}：{tier}（参考 {value:g}/1）")
    return out


def _joined(parts: list[str]) -> str:
    return "；".join(part.strip().strip("。；") for part in parts if part and part.strip().strip("。；"))


def format_look_controls(path: str, value: Any, fields: dict | None = None) -> list[str]:
    """Project localized visual cues. Internal source and surface IDs stay hidden."""
    _, controls = split_look_controls(path, value)
    if controls is None or path not in CONTROL_FIELDS or _shape_issues(path, controls):
        return []
    lights = _member_labels(fields or {}, "light", value if path == "light" else None)
    surfaces = _member_labels(fields or {}, "material") if path == "texture" else {}
    output = []
    if path == "light":
        for group, items in controls.items():
            for row in items:
                origin = lights.get(row.get("source_light"), "")
                origin = f"，关联光源：{origin}" if origin else ""
                if group == "zones":
                    parts = [f"{_ZONE[row['role']]}：{row['region']}{origin}"]
                elif group == "shadows":
                    parts = [f"投影：{row['caster']} 的影落在 {row['receiver']}{origin}"]
                    parts += _row_prose(row, {"direction": "影向"})
                    if row.get("edge"):
                        parts.append(f"影缘：{_EDGE[row['edge']]}")
                else:
                    parts = [f"{_REFLECTION[row['kind']]}：{row['source']} 显在 {row['receiver']}{origin}"]
                    parts += _row_prose(row, {"color": "反光颜色"})
                output.append(_joined(parts + [row.get("description", "")]))
    elif path == "palette":
        for row in controls.get("colors", []):
            origin = lights.get(row.get("source_light"), "")
            parts = [f"{_COLOR[row['kind']]} · {row['region']}：{row['color']}"]
            if origin:
                parts.append(f"关联光源：{origin}")
            output.append(_joined(parts + [row.get("description", "")]))
        if wb := controls.get("white_balance"):
            parts = [f"{wb['kelvin']:g} K 参考" if "kelvin" in wb else "", _TINT.get(wb.get("tint"), ""),
                     wb.get("description", "")]
            output.append("成像白平衡：" + _joined(parts))
    elif path == "material":
        for row in controls["surfaces"]:
            parts = [f"表面 · {row['region']}：{row['material']}"] + _row_prose(row, {"finish": "表层工艺"})
            output.append(_joined(parts + _unit_prose(row) + [row.get("description", "")]))
    elif path == "texture":
        for row in controls["surfaces"]:
            region = row.get("region") or surfaces.get(row.get("surface_id"), "")
            if region:
                output.append(_joined([f"纹理 · {region}"] + _row_prose(row, {
                    "pattern": "纹理形态", "scale": "尺度", "direction": "方向", "density": "疏密", "detail": "可见细节",
                })))
    elif path == "style":
        for row in controls["regions"]:
            parts = [f"局部风格 · {row['region']}"]
            if row.get("medium"):
                parts.append(f"局部媒介：{_MEDIUM[row['medium']]}")
            output.append(_joined(parts + _row_prose(row, {
                "rendering": "表现方式", "linework": "线条", "edge": "边缘", "detail": "细节",
            })))
    elif path == "post":
        for row in controls["regions"]:
            for detail in row["adjustments"]:
                step = " ".join(p for p in (_POST[detail["kind"]], _STRENGTH.get(detail.get("strength"), "")) if p)
                output.append(_joined([f"局部后期 · {row['region']}：{step}", detail.get("description", "")]))
    return output
