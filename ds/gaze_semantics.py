"""Shared, finite ocular-direction and target grammar.

A target is evidence only when the complete explicit predicate is supported.
An ordinary left/right direction never implies an off-screen destination,
camera orientation, body rotation, or a new person or object.
"""
from __future__ import annotations

import re

# All complete, affirmative closed-eyelid forms share one canonical state.
# Used by the parser, vocabulary and exact physical admission.
CLOSED_EYELID_TERMS = (
    "闭眼", "闭目", "合眼", "双目紧闭", "双眼紧闭", "双眼闭合",
    "眼睛紧闭", "眼睛闭合", "眼睑闭合", "双目闭合", "闭上双眼",
    "闭上眼睛", "闭上眼", "合上双眼", "合上眼睛", "双眼合上",
    "双眼闭着", "眼睛闭着", "轻闭眼睑", "闭着眼", "闭着双眼", "闭着眼睛",
)
CLOSED_EYELIDS = re.compile("(?:" + "|".join(
    sorted(CLOSED_EYELID_TERMS, key=len, reverse=True)) + ")")


# Colloquial “闭眼看向镜头” describes the head's orientation, not a
# visually fixated target. Explicit “注视” is still an ocular assertion.
CLOSED_FACING_CAMERA = re.compile(r"(?P<closed>"+CLOSED_EYELIDS.pattern+r")(?P<facing>(?:看向|面向|朝向|面对)(?:镜头|相机))")


# Explicit author retraction is not a current physical eye state. Do not
# resolve a still-unstructured replacement by keeping its rejected predecessor.
_EYELID_RETRACTION = re.compile(
    r"(?:^|[，,；;。])\s*(?P<old>"+CLOSED_EYELIDS.pattern+r")\s*[，,；;]\s*"
    r"(?:不|不对|不是)\s*[，,]\s*(?:还是|改为|改成)"
    r"(?:睁眼|睁开眼睛|睁开双眼|双眼睁开|自然睁眼)\s*(?=$|[，,；;。！？!?])")


def retracted_closed_eyelid_spans(text):
    if not isinstance(text,str) or not re.search(r"还是|改成|改为",text):
        return ()
    from .core.literal_text import _unquoted_characters
    eligible={index for index,_ in _unquoted_characters(text)}
    return tuple(m.span("old") for m in _EYELID_RETRACTION.finditer(text)
                 if all(index in eligible for index in range(*m.span())))

# The same finite target vocabulary serves parsing, exact projection and
# goal/field conflict checks. A landing predicate needs an explicit gaze
# noun: "落在窗外" alone could describe light, fabric or an object.
WATER_SURFACE_TARGETS = ("海面","湖面","河面","江面","水面")
_CONCRETE_SURFACES = (*WATER_SURFACE_TARGETS,"窗外","海水","天空")
# The lens is an intermediate reference, not the endpoint. Retain the
# full relation as the witness and canonicalize only its explicit surface.
_PAST_LENS_GAZE = re.compile(r"(?:视线|目光|眼神)越过(?:镜头|相机)(?:看向|望向|注视)(?:远处(?:的)?)?"
                            r"(?P<target>"+"|".join(_CONCRETE_SURFACES)+r")")
ANONYMOUS_POPULATION = r"(?:行人|路人|游客|人群)"
_GROUP_TARGET = r"(?:左前方|右前方|前方|远处|左侧|右侧)的" + ANONYMOUS_POPULATION
_DIRECTIONAL_GAZE_NEG = r"(?:不要|禁止|绝不|不|勿|别)"
_GROUP_GAZE_VERB = r"(?:望向|看向|注视|看着|望|看)"
_GROUP_GAZE_CLAUSE = r"(?:只|仅)?" + _GROUP_GAZE_VERB + _GROUP_TARGET
_GROUP_GAZE = re.compile(r"(?:(?P<negative>"+_DIRECTIONAL_GAZE_NEG+r")|只|仅)?"
                         + _GROUP_GAZE_VERB + r"(?P<target>" + _GROUP_TARGET + r")")


def anonymous_gaze_fact(text):
    """Complete ocular relation to an anonymous population, with polarity."""
    match = _GROUP_GAZE.fullmatch(text) if isinstance(text,str) else None
    return (match["target"],not match["negative"]) if match else None


