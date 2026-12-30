"""Finite canonical classes for explicit current-shot declarations.

These exact aliases share the catalog and final goal guards' vocabulary.
They are not searched as substrings of descriptions or used to infer framing.
"""

from dataclasses import dataclass
from decimal import Decimal
import re

from .typed_values import NUMBER_TOKEN, exact_number

# One proposed camera contract for the steep, but not vertical, stair portrait.
# The angle is a design target, not an inferred EXIF or a reference measurement.
STAIR_PORTRAIT_PITCH = -55
STAIR_PORTRAIT_ANGLE = ("从人物斜前上方较高梯段作中距明显斜俯拍，镜头明显高于人物头顶，"
                        "朝人物脚下的阶面取景，踏面明显宽于踢面；保留全身和环境，不是垂直顶拍")
STAIR_PORTRAIT_PAIR_ANGLE = STAIR_PORTRAIT_ANGLE + "；沿内侧扶手上方斜向外侧下层梯段看，近侧弧面进入前景"
STAIR_PORTRAIT_LEGACY_PITCH = -40

# Existing ordinary environment-portrait planning floor; not pixel saliency.
READABLE_FULL_FIGURE_HEIGHT = .50
# Existing explicit partial-view floor (the measure is visible crop height,
# not body height). A narrow side portrait is not a tiny full-figure shot.
READABLE_PARTIAL_HEIGHT = .32
# Existing .65 lower fit threshold for ordinary right/left portrait framing,
# now also bounds a standing waist/thigh crop that must reach the bottom edge.
# This is an editorial/readability prior, not a physical body-size law.
READABLE_TORSO_CROP_HEIGHT = .65


TYPED_SHOTS = {
    "full_body": "full", "full-body": "full", "全身": "full", "全身人像": "full", "全身照":"full", "全身肖像":"full",
    "half_body": "half", "half-body": "half", "waist_up": "half", "半身": "half", "半身人像": "half", "半身照":"half", "半身肖像":"half", "上半身": "half",
    "three_quarter": "three_quarter", "three-quarter": "three_quarter", "七分身": "three_quarter", "膝上景": "three_quarter", "膝上": "three_quarter", "膝盖以上":"three_quarter",
    "headshot": "head", "face_close_up": "head", "头肩近景": "head_shoulders", "头肩特写": "head_shoulders", "面部特写": "head", "脸部特写": "head", "特写":"head",
}


BODY_SHOT_LABELS = {"full": "全身", "half": "半身", "three_quarter": "七分身",
                    "head": "面部特写", "head_shoulders": "头肩近景"}

# The legacy public framing string can express two independent declarations:
# how much of the person is visible and how far the scene is framed. Keep the
# exact finite grammar here rather than asking each consumer to substring-match
# a prose description (which might mention a skirt or in-frame photograph).
FULL_WITH_DISTANCE = r"(?:全身(?:远景|环境全景|全景)|(?:远景|环境全景|全景)全身)"
HALF_WITH_DISTANCE = r"(?:半身(?:近景|中景)|(?:近景|中景)半身)"
SHOT_PREFIX = r"(?:单人|双人|人物|拍摄|取)?"
FULL_VISIBLE_CLAUSE = r"(?:(?:人物|主体)(?:本人)?全身拍摄|(?:人物|主体)?(?:从头到脚|头脚|全身)(?:完整|全部)?(?:拍入(?:画面)?|入画|可见|出现)|(?:人物|主体)?保留(?:完整)?(?:头脚|头和脚|头顶和脚底))"
SHOT_CLAUSE = r"(?:" + FULL_VISIBLE_CLAUSE + r"|" + SHOT_PREFIX + r"(?:" + FULL_WITH_DISTANCE + r"|" + HALF_WITH_DISTANCE + r"|头肩近景|头肩特写|环境全景|全身人像|全身肖像|全身照|全身|七分身|膝盖以上|膝上景|膝上|半身人像|半身肖像|半身照|上半身|半身|中景|近景|远景|脸部特写|面部特写|特写|大特写|全景))"
FRONT_SHOT_CLAUSE = r"(正面)(" + SHOT_CLAUSE + r")"
_DISTANCE_ALIASES = {"远景":"远景", "大远景":"远景", "环境大远景":"远景", "全景":"全景", "环境全景":"全景", "中景":"中景", "近景":"近景",
                     "long":"远景", "long_shot":"远景", "wide":"全景", "wide_shot":"全景"}
