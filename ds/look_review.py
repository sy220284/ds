"""Bounded manual evidence for the same visible look the renderer describes.

These requirements compare visible appearance, not physical chemistry,
airflow measurements, inferred time or proof of identity.
"""
from __future__ import annotations

from .look_contract import _DIRECTION, _GARMENT_PROPERTIES, _ROLE, _STRENGTH
from .wardrobe_facts import visible_wardrobe
from .wardrobe_items import ACCESSORY_TEXT, CONSTRUCTION, LOCATIONS


def look_checks(scene, add, identify, uncovered):
    look, _ = visible_wardrobe(scene)
    if not look:
        return
    from .person_labels import actor_display_names
    names = actor_display_names(scene)

    def display(owner):
        return names.get(owner, owner)

    def fact(path, label, declared, *, kind="look_visual", context=None, identity=None):
        add(identity or identify("look.visual", path), kind,
            label + "；核对可见表现，不能辨别填待确认",
            {"declared": declared, **(context or {})}, path, evidence_required=True)

    environment = look.get("environment", {})
    for key, label in (("time", "环境时段的可见光色线索"), ("weather", "天气的可见线索")):
        if key in environment:
            fact(f"production.look.environment.{key}", label, environment[key])
    wind = environment.get("wind")
    if wind:
        # A still cannot prove wind or its force. The currently visible
        # response is the only witness for an authored wind direction.
        has_response = any(owner.get("hair_wind_response") or any(
            item.get("wind_response") for item in owner.get("garments", []))
            for owner in look.get("subjects", {}).values())
        if wind["state"] == "present" and has_response:
            fact("production.look.environment.wind", "环境风与已声明发丝、衣料可见响应一致；不测量风力",
                 _STRENGTH.get(wind.get("strength"), "风") + _DIRECTION[wind["direction"]])
        else:
            uncovered.append({"path": "production.look.environment.wind",
                              "reason": "缺少可见受风响应，静止帧不能独立证实环境有风、无风或风力。"})

    palette = look.get("palette", {})
    for key, color in sorted(palette.items()):
        role = _ROLE[color["role"]]
        zone = "（用于" + color["region"] + "）" if "region" in color else ""
        fact(f"production.look.palette.{key}", "画面色板的颜色、角色及声明区域一致；不推断精确色值",
             role + color["color"] + zone, kind="look_palette", context={"palette_id": key})

    def colors(item, root, label, subject, *, garment):
        for region, palette_id in sorted(item.get("colors", {}).items()):
            color = palette[palette_id]["color"]
            path = f"{root}.colors.{region}"
            context = {"subject": subject, "region": region, "palette_id": palette_id, "color": color,
                       ("garment" if garment else "accessory"): item["id"]}
            fact(path, label + f"的{region}局部色", label + f"·{region}：{color}",
                 kind="wardrobe_color", context=context,
                 identity=identify("wardrobe.color" if garment else "wardrobe.accessory_color",
                                   subject, item["id"], region))

    for actor, owner in sorted(look.get("subjects", {}).items()):
        name = display(actor)
        root = f"production.look.subjects.{actor}"
        for garment in owner.get("garments", []):
            item_path = f"{root}.garments.{garment['id']}"
            label = name + "的" + garment["region"] + "服装"
            context = {"subject": actor, "garment": garment["id"], "garment_region": garment["region"]}
            for axis, axis_label in _GARMENT_PROPERTIES:
                if axis not in garment or axis == "colors":
                    continue
                value = garment[axis]
                if axis == "construction":
                    for leaf, desc in sorted(value.items()):
                        part_label = CONSTRUCTION[leaf]
                        fact(f"{item_path}.construction.{leaf}", label + "的" + part_label,
                             label + f"{part_label}：{desc}", context=context)
                    continue
                if axis == "kind":
                    value = {"garment": "衣装", "footwear": "鞋履", "hosiery": "袜类"}[value]
                check = label + axis_label
                if axis in ("material", "fiber", "weave"):
                    check += "的可见质感与声明一致；不从图像鉴定成分"
                fact(f"{item_path}.{axis}", check, label + f"{axis_label}：{value}", context=context)
            colors(garment, item_path, label, actor, garment=True)

        for accessory in owner.get("accessories", []):
            item_path = f"{root}.accessories.{accessory['id']}"
            label = name + "的" + LOCATIONS[accessory["location"]]
            context = {"subject": actor, "accessory": accessory["id"], "location": accessory["location"]}
            state = "不佩戴配饰" if accessory["state"] == "absent" else "佩戴声明配饰"
            fact(f"{item_path}.state", label + state, label + state,
                 kind="look_accessory", context=context)
            if accessory["state"] == "absent":
                continue
            for axis, axis_label in {**ACCESSORY_TEXT, "count": "数量"}.items():
                if axis in accessory:
                    check = label + "配饰" + axis_label
                    if axis == "material":
                        check += "的可见反光和表面质感符合声明；不鉴定真实成分"
                    fact(f"{item_path}.{axis}", check, label + f"配饰{axis_label}：{accessory[axis]}",
                         kind="look_accessory", context=context)
            colors(accessory, item_path, label + "配饰", actor, garment=False)

        for axis, label in (("hair_wind_response", "发丝受风"), ("hair_motion", "动作造成的发丝变化")):
            if axis in owner:
                fact(f"{root}.{axis}", name + label, name + label + "：" + owner[axis],
                     context={"subject": actor})
