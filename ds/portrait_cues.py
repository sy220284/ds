"""Single-view clauses and observable portrait cues from the solo atlas."""
import re

ESTABLISHING = ("环境大远景", "大远景")
GROUND = ("保留脚下地面", "鞋底下留出地面", "脚下留出地面")


# Only an explicit crosswind and a joint, passive response (p. 334).
WIND = re.compile(r"风从([左右])侧?(?:吹)?向([左右])侧?")
_DRIFT_HAIR = r"头发|发丝|长发|短发|发梢"
_DRIFT_GARMENT = r"裙摆|衣摆|衣角|衣料"
_DRIFT_TARGET = rf"(?:{_DRIFT_HAIR}|{_DRIFT_GARMENT})"
_DRIFT_MANNER = r"(?:仍然|仍|还|轻轻|轻微|微微|自然|明显)?"
DRIFT = re.compile(rf"(?P<targets>{_DRIFT_TARGET}(?:(?:和|与){_DRIFT_TARGET})?)"
                   rf"(?:(?P<passive>被风{_DRIFT_MANNER}吹)|{_DRIFT_MANNER})(?:向|往)(?:身(?=[前后]))?(?P<direction>[左右前后])(?:侧|边|方)?"
                   rf"(?(passive)|{_DRIFT_MANNER}(?:飘动|飘起|飘|扬起|摆动))")


def drift_targets(match):
    if not match:
        return set()
    return {"hair" if re.fullmatch(_DRIFT_HAIR, target) else "garment"
            for target in re.split(r"和|与", match["targets"])}
NAMED_LIGHT = r"(?:伦勃朗式?光|蝴蝶光|负补光|侧光分割|正面柔光|逆光轮廓|阴影柔和)"


# A named main-light mode is not another independently aimed lamp.
# Negative fill reduces existing reflection; it is not a competing main mode.
_MAIN_LIGHT = ("伦勃朗光", "蝴蝶光", "正面柔光", "侧光分割")
_SILHOUETTE = r"(?:完整|纯|全身|侧脸|人物|局部)?剪影"
_SIDE_MODES = ("侧光", "硬侧光", "斜侧光", "左侧光", "右侧光")
_LIGHT_TOKEN = NAMED_LIGHT + r"|(?:" + "|".join(_SIDE_MODES) + r"|左侧逆光|右侧逆光)|" + _SILHOUETTE


# Strength is an authored attribute of a mechanism, not a new mechanism.
# Retain each original token as a conflict witness. No EV or measurement is
# inferred from qualitative strength, and no other prose is generalized.
_STRENGTH = r"(?:(?:强烈|较强|明显|轻微|略微|较弱|强|弱|轻)(?:的)?)?"
_NAMED_MODE = re.compile(rf"{_STRENGTH}(?P<mode>{_LIGHT_TOKEN})")
_REMBRANDT_ALIAS = re.compile(rf"{_STRENGTH}伦勃朗")
# Parse a complete sequence of named mechanisms, not a global split on
# conjunction characters (e.g. the 和 within 阴影柔和 is part of a name).
_NAMED_ITEM = rf"{_STRENGTH}(?:{_LIGHT_TOKEN}|伦勃朗)"
_NAMED_LIST = re.compile(rf"{_NAMED_ITEM}(?:\s*[＋+与和]\s*{_NAMED_ITEM})*")

# Explicit optical relations are separate from the named-light recipe.
# Bind only complete affirmative clauses: a direction is not a new lamp,
# a receiving surface is not a source, and qualitative strength is not EV.
_RELATION_DIRECTION = re.compile(
    r"(?P<role>主光|补光|轮廓光|背景光)(?:从|来自|由)(?:画面)?"
    r"(?P<direction>[左右](?:[前后上下])?|[前后上下])(?:方|侧)(?:来|照来|射来|照入|射入)?")
_RELATION_RECEIVER = (r"(?:人物(?:的)?|主体(?:的)?|她(?:的)?|他(?:的)?)?"
                      r"(?:面部暗侧|脸部暗侧|暗侧脸颊|左侧脸颊|右侧脸颊|左脸颊|右脸颊|"
                      r"左颊|右颊|脸颊|面颊|侧脸|双眼|眼睛|眼部|面部|脸部|脸|肩线|肩头|肩部|肩|头发|发丝|发梢|衣服|衣料|"
                      r"服装|背景|墙面|墙壁|墙|地面|地板|窗帘|道具)(?:上|处)?")
# A complete coordinated receiving-surface list shares one asserted source.
_RELATION_RECEIVERS = _RELATION_RECEIVER + r"(?:(?:与|和|及)" + _RELATION_RECEIVER + r")*"
_SOURCE_LOCATIONS = ("环境","门内","门外","窗内","窗外","天窗","天空","白墙","灰墙","墙面",
                     "地面","雪面","水面","玻璃面","窗洞","墙壁")
_RELATION_SOURCE = (r"(?P<location>"+"|".join(_SOURCE_LOCATIONS)+r")(?:的)?"
                    r"(?P<quality>反射光|反光|暖光|冷光|自然光|柔光|硬光|阳光|天光|灯光)")
_RELATION_INTENSITY = r"(?:轻轻|微微|柔和地?|均匀地?|明显地?|轻微|略微)?"
_RECEIVER_FROM = re.compile(r"(?P<receiver>"+_RELATION_RECEIVER+r")(?:由|靠|依靠|受到)"
                            r"(?P<source>"+_RELATION_SOURCE+r")(?P<intensity>"+_RELATION_INTENSITY+r")"+
                            r"(?:照亮|提亮|补亮|有细节|保留细节|保持细节)")
_TINT_REGION = r"(?:面部|脸部|脸颊|脸|背景)"
_TINT_LIGHT = r"(?P<tint>暖|冷)(?:色)?光(?:线)?"
_TINT_RECEIVER = re.compile(r"(?P<receiver>"+_TINT_REGION+r")(?:由|受到|受)?"+
                            _TINT_LIGHT+r"(?:照亮|照射)?")
_TINT_SOURCELESS = re.compile(_TINT_LIGHT+r"(?:照亮|照在|照射在)(?P<receiver>"+_TINT_REGION+r")")
_SHADOW_RECEIVER = re.compile(r"(?P<shape>(?:小片|大片|一小片|一大片|斑驳|细碎|清晰|柔和)?"
                              r"(?:树影|枝叶投影|窗框投影|建筑投影|阴影|光斑|光带))"
                              r"(?:落在|投在|投到|照在|打在)(?P<receiver>"+_RELATION_RECEIVER+r")")
_NAMED_RECEIVER = re.compile(r"(?P<mode>伦勃朗(?:式)?(?:主)?光|蝴蝶(?:主)?光|正面柔光|侧光分割)"
                             r"(?:照亮|照在|落在|打在)(?P<receiver>"+_RELATION_RECEIVERS+r")")
_NEGATIVE_FILL_RECEIVER = re.compile(r"(?P<receiver>"+_RELATION_RECEIVER+r")(?:保持|使用|采用)负补光")


_DIRECT_SOURCES={"窗光":"window_light","阳光":"sunlight","日光":"sunlight",
                 "天光":"skylight","灯光":"lamp_light","自然光":"natural_light"}
_REFLECTION_SOURCES={"墙面":"wall_reflection","白墙":"wall_reflection","灰墙":"wall_reflection",
                     "墙壁":"wall_reflection","墙":"wall_reflection","地面":"ground_reflection","雪面":"snow_reflection","水面":"water_reflection"}