_FULL_VISIBLE = re.compile(FULL_VISIBLE_CLAUSE)
_FRAME_KEYS = ("shot","shot_size","shot_scale","scale","kind","setting","description","distance_class","size","景别")


@dataclass(frozen=True)
class FrameAxes:
    body: str | None = None
    distance: str | None = None
    body_conflict: bool = False
    distance_conflict: bool = False


def directional_frame(text: object):
    if isinstance(text, str):
        return re.fullmatch(r"(横幅|竖幅)\s*(" + SHOT_CLAUSE + r")", text.strip())
    return None


def front_framing(value):
    """A front view and a body extent are separate authored axes."""
    if not isinstance(value, str):
        return None
    match = re.fullmatch(FRONT_SHOT_CLAUSE, value)
    # Reuse the exact shot grammar and its semantic extent. A distance-only
    # shot does not identify an actor's orientation, nor does a group shot.
    if not match or match[2].startswith("双人"):
        return None
    axes = exact_frame_axes(match[2])
    return match if axes and axes.body else None



def represented_frame_clause(value: object) -> bool:
    """An exact shot description on a depicted carrier, not the live camera.

    Only a bound carrier/preposition or a complete modifying shot phrase
    qualifies. A person standing near a poster is still a physical actor.
    """
    if not isinstance(value, str):
        return False
    from .author_facts import REPRESENTED_CARRIER_TERMS
    carrier = "(?:" + "|".join(map(re.escape, REPRESENTED_CARRIER_TERMS)) + ")"
    match = re.fullmatch(carrier + r"(?:上|中|里|内)(?:的|有|的是|是)?(?P<shot>.+)", value)
    if match is None:
        match = re.fullmatch(r"(?P<shot>.+?)(?:的)?" + carrier, value)
    return bool(match and (front_framing(match["shot"]) or exact_frame_axes(match["shot"])))


def exact_frame_axes(value: object) -> FrameAxes | None:
    """Exact public control token, including the finite actor/shot prefix."""
    if not isinstance(value, str):
        return None
    if view := front_framing(value.strip()):
        value = view[2]
    if _FULL_VISIBLE.fullmatch(value.strip()):
        return FrameAxes(body="full")
    text = re.sub(r"^"+SHOT_PREFIX, "", value.strip(), count=1)
    if re.fullmatch(FULL_WITH_DISTANCE, text):
        return FrameAxes("full", "远景" if "远景" in text else "全景")
    if re.fullmatch(HALF_WITH_DISTANCE, text):
        return FrameAxes("half", "近景" if "近景" in text else "中景")
    if text in ("头肩近景", "头肩特写"):
        return FrameAxes("head_shoulders", "近景")
    if text in _DISTANCE_ALIASES:
        return FrameAxes(distance=_DISTANCE_ALIASES[text])
    if text in TYPED_SHOTS:
        return FrameAxes(body=TYPED_SHOTS[text])
    return None


def _combine(axes: list[FrameAxes]) -> FrameAxes | None:
    if not axes:
        return None
    bodies = {row.body for row in axes if row.body is not None}
    distances = {row.distance for row in axes if row.distance is not None}
    body_conflict = len(bodies) > 1 or any(r.body_conflict for r in axes)
    distance_conflict = len(distances) > 1 or any(r.distance_conflict for r in axes)
    return FrameAxes(next(iter(bodies)) if len(bodies)==1 and not body_conflict else None,
                     next(iter(distances)) if len(distances)==1 and not distance_conflict else None,
                     body_conflict,distance_conflict)


