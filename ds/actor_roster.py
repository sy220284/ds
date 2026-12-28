"""Bounded source spans for an explicitly quantified pair in one frame.

A head-named gaze claim is not a roster merely because it mentions two
people. Require a real pair setting and two distinct, explicit actor heads
in contiguous unquoted affirmative clauses. Scene IDs remain user bindings.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from .author_facts import AuthorSpan, scoped_clauses, clause_modality, visible_text

_PAIR_HEAD = re.compile(r"(?:两|二|2)(?:个人|位人物|名人物|人)")
_GAZE_VERB = re.compile(r"看着|看向|望向|注视|凝视|直视|看")


def pair_setting(clause: str):
    """Return exact count, setting and optional shared pose spans."""
    from .intent_planner import _actor_location, _predicate_place
    head = _PAIR_HEAD.match(clause)
    if not head or visible_text(clause)!=clause or clause_modality(clause):
        return None
    if place := _predicate_place(clause,head.end()):
        if place.end() == len(clause):
            return head.span(),place.span(),None
    if relation := _actor_location(clause,head.end()):
        if relation.predicate[1] == len(clause) and relation.axis == "pose":
            return head.span(),relation.anchor,relation.predicate
    return None


def gaze_predicate(text: str):
    """Finite explicit target, not an inference from scene content."""
    from .intent_planner import _FEMALE_CUE, _MALE_CUE
    verb = _GAZE_VERB.match(text)
    if not verb:
        return None
    target = text[verb.end():]
    if target in ("镜头","相机"):
        kind="camera"
    elif _FEMALE_CUE.fullmatch(target):
        kind="female"
    elif _MALE_CUE.fullmatch(target):
        kind="male"
    else:
        return None
    return kind,(verb.end(),len(text))


@dataclass(frozen=True)
class ActorGaze:
    entity: AuthorSpan
    gender: str
    predicate: AuthorSpan
    target: AuthorSpan
    target_kind: str

    @property
    def entity_id(self):
        return f"entity:{self.entity.start}"


@dataclass(frozen=True)
class PairGazeGraph:
    setting: AuthorSpan
    actors: tuple[ActorGaze,ActorGaze]

    def target_entity(self, actor: ActorGaze):
        return next((row.entity for row in self.actors if row.gender==actor.target_kind),None)


def _head_gaze(text: str, origin: int):
    from .intent_planner import _IDENTITY, _gender_evidence
    head = _IDENTITY.match(text)
    if not head or not (gender := _gender_evidence(head.group())):
        return None
    raw = text[head.end():]
    target = gaze_predicate(raw)
    if not target:
        return None
    kind,(lo,hi)=target
    start=origin+head.end()
    return ActorGaze(AuthorSpan(head.group(),origin,start,"affirmed"),gender[1],
                     AuthorSpan(raw,start,origin+len(text),"affirmed"),
                     AuthorSpan(raw[lo:hi],start+lo,start+hi,"affirmed"),kind)


def has_named_gaze_head(text: str) -> bool:
    """An incomplete explicit actor-head relation may still require review."""
    from .goal_claims import local_question
    return any(not uncertain and text[origin:origin+len(clause)]==clause
               and not local_question(text,origin,clause) and _head_gaze(clause,origin)
               for origin,clause,uncertain in scoped_clauses(text))


def explicit_pair_gaze_graph(text: str) -> PairGazeGraph | None:
    """One pair + two distinct subject-head clauses in the same sentence."""
    if not _PAIR_HEAD.search(text):
        return None
    from .goal_claims import local_question
    from .intent_planner import _OTHER_IDENTITY, _FRAME_UNCERTAINTY
    parts = scoped_clauses(text)
    matches=[]
    for i,(origin,setting,uncertain) in enumerate(parts[:-2]):
        if uncertain or text[origin:origin+len(setting)]!=setting or not pair_setting(setting):
            continue
        if local_question(text,origin,setting):
            continue
        actors=[]
        end=origin+len(setting)
        for start,clause,modal in parts[i+1:i+3]:
            # Do not cross a sentence, quote/parenthesis, conditional or
            # omitted clause. Adjacent source offsets, not text searches,
            # distinguish a repeated target noun from a subject head.
            if (modal or text[start:start+len(clause)]!=clause or local_question(text,start,clause)
                    or not re.fullmatch(r"[，,；;\s]+",text[end:start])):
                break
            actor=_head_gaze(clause,start)
            if not actor:
                break
            actors.append(actor)
            end=start+len(clause)
        if (len(actors)==2 and {row.gender for row in actors}=={"female","male"}
                and all(row.target_kind!=row.gender for row in actors)):
            # A later extra actor or another head-named gaze makes these
            # two clauses insufficient to close the frame's actor roster.
            outside=parts[:i]+parts[i+3:]
            if any(not modal and text[start:start+len(clause)]==clause
                   and (_head_gaze(clause,start) or _OTHER_IDENTITY.match(clause) or _FRAME_UNCERTAINTY.search(clause))
                   for start,clause,modal in outside):
                continue
            matches.append(PairGazeGraph(AuthorSpan(setting,origin,origin+len(setting),"affirmed"),tuple(actors)))
    return matches[0] if len(matches)==1 else None