# A source may be physically named or assigned a photographic role. Direction
# is independent of identity; explicit "another lamp" names a distinct source.
_SOURCE_ROLE = r"(?:主光|补光|轮廓光|背景光)"
_SOURCE_LAMP = r"(?:另一盏|一盏)(?:暖色|冷色|暖|冷)?灯"
_SOURCE_NAME = r"(?:"+ "|".join(_DIRECT_SOURCES) + r"|"+_SOURCE_ROLE+r"|"+_SOURCE_LAMP+r")"
_SOURCE_DIRECTION = r"[左右](?:[前后上下])?|[前后上下]"
_SOURCE_POSITION = r"(?:(?:画面)?(?P<before>"+_SOURCE_DIRECTION+r")(?:方|侧|面|边))?"
_SOURCE_AFTER = r"(?:(?:从|来自)(?:画面)?(?:(?P<after>"+_SOURCE_DIRECTION+r")(?:方|侧|面)|(?P<rear>背后)))?"
_SOURCE_QUALITY = r"(?:柔和地?|强烈地?|轻轻|微微)?"
_LIGHT_TO = r"(?:照射在|照亮|照在|照到|照射|照|落在|落到|打在|补亮|提亮|托起)"
_SOURCE_HEAD = r"(?:同一(?=主光|补光|轮廓光|背景光))?"+_SOURCE_POSITION+r"(?P<quality_before>"+_SOURCE_QUALITY+r")(?P<source>"+_SOURCE_NAME+r")"+_SOURCE_AFTER
_DIRECT_ORIGIN=re.compile(_SOURCE_HEAD+r"(?:来|照来|射来|照入|射入)?")
_DIRECT_RECEIVER=re.compile(_SOURCE_HEAD+
    r"(?P<only>只|仅)?(?P<negative>不直接|不)?(?P<quality_after>"+_SOURCE_QUALITY+r")(?:斜|直接)?"+
    _LIGHT_TO+r"(?P<receiver>"+_RELATION_RECEIVERS+r")")
_DIRECT_RECEIVER_REVERSED=re.compile(r"(?P<receiver>"+_RELATION_RECEIVER+r")(?:由|靠)"
    +_SOURCE_HEAD+r"(?P<only>只|仅)?(?P<negative>不直接|不)?(?P<quality_after>"+_SOURCE_QUALITY+r")"+_LIGHT_TO)
# A reflector's position is compositional, independently of the receiving
# surface. Reuse the same direction grammar as direct illumination; do not
# interpret the reflector as an additional direct emitter.
_REFLECTION_HEAD = _SOURCE_POSITION+r"(?:的)?(?P<surface>"+"|".join(_REFLECTION_SOURCES)+r")(?:的)?(?:反射光|反光)"
_REFLECTION_TO = _SOURCE_QUALITY+r"(?:补亮|照亮|提亮|填亮|托起)"
_INDIRECT_RECEIVER = re.compile(_REFLECTION_HEAD+_REFLECTION_TO+r"(?P<receiver>"+_RELATION_RECEIVERS+r")")
_INDIRECT_RECEIVER_REVERSED = re.compile(r"(?P<receiver>"+_RELATION_RECEIVER+r")(?:由|靠|依靠|受到)"
    +_REFLECTION_HEAD+_REFLECTION_TO)
_CONTEXT_DIRECT_EXCLUSION=re.compile(r"不直接(?:照亮|照射在|照在|照到|照射|照)(?P<receiver>"+_RELATION_RECEIVER+r")")

# Receiver-first shadows express a local outcome. A named emitter and an
# occluder are different roles; a bare shadow names neither. Strong light
# is not by itself a hard shadow; only explicit edge terms below qualify.
_SHADOW_CASTERS_PHRASE = r"(?:窗框|百叶窗|枝叶|树|建筑)"
_SHADOW_EDGE = r"(?:轮廓清晰的硬阴影|硬边阴影|硬阴影|柔边阴影|软阴影|柔和的?阴影|阴影)"
_SHADOW_LOCAL = re.compile(
    r"(?:(?:(?P<caster>"+_SHADOW_CASTERS_PHRASE+r")|(?P<source>"+_SOURCE_NAME+r"))在)?"
    r"(?P<receiver>"+_RELATION_RECEIVER+r")(?:投下|投出|形成|呈现|另有|出现)(?P<edge>"+_SHADOW_EDGE+r")")
_SHADOW_LOCAL_FORWARD = re.compile(
    r"(?P<edge>"+_SHADOW_EDGE+r")(?:落在|投在|投到)(?P<receiver>"+_RELATION_RECEIVER+r")")

# Complete explicit light transport, not evidence of a new emitter or
# an inferred opacity from the material name. Only finite physical
# transparency terms and directly named carriers qualify here.
_TRANSMISSION_MEDIA = r"玻璃窗|玻璃|窗帘|纱帘|薄纱"
_TRANSMISSION_OPACITY = {"透明":"transparent","半透明":"translucent","不透明":"opaque",
                         "完全不透光":"opaque","完全透光":"transparent"}
_TRANSMITTED_RECEIVER = re.compile(
    r"(?P<source>"+_SOURCE_NAME+r")(?:穿过|透过)"
    r"(?P<opacity>"+"|".join(_TRANSMISSION_OPACITY)+r")?(?P<medium>"+_TRANSMISSION_MEDIA+r")"
    +_LIGHT_TO+r"(?P<receiver>"+_RELATION_RECEIVER+r")")


def _source_identity(source):
    role={"主光":"key_light","补光":"fill_light","轮廓光":"rim_light","背景光":"background_light"}
    return (_DIRECT_SOURCES.get(source) or role.get(source)
            or ("other_lamp" if source.startswith("另一盏") else "lamp_light"))


_SOURCE_IDS = frozenset((*_DIRECT_SOURCES.values(), "key_light", "fill_light",
                         "rim_light", "background_light", "other_lamp"))


def _local_shadow(text):
    match = _SHADOW_LOCAL.fullmatch(text) or _SHADOW_LOCAL_FORWARD.fullmatch(text)
    if not match:
        return None
    result = {"kind":"shadow_placement","receiver":match["receiver"]}
    groups = match.groupdict()
    shape = groups["edge"]
    if "硬" in shape:
        result["edge"] = "hard"
    elif "软" in shape or "柔" in shape:
        result["edge"] = "soft"
    if groups.get("caster"):
        result["occluder"] = groups["caster"]
    if groups.get("source"):
        result["source_id"] = _source_identity(groups["source"])
    return result


def transmitted_light_relation(text):
    """A literal emitting role, transmitting medium, and receiving region."""
    if not isinstance(text,str) or not (match:=_TRANSMITTED_RECEIVER.fullmatch(text)):
        return None
    result = {"kind":"transmission", "source_id":_source_identity(match["source"]),
              "medium":match["medium"], "receiver":match["receiver"]}
    if match["opacity"]:
        result["opacity"] = _TRANSMISSION_OPACITY[match["opacity"]]
    return result



def contextual_direct_exclusion(text):
    return _CONTEXT_DIRECT_EXCLUSION.fullmatch(text) if isinstance(text,str) else None


def receiver_key(value):
    return _RECEIVER_KEYS.get(re.sub(r"^(?:人物|主体|她|他)(?:的)?","",value).removesuffix("上").removesuffix("处"))



def receiver_operands(value, start=0):
    """Exact ordered receiver operands, retaining each local source span."""
    if not isinstance(value,str) or not re.fullmatch(_RELATION_RECEIVERS,value):
        return ()
    parts=tuple((m.group(),(start+m.start(),start+m.end()))
                for m in re.finditer(_RELATION_RECEIVER, value))
    # A mixed explicitly named actor list needs separate owner binding.
    references={m[1] for part,_ in parts if (m:=re.match(r"^(她|他)(?:的)?",part))}
    return parts if len(references)<=1 else ()