def _description_axes(value: object) -> FrameAxes | None:
    if not isinstance(value,str):
        return None
    # Read only contiguous exact initial control clauses. Never scan arbitrary
    # later prose or a quoted poster for a shot token.
    parts = re.split(r"[，,；;。]",value.strip())
    facts = []
    for index, part in enumerate(parts):
        token=part.strip()
        if index==0:
            token=re.sub(r"^(?:横幅|竖幅)", "", token)
        if axis := exact_frame_axes(token):
            facts.append(axis)
        elif _FULL_VISIBLE.fullmatch(token):
            facts.append(FrameAxes(body="full"))
        else:
            break
    return _combine(facts)


def frame_axes(value: object) -> FrameAxes | None:
    """Actual authored shot evidence across exact prose and typed controls.

    Conflicting values do not disappear because a description contains both.
    Distances are shot classes, not inferred from focal length, camera
    distance, a pose box, or an unrelated background landmark.
    """
    if isinstance(value,str):
        return _description_axes(value)
    if not isinstance(value,dict):
        return None
    controls=value.get("controls")
    facts=[]
    for container in (value,controls if isinstance(controls,dict) else {}):
        for key in _FRAME_KEYS:
            if axis := _description_axes(container.get(key)):
                facts.append(axis)
    return _combine(facts)


def joined_frame_axes(left: object, right: object) -> str | None:
    """Merge only compatible, supported visible-body/distance combinations."""
    a, b = exact_frame_axes(left), exact_frame_axes(right)
    if not a or not b or (a.body and b.body and a.body != b.body) or (
            a.distance and b.distance and a.distance != b.distance):
        return None
    body, distance = a.body or b.body, a.distance or b.distance
    if is_environment_full(left) or is_environment_full(right):
        if distance == "全景" and body in (None, "full"):
            return "全身环境全景" if body == "full" else "环境全景"
        return None
    if body == "full" and distance in ("远景", "全景"):
        return "全身" + distance
    if body == "half" and distance in ("近景", "中景"):
        return "半身" + distance
    if body == "head_shoulders" and distance == "近景":
        return "头肩近景"
    if a == b:
        return str(left)
    return None


def canonical_frame(value: str) -> str:
    if _FULL_VISIBLE.fullmatch(value):
        return "全身"
    if value.startswith("取") and exact_frame_axes(value):
        value = value[1:]
    value = {"全身人像":"全身", "全身照":"全身", "全身肖像":"全身", "半身人像":"半身", "半身照":"半身", "半身肖像":"半身", "上半身":"半身", "膝盖以上":"七分身"}.get(value,value)
    axes = exact_frame_axes(value)
    if axes and axes.body == "full" and axes.distance in ("远景", "全景"):
        return "全身环境全景" if is_environment_full(value) else "全身" + axes.distance
    if axes and axes.body == "half" and axes.distance in ("近景", "中景"):
        return "半身" + axes.distance
    return value


def is_environment_full(value):
    return isinstance(value,str) and re.fullmatch(SHOT_PREFIX + r"(?:环境全景(?:全身)?|全身环境全景)", value.strip()) is not None


def candidate_frame(value: str) -> str:
    """Map only witnessed exact controls to existing candidate geometry."""
    if not isinstance(value, str) or not re.fullmatch(SHOT_CLAUSE, value):
        return None
    # A single-person candidate cannot implement a dual-actor prefix.
    if value.startswith("双人"):
        return None
    axes = exact_frame_axes(value)
    if not axes:
        return None
    if axes.body == "full" and axes.distance in ("远景", "全景"):
        return axes.distance
    if axes.body == "half" and axes.distance in ("近景", "中景"):
        return "半身"
    if axes.body == "head_shoulders":
        return "头肩近景"
    if axes.body and not axes.distance:
        return {"full":"全身", "half":"半身", "three_quarter":"七分身", "head":"面部特写"}[axes.body]
    if not axes.body and axes.distance in ("远景", "全景"):
        return axes.distance
    # Distance alone does not prescribe the body's visibility: these are
    # existing compatible candidate geometries, not equivalence aliases.
    if not axes.body and axes.distance in ("近景", "中景"):
        return "半身" if axes.distance == "近景" else "七分身"
    return None


