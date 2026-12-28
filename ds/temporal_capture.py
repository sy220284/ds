"""Bounded author-ordered stages and an explicitly selected still-frame phase.

A sequence is not a set of simultaneous current facts. Only a complete
two-stage relation with an exact capture selector can establish one current
predicate. Unresolved sequences remain source prose, never speculative poses.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re

from .author_facts import FIRST_READ, actor_predicate, clause_modality, scoped_clauses

_NEXT = r"(?:然后|随后|接着|再)"
_FIRST = re.compile(r"(?:她|他)?先(?P<stage>.+)")
_PAIR = re.compile(r"(?:她|他)?先(?P<first>.+?)(?:" + _NEXT + r"|后)(?P<second>.+)")
_BARE_PAIR = re.compile(r"(?P<first>.+?)" + _NEXT + r"(?P<second>.+)")
_FOLLOW = re.compile(r"(?:她|他)?" + _NEXT + r"(?P<stage>.+)")
_CAPTURE = re.compile(r"(?:请)?(?:画面|镜头)?(?:捕捉|抓拍|定格)(?P<stage>.+?)(?:的)?(?:一瞬间|瞬间|一刻)")
_GAP = re.compile(r"\s*[，,；;。]\s*")
_RELEASE = re.compile(r"收起(?:笑意|笑容)|(?:笑意|笑容)(?:逐渐|渐渐|慢慢)?(?:回落|消退|收敛)")


def has_temporal_syntax(text: str) -> bool:
    return any(marker in text for marker in ("先","然后","随后","接着","再"))


def expression_phase(text: object) -> str | None:
    if not isinstance(text, str):
        return None
    if text == "微笑":
        return "smile"
    if _RELEASE.fullmatch(text):
        return "smile_releasing"
    return None


def _axis(text: str) -> str | None:
    from .intent_planner import _EXPRESSION_CLAUSE
    from .portrait_motion import kind
    if expression_phase(text) or re.fullmatch(_EXPRESSION_CLAUSE, text):
        return "expression"
    predicate = actor_predicate(text, 0, "phase")
    if predicate and predicate.axis in ("action", "pose", "head_pose"):
        return predicate.axis
    motion = kind(text)
    if motion in ("lying", "seated", "low"):
        return "pose"
    if motion in ("backstep", "stride", "jump_prepare", "jump", "landing", "stretch"):
        return "action"
    if motion == "face":
        return "expression"
    return None


def leading_phase_boundary(text: str) -> int | None:
    """Split only a proven identity/place prefix from a finite ordered stage."""
    from .intent_planner import _IDENTITY, _predicate_place, _recognition_view
    if not has_temporal_syntax(text) or _recognition_view(text)!=text or clause_modality(text):
        return None
    identity=_IDENTITY.match(text)
    if not identity:
        return None
    place=_predicate_place(text,identity.end())
    start=place.end() if place else identity.end()
    tail=text[start:]
    if pair:=_PAIR.fullmatch(tail):
        return start if _axis(pair["first"]) or _axis(pair["second"]) else None
    first=_FIRST.fullmatch(tail)
    return start if first and _axis(first["stage"]) else None


@dataclass(frozen=True)
class Stage:
    raw: str
    span: tuple[int, int]
    axis: str | None


@dataclass(frozen=True)
class CaptureGroup:
    parts: tuple[tuple[int, int], ...]
    stages: tuple[Stage, ...]
    selector: tuple[int, int] | None
    selected: int | None

    @property
    def current(self) -> Stage | None:
        return self.stages[self.selected] if self.selected is not None else None


def groups(text: str, sources, owners) -> list[CaptureGroup]:
    """Recognize contiguous bounded syntax over the parser's source slices."""
    if not has_temporal_syntax(text):
        return []
    from .intent_planner import _recognition_view, _unique_actor_scope, _BOUND_PRONOUN
    from .goal_claims import local_question

    uncertain = [(start, start+len(word)) for start,word,pending in scoped_clauses(text) if pending]
    def bounds(part):
        return part.offsets[0], part.offsets[-1]+1
    def certain(part):
        a,b = bounds(part)
        return (_recognition_view(part.text)==part.text and not clause_modality(part.text)
                and not local_question(text,a,part.text)
                and not any(a<hi and lo<b for lo,hi in uncertain)
                and _unique_actor_scope(sources,part,owners,_BOUND_PRONOUN.match(part.text)) is True)
    def adjacent(a,b):
        return bool(_GAP.fullmatch(text[bounds(a)[1]:bounds(b)[0]]))
    def stage(part, match, name):
        lo,hi = match.span(name)
        witness = part.witness((lo,hi))
        return Stage(match[name], (witness.start,witness.end) if witness else (-1,-1),
                     _axis(match[name]) if witness else None)
    result=[]
    index=0
    while index<len(sources):
        first=sources[index]
        if FIRST_READ.fullmatch(first.text):
            # Viewer reading order is not an actor's sequence of actions.
            index+=1
            continue
        pair=_PAIR.fullmatch(first.text)
        initial=_FIRST.fullmatch(first.text)
        following=sources[index+1] if index+1<len(sources) else None
        second=_FOLLOW.fullmatch(following.text) if following and adjacent(first,following) else None
        if not initial:
            # A bare, completely recognized first predicate can also be an
            # ordered stage; do not require the literal word 先.
            bare=_BARE_PAIR.fullmatch(first.text)
            if bare and _axis(bare["first"]) and _axis(bare["second"]):
                pair=bare
            elif not second or not _axis(first.text):
                if _CAPTURE.fullmatch(first.text) and (result or any(
                        has_temporal_syntax(part.text) and (clause_modality(part.text)
                        or re.match(r"(?:不要|别|禁止|不许)先",part.text)) for part in sources[:index])):
                    # A selector after an unresolved/conditional chain must
                    # not promote a keyword inside that chain to current fact.
                    result.append(CaptureGroup((bounds(first),),(),None,None))
                index+=1
                continue
        if pair:
            stages=(stage(first,pair,"first"),stage(first,pair,"second"))
            parts=[first]
        elif second:
            prior=(stage(first,initial,"stage") if initial else
                   Stage(first.text,bounds(first),_axis(first.text)))
            stages=(prior,stage(following,second,"stage"))
            parts=[first,following]
        elif initial and _axis(initial["stage"]):
            stages=(stage(first,initial,"stage"),)
            parts=[first]
        else:
            # Do not turn nouns beginning with 先 into temporal syntax.
            index+=1
            continue
        finish=index+len(parts)
        selector=sources[finish] if finish<len(sources) and adjacent(parts[-1],sources[finish]) else None
        capture=_CAPTURE.fullmatch(selector.text) if selector else None
        selected=None
        if capture:
            parts.append(selector)
            matches=[i for i,item in enumerate(stages) if item.raw==capture["stage"]]
            if (len(stages)==2 and all(item.axis for item in stages) and len(matches)==1
                    and all(certain(part) for part in parts)):
                selected=matches[0]
        if not any(item.axis for item in stages) and not (capture and _axis(capture["stage"])):
            # Camera directions and visual priority may use the same links.
            # An actual bounded actor operand is required to own a chain.
            index+=1
            continue
        result.append(CaptureGroup(tuple(bounds(part) for part in parts),stages,
                                   bounds(selector) if capture else None,selected))
        index+=len(parts)
    # One still frame cannot silently combine independently selected phases.
    if len(result)>1:
        result=[replace(group,selected=None) for group in result]
    return result


def matching_frames(text: str, sources, owners, fields: dict) -> list[CaptureGroup]:
    """Prove that the current exact field still agrees with selected source."""
    if len(owners)!=1 or owners[0]=="character.":
        return []
    result=[]
    for group in groups(text,sources,owners):
        current=group.current
        if current is None:
            continue
        path=f"subjects.{owners[0]}.{current.axis}"
        row=fields.get(path,{})
        if row.get("status") in ("specified","inherited","variable") and row.get("value")==current.raw:
            result.append(group)
    return result