def source_first_relation(text):
    """One exact source->receiver statement, preserving light path and polarity."""
    if not isinstance(text,str):
        return None
    if m:=(_DIRECT_RECEIVER.fullmatch(text) or _DIRECT_RECEIVER_REVERSED.fullmatch(text)):
        if m["only"] and m["negative"]:
            return None
        source=m["source"]
        after=m["after"] or ("后" if m["rear"] else None)
        if m["before"] and after and m["before"]!=after:
            return None
        source_id=_source_identity(source)
        parts=receiver_operands(m["receiver"],m.start("receiver"))
        if not parts or len(parts)>1 and m["negative"]:
            # Do not distribute ambiguous negation over a conjunction.
            return None
        relation={"kind":"source_receiver","mode":"direct","source_id":source_id,
                "receiver":m["receiver"],"target_span":m.span("receiver"),
                "negative":bool(m["negative"]),"only":bool(m["only"])}
        if len(parts)>1:
            relation["receivers"]=tuple(part for part,_ in parts)
        if direction:=m["before"] or after:
            relation["direction"]=direction
        if any(m[key].startswith("柔和") for key in ("quality_before","quality_after")):
            relation["quality"]="soft"
        return relation
    m = _INDIRECT_RECEIVER.fullmatch(text)
    if m is None:
        reversed_match = _INDIRECT_RECEIVER_REVERSED.fullmatch(text)
        # Unpositioned receiver-first relations already carry a legacy
        # strength/source atom through _RECEIVER_FROM. Keep that contract.
        if reversed_match and reversed_match["before"]:
            m = reversed_match
    if m:
        parts=receiver_operands(m["receiver"],m.start("receiver"))
        if not parts:
            return None
        relation = {"kind":"source_receiver","mode":"indirect","source_id":_REFLECTION_SOURCES[m["surface"]],
                    "receiver":m["receiver"],"target_span":m.span("receiver"),"negative":False,"only":False}
        if len(parts)>1:
            relation["receivers"]=tuple(part for part,_ in parts)
        if m["before"]:
            relation["direction"] = m["before"]
        return relation
    return None


def receiver_scope(receiver, actor):
    """Resolve an actual receiver without inferring actor identity."""
    key=receiver_key(receiver)
    if key is None:
        return None
    if key in ("face","cheeks","left_cheek","right_cheek","shadow_face","eyes","shoulder","hair","hair_tips","garment"):
        if not actor:
            return None
        canonical=f"{actor}.{key}"
        role="object" if key=="garment" else "body_part"
    else:
        canonical=key
        role="surface" if key in ("wall","ground","floor","curtain") else "region" if key=="background" else "object"
    return canonical,role


def source_receiver_values(relation, actor):
    """Typed source identity and receiver, independent of light color."""
    if scope:=receiver_scope(relation["receiver"],actor):
        return relation["source_id"],relation["mode"]+".receiver",*scope
    return None


def scoped_source_receivers(text, *, joined_field=False):
    """Bind a source-less direct exclusion only to an adjacent direct source."""
    from .author_facts import scoped_clauses
    if not isinstance(text,str):
        return []
    rows=[]
    previous=None
    end=0
    for start,clause,pending in scoped_clauses(text):
        raw=clause.strip()
        lo=start+len(clause)-len(clause.lstrip())
        if pending or text[start:start+len(clause)]!=clause:
            previous=None
            continue
        relation=source_first_relation(raw)
        if not relation and (m:=contextual_direct_exclusion(raw)) and previous and previous["mode"]=="direct":
            sep=text[end:lo]
            if re.fullmatch(r"\s*[，,；;]\s*" if joined_field else r"\s*[，,]\s*",sep):
                relation={"kind":"source_receiver","mode":"direct","source_id":previous["source_id"],
                          "receiver":m["receiver"],"target_span":m.span("receiver"),"negative":True,"only":False,
                          "context_span":previous["span"]}
        if relation:
            parts=receiver_operands(relation["receiver"],relation["target_span"][0])
            regions=tuple(dict.fromkeys(receiver_key(part) for part,_ in parts))
            if parts and all(regions):
                relation={**relation,"raw":raw,"span":(lo,lo+len(raw))}
                for part,bounds in parts:
                    rows.append({**relation,"receiver":part,"target_span":bounds,
                                 "receiver_key":receiver_key(part),"receiver_group":regions})
        previous=relation
        end=lo+len(raw)
    return rows


def tinted_receiver_relation(text):
    """An exact qualitative light color at a receiver, emitter unspecified."""
    if isinstance(text,str) and (m:=(_TINT_RECEIVER.fullmatch(text) or _TINT_SOURCELESS.fullmatch(text))):
        return {"kind":"tinted_receiver","receiver":m["receiver"],
                "color":"warm" if m["tint"]=="暖" else "cool"}
    return None


# A named emitter is not a receiver. A colored visible reflection is not
# a new emitter or proof it came from a nearby light of the same hue.
_EMITTER_FIXTURES=("灯牌","灯箱","霓虹灯","路灯","台灯","壁灯")
_LIGHT_HUES={"蓝":"blue","红":"red","绿":"green","紫":"purple","黄":"yellow","白":"white","暖":"warm","冷":"cool"}
_EMITTER_COLOR=re.compile(r"(?:(?:画面)?(?P<direction>[左右前后上下])(?:侧|方|边)(?:的)?)?"
    r"(?P<source>"+"|".join(_EMITTER_FIXTURES)+r")(?:发出|发着|发射)(?P<color>"+"|".join(_LIGHT_HUES)+r")(?:色)?光")
_REFLECTED_SURFACES=("湿地","湿润地面","潮湿地面","湿漉漉的地面","积水","水面","湿石板","玻璃面")
_REFLECTED_APPEARANCE=re.compile(r"(?P<color>"+"|".join(_LIGHT_HUES)+r")(?:色)?倒影(?:落在|映在|出现在)"
    r"(?:(?P<actor>她|他|人物)(?:的)?身后(?:的)?)?(?P<receiver>"+"|".join(_REFLECTED_SURFACES)+r")")


def source_origin_relation(text):
    """Named physical emitter and direction, without an invented receiver or key role."""
    if not isinstance(text,str) or not (match:=_DIRECT_ORIGIN.fullmatch(text)):
        return None
    if match["source"] not in _DIRECT_SOURCES:
        return None
    after=match["after"] or ("后" if match["rear"] else None)
    before=match["before"]
    if before and after and before!=after or not (direction:=before or after):
        return None
    return {"kind":"source_direction","source_id":_DIRECT_SOURCES[match["source"]],"direction":direction}


def local_light_relation(text):
    """One exact authored relation, without inferring a second source or EV."""
    if not isinstance(text,str):
        return None
    if emitter:=_EMITTER_COLOR.fullmatch(text):
        return {"kind":"emitter_color","source":emitter["source"],"color":_LIGHT_HUES[emitter["color"]],
                **({"direction":emitter["direction"]} if emitter["direction"] else {})}
    if reflection:=_REFLECTED_APPEARANCE.fullmatch(text):
        return {"kind":"reflected_appearance","receiver":reflection["receiver"],"color":_LIGHT_HUES[reflection["color"]],
                **({"actor":reflection["actor"],"relation":"behind_actor"} if reflection["actor"] else {})}
    if relation:=source_first_relation(text) or source_origin_relation(text):
        return relation
    if relation:=transmitted_light_relation(text):
        return relation
    if relation:=_local_shadow(text):
        return relation
    if tint:=tinted_receiver_relation(text):
        return tint
    if m := _RELATION_DIRECTION.fullmatch(text):
        return {"kind":"direction","role":m["role"],"direction":m["direction"]}
    if (m:=_DIRECT_ORIGIN.fullmatch(text)) and m["source"] in _LIGHT_ROLES:
        before,after=m["before"],m["after"] or ("后" if m["rear"] else None)
        if (before or after) and (not before or not after or before==after):
            return {"kind":"direction","role":m["source"],"direction":before or after}
    if m := _RECEIVER_FROM.fullmatch(text):
        return {"kind":"illumination","receiver":m["receiver"],"source":m["source"],
                "location":m["location"],"quality":m["quality"],"intensity":m["intensity"]}
    if m := _SHADOW_RECEIVER.fullmatch(text):
        return {"kind":"placement","receiver":m["receiver"],"shape":m["shape"]}
    if m := _NAMED_RECEIVER.fullmatch(text):
        mode=m["mode"].replace("式","").replace("主","")
        receivers=tuple(part for part,_ in receiver_operands(m["receiver"]))
        if not receivers:
            return None
        return {"kind":"named_receiver","receiver":m["receiver"],"mode":mode,
                **({"receivers":receivers} if len(receivers)>1 else {})}
    if m := _NEGATIVE_FILL_RECEIVER.fullmatch(text):
        return {"kind":"named_receiver","receiver":m["receiver"],"mode":"负补光"}
    return None