# Existing final geometry/visibility readers can recognize intact figures even
# when a separate distance axis was authored, without losing the public prose.
TYPED_SHOTS.update(dict.fromkeys(("全身远景", "远景全身", "全身全景", "全景全身", "环境全景全身", "全身环境全景"), "full"))
TYPED_SHOTS.update(dict.fromkeys(("半身近景", "近景半身", "半身中景", "中景半身"), "half"))



def frame_direction(value):
    """Affirmative initial horizontal/vertical crop labels; no prose scan."""
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, dict):
        controls = value.get("controls")
        values = [container.get(key) for container in (value, controls if isinstance(controls, dict) else {})
                  for key in _FRAME_KEYS]
    else:
        return set()
    directions = set()
    for text in values:
        if not isinstance(text, str):
            continue
        token = re.split(r"[，,；;。]", text.strip(), maxsplit=1)[0]
        match = re.fullmatch(r"(横幅|竖幅)(?:" + SHOT_CLAUSE + r")?", token)
        if match:
            directions.add(match[1])
    return directions

# A camera's physical elevation and its optical rotation are independent.
# Only these bounded control phrases imply either axis.
_RELATIVE_WAIST = r"(?:相机比(?:她|他|人物)的?腰部?略低|机位略低于人物腰部)"
_PLACED_AT_WAIST = r"(?:相机|镜头)(?:放在|置于)(?:她|他|人物)的?腰部?"
_WAIST_HEIGHT = rf"(?:相机(?:降低|放低|抬高)到腰部?|相机与人物腰部齐高|{_PLACED_AT_WAIST})"
_RELATIVE_EYE = r"(?:机位比眼睛略高|机位略高于人物眼睛)"
# A body-relative camera height is a physical reference, not an actor
# identity or an optical rotation. Require an explicit height/level marker.
_BODY_CAMERA = r"(?:相机|机位|镜头)"
_BODY_REFERENCE = r"(?:她|他|人物)"
_BODY_LEVEL = r"(?:腰部?|胸口|胸部?|眼睛|眼部)"
_BODY_HEIGHT_REF = rf"(?:{_BODY_CAMERA}(?:在|位于|放在|置于|设在){_BODY_REFERENCE}的?{_BODY_LEVEL}高度|{_BODY_CAMERA}与{_BODY_REFERENCE}的?{_BODY_LEVEL}(?:齐高|等高))"
_IMPLICIT_HEIGHT_REF = rf"(?:{_BODY_CAMERA}(?:与|和)(?:{_BODY_REFERENCE}的?)?{_BODY_LEVEL}(?:齐高|等高|同高)|{_BODY_CAMERA}(?:架在|架设在)(?:{_BODY_REFERENCE}的?)?{_BODY_LEVEL}高度)"
_ABOVE_HEAD = rf"{_BODY_CAMERA}(?:明显)?高于(?:{_BODY_REFERENCE}的?)?头顶"
_BODY_HEIGHT_REF_MATCH = re.compile(rf"(?:{_BODY_HEIGHT_REF}|{_IMPLICIT_HEIGHT_REF})")
_BODY_HEIGHT_PART = re.compile(rf"(?:(?P<actor>{_BODY_REFERENCE})的?)?(?P<part>{_BODY_LEVEL})")
_BODY_HEIGHT_NAMES = {"腰":"腰","腰部":"腰","胸":"胸","胸部":"胸","胸口":"胸","眼睛":"眼","眼部":"眼"}


def _body_height_reference(value: str):
    if match:=_BODY_HEIGHT_REF_MATCH.match(value):
        return _BODY_HEIGHT_PART.search(match.group())
    return None


def placed_camera_reference(value: object) -> str | None:
    """An explicit body-relative placement needs a real actor referent."""
    if not isinstance(value,str):
        return None
    if body:=_body_height_reference(value):
        return body["actor"]
    if re.match(_ABOVE_HEAD,value):
        actor=re.search(_BODY_REFERENCE,re.match(_ABOVE_HEAD,value).group())
        return actor.group() if actor else None
    if relative:=re.match(rf"(?:{_RELATIVE_WAIST}|{_RELATIVE_EYE})",value):
        if reference:=re.search(_BODY_REFERENCE,relative.group()):
            return reference.group()
    match = re.match(r"(?:机位)?(?:相机|镜头)(?:放在|置于)(她|他|人物)的?腰部?",value)
    if match:
        return match[1]
    directed=re.search(r"从(?:上方俯拍|下方仰拍)(她|他|人物)$",value)
    return directed[1] if directed else None
