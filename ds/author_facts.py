"""Bounded source-span evidence for author-owned facts and automatic proposals.

No inference of new entities or physical conditions. Negation/uncertainty is
local to the matched phrase; an unrelated later negative cannot erase it.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Thread, current_thread
from dataclasses import dataclass, field
import re
from .core.literal_text import _unquoted_characters

_ACTIVE = {"specified", "inherited", "variable"}
# 别 is a prohibition only as a free operator, not in productive
# coordinating adverbs (分别), intensifiers (特别), or nominal compounds.
# The same lexical boundary applies to residual scanning and scoped atoms.
BIE_OPERATOR = r"(?<![分特区辨识鉴性类级个告离送道诀永话])别(?!人|的|处|名|称|样|具|致)"
_NEGATION = re.compile(r"(?:不需要|不想|不考虑|不再|不|"+BIE_OPERATOR+r"|勿|不要|禁止|避免|未|没有|不是|并非|不必|无需|无|排除|不得|不许)(?:再|要|出现|使用|添加|表现|呈现|选择|佩戴|保持|拍摄|令|让)?\s*$")
_BOUNDARY = re.compile(r"[^，,。；;！？!?\n]+")
_NEGATIVE_FIELD_LABEL = re.compile(r"^\s*(?:排除项|排除|负面提示)[：:]\s*")
REPRESENTED_CARRIER_TERMS=("屏幕","广告牌","宣传牌","海报","画像","照片","倒影","画作","肖像画","壁画","墙画","插画","镜像","雕像")
_EMBEDDED = re.compile("|".join((*REPRESENTED_CARRIER_TERMS,"文字","印花","图案")))
# A negative wearing action is not a demand to remove an illustrated hat.
_HEADWEAR_NOUN=r"(?:帽子|棒球帽|贝雷帽|草帽|渔夫帽|礼帽)"
HEADWEAR_EXCLUSION=re.compile(r"(?:不要|不许|禁止|不|未|没有|别)(?:佩戴|戴)(?P<hat>"+_HEADWEAR_NOUN+r")")
HEADWEAR_POSITIVE=re.compile(r"(?:戴着|戴|佩戴)?(?P<hat>"+_HEADWEAR_NOUN+r")")

# Bounded visible held-object vocabulary shared by the free-text parser and
# framing planner. Large props (e.g. umbrellas) are parseable but do not prove
# that a torso crop will contain them. Quantifiers are paired with their noun.
_SMALL_HELD_OBJECT = r"(?:咖啡杯|(?:一杯)?咖啡|水杯|钥匙|吊坠|戒指|(?:一部)?手机|书本|书籍|(?:一本)?书|花束|(?:一朵)花)"
_HELD_VERB = r"(?:拿着|拿|握着|握住|握|端着|端|捧着|持着|持|手持)"
_HAND_WORD = r"(?:手里|手中)"
_HAND_POSITION_VERB = _HAND_WORD + r"(?:"+_HELD_VERB+r"|有)"
BOTH_HANDS_VISIBLE = re.compile(r"(?:两手|双手)(?:均|都|完整|全部)?(?:入画|可见)")
SHORT_HANDHELD = re.compile(_HAND_POSITION_VERB+r"(?:"+_SMALL_HELD_OBJECT+r"|雨伞)")
_HELD_RELATION = r"(?:"+_HAND_POSITION_VERB+r"|"+_HELD_VERB+r")"
HELD_SMALL_RELATION = re.compile(_HELD_RELATION+_SMALL_HELD_OBJECT)
# A completed stop and stable stance imply standing when affirmed, but
# negating completion or stability does not negate the standing posture.
STANDING_BASE = ("站着","站立")
STANDING_SETTLED = ("站定","站住")
STANDING_STABLE = ("站稳",)
STATIC_STANDING = re.compile(r"(?:"+"|".join((*STANDING_BASE,*STANDING_SETTLED,*STANDING_STABLE))+r")")
STATIC_SEATED = re.compile(r"坐着|坐姿|坐在(?:木椅|椅子|长椅|座椅|凳子|台阶|床沿)(?:上)?")
SEATED_SUPPORT_PREFIX = re.compile(r"坐在(?:木椅|椅子|长椅|座椅|凳子|台阶|床沿)(?:上)?")
# Explicit reading of a physical book is a local object-use activity,
# without proof of hand attachment. A generic "看书" is not enough to
# establish the object's physical endpoints.
BOOK_PAGE_TURN = re.compile(r"翻书|翻动书页|翻开书页")
BOOK_READING = r"(?:阅读(?:书本|书籍|一本书)|翻看(?:一本书|书本|书籍)|"+BOOK_PAGE_TURN.pattern+r")"
PHONE_USE = r"(?:玩|看)手机"
# Current local activity, not a new prop or a guessed attachment to either hand.
PLANT_CARE_ACTIVITY = re.compile(r"(?:正在|正)?(?:修剪|整理)(?:花朵|花枝|花束|鲜花|叶片|盆栽)")
# Grooming uses a visible body endpoint, not a held object or a primary grip.
HAIR_ADJUST = re.compile(r"(?P<side>左手|右手|一手)(?:轻轻|轻|自然|微微)?(?:整理|拨开|拨动|撩起)"
                         r"(?:耳边|鬓边|脸侧|额前)?(?P<target>发丝|头发)")
LOCAL_SMALL_OBJECT = re.compile(r"(?:"+HELD_SMALL_RELATION.pattern+r"|"+PHONE_USE+r"|"+BOOK_READING+r")")

# Manner modifies how an affirmative predicate is performed, not its
# physical category. Preserve the whole author slice in the field.
_MANNER = re.compile(r"(?:安静地?|静静地?|自然地?|从容地?|缓缓地?|慢慢地?|轻轻地?|平静地?)")


def manner_core(text: str) -> str:
    # Exclusive actor requirements retain their full literal value;
    # silhouette classification examines only the actual predicate.
    # 只要… is a different (potentially conditional) grammar.
    if requirement := re.match(r"^(?:只|仅)(?!要)", text):
        text = text[requirement.end():].lstrip()
    match = _MANNER.match(text)
    return text[match.end():] if match else text


# Open noun boundary: morphological place endings and relative positions,
# not a list of registered places or atlas assets. Require a locative verb
# and never turn represented/uncertain text or an actor predicate into a
# physical setting. The caller retains unknown text after the exact span.
_LOCATION_PREFIX = re.compile(r"在|位于|于")
# A relative position is not a physical noun. Keep productive venue,
# structure, terrain and support head morphemes separate from relative
# suffixes; otherwise any abstract noun followed by 里/中 became a scene.
_LOCATION_HEAD = (
    r"(?:现场|市集|集市|门口|入口|出口|街口|路口|巷口|拐角|"
    r"间|场|馆|厅|店|市|园|台|站|桥|路|道|街|巷|门|廊|梯|阶|岸|湾|港|村|镇|楼|厂|坊|铺|舍|房|屋|坞|亭|处|中心|"
    r"室|棚|仓|库|局|哨|窑|堡|殿|庙|宫|塔|阁|庭|宅|苑|寺|"
    r"平台|大厅|码头|甲板|栏杆|扶手|墙面|门框|通道|街区|山顶|山脊|河谷|山谷|河滩|江滩|海滩|滩|溪流|溪|岭|峰|径|坡|院|洞|端|"
    r"岛|池|海|湖|河|江|山|谷|林|堤|坝|家|车厢|草坪|草地|空地|地面)"
)
_LOCATION_RELATIVE = r"(?:附近|门口|入口|出口|尽头|旁边|外面|里面|中央|中间|一边|一侧|另一边|另一侧|脚下|上|里|内|外|旁|边|前|后|中|下)"
# Local supports can license a location relation only with a relative
# endpoint; a bare object head inside 桌布/窗帘 must never extend a venue.
_LOCATION_SUPPORT_HEAD=r"(?:树|船|墙|窗|桌|椅|凳|床|柜|盆|帘)"
_LOCATION_END = re.compile(r"(?:"+_LOCATION_HEAD+"(?:"+_LOCATION_RELATIVE+")?|"+_LOCATION_SUPPORT_HEAD+_LOCATION_RELATIVE+r")$")
_PROGRESSIVE_LOCATION = re.compile(r"等待|等候|考虑|思考|想念|准备|正在|进行|讨论")

_LOCATION_TEXT = re.compile(r"[㐀-鿿A-Za-z0-9·・]{2,48}")
_OPEN_LOCATION = re.compile(r"(?:在|位于|于)[㐀-鿿A-Za-z0-9·・]{2,48}")
_LOCATION_NONPLACE = re.compile(
    r"画作|图案|照片|海报|屏幕|文字|倒影|画像|画面|画内|画外|构图|镜头|相机|不知道|不明|未知|某种|某处|某地|某个地方|随便|什么|"
    r"看向|望向|看着|注视|看书|看手机|微笑|浅笑|大笑|回头|回眸|回望|转头|"
    r"迈步|漫步|行走|步行|站着|坐着|坐在|站在|蹲在|躺在|停在|走进|走出|步入|穿着|身穿|拿着|手持|"
    r"照亮|照射|投射|拍摄|拍照|对焦|安静|静静|从容|缓缓|慢慢|轻轻|"
    r"不要|没有|不是|禁止|或者|还是|而且|以及|然后|并且"
)


# Directional operators describe a relation after a noun phrase. A bare
# directional endpoint (向后、往左边) is not the place's terminal noun. Keep
# proper names such as 向阳村 and a genuine following place noun intact.
_RELATIVE_DIRECTION = re.compile(r"(?:向|朝|往)(?:画面|镜头)?(?:左|右|前|后|上|下)(?:侧|边|方)?")
# Local actor regions can be support/contact or optical receivers; bare
# place endings such as 上、下、边 must not turn them into a setting.
_LOCAL_SUPPORT_PREFIX = re.compile(
    r"(?:(?:自己|自身|本人|她|他|人物)(?:的)?)?"
    r"(?:[左右双两](?:手|脚|膝|腿|臂|肩|眼)|脚尖|脚踝|膝盖|手掌|眼睛|身体|身边|身后|头顶|脚下)"
)
_BODY_REGION = re.compile(
    r"(?:(?:自己|自身|本人|她|他|人物|主体)(?:的)?)?"
    r"(?:[左右双两](?:手|脚|膝|腿|臂|肩|眼|颊|脸|耳)(?:部|掌|腕|踝|盖|尖|颊)?|"
    r"面部暗侧|脸部暗侧|脸颊|面部|脸部|脸|下巴|下颌|额头|鼻梁|嘴唇|眼睛|头发|发丝|发梢|"
    r"肩线|肩头|肩部|肩|颈部|手掌|脚尖|脚踝|膝盖|身体|躯干|身边|身后|头顶|脚下|背部|衣服|衣料|服装)"
)
_COLOR_ROLE = re.compile(r"(?:为|作为|用作|充当|担当)(?:主色(?:调)?|辅色|辅助色|强调色|点缀色|背景色)(?=[，,；;。]|但|且|而|并|同时|$)")
_OPTICAL_RESULT = re.compile(
    r"^(?:在|于)[^，,；;。]{1,30}?(?:上|处)(?:形成|留下|投下|出现|产生)"
    r"[^，,；;。]{0,24}(?:光斑|光带|亮斑|阴影|影子|投影|反光)(?:$|[，,；;。])"
)
_OPTICAL_PATH = re.compile(
    r"^(?:[^，,；;。]{0,16})?(?:主光|补光|轮廓光|背景光|环境光|反射光|反光|阳光|日光|窗光|灯光|天光|光线)"
    r"(?:[^，,；;。]{0,12})?(?:照亮|照射|穿过|透过|投在|落在|照在|照到|反射到)"
)


def _local_body_region(text: str) -> bool:
    if _LOCAL_SUPPORT_PREFIX.match(text):
        return True
    match = _BODY_REGION.match(text)
    if match is None:
        return False
    # A complete part or a relative part endpoint is a local region; a
    # compound physical venue (e.g. 脸谱馆) is not such an endpoint.
    tail = text[match.end():]
    return not tail or bool(re.match(r"(?:上|下|边|内|外|处|前|后|中|里)(?![场馆厅店市园台站桥路道街巷门廊])", tail))


def non_location_domain(text: str) -> str | None:
    """A conservative source-domain boundary, not a new fact extractor.

    Exact explicit receivers and color-role expressions can terminate a
    comma-list place field even when their detailed controls are unknown.
    The parser must retain their source in review rather than using a
    familiar environment noun to make the entire clause a setting.
    """
    view = visible_text(text).strip()
    if not view:
        return None
    if _OPTICAL_RESULT.search(view):
        return "light"
    if prefix := _LOCATION_PREFIX.match(view):
        if _local_body_region(view[prefix.end():]):
            return "body_region"
        # A genuine location may precede another unresolved predicate in
        # the same clause. Its exact noun boundary is checked separately;
        # do not erase that location merely because a later color or light
        # relation appears in the source.
        return None
    if _OPTICAL_PATH.search(view):
        return "light"
    if _COLOR_ROLE.search(view):
        return "palette"
    return None


def location_span_allowed(text: str, start: int, stop: int) -> bool:
    """Check original-coordinate noun endpoints across open and known paths."""
    if not 0 <= start < stop <= len(text):
        return False
    if _local_body_region(text[start:]):
        return False
    value = text[start:stop]
    # A place noun head can also be a morpheme of a physical predicate.
    # Inspect its complete original token before accepting a clipped place.
    # Do not cut a genuine station name or a following nominal compound.
    from .body_vocabulary import STATIC_POSE_TOKEN
    for action in STATIC_POSE_TOKEN.finditer(text,start):
        if action.start()>=stop:
            break
        tail=text[action.end():]
        if re.match(r"(?:$|[，,。；;！？!?\s]|之后|以后|后|随后|然后|再|同时|并|且)",tail):
            return False
    # A productive head can also be the first morpheme of a represented
    # carrier (for example 海 in 海报). The original token, not a clipped
    # prefix, determines whether this is a physical location.
    if any(hit.start() < stop < hit.end() for hit in _EMBEDDED.finditer(text,start)):
        return False
    # A theme attached directly to a represented carrier names the depicted
    # site, not the live setting, even if the prefix is a real venue noun.
    if re.match(r"(?:主题|题材|风格)(?:"+_EMBEDDED.pattern+r")",text[stop:]):
        return False
    # A directional operator without a following physical noun inside the
    # proposed span cannot belong to the setting. The verb/unknown tail is
    # left to actor parsing or confirmation, including unregistered verbs.
    for direction in _RELATIVE_DIRECTION.finditer(value):
        if direction.start() and direction.end() == len(value):
            return False
        if direction.start():
            suffix = value[direction.end():]
            if suffix and not _LOCATION_END.fullmatch(suffix):
                return False
    return True


def open_location_body(text: str, start: int, end: int | None = None) -> re.Match | None:
    """Physical noun phrase at a boundary already proved by the caller.

    Shared by ordinary locatives and actor-position/motion relations. Do
    not synthesize a leading 在 or lose the original interval. A body-part
    contact is not a setting; suffix text without a noun endpoint stays
    outside this witness.
    """
    limit = len(text) if end is None else min(end, len(text))
    remaining = text[start:limit]
    # 在 may denote progressive aspect. A verb stem plus a room head
    # is a genuine locative only at a complete noun/actor boundary (准备室
    # or 讨论室), not a clipped progressive phrase such as 讨论室内构图.
    if _PROGRESSIVE_LOCATION.match(remaining):
        room=re.match(r"(?:准备|讨论)室(?:"+_LOCATION_RELATIVE+r")?",remaining)
        if (not room or (room.end()!=len(remaining)
                         and not actor_predicate(text,start+room.end(),"locative-boundary"))):
            return None
    if _local_body_region(remaining):
        return None
    longest = None
    for stop in range(min(limit, start + 48), start + 1, -1):
        candidate = _LOCATION_TEXT.fullmatch(text, start, stop)
        if not candidate or not _LOCATION_END.search(candidate.group()) or not location_span_allowed(text,start,stop):
            continue
        value = candidate.group()
        if _LOCATION_NONPLACE.search(value) or re.search(_HAND_WORD, value):
            continue
        if text[stop:stop+1] == "着":  # do not split a verb from aspect marker
            continue
        if re.fullmatch(r"(?:[冷暖柔强弱明亮]*)(?:光线|阳光|日光|灯光|月光|自然光|反射光|阴影|光影|风雨|风|雨|雪|雾|雨雾|晨雾)(?:中|下|里|内)", value):
            continue
        if longest is None:
            longest = candidate
        # Reuse the exact affirmative actor predicate boundary; do not use
        # semantic predictions or an arbitrary verb vocabulary as location.
        if end is None and stop < limit and actor_predicate(text, stop, "locative-boundary"):
            return candidate
    return longest


def open_locative(text: str, start: int = 0) -> re.Match | None:
    """An exact, affirmative place span at a proven actor/statement boundary."""
    prefix = _LOCATION_PREFIX.match(text, start)
    if prefix and not non_location_domain(text[start:]) and (body := open_location_body(text, prefix.end())):
        return _OPEN_LOCATION.fullmatch(text, start, body.end())
    return None

# A shared bounded general-walking predicate: it establishes locomotion,
# not a named footfall, contact side or phase.
WAIT_ACTIVITY = r"(?:正在|正)?(?:(?:等候|等待)(?:列车|火车|动车|高铁|地铁|公交车|公共汽车|巴士|班车|电车)(?:进站|到站|到来)?|候车|等车)"
WALK_ACTIVITY = r"(?:沿(?:着)?(?:墙面|墙|栏杆|河岸|海岸|小路|道路)(?:行走|漫步|步行)|漫步|步行|走路|行走|散步|前行|快走|(?:缓步|快步)(?:走着|行走|前行|向前)?|(?:还在|正在|正)?向前迈步|(?:走过|走在|经过)(?:平台|楼梯平台|长廊|走廊|通道|街道|小路|石桥))"


def walking_atom(text):
    core = manner_core(text) if isinstance(text,str) else ""
    if not re.fullmatch(WALK_ACTIVITY,core):
        return None
    if re.fullmatch(r"沿(?:着)?(?:墙面|墙)(?:行走|漫步|步行)",core):
        return "walk_along_wall"
    if core.startswith(("快走","快步")):
        return "fast_walk"
    if core=="前行" or core.endswith(("向前迈步","向前")):
        return "walk_forward"
    return "walk"


# Current literal support: an explicit foot and either an unambiguous contact
# verb or a concrete support surface. The relational contact is not a new
# setting, and contact with another limb is NOT proof of ground contact.
_FOOT_KEYS = {"左脚":"left", "左足":"left", "右脚":"right", "右足":"right",
              "双脚":"both", "两脚":"both", "前脚":"front", "后脚":"rear",
              "单脚":"one", "一脚":"one", "脚尖":"toe", "脚掌":"sole",
              "前脚掌":"forefoot", "后脚掌":"hindfoot"}
# Compose the explicitly named side and contact part rather than discarding
# either. Both 左脚脚尖 and 左脚尖 describe a left toe, not an unspecified foot.
for _side, _canonical_side in (("左", "left"), ("右", "right")):
    for _part, _canonical_part in (("脚尖", "toe"), ("脚掌", "sole"),
                                    ("前脚掌", "forefoot"), ("后脚掌", "hindfoot")):
        for _noun in (_side + _part, _side + "脚" + _part):
            _FOOT_KEYS[_noun] = _canonical_side + "_" + _canonical_part
FOOT_SUBJECT = r"(?:" + "|".join(sorted(_FOOT_KEYS, key=len, reverse=True)) + r")"
_SUPPORT_ACTOR = r"(?:(?:她|他|人物|主体)(?:的)?)?"
_FOOT_MANNER = r"(?:仍|已经|已|刚刚|刚|稳稳地?|牢牢地?|轻轻地?)?"
_SUPPORT_SURFACE = (r"(?:较?[高低](?:(?:一|两|二|三|[1-9]\d*)级)?|上一级|下一级|同一级)?"
                    r"(?P<surface>石阶|台阶|楼梯|踏板|地面|平台|地板)(?:上|处)?")
GROUND_FOOT_CONTACT = re.compile(
    _SUPPORT_ACTOR + r"(?P<foot>" + FOOT_SUBJECT + r")" + _FOOT_MANNER +
    r"(?:(?:贴地|接地|触地|着地|踩地|落地)|"
    r"(?:在|落在|踩在|踏在|放在|支撑在|着地于|压在|踩实|踏实|踩稳|踏稳)" + _SUPPORT_SURFACE + r")")
LIMB_FOOT_CONTACT = re.compile(
    _SUPPORT_ACTOR + r"(?P<foot_side>左|右)(?:脚|足)" + _FOOT_MANNER +
    r"(?:搭在|搁在|靠在)(?:自己(?:的)?)?(?!(?P=foot_side))(?P<ankle_side>左|右)(?:脚|足)?(?:脚踝|踝|足踝)(?:上|处)?")
HAND_KNEE_CONTACT = re.compile(
    _SUPPORT_ACTOR + r"(?P<hand>左手|右手|双手|两手)(?:轻轻地?|稳稳地?|自然地?)?"
    r"(?P<verb>叠放在|放在|搭在|搁在|撑在|撑着|扶着|按在|按着)"
    r"(?:自己(?:的)?)?(?P<knee>左|右|双|两)?膝(?:盖)?(?:上|处)?")

# A canonical atom retains only the independently established endpoints.
# Relative height, verb manner and action phase remain in the literal source.
_SURFACE_KEYS = {"地面":"ground", "地板":"floor", "石阶":"step", "台阶":"step",
                 "楼梯":"stairs", "踏板":"tread", "平台":"platform"}
_SIDE_KEY = {"左":"left", "右":"right", "双":"both", "两":"both"}


def foot_support_atom(text):
    if not isinstance(text, str):
        return None
    if match := GROUND_FOOT_CONTACT.fullmatch(text):
        return {"foot":_FOOT_KEYS[match["foot"]],
                "surface":_SURFACE_KEYS[match["surface"]] if match["surface"] else "ground"}
    if match := LIMB_FOOT_CONTACT.fullmatch(text):
        return {"foot":_SIDE_KEY[match["foot_side"]],
                "surface":_SIDE_KEY[match["ankle_side"]] + "_ankle"}
    return None


def valid_foot_support_atom(atom):
    if not isinstance(atom, dict) or set(atom) != {"foot", "surface"}:
        return False
    foot, surface = atom["foot"], atom["surface"]
    if not isinstance(foot, str) or not isinstance(surface, str):
        return False
    if surface in _SURFACE_KEYS.values():
        return foot in _FOOT_KEYS.values()
    # An ankle-to-foot relationship is not interchangeable with a floor.
    return (foot, surface) in (("left","right_ankle"), ("right","left_ankle"))


BODY_KNEE_TARGETS = ("left_knee","right_knee","both_knees","knee")


def hand_knee_atom(text):
    if not isinstance(text,str) or not (match := HAND_KNEE_CONTACT.fullmatch(text)):
        return None
    target = {"左":"left_knee","右":"right_knee","双":"both_knees",
              "两":"both_knees",None:"knee"}[match["knee"]]
    atom = {"hand":_SIDE_KEY[match["hand"][0]], "object":target}
    if match["verb"] in ("撑在", "撑着", "扶着"):
        atom["contact"] = "support"
    # Resting/positioning the hand does not establish force or weight.
    return atom

# Distinguish local articulation, a relative shoulder line and a directional
# weight transfer from a whole-body pose. They can accompany an existing seat
# or gait without replacing it, and the two horizontal weight axes coexist.
LOCAL_ARM_REST = re.compile(_SUPPORT_ACTOR +
    r"(?:双臂|两臂|手臂|左臂|右臂|(?:左|右|双|两)手臂)"
    r"(?:自然地?|放松地?|轻轻地?)?(?:垂落|下垂|垂下|垂在身体两侧)")
LOCAL_KNEE_FLEX = re.compile(_SUPPORT_ACTOR +
    r"(?:左|右|双|两)膝(?:盖)?(?:自然地?|轻轻地?|微微地?|略微地?|稍微地?)?"
    r"(?:弯曲|屈曲|屈着|弯着)")
LOCAL_SHOULDER_LINE = re.compile(_SUPPORT_ACTOR +
    r"(?P<side>左|右)肩(?:膀)?(?:稍微|略微|微微|稍|略|微)?(?P<state>偏低|较低|低|降低)")
LOCAL_WEIGHT_DIRECTION = re.compile(_SUPPORT_ACTOR +
    r"(?:身体)?重心(?:轻微|略微|稍微|缓缓)?(?:移|转移|偏)?(?:向|朝)(?P<direction>前|后|左|右)"
    r"(?:方|侧)?(?:移动|转移|偏移)?")
# Bearing weight is a body-balance relationship; it does not assert a named
# surface or turn the other foot's contact point into a load-bearing foot.
# Local grounded leaning does not imply a hand contact or an invented
# setting. A compound physical venue is handled by the actor/location parser.
STRUCTURAL_SUPPORTS = r"(?:栏杆|扶手|墙面|墙|门框|立柱|柱子)"
LEAN_SUPPORT = re.compile(r"(?:靠在|倚靠在|斜靠在)"+STRUCTURAL_SUPPORTS+r"(?:上|旁|处)")
CHAIR_BACK_LEAN = re.compile(r"(?:靠在|倚靠在|斜靠在)(?:椅背|椅子靠背)上")

def chair_book_activity(text):
    """A physical back support and an independent fine-motor predicate."""
    if isinstance(text,str) and (lean:=CHAIR_BACK_LEAN.match(text)) and BOOK_PAGE_TURN.fullmatch(text,lean.end()):
        return lean.span(),(lean.end(),len(text))
    return None
HAND_SUPPORT_EXCLUSION = re.compile(
    r"(?P<hand>双手|两手|左手|右手)(?:未|没有|不|不要|别|禁止)(?:扶着|扶|撑着|撑|支撑)"
    r"(?P<target>栏杆|扶手|墙面|墙)")
LOCAL_LEG_LOAD = re.compile(_SUPPORT_ACTOR +
    r"(?:(?P<load>(?:重量|体重|身体重量)(?:主要)?由)|(?:身体)?重心(?:落在?|在|压在?))"
    r"(?P<side>左|右)腿(?(load)(?:承担|承托|支撑)|(?:上)?)")
LOCAL_LEG_FLEX = re.compile(_SUPPORT_ACTOR +
    r"(?P<side>左|右)腿(?P<relaxed>放松(?:地)?)?(?:轻微|微微|微|稍微|稍)?(?:屈曲|屈|弯曲|弯着)")

def leg_flex_atom(text):
    if isinstance(text,str) and (match:=LOCAL_LEG_FLEX.fullmatch(text)):
        return ("left" if match["side"]=="左" else "right")+"_leg_"+("relaxed_bent" if match["relaxed"] else "bent")
    return None

LOCAL_FOOT_LOAD = re.compile(_SUPPORT_ACTOR + r"(?:左|右|双|两|前|后)(?:脚|足)" + _FOOT_MANNER + r"(?:主要)?承重")
_LOCAL_BODY_STATES = (("pose", LOCAL_ARM_REST), ("footwork", LOCAL_KNEE_FLEX),
                      ("body_balance", LOCAL_SHOULDER_LINE), ("body_balance", LOCAL_WEIGHT_DIRECTION),
                      ("body_balance", LOCAL_FOOT_LOAD), ("body_balance", LOCAL_LEG_LOAD),
                      ("footwork", LOCAL_LEG_FLEX))


def local_body_state_axis(text):
    return next((axis for axis, pattern in _LOCAL_BODY_STATES if pattern.fullmatch(text)),None)


def balance_direction_atom(text):
    if match := LOCAL_SHOULDER_LINE.fullmatch(text):
        # A movement of one shoulder ("降低") alone need not establish
        # which shoulder is lower at the end of that movement.
        if match["state"] != "降低":
            return "shoulder_line", _SIDE_KEY[match["side"]]
    if match:=LOCAL_LEG_LOAD.fullmatch(text):
        return "support_leg",("left_leg" if match["side"]=="左" else "right_leg")
    if match := LOCAL_WEIGHT_DIRECTION.fullmatch(text):
        direction = match["direction"]
        return ("weight_depth" if direction in "前后" else "weight_lateral",
                {"前":"forward","后":"backward","左":"left","右":"right"}[direction])
    return None


# Head-turn vocabulary for conservative proposal vetoes. This is not a new
# affirmative pose parser: it just recognizes both argument orders of an
# explicit head/face movement instruction, including "头部不要转动".
# The physical noun is required for the longer verbs: turning a camera,
# light or other scene object is independent of the person's head.
_HEAD_ROTATION_VERB = r"(?:转动|转过|旋转|扭转|扭动|偏转|轻转|微转)"
_HEAD_ROTATION_NOUN = r"(?:头部|脸部|脑袋|头(?![盔顶发饰巾像套])|脸(?!谱))"
_HEAD_ROTATION_MODIFIER = (r"(?:不(?:要|许|得|能|可以?|应|必)?|禁止|避免|别|勿|无需)?"
                           r"(?:轻轻|微微|稍微|略微|轻微|轻|微|略|稍)?")
HEAD_ORIENTATION_CUE = (
    r"(?:回头|回眸|回望|转头|扭头|偏头|侧头|侧脸|侧过脸|"
    + _HEAD_ROTATION_VERB + r"(?:一下|一点|少许)?" + _HEAD_ROTATION_NOUN
    + r"|(?:(?<!\w)|(?:人物|主体|女生|女性|女子|她|他)(?:的)?|让|把)"
    + _HEAD_ROTATION_NOUN + _HEAD_ROTATION_MODIFIER + r"(?:" + _HEAD_ROTATION_VERB + r"|转向|转|扭))"
)

# The same finite target vocabulary serves parsing, exact projection and
# goal/field conflict checks. A landing predicate needs an explicit gaze
# noun: "落在窗外" alone could describe light, fabric or an object.
GAZE_LOCATION_TARGETS = ("左上方","右上方","左下方","右下方","镜头","相机","窗外","远方","远处",
                         "前方","左侧","右侧","左边","右边","左方","右方","上方","下方",
                         "海面","海水","天空")
_GAZE_LOCATION_TARGET = "|".join(GAZE_LOCATION_TARGETS)
# A current movement phase can introduce a gaze change, not a new actor
# or an independent scene. Retain the full phase and concrete gaze target.
PATH_GAZE_PHASE = re.compile(
    r"(?P<phase>(?:走到|行至|来到)(?:转角|拐角|路口|门口|楼梯平台)(?:的时候|时)(?:抬眼|抬起目光))"
    r"(?P<gaze>(?:望向|看向|注视)(?:另一侧的|左侧的|右侧的|前方的)?(?:廊柱|立柱|柱子|拱门|门廊|楼梯|窗户|窗外|远处|海面|天空))")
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
_DIRECTIONAL_GAZE_NEG = r"(?:不要|禁止|绝不|不|勿|别)"
_DIRECTIONAL_GAZE_POLARITY = re.compile(
    r"(?P<pre>" + _DIRECTIONAL_GAZE_NEG + r")?" + _DIRECTIONAL_GAZE_NOUN
    + r"(?P<inner>" + _DIRECTIONAL_GAZE_NEG + r")?" + _DIRECTIONAL_GAZE_PREDICATE
)
GAZE_LANDING_CLAUSE = (r"(?:(?:视线|目光)(?:落在|落向|停在)(?:画外)?(?:"
                       + _GAZE_LOCATION_TARGET + r")|" + _DIRECTIONAL_GAZE.pattern.replace("(?P<side>", "(?:") + r")")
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


def gaze_landing_target(value):
    if isinstance(value,str) and (direction := _DIRECTIONAL_GAZE.fullmatch(value)):
        return _DIRECTIONAL_GAZE_SIDES[direction["side"]]
    if isinstance(value,str) and (match := _GAZE_LANDING.fullmatch(value)):
        target = match["target"]
        if target in ("镜头","相机"):
            return None if match["outside"] else "camera:lens"
        return _OFFSCREEN_TARGETS.get(target,target) if match["outside"] else target
    return None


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


from .mouth_vocabulary import MOUTH_LITERAL_PATTERN

# A deliberately bounded proposition lexicon, distinct from broad cue search.
# Each successful match owns a whole predicate, not all words around it.
_PREDICATES = (
    *_LOCAL_BODY_STATES,
    ("pose",LEAN_SUPPORT),
    ("pose",CHAIR_BACK_LEAN),
    ("hand_gesture", HAND_KNEE_CONTACT),
    ("hand_gesture", HAIR_ADJUST),
    ("action", PLANT_CARE_ACTIVITY),
    ("footwork", GROUND_FOOT_CONTACT),
    ("footwork", LIMB_FOOT_CONTACT),
    ("hand_gesture", SHORT_HANDHELD),
    ("hand_gesture", HELD_SMALL_RELATION),
    ("action", re.compile(PHONE_USE+r"|"+BOOK_READING)),
    # An exact reading predicate without an object does not prove a book,
    # phone, or page contact. Preserve the behaviour only.
    ("action", re.compile(r"阅读")),
    ("action", re.compile(WALK_ACTIVITY)),
    # A waiting predicate establishes the current activity, not that a
    # vehicle is already visible, that the person is moving or touching it.
    # Keep an opaque/abstract waiting target out of this finite contract.
    ("action", re.compile(WAIT_ACTIVITY)),
    ("head_pose", re.compile(r"侧脸|侧过脸|(?:头部?|脸部?)(?:朝向?|转向)(?:左|右)(?:边|侧)?")),
    ("mouth_expression", MOUTH_LITERAL_PATTERN),
    ("gaze", re.compile(GAZE_LANDING_CLAUSE)),
    ("gaze", re.compile(r"望向(?:海面|海水|远方|远处|窗外|天空|前方|左侧|右侧|左边|右边|左方|右方)")),
)


@dataclass(frozen=True)
class ActorPredicate:
    owner: str
    axis: str
    text: str
    start: int
    end: int
    polarity: str


def actor_predicate(clause: str, start: int, owner: str) -> ActorPredicate | None:
    """One exact owner-bound affirmative literal; no guessed predicate suffix.

    The caller has established a unique physical actor and place/predicate
    boundary. Quotes, local questions and negation never become a positive
    field. The returned source slice is also the parser's receipt phrase.
    """
    tail = clause[start:]
    core = manner_core(tail)
    from .body_vocabulary import static_pose_literal
    if static_pose_literal(core):
        for span in scoped_matches(clause,re.compile(re.escape(tail)),physical_owner=True):
            if span.start==start and span.end==len(clause) and span.state=="affirmed":
                return ActorPredicate(owner,"pose",tail,start,len(clause),"affirmed")
    # Known manner + a physically meaningful base (including an ordinary
    # standing/reading predicate, without guessing hand contact).
    if core != tail:
        simple = (("pose", STATIC_SEATED),
                  ("action", re.compile(r"迈步|跨步|看书|" + WALK_ACTIVITY)),
                  ("head_pose", re.compile(r"回头|回眸|回望|转头")),
                  ("expression", re.compile(r"微笑|浅笑|大笑")))
        for axis, pattern in (*_PREDICATES, *simple):
            if pattern.fullmatch(core):
                spans = scoped_matches(clause, re.compile(re.escape(tail)), physical_owner=True)
                if any(span.start == start and span.end == len(clause) and span.state == "affirmed" for span in spans):
                    return ActorPredicate(owner, axis, tail, start, len(clause), "affirmed")
    for axis, pattern in _PREDICATES:
        if pattern.fullmatch(tail):
            for span in scoped_matches(clause, pattern, physical_owner=True):
                if span.start == start and span.end == len(clause) and span.state == "affirmed":
                    return ActorPredicate(owner, axis, span.text, start, span.end, span.state)
    return None


# A whole standalone, explicitly optical residual is disjoint from local
# hand/foot/body capture evidence. Everything else remains conservative.
# Do not classify an arbitrary sentence merely containing "光".
_DISJOINT_LIGHT = re.compile(r"(?:斜射|直射|漫射|散射)(?:阳光|日光)(?:穿过(?:立柱|窗户|窗框|树叶))?")


@dataclass(frozen=True)
class ResidualEvidence:
    text: str
    owner: str | None
    axis: str
    state: str
    span: tuple[int, int] | None


def residual_scope(question: dict) -> ResidualEvidence:
    """Derive an internal axis witness from an exact standalone source slice.

    Unknown residuals still require confirmation. Assigning a domain is not
    a new physical fact and does not authorize a default in that domain.
    """
    text = question.get("text")
    if not isinstance(text, str):
        return ResidualEvidence("", None, "unknown", "unknown", None)
    span = question.get("span")
    if (question.get("path") == "request" and not question.get("blocking")
            and question.get("clause") == text and span == [0, len(text)]
            and _DISJOINT_LIGHT.fullmatch(text)):
        return ResidualEvidence(text, "frame", "light", "unknown", (0, len(text)))
    return ResidualEvidence(text, None, "unknown", "unknown", None)


def residual_blocks_local_capture(questions: list[dict]) -> bool:
    return any(residual_scope(q).axis != "light" for q in questions)


@dataclass(frozen=True)
class AuthorSpan:
    text: str
    start: int
    end: int
    state: str


@dataclass(frozen=True, slots=True)
class SourceSlice:
    """Internal lexical slice; each current character retains its original offset."""

    text: str
    offsets: tuple[int, ...]

    @classmethod
    def from_text(cls, text: str, start: int = 0) -> SourceSlice:
        return cls(text, tuple(range(start, start + len(text))))

    def cut(self, start: int = 0, end: int | None = None) -> SourceSlice:
        return SourceSlice(self.text[start:end], self.offsets[start:end])

    def strip(self, chars: str | None = None) -> SourceSlice:
        start = len(self.text) - len(self.text.lstrip(chars))
        return self.cut(start, len(self.text.rstrip(chars)))

    def without(self, excluded: list[tuple[int, int]]) -> SourceSlice:
        parts = []
        start = 0
        for a, b in excluded:
            parts.append(self.cut(start, a))
            start = b
        parts.append(self.cut(start))
        return SourceSlice("".join(p.text for p in parts),
                            tuple(i for p in parts for i in p.offsets))

    def locate(self, phrase: str, *, bounds: tuple[int, int] | None = None) -> tuple[int, int] | None:
        # A parser rule must establish one occurrence within its own clause.
        # No "first match" or global phrase lookup for indistinguishable hits.
        if bounds is not None:
            a, b = bounds
            return bounds if 0 <= a < b <= len(self.text) and self.text[a:b] == phrase else None
        if not phrase:
            return None
        start = self.text.find(phrase)
        return (start, start + len(phrase)) if start >= 0 and self.text.find(phrase,start + 1) < 0 else None

    def witness(self, bounds: tuple[int, int], state: str = "affirmed") -> AuthorSpan | None:
        a, b = bounds
        if not 0 <= a < b <= len(self.text):
            return None
        start, end = self.offsets[a], self.offsets[b - 1] + 1
        # A deleted negation/normalization must not be presented as a
        # contiguous source phrase. Its independently bound parts can still
        # have exact witnesses.
        if end - start != b - a:
            return None
        return AuthorSpan(self.text[a:b], start, end, state)

    def runs(self, bounds: tuple[int, int], state: str = "affirmed") -> list[AuthorSpan]:
        a,b = bounds
        rows = []
        start = a
        for end in range(a + 1, b + 1):
            if end == b or self.offsets[end] != self.offsets[end - 1] + 1:
                if witness := self.witness((start,end),state):
                    rows.append(witness)
                start = end
        return rows


@dataclass(frozen=True)
class AuthorAtom:
    """Typed evidence emitted at the owning parser decision, not a default."""
    path: str | None
    axis: str
    canonical: object
    witness: AuthorSpan
    object_role: str | None = None
    target: AuthorSpan | None = None
    # Unbound source-local entity mention. Never infer a scene subject ID
    # from source order or use this field to create a scene person.
    entity: AuthorSpan | None = None
    scope_owner: str | None = None
    # A superseded assertion is retained for source audit, never admitted
    # to current scene fields or converted into a negative instruction.
    modality: str = "asserted"
    condition: AuthorSpan | None = None
    branch: str | None = None
    condition_scope: AuthorSpan | None = None
    # An alternative has no asserted condition or chosen branch. Keep its
    # exact disjunction separate from if/then/else evidence.
    choice_scope: AuthorSpan | None = None
    choice_connector: AuthorSpan | None = None
    target_entity: AuthorSpan | None = None


# Exact input slices repeatedly pass through several independent validators.
# Cache exact lexical scans and pure physical scene evidence within one
# operation. No mutable scene, actor interpretation or validation outcome.
# Bound both entries and input size; derived results are privately copied.
_LEXICAL_LIMIT = 512
_LEXICAL_TEXT_LIMIT = 4096


@dataclass
class _LexicalWork:
    owner: Thread
    active: bool = True
    visible: dict[str, str] = field(default_factory=dict)
    clauses: dict[str, tuple[tuple[int, str, bool], ...]] = field(default_factory=dict)
    source_analysis: dict[tuple, object] = field(default_factory=dict)
    intent_clauses: dict[tuple[str, frozenset[int]], tuple[SourceSlice, ...]] = field(default_factory=dict)


_lexical_work: ContextVar[_LexicalWork | None] = ContextVar("lexical_work", default=None)


@contextmanager
def lexical_work_scope() -> Iterator[None]:
    """Reuse exact text scans, including nested compile calls, until return."""
    scope = _lexical_work.get()
    owner = current_thread()
    if scope is not None and scope.active and scope.owner is owner:
        yield
        return
    # Python 3.14 permits explicit context propagation into other threads.
    # A propagated context must not share its originating mutable cache.
    work = _LexicalWork(owner)
    token = _lexical_work.set(work)
    try:
        yield
    finally:
        # A copied Context can outlive this request; reset alone would leave
        # its snapshot pointing at the old author text and cache.
        work.active = False
        work.visible.clear()
        work.clauses.clear()
        work.source_analysis.clear()
        work.intent_clauses.clear()
        _lexical_work.reset(token)


def _current_work(text: str) -> _LexicalWork | None:
    scope = _lexical_work.get()
    # Preserve behavior for unusual str subclasses and oversized author text.
    if (scope is None or not scope.active or scope.owner is not current_thread()
            or type(text) is not str or len(text) > _LEXICAL_TEXT_LIMIT):
        return None
    return scope


def memoized_source_analysis(key: tuple, derive):
    """Reuse only a pure bounded source analysis within its owning request.

    Callers own the complete dependency key. Neither a scene object nor a
    validation result is a suitable key/value. Context copies cannot retain
    request data after return, and returned dictionaries are never shared.
    """
    scope=_current_work("")
    if (scope is None or any(type(item) not in (str,bool,type(None)) for item in key)
            or sum(len(item) for item in key if isinstance(item,str))>_LEXICAL_TEXT_LIMIT*2):
        return derive()
    from copy import deepcopy
    cache=scope.source_analysis
    if key in cache:
        return deepcopy(cache[key])
    result=derive()
    if len(cache)<64:
        cache[key]=deepcopy(result)
    return result



def memoized_intent_clauses(
        text: str, routed_starts: frozenset[int],
        derive: Callable[[], list[SourceSlice]]) -> list[SourceSlice]:
    """Reuse pure exact source partitions, including the routing dependency.

    Slices and their offsets are immutable. Consumers receive a fresh list;
    no actor attribution, extracted fact, field, or validation is cached.
    Nonstandard, oversized, or excessive keys retain uncached behavior.
    """
    scope = _current_work(text)
    if (scope is None or type(routed_starts) is not frozenset
            or len(routed_starts) > 128
            or any(type(i) is not int or not 0 <= i < len(text) for i in routed_starts)):
        return derive()
    key = (text, routed_starts)
    cache = scope.intent_clauses
    if key in cache:
        return list(cache[key])
    result = derive()
    if len(cache) < min(64, _LEXICAL_LIMIT):
        cache[key] = tuple(result)
    return result


def visible_text(text: object) -> str:
    if not isinstance(text, str):
        return ""
    scope = _current_work(text)
    cache = None if scope is None else scope.visible
    if cache is not None and text in cache:
        return cache[text]
    visible = dict(_unquoted_characters(text))
    result = "".join(visible.get(i, " ") for i in range(len(text)))
    if cache is not None and len(cache) < _LEXICAL_LIMIT:
        cache[text] = result
    return result


# A condition/epistemic statement is not an affirmative or negative
# declaration.  Only explicit grammatical markers establish modality; a
# quoted occurrence cannot introduce a new scope.
_CONDITION = re.compile(r"如果|假如|倘若|假设|若是")
_CONDITION_OPEN = re.compile(r"^(?:要是|若有)")
# 单字「若」既能引出条件，也能组成比况式状态词。「若X若Y」
# 的四字复叠与「若有所X」的状态短语不应由开头两字断为条件。
# 后者单独使用仍可能是未完成的条件，只有明确视觉描述字段、
# 或后接状态修饰标记时才具有可信的比况/描写归属。
_WEAK_IF = re.compile(r"(?:^|(?<=她)|(?<=他)|(?<=人物)|(?<=主体))若")
_COMPARATIVE_REPEAT = re.compile(r"^若[㐀-鿿]若[㐀-鿿](?=$|[的地般似且而但却并，,；;。！？!?\s])")
_COMPARATIVE_STATE = re.compile(r"^若有所[㐀-鿿](?=$|[的地般似且而但却并，,；;。！？!?\s])")
_DESCRIPTIVE_SUFFIX = re.compile(r"[的地般似]")

# Result connectives cannot be a syllable of a lexical noun ("便利店",
# "原则") or the intensifier in "那么冷". 那么 is evidence only after
# a comma, when it introduces the consequent rather than modifies a word.
_CONSEQUENT = r"(?:就(?!近|地|是|位|绪)|(?<!原|规|准|法)则|(?<!方|随)便(?!利|宜|捷|当|于|携)|(?<=[，,])那么)"
_CONSEQUENT_OPEN = r"(?:" + _CONSEQUENT + r"|那么)"
_EPISTEMIC = re.compile(r"^(?:不知道|不知晓|不清楚|不确定|尚不明确|未确定|有待确认)")
_MODAL_LABEL = re.compile(r"^\s*[一-龥A-Za-z_][一-龥A-Za-z_.0-9-]*\s*[:：]")
OPTIONAL_PREFIX = re.compile(r"^(?:可以|可选择|可考虑)")
REQUIREMENT_PREFIX = re.compile(r"^(?:只|仅)(?:要)?")
from .portrait_cues import NAMED_LIGHT
# Shared literal optical vocabulary: a complete light control may be a
# requirement or exclusion, never an inferred fixture or physical event.
LIGHT_CONTROL_CLAUSE = NAMED_LIGHT + r"|(?:柔和|柔软|明亮|温暖|冷色|暖色)?(?:自然光|柔光|侧逆光|逆光|侧光|顶光|轮廓光|散射光|暖光)"
_LIGHT_EXCLUSION = re.compile(r"(?:不要|不需要|不必|无需|无须|不用|禁止|避免|别|勿)(?:" + LIGHT_CONTROL_CLAUSE + r")")
# A contrastive directive is independent only at a comma boundary after a
# complete previous conditional; an inline contrast can remain its consequent.
_CONTRAST_EXCLUSION = re.compile(r"^\s*但(?:是)?\s*(?=不要|别|禁止|避免|不得|不许)")
_OPTIONAL_CONTRAST = re.compile(r"但(?:是)?\s*(?=可以|可选择|可考虑)")


def explicit_light_exclusion(text: str) -> bool:
    return bool(_LIGHT_EXCLUSION.fullmatch(text))


def _has_consequent(tail: str, continuation: str) -> bool:
    """A weak opening needs an overt consequential relation, not 若 alone."""
    return bool(re.match(r".+?"+_CONSEQUENT+r"\s*[^，,。；;！？!?\s]+",tail)
                or re.match(r"[，,]\s*"+_CONSEQUENT_OPEN+r"\s*[^，,。；;！？!?\s]+",continuation))


# Disjunction syntax is shared by local parsing and every consumer of
# author cues. A naked optional marker alone is not a choice; a repeated
# modal connector is a choice only with an explicitly modal first arm.
_CHOICE_PREFIX = r"(?:可以|可选择|可考虑|可能|也许|可|不确定(?:是否|该|要|是)?|尚未确定(?:是)?|未确定(?:是)?)"
_CHOICE_LINK = r"(?:或者|或是|抑或|还是|或(?!许)|也可(?:以|选择|考虑)?|也可能)"
_CHOICE_SUFFIX = r"(?:尚未决定|尚未确定|还没决定|未决定|未确定|不确定|待定|二选一|选其一)"
_CHOICE_EXCLUSION = re.compile(r"^(?:不要|不出现|不得|不许|禁止|避免|不添加|不额外|不新增|不需要|不必|无需|无须|不用|别|勿|没有|无人|无文字|无水印|不是|并非)")
_CHOICE_EPISTEMIC = re.compile(r"不确定|尚未确定|尚未决定|未决定|未确定|没决定|没有定|没说清楚|待定")
_CHOICE_PAIR = re.compile(
    r"^\s*(?:[一-龥A-Za-z_][一-龥A-Za-z_.0-9-]*\s*[:：]\s*)?"
    r"(?P<prefix>"+_CHOICE_PREFIX+r")?\s*(?P<left>[^，,；;。！？!?\n]+?)\s*"
    r"(?:[，,]\s*)?(?P<connector>"+_CHOICE_LINK+r")\s*"
    r"(?:可以|可选择|可考虑|可能|可)?\s*(?P<right>[^，,；;。！？!?\n]+?)"
    r"\s*(?P<suffix>"+_CHOICE_SUFFIX+r")?\s*$")


def alternative_arms(text: str):
    """Return exact local spans for an unquoted two-arm visual choice.

    Syntax may establish uncertainty even where a branch's meaning is not
    yet supported by a typed domain. Nested alternatives, idiomatic 还是,
    and repeated lexical 或 are not promoted to a two-arm graph.
    """
    if (not isinstance(text,str) or not re.search(_CHOICE_LINK,text)
            or visible_text(text)!=text or _CONDITION.search(text) or _NEGATIVE_FIELD_LABEL.match(text)):
        return None
    match=_CHOICE_PAIR.fullmatch(text)
    if not match or any(not match[key].strip() or re.search(_CHOICE_LINK,match[key])
                        for key in ("left","right")):
        return None
    # "不要人影或倒影" excludes both, not a choice of which negation to
    # implement. Keep the existing scoped negative grammar authoritative.
    if not match["prefix"] and _CHOICE_EXCLUSION.match(match["left"]):
        return None
    connector=match["connector"]
    if connector.startswith("也") and not match["prefix"]:
        return None
    if connector=="还是" and not (match["prefix"] or match["suffix"] or _CHOICE_EPISTEMIC.search(text)):
        from .semantic_domains import conditional_actor_atoms
        if not all(conditional_actor_atoms(match[key]) for key in ("left","right")):
            return None
    return match


def clause_modality(text: str, *, continuation: str = "") -> str | None:
    """Recognize non-assertive scopes, not their unproven propositions."""
    value = visible_text(text).strip()
    described_axis = None
    if label := _MODAL_LABEL.match(value):
        from .field_labels import INTENT_LABELS
        key=label.group().strip().rstrip("：:").strip()
        described_axis=INTENT_LABELS.get(key)
        value = value[label.end():].lstrip()
    if _CONDITION.search(value):
        return "conditional"
    lexical_open = False
    if weak := _WEAK_IF.search(value):
        repeat = _COMPARATIVE_REPEAT.match(value)
        state = _COMPARATIVE_STATE.match(value)
        lexical = repeat or state
        # A syntactic modifier marker is positive proof of a comparison
        # or manner phrase. A later 就 in its target description is not
        # evidence that the lexical 若 introduced a protasis.
        if lexical and _DESCRIPTIVE_SUFFIX.match(value,lexical.end()):
            lexical_open = True
            # A later independent 若 clause is still hypothetical.
            if any(_has_consequent(value[m.end():],continuation)
                   for m in _WEAK_IF.finditer(value,lexical.end())):
                return "conditional"
        elif _has_consequent(value[weak.end():], continuation):
            return "conditional"
        else:
            # A complete lexical comparative does not establish a condition
            # merely because its first two characters equal 若有. Keep a free
            # ambiguous 若有所X protasis unsettled rather than guessing.
            lexical_open = bool(repeat or (state and described_axis in
                                ("expression","gaze_expression","mouth_expression","eyelids")))
    if not lexical_open and _CONDITION_OPEN.match(value):
        return "conditional"
    if only := re.search(r"只要", value):
        tail = value[only.end():].strip()
        # "只要侧光" is an exclusive visual requirement. "只要侧光，
        # 就…" has a protasis and consequent, even across the comma.
        if (re.search(r".+?" + _CONSEQUENT + r".+", tail)
                or re.match(r"[，,]\s*" + _CONSEQUENT_OPEN, continuation)
                or only.start() != 0
                or not re.fullmatch(LIGHT_CONTROL_CLAUSE, tail)):
            return "conditional"
    if alternative_arms(text):
        return "alternative"
    if _EPISTEMIC.match(value):
        return "epistemic"
    if OPTIONAL_PREFIX.match(value):
        return "optional"
    return None


def conditional_arms(text: str):
    """A finite explicit if/then/else relation, with original local spans.

    Arbitrary nested conditions, alternatives, and quoted predicates remain
    pending prose. The condition itself is not a claim about current weather.
    """
    if visible_text(text) != text or clause_modality(text) != "conditional":
        return None
    match=re.fullmatch(r"(?:如果|假如|倘若|若是|若|要是)(?P<condition>[^，,；;。！？!?]+?)[，,]?\s*(?:就|则|便|那么)"
                       r"(?P<then>[^，,；;。！？!?]+)(?:[，,]\s*否则(?P<else>[^，,；;。！？!?]+))?",text)
    if not match or any(clause_modality(match[k]) or re.search(r"否则|或者|还是",match[k])
                        for k in ("condition","then","else") if match[k]):
        return None
    return match


def independent_after_condition(previous: str, current: str) -> int | None:
    """Local source endpoint of a proven outer contrastive exclusion."""
    view = visible_text(previous)
    # A preceding protasis alone cannot establish a completed conditional.
    if not re.search(r".+?" + _CONSEQUENT + r"\s*[^，,。；;！？!?\s]+", view):
        return None
    if match := _CONTRAST_EXCLUSION.match(visible_text(current)):
        if clause_modality(current[match.end():]) is None:
            return match.end()
    return None


def scoped_clauses(text: object) -> list[tuple[int,str,bool]]:
    """Prepare exact unquoted clauses; retain conditional consequence scope."""
    if not isinstance(text, str):
        return []
    scope = _current_work(text)
    cache = None if scope is None else scope.clauses
    if cache is not None and text in cache:
        return list(cache[text])
    result = _scan_scoped_clauses(text)
    if cache is not None and len(cache) < _LEXICAL_LIMIT:
        cache[text] = tuple(result)
    return result


def _scan_scoped_clauses(text: str) -> list[tuple[int,str,bool]]:
    from .goal_claims import local_question
    view = visible_text(text)
    result = []
    conditional = None
    end = 0
    # Keep an explicit comma-spanning disjunction intact. Do not absorb
    # unrelated adjacent clauses or lexical commas into the choice.
    clauses=list(_BOUNDARY.finditer(view))
    scopes=[]
    i=0
    while i<len(clauses):
        lo,hi=clauses[i].span()
        if i+1<len(clauses):
            nxt=clauses[i+1]
            if re.fullmatch(r"[，,]\s*",view[hi:nxt.start()]) and alternative_arms(text[lo:nxt.end()]):
                hi=nxt.end()
                i+=1
        scopes.append((lo,hi))
        i+=1
    for lo,hi in scopes:
        value=view[lo:hi]
        if re.search(r"[。；;！？!?\n]", view[end:lo]) or _MODAL_LABEL.match(value):
            conditional = None
        elif conditional is not None and independent_after_condition(
                view[conditional:end], value) is not None:
            conditional = None
        modality = clause_modality(value, continuation=view[hi:])
        if modality == "conditional" and conditional is None:
            conditional = lo
        uncertain = bool(conditional is not None or modality or
                         local_question(text,lo,text[lo:hi]))
        # An explicitly permitted predicate following a contrast does not
        # inherit an established affirmative action. Keep separate offsets;
        # inside a conditional the entire relationship stays uncertain.
        contrast = _OPTIONAL_CONTRAST.search(value) if not uncertain else None
        if contrast and contrast.start() > 0:
            result.append((lo, value[:contrast.start()], False))
            result.append((lo+contrast.end(), value[contrast.end():], True))
        else:
            result.append((lo, value, uncertain))
        end = hi
    return result


def scoped_matches(text: object, pattern: str | re.Pattern, *, physical_owner=False,
                   clauses: list[tuple[int,str,bool]] | None = None) -> list[AuthorSpan]:
    """Match exact, unquoted cues with bounded local polarity and offsets."""
    if not isinstance(text, str):
        return []
    result = []
    for origin,value,uncertain in scoped_clauses(text) if clauses is None else clauses:
        for match in re.finditer(pattern, value):
            if physical_owner and (_EMBEDDED.search(value[:match.start()])
                                   or re.match(r"(?:的)?(?:"+_EMBEDDED.pattern+r")",value[match.end():])):
                # A represented fact cannot establish an actual person/time.
                # An unrelated later action involving a photo cannot erase an
                # already affirmative physical identity.
                continue
            before = value[max(0, match.start()-12):match.start()]
            state = "uncertain" if uncertain else "negated" if (_NEGATIVE_FIELD_LABEL.match(value) or _NEGATION.search(before)) else "affirmed"
            start, end = origin+match.start(), origin+match.end()
            result.append(AuthorSpan(text[start:end],start,end,state))
    return result


def field_text(fields, path: str) -> str:
    item = fields.get(path, {})
    if not isinstance(item, dict) or item.get("status") not in _ACTIVE:
        return ""
    value = item.get("value")
    if isinstance(value, dict):
        value = value.get("description")
    return value if isinstance(value,str) else ""


# First-read phrases are frame-level requests, not physical scene evidence.
# Longest verb comes first so 看到 is not parsed as 看 + 到...
PERSON_FIRST = r"^\s*(?:构图[：:]\s*)?(?:人物为主|人物优先|以人物为主|突出人物|人物(?:为|是)首读目标|以人物为首读目标|人物(?:为|是)第一阅读点)\s*$"
FIRST_READ = re.compile(r"^(?:先看|第一眼(?:看到|看|落在)|第一视觉(?:焦点|重心)[：:]?)\s*(.+)$")


def goal_primary_targets(goal: object) -> list[str]:
    """Exact affirmative first-read targets; no entity creation or guessing."""
    targets = []
    person_emphasis=False
    for _, clause, uncertain in scoped_clauses(goal):
        if not uncertain and (match := FIRST_READ.fullmatch(clause.strip())):
            targets.append(match[1].strip())
        elif not uncertain and re.fullmatch(PERSON_FIRST,clause):
            person_emphasis=True
    return list(dict.fromkeys(targets)) or (["人物"] if person_emphasis else [])


# Only visual exclusions with a finite identifiable target. Do not turn a
# location name, wish about brightness, or a negative verb about an actor into
# an exclusion of unrelated objects. Alias groups describe the same visual
# carrier needed by the existing planner, not new geometry.
_CARRIERS = {
    "灯塔": r"灯塔", "教堂": r"教堂", "钟楼": r"钟楼", "塔楼": r"塔楼", "城堡": r"城堡",
    "雪山": r"雪山", "山峰": r"山峰",
    "窗框": r"拱形窗(?:框)?|拱窗|窗框|窗边|窗畔|窗前|落地窗|窗户", "城门":r"(?:古)?城门",
    "鸟居": r"鸟居", "地面反光": r"地面反光|地面反射|地面倒影",
    "树木": r"树木|树林|树叶|枝叶|树枝",
    "桥": r"石桥|古桥|拱桥|木桥|廊桥|桥身",
    "栏杆": r"栏杆", "扶手": r"扶手", "天空": r"天空", "楼梯": r"楼梯|旋梯|台阶",
    "拱门": r"拱门|门洞|拱廊", "柱廊": r"柱廊|长廊|建筑走廊",
    "书架": r"书架", "桌面": r"桌面", "陈列": r"陈列(?:区|区域|物|范围)?", "植被": r"植被", "湖面": r"湖面|湖水", "海面": r"海面|海水", "水面": r"水面", "草地": r"草地", "竹竿": r"竹竿|竹子", "玻璃面": r"玻璃面|玻璃", "墙面": r"墙面|墙壁",
}
_TARGET = "|".join(f"(?:{v})" for v in _CARRIERS.values())
_TARGET_LIST = r"(?:"+_TARGET+r")(?:(?:、|和|与|及|以及)(?:"+_TARGET+r"))*"
_EXCLUSION = re.compile(r"^(?:(?:不要|禁止|避免|排除|不许|不得|别|勿|无)(?:再|出现|拍摄|拍|显示|让)?\s*(?P<a>"+_TARGET_LIST+r")(?:入画|进入画面|出现(?:在画面(?:中|里))?|呈现|可见)?|(?P<b>"+_TARGET_LIST+r")(?:不要|禁止|避免|不得|不许|别|勿|不)(?:入画|出现|进入画面|显示|可见|拍到)|(?:不出现|不显示|不拍)(?P<c>"+_TARGET_LIST+r"))$")
# Structured negative text carries author exclusions, not affirmative facts.
def excluded_carriers(fields, goal=None) -> frozenset[str]:
    excluded = set()
    for source, typed_negative in ((field_text(fields, "negative"),True),(goal,False)):
        if not isinstance(source,str):
            continue
        for _,clause,uncertain in scoped_clauses(source):
            if uncertain:
                continue
            text = clause.strip()
            labelled = bool(re.match(r"^(?:排除项|排除|负面提示)[:：]",text))
            text = re.sub(r"^(?:排除项|排除|负面提示)[:：]\s*","",text)
            m = _EXCLUSION.fullmatch(text)
            token = next((x for x in m.groups() if x),None) if m else None
            if not token and (typed_negative or labelled) and re.fullmatch(_TARGET_LIST,text):
                token = text
            if token:
                for member in re.split(r"以及|、|和|与|及",token):
                    excluded.update(key for key, values in _CARRIERS.items() if re.fullmatch(values, member))
    return frozenset(excluded)


def excluded_primary_targets(fields, goal, targets):
    """Compare exact target labels with the same authored carrier exclusions.

    Never infer that an unknown target, or a mere mention of a carrier in a
    longer description, is the excluded physical carrier.
    """
    excluded = excluded_carriers(fields, goal)
    return [target for target in targets if any(
        re.fullmatch(_CARRIERS[key], target) for key in excluded)]


def remove_excluded_carriers(text: str, fields, goal=None) -> str:
    for key in sorted(excluded_carriers(fields,goal)):
        text = re.sub(_CARRIERS[key], lambda m: " "*len(m.group()), text)
    return text


NIGHT = r"深夜|凌晨|半夜|午夜|雨夜|夜里|夜间|夜晚|夜景|夜色|入夜"

def night_evidence(scene) -> str | None:
    rows = [*scoped_matches(scene.get("goal"),NIGHT,physical_owner=True)]
    for path in ("scene","time_of_day"):
        rows.extend(scoped_matches(field_text(scene.get("fields",{}),path),NIGHT,physical_owner=True))
    if any(row.state=="affirmed" for row in rows):
        return "affirmed"
    return "uncertain" if any(row.state=="uncertain" for row in rows) else None


# Canonical object identities for the same finite physical-held vocabulary.
# An unrelated object or a mere reading/looking action is not a hold claim.
_HELD_OBJECT_KEYS = {
    "书": "book", "一本书":"book", "书本":"book", "书籍":"book",
    "手机":"phone", "一部手机":"phone",
    "咖啡":"coffee", "一杯咖啡":"coffee", "咖啡杯":"coffee",
    "钥匙":"key", "吊坠":"pendant", "戒指":"ring",
    "水杯":"water_cup", "花束":"bouquet", "一朵花":"flower",
    "雨伞":"umbrella",
}
_HELD_CLAIM = re.compile(
    r"(?:(?:女生|女性|女子|男生|男性|男子|人物|主体)(?:正在)?)?"
    r"(?P<negative>不要|禁止|不许|不|别|勿|没有|没)?"
    + _HELD_RELATION + r"(?P<object>" + "|".join(_HELD_OBJECT_KEYS) + r")"
)


@dataclass(frozen=True)
class HeldObjectFact:
    owner: str
    object_key: str
    state: str
    text: str
    start: int
    end: int
    source: str


def held_object_evidence(text: object, owner: str, source: str) -> list[HeldObjectFact]:
    """Exact owner-scoped same-object relation; quotes/questions never assert."""
    if not isinstance(text,str):
        return []
    result=[]
    for origin, clause, uncertain in scoped_clauses(text):
        if uncertain or clause != text[origin:origin+len(clause)]:
            continue
        phrase=clause.strip()
        if match := _HELD_CLAIM.fullmatch(phrase):
            start=origin+len(clause)-len(clause.lstrip())
            result.append(HeldObjectFact(owner,_HELD_OBJECT_KEYS[match["object"]],
                         "negated" if match["negative"] or source=="negative" else "affirmed",
                         phrase,start,start+len(phrase),source))
    return result


def held_object_conflicts(fields: dict, goal: str, prefix: str) -> list[tuple[HeldObjectFact,HeldObjectFact]]:
    """Same-object, same-owner explicit positive and negative only."""
    owner=prefix.removesuffix(".")
    facts=held_object_evidence(goal,owner,"goal")
    for path in (prefix+"hand_gesture", prefix+"action", "negative"):
        row=fields.get(path,{})
        if not str(row.get("source","")).startswith("default:"):
            facts.extend(held_object_evidence(field_text(fields,path),owner,path))
    positives={}
    negatives={}
    # Prefer source-owned goal offsets when available for diagnostics.
    for fact in facts:
        target=positives if fact.state=="affirmed" else negatives
        target.setdefault(fact.object_key,fact)
    return [(fact,negatives[key]) for key,fact in positives.items() if key in negatives]

# Exact object visibility exclusions share the same object identity as hold.
# An arbitrary object id is not an alias for a book or phone.
_OBJECT_NAMES = "|".join(sorted(_HELD_OBJECT_KEYS,key=len,reverse=True))
# Direction matters: a *negated in-frame endpoint* excludes an object;
# an affirmed out-of-frame endpoint does too. Negating out-of-frame does
# not exclude the object. All are complete clauses over exact aliases.
_OBJECT_IN_FRAME = r"(?:入画|进入画面|出现(?:在画面(?:中|里|内))?|在画面(?:中|里|内)出现|可见|显示|(?:被)?拍到)"
_OBJECT_OUT_OF_FRAME = r"(?:出画|画外|在画外|处于画外|(?:出现在|在)画面外)"
_OBJECT_EXCLUSION = re.compile(
    r"(?:(?:不要|不许|禁止|避免|排除|别|勿)(?:再)?(?:出现|显示|拍摄|拍到|拍)?(?P<a>"+_OBJECT_NAMES+r")"+_OBJECT_IN_FRAME+r"?|"
    r"(?P<b>"+_OBJECT_NAMES+r")(?:不要|不许|禁止|避免|不)"+_OBJECT_IN_FRAME+r"|"
    r"(?:不出现|不显示|不拍到|不拍)(?P<c>"+_OBJECT_NAMES+r")|"
    r"(?P<d>"+_OBJECT_NAMES+r")"+_OBJECT_OUT_OF_FRAME+r")"
)


def local_object_key(value: str) -> str | None:
    """A witnessed local object, without claiming a particular holding pose."""
    if re.fullmatch(BOOK_READING,value):
        return "book"
    if re.fullmatch(PHONE_USE,value):
        return "phone"
    match=_HELD_CLAIM.fullmatch(value)
    if match and not match["negative"]:
        return _HELD_OBJECT_KEYS[match["object"]]
    return None


def excluded_local_objects(fields: dict, goal: object) -> set[str]:
    keys=set()
    for source,negative in ((goal,False),(field_text(fields,"negative"),True)):
        if not isinstance(source,str):
            continue
        for origin,clause,uncertain in scoped_clauses(source):
            if uncertain or source[origin:origin+len(clause)] != clause:
                continue
            phrase=clause.strip()
            labelled=bool(re.match(r"^(?:排除项|排除|负面提示)[:：]",phrase))
            phrase=re.sub(r"^(?:排除项|排除|负面提示)[:：]\s*","",phrase)
            match=_OBJECT_EXCLUSION.fullmatch(phrase)
            obj=next((v for v in match.groups() if v),None) if match else None
            if obj is None and (negative or labelled) and phrase in _HELD_OBJECT_KEYS:
                obj=phrase
            if obj:keys.add(_HELD_OBJECT_KEYS[obj])
    raw=fields.get("framing",{})
    if raw.get("status") in _ACTIVE and isinstance(value:=raw.get("value"),dict):
        for container in (value,value.get("controls")):
            if not isinstance(container,dict) or not isinstance(container.get("excluded"),list):
                continue
            for item in container["excluded"]:
                if isinstance(item,str) and item in _HELD_OBJECT_KEYS:
                    keys.add(_HELD_OBJECT_KEYS[item])
    return keys

# Visible author facts for the portrait relationship planner. These predicates
# intentionally describe complete local physical clauses, not mentions in a
# photograph, a request about a different person, or a possible future pose.
_VISUAL_TOUCH = r"(?:(?:左手|右手|双手|手部|手)(?:指尖|食指|手指)?|(?:左|右)?(?:指尖|食指|手指))(?:轻轻|轻|自然)?(?:触碰|触摸|触着|触|抵着|抵|贴着|贴|放在)(?:在|着)?(?:下嘴唇|下唇|嘴唇|唇部|唇)"
# Motion mechanism and qualitative strength are separate. Use this same
# exact physical predicate for render relations and conflict/visibility gates.
_MOTION_STRENGTH = r"(?:轻轻|微微|自然|剧烈|大幅|强烈|明显|轻微)"
_WIND_CAUSE = r"(?:随风|在风中|被风(?:吹得|吹)?|向[左右]侧?)"
_VISUAL_MOTION = (rf"(?:头发|发丝|长发|发梢)(?:{_MOTION_STRENGTH}?{_WIND_CAUSE}?|{_WIND_CAUSE}{_MOTION_STRENGTH})"
                  rf"(?:扬起|飘起|飘动|飘|飞扬|飘逸|吹动|吹起|吹散|拂动)|(?:风|微风){_MOTION_STRENGTH}?(?:吹动|吹起|吹散|拂动)(?:头发|发丝|长发|发梢)")
_VISUAL_ORNAMENT = r"(?:佩戴|戴着|戴|头戴)?(?:精致|雕花|金属|古典|小巧|银色|金色|华丽|简单|细小|的){0,8}(?:发饰|头饰|发簪|发夹|发卡|头花)"
_VISUAL_GENERIC_ORNAMENT = r"(?:佩戴|戴着|戴)?(?:雕花)?金属(?:饰品|首饰|配饰)"
_VISUAL_FLOWERS = r"(?:(?:画(?:面)?(?:边缘|边侧|缘)|画边|前景|背景(?:中|里)?)(?:有|的)?|(?:有|一簇|一束|一朵))?(?:虚化|模糊|高饱和|鲜红|红色|白色|的){0,8}(?:繁花|花朵|花瓣|花卉|花枝|鲜花|花束)"
_VISUAL_POSITIVE = {
    "touch":_VISUAL_TOUCH,
    "wind":r"(?:"+_VISUAL_MOTION+r")(?:并保持自然弧度)?",
    # Flowing or tousled hair is a visible shape, not proof of actual wind.
    "hair_shape":r"(?:浓密)?(?:(?:凌乱|散乱)(?:飘逸)?|飘逸)(?:的)?(?:长发|黑发)(?:自然垂落)?",
    "metal":r"(?:"+_VISUAL_ORNAMENT+r")(?:带有细密浮雕)?|"+_VISUAL_GENERIC_ORNAMENT,
    "flowers":r"(?:"+_VISUAL_FLOWERS+r")(?:形成淡淡的色块)?",
}
_VISUAL_EXCLUSION = {
    "touch": _VISUAL_TOUCH + r"|触唇|触碰下唇|触碰嘴唇|指尖触唇|触摸嘴唇|(?:指尖|食指|手指|手)(?:与|和)(?:下唇|嘴唇|唇部)接触",
    "wind": _VISUAL_MOTION + r"|风|风动|风吹头发|风吹发丝|风吹动头发|风吹动发丝|吹动发丝|吹动头发|头发飘动|发丝飘动|头发飞扬|发丝飞扬|头发随风飘动",
    "metal": _VISUAL_ORNAMENT + r"|"+_VISUAL_GENERIC_ORNAMENT+r"|金属发饰|头饰|发饰|发簪|发夹|发卡|头花|饰品|首饰|配饰|金属",
    "flowers": _VISUAL_FLOWERS + r"|花|繁花|花朵|花瓣|花卉|花枝|鲜花|花束",
}
_VISUAL_AXIS = {"touch":("hand_gesture","action"),"wind":("hair","hair_style"),
                "metal":("ornament",),"flowers":("scene",)}
_VISUAL_LABEL = re.compile(r"^(?:排除项|排除|负面提示|手势|动作|发型|头发|发饰|饰品|场景)[：:]\s*")
_VISUAL_OWNER = re.compile(r"^(?:一位|一个|一名)?(?:女生|女性|女子|男生|男性|男子|人物|主体)(?:正在)?")
_VISUAL_BLOCK = re.compile(r"如果|假如|假设|将来|之后|可能|或许|考虑|计划|想象|示意|待定")
_VISUAL_NEG_PREFIX = r"(?:不要|不许|禁止|避免|排除|不得|别|勿|不能|不|无|没有)(?:任何|所有|再|出现|使用|添加|显示|拍到|拍摄|展示|看见|露出|让|保留|表现|佩戴|戴着|戴)*"
_VISUAL_NEG_SUFFIX = r"(?:不入画|不要入画|不出现|不要出现|不可见|不显示|出画|在画外)"


def _visual_clauses(text):
    for start, clause, uncertain in scoped_clauses(text):
        if (not uncertain and clause == text[start:start+len(clause)]
                and not _VISUAL_BLOCK.search(clause)):
            yield clause.strip()


def _visual_phrase(phrase, owner=None, *, generic_owner=False):
    """Return an exact local predicate only for its declared owner."""
    phrase = _VISUAL_LABEL.sub("",phrase)
    if owner:
        for name in (owner.rstrip("."), owner.removeprefix("subjects.").rstrip(".")):
            if name and phrase.startswith((name+":",name+"：")):
                return phrase[len(name)+1:].strip()
    if generic_owner:
        return _VISUAL_OWNER.sub("",phrase)
    return phrase



def _visual_positive_word(word,key,owner=None,*,generic_owner=False):
    # A negated-slot label is evidence of exclusion, never a positive
    # predicate merely because its noun is otherwise a supported value.
    if _NEGATIVE_FIELD_LABEL.match(word):
        return False
    return bool(re.fullmatch(_VISUAL_POSITIVE[key],_visual_phrase(word,owner,generic_owner=generic_owner)))


def visual_positive(text, key):
    """Actual whole-clause physical witness, not merely a matching noun."""
    if key not in _VISUAL_POSITIVE:
        return False
    return any(_visual_positive_word(word,key,generic_owner=key!="flowers")
               for word in _visual_clauses(text))


def _visual_negative_word(word,key,*,typed=False):
    if key == "flowers" and re.search(r"佩戴|戴着|头戴",word):
        return False
    names = r"(?:"+_VISUAL_EXCLUSION[key]+r")"
    names += r"(?:(?:、|以及|和|与|及)"+names+r")*"
    return bool(re.fullmatch(_VISUAL_NEG_PREFIX+names+r"(?:入画|出现|可见|显示|拍到)?",word)
                or re.fullmatch(names+_VISUAL_NEG_SUFFIX,word)
                or (typed and re.fullmatch(names,word))
                or (key=="wind" and re.fullmatch(r"(?:头发|发丝|长发|发梢)(?:不飘动|不扬起|不飞扬|静止|纹丝不动)",word))
                or (key=="touch" and re.fullmatch(r"(?:指尖|食指|手指|手)(?:不要|不)(?:轻)?(?:触碰|触摸|触|贴|抵|接触)(?:下唇|嘴唇|唇部|唇)",word)))



def _visual_list_tokens(word, *, typed=False):
    """A whole explicit enumeration of independent known targets.

    Do not split arbitrary prose (e.g. a background actor or a quoted noun).
    A separator inside an individual contact relation retains its meaning.
    """
    if "、" not in word:
        return []
    prefix=re.match(_VISUAL_NEG_PREFIX,word)
    if prefix:
        body=word[prefix.end():]
    elif typed:
        body=word
    else:
        return []
    tokens=[token.strip() for token in body.split("、")]
    patterns=(*_VISUAL_EXCLUSION.values(), *_CARRIERS.values())
    return tokens if all(token and any(re.fullmatch(pattern,token) for pattern in patterns)
                         for token in tokens) else []


def _visual_negative_targets(word,key,*,typed=False):
    if key=="flowers" and re.search(r"佩戴|戴着|头戴",word):
        return []
    tokens=_visual_list_tokens(word,typed=typed)
    if tokens:
        return [token for token in tokens if _visual_negative_word(token,key,typed=True)]
    return [word] if _visual_negative_word(word,key,typed=typed) else []


def visual_exclusion_words(fields, goal, key, owner=None):
    """Exact exclusion witnesses, preserving negative text and actor scope."""
    if key not in _VISUAL_EXCLUSION:
        return []
    from .actor_applicability import actor_owners
    owners = actor_owners(fields)
    personal = key != "flowers"
    generic = personal and len(owners)==1
    result=[]
    paths=[("goal",goal),("negative",field_text(fields,"negative")),("framing",field_text(fields,"framing"))]
    if owner and personal:
        paths.extend((owner.rstrip(".")+"."+axis,field_text(fields,owner.rstrip(".")+"."+axis))
                     for axis in _VISUAL_AXIS[key])
    for path,text in paths:
        for raw in _visual_clauses(text):
            labelled = bool(re.match(r"^(?:排除项|排除|负面提示)[：:]",raw))
            phrase = _visual_phrase(raw,owner,generic_owner=generic)
            explicit_owner = phrase != _visual_phrase(raw)
            if personal and not generic and not explicit_owner and not path.startswith((owner or "unknown-owner").rstrip(".")+"."):
                continue
            for target in _visual_negative_targets(phrase,key,typed=path=="negative" or labelled):
                result.append((path,raw,target))
    return result


def _visual_same_scope(key, positive, negative):
    if key=="metal":
        # Generic metal jewellery is not evidence of a head-piece.
        if any(re.fullmatch(_VISUAL_GENERIC_ORNAMENT,_visual_phrase(word,generic_owner=True))
               for word in _visual_clauses(positive)):
            generic=r"(?:金属(?:饰品|首饰|配饰)?|饰品|首饰|配饰)"
            return bool(re.fullmatch(r"(?:"+_VISUAL_NEG_PREFIX+r")?"+generic+r"(?:"+_VISUAL_NEG_SUFFIX+r"|入画|出现|可见|显示|拍到)?",negative))
        return True
    if key!="touch":
        return True
    def side(text):
        hits=set(re.findall(r"左手|右手|双手",text))
        return next(iter(hits)) if len(hits)==1 and "双手" not in hits else None
    a,b=side(positive),side(negative)
    return a is None or b is None or a==b


def visual_exclusion(scene,key,owner=None):
    """Shared portrait suggestion gate; actor owner must be resolved."""
    from .actor_applicability import actor_owners
    fields=scene.get("fields",{})
    owners=actor_owners(fields)
    if owner is None and len(owners)==1:
        owner=next(iter(owners.values()))
    words=visual_exclusion_words(fields,scene.get("goal"),key,owner)
    if key=="touch" and owner:
        positive=field_text(fields,owner.rstrip(".")+".hand_gesture")
        return any(_visual_same_scope(key,positive,target) for _,_,target in words)
    if key=="metal" and owner:
        positive=field_text(fields,owner.rstrip(".")+".ornament")
        return any(_visual_same_scope(key,positive,target) for _,_,target in words)
    return bool(words)


def visual_fact_conflicts(fields,goal,prefixes):
    """Hard explicit positive and negative require author resolution.

    Defaults are proposals, not author claims. Unbound multi-person clauses
    cannot conflict with an arbitrary actor's personal attributes.
    """
    result=[]
    for key,axes in _VISUAL_AXIS.items():
        owners = [None] if key=="flowers" else prefixes
        for owner in owners:
            negatives=visual_exclusion_words(fields,goal,key,owner)
            if not negatives:
                continue
            positives=[]
            for axis in axes:
                path=axis if owner is None else owner.rstrip(".")+"."+axis
                if not str(fields.get(path,{}).get("source","")).startswith("default:"):
                    positives.extend((path,word) for word in _visual_clauses(field_text(fields,path))
                                     if _visual_positive_word(word,key,generic_owner=key!="flowers"))
            # Bare goals only resolve to a personal owner in a solo frame.
            for word in _visual_clauses(goal):
                phrase=_visual_phrase(word,owner,generic_owner=owner is not None and len(prefixes)==1)
                if owner is not None and len(prefixes)!=1 and phrase==_visual_phrase(word):
                    continue
                if _visual_positive_word(word,key,owner,generic_owner=owner is not None and len(prefixes)==1):
                    positives.append((axes[0] if owner is None else owner.rstrip(".")+"."+axes[0],word))
            matching=next(((path,positive,negative) for path,positive in positives for _,negative,target in negatives
                           if _visual_same_scope(key,_visual_phrase(positive,owner,generic_owner=owner is not None),target)),None)
            if matching:
                path,positive,negative=matching
                result.append({"code":"request_conflict","path":path,"message":"同一可见属性同时明确要求与排除，请选择一个；不会自动删除作者字段。","values":[positive,negative]})
    return result