# Canonical projection of the same admitted local relation (no second
# independent regex pass over neighboring objects or unsupported prose).
_LIGHT_ROLES = {"主光":"key","补光":"fill","轮廓光":"rim","背景光":"background"}
_LIGHT_DIRECTIONS = {"左":"left","右":"right","前":"front","后":"rear","上":"up","下":"down"}
_RECEIVER_KEYS = {
    "面部暗侧":"shadow_face","脸部暗侧":"shadow_face","暗侧脸颊":"shadow_face",
    "左侧脸颊":"left_cheek","左脸颊":"left_cheek","左颊":"left_cheek",
    "右侧脸颊":"right_cheek","右脸颊":"right_cheek","右颊":"right_cheek",
    "面部":"face","脸部":"face","脸":"face","侧脸":"face","脸颊":"cheeks","面颊":"cheeks",
    "双眼":"eyes","眼睛":"eyes","眼部":"eyes",
    "肩线":"shoulder","肩头":"shoulder","肩部":"shoulder","肩":"shoulder",
    "头发":"hair","发丝":"hair","发梢":"hair_tips","衣服":"garment","衣料":"garment","服装":"garment",
    "背景":"background","墙面":"wall","墙壁":"wall","墙":"wall","地面":"ground","地板":"floor","窗帘":"curtain","道具":"prop"}
_LIGHT_PATTERNS = {"伦勃朗光":"rembrandt","蝴蝶光":"butterfly","正面柔光":"front_soft","侧光分割":"split"}
_QUALITY_KEYS = {"自然光":"natural","柔光":"soft","硬光":"hard","阳光":"sunlight","天光":"skylight","灯光":"lamp"}
_SHADOW_CASTERS = {"树影":"树","枝叶投影":"枝叶","窗框投影":"窗框","建筑投影":"建筑"}


def light_relation_atom(text):
    relation=local_light_relation(text)
    if not relation:
        return None
    kind=relation["kind"]
    if kind=="direction":
        return "light.direction",{"kind":_LIGHT_ROLES[relation["role"]],
                    "direction":"_".join(_LIGHT_DIRECTIONS[c] for c in relation["direction"])}
    if kind=="source_direction":
        return "light.direction",{"kind":relation["source_id"],
                    "direction":"_".join(_LIGHT_DIRECTIONS[c] for c in relation["direction"])}
    if kind=="emitter_color":
        return "light.source",{"source":relation["source"],"color":relation["color"],
                    **({"direction":_LIGHT_DIRECTIONS[relation["direction"]]} if "direction" in relation else {})}
    if kind=="reflected_appearance":
        return "light.receiver",{"receiver":relation["receiver"],"color":relation["color"],
                    **({"relation":"behind_actor"} if relation.get("actor") else {})}
    receiver=re.sub(r"^(?:人物|主体|她|他)(?:的)?","",relation["receiver"])
    receiver=_RECEIVER_KEYS.get(receiver.removesuffix("上").removesuffix("处"))
    if receiver is None:
        return None
    if kind=="source_receiver" and not relation["negative"] and "quality" in relation:
        return "light.receiver",{"receiver":receiver,"source_id":relation["source_id"],"quality":relation["quality"]}
    if kind=="shadow_placement":
        return "shadow",{"receiver":receiver, **{key:relation[key] for key in
                    ("edge","occluder","source_id") if key in relation}}
    if kind=="transmission":
        return "light.source",{"kind":"transmitted_path","receiver":receiver,
                    **{key:relation[key] for key in ("source_id","medium","opacity") if key in relation}}
    if kind=="tinted_receiver":
        return "light.receiver",{"receiver":receiver,"color":relation["color"]}
    if kind=="named_receiver":
        mode=relation["mode"]
        if mode=="负补光":
            return "light.source",{"kind":"negative_fill","receiver":receiver}
        if mode in _LIGHT_PATTERNS:
            return "light.source",{"kind":"key","pattern":_LIGHT_PATTERNS[mode],"receiver":receiver}
    if kind=="illumination":
        location,quality=relation["location"],relation["quality"]
        if quality in ("反光","反射光"):
            value={"kind":"reflected_fill","receiver":receiver}
            if location!="环境": # ambient reflection does not name a physical carrier
                value["source"]=location
            if relation["intensity"] in ("轻轻","微微","轻微","略微"):
                value["strength"]="weak"
            return "light.source", value
        value={"receiver":receiver,"source":location}
        if quality in ("暖光","冷光"):
            value["color"]="warm" if quality=="暖光" else "cool"
        elif quality in _QUALITY_KEYS:
            value["quality"]=_QUALITY_KEYS[quality]
        return "light.receiver",value
    if kind=="placement":
        shape=relation["shape"]
        if caster:=next((value for suffix,value in _SHADOW_CASTERS.items() if shape.endswith(suffix)),None):
            return "shadow",{"occluder":caster,"receiver":receiver}
    return None



def light_relation_atoms(text):
    relation=local_light_relation(text)
    if relation and relation["kind"]=="named_receiver" and relation.get("receivers"):
        receivers=[receiver_key(part) for part in relation["receivers"]]
        if all(receivers):
            return [("light.source",{"kind":"key","pattern":_LIGHT_PATTERNS[relation["mode"]],
                                     "receiver":region}) for region in dict.fromkeys(receivers)]
        return []
    atom=light_relation_atom(text)
    return [atom] if atom else []


def valid_light_relation_atom(axis, value):
    if not isinstance(value,dict) or not all(isinstance(v,str) for v in value.values()):
        return False
    keys=set(value)
    receiver=value.get("receiver")
    if axis=="light.direction":
        dirs=set(_LIGHT_DIRECTIONS.values()) | {a+"_"+b for a in ("left","right") for b in ("front","rear","up","down")}
        return keys=={"kind","direction"} and value["kind"] in (*_LIGHT_ROLES.values(),*_DIRECT_SOURCES.values()) and value["direction"] in dirs
    if axis=="light.source" and value.get("source") in _EMITTER_FIXTURES:
        return ({"source","color"} <= keys <= {"source","color","direction"}
                and value["color"] in _LIGHT_HUES.values()
                and ("direction" not in value or value["direction"] in _LIGHT_DIRECTIONS.values()))
    if axis=="light.receiver" and receiver in _REFLECTED_SURFACES:
        return ({"receiver","color"} <= keys <= {"receiver","color","relation"}
                and value["color"] in _LIGHT_HUES.values()
                and ("relation" not in value or value["relation"]=="behind_actor"))
    if receiver not in _RECEIVER_KEYS.values():
        return False
    if axis=="shadow":
        return (keys <= {"occluder","receiver","edge","source_id"}
                and not {"occluder","source_id"} <= keys
                and ("occluder" not in value or value["occluder"] in (*_SHADOW_CASTERS.values(), "百叶窗"))
                and ("source_id" not in value or value["source_id"] in _SOURCE_IDS)
                and ("edge" not in value or value["edge"] in ("hard","soft")))
    if axis=="light.receiver":
        if keys=={"receiver","source_id","quality"}:
            return value["source_id"] in _SOURCE_IDS and value["quality"]=="soft"
        if keys=={"receiver","color"}:
            return value["color"] in ("warm","cool") and receiver in ("face","cheeks","background")
        return (value.get("source") in _SOURCE_LOCATIONS and
                (keys=={"receiver","source","color"} and value["color"] in ("warm","cool")
                 or keys=={"receiver","source","quality"} and value["quality"] in _QUALITY_KEYS.values()))
    if axis=="light.source":
        if value.get("kind")=="transmitted_path":
            return ({"kind","receiver","source_id","medium"} <= keys <= {"kind","receiver","source_id","medium","opacity"}
                    and value["source_id"] in _SOURCE_IDS and re.fullmatch(_TRANSMISSION_MEDIA,value["medium"]) is not None
                    and ("opacity" not in value or value["opacity"] in _TRANSMISSION_OPACITY.values()))
        if value.get("kind")=="key":
            return keys=={"kind","pattern","receiver"} and value["pattern"] in _LIGHT_PATTERNS.values()
        if value.get("kind")=="negative_fill":
            return keys=={"kind","receiver"}
        if value.get("kind")=="reflected_fill":
            return (keys <= {"kind","receiver","source","strength"} and
                    ("source" not in value or value["source"] in _SOURCE_LOCATIONS[1:]) and
                    ("strength" not in value or value["strength"]=="weak"))
    return False


