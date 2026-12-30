"""Bounded regional color syntax. No scene, surface or emitter is invented."""
from __future__ import annotations

from copy import deepcopy
import re

_SWATCH = r"(?:蓝灰|暖棕|青绿|雾蓝|米白|奶油白|鹅黄)"
_COLOR = r"(?:"+_SWATCH+r"(?:色)?|(?:冷|暖|浅|深|暗|亮|纯)?[红橙黄绿青蓝紫粉白黑灰棕褐](?:色)?)"
_ROLE_WORD=r"主色|辅色|次色|强调色|点色"
_ROLE = r"(?:(?:为|作为|用作|作)(?P<role>"+_ROLE_WORD+r")|(?P<short_role>为主|为辅))"
_BACKGROUND = re.compile(r"背景(?:色(?:彩|调)?)?(?:为|是|呈|以|[：:])?\s*(?P<color>"+_COLOR+r")(?:色调)?(?:"+_ROLE+r")?")
_SURFACE_ALIASES = {
    "桌面": r"(?:桌面|木桌|桌子|桌)",
    "墙面": r"(?:墙面|墙壁|墙)",
    "地面": r"(?:地面|地板)",
    "窗框": r"窗框",
    "门框": r"门框",
    "栏杆": r"栏杆",
}
_REGION=r"(?P<region>"+ "|".join(_SURFACE_ALIASES) +r")"
_SURFACE = re.compile(_REGION+r"(?:以|为|呈|是|[：:])?\s*(?P<color>"+_COLOR+r")"+_ROLE)
_SURFACE_COLOR_FIRST=re.compile(r"(?P<color>"+_COLOR+r")(?:的)?"+_REGION+_ROLE)
_SURFACE_ROLE_FIRST=re.compile(r"(?P<role>"+_ROLE_WORD+r")(?:为|是|用于|落在)(?P<color>"+_COLOR+r")(?:的)?"+_REGION)


def _canonical_color(word):
    base=word.removesuffix("色")
    return base if re.fullmatch(_SWATCH,base) else base+"色"



_GLOBAL_TONE = re.compile(
    r"(?:(?:整体|全局|全画面|画面)(?:以|用|为|呈|使用)?)?"
    r"(?P<color>"+_COLOR+r")(?:(?:为|作为)?色调)")
def global_tone_clause(text):
    """Explicit global color-tone syntax; a bare hue has no proved owner."""
    if isinstance(text,str) and (label:=re.fullmatch(r"(?:配色|色调|色彩|palette)[:：]\s*(.+)",text)):
        text=label[1]
    match=_GLOBAL_TONE.fullmatch(text) if isinstance(text,str) else None
    return _canonical_color(match["color"]) if match else None


def _canonical_role(word):
    return {"点色":"强调色","次色":"辅色","为主":"主色","为辅":"辅色"}.get(word,word)


# A wearable declared by its own exact local color-role clause is a
# carrier, not evidence of a whole-garment palette or numeric area.
_ACCESSORY_ACCENT = re.compile(r"(?P<item>围巾|丝巾|领巾)(?:保留|留)(?:一小块|少量)(?P<color>"+_COLOR+r")(?:作为|作|用作)(?:点睛|强调色|点缀色)")

def accessory_accent_claim(text):
    return _ACCESSORY_ACCENT.fullmatch(text) if isinstance(text,str) else None


def regional_color_clause(text):
    """Only complete positive region/hue/role clauses; no color substring."""
    if not isinstance(text,str):
        return None
    if label:=re.fullmatch(r"(?:配色|palette)[:：]\s*(.+)",text):
        text=label[1]
    if match:=_BACKGROUND.fullmatch(text):
        # The desired appearance of a background is not evidence that its
        # surface pigment, light source or post-processing has that hue.
        return {"kind":"background","region":"背景","color":_canonical_color(match["color"]),
                "role":_canonical_role(match["role"] or match["short_role"]),"literal":text}
    if match:=(_SURFACE.fullmatch(text) or _SURFACE_COLOR_FIRST.fullmatch(text) or _SURFACE_ROLE_FIRST.fullmatch(text)):
        role=_canonical_role(match["role"] or match.groupdict().get("short_role"))
        return {"kind":"surface","region":match["region"],"color":_canonical_color(match["color"]),"role":role,"literal":text}
    return None