def anonymous_gaze_target(text):
    """This mention is an operand, not another cast identity."""
    fact = anonymous_gaze_fact(text)
    return fact[0] if fact else None


def concrete_gaze_target(target):
    return isinstance(target,str) and (target in _CONCRETE_SURFACES or bool(re.fullmatch(_GROUP_TARGET,target))
                                       or object_gaze_target(target) is not None)


def known_gaze_target(target):
    return isinstance(target,str) and (target in {canonical_gaze_target(t) for t in GAZE_LOCATION_TARGETS}
                                      or target in _OFFSCREEN_TARGETS.values() or bool(re.fullmatch(_GROUP_TARGET,target))
                                      or object_gaze_target(target) is not None)


GAZE_LOCATION_TARGETS = ("左上方","右上方","左下方","右下方","镜头","相机","窗外","远方","远处",
                         "前方","左侧","右侧","左边","右边","左方","右方","上方","下方",
                         *WATER_SURFACE_TARGETS,"海水","天空")
_GAZE_LOCATION_TARGET = "|".join(GAZE_LOCATION_TARGETS)
# An explicit ocular direction is distinct from camera/body rotation and
# from a concrete off-screen target. The same grammar is used by admission,
# source replay and geometric ranking. Never infer an off-screen location.
_DIRECTIONAL_GAZE_NOUNS = ("视线", "目光", "眼睛", "眼神")
_DIRECTIONAL_GAZE_VERBS = ("向", "朝", "朝向")
_DIRECTIONAL_GAZE_SIDES = {"左": "左侧", "右": "右侧", "左侧": "左侧", "右侧": "右侧",
                           "左方": "左侧", "右方": "右侧", "左边": "左侧", "右边": "右侧"}
_DIRECTIONAL_GAZE_NOUN = r"(?:" + "|".join(_DIRECTIONAL_GAZE_NOUNS) + r")"
_DIRECTIONAL_GAZE_PREDICATE = (r"(?:" + "|".join(_DIRECTIONAL_GAZE_VERBS) + r")"
                               r"(?P<side>" + "|".join(_DIRECTIONAL_GAZE_SIDES) + r")(?:看)?")
_DIRECTIONAL_GAZE = re.compile(_DIRECTIONAL_GAZE_NOUN + _DIRECTIONAL_GAZE_PREDICATE)
_DIRECTIONAL_GAZE_POLARITY = re.compile(
    r"(?P<pre>" + _DIRECTIONAL_GAZE_NEG + r")?" + _DIRECTIONAL_GAZE_NOUN
    + r"(?P<inner>" + _DIRECTIONAL_GAZE_NEG + r")?" + _DIRECTIONAL_GAZE_PREDICATE
)
GAZE_LANDING_CLAUSE = (r"(?:(?:视线|目光)(?:落在|落向|停在)(?:画外)?(?:"
                       + _GAZE_LOCATION_TARGET + r")|" + _DIRECTIONAL_GAZE.pattern.replace("(?P<side>", "(?:") + r"|" + _GROUP_GAZE_CLAUSE + r")")
_GAZE_LANDING = re.compile(r"(?P<prefix>视线|目光)(?:落在|落向|停在)(?P<outside>画外)?(?P<target>" + _GAZE_LOCATION_TARGET + r")")
_OFFSCREEN_TARGETS = {"左侧":"offscreen:left","左方":"offscreen:left","左边":"offscreen:left",
                      "右侧":"offscreen:right","右方":"offscreen:right","右边":"offscreen:right",
                      "上方":"offscreen:up","下方":"offscreen:down"}

def directional_gaze_fact(value):
    """Exact ocular direction and polarity, without an inferred gaze target."""
    if isinstance(value,str) and (m := _DIRECTIONAL_GAZE_POLARITY.fullmatch(value)):
        if m["pre"] and m["inner"]:
            return None
        return _DIRECTIONAL_GAZE_SIDES[m["side"]], not (m["pre"] or m["inner"])
    return None