def _key_direction_axes(direction):
    return {axis: next(c for c in direction if c in pair)
            for axis,pair in (("lateral","左右"),("depth","前后"),("vertical","上下"))
            if any(c in pair for c in direction)}



def source_direction_evidence(words):
    """Exact, already-scoped direct origin and receiver direction evidence."""
    for word in words:
        raw=re.sub(r"^(?:光线|布光)[:：]\s*","",word)
        relation=source_origin_relation(raw) or source_first_relation(raw)
        if relation and (relation["kind"]=="source_direction" or relation.get("mode")=="direct") and relation.get("direction"):
            yield relation["source_id"],_key_direction_axes(relation["direction"]),word


_ROLE_COLOR = re.compile(r"(?P<color>红|橙|黄|绿|青|蓝|紫|粉|白)(?:色)?(?P<role>"+_SOURCE_ROLE+r")")


def source_axis_conflicts(words):
    """Contradictions on a single named emitter axis, not independent lamps."""
    occupied={}
    conflicts=[]
    evidence=list(source_direction_evidence(words))
    for word in words:
        if match:=_ROLE_COLOR.fullmatch(word):
            evidence.append((_source_identity(match["role"]),{"color":match["color"]},word))
    for identity,axes,word in evidence:
        for axis,component in axes.items():
            prior=occupied.setdefault((identity,axis),{})
            if prior and component not in prior:
                pair=(next(iter(prior.values())),word)
                if pair not in conflicts:
                    conflicts.append(pair)
            prior.setdefault(component,word)
    return conflicts


def _relation_key_axes(relation):
    if relation and (relation["kind"]=="direction" and relation["role"]=="主光"
                     or relation["kind"]=="source_receiver" and relation["source_id"]=="key_light" and relation.get("direction")):
        return _key_direction_axes(relation["direction"])
    return {}


def _named_key_axes(mode):
    if mode not in ("左侧光","右侧光","左侧逆光","右侧逆光"):
        return {}
    return {"lateral":mode[0],**({"depth":"后"} if mode.endswith("逆光") else {})}


def named_light_claims(value):
    """Exact locally affirmed named mechanisms and unaltered source tokens."""
    from .fact_closure import _clauses
    claims = []
    for word in _clauses(value):
        word = re.sub(r"^(?:光线|布光|主光)[:：]\s*", "", word)
        relation=local_light_relation(word)
        if relation and relation["kind"]=="named_receiver":
            # An explicit background/other-surface receiver does not assert
            # the model-facing portrait recipe on the subject's face.
            regions={receiver_key(part) for part in relation.get("receivers",(relation["receiver"],))}
            if relation["mode"]=="负补光" or regions & {"face","cheeks","left_cheek","right_cheek","shadow_face","eyes"}:
                claims.append((relation["mode"],word))
            continue
        if not _NAMED_LIST.fullmatch(word):
            continue
        parts = [match[0] for match in re.finditer(_NAMED_ITEM, word)]
        # The painter's name alone is not light evidence, but a known lighting
        # mechanism in the same exact joined list disambiguates its alias.
        named = any(_NAMED_MODE.fullmatch(part) for part in parts)
        local = []
        for part in parts:
            if match := _NAMED_MODE.fullmatch(part):
                mode = match["mode"].replace("伦勃朗式光", "伦勃朗光")
            elif named and _REMBRANDT_ALIAS.fullmatch(part):
                mode = "伦勃朗光"
            else:
                break
            local.append((mode, part))
        else:
            claims.extend(local)
    return tuple(dict.fromkeys(claims))


def named_light_tokens(value):
    return tuple(dict.fromkeys(mode for mode, _ in named_light_claims(value)))



# A side qualifier can refine one lateral facial shaping pattern. It cannot
# turn a frontal pattern into two independently aimed, unnamed key lights.
_SIDE_QUALIFIERS = ("左侧光", "右侧光")
_LATERAL_MAIN = ("伦勃朗光", "侧光分割")
_FRONT_MAIN = ("蝴蝶光", "正面柔光")


def partial_silhouette_with_face(value):
    """A generic contour effect plus a separately declared facial receiver.
    A complete silhouette or the explicitly dark profile is not narrowed.
    """
    from .fact_closure import _clauses
    modes=set(named_light_tokens(value))
    if not modes & {"剪影","人物剪影","局部剪影"} or modes & {"完整剪影","纯剪影","全身剪影","侧脸剪影"}:
        return False
    face={"face","cheeks","left_cheek","right_cheek","shadow_face","eyes"}
    for word in _clauses(value):
        relation=local_light_relation(re.sub(r"^(?:光线|布光)[:：]\s*","",word))
        if relation and relation["kind"] in {"named_receiver","source_receiver","tinted_receiver"} and not relation.get("negative"):
            if {receiver_key(part) for part in relation.get("receivers",(relation.get("receiver"),)) if part} & face:
                return True
    return any(not row["negative"] and row["receiver_key"] in face for row in scoped_source_receivers(value))


def _named_key_conflict(evidence, *, partial=False):
    """Return original conflicting claims; explicit separate source roles
    are not inferred from a list of unbound portrait-light names."""
    main = [mode for mode in evidence if mode in _MAIN_LIGHT]
    dark = next((mode for mode in evidence if re.fullmatch(_SILHOUETTE, mode)), None)
    sides = [mode for mode in evidence if mode in _SIDE_QUALIFIERS]
    lateral = [mode for mode in evidence if mode in _SIDE_MODES]
    if main and dark and not partial:
        return evidence[main[0]], evidence[dark], "同一人物面部塑形主光与剪影互斥，请选择可见的面部明暗或完整暗轮廓。"
    if len(main) > 1:
        return evidence[main[0]], evidence[main[1]], "同一人物同一帧指定了不同主光塑形，请选定主光；负补光等辅助方式可以另行保留。"
    if len(sides) > 1 or main and main[0] in _FRONT_MAIN and lateral:
        a, b = (sides[0], sides[1]) if len(sides) > 1 else (main[0], lateral[0])
        return evidence[a], evidence[b], "同一未分配角色的主光要求相反或不同光位，请明确主光方向；若为不同光源，请分别声明主光与辅助光的角色和受照目标。"
    return None


# Only complete exclusion/only clauses on the same named or generic key.
# Local effects (光斑/背景光), partial receiver qualifiers and represented
# words cannot prove that the actual facial key is withheld.
_KEY_SOURCE = r"(?:主光|光线|伦勃朗式?光|蝴蝶光|正面柔光|侧光分割)"
_FACE_REGION = r"(?:人物(?:身上|身体|面部|脸部)?|主体(?:身上|身体|面部|脸部)?|面部|脸部|脸|正脸)"
_OTHER_REGION = r"(?:背景|墙面|地面|衣料|衣服|服装|肩部|头发|发丝|道具)"
_LIGHT_CONTACT = r"(?:照(?:亮|到|射|在)?|落(?:在|到))"
_KEY_WITHHELD = re.compile(
    rf"(?P<key>{_KEY_SOURCE})(?:(?:只|仅){_LIGHT_CONTACT}{_OTHER_REGION}|"
    rf"(?:(?:不要|禁止|避免|不得|不许|不){_LIGHT_CONTACT}|避开){_FACE_REGION})(?:上|处)?"
)


def _face_key_exclusions(words):
    for original in words:
        phrase = re.sub(r"^(?:光线|布光|主光)[:：]\s*", "", original)
        if match := _KEY_WITHHELD.fullmatch(phrase):
            yield match["key"].replace("伦勃朗式光", "伦勃朗光"), original


# Source-bound local focus hierarchy; unlike lighting, clarity has no
# implied brightness, source position, or mandatory focal length.
FACE_SHARP_CLAIM = re.compile(r"(?:脸|脸部|面部)(?:是最(?:清楚|清晰)的(?:地方|区域)|最(?:清楚|清晰)|对焦|合焦)|对焦(?:脸|脸部|面部)")
FACE_SOFT_CLAIM = re.compile(r"(?:脸|脸部|面部)(?:在后面|在后方|在背景)?(?:完全)?(?:虚化|失焦)")