def implicit_body_height_reference(value: object) -> bool:
    """An unnamed body reference may bind the sole selected portrait actor."""
    if not isinstance(value,str):
        return False
    if body:=_body_height_reference(value):
        return body["actor"] is None
    if match:=re.match(_ABOVE_HEAD,value):
        return re.search(_BODY_REFERENCE,match.group()) is None
    return False


_METRIC_CAMERA_HEAD = r"(?:相机|机位)(?:架在|架设在|放在|置于|位于)?"
_METRIC_APPROX = r"(?:约|大约|大概)?"
_METRIC_UNIT = r"(?:厘米|cm|米|m)"
_METRIC_TAIL = r"[零一二三四五六七八九]?"
_METRIC_HEIGHT = rf"{_METRIC_CAMERA_HEAD}离地{_METRIC_APPROX}{NUMBER_TOKEN}\s*{_METRIC_UNIT}{_METRIC_TAIL}(?:处)?"
_METRIC_HEIGHT_MATCH = re.compile(rf"{_METRIC_CAMERA_HEAD}(?P<measure>离地(?P<approx>{_METRIC_APPROX})"
    rf"(?P<number>{NUMBER_TOKEN})\s*(?P<unit>{_METRIC_UNIT})(?P<tail>{_METRIC_TAIL})(?:处)?)")


def metric_camera_height_match(text):
    return _METRIC_HEIGHT_MATCH.match(text) if isinstance(text, str) else None


def _metric_height_value(match):
    from math import isfinite
    number = exact_number(match["number"])
    if number is None:
        return None
    if match["tail"]:
        tail = exact_number(match["tail"])
        if match["unit"] != "米" or number.denominator != 1 or tail is None:
            return None
        number += tail / 10
    if match["unit"] in ("厘米", "cm"):
        number /= 100
    height = float(number)
    return (height, bool(match["approx"])) if height > 0 and isfinite(height) else None