def carrier_declared(region, goal, fields, color=None):
    """Require an independently admitted physical carrier and actual region.

    A cafe, an isolated color-role clause or a represented tabletop cannot
    prove that a tabletop is present. Order is immaterial: call only after
    scene/depth fields have been resolved from source.
    """
    from .author_facts import scoped_matches, excluded_carriers, scoped_clauses, field_text
    alias=_SURFACE_ALIASES[region]
    if region in excluded_carriers(fields,goal):
        return False
    sources=(goal,field_text(fields,"scene"),field_text(fields,"depth"),
             field_text(fields,"negative"),field_text(fields,"framing"))
    if any(hit.state=="negated" for source in sources
           for hit in scoped_matches(source,alias,physical_owner=True)):
        return False
    from .scene_visual_effects import site_exclusion_unbound
    if site_exclusion_unbound({"goal":goal,"fields":fields}):
        return False
    # Explicit exclusions using aliases not known by the global carrier
    # table (e.g. 桌子不入画) likewise prevent binding the surface.
    negative=re.compile(alias+r"(?:不要|禁止|不)(?:入画|出现|可见|显示|拍到)")
    if any(not pending and negative.fullmatch(part.strip()) for source in sources
           for _,part,pending in scoped_clauses(source)):
        return False
    quantifier=r"(?:(?:一|两|几|一个|一张|一面|一条|一扇|一段)(?:个|张|面|条|扇|段)?)?"
    # Require the 色 suffix for a color adjective in a physical noun;
    # 红木桌 is a possible material, not proof of a red painted surface.
    named_hue=r"(?:冷|暖|浅|深|暗|亮|纯)?[红橙黄绿青蓝紫粉白黑灰棕褐]色"
    modifier=r"(?:"+named_hue+r"(?:的)?)?"
    placement=re.compile(
        r"(?:前景|中景|后景|背景|远景|场景)(?:中|里)?(?:有|为|是|包含|[：:])\s*"+quantifier+modifier+alias+r"(?:入画|可见)?$"
        r"|(?:在|位于|坐在|站在|靠在|倚靠)"+modifier+alias+r"(?:旁边|旁|边|前|上)$"
        r"|^(?:场景[:：]\s*)?"+modifier+alias+r"(?:旁边|旁|边|前|上)$"
        r"|"+modifier+alias+r"(?:入画|可见)$")
    actual=[field_text(fields,p) for p in ("scene","depth")]
    if color:
        # Don't conflate refined shades of the same hue, or infer a hue
        # from material words. Contradictory basic hue claims on exactly
        # the same unqualified region need a new region/color decision.
        def basic_hue(word):
            match=re.fullmatch(r"(?:冷|暖|浅|深|暗|亮|纯)?([红橙黄绿青蓝紫粉白黑灰棕褐])(?:色)?",word)
            return match[1] if match else None
        target=basic_hue(color)
        # A tabletop color belongs to the surface, not a chair or its legs.
        # A differently colored whole table can have a distinct top, so
        # only an explicit same-region adjective/predicate conflicts.
        same=re.compile(r"(?P<before>"+named_hue+r")(?:的)?"+re.escape(region)+
                        r"|"+re.escape(region)+r"(?:为|是|呈)(?P<after>"+named_hue+r")")
        for source in actual:
            for hit in scoped_matches(source,same,physical_owner=True):
                color_match=same.fullmatch(hit.text)
                other=basic_hue(color_match["before"] or color_match["after"])
                if hit.state=="affirmed" and target and other and target!=other:
                    return False
    # The resolved field must bear the same physical placement, not a
    # location containing an incidental substring or an excluded object.
    for source in actual:
        for hit in scoped_matches(source,placement,physical_owner=True):
            if hit.state=="affirmed" and any(w.state=="affirmed" and
                    (w.text==hit.text or w.text.endswith(hit.text))
                    for w in scoped_matches(goal,placement,physical_owner=True)):
                return True
    return False