def face_receiver_state(scene, actor, *, visible_face=None):
    """Observe actual scope/pose; body-back does not prove head-back."""
    from .fact_closure import _clauses, _BACK, _HEAD_BACK, _FACE_ABSENT, _OWNER, _LABEL
    from .actor_applicability import stored_actor_path
    from .author_facts import field_text
    from .frame_visibility import motion_part_visible, _lists, _token, _owners, _scopes
    fields = scene.get("fields", {})
    if visible_face is None:
        visible_face = motion_part_visible(scene, actor, "face")
    if not visible_face:
        return "hidden"
    # A known hidden face at the current actor or crop beats body orientation.
    words = _clauses(scene.get("goal")) + _clauses(field_text(fields, "framing"))
    for axis in ("pose", "body_orientation", "head_pose"):
        words += _clauses(field_text(fields, stored_actor_path(fields, f"subjects.{actor}.{axis}")))
    words = [_OWNER.sub("", _LABEL.sub("", word)) for word in words]
    if any(_FACE_ABSENT.fullmatch(word) or _HEAD_BACK.fullmatch(word) for word in words):
        return "hidden"
    if any(_BACK.fullmatch(word) or word == "背影" for word in words):
        # Neither a generic body-back posture nor its absent head declaration
        # authorizes specifying triangular facial marks.
        framing = fields.get("framing", {}).get("value")
        framing = framing if isinstance(framing, dict) else {}
        declared = {decoded[1] for token in _lists(framing, "visible")
                    if (decoded := _token(token, _owners(scene))) and decoded[0] == actor}
        scope = _scopes(scene).get(actor, {})
        if scope.get("mode") == "partial":
            declared.update(scope.get("parts", []))
        face_explicit = "face" in declared or {"left_eye", "right_eye", "nose", "mouth"} <= declared
        if not face_explicit and not any(re.fullmatch(
                r"(?:回头|转头)(?:看向|直视|望向)(?:镜头|相机)|(?:回头)?露出(?:脸部|面部|正脸)|(?:脸部|面部|正脸)可见", word)
                for word in words):
            return "unresolved"
    return "visible"


def hair_receiver_conflict(scene, prefix):
    """Exact actor-owned absence versus motion of that same hair."""
    from .fact_closure import _clauses, _OWNER, _LABEL
    from .author_facts import field_text, visual_positive, HAIR_ADJUST
    fields = scene["fields"]
    def clauses(*texts):
        return [_OWNER.sub("", _LABEL.sub("", part.strip()))
                for text in texts for word in _clauses(text) for part in re.split(r"[＋+]", word)]
    identity_words = clauses(scene.get("goal"), field_text(fields, prefix+"hair"),
                             field_text(fields, prefix+"hair_style"))
    motion_words = clauses(scene.get("goal"), field_text(fields, "motion"),
                           *(field_text(fields, prefix+axis) for axis in ("hair", "hair_style", "action", "hand_gesture")))
    bald = next((word for word in identity_words if re.fullmatch(r"光头|秃头|没有头发|无头发|剃光头发", word)), None)
    motion = next((word for word in motion_words if visual_positive(word, "wind") or "hair" in drift_targets(DRIFT.fullmatch(word)) or HAIR_ADJUST.fullmatch(word)), None)
    return (bald, motion) if bald and motion else None


# Registered complete primary recipes express the same mechanism even when
# their rendered instruction deliberately omits the photography technique name.
# Generic subject lighting is not automatically facial lighting in a back view.
_REGISTERED_FACE_LIGHTS={
    "atl-05-c808a8a8d8cf":"伦勃朗光",
    "atl-05-1d520a8d7878":"蝴蝶光",
    "atl-05-e7e9ee49d08d":"剪影",
}
_REGISTERED_GENERIC_KEYS={
    "atl-05-64180b8145da":"正面柔光",
    "atl-05-6abebc6447ca":"侧光分割",
}


def is_registered_portrait_light_method(identity):
    return identity in _REGISTERED_FACE_LIGHTS or identity in _REGISTERED_GENERIC_KEYS


def registered_portrait_light_evidence(scene,actor):
    """Complete, source-qualified current recipes, with their exact parameters.

    Count distinct ordered clauses rather than deduplicating a method ID:
    repeated primary-light selections are evidence of two current positions,
    not grounds for dropping both claims. Unknown or quoted recipes do not
    establish physical geometry.
    """
    entry=scene.get("fields",{}).get("light",{})
    if entry.get("status") not in {"specified","inherited","variable"}:
        return []
    raw=entry.get("value")
    text=raw.get("description","") if isinstance(raw,dict) else raw
    tokens=str(entry.get("source") or "").split(" + ")
    registry={mid:name for mid,name in _REGISTERED_FACE_LIGHTS.items() if "method:"+mid in tokens}
    generic={mid:name for mid,name in _REGISTERED_GENERIC_KEYS.items() if "method:"+mid in tokens}
    if generic and face_receiver_state(scene,actor)=="visible":
        registry.update(generic)
    if not registry:
        return []
    from .linked_method_contract import _matches
    claimed=[]
    for mid,name in registry.items():
        count=tokens.count("method:"+mid)
        if not count:
            continue
        matches,complete=_matches(mid,text,parameters=True)
        ordered=sorted(matches,key=lambda row:(row[0],row[1]))
        if (complete and len(ordered)==count
                and all(a[1]<=b[0] for a,b in zip(ordered,ordered[1:]))):
            claimed.extend((name,text[start:end],params) for start,end,params in ordered)
    return claimed


def _registered_key_side(params):
    side=params.get("key_side")
    return {"画面左侧":"左","画面右侧":"右"}.get(side)


def required_primary_key_side(scene, method_id, *, append=False):
    """Known lateral axis from the same current portrait-light constraints.

    A replacement may change an editable earlier recipe, but an append must
    preserve it. Only the sole visible portrait owner gives the unqualified
    main-key relation its unique receiver. No guessed lights or actor bindings.
    """
    from .actor_applicability import scene_actor_ids
    from .visual_method_witness import visible_actors
    from .fact_closure import _clauses
    from .author_facts import field_text
    actors=visible_actors(scene)
    if len(actors)!=1 or len(scene_actor_ids(scene))!=1:
        return None
    actor=next(iter(actors))
    if method_id in _REGISTERED_GENERIC_KEYS and face_receiver_state(scene,actor)!="visible":
        return None
    words=_clauses(scene.get("goal"))
    sides=set()
    if append:
        words+=_clauses(field_text(scene["fields"],"light"))
        sides.update(side for mode,_,params in registered_portrait_light_evidence(scene,actor)
                     if mode in _MAIN_LIGHT and (side:=_registered_key_side(params)))
    for word in words:
        relation=local_light_relation(re.sub(r"^(?:光线|布光)[:：]\s*", "", word))
        if side:=_relation_key_axes(relation).get("lateral"):
            sides.add(side)
        for mode,_ in named_light_claims(word):
            if side:=_named_key_axes(mode).get("lateral"):
                sides.add(side)
    return "画面"+next(iter(sides))+"侧" if len(sides)==1 else None