_QUAL_HEIGHT = r"(?:相机|机位)(?:架得|放得|摆得|设得)?(?:很|较|非常|特别)?[高低](?!机位)(?:一些|一点儿?|些)?"
HEIGHT = rf"(?:{_ABOVE_HEAD}|{_QUAL_HEIGHT}|{_METRIC_HEIGHT}|{_RELATIVE_WAIST}|{_RELATIVE_EYE}|{_BODY_HEIGHT_REF}|{_IMPLICIT_HEIGHT_REF}|{_WAIST_HEIGHT}|低角度|低机位|高机位|腰高机位|胸高机位|眼高机位|机位与(?:腰部?|胸部?|眼睛)等高|(?:把)?(?:相机|镜头|机位)(?:放低|抬高))"
LEVEL = r"(?:镜头与地面平行|镜头不仰也不俯|镜头不俯也不仰|镜头保持水平|镜头平视|保持(?:镜头)?水平|镜头水平(?:不向(?:上|下)歪)?|水平|平视)"
_PITCH_QUANTIFIER = r"(?:轻微|略微|略|明显|陡|斜)"
_PITCH_DIRECTION = r"(?:俯拍|仰拍|俯视|仰视)"
_DEGREES = rf"(?:\s*{NUMBER_TOKEN}\s*(?:度|°))?"
# The explicit optical direction and pitch verb can reinforce each
# other. Preserve both source words and reject disagreement rather than
# accepting a duplicate operator or falling back to a guessed pitch.
_OWNED_PITCH = rf"镜头(?:向|朝)(?:上|下)(?:倾斜)?(?:{_PITCH_QUANTIFIER})?{_PITCH_DIRECTION}{_DEGREES}"
_OWNED_PITCH_MATCH = re.compile(rf"镜头(?:向|朝)(?P<side>上|下)(?:倾斜)?(?P<pitch>(?:{_PITCH_QUANTIFIER})?{_PITCH_DIRECTION}{_DEGREES})")
_TILT_PITCH = re.compile(rf"镜头(?P<qualifier>{_PITCH_QUANTIFIER})?(?:向|朝)(?P<side>上|下)(?:倾斜|倾)")
_PITCH_EXPRESSION = rf"(?:{LEVEL}|镜头(?:{_PITCH_QUANTIFIER})?(?:向|朝)(?:上|下)(?:倾斜|倾)|(?:镜头)?(?:{_PITCH_QUANTIFIER})?{_PITCH_DIRECTION}{_DEGREES}|{_OWNED_PITCH}|从(?:上方俯拍|下方仰拍)(?:她|他|人物)?|顶视|(?:垂直|{_PITCH_QUANTIFIER})?{_PITCH_DIRECTION}{_DEGREES}|垂直顶拍{_DEGREES}|镜头向(?:上|下)(?:倾斜)?\s*{NUMBER_TOKEN}\s*(?:度|°)|镜头朝(?:上|下)(?:拍)?|视轴向(?:上|下))"
LEVEL_VIEW = rf"(?:{HEIGHT}[，, ]*)?{LEVEL}"
_CAMERA_JOIN = r"(?:[，, ]*(?:但(?:是)?|而|同时)?[，, ]*)"
CAMERA_ANGLE_CLAUSE = rf"(?:机位)?(?:{HEIGHT}(?:{_CAMERA_JOIN}{_PITCH_EXPRESSION})?|{_PITCH_EXPRESSION})"
# Frame rotation is an independent optical axis, never a synonym for level pitch.
FRAME_LEVEL_ROLL = re.compile(r"(?:保持画面水平(?:不倾斜)?|画面保持水平(?:不倾斜)?|(?:画框|地平线)(?:保持水平|不要倾斜|不倾斜)|保持地平线水平)")

def camera_angle_offset(text):
    """Skip a redundant field prefix, not part of a physical height term."""
    return 2 if text.startswith("机位") and not re.match(HEIGHT,text) else 0


def camera_pitch_offset(text,start):
    return re.match(_CAMERA_JOIN,text[start:]).end()+start

_HEIGHT_NAMES = {"低":"低机位", "高":"高机位", "腰":"腰高机位", "胸":"胸高机位", "眼":"眼高机位", "略低于腰":"机位略低于人物腰部", "略高于眼":"机位略高于人物眼睛","高于头顶":"机位高于人物头顶"}


@dataclass(frozen=True)
class CameraAxes:
    height: str | None = None
    direction: str | None = None
    degrees: float | None = None
    qualifier: str | None = None
    conflict: bool = False
    metric_height: tuple[float, bool] | None = None