# A finite direct predicate. Owner identification and clause modality are
# checked by the caller. The optional nominal head does not supply an owner.
_DIRECT_VERB = r"(?:直视|看向|看着|望向|注视|对视|看)"
_DIRECT_GAZE = re.compile(
    r"(?:(?:视线|目光|眼神|眼睛)[:：]?\s*)?" + _DIRECT_VERB
    + r"(?P<outside>画外)?(?P<target>" + _GAZE_LOCATION_TARGET + r")"
)
_DIRECT_NEG = re.compile(
    r"(?P<pre>" + _DIRECTIONAL_GAZE_NEG + r")?"
    r"(?:(?:视线|目光|眼神|眼睛)[:：]?\s*)?"
    r"(?P<inner>" + _DIRECTIONAL_GAZE_NEG + r")?" + _DIRECT_VERB
    + r"(?P<outside>画外)?(?P<target>" + _GAZE_LOCATION_TARGET + r")"
)

# A concrete bounded noun is an ocular operand, not a new cast member.
# Separate a local negative *attribute* attached by 的 from the polarity
# of the overt gaze verb. Unknown relative clauses remain unmeasured.
_OBJECT_GAZE = re.compile(
    r"(?P<pre>"+_DIRECTIONAL_GAZE_NEG+r")?"
    r"(?:(?:视线|目光|眼神|眼睛)[:：]?\s*)?"
    r"(?P<inner>"+_DIRECTIONAL_GAZE_NEG+r")?(?:直视|看向|看着|望向|注视)"
    r"(?P<target>[㐀-鿿A-Za-z0-9·]{1,26})")
_OBJECT_MODIFIER = re.compile(r"(?:(?:尚)?未完成的)(?P<noun>.+)")
_OBJECT_UNPROVED = re.compile(r"未知|不明|某|想象|假设|画中|画里|图中|镜中|镜里|屏幕|照片|海报|画外|朋友|同伴|或者|还是|可能|之后|然后|什么|为何")


def object_gaze_target(text):
    """Recognize only an actual, bounded object operand with exact description."""
    if not isinstance(text,str) or _OBJECT_UNPROVED.search(text):
        return None
    modifier=_OBJECT_MODIFIER.fullmatch(text)
    noun=modifier["noun"] if modifier else text
    from .semantic_domains import physical_object
    # A book page is a named part of a book, not a second physical prop.
    return text if noun=="书页" or physical_object(noun) else None


def object_gaze_fact(text):
    if not isinstance(text,str) or not (match:=_OBJECT_GAZE.fullmatch(text)):
        return None
    if match["pre"] and match["inner"]:
        return None
    target=object_gaze_target(match["target"])
    return (target,not (match["pre"] or match["inner"])) if target else None


# Keep lexer phrases separate from uncertain or invalid target combinations.
# Both landing and explicit off-screen directional declarations have one
# source vocabulary, rather than a parser-only and a ranking-only copy.
GAZE_CONTROL_CLAUSE = (
    r"(?:" + _DIRECT_VERB + r"(?:" + _GAZE_LOCATION_TARGET + r")|"
    + _DIRECT_VERB + r"画外(?:" + "|".join(_OFFSCREEN_TARGETS) + r")|"
    + GAZE_LANDING_CLAUSE + r")"
)
CAMERA_AVOIDANCE = ("避开镜头", "避开相机")


def canonical_gaze_target(target):
    if target in ("镜头", "相机"):
        return "camera:lens"
    return _DIRECTIONAL_GAZE_SIDES.get(target, target)


def _target(match):
    target = match["target"]
    if match["outside"]:
        # Explicit offscreen direction is distinct from an ordinary
        # direction; there is no supported offscreen camera/unknown binding.
        return _OFFSCREEN_TARGETS.get(target)
    return canonical_gaze_target(target)


def gaze_landing_target(value):
    if isinstance(value,str) and (direction := _DIRECTIONAL_GAZE.fullmatch(value)):
        return _DIRECTIONAL_GAZE_SIDES[direction["side"]]
    if isinstance(value,str) and (match := _GAZE_LANDING.fullmatch(value)):
        return _target(match)
    return None


def unresolved_gaze_target(value):
    """Known target-bearing syntax whose offscreen binding is not supported."""
    if not isinstance(value,str):
        return False
    m = _GAZE_LANDING.fullmatch(value) or _DIRECT_GAZE.fullmatch(value)
    return bool(m and m["outside"] and _target(m) is None)


