"""Small typed adapters for already-admitted physical fields.

The caller proves owner, polarity, receipt and field equality. These
helpers can only decompose an exact local witness and the actual
candidate value. They do not recover authorship from a guessed field.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from .core.literal_text import _unquoted_characters
from .author_facts import _HELD_OBJECT_KEYS, _CARRIERS, manner_core, hand_knee_atom


def pieces(text):
    if not isinstance(text,str):
        return
    start=0
    for idx,ch in _unquoted_characters(text):
        if ch in "，,；;。":
            token=text[start:idx].strip()
            if token:
                lo=start+len(text[start:idx])-len(text[start:idx].lstrip())
                yield token,lo,lo+len(token)
            start=idx+1
    token=text[start:].strip()
    if token:
        lo=start+len(text[start:])-len(text[start:].lstrip())
        yield token,lo,lo+len(token)


def location_atom(text):
    from .intent_planner import _location_body,_NEGATION_REMAINDER,_NON_NEGATIVE_TERMS,_LITERAL_CONTEXT
    from .author_facts import _LOCATION_NONPLACE, non_location_domain
    if (not isinstance(text,str) or non_location_domain(text) or _LOCATION_NONPLACE.search(text) or _LITERAL_CONTEXT.search(text)
            or _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub("",text))
            or re.search(r"她|他|人物|主体|或者|也许|可能|想象|假设|如果",text)):
        return None
    prefix=re.match(r"在|位于|于",text)
    start=prefix.end() if prefix else 0
    body=_location_body(text,start)
    if body and body.end()==len(text):
        return body.group(),body.start(),body.end()
    return None


# Explicit garment position is distinct from an arbitrary list of nouns.
# The complete positional phrase and garment type must agree.
_LAYER_PREFIX = re.compile(r"(?P<outer>外面(?:套着|套|穿着|穿)|外层(?:套着|套|穿着|穿)?)|(?P<lower>下身(?:穿着|穿)?)|(?P<foot>脚(?:穿着|穿|蹬着|蹬|踩着|踩))")
_LAYER_HEADS = {
    "outer": r"(?:夹克|外套|大衣|风衣|开衫|马甲|西装|羽绒服)",
    "lower": r"(?:长裙|短裙|半身裙|裙子|裙|长裤|短裤|裤子|裤)",
    "foot": r"(?:靴子|短靴|长靴|靴|运动鞋|皮鞋|鞋子|鞋)",
}
def garment_layer(text):
    """Return a proved slot and the original noun interval, never a guess."""
    from .intent_planner import _LITERAL_CONTEXT, _NEGATION_REMAINDER, _NON_NEGATIVE_TERMS
    if not isinstance(text,str) or _LITERAL_CONTEXT.search(text) or _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub("",text)):
        return None
    if prefix:=_LAYER_PREFIX.match(text):
        noun=text[prefix.end():]
        if (re.fullmatch(r"[㐀-鿿A-Za-z0-9· -]{1,30}",noun)
                and not re.search(r"看向|看着|望向|注视|站在|坐在|走向|走过|拿着|手持|或者|还是",noun)
                and re.search(_LAYER_HEADS[prefix.lastgroup]+r"\Z",noun)):
            return prefix.lastgroup,prefix.end(),len(text)
    return None


def main_garment(text):
    """An explicitly named subject garment, not a noun on a depicted object."""
    if isinstance(text,str) and (match:=re.fullmatch(r"(?P<garment>.+?)(?:是|为)主体服装",text)):
        if typed:=named_garment(match["garment"]):
            if typed.kind and typed.color:
                return match
    return None


def garment_atoms(text):
    from .intent_planner import _WEAR,_GARMENT_END,_LITERAL_CONTEXT,_NEGATION_REMAINDER,_NON_NEGATIVE_TERMS
    if not isinstance(text,str) or _LITERAL_CONTEXT.search(text) or _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub("",text)):
        return []
    if match:=main_garment(text):
        return [(match["garment"],*match.span("garment"))]
    prefix=re.match(_WEAR,text)
    layer=garment_layer(text)
    start=layer[1] if layer else prefix.end() if prefix else 0
    rows=[]
    # Each coordinated member must independently end in clothing, else
    # this is a potentially different clause, not a garment list.
    for part in re.split(r"(和|与|及|、|搭配)",text[start:]):
        if part in ("和","与","及","、","搭配"):
            start+=len(part)
            continue
        token=part.strip()
        if (not re.fullmatch(r"[㐀-鿿A-Za-z0-9· -]{1,30}",token)
                or not _GARMENT_END.search(token)):
            return []
        lo=start+len(part)-len(part.lstrip())
        rows.append((token,lo,lo+len(token)))
        start+=len(part)
    return rows


@dataclass(frozen=True)
class NamedGarment:
    kind: str | None
    kind_span: tuple[int,int] | None
    color: str | None
    color_span: tuple[int,int] | None


_GARMENT_KINDS = {
    "连衣裙":"dress", "长裙":"skirt", "短裙":"skirt", "半身裙":"skirt", "裙":"skirt",
    "大衣":"coat", "风衣":"coat", "外套":"jacket", "夹克":"jacket",
    "衬衫":"shirt", "衬衣":"shirt", "T恤":"shirt", "上衣":"top", "毛衣":"sweater",
    "卫衣":"sweatshirt", "西装":"suit", "长裤":"trousers", "短裤":"shorts",
}
_GARMENT_NOUN = re.compile(r"(?:" + "|".join(sorted(_GARMENT_KINDS,key=len,reverse=True)) + r")\Z")


def named_garment(text: str) -> NamedGarment | None:
    """Exact color plus garment head; never infer an unknown modifier."""
    from .wardrobe_precision_vocabulary import canonical_wardrobe_color
    if not isinstance(text,str):
        return None
    noun=_GARMENT_NOUN.search(text)
    if noun is None:
        # A generic colored 衣/衣服/服装 has a definite color but does not
        # establish a shirt, coat, dress or any other garment silhouette.
        generic=re.fullmatch(r"(?P<color>.+?)(?:衣服|服装|衣物|衣)",text)
        if generic and (color:=canonical_wardrobe_color(generic["color"])):
            return NamedGarment(None,None,color,generic.span("color"))
        return None
    prefix = text[:noun.start()]
    # Length describes the garment, not part of its color. Only a
    # complete known length modifier immediately before the garment head.
    color_prefix = re.sub(r"(?:长款|短款|中长款)$", "", prefix)
    color = canonical_wardrobe_color(color_prefix) if color_prefix else None
    if color_prefix and color is None:
        return None
    return NamedGarment(_GARMENT_KINDS[noun.group()],noun.span(),color,
                        (0,len(color_prefix)) if color else None)


def wardrobe_color_claim(text):
    """A complete actor wardrobe-color statement, independent of garment type."""
    from .wardrobe_precision_vocabulary import canonical_wardrobe_color
    if not isinstance(text,str):
        return None
    match=re.fullmatch(r"(?:服装|衣服|衣物)(?:颜色|主色)(?:确定)?(?:是|为)(?P<color>[^，,；;。]+)",text)
    if match and (color:=canonical_wardrobe_color(match["color"])):
        return color, *match.span("color")
    return None


def wardrobe_value_atoms(text):
    """Exact independently owned garment/color values and source subspans.

    A bare color is supported only when the caller has already established
    wardrobe-field ownership (e.g. a color-only author edit).
    """
    from .wardrobe_precision_vocabulary import canonical_wardrobe_color
    if claim:=wardrobe_color_claim(text):
        return [("wardrobe.color",*claim)]
    tokens=garment_atoms(text)
    if not tokens:
        color=canonical_wardrobe_color(text)
        return [("wardrobe.color",color,0,len(text))] if color else []
    result=[]
    for token,lo,_ in tokens:
        if typed:=named_garment(token):
            for axis,value,bounds in (("wardrobe.garment",typed.kind,typed.kind_span),
                                      ("wardrobe.color",typed.color,typed.color_span)):
                if value and bounds:
                    result.append((axis,value,lo+bounds[0],lo+bounds[1]))
    return result


def wardrobe_color_exclusion(text: str) -> str | None:
    from .wardrobe_precision_vocabulary import canonical_wardrobe_color
    match = re.fullmatch(r"(?:衣服|服装|衣物)(?:不要|不使用|不得出现|禁止)(?P<color>[^，,；;。]+)",text)
    return canonical_wardrobe_color(match["color"]) if match else None


_ENV_OBJECT_KINDS = {"树":"tree","树木":"tree","花":"flower","石墙":"stone_wall",
                     "墙面":"wall","建筑":"building","路灯":"streetlight","栏杆":"railing"}
_ENV_OBJECT_NOUN = re.compile(r"(?:" + "|".join(sorted(_ENV_OBJECT_KINDS,key=len,reverse=True)) + r")\Z")


def background_population(text):
    """Explicit anonymous background people are not a new cast or count."""
    from .gaze_semantics import ANONYMOUS_POPULATION
    return isinstance(text,str) and bool(re.fullmatch(
        r"(?:远处|远景|背景)(?:中|里)?(?:有|可见|经过)(?:少量|零散的|几位|几名|一些)?"+ANONYMOUS_POPULATION,text))


def background_anchor(text: str) -> str | None:
    """Recognize an explicit retained background noun, not a supplied prop."""
    from .wardrobe_precision_vocabulary import canonical_wardrobe_color
    match = re.fullmatch(r"背景(?:保留|有|为|是)(?:一(?:棵|排|片|朵|面|座|盏))?(?P<object>[^，,；;。]+)",text)
    if not match:
        return None
    token = match["object"]
    noun = _ENV_OBJECT_NOUN.search(token)
    if not noun:
        return None
    prefix = token[:noun.start()]
    color = canonical_wardrobe_color(prefix) if prefix else None
    if prefix and color is None:
        return None
    kind = _ENV_OBJECT_KINDS[noun.group()]
    return f"{color}_{kind}" if color else kind


# Reuse physical held-object aliases and named visual carrier nouns.
# Extra morphological endings establish a local noun, not its location,
# material, color, attachment geometry, or existence in production.
_OBJECT_END=re.compile(r"(?:杯(?:子)?|瓶|壶|罐|书|本|册|伞|包|袋|箱|盒|杆|框|茎|枝|叶|票|绳|球|钥匙|剪刀|扶手|书底|花束|手机|相机|笔|尺|环|坠|衣角|衣襟|领口|袖口|膝|膝盖|栏杆|墙|柄|植物)$")
_NON_OBJECT=re.compile(r"看向|望向|注视|看着|回头|微笑|站在|坐在|拿着|握住|已经|然后|随后|之前|之后|或者|还是|而且|并且|和|与|及|不|没|未|画作|图案|照片|海报|文字|倒影")
_OBJECT_CANON={"book":"书","phone":"手机","coffee":"咖啡","key":"钥匙","pendant":"吊坠",
               "ring":"戒指","water_cup":"水杯","bouquet":"花束","flower":"花","umbrella":"雨伞"}
_HANDS={"左手":"left","右手":"right","双手":"both"}


def physical_object(text):
    if not isinstance(text,str) or _NON_OBJECT.search(text):
        return None
    if text in _HELD_OBJECT_KEYS:
        # The old planner shares a coffee key for beverage/cup; do not
        # erase the author's physical vessel in a semantic object atom.
        return text if text=="咖啡杯" else _OBJECT_CANON[_HELD_OBJECT_KEYS[text]]
    # Quantifiers belong to the surface noun, never to hand count.
    # A quantified flower is a concrete object; bare "看花" may
    # instead describe an activity or a broad scene. Do not expand
    # unsupported gaze/subject inference just to recognize hand contact.
    if re.fullmatch(r"一(?:束|朵|支)(?:鲜)?(?:花|花朵)",text):
        return "花"
    token=re.sub(r"^一(?:本|个|只|把|部|束|朵|杯|支|张|件)", "",text)
    if (re.fullmatch(r"[㐀-鿿A-Za-z0-9·]{1,18}",token)
            and (_OBJECT_END.search(token) or any(re.fullmatch(pattern,token) for pattern in _CARRIERS.values()))):
        return token
    return None


# The bare "翻起的一角" lacks a named object. Bind it only to an
# already established current book-turn action, not arbitrary paper/props.
_PAGE_CORNER = re.compile(r"(?P<hand>左手|右手)(?P<only>只|仅)?(?P<verb>捏住|捏着|捏|夹住|夹着|夹)(?P<target>翻起的(?:书页)?一角|书页一角)")
def page_corner_claim(text):
    return _PAGE_CORNER.fullmatch(text) if isinstance(text,str) else None

def page_corner_value(text):
    if match:=page_corner_claim(text):
        return text if "书页" in match["target"] else text.replace("翻起的一角","翻起的书页一角")
    return None

def current_book_turn(value):
    from .author_facts import BOOK_PAGE_TURN
    return any(BOOK_PAGE_TURN.fullmatch(part) for part,_,_ in pieces(value)) if isinstance(value,str) else False

def book_turn_before(sources,current,owners):
    from .author_facts import BOOK_PAGE_TURN, chair_book_activity
    from .intent_planner import _unique_actor_scope
    for part in sources:
        if part.offsets[0]>=current.offsets[0]:
            break
        if (BOOK_PAGE_TURN.fullmatch(part.text) or chair_book_activity(part.text)) and _unique_actor_scope(sources,part,owners):
            return True
    return False

def hand_atom(text):
    from .intent_planner import _HAND_START,_hand_parts
    if not isinstance(text,str):
        return None
    if contact := hand_knee_atom(text):
        return contact
    if (corner:=page_corner_claim(text)) and "书页" in corner["target"]:
        return {"hand":_HANDS[corner["hand"]],"object":"page_corner","contact":"pinch"}
    # This parser already admits bounded hand/verb/opaque object phrases.
    # Decompose only a single proven hand predicate with an unambiguous noun.
    if _hand_parts(text) != [text] or not (match:=_HAND_START.match(text)):
        return None
    hand=_HANDS.get(text[:2])
    target=physical_object(text[match.end():].strip())
    if not hand or not target:
        return None
    verb=re.sub(r"^(?:轻轻|稳稳|自然|缓缓|用力|微微)","",match.group()[2:])
    verb=re.sub(r"^(?:用|以)(?:整个)?(?:掌面|掌心)","",verb)
    fact={"hand":hand,"object":target}
    # Explicit physical contact classes; bare holding/possession predicates
    # are kept at the minimal hand/object relation rather than inventing force.
    if verb.startswith(("扶","撑","托住","托着")) or (verb=="托" and target=="书底"):
        fact["contact"]="support"
    elif verb.startswith(("捏","夹")):
        fact["contact"]="pinch"
    elif verb in ("抚摸","轻触","触碰","碰触","碰"):
        fact["contact"]="touch"
    elif verb.startswith(("握住","握着","抓住","抓着")):
        fact["contact"]="hold"
    elif verb in ("握","拿","拿着","持","持着","托","端","端着","捧","捧着","提","提着","拎","拎着"):
        pass
    else:
        # Lift/release/other phase semantics are outside v1.
        return None
    return fact


def hand_endpoint_atoms(text):
    """Refine an existing exact hand atom into sided physical endpoints.

    An endpoint is a local physical relation, not a whole-object/layout
    assertion. Preserve the exact named operand and known role.
    """
    from .intent_planner import _HAND_START
    atom=hand_atom(text)
    match=_HAND_START.match(text) if isinstance(text,str) else None
    if not atom or not match:
        return []
    target=atom["object"]
    bounds=(match.end(),len(text))
    surface={"墙":"wall","墙面":"wall","栏杆":"railing","扶手":"handrail",
             "地面":"ground","地板":"floor","桌面":"tabletop"}
    if target in surface:
        canonical,role=surface[target],"surface"
    elif target in ("伞柄","雨伞柄"):
        canonical,role="umbrella_handle","object"
    elif target in ("自己的左膝","自己的右膝","左膝","右膝","膝盖"):
        canonical,role=target,"body_part"
    else:
        canonical,role=_HELD_OBJECT_KEYS.get(target,target),"object"
    axis={"support":"contact.support","hold":"hold","pinch":"contact.pinch","touch":"contact.touch"}.get(atom.get("contact"),"hold")
    sides=("left","right") if atom["hand"]=="both" else (atom["hand"],)
    return [(side,axis,canonical,role,bounds) for side in sides]


def pose_atom(text):
    from .intent_planner import _actor_location
    from .author_facts import STATIC_SEATED, CHAIR_BACK_LEAN
    if not isinstance(text,str):
        return None
    core=manner_core(text)
    from .body_vocabulary import static_pose_literal
    if literal:=static_pose_literal(core):
        return literal.semantic_state
    if STATIC_SEATED.fullmatch(core):
        return "seated"
    if CHAIR_BACK_LEAN.fullmatch(core):
        return "leaning"
    relation=_actor_location(core,0)
    if relation and relation.axis=="pose" and relation.predicate==(0,len(core)):
        return {"站在":"standing","坐在":"seated","蹲在":"crouching","躺在":"lying","靠在":"leaning","倚靠在":"leaning","斜靠在":"leaning"}.get(relation.role)
    return None


def hand_gesture_atom(text):
    from .author_facts import HAIR_ADJUST
    if isinstance(text, str) and (match := HAIR_ADJUST.fullmatch(text)):
        side = _HANDS.get(match["side"])
        if side:
            return {"hand": side, "object": match["target"], "contact": "adjust"}
    return hand_atom(text)


def owned_hand_gesture_atom(text):
    """A physical hand operand inside an already owner-bound field.

    Source callers must additionally prove the pronoun owner. Do not
    admit arbitrary pronouns merely because a hand noun is recognizable.
    """
    from .gaze_semantics import BOUND_ACTOR_PRONOUN
    prefix=BOUND_ACTOR_PRONOUN.match(text) if isinstance(text,str) else None
    return hand_gesture_atom(text[prefix.end():] if prefix else text)


def field_atoms(axis,text,value):
    """Decompose a witness only where individual candidate atoms agree."""
    if axis=="scene":
        actual={a[0] for part,_,_ in pieces(value) if (a:=location_atom(part))}
        return [(a[0],lo+a[1],lo+a[2]) for part,lo,_ in pieces(text)
                if (a:=location_atom(part)) and a[0] in actual]
    if axis=="clothing":
        actual={a[0] for part,_,_ in pieces(value) for a in garment_atoms(part)}
        return [(a[0],lo+a[1],lo+a[2]) for part,lo,_ in pieces(text)
                for a in garment_atoms(part) if a[0] in actual]
    if axis=="hand_gesture":
        actual=[a for part,_,_ in pieces(value) if (a:=owned_hand_gesture_atom(part))]
        # Identical text is additionally required: different authored hand
        # verbs must not be treated as synonymous just by reducing canonical.
        if text in {p for p,_,_ in pieces(value)} and (a:=owned_hand_gesture_atom(text)) and a in actual:
            return [(a,0,len(text))]
    return []


def conditional_actor_atoms(text):
    """Known consequent predicates reuse existing exact domain readers.

    Returns only supported atoms; the condition's complete source remains
    pending even if one branch cannot yet be decomposed.
    """
    from .intent_planner import _EMPTY_HANDS_CONTROL
    if text=="空手" or _EMPTY_HANDS_CONTROL.fullmatch(text):
        return [("hands.state","empty",0,len(text))]
    from .held_geometry import _UMBRELLA
    if _UMBRELLA.fullmatch(text):
        return [("hand.hold","umbrella",0,len(text))]
    if hand := hand_atom(text):
        return [("hand_gesture",hand,0,len(text))]
    if pose := pose_atom(text):
        return [("pose",pose,0,len(text))]
    wear=re.fullmatch(r"(?:身穿|穿着|穿)(?P<garment>.+)",text)
    if wear and (garment:=named_garment(wear["garment"])):
        offset=wear.start("garment")
        return [(axis,value,offset+bounds[0],offset+bounds[1])
                for axis,value,bounds in (("wardrobe.garment",garment.kind,garment.kind_span),
                                          ("wardrobe.color",garment.color,garment.color_span))
                if value and bounds]
    return []