def camera_axes(value: object) -> CameraAxes | None:
    """Read a complete public phrase, not a keyword buried in free prose."""
    if isinstance(value, dict):
        value = value.get("vertical")
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not re.fullmatch(CAMERA_ANGLE_CLAUSE, text):
        return None
    text = text[camera_angle_offset(text):]
    height = None
    metric_height = None
    if match := re.match(HEIGHT, text):
        literal = match[0]
        metric = metric_camera_height_match(literal)
        if metric and metric.end() == len(literal):
            metric_height = _metric_height_value(metric)
            if metric_height is None:
                return CameraAxes(conflict=True)
        elif re.fullmatch(_RELATIVE_WAIST, literal):
            height = "略低于腰"
        elif re.fullmatch(_RELATIVE_EYE, literal):
            height = "略高于眼"
        elif re.fullmatch(_ABOVE_HEAD,literal):
            height="高于头顶"
        elif body:=_body_height_reference(literal):
            height = _BODY_HEIGHT_NAMES[body["part"]]
        elif re.fullmatch(_WAIST_HEIGHT, literal):
            height = "腰"
        elif re.fullmatch(_QUAL_HEIGHT,literal):
            height=re.search(r"(高|低)(?:一些|一点儿?|些)?$",literal)[1]
        else:
            height = (literal[3] if literal.startswith("机位与") else "低" if literal.endswith("放低")
                      else "高" if literal.endswith("抬高") else literal[0])
        text = text[camera_pitch_offset(text,match.end()):]
    if not text:
        return CameraAxes(height=height, metric_height=metric_height)
    if re.fullmatch(LEVEL, text):
        return CameraAxes(height, "level", 0., metric_height=metric_height)
    if re.fullmatch(r"从上方俯拍(?:她|他|人物)?",text):
        text="俯拍"
    elif re.fullmatch(r"从下方仰拍(?:她|他|人物)?",text):
        text="仰拍"
    if text == "顶视":
        return CameraAxes(height, "down", 90., "垂直", metric_height=metric_height)
    if tilt:=_TILT_PITCH.fullmatch(text):
        qualifier=tilt["qualifier"]
        if qualifier in ("轻微","略微","略"):
            qualifier="轻微"
        elif qualifier in ("明显","斜","陡"):
            qualifier="斜"
        return CameraAxes(height,"up" if tilt["side"]=="上" else "down",
                          qualifier=qualifier,metric_height=metric_height)
    if owned:=_OWNED_PITCH_MATCH.fullmatch(text):
        pitch=owned["pitch"]
        verb=re.search(_PITCH_DIRECTION,pitch).group()
        if (owned["side"]=="上") != verb.startswith("仰"):
            return CameraAxes(height=height, conflict=True, metric_height=metric_height)
        text=pitch
    text = re.sub(r"^镜头(?=(?:轻微|略微|略|明显|陡|斜)?(?:俯拍|仰拍|俯视|仰视))","",text)
    text = re.sub(r"^(?:镜头向上(?:倾斜)?|镜头朝上(?:拍)?|视轴向上)", "仰拍", text)
    text = re.sub(r"^(?:镜头向下(?:倾斜)?|镜头朝下(?:拍)?|视轴向下)", "俯拍", text)
    match = re.fullmatch(rf"(?P<qualifier>垂直|{_PITCH_QUANTIFIER})?(?P<direction>俯拍|仰拍|俯视|仰视|顶拍){_DEGREES}", text)
    if not match:
        return None
    number = re.search(rf"({NUMBER_TOKEN})\s*(?:度|°)", text)
    exact = exact_number(number[1]) if number else None
    if number and exact is None:
        return CameraAxes(height=height, conflict=True, metric_height=metric_height)
    degree = float(exact) if exact is not None else None
    qualifier = match["qualifier"]
    direction = "up" if match["direction"].startswith("仰") else "down"
    if match["direction"] == "顶拍":
        qualifier = "垂直"
    if qualifier == "垂直":
        conflict = degree is not None and abs(degree - 90.) > 1
        return CameraAxes(height, direction, 90., qualifier, conflict, metric_height)
    if qualifier in ("轻微", "略微", "略"):
        qualifier = "轻微"
    if qualifier in ("明显", "斜", "陡"):
        qualifier = "斜"
    conflict = degree is not None and (not 0 < degree <= 90 or
                  (qualifier == "轻微" and degree > 15) or
                  (qualifier == "斜" and not 1 < degree < 89))
    return CameraAxes(height, direction, degree, qualifier, conflict, metric_height)


# Separate axis labels are not new fields. A short value is only meaningful
# inside its explicit label, and must not be interpreted as a free-standing
# subject/body measurement or as the opposite optical axis.
CAMERA_HEIGHT_LABELS = frozenset(("机位高度", "相机高度"))
CAMERA_PITCH_LABELS = frozenset(("镜头俯仰", "俯仰角"))

def labeled_camera_value(label: str, value: str) -> str | None:
    if label in CAMERA_HEIGHT_LABELS:
        value={"低":"低机位", "高":"高机位", "腰高":"腰高机位",
               "胸高":"胸高机位", "眼高":"眼高机位"}.get(value,value)
        if value.startswith("离地"):
            value = "相机" + value
        axes=camera_axes(value)
        return value if axes and not axes.conflict and (axes.height or axes.metric_height) and axes.direction is None else None
    if label in CAMERA_PITCH_LABELS:
        value={"向上":"仰拍", "向下":"俯拍"}.get(value,value)
        axes=camera_axes(value)
        return value if axes and not axes.conflict and axes.direction and axes.height is None and axes.metric_height is None else None
    return value