def literal_gaze_fact(value):
    """Complete target/direction plus polarity; no quote or owner inference."""
    if not isinstance(value,str):
        return None
    if fact := anonymous_gaze_fact(value) or object_gaze_fact(value):
        return fact
    if relation := _PAST_LENS_GAZE.fullmatch(value):
        return relation["target"], True
    if direction := directional_gaze_fact(value):
        return direction
    if value in CAMERA_AVOIDANCE:
        return "camera:lens", False
    if m := _DIRECT_NEG.fullmatch(value):
        if m["pre"] and m["inner"]:
            return None
        if (target := _target(m)) is not None:
            return target, not (m["pre"] or m["inner"])
    # A prefixed negative landing predicate and its exact positive form.
    for negative in ("不要", "禁止", "绝不", "不", "勿", "别"):
        if value.startswith(negative):
            target = gaze_landing_target(value[len(negative):])
            return (target, False) if target is not None else None
    if (target := gaze_landing_target(value)) is not None:
        return target, True
    return None


def negative_gaze_operands(value):
    """Conjunction of independently complete negative ocular propositions.

    No distributive negation, alternatives, mixed positive/negative arms,
    owner changes, unknown targets, or implicit second predicate. Preserve
    every operand's exact local source interval.
    """
    if not isinstance(value,str) or len(value)>256:
        return ()
    arm_start=1 if value.startswith("既") else 0
    spans=[]
    for connector in re.finditer(r"\s*(?:[，,]\s*)?也\s*",value):
        spans.append((arm_start,connector.start()))
        arm_start=connector.end()
    if not spans or len(spans)>3:
        return ()
    spans.append((arm_start,len(value)))
    result=[]
    for lo,hi in spans:
        raw=value[lo:hi]
        trimmed=raw.strip()
        lo+=len(raw)-len(raw.lstrip())
        hi=lo+len(trimmed)
        fact=literal_gaze_fact(trimmed)
        if not fact or fact[1]:
            return ()
        result.append((trimmed,lo,hi,fact[0]))
    return tuple(result)


# Phrase shape alone does not bind a pronoun to a person. The parser and
# delivery replay apply the same source-owner proof before trusting it.
BOUND_ACTOR_PRONOUN = re.compile(r"^(?P<gender>她|他)(?P<self>本人|自己)?(?:实际|确实)?(?!的)")


def pronoun_gaze_fact(value):
    """Exact predicate offset and target, independent of actor ownership."""
    if not isinstance(value, str) or not (prefix := BOUND_ACTOR_PRONOUN.match(value)):
        return None
    fact = literal_gaze_fact(value[prefix.end():])
    if fact:
        return prefix.end(), *fact
    return None


def literal_gaze_target(value):
    fact = literal_gaze_fact(value)
    return fact[0] if fact and fact[1] else None


def gaze_horizontal_side(value):
    """A proved ordinary or explicitly offscreen horizontal direction."""
    if not isinstance(value,str):
        return None
    target = literal_gaze_target(value) or canonical_gaze_target(value)
    if target in ("左侧", "offscreen:left"):
        return "left"
    if target in ("右侧", "offscreen:right"):
        return "right"
    return None


def vocabulary_gaze_key(target):
    if target in ("左侧", "右侧"):
        return {"左侧":"left","右侧":"right"}[target]
    if target == "camera:lens":
        return "camera"
    if target.startswith("offscreen:"):
        return target.replace(":", "_")
    return target


def gaze_landing_terms():
    """Exact synonyms, preserving ordinary direction vs explicit offscreen."""
    groups={}
    def add(key, phrase):groups.setdefault(key,set()).add(phrase)
    sides={"左侧":"left","左边":"left","左方":"left","右侧":"right","右边":"right","右方":"right"}
    for target in GAZE_LOCATION_TARGETS:
        key="camera" if target in ("镜头","相机") else sides.get(target,target)
        for prefix in ("看向","望向","看着","注视","看"):
            add(key,prefix+target)
        for noun in ("视线","目光"):
            for verb in ("落在","落向","停在"):
                add(key,noun+verb+target)
                if target in _OFFSCREEN_TARGETS:
                    offscreen=_OFFSCREEN_TARGETS[target].replace(":","_")
                    add(offscreen,noun+verb+"画外"+target)
        if target in _OFFSCREEN_TARGETS:
            offscreen=_OFFSCREEN_TARGETS[target].replace(":","_")
            for prefix in ("看向","望向","看着","注视"):
                add(offscreen,prefix+"画外"+target)
    return {key:tuple(sorted(phrases)) for key,phrases in groups.items()}