def surface_palette_value(relation):
    """Use the existing localized color schema; retain the visual role."""
    return {"controls":{"colors":[{"kind":"object","region":relation["region"],
                                   "color":relation["color"],"description":"作为"+relation["role"]}]}}


def merge_regional_palette(current, incoming):
    """Add local rows to an existing literal palette without overriding it."""
    def normalized(value):
        if isinstance(value,str) and value:
            return {"description":value}
        if isinstance(value,dict) and set(value)<={"description","controls"}:
            controls=value.get("controls",{})
            if (not isinstance(controls,dict) or set(controls)-{"colors"} or
                    "description" in value and not isinstance(value["description"],str)):
                return None
            return deepcopy(value)
        return None
    if not any(isinstance(value,dict) and isinstance(value.get("controls"),dict)
               and isinstance(value["controls"].get("colors"),list) and value["controls"]["colors"]
               for value in (current,incoming)):
        return None
    base,new=normalized(current),normalized(incoming)
    if base is None or new is None:
        return None
    if description:=new.get("description"):
        original=base.get("description","")
        if description not in original.split("；"):
            base["description"]="；".join(filter(None,(original,description)))
    rows=base.setdefault("controls",{}).setdefault("colors",[])
    for row in new.get("controls",{}).get("colors",[]):
        # An unqualified region cannot simultaneously carry two differing
        # color/role claims. The author must distinguish their subregions.
        if any(old.get("region")==row.get("region") and old!=row for old in rows):
            return None
        if row not in rows:
            rows.append(row)
    return base

def regional_palette_represented(text, value, emitted):
    """Deduplicate only the exact region/hue/role that survived rendering."""
    if not isinstance(value,(str,dict)) or not isinstance(emitted,str):
        return False
    relation=regional_color_clause(text)
    if not relation:
        return False
    if relation["kind"]=="background":
        description=value if isinstance(value,str) else value.get("description","")
        if not isinstance(description,str):
            return False
        for part in description.split("；"):
            stored=regional_color_clause(part)
            if (stored and stored["kind"]=="background" and stored["color"]==relation["color"]
                    and (relation["role"] is None or stored["role"]==relation["role"]) and part in emitted):
                return True
        return False
    if not isinstance(value,dict):
        return False
    row=surface_palette_value(relation)["controls"]["colors"][0]
    controls=value.get("controls",{})
    if not isinstance(controls,dict) or not isinstance(controls.get("colors"),list) or row not in controls["colors"]:
        return False
    from .global_look_controls import format_look_controls
    rendered=format_look_controls("palette",surface_palette_value(relation))
    return bool(rendered and all(part in emitted for part in rendered))


def parser_palette_carrier_issues(scene):
    """An earlier literal role must remain bound after edits/reframe.

    Leave opt-in typed palette regions and registered object bindings alone.
    The stricter witness rule belongs only to the parser's own exact row.
    """
    fields=scene.get("fields",{})
    entry=fields.get("palette",{})
    if entry.get("source")!="intent:literal" or entry.get("status") not in ("specified","inherited","variable"):
        return []
    value=entry.get("value")
    if not isinstance(value,dict):
        return []
    rows=value.get("controls",{}).get("colors",[])
    issues=[]
    for i,row in enumerate(rows):
        region=row.get("region")
        description=row.get("description","")
        if (set(row)=={"kind","region","color","description"}
                and row["kind"]=="object" and region in _SURFACE_ALIASES
                and description in {"作为主色","作为辅色","作为次色","作为强调色","作为点色"}
                and not carrier_declared(region,scene.get("goal"),fields,row["color"])):
            issues.append({"severity":"error","code":"GLOBAL_LOOK_PALETTE_CARRIER_UNBOUND",
                           "path":f"fields.palette.value.controls.colors.{i}.region",
                           "message":f"已有色彩落点{region}与当前实际入画载体不再对应；请明确可见区域或修订配色，不补造物件。"})
    return issues