def portrait_light_conflicts(lights,add,*,scene=None,actor=None,registered=(),add_position=None):
    evidence = {}
    direction_axes = {}
    tint_receivers={}
    registered_words={raw for _,raw,_ in registered}
    partial=partial_silhouette_with_face("；".join(lights)) and not any(re.fullmatch(_SILHOUETTE,mode) for mode,_,_ in registered)
    position_add=add_position or add

    def report_direction(first,second,message):
        callback=position_add if first in registered_words or second in registered_words else add
        callback("light",first,second,message)

    def note_direction(axis,direction,word):
        previous=direction_axes.setdefault(axis,{})
        if previous and direction not in previous:
            report_direction(next(iter(previous.values())),word,
                "同一未分配角色的主光在同一方向轴相互冲突，请选择主光方向或明确不同光源角色。")
        previous.setdefault(direction,word)
    for word in lights:
        for mode, original in named_light_claims(word):
            evidence.setdefault(mode, original)
        word = re.sub(r"^(?:光线|布光)[:：]\s*", "", word)
        relation=local_light_relation(word)
        if relation and relation["kind"]=="tinted_receiver":
            receiver=receiver_key(relation["receiver"])
            group=tint_receivers.setdefault(receiver,{})
            color=relation["color"]
            if group and color not in group:
                add("light",next(iter(group.values())),word,
                    "同一未分区受光部位的光色相互矛盾；请分别声明光源或明确各自受光区域。")
            group.setdefault(color,word)
        for axis,direction in _relation_key_axes(relation).items():
            note_direction(axis,direction,word)
    # Canonical recipes and authored key-light prose share the same direction
    # axis. Do not infer a camera-side coordinate from a fill/rim light or
    # convert unsigned face-relative angles into world-space angles.
    positions={}
    for mode,raw,params in registered:
        evidence.setdefault(mode,mode)
        if mode not in _MAIN_LIGHT:
            continue
        if side:=_registered_key_side(params):
            note_direction("lateral",side,raw)
        # A single repeated shaping recipe also owns the exact positions on
        # its own reference axes. Compare like parameters of the same mode.
        for axis in ("azimuth_deg","elevation_deg","off_axis_deg","height_deg"):
            if axis not in params:
                continue
            prior=positions.setdefault((mode,axis),{})
            value=params[axis]
            if prior and value not in prior:
                position_add("light",next(iter(prior.values())),raw,
                    "同一主光塑形配方在同一角度轴上指定了不同位置；请选择一个主光位置，明确替换而非叠加旧配方。")
            prior.setdefault(value,raw)
    # A role-bound key and legacy unbound lateral mode share the same
    # direction constraint unless a distinct fill/background role was named.
    for mode, original in evidence.items():
        for axis,direction in _named_key_axes(mode).items():
            for other,word in direction_axes.get(axis,{}).items():
                if direction!=other:
                    report_direction(word,original,
                        "已声明主光方向与未另分角色的侧光方向冲突，请说明是否为不同光源。")
    if scene is not None:
        from .author_facts import field_text
        face_tint=next((word for region,tints in tint_receivers.items() if region in ("face","cheeks")
                        for word in tints.values()),None)
        if face_tint and actor and face_receiver_state(scene,actor)!="visible":
            add("light",face_tint,"当前脸部未明确可见","已声明面部受光颜色，但当前脸部不可见或朝向不明确。")
        if face_tint and not partial and any(re.fullmatch(_SILHOUETTE,mode) for mode in evidence):
            add("light",face_tint,next(evidence[mode] for mode in evidence if re.fullmatch(_SILHOUETTE,mode)),
                "面部明确受光与完整剪影冲突；请明确受光范围。")
        relations=scoped_source_receivers(scene.get("goal"))+scoped_source_receivers(field_text(scene.get("fields",{}),"light"),joined_field=True)
        direct={}
        for relation in relations:
            if relation["mode"]!="direct":
                continue
            key=relation["source_id"]
            existing=direct.setdefault(key,{})
            receivers=frozenset(relation["receiver_group"])
            neg=relation["negative"]
            exclusive=relation["only"]
            sig=(receivers,neg,exclusive)
            if sig in existing:
                continue
            for (targets,was_neg,was_only),raw in existing.items():
                # A negative and an affirmative conflict only at their
                # shared exact region. An exclusive positive set permits
                # another positive statement about a subset of that set.
                conflict=(neg!=was_neg and bool(receivers & targets)
                          or not neg and not was_neg and bool(
                              (receivers-targets if was_only else set()) |
                              (targets-receivers if exclusive else set())))
                if conflict:
                    add("light",raw,relation["raw"],"同一明确光源的直接受光目标相互矛盾；仅照某一区域与直接照其他区域不能同时成立。独立反射补光不属于该直接光。")
            existing[sig]=relation["raw"]
        face_parts=("face","cheeks","left_cheek","right_cheek","shadow_face","eyes")
        face_claims=[r["raw"] for r in relations if not r["negative"] and r["receiver_key"] in face_parts]
        for word in lights:
            raw=re.sub(r"^(?:光线|布光)[:：]\s*","",word)
            local=local_light_relation(raw)
            if (local and local["kind"] in ("shadow_placement","transmission")
                    and receiver_key(local["receiver"]) in face_parts):
                face_claims.append(word)
        dark=next((raw for mode,raw in evidence.items() if re.fullmatch(_SILHOUETTE,mode)),None)
        if dark and not partial:
            from .fact_closure import _clauses
            # Silhouette can preserve a sharp contour or a small rim, but
            # not an explicitly readable first-focus facial surface.
            direct_face=next((r["raw"] for r in relations if not r["negative"]
                              and r["mode"]=="direct" and r["receiver_key"] in face_parts),None)
            focus=next((raw for raw in _clauses(scene.get("goal"))+
                        _clauses(field_text(scene.get("fields",{}),"focus")) if FACE_SHARP_CLAIM.fullmatch(raw)),None)
            direct_face = direct_face or next((word for word in _clauses(scene.get("goal"))
                if re.fullmatch(r"(?:均匀|完全|充分)照亮(?:整张)?(?:脸|脸部|面部)",word)),None)
            if direct_face or focus:
                add("light",direct_face or focus,dark,"完整剪影会压暗主体正面细节，与明确的面部受光或面部清晰首焦冲突；请选择保留面部细节或改为轮廓阅读。")
        if actor and face_claims and face_receiver_state(scene,actor)!="visible":
            add("light",face_claims[0],"当前脸部未明确可见","指定了可观察的脸部受光，但当前脸部范围未明确可见；请明确头部朝向或选择可见受光区域。")
    main = [original for mode, original in evidence.items() if mode in _MAIN_LIGHT]
    if conflict := _named_key_conflict(evidence,partial=partial):
        add("light", *conflict)
    for key, original in _face_key_exclusions(lights):
        # A named facial shaping mode needs some direct face illumination.
        # When the same sentence names that mode but excludes its receiver,
        # the complete clause itself supplies both witnesses.
        if main or key in _MAIN_LIGHT:
            add("light", evidence.get(key, main[0] if main else original), original,
                "已声明的面部主光塑形与主光排除面部或仅照其他区域冲突，请明确面部实际受光，或分别声明不同光源和受照目标。")
    if main and scene is not None:
        face_state = face_receiver_state(scene, actor)
        if face_state == "hidden":
            add("light", main[0], "面部不可见", "当前面部不可见，不能指定可观察的面部主光塑形；请选择轮廓受光或调整可见范围。")
        elif face_state == "unresolved":
            add("light", main[0], "背对镜头", "人物背对镜头，当前未确认可见面部，请明确头部转向/脸部可见范围，或改用可见轮廓受光。")

def portrait_conflicts(lights, weather, motions, add, *, movement, framing, scene=None, actor=None):
    portrait_light_conflicts(lights,add,scene=scene,actor=actor)
    drifts = {m[0]: m for w in motions if (m := DRIFT.fullmatch(w))}
    skirt = next((raw for raw, claim in drifts.items() if "裙摆" in claim["targets"]), None)
    if skirt:
        from .shot_semantics import frame_axes
        axes = frame_axes(framing)
        if axes and axes.body in ("half", "head", "head_shoulders"):
            add("framing", skirt, str(framing), "当前裁切无法同时展示头发与裙摆，请改用全身取景或只保留发丝动势。" if "hair" in drift_targets(drifts[skirt]) else "当前裁切无法展示裙摆动势，请保留相应可见范围。")
    if any(re.search(r"旋转|转身|转圈|奔跑|跑动|风扇|鼓风|阵风|湍流|乱流", w) for w in movement):
        return
    winds = {m[0]: m[2] for w in weather if (m := WIND.fullmatch(w)) and m[1] != m[2]}
    if len(set(winds.values())) > 1:
        a=next(iter(winds));b=next(x for x in winds if winds[x]!=winds[a])
        add("weather",a,b,"同一时刻指定了相反的方向，请选定风向与飘动方向。")
    groups={}
    for raw,claim in drifts.items():
        direction=claim["direction"]
        for target in drift_targets(claim):
            axis="lateral" if direction in "左右" else "depth"
            group=groups.setdefault((target,axis),{})
            if group and direction not in group:
                add("motion",next(iter(group.values())),raw,"同一时刻同一部位指定了相反的飘动方向，请明确当前动作。")
            group.setdefault(direction,raw)
    # Relative walking and front/back material inertia cannot be inferred
    # from a lateral ambient wind declaration. Compare like axes only.
    from .author_facts import WALK_ACTIVITY, manner_core
    moving=any(re.fullmatch(WALK_ACTIVITY,manner_core(w)) for w in movement)
    if winds and not moving:
        wind=next(iter(winds))
        for drift, claim in drifts.items():
            direction=claim["direction"]
            if direction in "左右" and winds[wind]!=direction:
                add("motion",wind,drift,"风向与头发、裙摆的飘动方向相反，请统一方向或说明额外的运动原因。")


