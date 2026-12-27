"""Exact same-owner primary surface facts for explicitly selected material assets.

An unfilled material field is selectable, not an invitation to replace a
declared object. Only bounded material nouns or direct material predicates
with the same declared prop prove a contradiction. Unknown materials and
separate coatings/parts remain author decisions.
"""
from __future__ import annotations

import re

from .author_facts import field_text, scoped_matches

_FAMILIES = {
    "透明玻璃": "clear_glass",
    "透明清澈玻璃": "clear_glass",
    "清澈透明玻璃": "clear_glass",
    "磨砂半透明玻璃": "frosted_glass",
    "半透明磨砂玻璃": "frosted_glass",
    "磨砂玻璃": "frosted_glass",
    "有釉陶瓷": "glazed_ceramic",
    "釉面陶瓷": "glazed_ceramic",
    "无釉哑光陶瓷": "unglazed_ceramic",
    "无釉陶瓷": "unglazed_ceramic",
    "玻璃": "glass",
    "陶瓷": "ceramic",
    "金属": "metal",
    "不锈钢": "metal",
    "铝": "metal",
    "铜": "metal",
    "铁": "metal",
    "钢": "metal",
    "塑料": "plastic",
    "亚克力": "plastic",
    "树脂": "plastic",
    "木质": "wood",
    "实木": "wood",
    "木制": "wood",
    "木": "wood",
    "石质": "stone",
    "石材": "stone",
    "石制": "stone",
    "石": "stone",
}
_MATERIAL = "|".join(map(re.escape,sorted(_FAMILIES,key=len,reverse=True)))
_TYPE = re.compile(r"(?P<material>"+_MATERIAL+r")(?:的)?(?P<name>.+)")
_ASSET_MATERIALS = {
    "asset:material-bound-clear-glass":"透明玻璃",
    "asset:material-bound-frosted-glass":"磨砂半透明玻璃",
    "asset:material-bound-glazed-ceramic":"有釉陶瓷",
    "asset:material-bound-unglazed-ceramic":"无釉哑光陶瓷",
}
# Finite exact physical item nouns (including holder's explicit specific
# noun). A nested label such as “陶瓷图案玻璃瓶” proves no ceramic body.
_OBJECT_NOUN = re.compile(r"(?:(?:香水|饮料|药|水|酒|花|茶|咖啡)?(?:瓶|罐|壶|杯|碗|盘|盒)|瓶盖|杯盖|玻璃板|陶瓷板|器皿|花盆|摆件|球|珠|板|容器)")
# End of the exact noun, or an explicit physical use predicate. In
# particular, 瓶 cannot match 瓶盖, nor can a label match a pictured object.
_END = r"(?=$|[，,。；;！？!?\s]|(?:立|放|摆|置|坐|悬|位于|靠|接触|承载|入画|作为|材质|表面))"


def _name_and_material(label: str) -> tuple[str, str | None]:
    match = _TYPE.fullmatch(label)
    if match and _OBJECT_NOUN.fullmatch(match["name"]):
        return match["name"], _FAMILIES[match["material"]]
    return label,None


def _incompatible(expected: str, actual: str) -> bool:
    return ((expected.endswith(("glass","ceramic")) and actual in {"metal","plastic","wood","stone"}) or
            (expected.endswith("glass") and actual.endswith("ceramic")) or
            (expected.endswith("ceramic") and actual.endswith("glass")) or
            {expected,actual} == {"clear_glass","frosted_glass"} or
            {expected,actual} == {"glazed_ceramic","unglazed_ceramic"})


def _excluded(expected: str, actual: str) -> bool:
    return expected == actual or expected.endswith("_"+actual)


def primary_surface_conflicts(scene: dict) -> list[tuple[str,str,str]]:
    fields = scene["fields"]
    row = fields.get("material",{})
    if row.get("status") not in {"specified","inherited","variable"}:
        return []
    value=row.get("value")
    if not isinstance(value,dict):
        return []
    controls=value.get("controls",{})
    if not isinstance(controls,dict):return []
    props=scene.get("production",{}).get("blocking",{}).get("objects",{})
    if not isinstance(props,dict):return []
    source=row.get("source")
    original = _ASSET_MATERIALS.get(source) if isinstance(source,str) else None
    if original is None:return []
    result=[]
    surfaces=controls.get("surfaces")
    if not isinstance(surfaces,list):return []
    for surface in surfaces:
        if not isinstance(surface,dict):continue
        owner=surface.get("id")
        if not isinstance(owner,str):continue
        prop=props.get(owner,{})
        if not isinstance(prop,dict) or prop.get("kind")!="prop":continue
        label=prop.get("label")
        material=surface.get("material")
        if not isinstance(label,str) or not isinstance(material,str) or material not in _FAMILIES:continue
        region=surface.get("region")
        if original!=material or not isinstance(region,str) or not region.endswith("的主要表面"):continue
        name, explicit = _name_and_material(label)
        expected=_FAMILIES[material]
        if explicit and _incompatible(expected,explicit):
            result.append((owner,"production.blocking.objects."+owner+".label",label));continue
        # A generic shared physical noun is not an owner proof when there
        # are several declared objects of that same kind. Direct exact
        # label predicates remain admissible if the label is unique.
        other_names={_name_and_material(p.get("label",""))[0] for key,p in props.items()
                     if key!=owner and isinstance(p,dict) and isinstance(p.get("label"),str)}
        forms=[]
        if name not in other_names and _OBJECT_NOUN.fullmatch(name):
            forms.append(r"(?P<material>"+_MATERIAL+r")(?:的)?"+re.escape(name)+_END)
        if all(not isinstance(p,dict) or p.get("label") != label for key,p in props.items() if key != owner):
            forms.append(re.escape(label)+r"(?:的)?(?:主要表面|表面|材质)?(?:是|为|采用|由)(?P<material>"+_MATERIAL+r")(?:制成)?"+_END)
        for path,text in (("goal",scene.get("goal")),("product",field_text(fields,"product")),
                          ("scene",field_text(fields,"scene"))):
            for pattern in forms:
                for span in scoped_matches(text,pattern,physical_owner=True):
                    match=re.fullmatch(pattern,span.text)
                    if match is None:continue
                    actual=_FAMILIES[match["material"]]
                    if (span.state=="affirmed" and _incompatible(expected,actual)
                            or span.state=="negated" and _excluded(expected,actual)):
                        result.append((owner,path,span.text))
                        break
                else:continue
                break
            else:continue
            break
    return result
