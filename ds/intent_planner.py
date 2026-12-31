"""Conservative offline intent planning: preview first, select explicitly, apply once.

This is a bounded Chinese phrase/label parser, not a general language model or an
image generator. Unrecognized text remains in the goal and in unresolved items.
Catalog search supplies choices; its relevance score never grants write access.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shlex
import tempfile
from typing import Any

from .appearance_controls import appearance_lock_owner
from .typed_values import (RATIO_CLAUSE as _RATIO_CLAUSE, bounded_integer, canonical_ratio,
                           NUMBER_TOKEN, focal_number, RATIO_DIRECTION, ratio_directions)
from .author_facts import FOOT_SUBJECT, GROUND_FOOT_CONTACT, LIMB_FOOT_CONTACT, HAND_KNEE_CONTACT, local_body_state_axis
from .author_facts import SourceSlice as _SourceSlice, memoized_intent_clauses
from .author_facts import AuthorAtom, AuthorSpan, SHORT_HANDHELD, SEATED_SUPPORT_PREFIX, LOCAL_SMALL_OBJECT, actor_predicate, held_object_conflicts, FIRST_READ, field_text, open_locative, open_location_body, location_span_allowed, non_location_domain, clause_modality, alternative_arms, independent_after_condition, OPTIONAL_PREFIX, REQUIREMENT_PREFIX, LIGHT_CONTROL_CLAUSE, explicit_light_exclusion
from .shot_semantics import SHOT_CLAUSE as _SHOT_CLAUSE, canonical_frame, joined_frame_axes, directional_frame, front_framing, FRONT_SHOT_CLAUSE, represented_frame_clause
from .assets import apply_assets
from .core.scene_contract import _ALIAS_RE, _SUBJECT_RE, _SUBJECT_ID
from .core.literal_text import _unquoted_characters
from .validation.scene_validation import validate_scene
from .draft import build_draft
from .intent_search import discover_choices

from .person_defaults import ROLE_NOUN, GENDERED_ROLE
from .stair_carrier import STAIR_PATTERN

MAX_TEXT = 12000
MAX_CLAUSES = 80
_ACTIVE = {'specified', 'inherited', 'variable'}
_REQUEST_KEYS = {'text', 'goal', 'profile', 'detail_level', 'subjects', 'fields', 'production', 'refs', 'coherence', 'selections', 'goal_mode', 'mode', 'subject_bindings'}
_PERSON = r'(?:' + GENDERED_ROLE + r'|成年女性|成年女子|成年女生|成年男子|成年男性|成年男人|成年女人|成年人|女士|男士|女性|女子|女生|女孩|男生|男子|男性|男人|女人|男孩|老年女性|老年男性|老年人|老人|女青年|男青年|青年|少年|人物)'
_NUMBER = r'(?:[0-9]{1,3}|[一二三四五六七八九十百零两]+)'
_AGE_PHRASE = _NUMBER + '岁'
# Internal namespace sentinel cannot collide with a valid subject ID.
_ALIAS_OWNER = 'character.'
_HAIR_PHRASE = r'披肩散发|黑色短发|短发|寸头|光头|高马尾|低马尾|马尾|盘发|发髻|丸子头|银发|白发|黑色长发|黑发|金色长发|金发|长发'
_HAIR_DESCRIPTION = r'(?:纯黑|乌黑|黑色|深棕色|浅棕色|棕色|金色|银色)?(?:超长发|及腰长发|齐肩长发|披肩散发|长发|短发|高马尾|低马尾|马尾)(?:空气刘海|齐刘海|八字刘海|斜刘海|无刘海)?'
_IDENTITY_DETAIL = r'(?:' + _AGE_PHRASE + r'的?)?(?:年轻|中年|年迈|年长)?(?:' + _HAIR_PHRASE + r')?'
_IDENTITY = re.compile(r'(?:(?:一|1)(?:位|个|名))?' + _IDENTITY_DETAIL + _PERSON)
_PERSON_DESCRIPTION = _IDENTITY_DETAIL + r'(?:' + _PERSON + r'|人|' + ROLE_NOUN + r')'
_COUNT_NUMBER = r'(?<![0-9一二三四五六七八九十百千万零两])(?:[0-9]+|[一二三四五六七八九十百千万零两]+)'
_CLASSIFIER = r'(?:个|位|名)'
_EXACT_COUNT = re.compile(r'(?P<number>' + _COUNT_NUMBER + r')(?P<classifier>' + _CLASSIFIER + r')' + _PERSON_DESCRIPTION)
# These quantify a group without fixing an exact roster. Recognize the
# quantifier before an optional age/hair phrase, not just directly before 人.
_VAGUE_QUANTITY = (r'(?:(?:大约|约|大概|将近|近|至少|至多|最多|超过|不足)' + _COUNT_NUMBER + _CLASSIFIER
                  + r'|' + _COUNT_NUMBER + r'(?:多|余|来)' + _CLASSIFIER
                  + r'|' + _COUNT_NUMBER + r'\s*(?:到|至|[-–~～])\s*' + _COUNT_NUMBER + _CLASSIFIER
                  + r'|(?:几|数|多|若干)' + _CLASSIFIER
                  + r'|(?:' + _COUNT_NUMBER + r'|几|数|多|若干)?(?:群|组|队|批)'
                  + r'|很多|许多|众多|一些)')
_VAGUE_COUNT = re.compile(_VAGUE_QUANTITY + _PERSON_DESCRIPTION)
from .author_facts import REPRESENTED_CARRIER_TERMS, HEADWEAR_EXCLUSION
_EMBEDDED_CARRIER = r'(?:' + '|'.join(REPRESENTED_CARRIER_TERMS) + r'|画(?=中|里|内))'
_EMBEDDED = re.compile(_EMBEDDED_CARRIER + r'(?:上|中|里|内)?(?:的|有|印着|印有|画着|画有)?(?:' + _VAGUE_QUANTITY
                       + r'|(?:另(?:外)?)?' + _COUNT_NUMBER + _CLASSIFIER + r'?)?' + _PERSON_DESCRIPTION)
# The represented noun may also follow a human description. Require an
# adjacent carrier, not a possessive ("女生的照片" can describe real person).
_REPRESENTED_NOUN = re.compile(_PERSON_DESCRIPTION + r'(?:角色)?(?:肖像画|画像|雕像|壁画|墙画|插画|人偶|假人|玩偶|手办|模型)')
# A human word modifying a nominal carrier or product is not a live
# participant. These nouns establish the head, not a new person or gender.
# Keep the existing positive actor/representation grammar independent.
_PRODUCT_HEAD = re.compile(r'(?:腕表|手表|香水|帽子|手套|手提包|高跟鞋|鞋包|服装|连衣裙|牙刷|(?:皮|腰|表)带|(?:手机|保护)壳)')
_PRODUCT_MODIFIER = re.compile(r'(?:女士|男士|女性|男性)(?:专用|款|用)?')
_CARRIER_MODIFIER = re.compile(_PERSON_DESCRIPTION + r'(?:的)?(?:广告牌|宣传牌|海报|肖像(?:画|照片)?|摄影作品|照片)')
_VISIBLE_CARRIER_CONTEXT = re.compile(r'挂着|挂有|摆着|摆放|贴着|悬挂|画面(?:只|仅)?有|(?:街边|背景|桌上|墙上|橱窗)(?:的|里|中)?(?:有|放着|挂着)|印着|印有')
_PAST_ACTOR = re.compile(_PERSON_DESCRIPTION + r'(?:曾经|以前|过去)(?:走过|到过|来过|去过|待过|居住过)')
# In-frame represented-subject predicates must not leak to the actual actor.
_REPRESENTED_SUBJECT = re.compile(r'^(?:' + _EMBEDDED_CARRIER + r')(?:中的人|里的人|上的人|内的人)?(?=穿|身穿|戴|回头|微笑|看向|看着|(?:也)?有)')
# Distinct roster syntax witnesses count, but does not bind character IDs.
_OTHER_IDENTITY = re.compile(r'^(?:另(?:外)?一|另一个)(?:位|个|名)?' + _PERSON_DESCRIPTION)
_SIDE_IDENTITY = re.compile(r'^(?:画面)?(?P<side>左|右)(?:边|侧|方)(?:的)?(?:一|1)' + _CLASSIFIER + _PERSON_DESCRIPTION)
_PAIR_NOUN = r'(?:一|1)对(?:男女|夫妻|情侣)'
_PAIR_IDENTITY = re.compile(r'(?:^|拍(?:摄)?)' + _PAIR_NOUN)
_REPRESENTED_PAIR = re.compile(_PAIR_NOUN + r'(?:的)?' + _EMBEDDED_CARRIER)
_OTHER_PARTICIPANT = r'(?:另(?:外)?一(?:位|名|个)?' + _PERSON_DESCRIPTION + r'|对方|朋友|同伴)'
_FRAME_UNCERTAINTY = re.compile(_OTHER_PARTICIPANT + r'[^，,；;。]*(?:可能|不确定|尚未)[^，,；;。]*(?:画外|画内|镜头外|镜头内|入镜|出镜)')
# Exclude denied numeric person counts from affirmative roster calculations.
_DENIED_COUNT = re.compile(r'(?:不是|并非|不要(?:变成|出现|添加)?|不应(?:变成|出现)?|不能(?:变成|出现)?)(?:第)?' + _COUNT_NUMBER + _CLASSIFIER + _PERSON_DESCRIPTION + r'|(?:不要|禁止|别|不能|不许)(?:再)?(?:拍摄?|拍|出现|添加)?' + _PAIR_NOUN)
_OFFFRAME_PREFIX = r'(?:画外|镜头外|画面外)(?:的)?(?:' + _COUNT_NUMBER + _CLASSIFIER + r')?' + _PERSON_DESCRIPTION
_OFFFRAME_SUFFIX = r'(?:另(?:外)?)?(?:' + _COUNT_NUMBER + _CLASSIFIER + r')?' + _PERSON_DESCRIPTION + r'(?:在|位于)(?:画外|镜头外|画面外)'
_OFFFRAME_PARTICIPANT = re.compile(_OFFFRAME_PREFIX + r'|' + _OFFFRAME_SUFFIX)
_OFFFRAME_GAZE = re.compile(r'(?:目光|视线)?(?:看向|注视|望向|看着)' + _OFFFRAME_PREFIX)
_BACKGROUND_PARTICIPANT = re.compile(r'^(?:远处|背景|后景)(?:的)?(?:模糊的?|虚化的?)?(?:行人|路人|人群|过路人)(?:是|作为|仅作)(?:环境|背景)(?:人物)?$')
_EMBEDDED_LOCATIVE = re.compile(_EMBEDDED_CARRIER + r'(?:上|中|里|内)(?:的|有)?')
_UMBRELLA_ACTION = r'(?:撑着|撑)(?:一把)?(?:半透明|透明|黑色|白色|红色|蓝色|绿色|黄色|油纸|折叠|长柄|遮阳)*(?:雨)?伞'
# 人物词以「和/与/跟/同」连接：疑似多主体，提示显式声明（不自动增人）。
_MULTI_PERSON = re.compile(_PERSON + r'[^，,；;。]{0,4}(?:和|与|跟|同)[^，,；;。]{0,6}' + _PERSON)
_ENVIRONMENT = re.compile(r'玻璃温室|火车站|温室花园|列车窗边|火车窗边|玻璃大厅|砂岩峡谷|狭缝岩壁|建筑走廊|观景台|落地窗|藏书室|' + STAIR_PATTERN + r'|花园|竹林|园林|林间|湖边|湖畔|湖岸|草原|草甸|沙漠|戈壁|荒漠|花房|海滨|窗畔|窗前|街巷|巷口|小卖部|店铺|商店门口|商店|寺庙|长廊|古桥|拱桥|木桥|廊桥|桥上|坡道|灯塔海边|灯塔海岸|高大教堂|教堂|灯塔|钟楼|塔楼|城堡|雪山|山峰|雪地|花径|山野|山谷|溪流|海边|海岸|图书馆|书架前|书架旁|书房|卧室|厨房|庭院|公园|街道|森林|木椅|阳台|桌面|木桌|工作室|便利店|商店门口|车站|站台|天台|楼顶|屋顶|古镇石桥|石桥|古镇|商场|博物馆|美术馆|咖啡馆|咖啡厅|展厅|广场|街角|窗边|山顶|峡谷|沙滩|海滩|鸟居|柱廊|拱廊|步行街|地铁站|游乐园|植物园|温室|校园')
_SIGNAL_NEGATION = re.compile(r'(?:也)?(?:不要|禁止|没有|不|没|未)(?:回头|回眸|回望|转头|屏息|屏住呼吸|行走|步行|迈步|' + _UMBRELLA_ACTION + r')')
_COMPLEX_NEGATION = re.compile(r'不想|不愿|不打算|不需要|不用|无需|无须|不再|不要再|别再|没有不|不是不|并非不|不得不|不能不|不曾|未曾|没有再|还没|并未|尚未|未必|不一定')
from .author_facts import BIE_OPERATOR
_NEGATION_REMAINDER = re.compile(r'不|没|未|无需|无须|勿|'+BIE_OPERATOR+r'|禁止|避免|排除')
_NON_NEGATIVE_TERMS = re.compile(r'未来|不对称|不规则|不锈钢|不透明')
_NEGATED = re.compile(r'^(?:也|而|但|且|并)?(?:不要|不许|不能|不在|不|无(?:人物|人群|文字|水印|标志|多余|边框|手持道具|手持物|标识)|避免|排除|禁止|别|勿)')
from .field_labels import INTENT_LABELS as _LABELS, DELIVERY_LABELS as _DELIVERY_LABELS
_SUBJECT_LABELS = {'clothing','garment_material','silhouette','clothing_detail','garment_palette','garment_pattern','garment_finish','garment_pairing','ornament','hair','appearance','pose','action','expression','gaze_expression','gaze','physiology','hand_gesture','body_balance','body_orientation','head_pose','footwork','mouth_expression','eyelids'}
# 手持物件不是服装：伞/箱/包等进 clothing 会把道具画成穿在身上。
# 手持物件按末字锚定：只认“透明伞/手提箱/一盏铜灯”这类以物件字收尾的值，
# 不误伤“灯芯绒外套/书卷气长衫/箱型轮廓大衣”等以物件字开头的正常服装。
_EXACT_LOCATION = re.compile(r'(?:在|位于)(?:(?:深夜|凌晨|半夜|午夜|雨夜|夜里|夜间|夜晚|清晨|傍晚|雨后)的?)?(?:' + _ENVIRONMENT.pattern + r')(?:附近|门口|入口|出口|上|里|内|旁|边|前|后|中|下)?')
# Additional exact adjective+noun compounds for a physical place prefix.
# Every token here belongs to the locative, not arbitrary prose before a
# known predicate. Match only from an already established actor boundary.
# A geographical setting may contain a second explicitly named landmark
# and a finite adjacent viewing/support location. Keep the full proven
# locative, but never extend it into an arbitrary trailing clause. The plain
# single-place grammar below is still available for unrelated contexts.
_NAMED_LANDMARK = r"(?:灯塔|教堂|钟楼|塔楼|城堡|雪山|山峰)"
_LANDMARK_PLACE_BODY = (
    r"(?:海边|海岸|山顶|山谷|山野|峡谷|古镇|广场|街道)" + _NAMED_LANDMARK +
    r"(?:附近|旁|边|前|后)(?:的(?:观景台|广场|平台|步道|长廊))?"
    r"(?:上|里|内|旁|边|前|后|中|下)?"
    + r"|" + _NAMED_LANDMARK + r"(?:、" + _NAMED_LANDMARK + r")*(?:和|与)" + _NAMED_LANDMARK + r"之间"
)
_COMPOUND_STAIR_PLACE = (
    r"(?:(?:海边|海岸|花园|庭院|古镇|博物馆|美术馆|图书馆)(?:的)?)?"
    r"(?:石质|石砌|石雕|木质|木制|大理石|砖石|金属|石)?"
    r"(?:" + STAIR_PATTERN + r")(?:附近|上|旁|边|前|后|下)"
)
_COMPOUND_GENERIC_PLACE = (
    r"(?:(?:昏暗|明亮|黑暗)的?)?(?:现代|古老|老式|老|旧)?(?:美术馆|博物馆|建筑|图书馆)(?:的)?"
    r"(?:白色|黑色|灰色|石质|木质)?(?:柱廊|走廊|长廊)(?:上|内|里|尽头)?"
    r"|(?:延伸入(?:海|湖面)的)?(?:白色|木质|石质)?(?:栈桥|码头)(?:尽头|上|边|旁)?"
    r"|玻璃(?:车站|火车站)(?:内|里|入口|出口)?"
    r"|(?:老式?|旧)?公寓(?:的)?(?:窗边|窗前|窗畔)"
    r"|(?:混凝土|水泥)建筑(?:的)?(?:楼梯|旋梯)(?:平台|上|旁)"
    r"|(?:海边|海岸|湖边|公园)(?:的)?(?:木凳|木椅|长椅)(?:上|旁)"
)
_PLACE_BODY = (
    r"(?:" + _COMPOUND_GENERIC_PLACE + r"|" + _COMPOUND_STAIR_PLACE + r"|" + _LANDMARK_PLACE_BODY + r"|(?:朱红色|红色|白色|灰色|古老|老式|旧|高大|现代)?(?:"
    + _ENVIRONMENT.pattern + r")(?:长廊|建筑|平台)?(?:附近|门口|入口|出口|上|里|内|旁|边|前|后|中|下)?)"
)
_LOCATED_ACTOR = re.compile(r"(?P<action>(?:独自)?(?P<verb>坐在|站在|穿过|走过|经过|步入|走进)(?P<place>" + _PLACE_BODY + r"))")
_ACTOR_LOCATION_VERB = re.compile(r"(?:独自)?(?P<verb>坐在|站在|蹲在|躺在|停在|穿过|走过|经过|步入|走进|走出)")
_LOCATION_BODY = re.compile(_PLACE_BODY)
_FROM_LOCATION_VERB = re.compile(r"走出来|走出去|走进|步入|走出")
_REQUEST_PREAMBLE = re.compile(r"(?:请)?(?:拍摄|拍)\s*")
_PHOTO_REQUEST_PREAMBLE = re.compile(
    r"(?:(?:我)?(?:想要|需要|想拍|希望拍摄)|(?:请)?(?:拍摄|拍|制作|生成))(?:一张|一幅)(?:照片|人像|肖像)[:：]\s*")


def _request_actor_start(clause: str) -> int:
    """A complete capture request prefix followed by a proven actor."""
    prefix = _REQUEST_PREAMBLE.match(clause)
    return prefix.end() if prefix and _IDENTITY.match(clause, prefix.end()) else 0


@dataclass(frozen=True)
class _ActorLocation:
    predicate: tuple[int, int]
    anchor: tuple[int, int]
    axis: str
    role: str
    legacy: bool = False


def _location_body(clause: str, start: int, end: int | None = None):
    limit = len(clause) if end is None else end
    matches = [m for m in (_LOCATION_BODY.match(clause, start, limit),
                           open_location_body(clause, start, end)) if m and location_span_allowed(clause,start,m.end())]
    return max(matches, key=lambda m:m.end(), default=None)


def _actor_location(clause: str, start: int) -> _ActorLocation | None:
    """An actor-rooted physical relation; return original-coordinate witnesses.

    Independent motion sources and destinations do not become an arbitrary
    amalgamated scene. If the exit/arrival destination is incomplete, retain
    its prose for review instead of assigning whichever noun matched first.
    """
    # A leaning support can establish a scene only with a separately
    # named physical venue, e.g. 木屋外的栏杆. Bare rails remain pose-only.
    from .author_facts import STRUCTURAL_SUPPORTS
    if clause.startswith(("靠在","倚靠在","斜靠在"),start) and (lean:=re.fullmatch(r"(?P<verb>靠在|倚靠在|斜靠在)(?P<venue>.+?)的(?P<support>"+STRUCTURAL_SUPPORTS+r")(?:上|旁|处)",clause[start:])):
        lo,hi=lean.span("venue")
        venue=_location_body(clause,start+lo,start+hi)
        if venue and venue.end()==start+hi:
            return _ActorLocation((start,len(clause)),(start+lo,start+lean.end("support")),"pose",lean["verb"])
    if clause.startswith("从", start):
        for verb in _FROM_LOCATION_VERB.finditer(clause, start+1):
            origin = _location_body(clause, start+1, verb.start())
            if not origin or origin.end() != verb.start():
                continue
            if verb.group() in ("走进", "步入"):
                destination = _location_body(clause, verb.end())
                if destination and destination.end() == len(clause):
                    return _ActorLocation((start,destination.end()), destination.span(), "action", "origin_destination")
                return None
            if verb.group() in ("走出来", "走出去") and verb.end() == len(clause):
                return _ActorLocation((start,verb.end()), origin.span(), "action", "exit_source")
            return None
        return None
    if located := _LOCATED_ACTOR.fullmatch(clause, start):
        axis = "pose" if located["verb"] in ("坐在", "站在") else "action"
        return _ActorLocation(located.span("action"), located.span("place"), axis, located["verb"], True)
    if verb := _ACTOR_LOCATION_VERB.match(clause, start):
        if place := _location_body(clause, verb.end()):
            axis = "pose" if verb["verb"] in ("坐在", "站在", "蹲在", "躺在") else "action"
            if axis == "action" and place.end() != len(clause):
                return None
            return _ActorLocation((start,place.end()), place.span(), axis, verb["verb"])
    return None

_DECORATED_LOCATION = re.compile(r"(?:在|位于|于)" + _PLACE_BODY)
_LEADING_PLACE = re.compile(r"(?:在|位于|于)?" + _PLACE_BODY)


def _predicate_place(clause: str, start: int):
    if clause.startswith("正在",start):
        # 正 is an aspect modifier; 在 still introduces the proven venue.
        start+=1
    if non_location_domain(clause[start:]):
        return None
    matches = [m for pattern in (_EXACT_LOCATION, _DECORATED_LOCATION)
               if (m := pattern.match(clause, start))
               and (pref := re.match(r"在|位于|于",m.group()))
               and location_span_allowed(clause,start+pref.end(),m.end())]
    # Prefer the existing exact parser when it has a complete source span.
    # Open locatives add an author-owned noun, not a new catalogue scene.
    if opened := open_locative(clause, start):
        matches.append(opened)
    return max(matches, key=lambda m: m.end(), default=None)


def _actor_predicate_with_place(clause, start, owner, *, allow_bare=False):
    """Single literal decision of an activity and its bounded venue."""
    if predicate:=actor_predicate(clause,start,owner):
        return predicate,None
    place=_predicate_place(clause,start)
    if not place and allow_bare:
        place=_location_body(clause,start)
    if place and (predicate:=actor_predicate(clause,place.end(),owner)):
        return predicate,place
    return None,None

def _bare_relative_place(value: str):
    """A complete physical venue plus its own explicit relative locator.

    The actor boundary licenses this open noun without a leading 在. Require
    the venue itself to be recognized by the existing noun grammar; a body
    part, depicted person, light path or arbitrary profession is not a place.
    """
    # A bare setting cannot contain a live actor or a gaze-landing operator.
    # The shared goal guard also sees entire actor clauses, not just scene
    # fields, so accepting one of them as a place would break relocation.
    if _IDENTITY.search(value) or re.search(r"(?:视线|目光)(?:落在|落向|停在|朝向|投向)",value):
        return None
    relation = re.fullmatch(r"(.+?)(?:里面|外面|门口|入口|出口|旁边|附近|里|内|外|旁|边|上|下|前|后)",value)
    if not relation:
        return None
    from .semantic_domains import location_atom
    if (place:=location_atom(value)) and place[1:]==(0,len(value)):
        if (venue:=_location_body(value,0,relation.end(1))) and venue.end()==relation.end(1):
            return place
    return None


def _leading_place_end(prefix: str) -> int | None:
    """Shared exact fronted place boundary before a proven live actor."""
    value=prefix.removesuffix("的")
    if _LEADING_PLACE.fullmatch(value) or _bare_relative_place(value):
        return len(value)
    if lead := _predicate_place(value,0):
        from .semantic_domains import location_atom
        if location_atom(lead.group()) and (lead.end()==len(value) or _REQUEST_PREAMBLE.fullmatch(value[lead.end():])):
            return lead.end()
    return None


def _front_actor_place(clause: str):
    actor=_IDENTITY.search(clause)
    if (actor and actor.start()>0 and _recognition_view(clause[:actor.end()])==clause[:actor.end()]
            and not _LITERAL_CONTEXT.search(clause[:actor.end()]) and not clause_modality(clause[:actor.end()])
            and (end:=_leading_place_end(clause[:actor.start()])) is not None):
        return actor,end
    return None


def qualified_exterior(clause: str) -> tuple[re.Match[str], re.Match[str], int] | None:
    """Prove a real actor's specific exterior using a same-venue exclusion.

    Only a complete matched spatial qualification is interpreted; arbitrary
    parentheses, quoted text, and alternative locations remain untouched.
    """
    if not isinstance(clause,str) or not (identity:=_IDENTITY.match(clause)):
        return None
    if not (m:=re.fullmatch(r"(?P<verb>站在|坐在|蹲在)(?P<venue>[㐀-鿿]{2,30})(?P<open>[（(])(?P<outer>(?:玻璃墙|外墙|围墙|墙)外(?:面)?)[，,]\s*(?P<excluded>(?:不是|并非)(?P=venue)(?:里面|内部|内))(?P<close>[）)])",clause[identity.end():])):
        return None
    if (m["open"],m["close"]) not in (("（","）"),("(",")")):
        return None
    if not re.search(r"(?:馆|厅|店|楼|屋|房|舍|宅|院|建筑)$",m["venue"]):
        return None
    start=identity.end()
    a,b=m.span("venue")
    if not (place:=_location_body(clause,start+a,start+b)) or place.end()!=start+b:
        return None
    return identity,m,start


from .portrait_cues import DRIFT, ESTABLISHING, GROUND, WIND, local_light_relation, tinted_receiver_relation
from .shot_semantics import CAMERA_ANGLE_CLAUSE, camera_axes, join_camera_angles as join_angle
_ANGLE_CLAUSE = CAMERA_ANGLE_CLAUSE
_FOCAL_UNIT = r'(?:mm|ｍｍ|毫米)'
_LENS_CLAUSE = rf'(?:使用|采用|成像用)?(?:相机焦距|实际焦距|物理焦距|焦距)?({NUMBER_TOKEN})\s*{_FOCAL_UNIT}(?:定焦)?(?:镜头)?(' + _ANGLE_CLAUSE + r')?'
# Equivalent view is a separate control, even when unit and numeric value
# match a physical focal length. Prefix and suffix forms retain the same
# numeric/angle groups as the physical grammar for path-bound source spans.
_EQUIV_MARKER = r'(?:(?:全画幅|35\s*(?:mm|毫米))\s*)?等效(?:焦距)?'
_EQUIV_LENS_CLAUSES = (
    r'(?:使用|采用|成像用)?(?:镜头)?' + _EQUIV_MARKER + rf'\s*({NUMBER_TOKEN})\s*{_FOCAL_UNIT}(?:定焦)?(?:镜头)?(' + _ANGLE_CLAUSE + r')?',
    rf'(?:使用|采用)?({NUMBER_TOKEN})\s*{_FOCAL_UNIT}\s*' + _EQUIV_MARKER + r'(?:定焦)?(?:镜头)?(' + _ANGLE_CLAUSE + r')?',
)

def _equivalent_lens_match(text: str, *, full: bool = True):
    match = re.fullmatch if full else re.match
    return next((found for pattern in _EQUIV_LENS_CLAUSES
                 if (found := match(pattern, text, re.I))), None)

_STYLE_CLAUSE = r'(?:(?:纯)?(?:黑白|灰阶)(?:纪实)?摄影|(?:写实|自然|真实|商业)?(?:纪实摄影|静物摄影|摄影|水彩画|水彩插画|平面插画|3D渲染|油画))'

# A complete, finite control grammar shared by comma boundaries and inline
# segmentation. A ratio/shot pair is matched before either of its components.
_FRAME_PAIRS = (
    re.compile(rf'(?P<shot>(?:横幅|竖幅)?{_SHOT_CLAUSE})\s*(?P<ratio>{_RATIO_CLAUSE})'),
    re.compile(rf'(?P<ratio>{_RATIO_CLAUSE})\s*(?P<shot>(?:横幅|竖幅)?{_SHOT_CLAUSE})'),
)
_LIGHT_CLAUSE = LIGHT_CONTROL_CLAUSE
from .gaze_semantics import GAZE_LANDING_CLAUSE, GAZE_CONTROL_CLAUSE as _GAZE_CLAUSE
from .mouth_vocabulary import MOUTH_LITERAL_PATTERN
_EXPRESSION_CLAUSE = r'笑意刚起|笑意未退|嘴角刚扬起|微笑|大笑|浅笑|平静|惊喜|好奇|专注'
_GAZE_STANDALONE = re.compile(r'(?:视线|目光)?(?:看向|注视|看着)[一-龥]{1,16}')
_WEAR = r'(?:穿着|身穿|身着|穿)(?!过|越|梭|行)'
_GARMENT_TERM = r'(?:[衫裙衣裤鞋靴帽袍]|裙子|裤子|衣服|帽子|鞋子|靴子|外套|短袖|长袖|背心|夹克|卫衣|西装|羽绒服|套装|马甲|T恤)'
_GARMENT_END = re.compile(_GARMENT_TERM + '$')
# A wardrobe modifier belongs to its human head noun, not the subsequent
# statement. Bound to a leading wear verb and an explicit identity, rather
# than searching for any garment noun in the surrounding scene.
_RELATIVE_WARDROBE = re.compile(
    r'(?:(?:一|1)(?:位|个|名))?(?P<wear>' + _WEAR +
    r'(?P<garment>[^，,；;。]+?))的(?=' + _IDENTITY.pattern + r')'
)
# Local body endpoints establish only an authored support description.
# They do not establish overall stance, gait phase or an environment.
_SUPPORT_PREFIX = re.compile(r'(?:她|他|人物|主体)?(?:的)?(?:' + FOOT_SUBJECT +
                             r'|(?P<balance>(?:身体)?重心))(?:的位置)?(?:在|落|踩|踏|放|支撑|着|压|移)')
_LOCAL_BALANCE = re.compile(
    r'(?:她|他|人物|主体)?(?:的)?(?:身体)?重心'
    r'(?:在|落在?|压在?|移向|移到|转移到|支撑在)'
    r'(?:左|右|双|两|前|后)(?:腿|脚|足)(?:上)?'
)
# An explicit hand, followed by a finite contact/holding verb, is a literal
# action boundary. The object wording is opaque prose, not a registered object,
# a guessed physical contact, or permission to create a production structure.
_HAND_START = re.compile(
    r'(?:左手|右手|双手)(?:轻轻|稳稳|自然|缓缓|用力|微微)?'
    r'(?:(?:用|以)(?:整个)?(?:掌面|掌心)(?:撑住|撑|扶住|扶)|托住|托着|托|捏住|捏着|捏|握住|握着|握|持着|持|拿起|拿着|拿|'
    r'提起|提着|提|扶住|扶着|扶|抓住|抓着|抓|捧着|捧|按住|按着|按|'
    r'夹住|夹着|夹|勾住|勾着|勾|牵住|牵着|牵|抚摸|轻触|触碰|碰触|碰|拎着|拎|端着|端)'
)
_ACTION_PREFIX = re.compile(r'(?:修补|阅读|整理|编织|擦拭).+$')
# ASCII field identifiers may contain digits and hyphens; do not extend
# Chinese label syntax to numeric suffixes that could be a 竖幅4:5 control.
_LABEL_PREFIX = re.compile(r'(?:[一-龥A-Za-z_][一-龥A-Za-z_.]{0,30}|[A-Za-z_][A-Za-z0-9_.-]{0,30})\s*[:：]')
# A fused token that directly modifies an object is not a camera command.
_OBJECT_TAIL = re.compile(r'^(?:的|图案|印花|刺绣|海报|画作|画像|画面|照片|卡片|裙|衫|衣|裤|组件|布料|镜片)')
_LITERAL_CONTEXT = re.compile(r'写有|印有|印着|画有|图案|广告牌|宣传牌|海报|画作|画像|照片|屏幕|卡片|倒影')
_COLOR = r'(?:蓝灰|暖棕|青绿|浅蓝|冷白|雾蓝|米白|深蓝|奶油白|鹅黄(?:色)?|蓝色|绿色|红色|白色|黑色|黄色|暖灰|红|蓝|白|黑|绿|黄|灰|粉|紫|橙|棕)'
_PALETTE_RELATION = r'和|与|搭配|为主|为辅'
_LOCAL_VISUAL = r'(?:海水|海面|天空|溪流|山峰|树叶|树林|木凳|木桌|桌面|墙面|屋顶|地面|石板|幕布)'
_LOCAL_COLOR_PAIR = re.compile(rf'{_COLOR}{_LOCAL_VISUAL}(?:和|与|搭配){_COLOR}{_LOCAL_VISUAL}')
# Visible text requires a proven carrier and a complete quoted or bounded numeric payload.
# Recognize carrier and reporting predicate separately: a quote is not a
# camera, person, or action control. Unclosed/mixed prose remains unresolved.
from .core.literal_text import _PROSE_LITERALS
_TEXT_CARRIER = re.compile(r"(?:(?:画面|画内)(?:左|右|上|下)(?:侧|边))?(?P<carrier>广告牌|宣传牌|海报|书(?:籍)?封面|书页|牌子|标牌|招牌|路牌|卡片|屏幕|衣服|服装|衬衫|衣襟|袖口|裙摆)(?:上|里|中|内)?(?:的)?(?:字(?:样)?|文字|内容)?(?:是|为|写着|写有|印着|印有|显示|标有|标注为)\s*")
_GARMENT_TEXT_CARRIERS = frozenset(("衣服","服装","衬衫","衣襟","袖口","裙摆"))


def _visible_text_clause(text: str) -> str | None:
    if not (match := _TEXT_CARRIER.match(text)):
        return None
    payload = text[match.end():].strip()
    # A bounded unquoted numeric inscription is unambiguous when its
    # actual carrier and reporting predicate are explicit. Do not accept
    # arbitrary unquoted prose or a ratio after an extra instruction.
    from .typed_values import ratio_literal_match
    from .delivery_contract import delivery_pixel_claim
    if ratio_literal_match(payload) or delivery_pixel_claim(payload,allow_bare=True):
        pass
    else:
        if len(payload) < 3 or payload[0] not in _PROSE_LITERALS:
            return None
        closing = _PROSE_LITERALS[payload[0]]
        if payload[-1] != closing or closing in payload[1:-1] or not payload[1:-1].strip():
            return None
    return "clothing_detail" if match["carrier"] in _GARMENT_TEXT_CARRIERS else "scene"


_GARMENT_DETAILS = {'领口','袖口','下摆','裙摆','腰线','袖长','裤脚','纽扣','缝线','刺绣','褶皱','版型','图案'}
_TOKEN_PATTERNS = (
    *((pattern, frozenset(('framing','aspect_ratio'))) for pattern in _FRAME_PAIRS),
    *((re.compile(pattern, re.I), frozenset(('camera.equivalent_focal_mm',))) for pattern in _EQUIV_LENS_CLAUSES),
    (re.compile(_LENS_CLAUSE, re.I), frozenset(('camera.lens_mm',))),
    (re.compile(_RATIO_CLAUSE), frozenset(('aspect_ratio',))),
    (re.compile(FRONT_SHOT_CLAUSE), frozenset(('framing','body_orientation'))),
    (re.compile(r"(?:横幅|竖幅)?" + _SHOT_CLAUSE), frozenset(('framing',))),
    (re.compile(_ANGLE_CLAUSE), frozenset(('camera.angle',))),
    (re.compile(_LIGHT_CLAUSE), frozenset(('light',))),
    (re.compile(_STYLE_CLAUSE, re.I), frozenset(('style',))),
    (re.compile(_GAZE_CLAUSE), frozenset(('gaze',))),
    (MOUTH_LITERAL_PATTERN, frozenset(('mouth_expression',))),
    (re.compile(_EXPRESSION_CLAUSE), frozenset(('expression',))),
)

_HELD_OBJECT = re.compile(r'^[^，,；;。]{0,6}(?:花束|提灯|伞|箱|包|袋|杯|书|镜|扇|杖|灯)$')


class PlanError(ValueError):
    def __init__(self, code: str, message: str, *, details: Any = None):
        self.code, self.details = code, details
        super().__init__(message)


def _json_copy(value: Any) -> Any:
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError, RecursionError) as exc:
        raise PlanError('plan_invalid_json', '只接受有限 JSON 数据。') from exc


def _record(value: Any) -> dict:
    return {'status':'specified', 'value':deepcopy(value), 'source':'intent:literal'}


def _owners(scene: dict) -> list[str]:
    fields = scene.get('fields', {})
    ids = sorted({m[1] for key in fields if (m := _SUBJECT_RE.fullmatch(key))})
    return ids or ([_ALIAS_OWNER] if any(_ALIAS_RE.fullmatch(key) for key in fields) else [])


def _subject_path(owner: str, axis: str) -> str:
    return f'character.{axis}' if owner == _ALIAS_OWNER else f'subjects.{owner}.{axis}'


def _recognition_view(text: str) -> str:
    """Mask literal/parenthetical spans without altering their source offsets.

    The view is for recognising syntax only. Stored field values always come
    from the original text using the same offsets, never from this view.
    """
    masked = ['\uffff'] * len(text)
    for index, char in _unquoted_characters(text):
        masked[index] = char
    return ''.join(masked)


def _number_value(text: str) -> int | None:
    return bounded_integer(text)


def _normalize_request(request: Any) -> dict:
    if isinstance(request, str):
        request = {'text':request}
    if type(request) is not dict or set(request) - _REQUEST_KEYS:
        raise PlanError('plan_invalid_request', '请求使用 text（有限短语识别）或 goal/profile/subjects/fields（精确简报）。')
    request = _json_copy(request)
    text = request.get('text', request.get('goal'))
    if not isinstance(text,str) or not text.strip() or len(text)>MAX_TEXT:
        raise PlanError('plan_invalid_request', f'text/goal 须为 1–{MAX_TEXT} 字的非空文本。')
    if 'mode' in request and (request['mode'] != 'mature' or 'text' not in request):
        raise PlanError('plan_invalid_mode','mode 仅接受 mature，且须提供 text 原文。')
    if 'profile' in request and (type(request['profile']) is not str or request['profile'] not in ('portrait','scene','product')):
        raise PlanError('plan_invalid_profile','profile 必须明确选择 portrait、scene 或 product；不填写则由现有规则确定。')
    if 'subjects' in request and type(request['subjects']) is not list:
        raise PlanError('plan_invalid_subjects','subjects 须为显式稳定主体 ID 数组；无人用 []，推断时省略此键。')
    if 'subject_bindings' in request:
        bindings=request['subject_bindings']
        if ('text' not in request or request.get('mode')=='mature' or type(bindings) is not dict
                or not bindings or any(not isinstance(k,str) or not re.fullmatch(r"entity:[0-9]+",k)
                    or not isinstance(v,str) or not re.fullmatch(_SUBJECT_ID,v) for k,v in bindings.items())):
            raise PlanError('plan_invalid_subject_bindings','subject_bindings 使用原文实体 ID 到场景主体 ID 的非空对象。')
    if 'goal_mode' in request and request['goal_mode'] not in ('preserve','replace'):
        raise PlanError('plan_invalid_goal_mode','goal_mode 只接受 preserve 或 replace。')
    if 'text' in request and 'goal' in request:
        raise PlanError('plan_invalid_request', 'text 与 goal 选一个；goal 简报不会再按自然词猜字段。')
    if len(re.split(r'[，,；;。!?！？\n]', _recognition_view(text))) > MAX_CLAUSES:
        raise PlanError('plan_budget', f'一次最多 {MAX_CLAUSES} 个短句；未截断或悄悄丢弃输入。')
    if 'detail_level' in request and request['detail_level'] not in ('core','professional','unified'):
        raise PlanError('plan_invalid_detail_level','detail_level 使用 unified（旧 core / professional 为兼容输入）。')
    if 'selections' in request and (type(request['selections']) is not list or len(request['selections'])>64):
        raise PlanError('plan_invalid_request', 'selections 须为不超过64项的显式素材选择。')
    return request


def _frame_pair(text: str) -> tuple[str, str] | None:
    for pattern in _FRAME_PAIRS:
        if match := pattern.fullmatch(text):
            return match['shot'], _ratio_value(match['ratio'])
    return None


def _ratio_value(text: str, *, explicit: bool = False) -> str:
    # Keep invalid explicitly supplied ratio values invalid. They must not
    # silently fall through to the default canvas.
    return canonical_ratio(text, explicit=explicit) or text


def _palette_clause(text: str) -> bool:
    # A clear color-only relationship or explicit global scope is a palette.
    # Object/garment colors joined by 和 are not evidence of a global scheme.
    from .palette_intent import global_tone_clause
    if global_tone_clause(text):
        return True
    explicit = re.match(r'^(?:整体|全局|全画面|画面)?(?:配色|色调|色彩)|^(?:整体|全局|全画面|画面)(?:以|用|使用)', text)
    return bool((explicit and re.search(_COLOR, text) and re.search(_PALETTE_RELATION, text))
                or re.fullmatch(rf'{_COLOR}(?:和|与|搭配){_COLOR}(?:为主|为辅)?|{_COLOR}(?:为主|为辅)', text))


def _token_run(view: str, start: int = 0) -> tuple[list[tuple[int, int, frozenset[str]]], int | None] | None:
    """Consume an exact adjacent run; leave an ambiguous tightly joined tail intact."""
    tokens = []
    pos = start
    while pos < len(view):
        begin = pos
        while pos < len(view) and view[pos].isspace():
            pos += 1
        if pos == len(view):
            return (tokens, None) if tokens else None
        options = [(match.end(), axes) for pattern, axes in _TOKEN_PATTERNS
                   if (match := pattern.match(view, pos))
                   and ("body_orientation" not in axes or front_framing(match.group()))]
        if options:
            end, axes = max(options, key=lambda item: item[0])
            if 'camera.lens_mm' in axes and re.fullmatch(_LENS_CLAUSE, view[pos:end], re.I)[2]:
                axes = axes | {'camera.angle'}
            elif 'camera.equivalent_focal_mm' in axes and (match := _equivalent_lens_match(view[pos:end])) and match[2]:
                axes = axes | {'camera.angle'}
            tokens.append((pos, end, axes))
            pos = end
            continue
        if not tokens:
            return None
        separated = begin < pos
        strong = any(axes & {'aspect_ratio','camera.lens_mm','camera.equivalent_focal_mm'} for _, _, axes in tokens)
        last_strong = bool(tokens[-1][2] & {'aspect_ratio','camera.lens_mm','camera.equivalent_focal_mm'})
        # A directly modifying object makes the last token ambiguous. Earlier
        # complete numeric controls may still be independent, but not a single
        # compound phrase like 半身裙 or 半身竖幅4:5的图案.
        if _OBJECT_TAIL.match(view[pos:]):
            if strong and len(tokens) > 1 and not last_strong:
                return tokens, tokens[-1][0]
            return None
        distinct = set().union(*(axes for _, _, axes in tokens))
        if not separated and not strong and (len(tokens) < 2 or len(distinct) < 2):
            return None
        # Whitespace or another proven token establishes a boundary. If the
        # last token itself is a numeric command with unknown tight suffix,
        # report the entire suffix as unresolved rather than infer it.
        return tokens, tokens[-1][0] if last_strong and not separated else pos
    return (tokens, None) if tokens else None


def _hand_parts(text: str) -> list[str] | None:
    """Keep explicitly named hand/verb phrases verbatim; never parse props.

    An empty object or an unclear new phase needs author review. Markers in
    protected literal text are masked before this helper is used for splitting.
    """
    matches = list(_HAND_START.finditer(text))
    if not matches or matches[0].start() != 0 or '\uffff' in text:
        return None
    parts = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        obj = text[match.end():end].strip()
        if (not obj or not re.search(r'[一-龥A-Za-z0-9]', obj)
                or re.search(r'然后|随后|接着|突然|之后|之前|但是|却|因为', obj)
                or _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub('', obj))):
            return None
        parts.append(text[match.start():end].strip())
    return parts


def _hand_boundary(prefix: str) -> bool:
    label = _label(prefix)
    path, value = label if label else (None, prefix.strip())
    if (_LITERAL_CONTEXT.search(value) or _COMPLEX_NEGATION.search(value)
            or _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub('', value))
            or value.endswith('的')):
        return False
    # A labelled garment can end with a local detail (e.g. 袖口：收紧),
    # not only the name of the garment itself. Its next explicit hand+verb
    # is still a distinct visual fact; printed text remains protected.
    wear = re.search(_WEAR, value) if path is None else None
    if (path == 'clothing' and re.search(_GARMENT_TERM, value)) or (
            wear and re.search(_GARMENT_TERM, value[wear.end():])):
        return True
    return _inline_boundary(prefix)


def _inline_boundary(prefix: str) -> bool:
    label = _label(prefix)
    path, value = label if label else (None, prefix.strip())
    if path not in (None, 'clothing', 'gaze', 'gaze_expression', 'action', 'expression', 'mouth_expression', 'pose', 'hand_gesture'):
        return False
    if (_LITERAL_CONTEXT.search(value) or _COMPLEX_NEGATION.search(value)
            or _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub('', value))):
        return False
    if path in (None, 'clothing') and _GARMENT_END.search(value) and (path == 'clothing' or re.search(_WEAR, value)):
        return True
    if path in (None, 'gaze', 'gaze_expression') and re.search(_GAZE_CLAUSE + '$', value):
        return True
    if path in (None, 'mouth_expression') and MOUTH_LITERAL_PATTERN.fullmatch(value):
        return True
    if path in (None, 'expression') and re.search('(?:' + _EXPRESSION_CLAUSE + ')$', value):
        return True
    if path in (None, 'action') and _ACTION_PREFIX.search(value):
        return True
    if path in (None, 'hand_gesture', 'action') and _hand_parts(value):
        return True
    identity = _IDENTITY.match(value)
    remainder = value[identity.end():].strip() if identity else value
    front = _front_actor_place(value) if path is None else None
    return path is None and bool((front and front[0].end()==len(value)) or (identity and not remainder) or
                                 ((place := _predicate_place(remainder, 0)) and place.end() == len(remainder)))



def _split_inline_controls(piece: str) -> list[str]:
    """Compatibility text view of the source-positioned lexer."""
    return [part.text for part in _split_inline_sources(_SourceSlice.from_text(piece))]


def _split_inline_sources(source: _SourceSlice) -> list[_SourceSlice]:
    """Split proven signal boundaries with original coordinates."""
    piece = source.text
    if not piece or len(piece) > MAX_TEXT:
        return [source] if piece else []
    view = _recognition_view(piece)
    # Once a complete known literal owns the entire piece, do not restart
    # the token scan at the inner emotional word (闭唇浅笑 → 闭唇 + 浅笑).
    if MOUTH_LITERAL_PATTERN.fullmatch(view) or re.fullmatch(GAZE_LANDING_CLAUSE, view):
        return [source]
    label = _label(view)
    # A known complete value stays intact inside its explicit owner exactly
    # as it does in unlabelled prose. Tokenizing 浅笑 inside 闭唇浅笑 would
    # incorrectly create a second expression axis and fracture the receipt.
    if label and ((label[0] in ("mouth_expression","expression") and MOUTH_LITERAL_PATTERN.fullmatch(label[1]))
                  or (label[0] == "gaze" and re.fullmatch(GAZE_LANDING_CLAUSE,label[1]))):
        return [source]
    label_start = _LABEL_PREFIX.match(view)
    # Do not parse a whole foreign/unrecognized explicit key as free prose.
    if label_start and not label:
        return [source]
    value_start = label_start.end() if label else 0
    while value_start < len(view) and view[value_start].isspace():
        value_start += 1
    if _COMPLEX_NEGATION.search(view) or _NEGATED.match(view):
        return [source]
    # A complete predicate after a fronted place + physical actor belongs
    # to the same ordinary predicate parser used after a comma. Don't let
    # the fronted-place branch own or drop a gaze/head/action suffix.
    if not label and view==piece and not _LITERAL_CONTEXT.search(view) and not clause_modality(view):
        front=_front_actor_place(view)
        if front and front[0].end()<len(view) and _complete_actor_operand(view[front[0].end():].strip()):
            return [source.cut(0,front[0].end()).strip(),source.cut(front[0].end()).strip()]
    hand = _HAND_START.search(view, value_start)
    if hand and hand.start() > value_start and _hand_boundary(view[:hand.start()].rstrip()):
        # This is the first hand marker, so recursion cannot repeatedly split
        # one action per hand. The same control lexer handles the remainder.
        return (_split_inline_sources(source.cut(0, hand.start()).strip())
                + _split_inline_sources(source.cut(hand.start()).strip()))
    positions = sorted({match.start() for pattern, _ in _TOKEN_PATTERNS
                        for match in pattern.finditer(view, value_start)})
    for start in positions:
        if start != value_start and not _inline_boundary(view[:start].rstrip()):
            continue
        run = _token_run(view, start)
        if not run:
            continue
        tokens, tail = run
        # An explicit label owns its value, but not a proven next axis. A
        # matching initial token keeps the label in the original slice.
        if label and start == value_start and label[0] not in tokens[0][2]:
            continue
        pieces = []
        labelled_first = bool(label and start == value_start)
        if start > value_start:
            pieces.append(source.cut(0,start).strip())
        for begin, end, _ in tokens:
            if tail is not None and begin >= tail:
                break
            pieces.append(source.cut(0,end).strip() if labelled_first else source.cut(begin,end).strip())
            labelled_first = False
        if tail is not None:
            pieces.append(source.strip() if labelled_first else source.cut(tail).strip())
        # No progress, or only one ambiguous token: keep looking for a later
        # proven boundary, never split a word like 半身裙.
        if len(pieces) > 1 and all(p.text for p in pieces):
            return pieces
    return [source]


# A finite set of standalone actor controls shared by the comma boundary,
# literal parser and receipt. Full matches avoid splitting in-frame text
# ("回头微笑的雕像") and keep the author's comma-list scene description.
_HEAD_TURN = r"(?:回头|回眸|回望|转头)"
from .author_facts import ALL_HANDS_EMPTY_CLAUSE, EMPTY_HAND_CLAUSE
_EMPTY_HANDS_CONTROL = re.compile(ALL_HANDS_EMPTY_CLAUSE)
_SKIN_FINISH_CONTROL = re.compile(r"(?:肤色均匀|肤质自然|皮肤自然|皮肤细腻|自然肤质|皮肤质感自然)")
# Finite standalone phrases; do not consume depicted garments or props as actor facts.
_SHORT_GARMENT = re.compile(r"(?:漂亮的|简洁的|素雅的)?" + _COLOR + r"(?:上衣|毛衣|衬衫|连衣裙|长裙|短裙|外套|卫衣|夹克|长裤|短裤|T恤)")
_SHORT_WAVE = re.compile(r"(?:举起|抬起)(?:左手|右手|一只手)(?:向(?:朋友|远处|对方))?挥手")
_SHORT_HELD = SHORT_HANDHELD
_ONLY_FRAMING = re.compile(r"(?:只拍|仅拍|只取|仅取)(面部特写|半身|七分身|全身|远景|近景)")
# Existing closed-eye policy recognises these exact surface forms. Structure
# them rather than marking a fact the geometry/compiler already understands
# as uncertain when entering the final-delivery gate.
from .gaze_semantics import CLOSED_EYELIDS as _CLOSED_EYELIDS, CLOSED_FACING_CAMERA, retracted_closed_eyelid_spans
_SHORT_STYLE = re.compile(r"(?:摄影风格(?:要|为|是)|画风(?:要|为|是))?(?:复古|胶片感)(?:摄影)?")
_FILM_STYLE = re.compile(r"(?:偏冷|偏暖|冷调|暖调|低饱和)?胶片(?:风格|风|质感)")
def _short_garment(text):
    from .semantic_domains import named_garment
    return bool(_SHORT_GARMENT.fullmatch(text) or
                ((typed := named_garment(text)) and typed.kind and typed.color))
_PERSON_EXCLUSION = re.compile(r"(?:无|没有|不要|不出现|不添加|避免|禁止|不佩戴)(?:额外)?(?:背包|挎包|手提包|手持道具|道具|配饰|首饰|雀斑|痣|色斑|晒斑|痘印|局部标记)")


def _standalone_actor_domains(text: str) -> set[str]:
    if axis := local_body_state_axis(text):
        return {axis}
    if GROUND_FOOT_CONTACT.fullmatch(text) or LIMB_FOOT_CONTACT.fullmatch(text):
        return {"footwork"}
    if HAND_KNEE_CONTACT.fullmatch(text):
        return {"hand_gesture"}
    if _LOCAL_BALANCE.fullmatch(text):
        return {"body_balance"}
    if MOUTH_LITERAL_PATTERN.fullmatch(text):
        return {"mouth_expression"}
    if re.fullmatch(GAZE_LANDING_CLAUSE,text):
        return {"gaze"}
    if re.fullmatch(_HEAD_TURN + "(?:" + _EXPRESSION_CLAUSE + ")", text):
        return {"head_pose", "expression"}
    if re.fullmatch(_HEAD_TURN, text):
        return {"head_pose"}
    if _EMPTY_HANDS_CONTROL.fullmatch(text) or EMPTY_HAND_CLAUSE.fullmatch(text):
        return {"hand_gesture"}
    if _SKIN_FINISH_CONTROL.fullmatch(text):
        return {"skin_finish"}
    if CLOSED_FACING_CAMERA.fullmatch(text):
        return {"eyelids","head_pose"}
    if _CLOSED_EYELIDS.fullmatch(text):
        return {"eyelids"}
    from .semantic_domains import garment_layer, main_garment, wardrobe_color_claim
    if _short_garment(text) or garment_layer(text) or main_garment(text) or wardrobe_color_claim(text):
        return {"clothing"}
    if _SHORT_WAVE.fullmatch(text):
        return {"action"}
    if _SHORT_HELD.fullmatch(text):
        return {"hand_gesture"}
    if _PERSON_EXCLUSION.fullmatch(text):
        return {"negative"}
    from .portrait_motion import kind
    if kind(text) == "landing":
        return {"action"}
    return set()


def _standalone_control_axes(text: str) -> set[str]:
    """Unambiguous controls may end an otherwise comma-list labelled value."""
    text = text.strip()
    from .palette_intent import regional_color_clause
    from .atlas_scene_plan import landmark_context_claim, landmark_background_blur_claim
    from .portrait_cues import FACE_SHARP_CLAIM
    from .palette_intent import accessory_accent_claim
    from .author_facts import PERSON_FIRST
    from .shot_language import shadow_diagonal_claim, shadow_face_position
    if shadow_diagonal_claim(text):
        return {"composition", "light"}
    if shadow_face_position(text):
        return {"light"}
    if landmark_background_blur_claim(text) or FACE_SHARP_CLAIM.fullmatch(text):
        return {"focus"}
    if accessory_accent_claim(text):
        return {"garment_palette"}
    if landmark_context_claim(text):
        return {"depth"}
    if re.fullmatch(PERSON_FIRST,text):
        return {"composition"}
    from .shot_semantics import FRAME_LEVEL_ROLL
    if FRAME_LEVEL_ROLL.fullmatch(text):
        return {"camera.orientation"}
    from .camera_intent import camera_control
    if control:=camera_control(text):
        return {control.path}
    if regional_color_clause(text):
        return {"palette"}
    if local_light_relation(text):
        return {"light"}
    if domain := non_location_domain(text):
        # A domain boundary need not mean its detailed fact is known.
        return {domain}
    if support := _SUPPORT_PREFIX.match(text):
        # Even when the support target is unknown, it cannot belong to an
        # otherwise comma-list scene. Do not certify it as a complete verb.
        return {"body_balance" if support["balance"] else "footwork"}
    if domains := _standalone_actor_domains(text):
        return domains
    if _SHORT_STYLE.fullmatch(text) or _FILM_STYLE.fullmatch(text):
        return {"style"}
    if front_framing(text):
        return {"framing", "body_orientation"}
    if _ONLY_FRAMING.fullmatch(text):
        return {"framing"}
    if text == "环境人像":
        return {"composition"}
    from .portrait_motion import FACE_SIZE, HEADS, kind
    from .goal_claims import _FIGURE_HEIGHT
    if FACE_SIZE.fullmatch(text) or _FIGURE_HEIGHT.fullmatch(text):
        return {"layout"}
    if HEADS.fullmatch(text):
        return {"appearance"}
    if re.fullmatch(r"无人物|无人|无文字载体|无手持(?:道具|物)|不出现人物|不添加(?:额外道具|文字载体)",text):
        return {"negative"}
    motion = kind(text)
    if motion:
        return {{"face":"expression","upper":"hand_gesture","lying":"pose","seated":"pose","low":"pose"}.get(motion,"action")}
    run = _token_run(text)
    if run:
        tokens, _ = run
        return set().union(*(axes for _, _, axes in tokens))
    if (_GAZE_STANDALONE.fullmatch(text) and not _LITERAL_CONTEXT.search(text)
            and not re.search(_PERSON, text) and not re.search(_EXPRESSION_CLAUSE, text)):
        return {'gaze'}
    if _predicate_place(text, 0):
        return {'scene'}
    if _palette_clause(text):
        return {'palette'}
    if _HAND_START.match(text):
        return {'hand_gesture'}
    if re.match(_WEAR, text) and _GARMENT_END.search(_split_inline_controls(text)[0]):
        return {'clothing'}
    return set()


# Connectives are syntax, not scene nouns, object modifiers or facts.
# Only a completely witnessed pair is split. Unknown multi-predicate
# relationships remain indivisible for review rather than guessing a phase.
_ACTOR_LINK = re.compile(r"但是|而且|并且|同时|但|且|并|也")
_PRONOUN_SUBJECT = re.compile(r"^(?:她|他)(?!的)")

def _complete_actor_operand(text: str, *, modifiers: bool = True) -> bool:
    if not text or _LITERAL_CONTEXT.search(text):
        return False
    if explicit_light_exclusion(text):
        return True
    modality = clause_modality(text)
    if modality == "optional" and (prefix := OPTIONAL_PREFIX.match(text)):
        # The operand is grammatically complete but remains a permission.
        # Its unmodified source is passed to the modal handler, not put().
        return modifiers and _complete_actor_operand(text[prefix.end():].strip(), modifiers=False)
    if modality or _COMPLEX_NEGATION.search(text):
        return False
    if prefix := REQUIREMENT_PREFIX.match(text):
        return modifiers and _complete_actor_operand(text[prefix.end():].strip(), modifiers=False)
    if re.fullmatch(_LIGHT_CLAUSE, text) or local_light_relation(text):
        return True
    if _SIGNAL_NEGATION.fullmatch(text) or _PERSON_EXCLUSION.fullmatch(text):
        return True
    from .literal_polarity import literal_polarities
    if literal_polarities(text):
        return True
    if _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub("", text)):
        return False
    if front_framing(text) or actor_predicate(text, 0, "syntax") or _standalone_actor_domains(text):
        return True
    from .portrait_motion import kind
    motion = kind(text)
    # The framing classifier deliberately accepts broad support nouns. For
    # clause splitting a complete bounded actor predicate is stronger proof.
    if motion in ("seated","lying","low") and "在" in text:
        from .author_facts import STATIC_SEATED
        motion = motion if STATIC_SEATED.fullmatch(text) else None
    return bool(motion or
                (_GAZE_STANDALONE.fullmatch(text) and not re.search(_EXPRESSION_CLAUSE, text)))


def _leading_actor_operand(text: str) -> list[tuple[int, int]] | None:
    """An exact identity/place prefix can govern the complete first verb."""
    if _complete_actor_operand(text):
        return [(0, len(text))]
    identity = _IDENTITY.match(text)
    start = identity.end() if identity else 0
    place = _predicate_place(text, start)
    if place:
        start = place.end()
    if start and _complete_actor_operand(text[start:].strip()):
        return [(0, start), (start, len(text))]
    return None


def _relation_controls(piece: str) -> tuple[list[tuple[int, int]], bool]:
    """Return source-relative operand spans or an unresolved relation flag."""
    whole = [(0, len(piece))]
    view = _recognition_view(piece)
    if view != piece or _LITERAL_CONTEXT.search(view) or _label(view) or clause_modality(view):
        return whole, False
    paired = list(re.finditer(r"一边", view))
    if paired:
        first = paired[0]
        prefix = view[:first.start()].rstrip()
        identity = _IDENTITY.match(prefix)
        begin = identity.end() if identity else 0
        place = _predicate_place(prefix, begin)
        valid_prefix = not prefix or bool(identity and begin == len(prefix)) or bool(
            place and place.end() == len(prefix))
        if not valid_prefix and (wardrobe:=_RELATIVE_WARDROBE.match(prefix)):
            # A directly bound clothing modifier introduces the same actor;
            # it is not an extra unbound participant or action stage.
            valid_prefix = bool(_GARMENT_END.search(wardrobe["garment"])
                                and not _HELD_OBJECT.match(wardrobe["garment"])
                                and _IDENTITY.fullmatch(prefix[wardrobe.end():]))
        arms = [(link.end(), paired[index+1].start() if index+1<len(paired) else len(piece))
                for index, link in enumerate(paired)]
        proven = [_complete_actor_operand(piece[a:b].strip()) for a,b in arms]
        if len(arms) == 2 and valid_prefix and all(proven):
            return ([(0, first.start())] if prefix else []) + arms, False
        # Only a witnessed predicate, not the word itself, creates a relation.
        return whole, bool(valid_prefix and any(proven))
    links = [link for link in _ACTOR_LINK.finditer(view)
             if view[:link.start()].strip() and view[link.end():].strip()]
    witnessed = []
    for link in links:
        a, b = piece[:link.start()].rstrip(), piece[link.end():].strip()
        # A flat pair cannot express the authored simultaneity/phase
        # relation. Keep an explicit 同时 unresolved until a relation field
        # exists, rather than certifying two independent predicates as one.
        if link.group() != "同时" and (prefix := _leading_actor_operand(a)) and _complete_actor_operand(b):
            witnessed.append([*prefix,(link.end(),len(piece))])
    if len(witnessed) == 1:
        return witnessed[0], False
    actor_scope = any(
        _leading_actor_operand(piece[:link.start()].strip()) or
        _complete_actor_operand(piece[link.end():].strip()) or
        (link.group() not in ("并", "也") and
         (_PRONOUN_SUBJECT.match(view) or _IDENTITY.match(view) or _NEGATED.match(view)))
        for link in links
    )
    return whole, bool(actor_scope)


def _split_scoped_sources(source: _SourceSlice) -> list[_SourceSlice]:
    from .temporal_capture import leading_phase_boundary
    if boundary:=leading_phase_boundary(source.text):
        return [source.cut(0,boundary).strip(),source.cut(boundary).strip()]
    if (_recognition_view(source.text) == source.text and not clause_modality(source.text)
            and _REPRESENTED_SUBJECT.match(source.text)
            and (real := re.search(r'但(?:是)?(?=真人(?:穿|身穿|戴|看向|微笑|回头))',source.text))):
        return [source.cut(0,real.start()).strip(),source.cut(real.end()).strip()]
    parts, unresolved = _relation_controls(source.text)
    if unresolved or clause_modality(source.text):
        return [source]
    return [segment for a,b in parts
            for segment in _split_inline_sources(source.cut(a,b).strip())]


def _clauses(text: str, *, routed_starts: frozenset[int] = frozenset()) -> list[str]:
    return [source.text for source in _clause_sources(text, routed_starts=routed_starts)]


def _clause_sources(text: str, *, routed_starts: frozenset[int] = frozenset()) -> list[_SourceSlice]:
    """The exact source partition is shared within a lexical request only."""
    return memoized_intent_clauses(
        text, routed_starts, lambda: _derive_clause_sources(text, routed_starts=routed_starts))


def _derive_clause_sources(text: str, *, routed_starts: frozenset[int]) -> list[_SourceSlice]:
    source = _SourceSlice.from_text(text)
    view = _recognition_view(text)
    result = []
    start, pending, owner = 0, None, None
    conditional = None
    from .palette_intent import regional_color_clause
    for match in [*re.finditer(r'[，,；;。!?！？\n]', view), None]:
        end = match.start() if match else len(text)
        if any(start <= position < end for position in routed_starts):
            if conditional is not None:
                result.append(source.cut(conditional,start-1).strip())
                conditional = None
            if pending is not None:
                result.extend(_split_scoped_sources(source.cut(pending,start-1).strip()))
                pending, owner = None, None
            if match:
                start = match.end()
            continue
        piece = source.cut(start,end).strip()
        masked = view[start:end].strip()
        key = _LABEL_PREFIX.match(masked)
        modality = clause_modality(piece.text, continuation=view[end:])
        contrast = (independent_after_condition(source.cut(conditional,start-1).text, piece.text)
                    if conditional is not None else None)
        if conditional is not None and (key or contrast is not None):
            result.append(source.cut(conditional,start-1).strip())
            conditional = None
            if contrast is not None:
                piece = piece.cut(contrast).strip()
                masked = _recognition_view(piece.text)
                # Continue to use the original source position for the
                # remaining directive, not the discarded connective.
                start = piece.offsets[0]
        if conditional is not None or modality == "conditional":
            if pending is not None:
                result.extend(_split_scoped_sources(source.cut(pending,start-1).strip()))
                pending, owner = None, None
            if conditional is None:
                conditional = start
            if match is None or match[0] not in '，,':
                result.append(source.cut(conditional,end).strip())
                conditional = None
            if match:
                start = match.end()
            continue
        local_detail = bool(key and owner == 'clothing' and key[0].rstrip('：: ').strip() in _GARMENT_DETAILS)
        # A labelled field may own a real comma list, not an independent
        # actor, exclusion or unanswered scope.
        independent = bool(modality or (_NEGATED.match(masked) and
                           not _NON_NEGATIVE_TERMS.match(masked))
                           or ((literal_axis := _visible_text_clause(piece.text)) and literal_axis != owner)
                           or (_PRONOUN_SUBJECT.match(masked) and not _LITERAL_CONTEXT.search(masked)))
        camera_boundary = False
        if pending is not None and owner == "camera.angle":
            from .shot_semantics import CAMERA_HEIGHT_LABELS, CAMERA_PITCH_LABELS
            previous = source.cut(pending,start-1).strip().text
            before = _LABEL_PREFIX.match(previous)
            # A complete independent camera control following a labelled
            # single axis must not become part of that label's operand.
            camera_boundary = bool(before and before[0].rstrip('：: ').strip() in
                                   CAMERA_HEIGHT_LABELS | CAMERA_PITCH_LABELS and camera_axes(masked))
            # A labelled horizontal placement and a following independent
            # vertical or horizontal camera claim are distinct controls.
            # Keep their original source bounds, not one opaque camera string.
            from .camera_intent import camera_control
            prior_control,following_control=camera_control(previous),camera_control(masked)
            prior_placement=bool(prior_control and prior_control.axis=="camera.placement")
            following_placement=bool(following_control and following_control.axis=="camera.placement")
            if prior_placement and (camera_axes(masked) or following_placement):
                camera_boundary=True
            if following_placement and (prior_label:=_label(previous)) and camera_axes(prior_label[1]):
                camera_boundary=True
        label=_label(masked)
        exact_color_control=bool(regional_color_clause(masked) or tinted_receiver_relation(
            label[1] if label and label[0]=="light" else masked))
        starts_control = bool(owner and (independent or camera_boundary or exact_color_control or _standalone_control_axes(masked) - {owner}))
        if pending is not None and ((key and not local_detail) or starts_control):
            result.extend(_split_scoped_sources(source.cut(pending,start-1).strip()))
            pending, owner = None, None
        if pending is None:
            if exact_color_control:
                result.extend(_split_scoped_sources(piece))
            elif label:
                pending, owner = start, label[0]
            elif piece.text:
                result.extend(_split_scoped_sources(piece))
        if pending is not None:
            parts = _split_scoped_sources(source.cut(pending,end).strip())
            if len(parts) > 1 or match is None or match[0] not in '，,':
                result.extend(parts)
                pending, owner = None, None
        if match:
            start = match.end()
    merged=[]
    for part in (part for part in result if part.text):
        if merged:
            previous=merged[-1]
            gap=text[previous.offsets[-1]+1:part.offsets[0]]
            if re.fullmatch(r"[，,]\s*",gap):
                candidate=source.cut(previous.offsets[0],part.offsets[-1]+1)
                from .gaze_semantics import negative_gaze_operands
                if alternative_arms(candidate.text) or negative_gaze_operands(candidate.text):
                    merged[-1]=candidate
                    continue
        if merged and re.fullmatch(RATIO_DIRECTION,part.text):
            previous=merged[-1]
            candidate=source.cut(previous.offsets[0],part.offsets[-1]+1)
            if re.fullmatch(_RATIO_CLAUSE,candidate.text):
                merged[-1]=candidate
                continue
        merged.append(part)
    return merged


def _label(clause: str) -> tuple[str, str] | None:
    match = re.fullmatch(r'([^:：]+)[:：]\s*(.*)', clause)
    key = match[1].strip() if match else ''
    return (_LABELS[key], match[2].strip()) if match and key in _LABELS else None


def _product_modifier_spans(clause: str):
    """A gendered audience modifier requires a proved nominal product head."""
    from .semantic_domains import physical_object
    for marker in _PRODUCT_MODIFIER.finditer(clause):
        tail=clause[marker.end():]
        if head:=_PRODUCT_HEAD.match(tail):
            yield marker.start(),marker.end()+head.end()
        elif (re.fullmatch(r"[一-龥A-Za-z0-9]{1,16}",tail)
              and not re.search(r"穿|戴|拿|握|提|背着|坐|站|看|望|注视|走|回头|微笑|使用|正在|位于|在|买|卖",tail)
              and (_GARMENT_END.search(tail) or physical_object(tail))):
            # Reuse established garment/object noun domains for qualified
            # product descriptions; an actor predicate is not a noun.
            yield marker.start(),len(clause)


def _product_context(text: str) -> bool:
    text = _recognition_view(text)
    explicit = re.search(r'(?:产品|商品)(?:[:：]|摄影|特写|图)|商业静物摄影', text)
    opening = re.match(r'\s*(?:(?:拍|拍摄))?一(?:只|个|台|部)[^，,。；;]{0,10}(?:杯|瓶|相机|手机|手表|台灯)', text)
    # An incidental cup in an otherwise landscape brief does not change the
    # subject profile. Only an explicit product label/style or opening counts.
    return bool(explicit or opening or any(lo==0 for lo,_ in _product_modifier_spans(re.split(r"[，,；;。]",text,maxsplit=1)[0])))


def _has_person_cue(view: str) -> bool:
    from .person_defaults import current_identity_view
    view = current_identity_view(view)
    return bool(re.search(_PERSON, view) or _EXACT_COUNT.search(view) or _VAGUE_COUNT.search(view)
                or re.search(_COUNT_NUMBER + r'人', view))


@dataclass(frozen=True)
class _EntityScope:
    # All ranges are local to the unchanged recognition view.
    physical: str
    represented: tuple[tuple[int, int], ...]
    ambiguous: bool
    dangling: bool
    exclusive_live: tuple[tuple[int, int], tuple[int, int]] | None = None
    absence: tuple[int, int] | None = None
    live_roster: tuple[tuple[int, int], ...] = ()
    roster_place: tuple[int, int] | None = None
    nominal_nonlive: bool = False


_SINGULAR_ACTOR = re.compile(r"(?:一|1)" + _CLASSIFIER + _PERSON_DESCRIPTION)
_LOCATIVE_ROSTER = re.compile(r"有(?P<roster>" + _SINGULAR_ACTOR.pattern
                              + r"(?:(?:和|与|及|、)" + _SINGULAR_ACTOR.pattern + r")+)\Z")
_EXCLUSIVE_LIVE = re.compile(r"(?:只有|仅有|唯一的真人是|唯一真人是)(?P<identity>(?:一|1)" + _CLASSIFIER + _PERSON_DESCRIPTION + r")$")
# One absence grammar for frame scope, zero/total quantifiers and both
# predicate orders. A background-only or other-person exclusion is not
# an exclusion of the current primary subject.
_LIVE_ZERO_NOUN = r"(?:真人|人物|人)(?![物品员群影])"
_LIVE_ZERO_QUANTIFIER = r"(?:任何|一(?:个|位|名)|所有|全部)?"
_ABSENT_LIVE = re.compile(
    r"^(?:整个)?(?:现场|实景中|实际场景中|场景(?:中|里|内)?|画面(?:中|里|内)?|镜头(?:中|里|内)?)?(?:"
    r"无人(?!机|车|船|驾驶)|空镜|无真人|(?:没有|不要|禁止|不允许|不出现|不得出现)"
    +_LIVE_ZERO_QUANTIFIER+_LIVE_ZERO_NOUN+
    r"|"+_LIVE_ZERO_QUANTIFIER+_LIVE_ZERO_NOUN+
    r"(?:全部|全都|均|都|也)?(?:不出现|不要出现|不入画|不入镜|不出镜|出画|在画外|没有|不在画面(?:中|里|内)?)(?=$))"
)
# A denied gender alone does not prove zero people; it is nevertheless
# not affirmative count evidence.
_DENIED_IDENTITY = re.compile(r"^(?:没有|无)(?:" + _PERSON + r")$")
_RELATIVE_ACTOR = re.compile(r"^(?:一|1)" + _CLASSIFIER + _PERSON_DESCRIPTION
                             + r"(?:站|坐|停|立)?(?:在|位于)(?:她|他)(?:的)?(?:旁边|身旁|身边|身后|前面|左侧|右侧)$")


def _entity_scope(clause: str) -> _EntityScope:
    """Mask only proven represented-person spans, not a whole mixed sentence.

    A remaining locative with people after it is not a proven physical count.
    A locative ending the clause may govern the following clause instead.
    """
    view = list(clause)
    # A locative followed by bare 人 also denotes a represented person.
    matches = list(re.finditer(_EMBEDDED.pattern + r'|' + _EMBEDDED_CARRIER + r'(?:上|中|里|内)(?:的|有)?人(?!物)|' + _REPRESENTED_NOUN.pattern + r'|' + _REPRESENTED_PAIR.pattern,clause))
    if _REPRESENTED_SUBJECT.match(clause):
        # No independent real subject is established in this clause; preserve
        # the represented person's action as contextual prose, not actor data.
        return _EntityScope("\uffff" * len(clause), ((0, len(clause)),), False, False)
    if matches:
        first = matches[0]
        prefix = clause[:first.start()]
        tail = clause[first.end():]
        # A depicted *actor* can look at, touch or address another person
        # within its own depicted scene. Do not treat its predicate operand
        # as a second independent live identity. Leave proximity and joined
        # roster forms to the ambiguity branch below.
        if re.fullmatch(r"(?:(?:墙上|墙面上|手机|展板上)(?:的)?|(?:一|1)(?:幅|张)(?:的)?)*", prefix) and re.match(
                r"看向|看着|望向|注视|凝视|回头|微笑|穿着|身穿|戴着", tail):
            return _EntityScope("\uffff" * len(clause), ((0,len(clause)),), False, False)
    for match in matches:
        view[match.start():match.end()] = ['\uffff'] * len(match[0])
    # Nominal human modifiers and explicitly historical actors do not
    # contribute to present-frame cast. A following actual actor remains
    # visible because only the matching source spans are masked.
    nominal_nonlive = False
    for start,end in _product_modifier_spans(''.join(view)):
        nominal_nonlive = True
        view[start:end] = ['\uffff'] * (end-start)
    patterns = (_PAST_ACTOR,)
    if _VISIBLE_CARRIER_CONTEXT.search(clause):
        patterns += (_CARRIER_MODIFIER,)
    for pattern in patterns:
        for match in pattern.finditer(''.join(view)):
            nominal_nonlive = True
            view[match.start():match.end()] = ['\uffff'] * len(match.group())
    physical = ''.join(view)
    for denied in _DENIED_COUNT.finditer(physical):
        view[denied.start():denied.end()] = ['\uffff'] * len(denied.group())
    physical = ''.join(view)
    locatives = list(_EMBEDDED_LOCATIVE.finditer(physical))
    ambiguous = any(_has_person_cue(physical[match.end():]) for match in locatives)
    # A person joined to a represented person by a conjunction or proximity
    # phrase could still be part of that representation. Do not assume they
    # are a physical actor simply because the first span was proven.
    for match in matches:
        tail = physical[match.end():].lstrip()
        if re.match(r'和|与|跟|同|及|、|旁|身边|身后|前面|后面', tail) and _has_person_cue(tail):
            ambiguous = True
    dangling = any(not physical[match.end():].strip() for match in locatives)
    exclusive = None
    if not matches and (selection := _EXCLUSIVE_LIVE.search(physical)):
        # The exclusive roster must follow a proved locative, not arbitrary
        # prefatory prose or a depicted/quoted setting.
        place = _location_body(physical, 0, selection.start())
        if place and place.end() == selection.start():
            exclusive = (place.span(), selection.span("identity"))
    roster: tuple[tuple[int, int], ...] = ()
    roster_place = None
    if not matches and (listed := _LOCATIVE_ROSTER.search(physical)):
        place = _location_body(physical, 0, listed.start())
        if place and place.end() == listed.start():
            roster = tuple(m.span() for m in _SINGULAR_ACTOR.finditer(physical, *listed.span("roster")))
            roster_place = place.span()
    absence = _ABSENT_LIVE.match(physical)
    return _EntityScope(physical, tuple(m.span() for m in matches),
                        ambiguous, dangling, exclusive,
                        absence.span() if absence else None, roster, roster_place, nominal_nonlive)


def _count(clauses: list[str]) -> tuple[int | None, bool]:
    count, uncertain, _, _ = _count_details(clauses)
    return count, uncertain


def _count_details(clauses: list[str], *, allow_initial_actor=True) -> tuple[int | None, bool, bool, bool]:
    """Physical count, unresolved binding, distinct-actor evidence, unknown visibility."""
    counts = set()
    sides = set()
    distinct = False
    other_mentions = 0
    unknown_frame = False
    generic_person = allow_initial_actor and initial_locative_actor(clauses) is not None
    uncertain_plural = False
    pending_locative = False
    from .person_defaults import current_identity_view
    from .goal_claims import _FIGURE_HEIGHT_PREFIX
    for original in clauses:
        clause = current_identity_view(_recognition_view(original))
        if _FRAME_UNCERTAINTY.search(clause):
            unknown_frame = True
            continue
        if clause_modality(original):
            if identity := _IDENTITY.match(clause):
                clause = identity.group()
            else:
                pending_locative = False
                continue
        label = _label(clause)
        if label and label[0] != 'appearance':
            pending_locative = False
            continue
        scope = _entity_scope(clause)
        clause = scope.physical
        ambiguous, dangling = scope.ambiguous, scope.dangling
        # Mask an explicitly off-frame referent before counting humans. This
        # does not resolve its gaze/action relationship as a physical subject.
        clause = _OFFFRAME_PARTICIPANT.sub(lambda m: "\uffff" * len(m.group()), clause)
        if _BACKGROUND_PARTICIPANT.fullmatch(clause):
            continue
        crosses_locative = pending_locative and _has_person_cue(clause)
        pending_locative = dangling
        if ambiguous or crosses_locative:
            uncertain_plural = True
            continue
        if _FIGURE_HEIGHT_PREFIX.match(clause) and _NEGATED.match(clause):
            # A negative scale relation witnesses a person; it cannot count
            # as an affirmative absence. Positive clauses use the normal
            # owner/count logic for any additional actor cues.
            generic_person = True
            continue
        if scope.absence:
            counts.add(0)
            continue
        if _NEGATED.match(clause) or _DENIED_IDENTITY.fullmatch(clause):
            continue
        if scope.live_roster:
            counts.add(len(scope.live_roster))
            distinct = True
            continue
        from .actor_roster import pair_setting
        if pair_setting(clause):
            counts.add(2)
            distinct = True
            continue
        if _PAIR_IDENTITY.search(clause):
            counts.add(2)
            distinct = True
        if side := _SIDE_IDENTITY.match(clause):
            sides.add(side["side"])
        if _OTHER_IDENTITY.match(clause) or _RELATIVE_ACTOR.fullmatch(clause):
            other_mentions += 1
            if generic_person:
                counts.add(2)
                distinct = True
            else:
                uncertain_plural = True
        if _MULTI_PERSON.search(clause) or _VAGUE_COUNT.search(clause):
            uncertain_plural = True
            continue
        count_matches = list(_EXACT_COUNT.finditer(clause))
        if count_matches:
            for match in count_matches:
                value = _number_value(match['number'])
                if value is None or value < 1:
                    uncertain_plural = True
                elif value == 1:
                    generic_person = True
                else:
                    counts.add(value)
                    # 新识别的「名」可核对显式名单；不凭这一量词新增
                    # 多人默认角色。原有个/位、双人路径保持兼容。
                    if match['classifier'] == '名':
                        uncertain_plural = True
        elif re.search(r'双人', clause):
            counts.add(2)
        elif re.search(r'单人(?:肖像|人像|照)', clause):
            counts.add(1)
        elif re.search(_PERSON, clause) or re.search(r'人像摄影', clause):
            # A person classifier followed by an unparsed descriptor must not
            # silently fall through to the generic single-person inference.
            vague = re.search(_VAGUE_QUANTITY + r'[^，,；;。]{0,12}' + _PERSON, clause)
            unparsed = re.search(r'(?P<number>' + _COUNT_NUMBER + r')(?:位|名)[^，,；;。]{0,12}' + _PERSON, clause)
            if vague or (unparsed and _number_value(unparsed['number']) != 1):
                uncertain_plural = True
            else:
                generic_person = True
    if sides == {"左","右"}:
        counts.add(2)
        distinct = True
    if unknown_frame or other_mentions > 1:
        # Repeated "another" can introduce a third person, or refer back to
        # the second. Exact total is not yet known.
        return None, True, False, unknown_frame
    # A known number does not prove an individual-to-ID binding.
    uncertain_plural |= distinct
    if len(counts) > 1 or (0 in counts and (generic_person or uncertain_plural)):
        return -1, uncertain_plural, distinct, False
    if counts:
        return next(iter(counts)), uncertain_plural, distinct, False
    if uncertain_plural:
        return None, True, distinct, False
    return (1 if generic_person else None), False, distinct, False


# A bound predicate must stay within a single source slice.  These
# grammatical shapes do not infer prop identity, gaze target geometry, or
# temporal ordering; unknown relations continue through confirmation.
from .gaze_semantics import BOUND_ACTOR_PRONOUN as _BOUND_PRONOUN
_BOUND_GAZE = re.compile(r"(?P<head>视线|目光|眼神)(?:越过镜头|越过相机)?(?:落在|落向|停在|看向|望向|看着|注视|追随|直视)(?P<target>[一-龥]{1,20})")
_BOUND_RELATION = re.compile(r"然后|随后|接着|同时|并且|并(?=低头|转身|回头|闭眼|抬头|举手|放下|微笑)|但是|还是|或者|之前|之后|因为|转身|回头|闭眼|挥手|放下|微笑|大笑|不|没|未|别|禁止")
_BOUND_WAVE = re.compile(r"(?:左手|右手|双手)(?:轻轻|自然|缓缓|微微)?(?:挥手|招手)")
_BOUND_ADJUST = re.compile(r"(?:正|正在)?把[一-龥]{0,12}(?:领口|袖口|衣摆|围巾)(?:理好|整理好|拉好|抚平)")
_BOUND_RECEIVER = re.compile(r"(?:身上|脸上|面部|肩部)的(?:主光|补光|轮廓光)(?:却)?(?:是|来自|由)(?:窗外|门外|墙面|天窗|天空)(?:的)?(?:冷光|暖光|自然光|阳光|天光|反射光|柔光|硬光|灯光)")
_BOUND_SPEECH = re.compile(r"(?:和|与|跟)(?:镜头外|画外)的(?:朋友|同伴|某人|人)(?:说话|交谈)")
_OTHER_REFERENT = re.compile(r"朋友|同伴|行人|路人|游客|人群|另一人|对方")
_FEMALE_CUE = re.compile(r"女"+ROLE_NOUN+r"|女性|女子|女生|女孩|女士|女人")
_MALE_CUE = re.compile(r"男"+ROLE_NOUN+r"|男性|男子|男生|男孩|男士|男人")


_DEPICTED_GAZE_PREFIX = re.compile(
    r"(?:视线|目光|眼神)?(?:看向|望向|注视|看着|凝视)"
    r"(?:(?:墙上|墙面上)(?:的)?|(?:一|1)(?:幅|张|面|尊)(?:的)?)*"
)


def _represented_gaze(clause: str, entity: _EntityScope, *, predicate_start: int = 0):
    if entity.ambiguous or entity.dangling or len(entity.represented) != 1:
        return None
    start, end = entity.represented[0]
    pronoun = _BOUND_PRONOUN.match(clause) if predicate_start == 0 else None
    if start <= predicate_start or end != len(clause):
        return None
    if not _DEPICTED_GAZE_PREFIX.fullmatch(clause, pronoun.end() if pronoun else predicate_start, start):
        return None
    return (pronoun, (start, end))


def _gender_evidence(text: str):
    matches = [(m, gender) for pattern, gender in ((_FEMALE_CUE,"female"), (_MALE_CUE,"male"))
               for m in pattern.finditer(text)]
    if len({gender for _, gender in matches}) != 1 or not matches:
        return None
    return matches[0]


def _depicted_target_value(text: str) -> str | None:
    # A single depicted individual may be named by a gender noun. Group
    # descriptions and ambiguous/unknown genders are not a singular target.
    if (_VAGUE_COUNT.search(text) or _REPRESENTED_PAIR.search(text)
            or any(_number_value(m["number"]) != 1 for m in _EXACT_COUNT.finditer(text))):
        return None
    identity = list(_IDENTITY.finditer(text))
    if len(identity) != 1 or not (gender := _gender_evidence(identity[0].group())):
        return None
    return "depicted_man" if gender[1] == "male" else "depicted_woman"


def initial_locative_actor(clauses):
    """Prove the first grammatical subject of a standalone creative brief.

    A bare third-person pronoun with a complete physical location establishes
    a new fictional singleton only when the entire brief has no independent,
    depicted or otherwise ambiguous person reference. It does not identify a
    real-world person or authorize changing a supplied reference identity.
    """
    if not clauses or not re.match(r"(?:她|他)(?:在|位于|于)",clauses[0]):
        return None
    first=clauses[0]
    if _recognition_view(first)!=first or clause_modality(first):
        return None
    place=_predicate_place(first,1)
    if not place or place.end()!=len(first):
        return None
    for raw in clauses:
        view=_recognition_view(raw)
        scope=_entity_scope(view)
        physical=scope.physical
        if (scope.ambiguous or scope.dangling or scope.represented
                or _VAGUE_COUNT.search(physical) or _MULTI_PERSON.search(physical)
                or _OTHER_REFERENT.search(physical)
                or _FRAME_UNCERTAINTY.search(physical)
                or any(m.group()!="人物" for m in _IDENTITY.finditer(physical))
                or any(_number_value(m["number"])!=1 for m in _EXACT_COUNT.finditer(physical))
                or re.search(r"(?:她|他)(?:本人|自己|的(?:朋友|同伴|家人|亲人|孩子|同事|姐妹|兄弟))",physical)
                or re.search(r"参考图|参考人物|原人物|照片中|同一个人|同一人|原照|原图|换脸",physical)
                or re.match("他" if first[0]=="她" else "她",physical)):
            return None
    return first[0], place.group()


def _unique_actor_scope(sources, current, owners, pronoun=None, *, depicted_target=False):
    """Only an explicit, uniquely compatible physical referent can bind.

    Return None if there is no affirmative actor evidence, False for actual
    ambiguous/conflicting reference, and True for a proven singleton.
    Count constraints alone are insufficient to prove coreference.
    """
    if len(owners) != 1:
        return False
    identities = []
    other = represented = False
    for part in sources:
        view = _recognition_view(part.text)
        label = _label(view)
        if label and label[0] != "appearance":
            continue
        entity = _entity_scope(view)
        physical = entity.physical
        # The current exact gaze operand is a target, not an antecedent.
        # Earlier represented actors still make ordinary pronouns ambiguous.
        represented |= entity.ambiguous or entity.dangling
        if entity.represented and not (depicted_target and part is current):
            # A marked self reference with the opposite, proved gender of
            # every depicted antecedent can select the sole real actor.
            # Ordinary pronouns, same-gender or unknown depictions stay
            # ambiguous rather than guessing who is meant.
            if pronoun and pronoun["self"]:
                desired="female" if pronoun["gender"]=="她" else "male"
                for a,b in entity.represented:
                    cue=_gender_evidence(view[a:b])
                    if not cue or cue[1]==desired:
                        represented=True
            else:
                represented=True
        # The current finite gaze predicate has a target, not a new
        # antecedent. Other human mentions in context remain ambiguous.
        if part is not current:
            # The word 游客 inside a named 女游客/男游客 is the
            # established actor, not evidence of a second participant.
            identity_ranges=[m.span() for m in _IDENTITY.finditer(physical)]
            from .semantic_domains import background_population
            from .gaze_semantics import anonymous_gaze_target
            other |= (not background_population(physical) and not anonymous_gaze_target(physical) and any(
                not any(a<=m.start() and m.end()<=b for a,b in identity_ranges)
                for m in _OTHER_REFERENT.finditer(physical)))
        if clause_modality(part.text) or _NEGATED.match(physical):
            continue
        if _VAGUE_COUNT.search(physical) or _MULTI_PERSON.search(physical):
            return False
        if any(_number_value(m["number"]) != 1 for m in _EXACT_COUNT.finditer(physical)):
            return False
        identities.extend((part.offsets[0]+m.start(), m.group())
                          for m in _IDENTITY.finditer(physical)
                          if m.group() != "人物")
    if not identities and (initial:=initial_locative_actor([p.text for p in sources])):
        identities.append((sources[0].offsets[0], "女性" if initial[0]=="她" else "男性"))
    if represented or len(identities) > 1:
        return False
    if other and not (pronoun and pronoun["self"]):
        return False
    if not identities or identities[0][0] >= current.offsets[0]:
        return None
    if pronoun:
        cue = _FEMALE_CUE if pronoun["gender"] == "她" else _MALE_CUE
        if not cue.search(identities[0][1]):
            return False
    return True


def source_pronoun_operand(text, sources, current, owners, *, scope=None):
    """Replay the parser's singleton referent proof for a complete operand.

    Field values alone never establish ownership. The returned offset
    refers to the untouched original source slice, not normalized prose.
    """
    from .goal_claims import local_question
    raw = current.text
    pronoun = _BOUND_PRONOUN.match(raw)
    witness = current.witness((0, len(raw)))
    if (not pronoun or not witness or text[witness.start:witness.end] != raw
            or _recognition_view(raw) != raw or clause_modality(raw)
            or local_question(text, witness.start, raw)):
        return None
    if scope is None:
        scope = _unique_actor_scope(sources, current, owners, pronoun)
    return pronoun.end() if scope is True else None


def source_pronoun_gaze(text, sources, current, owners, *, scope=None):
    from .gaze_semantics import pronoun_gaze_fact
    atom = pronoun_gaze_fact(current.text)
    return atom if atom and source_pronoun_operand(text,sources,current,owners,scope=scope)==atom[0] else None


def source_pronoun_hand(text, sources, current, owners, *, scope=None):
    from .semantic_domains import hand_gesture_atom
    start = source_pronoun_operand(text,sources,current,owners,scope=scope)
    if start is not None and (tail := current.text[start:]) and not _BOUND_RELATION.search(tail):
        if atom := hand_gesture_atom(tail):
            return start, atom
    return None


@dataclass(frozen=True)
class _WardrobeCorrection:
    excluded: tuple[int,int] | None = None
    replacement: tuple[int,int] | None = None
    operand: tuple[int,int] | None = None
    contradictory: bool = False
    superseded: tuple[tuple[int,int], ...] = ()
    replacement_text: str | None = None


# Author-edit grammar, not a physical clothing-change verb. A bare
# chronological sequence (先穿...后来换上...) stays outside this transaction.
_WARDROBE_REVISION = r"(?:后来|现在|最终|最后)?改(?:成|为)"
_WARDROBE_WRITE_COLOR = r"(?:衣服|服装|衣物)(?:颜色|主色)?(?:先)?(?:写成|写为|写|设为|指定为)"
_WARDROBE_WEAR = r"(?:身穿|穿着|穿)"


def has_wardrobe_revision(text):
    return isinstance(text,str) and bool(re.search(_WARDROBE_REVISION,text))


def _wardrobe_corrections(text, sources, owners):
    """Proved same-owner, same-domain correction across exact adjacent clauses.

    Revocation differs from exclusion, and an edit instruction differs from
    a chronological changing-clothes event. Require an authored initial
    garment (or explicit wardrobe-color write) and a known final operand.
    """
    if (len(owners)!=1 or not (has_wardrobe_revision(text) or "不是" in text or "并非" in text)
            or any((label:=_label(part.text)) and label[0]=="clothing" for part in sources)):
        return {}
    from .semantic_domains import named_garment
    from .wardrobe_precision_vocabulary import canonical_wardrobe_color
    from .goal_claims import local_question
    from .author_facts import scoped_clauses
    uncertain = [(start,start+len(word)) for start,word,pending in scoped_clauses(text) if pending]
    def certain(part):
        return not any(lo<=part.offsets[-1] and part.offsets[0]<hi for lo,hi in uncertain)
    def admissible(part):
        return (certain(part) and _recognition_view(part.text)==part.text
                and not clause_modality(part.text)
                and not local_question(text,part.offsets[0],part.text)
                and _unique_actor_scope(sources,part,owners) is not False)
    def adjacent(first,second):
        return bool(re.fullmatch(r"\s*[，,]\s*",text[first.offsets[-1]+1:second.offsets[0]]))
    def initial(phrase, *, combined=False):
        for domain,prefix,reader in (("garment",_WARDROBE_WEAR,named_garment),
                                     ("color",_WARDROBE_WRITE_COLOR,canonical_wardrobe_color)):
            tail=(r"(?P<old>.+?)(?P<new_clause>"+_WARDROBE_REVISION+r"(?P<new>.+))"
                  if combined else r"(?P<old>.+)")
            if (match:=re.fullmatch(prefix+tail,phrase)) and reader(match["old"]) and (
                    not combined or reader(match["new"])):
                return domain,match,reader
        return None
    result = {}
    for index,part in enumerate(sources):
        phrase = part.text
        if part.offsets[0] in result or not admissible(part):
            continue
        combined_revision=initial(phrase,combined=True)
        revision=combined_revision or initial(phrase)
        if revision:
            _,match,reader=revision
            # Consume only a contiguous, certain series of revision clauses
            # of the same operand domain. The first edit may be inline with
            # the old operand; every intermediate edit becomes source history.
            previous=part
            chain=[]
            if combined_revision:
                chain.append((part,match,match.span("new_clause")))
            for following in sources[index+1:]:
                replacement=re.fullmatch(_WARDROBE_REVISION+r"(?P<new>.+)",following.text)
                if (not replacement or not adjacent(previous,following)
                        or not admissible(following) or not reader(replacement["new"])):
                    break
                chain.append((following,replacement,(0,len(following.text))))
                previous=following
            if chain:
                final=chain[-1][1]["new"]
                history={part.offsets[0]:[match.span("old")]}
                for following,replacement,_ in chain[:-1]:
                    history.setdefault(following.offsets[0],[]).append(replacement.span("new"))
                for origin,spans in history.items():
                    result[origin]=_WardrobeCorrection(superseded=tuple(spans),replacement_text=final)
                following,replacement,new_clause=chain[-1]
                origin=following.offsets[0]
                result[origin]=_WardrobeCorrection(
                    replacement=new_clause,operand=replacement.span("new"),
                    superseded=tuple(history.get(origin,())),replacement_text=final)
                continue
        combined = re.fullmatch(r"(?:不是|并非)(?P<old>.+?)(?P<new_clause>而是(?P<new>.+))",phrase)
        if combined:
            old,new = named_garment(combined["old"]),named_garment(combined["new"])
            if old and new:
                result[part.offsets[0]] = _WardrobeCorrection(
                    (0,combined.start("new_clause")),combined.span("new_clause"),
                    combined.span("new"),(old.kind,old.color)==(new.kind,new.color))
            continue
        excluded = re.fullmatch(r"(?:不是|并非)(?P<old>.+)",phrase)
        if not excluded or index+1 == len(sources):
            continue
        next_part = sources[index+1]
        separator = text[part.offsets[-1]+1:next_part.offsets[0]]
        if not re.fullmatch(r"\s*[，,]\s*",separator):
            continue
        if not admissible(next_part):
            continue
        replacement = re.fullmatch(r"(?:而是|是)(?P<new>.+)",next_part.text)
        if not replacement:
            continue
        old,new = named_garment(excluded["old"]),named_garment(replacement["new"])
        if old and new:
            same = (old.kind,old.color)==(new.kind,new.color)
            result[part.offsets[0]] = _WardrobeCorrection(excluded=(0,len(phrase)),contradictory=same)
            result[next_part.offsets[0]] = _WardrobeCorrection(replacement=(0,len(next_part.text)),
                                                              operand=replacement.span("new"),contradictory=same)
    return result


def _parse_text(text: str, owners: list[str], *, routed_starts: frozenset[int] = frozenset(), subject_bindings: dict | None = None, allow_initial_actor=True) -> dict:
    fields, evidence, conflicts, unresolved, positive, negative = {}, [], [], [], [], []
    clause_sources = _clause_sources(text, routed_starts=routed_starts)
    from .actor_roster import explicit_pair_gaze_graph, pair_setting, has_named_gaze_head, explicit_side_roster, mutual_side_gaze
    side_roster=explicit_side_roster(text)
    side_actors={row.entity.start:row for row in side_roster}
    side_gaze=mutual_side_gaze(text,side_roster)
    pair_graph = explicit_pair_gaze_graph(text)
    pair_actors = {row.entity.start:row for row in pair_graph.actors} if pair_graph else {}
    if pair_graph:
        # Rejoin only the exact source spans of the independently proved
        # actor clauses; the ordinary single-actor token splitter may have
        # separated an identity from its following camera target.
        full = _SourceSlice.from_text(text)
        rejoined=[]
        for part in clause_sources:
            position=part.offsets[0]
            if row := pair_actors.get(position):
                rejoined.append(full.cut(position,row.predicate.end))
            elif not any(row.entity.start < position < row.predicate.end for row in pair_actors.values()):
                rejoined.append(part)
        clause_sources=rejoined
    clauses = [source.text for source in clause_sources]
    roster_bindings = {}
    unbound_roster = False
    from .goal_claims import local_question
    if subject_bindings is not None:
        # Match an entire explicitly enumerated roster, never a guessed
        # sequence of scene IDs, quoted actors or partial assignments.
        rosters=[]
        for part in clause_sources:
            view=_recognition_view(part.text)
            scope=_entity_scope(view)
            if (scope.live_roster and view==part.text and not clause_modality(part.text)
                    and not local_question(text,part.offsets[0],part.text)):
                rosters.append({f"entity:{part.offsets[a]}" for a,b in scope.live_roster})
        if pair_graph:
            rosters.append({r.entity_id for r in pair_graph.actors})
        if side_roster:
            rosters.append({r.entity_id for r in side_roster})
        if (len(rosters)==1 and set(subject_bindings)==rosters[0] and len(subject_bindings)==len(owners)
                and set(subject_bindings.values())==set(owners)):
            roster_bindings=dict(subject_bindings)
        else:
            conflicts.append({"code":"subject_binding_conflict","path":"subjects",
                              "message":"主体映射必须与同一明确真人名单的原文实体 ID 和声明主体一一对应。"})
    from .goal_claims import figure_height_claims, _FIGURE_HEIGHT_PREFIX
    from .portrait_motion import kind, HEADS, face_claims
    from .portrait_cues import named_light_tokens
    from .literal_polarity import literal_polarities, polarity_conflict
    from .gaze_semantics import CAMERA_AVOIDANCE
    face_sizes = {piece for _, piece, _, _ in face_claims({"goal": text})}
    from .joint_geometry import design_height_claim
    scale_claims = {row.start: row for row in figure_height_claims({"goal": text})
                    if row.height is not None or row.excluded_height is not None or design_height_claim(row.constraint)}
    scales = {row.text for row in scale_claims.values()}
    from .palette_intent import regional_color_clause, carrier_declared, surface_palette_value, merge_regional_palette
    labelled = {_label(c)[0] for c in clauses if _label(c) and not regional_color_clause(c)}
    deferred_surface_colors=[]
    background_color=background_role=background_literal=None
    from .temporal_capture import groups as capture_groups
    frames = capture_groups(text,clause_sources,owners)
    temporal_parts = {start: group for group in frames for start,_ in group.parts}
    corrections = _wardrobe_corrections(text,clause_sources,owners)
    initial_actor=initial_locative_actor(clauses) if allow_initial_actor and len(owners)==1 else None
    identity_fragments=[]
    identity_sources: list[AuthorSpan] = []
    author_atoms: list[AuthorAtom] = []
    negative_sources: list[tuple[str, AuthorSpan]] = []
    source = _SourceSlice.from_text("")
    clause, covered, actor_only = '', set(), set()
    shot_directions = set()
    standalone_directions = []
    visible_literals = []
    deferred_landmark_context=[]
    delivery_dimensions = None
    delivery_evidence = []

    def cover(phrase, *, bounds=None):
        # Coverage follows the rule's local source match, not all occurrences
        # of a repeated string. Ambiguous repeats remain unaccounted for.
        if interval := source.locate(phrase, bounds=bounds):
            covered.update(range(*interval))
        return interval

    def add_unresolved(row):
        # Preserve the old public question shape (its optional span is clause
        # relative). Bind its absolute occurrence at the point it is raised.
        if row.get("clause") == source.text and "span" in row:
            start, end = row["span"]
            part = source.cut(start, end).strip(' ，,；;')
            if part.text == row.get("text") and part.offsets:
                witness = part.witness((0, len(part.text)), "uncertain")
                if witness:
                    row["_source_spans"] = [witness]
                    unresolved.append(row)
                    return
        if interval := source.locate(row.get("text", "")):
            witness = source.witness(interval, "uncertain")
        else:
            witness = None
        row["_source_spans"] = [witness] if witness else []
        unresolved.append(row)

    def gender_atom(part):
        if len(owners) != 1 or not _IDENTITY.fullmatch(part.text):
            return
        if gender := _gender_evidence(part.text):
            match, canonical = gender
            if witness := part.witness(match.span()):
                author_atoms.append(AuthorAtom(_subject_path(owners[0],"appearance"),
                                               "identity.gender",canonical,witness))

    def depicted_gaze_atom(gaze, predicate_start=0):
        pronoun, target_bounds = gaze
        start = pronoun.end() if pronoun else predicate_start
        target = source.witness(target_bounds)
        witness = source.witness((start,len(clause)))
        if target and witness and (canonical := _depicted_target_value(target.text)):
            author_atoms.append(AuthorAtom(_subject_path(owners[0],"gaze"),
                                           "gaze.target",canonical,witness,"depicted",target))

    def remember_identity(phrase, part, *, dedupe=True):
        if not dedupe or phrase not in identity_fragments:
            identity_fragments.append(phrase)
        if part.text != phrase:
            return
        # A single identity may contain a separately owned hairstyle.
        # Record the remaining exact runs, not a fabricated joined interval.
        identity_sources.extend(part.runs((0,len(part.text))))
        gender_atom(part)

    def remember_negative(value, bounds):
        negative.append(value)
        if witness := source.witness(bounds, "negated"):
            negative_sources.append((value, witness))

    def wardrobe_atoms(path,value,interval, *, superseded=False):
        from .semantic_domains import wardrobe_value_atoms
        if not isinstance(value,str) or not interval:
            return
        a,b = interval
        local = source.text[a:b]
        start = local.find(value)
        if start<0 or local.find(value,start+1)>=0:
            return
        start += a
        for axis,canonical,lo,hi in wardrobe_value_atoms(value):
            if witness := source.witness((start+lo,start+hi)):
                author_atoms.append(AuthorAtom(path,axis,canonical,witness,
                                               modality="corrected" if superseded else "asserted"))

    def put(path, value, phrase, *, append=False, bounds=None, source_spans=None):
        if path=="scene" and isinstance(value,str) and value==phrase and source_spans is None:
            # A bounded physical environmental modifier and the actual
            # place are separate scene roles, not an opaque invented location.
            for role, pattern in (("atmosphere",r"(?:在|位于|于)?(?P<modifier>晨雾|薄雾|轻雾|雨雾|雾气|雾)(?:中|里|内)的(?P<place>.+)"),
                                  ("weather",r"(?P<modifier>海风|微风|山风)(?:吹过|掠过)(?P<place>.+)")):
                if role in labelled:
                    continue
                contextual_place = re.fullmatch(pattern,value)
                if contextual_place and (place:=_location_body(value,contextual_place.start("place"))) and place.end()==len(value):
                    interval = source.locate(phrase,bounds=bounds)
                    if interval and source.witness(interval):
                        cover(phrase,bounds=interval)
                        for axis, group in ((role,"modifier"),("scene","place")):
                            a,b=contextual_place.span(group)
                            put(axis,contextual_place[group],contextual_place[group],append=append,
                                bounds=(interval[0]+a,interval[0]+b))
                        return
        if path=="light":
            from .portrait_cues import local_light_relation,receiver_scope
            relation=local_light_relation(value)
            if relation and (relation["kind"] in ("source_receiver","shadow_placement","transmission")
                             or relation["kind"]=="named_receiver" and relation.get("receivers")):
                unique=owners[0] if len(owners)==1 else None
                for receiver in relation.get("receivers",(relation["receiver"],)):
                    reference=re.match(r"(她|他)(?:的)?",receiver)
                    if (receiver_scope(receiver,unique) is None or
                            reference and not _unique_actor_scope(clause_sources,source,owners,_BOUND_PRONOUN.fullmatch(reference[1]))):
                        add_unresolved({"text":phrase,"reason":"受光部位尚未绑定唯一明确的真人；请明确受光主体。"})
                        return
            if relation and relation["kind"]=="reflected_appearance" and relation.get("actor"):
                reference=_BOUND_PRONOUN.fullmatch(relation["actor"])
                if not _unique_actor_scope(clause_sources,source,owners,reference):
                    add_unresolved({"text":phrase,"reason":"人物身后的倒影位置尚未绑定唯一真人；保留原文，请明确主体。"})
                    return
        if path == 'camera.angle':
            from .shot_semantics import placed_camera_reference, implicit_body_height_reference
            reference = placed_camera_reference(value)
            if (reference and not _unique_actor_scope(clause_sources,source,owners,_BOUND_PRONOUN.fullmatch(reference))
                    or implicit_body_height_reference(value) and len(owners)!=1):
                add_unresolved({'text':phrase,'reason':'相机相对人体的高度尚未绑定唯一明确的真人；请明确参照人物。'})
                return
        if path == 'camera.angle' and (axes := camera_axes(value)) is not None and axes.conflict:
            from .shot_semantics import metric_camera_height_match
            reason = ('相机离地高度无法确定或不是有效正数；请明确米或厘米值，原文保留。'
                      if metric_camera_height_match(value) and axes.metric_height is None
                      else '镜头俯仰方向或明确角度存在矛盾或无法确定；请明确方向和角度，原文保留。')
            add_unresolved({'text':phrase,'reason':reason})
            return
        if path in ('camera.lens_mm','camera.equivalent_focal_mm') and value is None:
            add_unresolved({'text':phrase,'reason':'焦距数值无效或含糊；请明确正数毫米值，原文保留。'})
            return
        if path == 'aspect_ratio':
            directions = ratio_directions(_recognition_view(phrase))
            ratio = re.fullmatch(r'([1-9][0-9]{0,5}):([1-9][0-9]{0,5})', str(value))
            mismatch = ratio and (('横幅' in directions and int(ratio[1]) <= int(ratio[2]))
                                  or ('竖幅' in directions and int(ratio[1]) >= int(ratio[2])))
            if len(directions) > 1 or mismatch:
                conflicts.append({'code':'request_conflict','path':path,
                                  'message':'横幅/竖幅与明确宽高比不一致，请选定一个。','values':[phrase,value]})
                return
        if path == 'framing' and isinstance(value, str):
            if oriented := directional_frame(value):
                shot_directions.add(oriented[1])
                value = oriented[2]
            value = canonical_frame(value)
        row = _record(value)
        if path in fields and fields[path]['value'] != value:
            if path == 'camera.angle' and (joined := join_angle(fields[path]['value'], value)):
                row['value'] = joined
            elif path == 'framing' and (joined := joined_frame_axes(fields[path]['value'], value)):
                row['value'] = joined
            elif (path=="camera.orientation" and isinstance(fields[path]["value"],dict) and isinstance(value,dict)
                  and all(fields[path]["value"][axis]==value[axis] for axis in fields[path]["value"].keys() & value.keys())):
                row["value"]={**fields[path]["value"],**value}
            elif path=="camera.distance":
                from .camera_intent import camera_control, camera_control_matches
                control=camera_control(value)
                previous=camera_control(fields[path]["value"])
                if control and camera_control_matches(control,fields[path]["value"]):
                    row["value"]=fields[path]["value"]
                elif previous and camera_control_matches(previous,value):
                    row["value"]=value
                else:
                    conflicts.append({"code":"request_conflict","path":path,
                                      "message":"拍摄距离要求冲突，请核实同一距离与参照。",
                                      "values":[fields[path]["value"],value]})
                    return
            elif append and isinstance(value,str) and isinstance(fields[path]['value'],str):
                if value not in fields[path]['value'].split('；'):
                    row['value']=fields[path]['value']+'；'+value
            elif path=="palette" and append and (joined:=merge_regional_palette(fields[path]["value"],value)):
                row["value"]=joined
            else:
                message = ("机位高度、水平位置或俯仰要求冲突，请分别选定位置与镜头方向。" if path == "camera.angle"
                           else "同一请求给出不同值，请选定一个。")
                conflicts.append({'code':'request_conflict','path':path,'message':message,
                                  'values':[fields[path]['value'],value]})
                return
        fields[path] = row
        interval = cover(phrase, bounds=bounds) if source_spans is None else None
        if interval and path.startswith(('subjects.','character.')) and not path.endswith('.pose'):
            # Event/wardrobe/eye-target phrases are actor-owned, not
            # environmental facts. A locative pose may supply real shared
            # scene context, so its source is deliberately not masked here.
            actor_only.update(range(*interval))
        if source_spans is None:
            witness = source.witness(interval, "negated" if path == "negative" else "affirmed") if interval else None
            source_spans = [witness] if witness else []
            if interval and witness is None:
                # A current value assembled across a deleted original span
                # is a provisional interpretation, not an established fact.
                # Ask about the surviving runs; do not invalidate the
                # independently recorded negative predicate between them.
                parts = source.runs(interval,"uncertain")
                if parts:
                    unresolved.append({
                        "text":text[parts[0].start:parts[-1].end],
                        "reason":"删减后的字段词片并非连续原文；请核实实际字段归属。",
                        "_source_spans":parts,
                    })
        # Private witnesses feed the receipt. Candidate evidence retains its
        # established public shape; no second public facts schema.
        evidence.append({'path':path,'phrase':phrase,'kind':'literal', 'owner':path.split('.')[1] if path.startswith('subjects.') else 'character' if path.startswith('character.') else 'frame',
                         '_source_spans':source_spans})
        if len(owners)==1 and path == _subject_path(owners[0],"clothing"):
            wardrobe_atoms(path,value,interval)
        if path=="light":
            from .portrait_cues import source_first_relation,contextual_direct_exclusion,scoped_source_receivers,source_receiver_values
            if any(source_first_relation(w.text) or contextual_direct_exclusion(w.text) for w in source_spans):
                relations=scoped_source_receivers(text)
                for w in source_spans:
                    for relation in relations:
                        if relation["span"]!=(w.start,w.end):
                            continue
                        bound=source_receiver_values(relation,owners[0] if len(owners)==1 else None)
                        if bound:
                            source_id,axis,canonical,role=bound
                            lo,hi=relation["target_span"]
                            target=AuthorSpan(w.text[lo:hi],w.start+lo,w.start+hi,"affirmed")
                            author_atoms.append(AuthorAtom(path,axis,canonical,
                                AuthorSpan(w.text,w.start,w.end,"negated" if relation["negative"] else "affirmed"),
                                scope_owner=source_id,target=target,object_role=role))
        if len(owners)==1 and path == _subject_path(owners[0],"hand_gesture"):
            from .semantic_domains import hand_endpoint_atoms
            for hand_witness in source_spans:
                if hand_witness.state!="affirmed":
                    continue
                for side,axis,canonical,role,(lo,hi) in hand_endpoint_atoms(hand_witness.text):
                    target=AuthorSpan(hand_witness.text[lo:hi],hand_witness.start+lo,hand_witness.start+hi,"affirmed")
                    author_atoms.append(AuthorAtom(path,axis,canonical,hand_witness,
                        scope_owner=f"{owners[0]}.{side}_hand",target=target,object_role=role))
    def person(axis, value, phrase, *, append=False, bounds=None, source_spans=None):
        if len(owners)==1:
            from .author_facts import daily_activity_parts
            if axis=="action" and isinstance(value,str) and phrase==value:
                parts=daily_activity_parts(value)
                if (len(parts)>1 and all(key not in labelled for key,_,_ in parts)
                        and (interval:=source.locate(phrase,bounds=bounds))):
                    # Compound activity channels share source and owner,
                    # not a fabricated support or object binding.
                    cover(phrase,bounds=interval)
                    for key,literal,(a,b) in parts:
                        put(_subject_path(owners[0],key),literal,literal,append=True,
                            bounds=(interval[0]+a,interval[0]+b))
                    return True
            put(_subject_path(owners[0],axis),value,phrase,append=append,bounds=bounds,source_spans=source_spans)
            return True
        return False
    def project_actor_location(relation):
        a,b = relation.predicate
        if relation.axis not in labelled:
            phrase = clause[a:b]
            person(relation.axis, phrase, phrase, append=True,bounds=(a,b))
        # A later local pose/stop is not a replacement of an already
        # established setting. Preserve legacy known location appends.
        if "scene" not in labelled and (relation.legacy or not field_text(fields,"scene")):
            a,b = relation.anchor
            anchor = clause[a:b]
            put("scene",anchor,anchor,append=True,bounds=(a,b))
    from .person_defaults import current_identity_view
    def identify_physical_person(view, *, local_start=0):
        view = current_identity_view(view)
        known = False
        match = _IDENTITY.search(view)
        if match:
            a,b = match.start()+local_start, match.end()+local_start
            if cover(match[0], bounds=(a,b)) and match[0] != '人物':
                identity = re.sub(_HAIR_PHRASE, '', match[0])
                part = source.cut(a,b).without([m.span() for m in re.finditer(_HAIR_PHRASE,match[0])])
                remember_identity(identity,part)
                known = True
        age = re.search(_AGE_PHRASE, view)
        if age and (not match or age[0] not in match[0]):
            a,b = age.start()+local_start, age.end()+local_start
            if cover(age[0], bounds=(a,b)):
                remember_identity(age[0],source.cut(a,b),dedupe=False)
                known = True
        if hair := re.search(_HAIR_DESCRIPTION + '|' + _HAIR_PHRASE, view):
            if 'hair' not in labelled:
                person('hair', hair[0], hair[0],bounds=(hair.start()+local_start,hair.end()+local_start))
            known = True
        return known

    pending_locative = False
    rejected_eye_states=set(retracted_closed_eyelid_spans(text))
    for source in clause_sources:
        original = source.text
        clause = original
        covered=set()
        actor_only=set()
        modality = clause_modality(clause)
        if (initial_actor and source is clause_sources[0] and "scene" not in labelled
                and "appearance" not in labelled and not local_question(text,source.offsets[0],clause)):
            gender,place=initial_actor
            witness=source.witness((0,1))
            if witness:
                identity_fragments.append("女性" if gender=="她" else "男性")
                identity_sources.append(witness)
                author_atoms.append(AuthorAtom(_subject_path(owners[0],"appearance"),
                    "identity.gender","female" if gender=="她" else "male",witness,scope_owner=owners[0]))
                cover(gender,bounds=(0,1))
                put("scene",place,place,bounds=(1,len(clause)))
                continue
        if frame := temporal_parts.get(source.offsets[0]):
            current=frame.current
            if current is None:
                add_unresolved({"text":original,"reason":"先后阶段尚未明确选定同一幅图的当前瞬间；保留原文，不把前后动作合并。"})
            elif source.offsets[0]==frame.parts[0][0]:
                path=_subject_path(owners[0],current.axis)
                witnesses=[AuthorSpan(current.raw,*current.span,"affirmed")]
                if frame.selector:
                    witnesses.append(AuthorSpan(text[slice(*frame.selector)],*frame.selector,"affirmed"))
                if current.axis in labelled:
                    add_unresolved({"text":original,"reason":"已存在独立标签和时间阶段选择；请明确同一画面的最终字段。"})
                else:
                    put(path,current.raw,current.raw,source_spans=witnesses)
                    positive.append(current.raw)
            continue
        if modality!="alternative" and local_question(text, source.offsets[0], original):
            add_unresolved({"text":original, "reason":"问句不作为已确定的人像动作、比例或机位。"})
            continue
        if modality is None and re.fullmatch(RATIO_DIRECTION,clause):
            # Direction is an independent constraint, not a numeric ratio.
            # Resolve it only once explicit aspect or canvas values are known.
            standalone_directions.append(source)
            continue
        # A true capture-intention introducer is syntax, not an unrecognized
        # field label. Keep its exact source in the receipt and only enter
        # the real actor parser when the immediate following noun is proved.
        if len(owners)==1 and modality is None:
            intro=_PHOTO_REQUEST_PREAMBLE.match(clause)
            if intro and _IDENTITY.match(clause,intro.end()):
                source=source.cut(intro.end())
                clause,covered,actor_only=source.text,set(),set()
            elif source.offsets[0]==0 and (label:=re.match(r"(?:提示文字|提示词)[:：]\s*",clause)):
                # A prompt heading is not a rendered text carrier if the
                # complete immediate body is an unquoted real actor/place.
                # Ambiguous labels or standalone caption text remain pending.
                identity=_IDENTITY.match(clause,label.end())
                if (identity and _recognition_view(clause)==clause
                        and (place:=_predicate_place(clause,identity.end())) and place.end()==len(clause)):
                    source=source.cut(label.end())
                    clause,covered,actor_only=source.text,set(),set()
        if len(owners)==1 and modality is None and (qualified:=qualified_exterior(clause)):
            identity,relation,offset=qualified
            if "scene" not in labelled and "pose" not in labelled:
                identify_physical_person(identity.group())
                for key in ("venue","outer"):
                    a,b=relation.span(key)
                    put("scene",relation[key],relation[key],append=True,bounds=(offset+a,offset+b))
                a,b=relation.span("verb")
                person("pose",relation["verb"][0]+"着",relation["verb"],bounds=(offset+a,offset+b))
                a,b=relation.span("excluded")
                remember_negative(relation["excluded"],(offset+a,offset+b))
            else:
                add_unresolved({"text":clause,"reason":"已存在独立场景或姿态字段，请明确同一人物的外部位置；原文保留。"})
            continue
        if setting := pair_setting(clause):
            count,place,pose=setting
            # The count is an explicit source requirement, not a subject ID.
            if "scene" not in labelled:
                anchor=clause[slice(*place)]
                put("scene",anchor,anchor,append=True,bounds=place)
            if pair_graph and source.offsets[0]==pair_graph.setting.start:
                if roster_bindings:
                    if pose:
                        for actor in pair_graph.actors:
                            owner=roster_bindings[actor.entity_id]
                            phrase=clause[slice(*pose)]
                            put(_subject_path(owner,"pose"),phrase,phrase,bounds=pose)
                else:
                    unbound_roster=True
                    hints="；".join(f"{r.entity_id}（{r.entity.text}）" for r in pair_graph.actors)
                    add_unresolved({"path":"subjects","text":clause,"inferred_count":2,
                                    "reason":"已识别两个实际主体的原文主语；请声明 subjects 并用 subject_bindings 逐一绑定："+hints+"。不按顺序猜测。"})
            elif not roster_bindings and (not owners or has_named_gaze_head(text)):
                unbound_roster=True
                if owners:
                    add_unresolved({"path":"subjects","text":clause,"inferred_count":2,
                                    "reason":"明确两人，但各自主语与视线关系尚未完整消歧；请分别声明主体及精确视线，不默认性别或绑定。"})
            continue
        if side_actor := side_actors.get(source.offsets[0]):
            if source.offsets[-1]+1==side_actor.clause.end:
                from .person_defaults import complete_identity
                owner=roster_bindings.get(side_actor.entity_id)
                appearance_path=_subject_path(owner,"appearance") if owner else None
                clothing_path=_subject_path(owner,"clothing") if owner else None
                base_offset=side_actor.entity.start
                ident=side_actor.identity
                gender_match,_=_gender_evidence(ident.text)
                witness=source.witness((ident.start-base_offset+gender_match.start(),ident.start-base_offset+gender_match.end()))
                author_atoms.append(AuthorAtom(appearance_path,"identity.gender",side_actor.gender,witness,
                                               entity=side_actor.entity,scope_owner=owner))
                for axis,canonical,witness in side_actor.garment_witnesses():
                    author_atoms.append(AuthorAtom(clothing_path,axis,canonical,witness,
                                                   entity=side_actor.entity,scope_owner=owner))
                if owner:
                    completed=complete_identity(ident.text,goal=ident.text)
                    put(appearance_path,completed,ident.text,bounds=(ident.start-base_offset,ident.end-base_offset))
                    if completed!=ident.text and field_text(fields,appearance_path)==completed:
                        fields[appearance_path]["source"]="intent:literal + default:person"
                    garment=side_actor.clothing
                    put(clothing_path,garment.text,clause[ident.end-base_offset:],bounds=(ident.end-base_offset,len(clause)))
                    # Being on the left/right describes placement, not a
                    # portrait appearance. Do not invent an anchor or size.
                    prefix=clause[:ident.start-base_offset]
                    add_unresolved({"path":"layout","text":prefix,"reason":"人物归属已绑定；请保留该人物的明确画面方向并核对实际布局。"})
                else:
                    unbound_roster=True
                    hints="；".join(f"{r.entity_id}（{r.entity.text}）" for r in side_roster)
                    add_unresolved({"path":"subjects","text":clause,"inferred_count":2,
                                    "reason":"已识别两个侧向真人的独立身份与服装；请声明 subjects 并用 subject_bindings 逐一绑定："+hints+"。不按顺序猜测。"})
                continue
        if side_gaze and source.offsets[0]==side_gaze[0].start and source.offsets[-1]+1==side_gaze[0].end:
            predicate,target=side_gaze
            for actor,other in ((side_roster[0],side_roster[1]),(side_roster[1],side_roster[0])):
                owner=roster_bindings.get(actor.entity_id)
                path=_subject_path(owner,"gaze") if owner else None
                canonical=f"subject:{roster_bindings[other.entity_id]}" if owner else other.entity_id
                author_atoms.append(AuthorAtom(path,"gaze.target",canonical,predicate,
                                               "live_subject",target,actor.entity,owner,target_entity=other.entity))
                if owner:
                    put(path,{"target":canonical,"description":predicate.text},predicate.text,bounds=(0,len(clause)))
            if not roster_bindings:
                add_unresolved({"path":"subjects","text":clause,"inferred_count":2,"reason":"已识别两位源实体的相互注视；请先明确主体绑定，不推断场景 ID。"})
            continue
        if actor := pair_actors.get(source.offsets[0]):
            if source.offsets[-1]+1==actor.predicate.end:
                from .person_defaults import complete_identity
                owner=roster_bindings.get(actor.entity_id)
                appearance_path=_subject_path(owner,"appearance") if owner else None
                gaze_path=_subject_path(owner,"gaze") if owner else None
                gender_match,_=_gender_evidence(actor.entity.text)
                witness=source.witness(gender_match.span())
                author_atoms.append(AuthorAtom(appearance_path,"identity.gender",actor.gender,witness,
                                               entity=actor.entity,scope_owner=owner))
                target_entity=pair_graph.target_entity(actor)
                if target_entity:
                    target_id=f"entity:{target_entity.start}"
                    canonical=f"subject:{roster_bindings[target_id]}" if owner else target_id
                    role="live_subject"
                else:
                    canonical="camera:lens"
                    role="camera"
                author_atoms.append(AuthorAtom(gaze_path,"gaze.target",canonical,actor.predicate,
                                               role,actor.target,actor.entity,owner,target_entity=target_entity))
                if owner:
                    end=actor.entity.end-actor.entity.start
                    completed=complete_identity(actor.entity.text,goal=actor.entity.text)
                    put(appearance_path,completed,actor.entity.text,bounds=(0,end))
                    if completed!=actor.entity.text and field_text(fields,appearance_path)==completed:
                        fields[appearance_path]["source"]="intent:literal + default:person"
                    put(gaze_path,{"target":canonical,"description":actor.predicate.text},actor.predicate.text,
                        bounds=(end,len(clause)))
                continue
        if correction := corrections.get(source.offsets[0]):
            if correction.contradictory:
                conflicts.append({"code":"request_conflict","path":_subject_path(owners[0],"clothing"),
                                  "message":"更正前后的服装条件相同，无法确定排除与保留。","values":[clause]})
                continue
            for a,b in correction.superseded:
                wardrobe_atoms(_subject_path(owners[0],"clothing"),clause[a:b],(a,b),superseded=True)
            if correction.excluded:
                a,b = correction.excluded
                remember_negative(clause[a:b],(a,b))
            if correction.replacement and correction.operand:
                a,b = correction.replacement
                lo,hi = correction.operand
                garment = clause[lo:hi]
                person("clothing",garment,clause[a:b],bounds=(a,b))
                positive.append(garment)
            continue
        from .author_facts import HAND_SUPPORT_EXCLUSION
        if len(owners)==1 and modality is None and (HAND_SUPPORT_EXCLUSION.fullmatch(clause) or HEADWEAR_EXCLUSION.fullmatch(clause)):
            remember_negative(clause,(0,len(clause)))
            continue
        from .shot_semantics import FRAME_LEVEL_ROLL
        if FRAME_LEVEL_ROLL.fullmatch(clause):
            put("camera.orientation",{"roll_deg":0},clause)
            continue
        from .camera_intent import camera_control
        if control:=camera_control(clause):
            if (not control.valid or control.reference and
                    not _unique_actor_scope(clause_sources,source,owners,_BOUND_PRONOUN.fullmatch(control.reference))):
                add_unresolved({"text":clause,"reason":"机位位置、拍摄距离、对焦距离或旋转轴的数值、方向及参照须明确有效；保留原文。"})
                continue
            put(control.path,control.value,clause)
            continue
        from .atlas_scene_plan import landmark_context_claim, landmark_background_blur_claim
        from .portrait_cues import FACE_SHARP_CLAIM
        from .palette_intent import accessory_accent_claim
        from .author_facts import PERSON_FIRST
        from .author_facts import chair_book_activity
        from .semantic_domains import page_corner_claim, page_corner_value, current_book_turn, book_turn_before
        if modality is None and (activity:=chair_book_activity(clause)):
            if ("pose" not in labelled and "action" not in labelled and
                    _unique_actor_scope(clause_sources,source,owners)):
                a,b=activity[0]
                person("pose",clause[a:b],clause[a:b],bounds=(a,b))
                a,b=activity[1]
                person("action",clause[a:b],clause[a:b],append=True,bounds=(a,b))
            else:
                add_unresolved({"text":clause,"reason":"椅背承托与翻书动作须归属唯一明确人物。"})
            continue
        if modality is None and (corner:=page_corner_claim(clause)):
            if ("hand_gesture" not in labelled and _unique_actor_scope(clause_sources,source,owners)
                and ("书页" in corner["target"] or (book_turn_before(clause_sources,source,owners)
                     and current_book_turn(field_text(fields,_subject_path(owners[0],"action")))))):
                person("hand_gesture",page_corner_value(clause),clause,append=True,bounds=(0,len(clause)))
            else:
                add_unresolved({"text":clause,"reason":"手指捏住的一角尚未绑定唯一人物与当前实际书页。"})
            continue
        from .shot_language import shadow_diagonal_claim, shadow_face_position
        if modality is None and shadow_diagonal_claim(clause):
            if "composition" not in labelled and "light" not in labelled:
                put("composition","对角线构图",clause,bounds=(0,len(clause)))
                put("light",clause,clause,append=True,bounds=(0,len(clause)))
            else:
                add_unresolved({"text":clause,"reason":"明确的光影构图载体需与已有构图及光线一致。"})
            continue
        if modality is None and shadow_face_position(clause):
            if "light" not in labelled and _unique_actor_scope(clause_sources,source,owners):
                put("light",clause,clause,append=True,bounds=(0,len(clause)))
            else:
                add_unresolved({"text":clause,"reason":"阴影与面部的关系须绑定唯一实际人物。"})
            continue
        if modality is None and (soft:=landmark_background_blur_claim(clause)):
            if "scene" not in labelled and "focus" not in labelled:
                put("scene",soft["place"],soft["place"],append=True,bounds=soft.span("place"))
                put("focus",clause,clause,append=True,bounds=(0,len(clause)))
            else:
                add_unresolved({"text":clause,"reason":"背景载体和轻柔焦外效果需与已有场景、对焦设置一致。"})
            continue
        if modality is None and FACE_SHARP_CLAIM.fullmatch(clause):
            if "focus" not in labelled and _unique_actor_scope(clause_sources,source,owners):
                put("focus",clause,clause,append=True,bounds=(0,len(clause)))
            else:
                add_unresolved({"text":clause,"reason":"面部清晰层须绑定唯一实际人物；请明确对焦主体。"})
            continue
        if modality is None and (accent:=accessory_accent_claim(clause)):
            if "ornament" not in labelled and "garment_palette" not in labelled and _unique_actor_scope(clause_sources,source,owners):
                person("ornament",accent["item"],accent["item"],append=True,bounds=accent.span("item"))
                person("garment_palette",clause,clause,append=True,bounds=(0,len(clause)))
            else:
                add_unresolved({"text":clause,"reason":"局部强调色需绑定唯一真人及明确佩戴载体。"})
            continue
        if modality is None and landmark_context_claim(clause):
            deferred_landmark_context.append(source)
            continue
        if len(owners)==1 and modality is None and re.fullmatch(PERSON_FIRST,clause):
            # First-read geometry uses the same exact source claim.
            continue
        # A complete camera control has an optical predicate, not an actor's
        # negated action (e.g. 镜头不仰也不俯 denotes zero pitch).
        if re.fullmatch(_ANGLE_CLAUSE, clause):
            put('camera.angle', clause, clause)
            positive.append(clause)
            continue
        from .gaze_semantics import literal_gaze_fact, negative_gaze_operands, object_gaze_fact
        if modality is None and len(owners)==1 and _recognition_view(clause)==clause:
            group=negative_gaze_operands(clause)
            atom=literal_gaze_fact(clause)
            if ((group or atom and not atom[1])
                    and _unique_actor_scope(clause_sources,source,owners)):
                if group:
                    for raw,lo,hi,_ in group:
                        remember_negative(raw,(lo,hi))
                else:
                    remember_negative(clause,(0,len(clause)))
                continue
            if (object_fact:=object_gaze_fact(clause)) and object_fact[1] and "gaze" not in labelled and _unique_actor_scope(clause_sources,source,owners):
                person("gaze",clause,clause,bounds=(0,len(clause)))
                positive.append(clause)
                continue
        if modality == "optional" and _complete_actor_operand(clause):
            # The author permits, but does not require, the predicate.
            # Its complete original text remains in the goal and receipt.
            continue
        if modality or _relation_controls(clause)[1]:
            if modality=="conditional" and _unique_actor_scope(clause_sources,source,owners):
                from .author_facts import conditional_arms
                from .semantic_domains import conditional_actor_atoms
                if arms:=conditional_arms(clause):
                    condition=source.witness(arms.span("condition"))
                    scope=source.witness((0,len(clause)))
                    if condition and scope:
                        for branch in ("then","else"):
                            if not arms[branch]:
                                continue
                            offset=arms.start(branch)
                            for axis,canonical,lo,hi in conditional_actor_atoms(arms[branch]):
                                if witness:=source.witness((offset+lo,offset+hi)):
                                    path={"wardrobe.garment":"clothing","wardrobe.color":"clothing",
                                          "hand.hold":"hand_gesture","hands.state":"hand_gesture"}.get(axis,axis)
                                    author_atoms.append(AuthorAtom(_subject_path(owners[0],path),axis,canonical,witness,
                                        modality="conditional",condition=condition,branch=branch,condition_scope=scope))
            if modality=="alternative" and _unique_actor_scope(clause_sources,source,owners):
                from .semantic_domains import conditional_actor_atoms
                if arms:=alternative_arms(clause):
                    scope=source.witness((0,len(clause)))
                    connector=source.witness(arms.span("connector"))
                    if scope and connector:
                        for branch in ("left","right"):
                            offset=arms.start(branch)
                            for axis,canonical,lo,hi in conditional_actor_atoms(arms[branch]):
                                if witness:=source.witness((offset+lo,offset+hi)):
                                    path={"wardrobe.garment":"clothing","wardrobe.color":"clothing",
                                          "hand.hold":"hand_gesture","hands.state":"hand_gesture"}.get(axis,axis)
                                    author_atoms.append(AuthorAtom(_subject_path(owners[0],path),axis,canonical,witness,
                                        modality="uncertain",branch=branch,choice_scope=scope,choice_connector=connector))
            reason = ("两个备选尚未选定；保留原文，先明确一个方案，不自动采用动作、道具或构图。"
                      if modality=="alternative" else
                      "条件或未知信息尚未确定；保留原文，不作为无条件事实或排除项。" if modality else
                      "并列动作或否定范围尚未明确；保留原句，请确认同一画面的动作关系。")
            start = 0
            if len(owners) == 1 and (identity := _IDENTITY.match(clause)):
                identify_physical_person(identity.group())
                start = identity.end()
            add_unresolved({"text":clause[start:], "clause":clause,
                            "span":[start,len(clause)], "reason":reason})
            continue
        from .author_facts import BOTH_HANDS_VISIBLE
        if len(owners)==1 and BOTH_HANDS_VISIBLE.fullmatch(clause) and "occlusion" not in labelled:
            put("occlusion",clause,clause)
            continue
        if len(owners)==1 and clause=="同时保持":
            from .semantic_domains import hand_atom
            preceding=[part.text for part in clause_sources if part.offsets[-1]<source.offsets[0]]
            contacts=[hand_atom(part) for part in preceding[-2:]]
            if len(contacts)==2 and all(contacts):
                # The two contact predicates are already exact current
                # fields; retain their simultaneous timing as authored
                # prose rather than inventing a third action.
                continue
        if prefix := REQUIREMENT_PREFIX.match(clause):
            tail = clause[prefix.end():].strip()
            if REQUIREMENT_PREFIX.match(tail):
                add_unresolved({"text":clause, "reason":"重复限制修饰语尚未明确；保留原文，不猜测其要求。"})
                continue
            # Keep the requirement modifier in the original source and
            # field; it is an authored exclusivity qualifier, not filler.
            # Actor classification normalizes it only for predicate matching.
        # Local visual colour/light clauses are complete domains, not
        # location nouns. Surface roles are resolved only after the actual
        # explicit scene/depth carrier has been parsed (independent order).
        if regional := regional_color_clause(clause):
            if regional["kind"]=="surface":
                deferred_surface_colors.append((source,regional))
            elif background_color is not None and (regional["color"]!=background_color
                    or background_role and regional["role"] and background_role!=regional["role"]):
                conflicts.append({"code":"request_conflict","path":"palette",
                                  "message":"同一未分区背景的明确色相或色彩角色冲突；请分别声明区域或选定颜色。",
                                  "values":[background_literal,regional["literal"]]})
            else:
                value=regional["literal"]
                if background_color==regional["color"]:
                    existing=fields["palette"]["value"]
                    if regional["role"] in (None,background_role):
                        value=existing
                    elif isinstance(existing,str) and background_literal in existing.split("；"):
                        # A role refinement supplies missing specificity,
                        # not a second redundant copy of the same hue.
                        value="；".join(regional["literal"] if item==background_literal else item
                                       for item in existing.split("；"))
                        fields["palette"]["value"]=value
                        background_literal=regional["literal"]
                else:
                    background_literal=regional["literal"]
                background_color=regional["color"]
                background_role=regional["role"] or background_role
                put("palette",value,clause,append=True,bounds=(0,len(clause)))
            continue
        light_label=_label(clause)
        tint_value=light_label[1] if light_label and light_label[0]=="light" else clause
        if tint:=tinted_receiver_relation(tint_value):
            if tint["receiver"]!="背景" and not _unique_actor_scope(clause_sources,source,owners):
                add_unresolved({"text":clause,"reason":"明确的面部光色尚未绑定唯一真人；请确认受光主体。"})
            else:
                put("light",tint_value,clause,append=True,bounds=(0,len(clause)))
            continue
        from .semantic_domains import wardrobe_color_exclusion, wardrobe_color_claim, background_anchor, background_population
        if wardrobe_color_claim(clause):
            if "clothing" not in labelled and _unique_actor_scope(clause_sources,source,owners):
                person("clothing",clause,clause,bounds=(0,len(clause)))
            else:
                add_unresolved({"text":clause,"reason":"服装颜色需绑定唯一明确真人及服饰字段；原文保留。"})
            continue
        if len(owners)==1 and (excluded_color := wardrobe_color_exclusion(clause)):
            # Scope the exclusion to the actual actor's clothes, never to
            # a same-colored object or the frame's global palette.
            remember_negative(clause,(0,len(clause)))
            if witness := source.witness((0,len(clause)),"negated"):
                author_atoms.append(AuthorAtom("negative","wardrobe.color",excluded_color,witness,
                                               scope_owner=owners[0]))
            continue
        if "depth" not in labelled and background_population(clause):
            put("depth",clause,clause,append=True,bounds=(0,len(clause)))
            continue
        if "depth" not in labelled and (anchor := background_anchor(clause)):
            put("depth",clause,clause,append=True,bounds=(0,len(clause)))
            if witness := source.witness((0,len(clause))):
                author_atoms.append(AuthorAtom("depth","object",anchor,witness,scope_owner="background"))
            continue
        if FIRST_READ.fullmatch(clause.strip()):
            # A reading preference is not permission to add a physical
            # landmark, new setting, light or person. Preserve original
            # intent pending the existing layout/confirmation contract.
            add_unresolved({"text":clause,"reason":"第一阅读目标需与可见画面锚点核对；原文保留，不作为场景事实。"})
            continue
        if literal_axis := _visible_text_clause(clause):
            if literal_axis != "scene" and len(owners) != 1:
                add_unresolved({"text":clause,"reason":"服装文字需要唯一服装所属人物，原文保留。"})
            else:
                visible_literals.append((literal_axis, source))
            continue
        from .delivery_contract import delivery_pixel_claim, delivery_pixel_dimensions
        size = delivery_pixel_claim(clause)
        if size or ((key := _LABEL_PREFIX.match(clause)) and key[0].rstrip("：: ").strip() in _DELIVERY_LABELS):
            if size and (dimensions := delivery_pixel_dimensions(size)):
                if delivery_dimensions is not None and delivery_dimensions != dimensions:
                    conflicts.append({"code":"request_conflict","path":"production.delivery","message":"交付分辨率不同，请选定一组宽高。","values":[delivery_dimensions,dimensions]})
                else:
                    delivery_dimensions = dimensions
                    if witness := source.witness(size.span("size"), "affirmed"):
                        delivery_evidence.append(witness)
            else:
                add_unresolved({"text":clause,"reason":"请填写明确且有效的像素宽×高。原文保留。"})
            continue
        label=_label(clause)
        if label:
            pending_locative = False
            path,value=label
            if not value:
                add_unresolved({'path':path,'text':clause,'reason':'标签已明确，请填写对应的具体值。'})
                continue
            if path == "framing" and (front := front_framing(value)):
                if len(owners) != 1:
                    add_unresolved({"text":clause,"reason":"正面朝向需绑定唯一真人；请分别声明景别与人物朝向。"})
                    continue
                literal = source.locate(value)
                put("framing", front[2], clause)
                if literal:
                    person("body_orientation", front[1], front[1], bounds=(literal[0],literal[0]+len(front[1])))
                positive.append(clause)
                continue
            if path == "camera.angle":
                from .shot_semantics import labeled_camera_value
                key = re.split(r"[:：]",clause,maxsplit=1)[0].strip()
                value = labeled_camera_value(key,value)
                if value is None:
                    add_unresolved({'path':path,'text':clause,'reason':'明确的机位高度和镜头俯仰分别需要各自的有效值；原文保留。'})
                    continue
            if path in ('framing', 'aspect_ratio') and (partial := _token_run(_recognition_view(value))) and partial[1] is not None:
                add_unresolved({'text':clause,'reason':'取景或画幅后的余词未明确归属；请分开填写。原文仍保留。'})
                continue
            if path in ('framing', 'aspect_ratio') and (pair := _frame_pair(_recognition_view(value))):
                put('framing',pair[0],clause)
                put('aspect_ratio',pair[1],clause)
                positive.append(clause)
                continue
            if path in ('camera.lens_mm','camera.equivalent_focal_mm'):
                equivalent_lens = _equivalent_lens_match(value)
                if equivalent_lens and path == 'camera.lens_mm':
                    add_unresolved({'text':clause,'reason':'等效焦距和物理焦距须分开填写；使用 等效焦距：50mm 或 实际焦距：25mm。'}); continue
                lens = equivalent_lens or re.fullmatch(rf'({NUMBER_TOKEN})\s*{_FOCAL_UNIT}?(?:定焦)?(?:镜头)?(' + _ANGLE_CLAUSE + r')?',value,re.I)
                if not lens or focal_number(lens[1]) is None:
                    add_unresolved({'text':clause,'reason':'焦距填写数字毫米，可明确实际焦距或等效焦距。'}); continue
                value=focal_number(lens[1])
                if lens[2]: put('camera.angle',lens[2],clause)
            if path == 'aspect_ratio':
                value=_ratio_value(value, explicit=True)
            if path == 'framing':
                positive_shot=re.sub(r'(?:不要|禁止|避免|不是|非|不)(?:全身|半身|面部特写|大特写)','',value)
                if '全身' in positive_shot and re.search(r'半身|面部特写|大特写',positive_shot):
                    conflicts.append({'code':'request_conflict','path':'framing',
                                      'message':'单幅景别同时要求全身与局部近取，请明确一个。','values':[value]})
                    continue
            if path == "action" and len(owners) == 1:
                predicate = actor_predicate(value,0,owners[0])
                from .author_facts import STATIC_SEATED
                if STATIC_SEATED.fullmatch(value) or (predicate and predicate.axis == "pose" and predicate.end == len(value)):
                    path = "pose"
            if path=='clothing' and _HELD_OBJECT.match(str(value)):
                # 道具不进服装字段：指路 wardrobe accessory 或场景物件声明。
                add_unresolved({'text':clause,'reason':'伞、箱、包等手持物件不是服装；请用 ds wardrobe 配饰或场景物件声明，避免画成穿在身上。'})
                continue
            if path=='appearance' and isinstance(value,str) and _IDENTITY.fullmatch(value):
                from .person_defaults import complete_identity
                original_identity=value
                value=complete_identity(value,goal=text)
                known=person(path,value,clause)
                if known and (bounds := source.locate(original_identity)):
                    gender_atom(source.cut(*bounds))
                if known and value!=original_identity:
                    fields[_subject_path(owners[0],path)]["source"]="intent:literal + default:person"
            else:
                known=person(path,value,clause) if path in _SUBJECT_LABELS else True
            if path not in _SUBJECT_LABELS: put(path,value,clause)
            if not known:
                add_unresolved({'text':clause,'reason':'人物字段需明确唯一主体，或使用 subjects.<id>.* 精确字段。'})
            else: positive.append(clause)
            continue
        masked = _recognition_view(clause)
        if _LABEL_PREFIX.match(masked):
            add_unresolved({'text':clause,'reason':'未识别此字段标签；请使用 schema --summary 查找明确字段，原文仍保留。'})
            continue
        run = _token_run(masked)
        if run and run[1] is not None and any(axes & {'aspect_ratio','camera.lens_mm','camera.equivalent_focal_mm'} for _, _, axes in run[0]):
            add_unresolved({'text':clause,'reason':'紧接取景或镜头参数的余词未明确归属；请将独立控制和其他意图分开。原文仍保留。'})
            continue
        bound = [(m.end(), axes) for pattern, axes in _TOKEN_PATTERNS
                 if (m := pattern.match(masked)) and _OBJECT_TAIL.match(masked[m.end():])]
        if bound and any(axes & {'aspect_ratio','framing','camera.lens_mm','camera.equivalent_focal_mm','light'} for _, axes in bound):
            add_unresolved({'text':clause,'reason':'控制词可能修饰画内物件，未转换为独立画面参数。原文仍保留。'})
            continue
        if represented_frame_clause(masked) and masked == clause:
            # The existing visible carrier owns this shot description. It
            # is not a second live actor or a framing directive for this shot.
            if "scene" not in labelled:
                put("scene", clause, clause, append=True)
            else:
                add_unresolved({"text":clause,"reason":"画内载体描述需与已标注场景合并；不改本镜景别。"})
            continue
        entity = _entity_scope(masked)
        physical, embedded = entity.physical, bool(entity.represented)
        ambiguous, dangling = entity.ambiguous, entity.dangling
        if _BACKGROUND_PARTICIPANT.fullmatch(masked):
            if 'scene' not in labelled:
                put('scene',clause,clause,append=True)
            continue
        if _OFFFRAME_PARTICIPANT.search(physical):
            if len(owners) == 1 and _OFFFRAME_GAZE.fullmatch(masked) and "gaze" not in labelled:
                person("gaze",clause,clause)
                continue
            physical = _OFFFRAME_PARTICIPANT.sub(lambda m: "\uffff" * len(m.group()),physical)
            if len(owners) == 1 and _has_person_cue(physical):
                identify_physical_person(physical)
            add_unresolved({'text':clause,'reason':'画外参与者不是主体；保留原文，待确认视线和动作关系，不为画外人物填充身份。'})
            continue
        crosses_locative = pending_locative and _has_person_cue(physical)
        pending_locative = dangling
        if ambiguous or crosses_locative:
            add_unresolved({'text': clause, 'reason': '照片、屏幕等画内人物的归属未能按明确范围区分；请声明实际人物。原句仍保留。'})
            if 'scene' not in labelled:
                put('scene', clause, clause, append=True)
            continue
        if masked != clause:
            # For mixed free prose, preserve the whole environmental clause
            # only when its non-literal context establishes that domain. We
            # intentionally do not derive person/action fields from a quoted
            # span or guess how parenthetical instructions bind.
            if ('scene' not in labelled and not _NEGATED.match(masked)
                    and not _COMPLEX_NEGATION.search(masked)
                    and not _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub('', masked))
                    and (_ENVIRONMENT.search(masked) or _EMBEDDED.search(masked))):
                put('scene', clause, clause, append=True)
            else:
                add_unresolved({'text': clause, 'reason': '带引号或括注的原句保留；请明确所属视觉字段，画内文字不按控制项解析。'})
            continue
        if entity.live_roster:
            # A proven roster gives distinct source entities, not a mapping
            # to named scene IDs. Keep the location and each literal gender;
            # preserve the owner-binding question and never apply by order.
            if entity.roster_place and "scene" not in labelled:
                a,b = entity.roster_place
                put("scene",clause[a:b],clause[a:b],append=True,bounds=(a,b))
            hints=[]
            missing_binding=False
            for a,b in entity.live_roster:
                mention = source.cut(a,b)
                if not (gender := _gender_evidence(mention.text)) or not (entity_span := mention.witness((0,len(mention.text)))):
                    missing_binding=True
                    continue
                match,canonical=gender
                entity_id=f"entity:{entity_span.start}"
                owner=roster_bindings.get(entity_id)
                hints.append(f"{entity_id}（{mention.text}）")
                path=None
                if owner:
                    from .person_defaults import complete_identity
                    path=_subject_path(owner,"appearance")
                    completed=complete_identity(mention.text,goal=mention.text)
                    put(path,completed,mention.text,bounds=(a,b))
                    if completed != mention.text and field_text(fields,path)==completed:
                        fields[path]["source"]="intent:literal + default:person"
                else:
                    missing_binding=True
                if witness := mention.witness(match.span()):
                    author_atoms.append(AuthorAtom(path,"identity.gender",canonical,witness,entity=entity_span,scope_owner=owner))
            if missing_binding:
                unbound_roster=True
                add_unresolved({"path":"subjects","text":clause,"inferred_count":len(entity.live_roster),"reason":"已识别实际人物名单；请在 plan JSON 中声明 subjects，并用 subject_bindings 将以下原文实体逐一绑定到主体 ID："+"；".join(hints)+"。不按顺序猜测。"})
            continue
        if entity.exclusive_live and len(owners) == 1:
            place, identity = entity.exclusive_live
            if "scene" not in labelled:
                put("scene", clause[slice(*place)], clause[slice(*place)], append=True, bounds=place)
            identify_physical_person(physical[slice(*identity)], local_start=identity[0])
            continue
        # Exact visual targeting: use the same represented span that count
        # and identity exclusion consumed. Do not bind a predicate whose
        # subject is represented, or an ambiguous compound target.
        if embedded and len(owners) == 1 and "gaze" not in labelled:
            gaze = _represented_gaze(clause, entity)
            if gaze and _unique_actor_scope(clause_sources, source, owners, gaze[0],
                                           depicted_target=True) is True:
                person("gaze", clause, clause, bounds=(0,len(clause)))
                depicted_gaze_atom(gaze)
                positive.append(clause)
                continue
        # Scope is proved before routing a pronoun, not by stripping its
        # prefix and allowing the ordinary broad fallback to guess an owner.
        if re.match(r"(?:她|他)的(?:朋友|同伴|家人|亲人|孩子|同事|姐妹|兄弟)",clause):
            add_unresolved({"text":clause,"reason":"该动作可能属于另一人；请明确动作主体。"})
            continue
        from .gaze_semantics import unresolved_gaze_target
        if not embedded and unresolved_gaze_target(clause):
            add_unresolved({"text":clause,"reason":"视线声明了画外目标但未给可识别的画外方向；请明确直视镜头或画外方向。"})
            continue
        if (pronoun := _BOUND_PRONOUN.match(clause)) or _BOUND_GAZE.match(clause):
            scope = _unique_actor_scope(clause_sources, source, owners, pronoun)
            tail = clause[pronoun.end():] if pronoun else clause
            if (scope is False or (_BOUND_GAZE.match(tail) and _BOUND_RELATION.search(tail))
                    or (pronoun and _HAND_START.match(tail) and _BOUND_RELATION.search(tail))):
                add_unresolved({"text":clause,"reason":"指代主体或动作关系尚未唯一明确；保留原文。"})
                continue
            if scope:
                raw_bounds = (0,len(clause))
                polarities = literal_polarities(tail)
                if pronoun and HEADWEAR_EXCLUSION.fullmatch(tail):
                    remember_negative(tail,raw_bounds)
                    continue
                if pronoun and polarities and not polarities[0][2]:
                    remember_negative(tail,raw_bounds)
                    continue
                exact = source_pronoun_gaze(text, clause_sources, source, owners, scope=scope)
                if exact and exact[2] and "gaze" not in labelled:
                    target = exact[1]
                    value = {"target": target, "description": clause} if target == "camera:lens" else clause
                    person("gaze", value, clause, bounds=raw_bounds)
                    positive.append(clause)
                    continue
                gaze = _BOUND_GAZE.fullmatch(tail)
                gaze_text = tail
                if gaze:
                    # The target is authored prose, not a new actor ID.
                    gaze_text = re.sub(r"^(?:视线|目光|眼神)", "", tail)
                facts = literal_polarities(gaze_text)
                if (gaze or any(f[0]=="gaze" and f[2] for f in facts)) and "gaze" not in labelled:
                    # Keep the established standalone gaze value contract; the
                    # whole authored nominal phrase still owns its source span.
                    # Longer relations (越过镜头, 落在...) retain their full wording.
                    value = (gaze_text if gaze and not pronoun and _GAZE_STANDALONE.fullmatch(tail)
                             else clause)
                    if any(f[:3]==("gaze","camera:lens",True) for f in facts):
                        value = {"target":"camera:lens","description":clause}
                    person("gaze",value,clause,bounds=raw_bounds)
                    positive.append(clause)
                    continue
                if pronoun and _BOUND_RECEIVER.fullmatch(tail) and "light" not in labelled:
                    put("light",clause,clause,append=True,bounds=raw_bounds)
                    positive.append(clause)
                    continue
                if pronoun and "hand_gesture" not in labelled and (
                        source_pronoun_hand(text,clause_sources,source,owners,scope=scope)
                        or _BOUND_WAVE.fullmatch(tail) or
                        (_hand_parts(tail) and not _BOUND_RELATION.search(tail))):
                    person("hand_gesture",clause,clause,append=True,bounds=raw_bounds)
                    positive.append(clause)
                    continue
                if pronoun and (predicate := actor_predicate(tail,0,owners[0])) and predicate.axis not in labelled and not _BOUND_RELATION.search(tail):
                    person(predicate.axis,clause,clause,append=predicate.axis in ("action","hand_gesture","body_balance","footwork") or bool(local_body_state_axis(predicate.text)),bounds=raw_bounds)
                    positive.append(clause)
                    continue
        # Modal/double negatives cannot be converted to an opposite action or
        # a simple exclusion. Preserve the entire original relation for review.
        if len(owners) == 1 and (preamble := _request_actor_start(clause)) and not embedded:
            # Request metatext remains in exact goal/receipt, but does not
            # prevent an immediately following identity from owning syntax.
            source = source.cut(preamble)
            clause, covered, actor_only = source.text, set(), set()
        if len(owners) == 1 and kind(clause) == "foot" and "action" not in labelled:
            positive.append(clause)
            person("action", clause, clause, append=True)
            continue
        if re.fullmatch(r"(?:未知|不明|未定|不确定|待定)(?:的)?(?:手势|动作|姿势|姿态|视线|光线|物件|道具|主体|位置|景别)",clause):
            # Epistemic uncertainty (不明手势) does not mean "exclude the
            # unknown hand gesture". Preserve it as an unanswered axis.
            add_unresolved({'text':clause,'reason':'该项尚未明确；原文保留，不转换为排除项。'})
            continue
        from .figure_scale import FOOTWEAR_FRAME_REQUIREMENT
        if len(owners)==1 and scales and FOOTWEAR_FRAME_REQUIREMENT.fullmatch(clause):
            # The whole-figure geometry has an explicit protected body
            # endpoint. Preserve this exact footwear requirement in goal;
            # no fabricated shoe coordinates or garment style.
            continue
        if len(owners) == 1 and clause in scales:
            # Exact numeric source facts precede the layout solver. A
            # literal plan without a layout cannot claim geometric admission.
            claim = scale_claims.get(source.offsets[0])
            if (claim is not None and claim.height is not None and .01 <= claim.height <= .98
                    and claim.text == clause and (witness := source.witness((0,len(clause))))):
                author_atoms.append(AuthorAtom("layout", "figure.frame_height", claim.height,
                                               witness, scope_owner=owners[0]))
            continue
        if _FIGURE_HEIGHT_PREFIX.match(clause):
            # Unsolved ranges/inequalities/approximations and unknown units
            # remain scale constraints, never a person-absence instruction.
            add_unresolved({'text':clause,'reason':'人物画高约束尚未落实为确定可校验的取值；原文保留。'})
            continue
        from .portrait_cues import contextual_direct_exclusion, scoped_source_receivers
        if contextual_direct_exclusion(clause):
            relation=next((r for r in scoped_source_receivers(text) if r["span"]==(source.offsets[0],source.offsets[-1]+1)
                           and r.get("context_span")),None)
            if relation:
                # The receiver exclusion belongs to the adjacent named
                # direct source, rather than every light in the picture.
                put("light",clause,clause,append=True,bounds=(0,len(clause)))
                continue
        if explicit_light_exclusion(clause):
            remember_negative(clause,(0,len(clause)))
            continue
        from .shot_language import authored_side, authored_face_clearance, authored_gaze_room
        if len(owners)==1 and not embedded:
            if authored_side(clause) and "composition" not in labelled:
                put("composition",clause,clause,bounds=(0,len(clause)))
                continue
            if authored_face_clearance(clause) or authored_gaze_room(clause):
                # Retain the exact goal constraint; geometry must later prove
                # it against actual candidate boxes, not a guessed face crop.
                continue
        if len(owners)==1 and not embedded:
            from .gaze_semantics import directional_gaze_fact
            if (direction := directional_gaze_fact(clause)) and not direction[1]:
                remember_negative(clause,(0,len(clause)))
                continue
        if _COMPLEX_NEGATION.search(clause):
            add_unresolved({'text':clause,'reason':'否定范围、意愿或时态尚未明确；原句保留，不生成相反的动作或排除项。'})
            continue
        identity_prefix = _IDENTITY.match(clause)
        exact_mouth_literal = bool(MOUTH_LITERAL_PATTERN.fullmatch(clause)
            or identity_prefix and MOUTH_LITERAL_PATTERN.fullmatch(clause[identity_prefix.end():]))
        if entity.absence:
            # "无人山谷里的一条溪流" has one negative constraint and a
            # positive environment. Do not send the whole scene to negative.
            absence_text = clause[slice(*entity.absence)]
            remember_negative(absence_text if absence_text.startswith(("现场","实景中","实际场景中"))
                              else '不出现人物', entity.absence)
            end = entity.absence[1] + int(clause[entity.absence[1]:].startswith('的'))
            source = source.cut(end).strip()
            clause = source.text
            if not clause: continue
        elif not exact_mouth_literal and (_PERSON_EXCLUSION.fullmatch(clause) or _NEGATED.match(clause)):
            remember_negative(clause, (0,len(clause))); continue
        if embedded:
            # Keep the full scene description, but only the unmasked physical
            # person's identity is an authored person fact. Never infer a
            # face/age/hair from a person represented in the image.
            if len(owners) == 1 and _has_person_cue(physical):
                identify_physical_person(physical)
                # A same-clause actor followed by a proved locative and
                # exact depicted gaze target needs no anaphora guess.
                if "gaze" not in labelled and (identity := _IDENTITY.match(physical)):
                    location = _actor_location(physical, identity.end())
                    place = _predicate_place(physical, identity.end())
                    end = location.predicate[1] if location else place.end() if place else identity.end()
                    if gaze := _represented_gaze(clause, entity, predicate_start=end):
                        person("gaze", clause[end:], clause[end:], bounds=(end,len(clause)))
                        depicted_gaze_atom(gaze,end)
            put('product' if _product_context(text) else 'scene',clause,original,append=True)
            continue
        if (len(owners) == 1 and clause in ("脸部没有细节", "面部没有细节")
                and any(c in ("侧脸剪影", "人物剪影", "剪影", "完整剪影", "纯剪影", "全身剪影", "局部剪影") for c in clauses)):
            put("light", clause, clause, append=True)
            continue
        inline_negatives = list(_SIGNAL_NEGATION.finditer(clause))
        if inline_negatives and len(owners) != 1:
            add_unresolved({'text':clause,'reason':'局部否定尚未绑定唯一人物；保留原句，不扩大为全局排除项。'})
            continue
        positive_source = source.without([m.span() for m in inline_negatives]).strip() if inline_negatives else source.strip()
        positive_clause = positive_source.text
        # These established visual/material nouns are not negative operators.
        # All other unmatched negative scope stays unparsed, not guessed away.
        if not exact_mouth_literal and _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub('',positive_clause)):
            # A proven positive locative and an independent unresolved
            # suffix are different facts. Do not let epistemic/negative
            # predicates erase the already established location, nor admit
            # any positive motion from the unresolved remainder.
            identity = _IDENTITY.match(clause) if len(owners) == 1 else None
            place = _predicate_place(clause, identity.end() if identity else 0) if identity else None
            if (place and place.end() < len(clause) and "scene" not in labelled
                    and not _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub('', place.group()))):
                identify_physical_person(identity.group())
                put("scene", place.group(), place.group(), append=True)
                add_unresolved({'text':clause[place.end():], 'clause':clause,
                                   'span':[place.end(),len(clause)],
                                   'reason':'后续动作或否定范围尚未明确；保留原文，不转换为正向字段。'})
            else:
                add_unresolved({'text':clause,'reason':'否定范围尚未明确；原句保留，不将其中的动作转为正向字段。'})
            continue
        for rejected in inline_negatives:
            remember_negative(rejected.group(),rejected.span())
        source = positive_source
        clause = positive_clause
        if not clause: continue
        positive.append(clause)
        if len(owners) == 1 and re.match(r'真人(?=穿|身穿|戴|看向|微笑|回头)',clause):
            source = source.cut(2).strip()
            clause = source.text
        elif len(owners) == 1 and (capture := re.match(r'拍(?:摄)?(?=' + _IDENTITY.pattern + r')',clause)):
            source = source.cut(capture.end()).strip()
            clause = source.text
        if len(owners) == 1 and (relative := _RELATIVE_WARDROBE.match(clause)):
            # A separate exact lexical span for the wardrobe. Even if the
            # garment is unknown, never assign its human head and following
            # predicate to clothing. Preserve unrecognized modifier text.
            garment = relative["garment"]
            if (_GARMENT_END.search(garment) and not _HELD_OBJECT.match(garment)
                    and "clothing" not in labelled):
                person("clothing", garment, relative["wear"], bounds=relative.span("wear"))
            else:
                add_unresolved({"text":relative["wear"], "reason":
                                "服饰修饰语尚未明确或已有独立服饰字段；请核实服饰归属。原文保留。"})
            source = source.cut(relative.end()).strip()
            clause, covered, actor_only = source.text, set(), set()
        if local_light_relation(clause):
            put("light",clause,clause,append=True,bounds=(0,len(clause)))
            continue
        if len(owners)==1 and "head_pose" not in labelled and (side_view := re.fullmatch(r"(?P<head>侧脸|侧过脸)(?P<avoid>" + "|".join(CAMERA_AVOIDANCE) + r")",clause)):
            person("head_pose", side_view["head"], side_view["head"], bounds=side_view.span("head"))
            remember_negative(side_view["avoid"], side_view.span("avoid"))
            continue
        if len(owners)==1 and "clothing" not in labelled:
            from .semantic_domains import garment_layer, main_garment
            if main_garment(clause):
                person("clothing",clause,clause,bounds=(0,len(clause)))
                continue
            if garment_layer(clause):
                # 脚踩 also describes physical support. Require an already
                # declared outfit before accepting this clothing idiom.
                if not clause.startswith("脚踩") or field_text(fields,_subject_path(owners[0],"clothing")):
                    person("clothing",clause,clause,append=True,bounds=(0,len(clause)))
                    continue
        if axis := local_body_state_axis(clause):
            if len(owners) == 1 and axis not in labelled:
                person(axis, clause, clause, append=True, bounds=(0,len(clause)))
            else:
                add_unresolved({"text":clause,"reason":"局部体态与重心关系的主体或字段归属尚未明确；保留原文。"})
            continue
        if (_SUPPORT_PREFIX.match(clause) or GROUND_FOOT_CONTACT.fullmatch(clause)
                or LIMB_FOOT_CONTACT.fullmatch(clause)):
            axis = ("footwork" if GROUND_FOOT_CONTACT.fullmatch(clause) or LIMB_FOOT_CONTACT.fullmatch(clause) else
                    "body_balance" if _LOCAL_BALANCE.fullmatch(clause) else None)
            if axis and len(owners) == 1 and axis not in labelled:
                person(axis, clause, clause, append=True, bounds=(0,len(clause)))
            else:
                add_unresolved({"text":clause, "reason":
                                "人体局部支撑或重心关系尚未明确；保留原文，不转换为场景、整体姿势或新增支撑物。"})
            continue
        from .author_facts import NIGHT
        if re.fullmatch(NIGHT,clause) and "time_of_day" not in labelled:
            put("time_of_day",clause,clause)
            continue
        if len(owners) == 1 and clause == "特写" and any(kind(c) == "face" for c in clauses):
            put("framing","面部特写",clause)
            continue
        if len(owners) == 1 and clause in face_sizes and not clause.startswith("头部") and "面部特写" in clauses:
            continue
        if len(owners) == 1 and (HEADS.fullmatch(clause) or re.fullmatch(
                r"(?:身高)?1\d\d(?:cm|厘米)(?:纤细清瘦)?|纤细清瘦", clause, re.I)):
            if "appearance" not in labelled:
                remember_identity(clause,source,dedupe=False)
                continue
        if len(owners) == 1 and clause in ("人物为主", "以人物为主", "人物优先", "突出人物"):
            # A first-read preference is consumed from the goal, not a new
            # actor, location, or an instruction to discard the background.
            continue
        if len(owners) == 1 and (wind := WIND.fullmatch(clause)) and wind[1] != wind[2]:
            put("weather", clause, clause, append=True)
            continue
        if len(owners)==1 and "action" not in labelled and "gaze" not in labelled:
            from .author_facts import PATH_GAZE_PHASE
            if phase:=PATH_GAZE_PHASE.fullmatch(clause):
                person("action",phase["phase"],phase["phase"],append=True,bounds=phase.span("phase"))
                person("gaze",phase["gaze"],phase["gaze"],bounds=phase.span("gaze"))
                continue
        if len(owners) == 1 and (drift := DRIFT.fullmatch(clause)):
            # A style-bearing target can also establish identity; generic
            # hair/garment nouns do not create a new hairstyle or clothing.
            target=drift["targets"]
            if target in ("短发","长发") and "hair" not in labelled:
                person("hair",target,target,bounds=drift.span("targets"))
            put("motion", clause, clause, append=True)
            continue
        # Two complete adjacent domains (place + optical description) are
        # not a single location noun and must not be copied into both fields.
        if len(owners)==1 and "scene" not in labelled and "light" not in labelled:
            optical=re.search(r"(?:"+_LIGHT_CLAUSE+r")\Z",clause)
            if optical and optical.start()>0 and (place:=_location_body(clause,0,optical.start())) and place.end()==optical.start():
                put("scene",place.group(),place.group(),append=True,bounds=place.span())
                put("light",optical.group(),optical.group(),append=True,bounds=optical.span())
                continue
        if len(owners) == 1 and clause in ESTABLISHING:
            put("framing", "远景", clause)
            continue
        if (len(owners) == 1 and clause in ("人物很小", "环境为主")
                and any(c in ESTABLISHING for c in clauses)
                and not any(c in ("人物为主", "人物优先", "突出人物", "以人物为主") for c in clauses)):
            # The environment-first policy uses these words to select a small figure.
            continue
        if len(owners) == 1 and clause in GROUND and "全身" in clauses:
            # The gap is checked against the protected figure, not the focal length.
            continue
        if len(owners) == 1 and clause in scales:
            # The exact height belongs to the layout policy, not clothing or identity.
            continue
        if (only := _ONLY_FRAMING.fullmatch(clause)) and "framing" not in labelled:
            put("framing", only[1], clause)
            continue
        if len(owners) == 1 and (closed_facing := CLOSED_FACING_CAMERA.fullmatch(clause)):
            person("eyelids",{"state":"closed","description":closed_facing["closed"]},closed_facing["closed"],bounds=closed_facing.span("closed"))
            person("head_pose","头部朝向镜头",closed_facing["facing"],bounds=closed_facing.span("facing"))
            continue
        if len(owners) == 1 and _CLOSED_EYELIDS.fullmatch(clause):
            if (source.offsets[0],source.offsets[-1]+1) in rejected_eye_states:
                add_unresolved({"text":original,"reason":"作者已撤销前一眼睑状态，待明确更正后的当前状态；保留原文。"})
            else:
                person("eyelids", {"state":"closed","description":clause}, clause)
            continue
        if _FILM_STYLE.fullmatch(clause) and "style" not in labelled:
            put("style",clause,clause)
            continue
        if (front := front_framing(clause)) and len(owners)==1 and "framing" not in labelled and "body_orientation" not in labelled:
            put("framing",front[2],clause)
            person("body_orientation",front[1],front[1],bounds=front.span(1))
            continue
        if _SHORT_STYLE.fullmatch(clause) and "style" not in labelled:
            put("style", "复古摄影" if "复古" in clause else "胶片感摄影", clause)
            continue
        if len(owners) == 1:
            for recognizes, axis in ((_short_garment, "clothing"), (_SHORT_WAVE.fullmatch, "action"), (_SHORT_HELD.fullmatch, "hand_gesture")):
                if recognizes(clause) and axis not in labelled:
                    person(axis, clause, clause, append=axis in ("action", "hand_gesture"))
                    break
            else:
                axis = None
            if axis is not None:
                continue
            if _EMPTY_HANDS_CONTROL.fullmatch(clause) and "hand_gesture" not in labelled:
                person("hand_gesture", clause, clause)
                continue
            if EMPTY_HAND_CLAUSE.fullmatch(clause) and "hand_gesture" not in labelled:
                person("hand_gesture",clause,clause,append=True)
                continue
            if _SKIN_FINISH_CONTROL.fullmatch(clause):
                person("skin_finish", clause, clause)
                continue
            # The same finite predicate lexicon is used irrespective of an
            # independent comma, a proven unique subject prefix, or a bounded
            # physical place prefix. Unknown tails stay in the residual rather
            # than being swallowed by a scene copy just because a place matched.
            # Common subject-predicate variants retain exact owner evidence.
            # A finite place before the sole actor also establishes the
            # subject/predicate boundary, without letting the place own verbs.
            capture=re.fullmatch(r"(?P<prefix>在|位于|于)(?P<place>.+?)(?:为|给)(?P<actor>"+_IDENTITY.pattern+r")(?:拍摄|拍照)",clause)
            if capture and "scene" not in labelled:
                place=_location_body(clause,capture.start("place"),capture.end("place"))
                if place and place.end()==capture.end("place"):
                    put("scene",place.group(),place.group(),bounds=place.span())
                    identify_physical_person(capture["actor"],local_start=capture.start("actor"))
                    continue
            if (front := _front_actor_place(clause)) and "scene" not in labelled:
                leading_actor,lead_place_end=front
                place = clause[:lead_place_end]
                if lead_place_end < leading_actor.start():
                    # The capture verb is syntax, not part of the setting
                    # or a physical action by the portrayed subject.
                    cover(clause[lead_place_end:leading_actor.start()],bounds=(lead_place_end,leading_actor.start()))
                identify_physical_person(leading_actor.group(),local_start=leading_actor.start())
                put("scene",place,place,append=True,bounds=(0,lead_place_end))
                start=leading_actor.end()
                tail=clause[start:]
                if (predicate:=actor_predicate(clause,start,owners[0])) and predicate.axis not in labelled:
                    person(predicate.axis,predicate.text,predicate.text,bounds=(predicate.start,predicate.end),
                           append=predicate.axis in ("action","hand_gesture","body_balance","footwork") or bool(local_body_state_axis(predicate.text)))
                elif tail:
                    add_unresolved({"text":tail,"clause":clause,"span":[start,len(clause)],
                                       "reason":"主体位置后的复合动作尚未明确；保留原文，不复制到场景。"})
                continue
            identity_match = _IDENTITY.match(clause)
            prefix_end = identity_match.end() if identity_match else 0
            if identity_match and (tail := clause[prefix_end:]):
                if _BOUND_ADJUST.fullmatch(tail) and not _BOUND_RELATION.search(tail) and "hand_gesture" not in labelled:
                    identify_physical_person(identity_match.group())
                    person("hand_gesture",tail,tail,append=True,bounds=(prefix_end,len(clause)))
                    continue
                if (place := _predicate_place(clause,prefix_end)) and _BOUND_SPEECH.fullmatch(clause[place.end():]) and "action" not in labelled and "scene" not in labelled:
                    identify_physical_person(identity_match.group())
                    put("scene",place.group(),place.group(),append=True,bounds=place.span())
                    person("action",clause[place.end():],clause[place.end():],append=True,bounds=(place.end(),len(clause)))
                    continue
            located = _actor_location(clause, prefix_end)
            if located and located.predicate[1] == len(clause):
                if identity_match:
                    identify_physical_person(identity_match.group())
                project_actor_location(located)
                if all(i in covered or clause[i].isspace() for i in range(len(clause))):
                    continue
            # An established static seat can coexist with a finite local
            # hand/object action. The pose may not consume the predicate.
            if (seat:=SEATED_SUPPORT_PREFIX.match(clause,prefix_end)) and seat.end() < len(clause):
                held=actor_predicate(clause,seat.end(),owners[0])
                if (held and held.axis in ("hand_gesture","action")
                        and held.axis not in labelled and "pose" not in labelled):
                    if identity_match:identify_physical_person(identity_match.group())
                    person("pose",seat.group(),seat.group())
                    if LOCAL_SMALL_OBJECT.fullmatch(held.text):
                        person(held.axis,held.text,held.text,append=True,bounds=(held.start,held.end))
                    else:
                        add_unresolved({"text":held.text,"clause":clause,"span":[seat.end(),len(clause)],
                                           "reason":"坐姿后的非局部动作尚未明确可同时成立；先确认动作。"})
                    if "scene" not in labelled:put("scene",seat.group()[1:],seat.group()[1:],append=True)
                    continue
            if identity_match:
                progressive = re.match(r"正在|在(?=[^在])", clause[prefix_end:])
                if progressive and actor_predicate(clause, prefix_end+progressive.end(), owners[0]):
                    prefix_end += progressive.end()
            predicate,loc = _actor_predicate_with_place(clause,prefix_end,owners[0],allow_bare=bool(identity_match))
            place=loc.group() if loc else None
            if loc and clause[prefix_end:loc.start()]=="正":
                cover("正",bounds=(prefix_end,loc.start()))
            if predicate and predicate.axis not in labelled and (not place or "scene" not in labelled):
                if identity_match:
                    identify_physical_person(clause[:identity_match.end()])
                    cover(clause[:prefix_end])
                person(predicate.axis, predicate.text, predicate.text,bounds=(predicate.start,predicate.end),
                       append=predicate.axis in ("action", "hand_gesture","body_balance","footwork") or bool(local_body_state_axis(predicate.text)))
                if place:
                    put("scene", place, place, append=True)
                continue
            location = _predicate_place(clause, prefix_end) or (None if non_location_domain(clause) else _EXACT_LOCATION.search(clause))
            token = clause
            if re.fullmatch(r"背对镜头|(?:躯干|身体)(?:朝向?|转向)(?:左|右)(?:边|侧)?", clause):
                person("body_orientation", clause, clause)
                continue
            if re.fullmatch(r"头顶朝向镜头|(?:头部?|脸部?)(?:朝向?|转向)(?:左|右)(?:边|侧)?", clause):
                person("head_pose", clause, clause)
                continue
            if re.fullmatch(r"戴(?:着)?(?:帽子|棒球帽|贝雷帽|草帽)",clause):
                person("ornament", clause, clause)
                continue
            if ("hand_gesture" not in labelled and "focus" not in labelled
                    and (detail := re.fullmatch(r"手[里中]的(钥匙|吊坠|戒指|手机|水杯|咖啡杯|花束)(?:清晰|合焦|对焦)", clause))):
                person("hand_gesture", "手持" + detail[1], clause)
                put("focus", clause, clause, append=True)
                continue
            if "focus" not in labelled and re.fullmatch(r"(?:脸|脸部|面部)(?:在后面|在后方|在背景)?(?:虚化|失焦)", clause):
                put("focus", clause, clause, append=True)
                continue
            if clause in ("正侧面", "正侧脸") and "head_pose" not in labelled:
                person("head_pose", clause, clause)
                continue
            if clause in ("目光向右", "目光向左") and "gaze" not in labelled:
                person("gaze", {"target": clause[-1] + "侧"}, clause)
                continue
            if clause == "眼睛看向镜头":
                person("gaze", {"target":"camera:lens"}, clause)
                continue
            if location and (_IDENTITY.fullmatch(clause[:location.start()]) or location.start() == 0):
                token = clause[location.end():]
                # Explicit local action and object phrases remain with the
                # actor; a bare place never owns the trailing predicate.
                # Hold/free-text payloads are only taken for finite full tails.
                axis = None
                if re.fullmatch(r"(?:玩|看)(?:手机|书)|阅读(?:书本|书籍)", token):
                    axis = "action"
                elif (_SHORT_HELD.fullmatch(token) or
                      (re.fullmatch(r"(?:握着|握住|拿着|手里有|手中有|捧着)[^，,。；;！？?]{1,12}", token)
                       and not re.search(r"看向|望向|注视|回头|微笑|回眸|图案|照片|画作", token))):
                    axis = "hand_gesture"
                elif re.fullmatch(r"望向(?:海面|海水|远处|窗外|天空)", token):
                    axis = "gaze"
                if axis and axis not in labelled:
                    identify_physical_person(clause)
                    person(axis, token, token)
                    if 'scene' not in labelled:
                        put('scene',location[0],location[0],append=True)
                    continue
            elif identity_match := _IDENTITY.match(clause):
                tail = clause[identity_match.end():]
                scoped = re.sub(r"^(?:正在|在)", "", tail)
                known_motion = kind(scoped)
                # Broad seated/lying/low patterns may contain a second
                # action or location. Keep the existing dense parser for
                # those tails; only finite movement/expression predicates
                # are admitted without a separate token boundary.
                if known_motion and known_motion != "foot" and (
                        (tail != scoped and known_motion != "face")
                        or known_motion in ("face","backstep","stride","jump","jump_prepare","landing","stretch","upper")):
                    identify_physical_person(clause)
                    axis = {"upper":"hand_gesture","lying":"pose","seated":"pose","low":"pose","face":"expression"}.get(known_motion,"action")
                    if axis not in labelled:
                        person(axis, scoped, tail, append=True)
                        continue
            # Existing location grammar separates the support from gaze,
            # head movement and expression in a single phrase.
            motion = None if token.startswith(("坐在", "蹲在")) else kind(token)
            if re.fullmatch(r"手持(?:相机|手机|雨伞|花束|书本|水杯)", token) and "hand_gesture" not in labelled:
                person("hand_gesture", token, token)
                if token == clause:
                    continue
                source = source.cut(0,location.end())
                clause = source.text
            if motion and token not in ("微笑", "大笑", "抿嘴"):
                axis = {"face":"expression", "upper":"hand_gesture", "lying":"pose",
                        "seated":"pose", "low":"pose"}.get(motion, "action")
                if axis not in labelled:
                    person(axis, token, token, append=True)
                    if token == clause:
                        continue
                    source = source.cut(0,location.end())
                clause = source.text
        if len(owners)==1 and re.fullmatch(r"(?:头发)?扎成丸子头|(?:头发)?梳成丸子头",clause) and "hair" not in labelled:
            person("hair","丸子头",clause)
            continue
        if _HAND_START.match(clause):
            parts = _hand_parts(clause)
            if len(owners) != 1:
                add_unresolved({'text':clause,'reason':'手部动作需明确唯一主体，或使用 subjects.<id>.hand_gesture 精确字段。'})
            elif not parts:
                add_unresolved({'text':clause,'reason':'手部动作所及物件或动作阶段未明确；保留整句，不补造物件或动作。'})
            elif 'hand_gesture' in labelled:
                add_unresolved({'text':clause,'reason':'已有明确手势标签；请确认这些独立手部动作是否一并保留。'})
            else:
                for part in parts:
                    existing = fields.get(_subject_path(owners[0],'hand_gesture'),{}).get('value','')
                    if part in existing.split('；'):
                        cover(part)
                    else:
                        person('hand_gesture',part,part,append=True)
            # The entire side/verb/object wording belongs to this hand. A
            # glass jar, flower color or garment clip must not become a
            # global palette, scene, product, or other action automatically.
            continue
        known = False
        if pair := _frame_pair(clause):
            put('framing',pair[0],clause)
            put('aspect_ratio',pair[1],clause); known=True
        elif re.fullmatch(_RATIO_CLAUSE,clause):
            put('aspect_ratio',_ratio_value(clause),clause); known=True
        if m := _equivalent_lens_match(clause):
            put('camera.equivalent_focal_mm',focal_number(m[1]),clause); known=True
            if m[2]: put('camera.angle',m[2],clause)
        elif m := re.fullmatch(_LENS_CLAUSE,clause,re.I):
            put('camera.lens_mm',focal_number(m[1]),clause); known=True
            if m[2]: put('camera.angle',m[2],clause)
        if re.fullmatch(_ANGLE_CLAUSE,clause):
            put('camera.angle',clause,clause); known=True
        if directional_frame(clause) or re.fullmatch(_SHOT_CLAUSE,clause):
            put('framing',clause,clause); known=True
        if re.fullmatch(_STYLE_CLAUSE,clause):
            put('style',clause,clause); known=True
        if re.fullmatch(r'清晨|早晨|午后|傍晚|黄昏|夜晚|夜间|深夜|夜景|正午|黎明', clause):
            put('time_of_day',clause,clause); known=True
        if named_light_tokens(clause) or re.fullmatch(r"百叶窗硬光投影|光带避开(?:双眼|眼睛)", clause):
            put('light',clause,clause,append=True); known=True
        elif re.search(r'(?:光线|侧光|柔光|逆光|顶光|散射光|轮廓光|暖光|自然光|霓虹反光|霓虹灯光)',clause):
            put('light',clause,clause,append=True); known=True
            if m:=re.search(r'清晨|早晨|午后|傍晚|黄昏|夜晚|正午|黎明',clause):
                put('time_of_day',m[0],clause)
        if re.search(r'薄雾|浓雾|雾气|细雨|大雨|下雪|晴天|阴天',clause):
            put('atmosphere',clause,clause,append=True); known=True
            if m:=re.search(r'清晨|早晨|午后|傍晚|黄昏|夜晚|正午|黎明',clause):
                put('time_of_day',m[0],clause)
        if clause in ("三分法", "框中框", "框中框构图", "中心对称", "向心构图", "引导线", "引导线构图", "环境人像", "广角环境人像") or re.search(r'(?:(?:人物|主体)(?:位于|在|居)|三分线|三分位|三分构图|留白|负空间|[STVZ形]形?构图|中心构图|对称构图|对角线构图)',clause):
            put('composition',clause,clause,append=True); known=True
        if re.match(r'^(?:前景|中景|后景|背景|远景)(?:为|是|有|少量|一|些|：|:)',clause):
            put('depth',clause,clause,append=True); known=True
        # Only explicit color-bearing clauses with a joining relation become
        # palette: an isolated object color is not an invented global palette.
        if _palette_clause(clause):
            put('palette',clause,clause,append=True); known=True
        elif 'scene' not in labelled and _LOCAL_COLOR_PAIR.fullmatch(clause):
            put('scene',clause,clause,append=True); known=True
        if len(owners)==1:
            known = identify_physical_person(clause) or known
            # A relative clause ends before the human owner, not at the next action.
            relative = re.search(_WEAR + r'([^，,；;。]+?)(?=的' + _IDENTITY.pattern + r')', clause)
            if relative and _GARMENT_END.search(relative[1]):
                if 'clothing' not in labelled:
                    person('clothing',relative[1],relative[0])
                cover(clause[relative.start():relative.end()+1])
                if re.fullmatch(r'(?:一|1)(?:位|个|名)', clause[:relative.start()]):
                    cover(clause[:relative.start()])
                known=True
            elif m := re.search(_WEAR+r'([^，,；;。]+?)(?=坐在|站在|倚靠|蹲在|'+_EXACT_LOCATION.pattern+r'|(?<=[衫裙衣裤鞋帽袍])(?:在|位于)|回头|回眸|回望|转头|微笑|看镜头|看相机|对视镜头|看向|看着|注视|$)', clause):
                if 'clothing' not in labelled: person('clothing',m[1],m[0])
                known=True
            if m := re.search(r'(?:坐在|站在|倚靠|蹲在)(.+?)(?=回头|回眸|回望|转头|修补|阅读|整理|编织|擦拭|微笑|大笑|浅笑|看镜头|看向|看着|注视|对视镜头|看相机|$)',clause):
                prefix=clause[:m.start()]
                located = (_actor_location(clause, m.start()) if
                           (not prefix or all(i in covered or prefix[i].isspace() for i in range(len(prefix))))
                           and not re.search(r"画作|图案|文字|印有",prefix) else None)
                if located and located.axis == "pose":
                    project_actor_location(located)
                elif 'pose' not in labelled:
                    person('pose',m[0],m[0],append=True,bounds=m.span())
                known=True
            action = re.search(r'(?:修补|阅读|整理|编织|擦拭)(.+)',clause)
            ambiguous_action = bool(action and re.search(r'看向|看着|注视|看镜头|看相机|对视镜头', action[1]))
            if action and not ambiguous_action:
                if 'action' not in labelled: person('action',action[0],action[0],append=True)
                known=True
            elif ambiguous_action:
                add_unresolved({'text':clause,'reason':'动作所及物件与视线的范围尚未分开；请明确实际动作与注视目标。原文仍保留。'})
            if m:=re.search(_UMBRELLA_ACTION,clause):
                if 'action' not in labelled: person('action',m[0],m[0],append=True)
                elif m[0] in fields.get(_subject_path(owners[0],'action'),{}).get('value',''): cover(m[0])
                known=True
            if m:=re.search(r'回眸|回头|回望|转头',clause):
                person('head_pose',m[0]+'；具体转向未指定',m[0]); known=True
            gaze = None
            if not ambiguous_action:
                if re.fullmatch(r'(?:人物)?(?:看镜头|看向镜头|对视镜头|看相机)',clause) or clause.endswith(('看镜头','看向镜头','看相机','对视镜头')):
                    gaze_phrase=re.search(r'看向镜头|看镜头|对视镜头|看相机',clause)[0]
                    person('gaze',{'target':'camera:lens'},gaze_phrase); known=True
                elif (direct := next((word for axis,target,affirmed,word in literal_polarities(clause)
                                     if axis=="gaze" and target=="camera:lens" and affirmed), None)):
                    # Shared exact gaze fact (including 直视镜头) rather than
                    # another interpretation of general prose. Preserve the
                    # author's expression/intensity as the description.
                    person('gaze',{'target':'camera:lens','description':direct},direct); known=True
                elif gaze:=re.search(r'(?:看着|看向|注视)(.+)',clause) or re.fullmatch(_GAZE_CLAUSE,clause):
                    if 'gaze' not in labelled:
                        phrase = clause if re.fullmatch(r'(?:视线|目光)' + re.escape(gaze[0]), clause) else gaze[0]
                        person('gaze',gaze[0],phrase)
                    known=True
                if expression:=re.search(_EXPRESSION_CLAUSE,clause):
                    if gaze and gaze.start() <= expression.start() < gaze.end():
                        add_unresolved({'text':gaze[0],'reason':'表情词可能属于注视目标，请明确是否为主体表情。原文仍保留。'})
                    else:
                        if 'expression' not in labelled: person('expression',expression[0],expression[0],append=True)
                        known=True
            if re.fullmatch(r'(?:人物)?(?:屏息|屏住呼吸|呼吸平缓)',clause):
                person('physiology',clause,clause); known=True
        # Environment recognition copies the user's text, not catalogue props,
        # and never creates blocking IDs or support/contact relationships.
        identity_prefix = _IDENTITY.match(clause) if len(owners) == 1 else None
        location = (_predicate_place(clause, identity_prefix.end() if identity_prefix else 0)
                    if len(owners) == 1 else None) or (None if non_location_domain(clause) else _EXACT_LOCATION.search(clause))
        if not location and len(owners) == 1:
            location = re.search(r'(?:在|位于)(?:(?:雨后的?|清晨的?|傍晚的?)?(?:窗边|街角))(?=微笑|浅笑|大笑|回头|回眸|$)', clause)
        if len(owners) == 1 and re.fullmatch(r'(?:雨后的?|清晨的?|傍晚的?)?(?:街角|窗边)', clause):
            if 'scene' not in labelled: put('scene',clause,clause,append=True)
            known=True
        identity = _IDENTITY.match(clause)
        after_identity = bool(location and identity and identity.end() <= location.start()
                              and clause[identity.end():location.start()].strip() in ("","正"))
        if location and (location.start() == 0 or after_identity or re.search(_WEAR,clause)) and not re.search(r'画作|图案|卡片|文字|写有',clause):
            if 'scene' not in labelled: put('scene',location[0],location[0],append=True)
            if after_identity and clause[identity.end():location.start()]=="正":
                cover("正",bounds=(identity.end(),location.start()))
            known=True
        elif (not non_location_domain(clause) and not _IDENTITY.search(clause) and not re.match(r"她|他|人物|主体",clause)
                and any(not set(range(m.start(),m.end())) <= actor_only for m in _ENVIRONMENT.finditer(clause))) and not re.search(r'画作|图案|卡片|文字|写有|身穿|穿着',clause):
            if 'scene' not in labelled: put('scene',clause,clause,append=True)
            known=True
        if _product_context(text) and re.fullmatch(r'(?:(?:拍|拍摄))?一(?:部|个|只|台).+',clause):
            put('product',clause,clause); known=True
        if re.fullmatch(r'.{1,12}背景',clause):
            put('scene',clause,clause,append=True); known=True
        # Report uncovered spans even when appearance/head/gaze already matched.
        # A copied complete scene/light clause covers all its literal words.
        start=None
        for index in range(len(clause)+1):
            missing=index<len(clause) and index not in covered and not clause[index].isspace()
            if missing and start is None: start=index
            if not missing and start is not None:
                fragment=clause[start:index].strip(' ，,；;')
                if fragment:
                    add_unresolved({'text':fragment,'clause':clause,'span':[start,index],
                                       'reason':'这部分尚未转换成字段；请按场景、动作、光影或创作意图明确归类。原文仍保留。'})
                start=None
    for source,regional in deferred_surface_colors:
        clause=source.text
        covered,actor_only=set(),set()
        if carrier_declared(regional["region"],text,fields,regional["color"]):
            put("palette",surface_palette_value(regional),clause,append=True,bounds=(0,len(clause)))
        else:
            add_unresolved({"text":clause,"reason":f"配色落点{regional['region']}尚未被明确声明为实际入画载体、已被排除，或与其已有色相冲突；请明确可见位置及对应颜色再绑定色彩。原文保留，不新增物件。"})
    source = _SourceSlice.from_text("")
    if identity_fragments and len(owners)==1:
        path=_subject_path(owners[0],'appearance')
        existing=fields.get(path,{}).get('value')
        identity='；'.join(identity_fragments)
        combined = identity + '；' + str(existing or '')
        recognition = _recognition_view(combined)
        age_terms = re.findall('(' + _NUMBER + ')岁', recognition)
        ages = {_number_value(term) for term in age_terms}
        if None in ages:
            ages.discard(None)
            add_unresolved({'text': combined, 'reason': '年龄表达无法唯一转换为数值；请确认。'})
        gender_conflict=bool(_FEMALE_CUE.search(recognition) and _MALE_CUE.search(recognition))
        if len(ages)>1 or gender_conflict:
            conflicts.append({'code':'request_conflict','path':path,
                              'message':'同一主体的年龄或性别描述不一致，请明确身份或多人归属。','values':[identity,existing]})
        elif existing:
            if not all(x in existing for x in identity_fragments):
                fields[path]['value']=identity+'；'+existing
            for row in evidence:
                if row['path'] == path:
                    row['_source_spans'].extend(identity_sources)
                    break
        else:
            from .person_defaults import complete_identity
            person('appearance', identity, identity,source_spans=identity_sources)
            completed = complete_identity(identity, goal=text)
            if completed != identity:
                fields[path].update(value=completed, source='intent:literal + default:person')
    # Preserve text on its authored surface, not as a second global text
    # control. Defer insertion to avoid conflicting with the actual scene
    # or clothing label regardless of their order in the brief.
    from .atlas_scene_plan import landmark_context_target
    for source in deferred_landmark_context:
        clause=source.text
        covered,actor_only=set(),set()
        if landmark_context_target(fields,clause,goal=text):
            put("depth",clause,clause,append=True)
        else:
            add_unresolved({"text":clause,"reason":"环境提示未绑定实际场景中的地标，保留原文，不新增或移除地标。"})
    for axis, source in visible_literals:
        clause = source.text
        covered, actor_only = set(), set()
        if axis == "scene":
            # A represented inscription is a real visible detail, not an
            # affirmative locative. Do not satisfy the portrait setting
            # prerequisite from a quote alone; keep its original evidence.
            if "scene" not in fields:
                add_unresolved({"text":clause,"reason":"画内文字载体已明确，但实际拍摄地点尚未指定。原文保留，不能将文字内容解释为场景。"})
                continue
            put(axis,clause,clause,append=True)
        else:
            person(axis,clause,clause,append=True)
    for witness in delivery_evidence:
        evidence.append({"path":"production.delivery","phrase":witness.text,
                         "kind":"literal","owner":"frame","_source_spans":[witness]})
    if negative:
        put('negative','；'.join(dict.fromkeys(negative)),'；'.join(negative),append=True,
            source_spans=[span for _,span in negative_sources])
        # Independent exclusions retain their witnesses regardless of the
        # semicolon-normalized field value or repeated words elsewhere.
        for phrase in dict.fromkeys(negative):
            spans = [span for value,span in negative_sources if value == phrase and span.text == phrase]
            if spans:
                evidence.append({'path':'negative','phrase':phrase,'kind':'literal','owner':'frame','_source_spans':spans})
    if len(owners)==1:
        from .wardrobe_precision_vocabulary import wardrobe_color_excluded
        path=_subject_path(owners[0],"clothing")
        positive_colors=[atom for atom in author_atoms if atom.path==path and atom.axis=="wardrobe.color" and atom.modality=="asserted"]
        excluded_colors=[atom for atom in author_atoms if atom.path=="negative" and atom.scope_owner==owners[0]
                         and atom.axis=="wardrobe.color" and atom.witness.state=="negated"]
        for affirmative in positive_colors:
            for exclusion in excluded_colors:
                if wardrobe_color_excluded(affirmative.canonical,exclusion.canonical):
                    conflicts.append({"code":"request_conflict","path":path,
                                      "message":"同一人物的服装颜色同时被要求与排除，请明确一个。",
                                      "values":[affirmative.witness.text,exclusion.witness.text]})
        prefix=_subject_path(owners[0],"hand_gesture").removesuffix("hand_gesture")
        for explicit,excluded in held_object_conflicts(fields,text,prefix):
            conflicts.append({"code":"request_conflict","path":prefix+"hand_gesture",
                              "message":"同一主体同一物件同时要求持有与不持有，请明确一个。",
                              "values":[explicit.text,excluded.text]})
        # Only an already resolved unique subject can share scope with an
        # unqualified exact negative instruction. Do not compare across actors.
        exclusions = [fact for clause in negative for fact in literal_polarities(clause) if not fact[2]]
        for axis in ('gaze', 'expression'):
            path = _subject_path(owners[0], axis)
            value = fields.get(path, {}).get('value')
            from .goal_claims import control_value
            target = control_value(path, fields.get(path, {})) if axis == "gaze" else None
            if target is not None:
                facts = [("gaze", target, True, value)]
            else:
                facts = literal_polarities(value)
            if pair := polarity_conflict([*facts, *exclusions], axis=axis):
                conflicts.append({'code':'request_conflict','path':path,
                                  'message':'同一主体同一画面给出明确正反指令，请选定一个。原文未修改。',
                                  'values':list(pair)})
    ratio = fields.get('aspect_ratio', {}).get('value')
    if standalone_directions:
        if ratio is None and delivery_dimensions:
            ratio = f'{delivery_dimensions["width_px"]}:{delivery_dimensions["height_px"]}'
        for source in standalone_directions:
            clause=source.text
            covered,actor_only=set(),set()
            if ratio is None:
                add_unresolved({"text":clause,"reason":"画幅方向已明确，但尚无明确宽高比或交付尺寸；请选定比例。"})
                continue
            shot_directions.update(ratio_directions(clause))
            if witness:=source.witness((0,len(clause))):
                evidence.append({"path":"aspect_ratio","phrase":clause,"kind":"literal","owner":"frame","_source_spans":[witness]})
    match = re.fullmatch(r'([1-9]\d{0,5}):([1-9]\d{0,5})', str(ratio))
    if len(shot_directions) > 1 or (match and (
            ('横幅' in shot_directions and int(match[1]) <= int(match[2])) or
            ('竖幅' in shot_directions and int(match[1]) >= int(match[2])))):
        conflicts.append({'code':'request_conflict','path':'aspect_ratio',
                          'message':'横幅/竖幅景别与明确宽高比不一致，请统一画幅方向。',
                          'values':sorted(shot_directions)+[ratio]})
    if roster_bindings and {f"entity:{atom.entity.start}" for atom in author_atoms
                            if atom.entity is not None and atom.path is not None} != set(roster_bindings):
        conflicts.append({"code":"subject_binding_conflict","path":"subjects",
                          "message":"主体映射没有完整落实到已核实的原文实体，不能部分应用。"})
    from .fact_closure import bounded_fact_conflicts
    conflicts.extend(bounded_fact_conflicts(fields,text,[_subject_path(owner,'appearance').removesuffix('appearance') for owner in owners]))
    return {'fields':fields,'evidence':evidence,'conflicts':conflicts,'unresolved':unresolved,'positive':positive, 'delivery_dimensions':delivery_dimensions, '_author_atoms':author_atoms,'_roster_bindings':roster_bindings,'_unbound_roster':unbound_roster}



def _protected(scene: dict, path: str) -> str | None:
    fields = scene['fields']; old=fields.get(path,{})
    if old.get('locked') or appearance_lock_owner(scene,path): return 'locked_field'
    if path in scene.get('coherence',{}).get('fixed',{}): return 'fixed_field'
    if old.get('status')=='not_applicable': return 'not_applicable'
    if old.get('status') in _ACTIVE and old.get('source') != 'default:person':
        from .default_lifecycle import replaceable_default
        if not replaceable_default(scene,path): return 'authored_field'
    # A broad field and a structured subfield must not evade each other's owner.
    for other,row in fields.items():
        if (other.startswith(path+'.') or path.startswith(other+'.')) and (
            row.get('locked') or row.get('status') in _ACTIVE | {'not_applicable'}):
            return 'overlapping_field'
    return None


def _preview(base: dict | None, result: dict) -> list[dict]:
    before=(base or {}).get('fields',{})
    changes = [{'path':k, 'before':deepcopy(before.get(k)), 'after':deepcopy(v)}
               for k,v in result['fields'].items() if before.get(k)!=v]
    from .default_lifecycle import SOURCE
    changes.extend({'path':k, 'before':deepcopy(v), 'after':None}
                   for k,v in before.items() if v.get('source') == SOURCE and k not in result['fields'])
    old_delivery = (base or {}).get('production',{}).get('delivery',{})
    new_delivery = result.get('production',{}).get('delivery',{})
    if ((base is None and not new_delivery.get("source") and {"width_px","height_px"} <= new_delivery.keys())
            or (old_delivery.get('source') == SOURCE and old_delivery != new_delivery)):
        changes.append({'path':'production.delivery','before':deepcopy(old_delivery),'after':deepcopy(new_delivery)})
    return changes


def _candidate(identity: str, scene: dict, base: dict | None, evidence: list, conflicts: list,
               *, historical: bool = False) -> dict:
    validation=validate_scene(scene,strict=True,_dimension_ledger=not historical)
    from .default_lifecycle import lifecycle_receipt
    defaults = lifecycle_receipt(base,scene) if base is not None else {}
    return {'id':identity, 'scene':deepcopy(scene), 'patch':_preview(base,scene),
            **({'default_lifecycle':defaults} if defaults else {}),
            'evidence':deepcopy([{k:v for k,v in row.items() if k != '_source_spans'} for row in evidence]), 'ready':validation['ok'] and not conflicts,
            'next':[{'path':i['path'],'code':i['code'],'message':i['message']}
                    for i in validation['issues'] if i['severity']=='error'],
            'validation':validation, 'assumptions':[], 'applied':False}


def _choices(positive: list[str], scene: dict, count: int) -> list[dict]:
    """Catalog options stay outside scene candidates and carry their preconditions."""
    result,seen=[],set()
    wording='；'.join(positive)
    seated=bool(re.search(r'坐|蹲|躺|倚',wording))
    stepping=bool(re.search(r'行走|步行|迈步|停步|走在|步幅',wording))
    for clause in positive:
        for row in discover_choices(clause,limit=6,profile=scene.get('profile') if count==0 else None)['results']:
            identity,kind=row['id'],row['catalog_kind']
            if (kind,identity) in seen: continue
            seen.add((kind,identity))
            if identity=='action-step-stop-turn' and (seated or not stepping): continue
            target=row.get('target','')
            if target.startswith('subjects.') and count!=1: continue
            from .physiology_families import physiology_auto_candidate, physiology_row_is_option
            if kind=='asset' and physiology_row_is_option(row):
                from .actor_applicability import scene_actor_ids
                owners=scene_actor_ids(scene)
                if len(owners)!=1 or not physiology_auto_candidate(scene,next(iter(owners)),row,clause):continue
            item={'id':identity,'kind':kind,'target':target,'reason':row.get('match',{}).get('reason','目录匹配'),
                  'applied':False,'eligible':False,'next_command':row.get('next_command',[])}
            if kind=='template':
                item['requires']=['显式选择模板和参数','声明已有物件、主体及支撑关系','运行 ds template preview']
                item['reason']+='；仅供检索，不从文本创建物件、推断支撑或应用模板默认值。'
            else:
                item['requires']=['阅读完整取值及作用字段','显式填入 selections 或使用原命令','通过字段与语境冲突校验']
            result.append(item)
    # Keep one practical option per field/catalog before repeated alternatives.
    # Full discovery remains available; selections are never truncated here.
    distinct=[]; targets=set()
    for item in result:
        key=(item['kind'],item['target'] or item['id'])
        if key in targets: continue
        targets.add(key); distinct.append(item)
        if len(distinct)==6: break
    return distinct


def _fact_receipt(text: str, parsed: dict, candidate: dict | None) -> dict:
    """Conservative literal-span receipt using parser-bound source witnesses.

    This is source preservation, not proof of a model's image compliance.
    """
    if candidate is None:
        # A rejected draft still preserves the exact input in its request.
        # Do not claim delivery-field coverage or an extant scene goal.
        return {"text": text, "spans": [{"span": [0, len(text)], "text": text,
                 "state": "retained_request", "paths": [], "retained_in_goal": False}] if text else [],
                "discarded": [], "scope": "source_preservation_not_image_verification"}
    paths = [set() for _ in text]
    ambiguous = [False for _ in text]
    fields = candidate.get("fields", {}) if candidate else {}
    goal = candidate.get("goal", "") if candidate else ""
    def verified_spans(row, *, unresolved=False):
        # Ordinary parsing records witnesses at the matched lexical position.
        # Mature routing already produces absolute intervals; accept those
        # only when their exact source slice agrees. No global phrase search
        # for either facts or pending questions.
        witnesses = row.get("_source_spans")
        if witnesses is None:
            phrase = row.get("text" if unresolved else "phrase")
            span = row.get("span")
            if isinstance(span, list) and len(span) == 2 and all(type(i) is int for i in span):
                witnesses = [AuthorSpan(phrase, *span, "uncertain" if unresolved else "affirmed")]
        for witness in witnesses or []:
            if (isinstance(witness, AuthorSpan) and 0 <= witness.start < witness.end <= len(text)
                    and text[witness.start:witness.end] == witness.text):
                yield witness.start, witness.end

    for row in parsed["evidence"]:
        phrase, path = row["phrase"], row["path"]
        value = fields.get(path, {}).get("value")
        expected = parsed["fields"].get(path, {}).get("value")
        if path == "production.delivery" and parsed.get("delivery_dimensions"):
            delivery = (candidate or {}).get("production",{}).get("delivery",{})
            if any(delivery.get(k)!=v for k,v in parsed["delivery_dimensions"].items()):
                continue
        elif not phrase or value is None or value != expected:
            continue
        for start, stop in verified_spans(row):
            for i in range(start, stop):
                paths[i].add(path)
    for row in parsed["unresolved"]:
        for start, stop in verified_spans(row, unresolved=True):
            for i in range(start, stop):
                ambiguous[i] = True
    # Literal presence alone is insufficient for a recognisable standalone
    # actor control. Recheck its semantic owner independently of _clauses:
    # an incorrectly absorbed scene clause must never receive a success receipt.
    view = _recognition_view(text)
    # An independently proved non-current stage is preserved source history,
    # not a missing current actor field (e.g. bare 落地 before selected 腾空).
    historical=[]
    from .temporal_capture import has_temporal_syntax, matching_frames
    if candidate and has_temporal_syntax(text):
        for frame in matching_frames(text,_clause_sources(text),_owners(candidate),fields):
            current=frame.current
            if current:
                historical.extend(stage.span for stage in frame.stages if stage!=current)
    for token in re.finditer(r"[^，,；;。!?！？\n]+", view):
        piece = token.group().strip()
        begin=token.start()+len(token.group())-len(token.group().lstrip())
        if (begin,begin+len(piece)) in historical:
            continue
        expected = _standalone_actor_domains(piece)
        if re.fullmatch(_LIGHT_CLAUSE, piece):
            expected = {"light"}
        elif _SHORT_STYLE.fullmatch(piece):
            expected = {"style"}
        if not expected:
            continue
        owned = set().union(*paths[token.start():token.end()])
        actual = {path.rsplit(".", 1)[-1] for path in owned
                  if path in ("negative", "light", "style") or path.startswith(("subjects.", "character."))}
        if not expected <= actual or "scene" in owned:
            for i in range(token.start(), token.end()):
                ambiguous[i] = True
    spans = []
    def state(i):
        if ambiguous[i]:
            return ("needs_review", ())
        if paths[i]:
            return ("structured", tuple(sorted(paths[i])))
        return ("retained_prose", ())
    start = 0
    for i in range(1, len(text) + 1):
        if i < len(text) and state(i) == state(start):
            continue
        kind, owners = state(start)
        piece = text[start:i]
        if piece.strip(" ，,；;。！？!?\n"):
            retained = piece in goal
            if kind != "structured" and not retained:
                kind = "not_preserved"
            spans.append({"span": [start, i], "text": piece, "state": kind,
                          "paths": list(owners), "retained_in_goal": retained})
        start = i
    return {"text": text, "spans": spans, "discarded": [r for r in spans if r["state"] == "not_preserved"],
            "scope": "source_preservation_not_image_verification"}


def plan_intent(request: Any, *, scene: dict | None = None, _include_choices: bool = True, _historical: bool = False) -> dict:
    """Return a reproducible read-only plan; authored values are never replaced."""
    request=_normalize_request(request)
    base=_json_copy(scene) if scene is not None else None
    if _historical and (request.get('detail_level') == 'unified' or (base or {}).get('detail_level') == 'unified'):
        raise PlanError('plan_invalid_detail_level','旧计划版本不支持 unified。')
    if base is not None and not validate_scene(base,strict=False)['ok']:
        raise PlanError('plan_invalid_scene','原场景格式错误；先运行 ds validate 修正。')
    if base is None and 'goal_mode' in request:
        raise PlanError('plan_goal_mode_requires_scene','goal_mode 用于已有场景；新简报直接写 goal 或 text。')
    text=request.get('text',request.get('goal'))
    natural='text' in request
    mature=request.get('mode') == 'mature'
    goal_mode = request.get('goal_mode')
    goal_question = base is not None and not natural and text != base['goal'] and goal_mode is None
    clauses=_clauses(text) if natural else []
    if len(clauses) > MAX_CLAUSES:
        raise PlanError('plan_budget', f'一次最多 {MAX_CLAUSES} 个短句；未截断或悄悄丢弃输入。')
    # A grammatical actor can initiate a new creative brief, but may not
    # supply fallback identity for a pre-existing scene or a referenced cast.
    prod=request.get("production",{})
    declared_fields=request.get("fields",{})
    allow_initial_actor=(base is None and not request.get("refs") and not request.get("coherence")
                         and not (isinstance(prod,dict) and (prod.get("cast") or prod.get("reference_edits")))
                         and not (isinstance(declared_fields,dict) and any(path.endswith(".appearance") for path in declared_fields)))
    inferred, uncertain_plural, distinct_roster, unknown_visibility = _count_details(
        clauses,allow_initial_actor=allow_initial_actor) if natural else (None, False, False, False)
    if mature:
        from .mature_prompt import mature_roster
        inferred, uncertain_plural = mature_roster(text,inferred,uncertain_plural)
    ids=request.get('subjects')
    if ids is not None and (not isinstance(ids,list) or any(not isinstance(i,str) or not re.fullmatch(_SUBJECT_ID, i) for i in ids) or len(set(ids))!=len(ids)):
        raise PlanError('plan_invalid_subjects','subjects 使用不重复的小写稳定 ID 数组。')
    if ids is None and isinstance(request.get('fields'),dict):
        declared = _owners({'fields':request['fields']})
        if declared: ids = declared
    if base is None and ids is None and inferred is None and not uncertain_plural and request.get('profile') == 'portrait':
        ids = ['a']
    original_owners=_owners(base) if base is not None else None
    if original_owners is not None:
        owners = original_owners
    elif ids is not None:
        owners = ids
    elif inferred in (1, 2, 3) and not uncertain_plural:
        owners = [chr(97+i) for i in range(inferred)]
    else:
        owners = []
    conflicts=[]; fatal=False
    roster_needed = (base is None and ids is None and (uncertain_plural or (inferred or 0) > 3))
    # An empty frame may preserve a cast across a series/edit transaction.
    # Only typed offscreen visibility (not the word "empty" alone) proves
    # that a durable declared actor is not a currently visible person.
    zero_visible=False
    if inferred==0 and owners:
        from .frame_visibility import _scopes
        scopes=_scopes(base if base is not None else {"fields":declared_fields})
        zero_visible=all(scopes.get(owner,{}).get("mode")=="offscreen" for owner in owners)
    if inferred == -1 or (not zero_visible and not roster_needed and inferred is not None and inferred != len(owners)) or (
            original_owners is not None and ids is not None and set(ids) != set(original_owners)):
        conflicts.append({'code':'subject_count_conflict','path':'subjects','message':'明确人数或主体与现有场景/声明冲突；不自动增删人物。',
                          'inferred_count': inferred, 'declared_count': len(owners)})
        fatal=True
    if not _historical and base is None:
        detail_level = 'unified'
        # Canonical requests are identical even if given obsolete flags.
        if 'detail_level' in request:
            request.pop('detail_level')
    else:
        detail_level=request.get('detail_level') or (base.get('detail_level','professional') if base is not None else ('core' if natural else 'professional'))
    if base is not None and detail_level != base.get('detail_level','professional'):
        conflicts.append({'code':'detail_level_conflict','path':'detail_level','message':'已有场景沿用原验收层级；改层级请先明确修改原场景再重新计划。'}); fatal=True
    profile=request.get('profile') or (base['profile'] if base is not None else (
        'portrait' if owners or roster_needed else 'product' if _product_context(text) else 'scene'))
    if base is not None and profile!=base['profile']:
        conflicts.append({'code':'profile_conflict','path':'profile','message':'不自动切换已有场景类型。'}); fatal=True
    if mature:
        from .mature_prompt import parse_mature
        identity_refs = (base or {}).get("refs", request.get("refs",[]))
        has_identity_ref = isinstance(identity_refs,list) and any(isinstance(ref,dict) and ref.get("role")=="identity" for ref in identity_refs)
        parsed = parse_mature(text,owners,identity_ref=has_identity_ref,historical=_historical)
    else:
        parsed=_parse_text(text,owners,subject_bindings=request.get("subject_bindings"),allow_initial_actor=allow_initial_actor) if natural else {'fields':{},'evidence':[],'conflicts':[],'unresolved':[],'positive':[]}
    conflicts.extend(parsed['conflicts']); fatal |= bool(parsed['conflicts'])
    authored=request.get('fields',{})
    if type(authored) is not dict:
        raise PlanError('plan_invalid_fields','fields 是点路径到 {status,value} 记录的对象。')
    requested=deepcopy(parsed['fields'])
    for path,value in authored.items():
        if type(value) is not dict:
            raise PlanError('plan_invalid_fields', f'{path} 须为 {{status,value}} 记录。')
        if path in requested and value.get('value') != requested[path]['value']:
            conflicts.append({'code':'request_conflict','path':path,'message':'文本与精确字段矛盾，请修正请求。'}); fatal=True
        requested[path]=value
    if base is None and parsed.get("_unbound_roster"):
        # A known but unmapped mixed roster is not an invitation to invent
        # the ordinary single-portrait default for each declared subject.
        for owner in owners:
            requested.setdefault(_subject_path(owner,"appearance"),{"status":"unknown","value":None,"source":"plan:open"})
    if base is None and parsed.get("delivery_dimensions") and "aspect_ratio" not in requested:
        from math import gcd
        dimensions = parsed["delivery_dimensions"]
        w,h = dimensions["width_px"],dimensions["height_px"]
        divisor = gcd(w,h)
        requested["aspect_ratio"] = {"status":"specified","value":f"{w//divisor}:{h//divisor}",
                                      "source":"intent:derived-delivery-dimensions"}
        # The output width and height mathematically establish the aspect.
        # Record the same exact source witness for both real destinations,
        # without pretending the author supplied a separate aspect token.
        parsed["fields"]["aspect_ratio"] = deepcopy(requested["aspect_ratio"])
        parsed["evidence"].extend([{**row, "path": "aspect_ratio"} for row in parsed["evidence"]
                                   if row["path"] == "production.delivery"])
    if mature and base is None and parsed.get('mature_lip_contact') and 'occlusion' not in requested:
        requested['occlusion'] = {'status':'specified','value':'触唇手指及其与下唇接触处清楚可见','source':'derived:mature:lip-contact'}
    if mature and base is None and profile == 'portrait' and len(owners) == 1 and 'aspect_ratio' not in requested:
        from .delivery_contract import DEFAULT_PORTRAIT_ASPECT
        requested['aspect_ratio'] = {'status':'specified','value': '4:5' if _historical else DEFAULT_PORTRAIT_ASPECT,'source':'default:mature:portrait'}
    if base is None:
        brief={'goal':text, 'profile':profile,'detail_level':detail_level,'fields':requested}
        # Real subjects (even one whose ID is 'character') and the historical
        # character.* alias occupy different namespaces. Explicit roster+alias
        # mixing still fails normal draft validation.
        if owners != [_ALIAS_OWNER] or 'subjects' in request:
            brief['subjects'] = owners
        for key in ('production','refs','coherence'):
            if key in request: brief[key]=deepcopy(request[key])
        if dimensions := parsed.get("delivery_dimensions"):
            production = brief.setdefault("production",{})
            if isinstance(production,dict) and isinstance(production.get("delivery",{}),dict):
                delivery = production.setdefault("delivery",{"count":1,"independent":True})
                if any(k in delivery and delivery[k]!=v for k,v in dimensions.items()) or delivery.get("source"):
                    conflicts.append({"code":"request_conflict","path":"production.delivery","message":"文本分辨率与精确交付规格不一致；请选定一组。"})
                    fatal=True
                else:
                    delivery.update(dimensions)
            else:
                conflicts.append({"code":"request_conflict","path":"production.delivery","message":"明确分辨率无法绑定到有效交付规格。"})
                fatal=True
        try:
            built=build_draft(brief, _historical=_historical); candidate=built['scene']
            # Distinguish planner placeholders from author-reserved empty slots.
            if natural and profile == "portrait" and detail_level in ("core", "unified"):
                for path in ("composition", "framing", "style"):
                    row = candidate["fields"].get(path)
                    if path not in requested and row == {"status": "unknown", "value": None}:
                        row["source"] = "plan:open"
        except ValueError as exc:
            conflicts.append({'code':getattr(exc,'code','invalid_scene'),'path':getattr(exc,'path','fields'),
                              'message':str(exc),'details':getattr(exc,'details',None)})
            candidate=None; fatal=True
    else:
        candidate=deepcopy(base)
        if dimensions := parsed.get("delivery_dimensions"):
            delivery = base.get("production",{}).get("delivery",{})
            if any(delivery.get(k)!=v for k,v in dimensions.items()):
                conflicts.append({"code":"protected_structure","path":"production.delivery","message":"计划不改写已有场景的交付规格；使用交付命令单独预览。"})
                fatal=True
        if goal_mode == 'replace':
            from .scene_context import revise_goal_context
            revise_goal_context(base,candidate,{'goal':text})
        for key in ('production','refs','coherence'):
            if key in request and request[key]!=base.get(key):
                conflicts.append({'code':'protected_structure','path':key,'message':'计划不改写已有场景的结构；使用对应命令单独预览。'}); fatal=True
        explicit_paths = set()
        from .default_lifecycle import replaceable_default
        from .workflow import _check_record, _value_key, WorkflowError
        for path,row in requested.items():
            old=candidate['fields'].get(path,{})
            # Validate every supplied record before the equal-value shortcut.
            # Otherwise malformed metadata can be silently dropped.
            try:
                _check_record(row,path)
            except WorkflowError as exc:
                conflicts.append({'code':exc.code,'path':path,'message':str(exc)})
                fatal=True
                continue
            if (_value_key(old.get('value'),path)==_value_key(row.get('value'),path)
                    and old.get('status')==row.get('status')):
                if replaceable_default(base,path):
                    candidate['fields'][path]=deepcopy(row)
                elif path in authored:
                    # Missing metadata means preserve, not remove. An author
                    # may explicitly add a lock without changing visual content.
                    if old.get('locked') and row.get('locked') is False:
                        conflicts.append({'code':'locked_field','path':path,
                                          'message':'计划不能解除已有锁。'})
                        continue
                    if 'source' in row and row['source'] != old.get('source'):
                        conflicts.append({'code':'metadata_conflict','path':path,
                                          'message':'同值计划不能覆盖既有来源；请明确保留原来源。'})
                        continue
                    if row.get('locked') is True:
                        candidate['fields'][path]['locked']=True
                explicit_paths.add(path)
                continue
            protected=_protected(base,path)
            if protected:
                conflicts.append({'code':protected,'path':path,'message':'保留原值；本计划不执行覆盖。','requested':row})
                continue
            candidate['fields'][path]=deepcopy(row)
            explicit_paths.add(path)
        from .default_lifecycle import reconcile_default_lifecycle, require_atlas_reframe
        try:
            require_atlas_reframe(base,candidate,explicit_paths)
        except ValueError as exc:
            conflicts.append({'code':getattr(exc,'code','atlas_reframe_required'),'path':'aspect_ratio',
                              'message':str(exc),'details':getattr(exc,'details',None)})
            fatal=True
        else:
            reconcile_default_lifecycle(base,candidate,explicit_paths=explicit_paths)
        if not validate_scene(candidate,strict=False)['ok']:
            conflicts.append({'code':'invalid_scene','path':'fields','message':'候选违反场景契约。','details':validate_scene(candidate,strict=False)})
            fatal=True
    if mature and candidate is not None:
        from .mature_prompt import mature_visual_conflicts
        actual_conflicts = mature_visual_conflicts(candidate,owners)
        conflicts.extend(row for row in actual_conflicts if row not in conflicts)
        fatal |= bool(actual_conflicts)
    candidates=[]
    if candidate is not None and not fatal:
        from .actor_roster import persist_binding_receipt
        if not _historical:
            persist_binding_receipt(candidate,text,parsed)
        candidates.append(_candidate('literal',candidate,base,parsed['evidence'],conflicts,historical=_historical))
    selections=request.get('selections',[])
    if selections and candidates:
        # Apply only explicitly chosen catalog entries to a copy. Even assets
        # that normally replace values cannot replace authored source decisions.
        try:
            seated = any(re.search(r'坐|蹲|躺|倚',str(row.get('value','')))
                         for path,row in candidate['fields'].items() if path.endswith('.pose'))
            if seated and any(isinstance(s,dict) and s.get('id')=='action-step-stop-turn' for s in selections):
                raise PlanError('plan_asset_context','步幅将停素材不适用于已明确坐、蹲、躺或倚靠的姿势。')
            selected=apply_assets(candidate,selections)
            for path in selected['fields']:
                if base is not None and base['fields'].get(path)!=selected['fields'][path] and _protected(base,path):
                    raise PlanError('plan_asset_conflict',f'素材不得覆盖原场景字段 {path}。')
                if path in authored and authored[path]!=selected['fields'][path]:
                    raise PlanError('plan_asset_conflict',f'素材不得覆盖精确简报字段 {path}。')
                # Literal intent is not an implicit replacement permission.
                if path in parsed['fields'] and parsed['fields'][path]!=selected['fields'][path]:
                    old=parsed['fields'][path]['value']; new=selected['fields'][path]['value']
                    equivalent=(isinstance(old,dict) and isinstance(new,dict) and old.get('target')==new.get('target')=='camera:lens')
                    if old!=new and not equivalent:
                        raise PlanError('plan_asset_conflict',f'素材与文本字段 {path} 不同；先只保留一个明确选择。')
            candidates.append(_candidate('selected',selected,base,parsed['evidence'],conflicts,historical=_historical))
        except ValueError as exc:
            conflicts.append({'code':getattr(exc,'code','plan_asset_conflict'),'path':getattr(exc,'path','selections'),'message':str(exc)})
    questions=[]
    if goal_question:
        questions.append({'path':'goal','code':'goal_mode_required','blocking':True,
                          'message':'已明确提供不同 goal；选择 goal_mode=replace 修改目标，或 preserve 明确保留原目标。',
                          'choices':['replace','preserve']})
    if natural and not roster_needed and inferred is None and base is None and ids is None and profile == 'scene' and 'scene' not in parsed['fields']:
        questions.append({'path':'subjects','message':'主体类型尚未明确；当前未创建人物，可声明产品、无人场景或人物。'})
    if natural and not roster_needed and inferred is None and base is None and ids is None and profile not in {'product','scene'}:
        questions.append({'path':'subjects','message':'未明确实体人物；当前未创建人物。请显式给出 subjects 或无人物场景。'})
    if roster_needed or unknown_visibility or (uncertain_plural and len(owners) < 2):
        message = ('检测到多个人物词或未明确人数；当前不会猜测人物名单。'
                   '请用 subjects 显式声明并分别描述。')
        if unknown_visibility:
            message = ('另一参与者是否入镜尚未确定；请先明确其画内或画外状态，'
                       '不要仅以人物 ID 或默认值代替实际可见主体。')
        questions.append({'path':'subjects','message':message, 'inferred_count': inferred})
    # 同一子句只问一次：去重后再进待答列表。
    _asked: set[tuple] = set()
    for item in parsed['unresolved']:
        key=(item['reason'],item['text'])
        if key in _asked: continue
        _asked.add(key)
        questions.append({'path':item.get('path','request'),'message':f"待明确「{item['text']}」：{item['reason']}",
                          'text':item['text'], **{key:item[key] for key in ('clause','span') if key in item},
                          **({"inferred_count":inferred} if item.get("path")=="subjects" and inferred is not None
                             and inferred>0 and item.get("inferred_count")==inferred else {})})
    # A semantic ownership receipt is an independent check, not merely
    # presentation. A misplaced/dropped recognizable author span must also
    # enter the confirmation path even if the parser reported no question.
    fact_receipt = _fact_receipt(text, parsed, candidate) if natural else None
    if fact_receipt:
        for span in fact_receipt["spans"]:
            if span["state"] not in ("needs_review", "not_preserved"):
                continue
            phrase = span["text"].strip(" ，,；;。！？!?\n")
            if not phrase or any(q.get("text") and (q["text"] in phrase or phrase in q["text"]) for q in questions):
                continue
            questions.append({"path":"request", "text":phrase,
                              "message":f"待明确「{phrase}」：事实归属或保留范围尚未核实。",
                              "blocking":span["state"] == "not_preserved"})
    for question in questions:
        # A new literal brief keeps unresolved prose verbatim for a draft; an
        # unresolved roster or a dropped source-context request is not usable.
        question.setdefault('blocking', question['path'] != 'request' or (
            base is not None and (goal_mode != 'replace' and question.get('text','') not in base['goal'])))
    for c in candidates:
        if questions and not any(q['blocking'] for q in questions):
            from .flow_contract import attach_intent_review
            c['scene'] = attach_intent_review(c['scene'], questions)
        from .flow_contract import intent_delivery_issue
        pending = intent_delivery_issue(c['scene'], delivery=True)
        if pending:
            c['next'] += pending
            c['validation'] = validate_scene(c['scene'], strict=True, _dimension_ledger=not _historical)
        c['ready'] = c['ready'] and not questions and not conflicts and not pending
        c['can_apply'] = not conflicts and not any(q['blocking'] for q in questions)
        if base is not None:
            c['goal_change'] = {'before':base['goal'],'after':c['scene']['goal'],
                                'changed':base['goal'] != c['scene']['goal'],
                                'authorization':'explicit_replace' if goal_mode == 'replace' else
                                                'explicit_preserve' if goal_mode == 'preserve' else 'preserve_existing'}
            c['change_status'] = ('needs_confirmation' if not c['can_apply'] else 'changed'
                                  if c['patch'] or c['goal_change']['changed'] else 'unchanged')
    result = {'plan_version':1 if _historical else 2,'scope':'single_frame_prompt_only','request':request,'source_scene':base,
            'applied':False,'constraints':{'subject_count':inferred if distinct_roster and roster_needed and inferred and inferred > 0 else len(owners),'profile':profile,'detail_level':detail_level,'preserve_authored':True,
                                        'templates_auto_apply':False,'max_clauses':MAX_CLAUSES},
            'candidates':candidates,'conflicts':conflicts,'questions':questions,
            'choices':_choices(parsed['positive'],candidate,len(owners)) if candidate is not None and _include_choices else [],
            'limits':['有限短语/标签解析，不是任意自然语言理解。','unknown 不自动补成审美默认值。','recommend 仅预览已登记的手法候选，不会填入缺失字段。',
                      '只编译单幅提示词，不生成图片、不承诺成图命中。'],
            }
    if fact_receipt is not None:
        result['fact_receipt'] = fact_receipt
        if not _historical and not mature:
            from .semantic_facts import project
            literal_scene = next((c['scene'] for c in candidates if c['id']=='literal'),None)
            result['semantic_facts'] = project(text,parsed,literal_scene,fact_receipt,owners)
    if mature and fact_receipt is not None:
        from .mature_prompt import coverage_report
        result['mature_coverage'] = coverage_report(text,parsed,fact_receipt,candidate,conflicts=conflicts)
    result['next_commands'] = _plan_next_commands(result)
    return result


def _plan_next_commands(plan: dict, *, saved_path: str = 'PLAN', source_path: str | None = None) -> list[str]:
    choices = [row for row in plan['candidates'] if row.get('can_apply')]
    if not choices:
        return ['ds plan REQUEST.json' + (' --scene ' + shlex.quote(source_path or 'SOURCE.json') if plan.get('source_scene') is not None else '') + ' --json', 'ds schema --summary --json']
    selection = next((row for row in choices if row['id'] == 'selected'), choices[0])
    source_arg = (' --scene '+shlex.quote(source_path or 'SOURCE.json')) if plan.get('source_scene') is not None else ''
    commands = [f"ds apply-plan {shlex.quote(saved_path)} --candidate {selection['id']}{source_arg} --out scene.json"]
    from .flow_contract import intent_delivery_issue
    from .shot_language import authored_side, authored_pillar_between
    from .shot_semantics import candidate_frame
    chosen_fields = selection["scene"]["fields"]
    def active_value(path):
        entry = chosen_fields.get(path, {})
        return entry.get("value") if entry.get("status") in _ACTIVE else None
    composition=active_value("composition")
    position_missing=(plan.get("plan_version")!=1 and bool(authored_side(composition) or authored_pillar_between(composition))
        and any(row["severity"]=="error" and (row["code"]=="LAYOUT_POSITION_REQUIRED" or
               (row["code"]=="GOAL_LITERAL_CONFLICT" and row.get("related_path")=="layout"))
               for row in selection["validation"]["issues"]))
    pending=intent_delivery_issue(selection["scene"],delivery=True)
    if pending and not position_missing:
        commands.append("ds confirm-intent scene.json --accept-prose --out confirmed.json")
    if selection['ready']:
        style = ' --prompt-style compact' if plan.get('plan_version') == 1 else ''
        commands.extend(['ds validate scene.json --strict --json','ds compile scene.json' + style])
        if selection['validation'].get('coordination_status') == 'ready':
            delivery = validate_scene(selection['scene'],delivery=True)
            if delivery['ok'] and delivery.get('coordination_status') == 'ready':
                commands.append('ds compile scene.json --delivery --require-coordination' + style + ' --handoff --json')
    else:
        # These two frequent required axes have real, scene-aware method
        # recommendations. After the draft is saved, preview their choices
        # without setting either field or granting application permission.
        if (position_missing and authored_side(composition) and not plan["questions"] and not pending
                and len(_owners(selection["scene"]))==1 and "layout" not in chosen_fields
                and active_value("scene") and active_value("aspect_ratio")
                and candidate_frame(active_value("framing")) is not None):
            commands.extend(["ds shot-options scene.json --expand --json",
                             "ds shot-options scene.json --expand --select CANDIDATE --json > selected.json",
                             "ds compile selected.json --delivery --require-coordination --handoff --json"])
        elif position_missing:
            layout_entry=chosen_fields.get("layout")
            editable=layout_entry is not None and not layout_entry.get("locked") and "layout" not in selection["scene"].get("coherence",{}).get("fixed",{})
            if layout_entry is None:
                commands.extend(["ds plan layout-request.json --scene scene.json --out layout-plan.json --json",
                                 "ds apply-plan layout-plan.json --candidate literal --scene scene.json --out selected.json"])
            elif editable:
                commands.append("ds revise scene.json --changes layout-changes.json --json > selected.json")
            if not pending and (layout_entry is None or editable):
                commands.append("ds compile selected.json --delivery --require-coordination --handoff --json")
        missing = {row['path'] for row in selection['next'] if row['code'] == 'MISSING_REQUIRED'}
        for path in ('composition', 'style'):
            if path in missing:
                commands.append(f'ds recommend scene.json --dimension {path} --limit 3 --json')
        commands.append('ds schema --summary --json')
    return commands



def summarize_plan(plan: dict, *, saved_path: str, source_path: str | None = None) -> dict:
    """Small terminal receipt; the saved plan retains the complete apply input.

    Never silently omit an authored constraint or a conflict. Large data such
    as repeated scene/patch/validation payloads stay in the saved JSON.
    """
    candidates=[]
    for candidate in plan['candidates']:
        changes=[{'path':p['path'],'value':deepcopy(p['after'].get('value'))}
                 for p in candidate['patch'] if isinstance(p['after'],dict) and p['after'].get('status') in _ACTIVE]
        lifecycle_changes = [deepcopy(p) for p in candidate['patch']
                             if p['after'] is None or p['path'] == 'production.delivery']
        candidates.append({'id':candidate['id'],'ready':candidate['ready'], 'can_apply':candidate['can_apply'],
                           'recognized':changes, 'next':deepcopy(candidate['next']),
                           **({'dimension_coverage': {key: value for key, value in candidate['validation']['dimension_coverage'].items()
                                                       if key != 'dimensions'}}
                              if 'dimension_coverage' in candidate['validation'] else {}),
                           **({'default_reconciled':lifecycle_changes} if lifecycle_changes else {}),
                           **({'default_lifecycle':deepcopy(candidate['default_lifecycle'])}
                              if 'default_lifecycle' in candidate else {}),
                           **({'goal_change':deepcopy(candidate['goal_change']), 'change_status':candidate['change_status']} if 'goal_change' in candidate else {})})
    next_commands = _plan_next_commands(plan,saved_path=saved_path,source_path=source_path)
    layout_guidance = {}
    if any(command.startswith("ds plan layout-request.json") for command in next_commands):
        layout_guidance = {"layout_request_guidance": {
            "file": "layout-request.json",
            "instruction": "使用原 goal 与 fields.layout={status:specified, source:user, value:{anchors:[...]}}；用户声明实际可见立柱与人物的不同 ID、标签、归属及 0–1 box=[x,y,w,h]，keep=true。锚点应取自实际构图；示意文字不是坐标，不自动生成立柱。先 plan 查看并明确选择，再严格编译。"}}
    return {'view':'summary','saved_plan':saved_path,'scope':plan['scope'],
            **layout_guidance,
            'constraints':deepcopy(plan['constraints']), 'candidates':candidates,
            **({'fact_receipt':deepcopy(plan['fact_receipt'])} if 'fact_receipt' in plan else {}),
            **({'semantic_facts':deepcopy(plan['semantic_facts'])} if 'semantic_facts' in plan else {}),
            **({'mature_coverage':deepcopy(plan['mature_coverage'])} if 'mature_coverage' in plan else {}),
            'conflicts':deepcopy(plan['conflicts']),'questions':deepcopy(plan['questions']),
            'choices':[{'id':c['id'],'kind':c['kind'],'target':c['target']}
                       for c in plan['choices'][:5]],
            'choice_count':len(plan['choices']),
            'details':'完整来源、差异及候选保存在 saved_plan；--verbose 输出完整计划。',
            'next_commands':next_commands,
            'note':'ready 只表示提示词规则通过，不是成图验收；专业细节按需补充。'}


def apply_plan(plan: Any, candidate_id: str, *, scene: dict | None = None) -> dict:
    """Replan from the request/current source; reject stale or edited previews."""
    if type(plan) is not dict or type(plan.get('plan_version')) is not int or plan.get('plan_version') not in (1, 2) or not isinstance(candidate_id,str) or not candidate_id:
        raise PlanError('plan_invalid_selection','先生成计划，再明确指定 candidate ID。')
    if plan.get('source_scene') is not None and scene is None:
        raise PlanError('plan_source_required','已有场景计划必须提供当前 --scene，以检查过期状态。')
    if scene!=plan.get('source_scene'):
        raise PlanError('plan_stale','当前场景与预览来源不同；重新运行 ds plan。')
    rebuilt=plan_intent(plan.get('request'),scene=scene,_historical=plan['plan_version']==1)
    if 'semantic_facts' not in plan:
        # Read-only additive metadata is not required for legacy previews.
        rebuilt.pop('semantic_facts',None)
    if rebuilt!=plan:
        raise PlanError('plan_changed','计划被改动或本地目录已更新；重新预览后再应用。')
    return _select_current_plan(rebuilt, candidate_id)


def _select_current_plan(plan: dict, candidate_id: str) -> dict:
    """Select a freshly computed transaction plan; persisted input must replay."""
    if plan['conflicts']:
        first = plan["conflicts"][0]
        detail = first.get("message") or "请检查相互冲突的要求。"
        raise PlanError("plan_conflicts", "请先解决简报冲突。" + detail, details=plan["conflicts"])
    if blocking := [q for q in plan['questions'] if q.get('blocking')]:
        raise PlanError('plan_questions','先明确待确认的目标、主体或未保留的输入；不会用旧场景冒充新请求。',details=blocking)
    chosen=next((c for c in plan['candidates'] if c['id']==candidate_id),None)
    if chosen is None:
        raise PlanError('plan_unknown_candidate','没有这个可用候选；请核对 candidates 和 conflicts。')
    return deepcopy(chosen['scene'])


def write_new_json(path: str, value: dict) -> None:
    """Atomically publish a new output, never truncate or overwrite an old file."""
    target=Path(path)
    if not target.parent.is_dir():
        raise PlanError('plan_output_directory','输出目录不存在。')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=target.parent,delete=False) as handle:
            temp=Path(handle.name)
            json.dump(value,handle,ensure_ascii=False,allow_nan=False,indent=2)
            handle.write('\n'); handle.flush(); os.fsync(handle.fileno())
        os.link(temp,target)
    except FileExistsError as exc:
        raise PlanError('plan_output_exists','输出已存在；请用新文件名，避免覆盖已有工作。') from exc
    finally:
        if temp is not None: temp.unlink(missing_ok=True)