# Light names alone do not tell the generator where a shadow should end.
# Keep observations separate from the prompt (pp. 35–37, 121–123).
FACE_LIGHT = {
    "伦勃朗光": ("rembrandt", "主光从侧上方照入，鼻影与面颊暗部相接，暗侧眼下留一小块三角亮面。",
              "暗侧眼下的亮面是否收在颧部，没有延伸到嘴角？"),
    "蝴蝶光": ("butterfly", "主光在脸部正前上方，鼻下短影居中，影尖止于上唇之前。",
             "鼻影是否居中、短小，和上唇分开？"),
    "正面柔光": ("front-soft", "两颊受光接近，鼻翼与下颌保留柔软的明暗过渡。",
              "亮面是否柔和，鼻翼与下颌是否仍有立体感？"),
    "侧光分割": ("split", "主光从脸的一侧横向照入，明暗交界沿鼻梁分开两颊，暗侧保留眼眶轮廓。",
              "两侧面颊明度是否明显不同，暗侧轮廓是否可读？"),
    "负补光": ("negative-fill", "减少暗侧环境反光，让面颊暗部加深，下颌轮廓仍与背景分开。",
             "暗侧是否有层次，下颌是否与背景粘连？"),
}


def _single_light_cue(value):
    if not isinstance(value, str):
        return None
    if value == "正面柔光；阴影柔和":
        value = "正面柔光"
    if value in ("逆光轮廓", "左侧逆光", "右侧逆光"):
        return ("rim", "亮边沿受光侧的发梢和肩头断续出现，背光侧自然收暗，避免整圈描边。",
                "亮边是否随发丝和肩部转折自然中断？")
    if value in ("左侧光", "右侧光"):
        return ("side", "迎光侧颧部较亮，鼻影落向背光侧，远离光源的面颊逐渐转暗。",
                "鼻影方向与指定光源是否一致？")
    if value in ("侧光", "硬侧光", "斜侧光"):
        return ("side", "迎光侧面部较亮，鼻影向背光侧延伸；" +
                ("阴影边界清晰，暗侧仍保有轮廓。" if value == "硬侧光" else "远离光源的一侧自然转暗。"),
                "鼻影方向及面颊明暗是否与同一光向一致？")
    return FACE_LIGHT.get(value.replace("伦勃朗式光", "伦勃朗光"))


def has_explicit_light_receiver(scene):
    """An author-specified local light region vetoes generic receiver proposals."""
    from .author_facts import field_text, scoped_clauses
    light = r"光斑|光带|光线|侧光|硬光|主光|光影|投影|斑驳光"
    receiver = r"地面|地板|墙面|背景|窗帘|道具|人物|主体|面部|脸部|脸|肩部|衣料|衣服|头发|眼睛"
    limit = r"只|仅|不要|禁止|避免|不许|不可|不能|不得|不照|不落|不在|没有|不出现|避开|排除"
    placement = r"(?:落在|落到|照在|照到|投在|投到|投向|集中在|分布在|打在|铺在|映在|覆盖|照亮)"
    localized = re.compile(r"(?:"+light+r").{0,12}"+placement+r".{0,6}(?:"+receiver+r")|(?:"+receiver+r").{0,6}(?:上|处|附近)?(?:有|出现|形成|保留)(?:.{0,6})(?:"+light+r")")
    for source in (scene.get("goal"), field_text(scene["fields"], "light"), field_text(scene["fields"], "negative")):
        for _, clause, _ in scoped_clauses(source):
            if relation := local_light_relation(clause.strip()):
                if "receiver" in relation:
                    return True
            # A single locally bounded author relation, whether affirmed,
            # negated or uncertain. Original text remains authoritative.
            if localized.search(clause) or (re.search(light, clause) and re.search(receiver, clause) and re.search(limit, clause)):
                return True
    return False


def light_cue(value, *, receiver="face", clothed=False, include_body=False):
    """Resolve one named illumination on the actually visible receiver."""
    surface = "衣料" if clothed else "身体轮廓"
    if receiver == "body" and value == "斑驳光":
        return ("body-patches", f"疏密有别的光斑落在肩部和{surface}上，亮斑随身体曲面转折；邻近环境的光斑与人物受光方向一致，避免满画面均匀碎亮。",
                f"核对人物上是否实际出现间断光斑，{surface}明暗与邻近环境是否协调。")
    tokens = named_light_tokens(value)
    if not tokens:
        return _single_light_cue(value) if receiver == "face" else None
    main = [token for token in tokens if token in _MAIN_LIGHT]
    if _named_key_conflict({token: token for token in tokens}):
        return None
    # Only purely named fields get a named visual recipe. Avoid interpreting
    # a named fragment in a prose setup with different target ownership.
    from .fact_closure import _clauses
    for word in _clauses(value):
        if not named_light_tokens(word):
            return None
    # A specific lateral direction and a hard quality refine the same
    # side-light mechanism, independent of how much of the actor is visible.
    # Do not borrow frontal patterns, rim effects, or unknown local targets.
    if receiver in ("body", "profile"):
        if not set(tokens) <= set(_SIDE_MODES):
            return None
        hard = "硬侧光" in tokens
        body = f"受光侧肩线与躯干亮面沿同一光向展开，{surface}转折由亮到暗"
        edge = "阴影边界清晰，背光轮廓仍可辨。" if hard else "背光侧保留自然明暗层次，与邻接背景分开。"
        if receiver == "body":
            return ("body-side", body + "；" + edge,
                    f"核对肩线与{surface}的明暗是否沿同一方向，背光轮廓是否仍可辨。")
        profile = "可见侧脸的亮面随面部起伏转折，背光面保留轮廓"
        if include_body:
            profile += "；" + body
        return ("profile-side", profile + "；" + edge,
                "核对可见侧脸的明暗边界及背光轮廓是否协调" +
                (f"，肩线与{surface}是否保持同一光向。" if include_body else "。"))
    specific_side = next((token for token in tokens if token in _SIDE_QUALIFIERS), None)
    side = specific_side[0] if specific_side else None
    refined = bool(main and main[0] in _LATERAL_MAIN and side)
    generic_side = next((token for token in tokens if token in _SIDE_MODES), None)
    side_key = None if main else specific_side or ("硬侧光" if "硬侧光" in tokens else generic_side)
    leaders = main or ([side_key] if side_key else [])
    ordered = leaders + [token for token in tokens if token not in leaders and token not in _SIDE_MODES]
    cues = []
    for token in ordered:
        if not (cue := _single_light_cue(token)):
            continue
        name, instruction, observation = cue
        if refined and token == main[0]:
            instruction = instruction.replace("主光从侧上方", f"主光从画面{side}侧上方").replace(
                "主光从脸的一侧", f"主光从画面{side}侧")
            observation += "鼻影是否沿所声明的光向落在背光侧？"
        if token in _SIDE_QUALIFIERS and "硬侧光" in tokens:
            instruction = instruction.replace("远离光源的面颊逐渐转暗。", "阴影边界清晰，暗侧仍保有轮廓。")
        if token == "正面柔光" and "负补光" in tokens:
            # Front source geometry does not guarantee equal final face
            # brightness once the author subtracts reflected fill.
            instruction = instruction.replace("两颊受光接近，", "主光从正前方柔和照入，")
        cues.append((name, instruction, observation))
    if not cues:
        return None
    # A rim affects distinct receivers and needs its own visibility witness.
    # Preserve its standalone behavior, never bundle its unverified marks.
    cues = [cue for cue in cues if cue[0] != "rim"] or cues
    name = cues[0][0]
    return (name, "".join(cue[1] for cue in cues), "".join(cue[2] for cue in cues))
