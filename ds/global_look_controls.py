"""Single-frame, opt-in global look controls on the existing SceneSpec fields."""
from __future__ import annotations

import re
from typing import Any

CONTROL_FIELDS = frozenset(("light", "palette", "material", "texture", "style", "post"))
_ACTIVE = ("specified", "inherited", "variable")
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_ZONE = {"lit": "受光区", "shade": "暗区", "transition": "明暗过渡区"}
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
        "colors": (("kind", "color"), {"kind": _COLOR, "region": "text", "surface_id": "id", "object_id": "id", "layer": "text", "color": "text",
                                                  "source_light": "id", "description": "text"}),
        "white_balance": ((), {"kelvin": "kelvin", "tint": _TINT, "description": "text"}),
    },
    "material": {
        "surfaces": (("id", "region", "material"), {"id": "id", "region": "text", "object_id": "id", "layer": "text", "material": "text",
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
            "palette_surface": "固有色可绑定 material.controls.surfaces 的 surface_id，或声明 region（可带 object_id、layer）；不能同时写两种。",
            "surface_scope": "同一精确区域、物件 ID 和层的固有纯色及不透光端值不能相互矛盾；不同层须显式声明 layer。",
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
            if path == "palette" and key == "colors":
                if ("surface_id" in row) == ("region" in row):
                    errors.append(_issue(p, "配色须在已声明表面 ID 与明确区域中二选一。"))
                if "surface_id" in row and ("object_id" in row or "layer" in row):
                    errors.append(_issue(p, "已绑定表面 ID 时，物件与层继承材质声明，不重复定义。"))
            if path == "palette" and row["kind"] == "object" and "source_light" in row:
                errors.append(_issue(f"{p}.source_light", "固有色不绑定发光源；请以另一条光源色或反射色说明。"))
    return errors


def _active(fields: Any, path: str) -> Any:
    entry = fields.get(path) if isinstance(fields, dict) else None
    return entry.get("value") if isinstance(entry, dict) and entry.get("status") in _ACTIVE else None


def _surface_label(row: dict, object_labels: dict | None = None) -> str:
    label = row["region"].strip()
    if owner := (object_labels or {}).get(row.get("object_id")):
        label = owner + " · " + label
    if row.get("layer"):
        label += "（" + row["layer"].strip() + "）"
    return label


def _member_labels(fields: dict, path: str, value: Any = None, *, object_labels: dict | None = None) -> dict[str, str]:
    if value is None:
        value = _active(fields, path)
    base, c = split_look_controls(path, value)
    if path == "light":
        from .lighting import light_source_labels
        return light_source_labels(base)
    rows = c.get("surfaces", []) if isinstance(c, dict) else []
    if not isinstance(rows, list):
        return {}
    labels = {}
    for row in rows:
        if not isinstance(row, dict) or not _valid(row.get("id"), "id"):
            continue
        if _text(row.get("region")):
            labels[row["id"]] = _surface_label(row, object_labels)
    return labels


# Complete, affirmative exclusive swatch names only. Neither arbitrary colour
# descriptions, negation, mixed pigment, nor light sources imply a single hue.
_PURE_HUES = {
    **{name: hue for hue in ("红", "橙", "黄", "绿", "青", "蓝", "紫", "黑", "白")
       for name in ("纯"+hue, "纯"+hue+"色")},
    **{"pure "+hue: canonical for hue, canonical in
       (("red","红"), ("orange","橙"), ("yellow","黄"), ("green","绿"),
        ("cyan","青"), ("blue","蓝"), ("purple","紫"), ("black","黑"), ("white","白"))},
}
# Exact placeholder phrases only; a concrete name containing one of these
# strings (e.g. “未知区域展牌”) remains an authored region. A missing layer
# is distinct from an expressly unresolved layer; neither proves separation.
_UNKNOWN = frozenset({"unknown", "unspecified", "tbd", "未定", "未知", "待定",
                      "不明确", "未指定", "不确定"})
_UNRESOLVED_REGION = _UNKNOWN | frozenset({"主体", "物体", "object", "surface", "表面"}) | {
    word + suffix for word in _UNKNOWN for suffix in ("区域", " region", " surface")}
_UNRESOLVED_LAYER = _UNKNOWN | {
    word + suffix for word in _UNKNOWN for suffix in ("层", " layer")}


def _scope_relation(first: dict, second: dict, *, first_bound: bool = False,
                    second_bound: bool = False) -> str:
    """Compare exact physical ownership: same, distinct, or unresolved.

    The registered surface ID itself is evidence when both palette facts bind
    that single ID. Otherwise compare the authored region, object and layer,
    never infer separation just because one selector omitted a qualifier.
    """
    if first_bound and second_bound and first["id"] == second["id"]:
        return "same"
    region_a, region_b = first["region"].strip(), second["region"].strip()
    owner_a, owner_b = first.get("object_id"), second.get("object_id")
    layer_a, layer_b = first.get("layer", "").strip(), second.get("layer", "").strip()
    # A known distinct explicit region, owner or layer proves separation.
    if (region_a.casefold() not in _UNRESOLVED_REGION and region_b.casefold() not in _UNRESOLVED_REGION
            and region_a != region_b):
        return "distinct"
    if owner_a is not None and owner_b is not None and owner_a != owner_b:
        return "distinct"
    if (layer_a and layer_b and layer_a.casefold() not in _UNRESOLVED_LAYER
            and layer_b.casefold() not in _UNRESOLVED_LAYER and layer_a != layer_b):
        return "distinct"
    if (region_a.casefold() in _UNRESOLVED_REGION or region_b.casefold() in _UNRESOLVED_REGION
            or layer_a.casefold() in _UNRESOLVED_LAYER or layer_b.casefold() in _UNRESOLVED_LAYER
            or owner_a != owner_b or layer_a != layer_b):
        return "unresolved"
    return "same"


def _physical_issues(active: dict, object_labels: dict | None = None, *, light_routes: Any = None, literal_routes: Any = None) -> list[dict[str, str]]:
    errors = []
    surface_rows = active.get("material", {}).get("surfaces", [])
    surfaces = {row["id"]: row for row in surface_rows}
    seen: dict = {}
    label_counts: dict[str, int] = {}
    for label in (object_labels or {}).values():
        name = label.strip().casefold()
        label_counts[name] = label_counts.get(name, 0) + 1

    def review(path: str, message: str, related: str | None = None) -> None:
        issue = {**_issue(path, message, "GLOBAL_LOOK_REGION_REVIEW_REQUIRED"), "severity":"warning"}
        if related:
            issue["related_path"] = related
        if issue not in errors:
            errors.append(issue)

    def compare(row: dict, value: int | str | None, path: str, code: str,
                message: str, *, bound: bool = False) -> None:
        if value is None:
            return
        if (row["region"].strip().casefold() in _UNRESOLVED_REGION
                or row.get("layer", "").strip().casefold() in _UNRESOLVED_LAYER):
            review(path, "尚未明确物件或表面区域及层，须确认实际归属后再比较。")
        # A registered ID is physical evidence but not itself suitable prompt
        # prose. The exact owner must have a distinguishable declared label;
        # never invent a spatial qualifier or reveal internal IDs.
        owner = row.get("object_id")
        if owner is not None and object_labels is not None:
            label = object_labels.get(owner, "").strip().casefold()
            if not label or label in _UNRESOLVED_REGION or label_counts.get(label, 0) != 1:
                review(path, "已绑定物件缺少唯一可辨称呼；请在物件登记中明确可见区别。")
        for old_row, old_bound, old_value, old_path in seen.setdefault(code, []):
            if old_value == value:
                continue
            relation = _scope_relation(row, old_row, first_bound=bound, second_bound=old_bound)
            if relation == "same":
                errors.append({**_issue(path, message, code), "related_path": old_path})
            elif relation == "unresolved":
                review(path, "同一区域的物件或层归属尚未明确，须确认是否为不同表面。", old_path)
        seen[code].append((row, bound, value, path))

    for index, row in enumerate(surface_rows):
        # Only opposite exact endpoints are proven mutually exclusive. A
        # material name alone cannot establish opacity nor exclude coatings.
        if row.get("opacity") in (0, 1):
            compare(row, row["opacity"], f"fields.material.value.controls.surfaces.{index}.opacity",
                    "GLOBAL_LOOK_OPACITY_CONFLICT", "同一物件的同一区域、同一层不能同时完全透光与完全不透光；请区分表层或修订原值。")
    for index, row in enumerate(active.get("palette", {}).get("colors", [])):
        if row["kind"] != "object":
            continue
        surface = surfaces.get(row["surface_id"]) if "surface_id" in row else row
        if surface is None:
            continue  # unknown reference has its own validation diagnostic
        hue = _PURE_HUES.get(row["color"].strip().casefold())
        compare(surface, hue, f"fields.palette.value.controls.colors.{index}.color",
                "GLOBAL_LOOK_COLOR_CONFLICT", "同一物件的同一区域、同一层不能同时为两个不同的纯固有色；请区分色面或明确混合色。",
                bound="surface_id" in row)
    def check_transport(region, endpoint, path, code, message):
        # Transport rows name a visible physical region, not a surface ID.
        # Only an exact unique region with the same owner/layer can be
        # compared. A same-name coating or object is not assumed to be
        # the same surface; let the author disambiguate that relation.
        named = [(i,row) for i,row in enumerate(surface_rows)
                 if row["region"].strip() == region.strip()]
        endpoints = [(i,row) for i,row in named if row.get(endpoint[0]) == endpoint[1]]
        if not endpoints:
            return
        index, surface = endpoints[0]
        related = f"fields.material.value.controls.surfaces.{index}.{endpoint[0]}"
        if len(named) != 1 or _scope_relation({"region":region}, surface) != "same":
            review(path, "该光路/反射与不透光或不反光的同名表面尚未唯一对应；请明确介质或反射源的具体区域及层。", related)
        else:
            errors.append({**_issue(path,message,code), "related_path":related})

    if isinstance(light_routes, list):
        for index,row in enumerate(light_routes):
            # global_scene_controls owns the shape, source ID and relative
            # direction. A projected caustic explicitly uses a transmitting
            # medium, unlike an unspecified reflection from opaque glass.
            if (isinstance(row, dict) and row.get("effect") == "projected_caustic"
                    and row.get("medium") in ("glass","water") and _text(row.get("medium_region"))):
                check_transport(row["medium_region"], ("opacity",1),
                                f"fields.scene.value.controls.light_interactions.{index}.medium_region",
                                "GLOBAL_LOOK_LIGHT_TRANSMISSION_CONFLICT",
                                "同一透光介质已声明完全不透光，不能再要求通过它投射焦散亮纹；请明确透光区域或修订光路。")
    # Free prose may declare exactly the same physical path as a typed
    # transport relation. The material identity remains governed by the
    # same unique region/layer test, not by guessed material properties.
    for route in literal_routes or ():
        if route.get("opacity") != "opaque":
            check_transport(route["medium"], ("opacity",1), "fields.light.value",
                            "GLOBAL_LOOK_LIGHT_TRANSMISSION_CONFLICT",
                            "同一光路的介质已声明完全不透光，不能透过该表面照亮目标；请明确透光区域或另一条光路。")
    for index,row in enumerate(active.get("light", {}).get("reflections", [])):
        check_transport(row["source"], ("reflectivity",0),
                        f"fields.light.value.controls.reflections.{index}.source",
                        "GLOBAL_LOOK_LIGHT_REFLECTION_CONFLICT",
                        "同一表面已声明零反光，不能再把它作为可见反射来源；请明确其他反射面或修订表面参数。")
    return errors


def validate_global_look(fields: Any, *, scene: dict | None = None) -> list[dict[str, str]]:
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
    # IDs are validated against an actual declared blocking object, never a
    # guessed display name. Existing region-only controls need no new field.
    objects = (scene or {}).get("production", {})
    objects = objects.get("blocking", {}) if isinstance(objects, dict) else {}
    objects = objects.get("objects", {}) if isinstance(objects, dict) else {}
    objects = objects if isinstance(objects, dict) else {}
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
                if path in {"texture", "palette"} and "surface_id" in row and row["surface_id"] not in surfaces:
                    errors.append(_issue(f"{p}.surface_id", "表面 ID 未在本镜材质控制中声明。", "GLOBAL_LOOK_UNKNOWN_SURFACE"))
                if scene is not None and "object_id" in row and row["object_id"] not in objects:
                    errors.append(_issue(f"{p}.object_id", "物件 ID 未在本镜 blocking.objects 中登记。", "GLOBAL_LOOK_UNKNOWN_OBJECT"))
                if path == "material":
                    if row["id"] in seen:
                        errors.append(_issue(f"{p}.id", "一个材质表面 ID 只能登记一次。", "GLOBAL_LOOK_CONFLICT"))
                    seen[row["id"]] = True
                if path == "light" and group == "zones":
                    region, source, role = row["region"].strip(), row.get("source_light"), row["role"]
                    earlier = seen.setdefault(region, [])
                    # Unbound sources cannot establish that two opposite
                    # effects refer to distinct lights. Exact different
                    # declared sources or different regions remain legal.
                    if role in {"lit", "shade"} and any(
                            prior_role in ({"lit", "shade"} - {role})
                            and (source is None or prior_source is None or source == prior_source)
                            for prior_source, prior_role in earlier):
                        errors.append(_issue(p, "同一亮暗分区不能同时声明直照和暗区，除非明确绑定不同光源；请统一方向或区分区域。", "GLOBAL_LOOK_CONFLICT"))
                    earlier.append((source, role))
                if path == "post":
                    adjustments = seen.setdefault(row["region"].strip(), set())
                    for j, item in enumerate(row["adjustments"]):
                        if item["kind"] in adjustments:
                            errors.append(_issue(f"{p}.adjustments.{j}.kind", "同一局部的同一后期操作只写一次。", "GLOBAL_LOOK_CONFLICT"))
                        adjustments.add(item["kind"])
    labels = {identity: row["label"] for identity, row in objects.items()
              if isinstance(row, dict) and _text(row.get("label"))} if scene is not None else None
    scene_value = _active(fields, "scene")
    scene_controls = scene_value.get("controls") if isinstance(scene_value, dict) else None
    light_routes = scene_controls.get("light_interactions") if isinstance(scene_controls, dict) else None
    if not errors and scene is not None and "palette" in active:
        from .palette_intent import parser_palette_carrier_issues
        errors.extend(parser_palette_carrier_issues(scene))
    literal_routes = []
    if not errors and any(row.get("opacity")==1 for row in active.get("material", {}).get("surfaces", [])):
        from .author_facts import field_text
        from .fact_closure import _clauses
        from .portrait_cues import transmitted_light_relation
        literal_routes = [route for word in _clauses(field_text(fields,"light"))
                          if (route:=transmitted_light_relation(re.sub(r"^(?:光线|布光)[:：]\s*","",word)))]
    return errors + (_physical_issues(active, labels, light_routes=light_routes,
                                      literal_routes=literal_routes) if not errors else [])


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
            endpoint = {"opacity": {0:"完全透光", 1:"完全不透光"},
                        "reflectivity": {0:"不反光", 1:"完全反光"}}.get(key,{})
            tier = endpoint.get(value, tiers[0 if value < .34 else 1 if value < .67 else 2])
            out.append(f"{label}：{tier}（参考 {value:g}/1）")
    return out


def _joined(parts: list[str]) -> str:
    return "；".join(part.strip().strip("。；") for part in parts if part and part.strip().strip("。；"))


def format_look_controls(path: str, value: Any, fields: dict | None = None, *, object_labels: dict | None = None) -> list[str]:
    """Project localized visual cues. Internal source and surface IDs stay hidden."""
    _, controls = split_look_controls(path, value)
    if controls is None or path not in CONTROL_FIELDS or _shape_issues(path, controls):
        return []
    lights = _member_labels(fields or {}, "light", value if path == "light" else None)
    surfaces = _member_labels(fields or {}, "material", object_labels=object_labels) if path in {"texture", "palette"} else {}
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
            region = _surface_label(row, object_labels) if "region" in row else surfaces.get(row.get("surface_id"), "")
            if not region:
                continue
            parts = [f"{_COLOR[row['kind']]} · {region}：{row['color']}"]
            if origin:
                parts.append(f"关联光源：{origin}")
            output.append(_joined(parts + [row.get("description", "")]))
        if wb := controls.get("white_balance"):
            parts = [f"{wb['kelvin']:g} K 参考" if "kelvin" in wb else "", _TINT.get(wb.get("tint"), ""),
                     wb.get("description", "")]
            output.append("成像白平衡：" + _joined(parts))
    elif path == "material":
        for row in controls["surfaces"]:
            parts = [f"表面 · {_surface_label(row, object_labels)}：{row['material']}"] + _row_prose(row, {"finish": "表层工艺"})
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
