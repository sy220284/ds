"""Bounded source-span evidence for author-owned facts and automatic proposals.

No inference of new entities or physical conditions. Negation/uncertainty is
local to the matched phrase; an unrelated later negative cannot erase it.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from .core.literal_text import _unquoted_characters

_ACTIVE = {"specified", "inherited", "variable"}
_NEGATION = re.compile(r"(?:不需要|不想|不考虑|不再|不|别|勿|不要|禁止|避免|未|没有|不是|并非|不必|无需|无|排除|不得|不许)(?:再|要|出现|使用|添加|表现|呈现|选择|佩戴|保持|拍摄|令|让)?\s*$")
_BOUNDARY = re.compile(r"[^，,。；;！？!?\n]+")
_EMBEDDED = re.compile(r"屏幕|海报|画像|照片|倒影|画作|文字|印花|图案")

# Bounded visible held-object vocabulary shared by the free-text parser and
# framing planner. Large props (e.g. umbrellas) are parseable but do not prove
# that a torso crop will contain them. Quantifiers are paired with their noun.
_SMALL_HELD_OBJECT = r"(?:咖啡杯|(?:一杯)?咖啡|水杯|(?:一部)?手机|书本|书籍|(?:一本)?书|花束|(?:一朵)花)"
_HELD_VERB = r"(?:拿着|拿|握着|握住|握|端着|端|捧着)"
_HAND_WORD = r"(?:手里|手中)"
_HAND_POSITION_VERB = _HAND_WORD + r"(?:"+_HELD_VERB+r"|有)"
SHORT_HANDHELD = re.compile(_HAND_POSITION_VERB+r"(?:"+_SMALL_HELD_OBJECT+r"|雨伞)")
# Explicit reading of a physical book is a local hand/object action. A
# generic "看书" is not enough to establish the object's physical endpoints.
BOOK_READING = r"(?:阅读(?:书本|书籍|一本书)|翻看(?:一本书|书本|书籍))"
LOCAL_SMALL_OBJECT = re.compile(r"(?:(?:"+_HAND_POSITION_VERB+r"|"+_HELD_VERB+r")"+_SMALL_HELD_OBJECT+r"|(?:玩|看)手机|"+BOOK_READING+r")")

# A shared bounded general-walking predicate: it establishes locomotion,
# not a named footfall, contact side or phase.
WALK_ACTIVITY = r"(?:漫步|步行|走路|行走|散步|(?:走过|走在|经过)(?:平台|楼梯平台|长廊|走廊|通道|街道|小路|石桥))"

# A deliberately bounded proposition lexicon, distinct from broad cue search.
# Each successful match owns a whole predicate, not all words around it.
_PREDICATES = (
    ("hand_gesture", SHORT_HANDHELD),
    ("action", re.compile(r"(?:玩|看)手机|"+BOOK_READING)),
    ("action", re.compile(WALK_ACTIVITY)),
    ("head_pose", re.compile(r"侧脸|侧过脸|(?:头部?|脸部?)(?:朝向?|转向)(?:左|右)(?:边|侧)?")),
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


def visible_text(text: object) -> str:
    if not isinstance(text, str):
        return ""
    visible = dict(_unquoted_characters(text))
    return "".join(visible.get(i, " ") for i in range(len(text)))


def scoped_clauses(text: object) -> list[tuple[int,str,bool]]:
    """Prepare exact unquoted clauses once for a group of semantic matchers."""
    if not isinstance(text, str):
        return []
    from .goal_claims import local_question
    return [(clause.start(),clause.group(),
             local_question(text,clause.start(),text[clause.start():clause.end()]))
            for clause in _BOUNDARY.finditer(visible_text(text))]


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
            state = "uncertain" if uncertain else "negated" if _NEGATION.search(before) else "affirmed"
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


# Only visual exclusions with a finite identifiable target. Do not turn a
# location name, wish about brightness, or a negative verb about an actor into
# an exclusion of unrelated objects. Alias groups describe the same visual
# carrier needed by the existing planner, not new geometry.
_CARRIERS = {
    "灯塔": r"灯塔", "教堂": r"教堂", "钟楼": r"钟楼", "塔楼": r"塔楼", "城堡": r"城堡",
    "雪山": r"雪山", "山峰": r"山峰",
    "窗框": r"窗框|窗边|窗畔|窗前|落地窗|窗户",
    "鸟居": r"鸟居", "地面反光": r"地面反光|地面反射|地面倒影",
    "树木": r"树木|树林|树叶|枝叶|树枝",
    "桥": r"石桥|古桥|拱桥|木桥|廊桥|桥身",
    "栏杆": r"栏杆", "楼梯": r"楼梯|旋梯|台阶",
    "拱门": r"拱门|门洞|拱廊", "柱廊": r"柱廊|长廊|建筑走廊",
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