def metric_height_fact(axes):
    if axes and axes.metric_height:
        height, approximate = axes.metric_height
        return {"height_m": height, **({"approximate": True} if approximate else {})}
    return None


def camera_height(value):
    axes = camera_axes(value)
    return (metric_height_fact(axes) or axes.height) if axes else None


def camera_pitch(value):
    axes = camera_axes(value)
    return (axes.direction, axes.degrees, axes.qualifier) if axes and axes.direction and not axes.conflict else None


def camera_height_entails(actual, wanted):
    """The above-head reference proves high placement, never its converse."""
    return actual == wanted or (actual == "高于头顶" and wanted == "高")


def join_camera_angles(left, right):
    """Combine independent witnessed axes, rejecting contradictory values."""
    if isinstance(left,dict) or isinstance(right,dict):
        # Preserve independently authored horizontal placement and vertical
        # angle. No positional direction establishes yaw, and an opaque
        # existing structured component must not be silently overwritten.
        def components(value):
            if isinstance(value,str):
                return {"vertical":value}
            if (isinstance(value,dict) and value and set(value)<={"vertical","horizontal"}
                    and all(isinstance(v,str) and v for v in value.values())):
                return value
            return None
        one,two=components(left),components(right)
        if one is None or two is None:
            return None
        result={}
        for key in ("vertical","horizontal"):
            a,b=one.get(key),two.get(key)
            if a and b:
                if key=="vertical":
                    value=join_camera_angles(a,b)
                    if value is None:
                        return None
                    result[key]=value
                elif a!=b:
                    from .camera_intent import camera_control, camera_control_matches
                    control=camera_control(a)
                    if not control or control.axis!="camera.placement" or not camera_control_matches(control,{"horizontal":b}):
                        return None
                    result[key]=a
                else:
                    result[key]=a
            elif a or b:
                value=a or b
                if key=="vertical":
                    axes=camera_axes(value)
                    if axes is None or axes.conflict:
                        return None
                result[key]=value
        return result or None
    a, b = camera_axes(left), camera_axes(right)
    if not a or not b or a.conflict or b.conflict:
        return None
    if any(x is not None and y is not None and x != y for x,y in
           ((a.metric_height,b.metric_height),(a.direction,b.direction),(a.degrees,b.degrees),(a.qualifier,b.qualifier))):
        return None
    if a.height and b.height and not (
            camera_height_entails(a.height,b.height) or camera_height_entails(b.height,a.height)):
        return None
    height = (a.height if a.height and camera_height_entails(a.height,b.height)
              else b.height or a.height)
    metric_height = a.metric_height or b.metric_height
    # Absolute and person-relative heights are not interchangeable; without
    # the person's actual geometry the relation cannot be proved.
    if height and metric_height:
        return None
    direction = a.direction or b.direction
    degrees = a.degrees if a.degrees is not None else b.degrees
    qualifier = a.qualifier or b.qualifier
    prefix = _HEIGHT_NAMES.get(height,"")
    if metric_height:
        meters, approximate = metric_height
        numeral = str(int(meters)) if meters.is_integer() else format(Decimal(str(meters)), "f")
        prefix = "相机离地" + ("约" if approximate else "") + numeral + "米"
    if not direction:
        return prefix or None
    if direction == "level":
        return prefix + ("，" if prefix else "") + "镜头水平"
    suffix = ("垂直" if qualifier=="垂直" else qualifier or "") + ("仰拍" if direction=="up" else "俯拍")
    if degrees is not None and qualifier != "垂直":
        # General-format defaults to six significant digits, silently
        # altering a user angle when a height constraint is merged. Preserve
        # the existing numeric pitch contract's round-trip representation.
        numeral = str(int(degrees)) if degrees.is_integer() else format(Decimal(str(degrees)), "f")
        suffix += numeral + "度"
    result = prefix + suffix
    merged = camera_axes(result)
    return result if merged and not merged.conflict else None
