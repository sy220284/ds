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


@dataclass(frozen=True)
class SideActor:
    """One exact side-identified live actor, independent of scene subject ID."""
    entity: AuthorSpan
    identity: AuthorSpan
    clothing: AuthorSpan
    clause: AuthorSpan
    gender: str
    side: str

    @property
    def entity_id(self):
        return f"entity:{self.entity.start}"

    def garment_witnesses(self):
        from .semantic_domains import wardrobe_value_atoms
        return [(axis,canonical,AuthorSpan(self.clothing.text[a:b],
                    self.clothing.start+a,self.clothing.start+b,"affirmed"))
                for axis,canonical,a,b in wardrobe_value_atoms(self.clothing.text)]


def explicit_side_roster(text: str) -> tuple[SideActor, ...]:
    """Two distinct opposite-side heads in a proved physical location.

    No identity is inferred from garment color, gender uniqueness, or source
    order. The scope is intentionally finite: a leading complete physical
    locative, followed by two adjacent actor+garment clauses in one sentence.
    """
    if not all(token in text for token in ("左","右","穿")):
        return ()
    from .intent_planner import (_SIDE_IDENTITY, _SINGULAR_ACTOR, _gender_evidence,
                                 _predicate_place, _entity_scope, _OTHER_IDENTITY,
                                 _IDENTITY, _FRAME_UNCERTAINTY)
    from .semantic_domains import named_garment
    from .goal_claims import local_question
    parts=scoped_clauses(text)
    if len(parts)<3:
        return ()
    origin,setting,modal=parts[0]
    if (modal or origin!=0 or text[:len(setting)]!=setting
            or local_question(text,origin,setting)
            or not (place:=_predicate_place(setting,0)) or place.end()!=len(setting)
            or _entity_scope(setting).represented):
        return ()
    actors=[]
    end=len(setting)
    for start,clause,modal in parts[1:3]:
        if (modal or text[start:start+len(clause)]!=clause or local_question(text,start,clause)
                or not re.fullmatch(r"[，,；;\s]+",text[end:start])
                or _entity_scope(clause).represented):
            return ()
        head=_SIDE_IDENTITY.match(clause)
        if not head or not (identity:=_SINGULAR_ACTOR.search(head.group())):
            return ()
        gender=_gender_evidence(identity.group())
        wearing=re.fullmatch(r"(?:穿着|身穿|穿)(?P<garment>.+)",clause[head.end():])
        if not gender or not wearing or not named_garment(wearing["garment"]):
            return ()
        gl,gh=(start+head.end()+v for v in wearing.span("garment"))
        end=start+len(clause)
        actors.append(SideActor(AuthorSpan(head.group(),start,start+head.end(),"affirmed"),
            AuthorSpan(identity.group(),start+identity.start(),start+identity.end(),"affirmed"),
            AuthorSpan(wearing["garment"],gl,gh,"affirmed"),
            AuthorSpan(clause,start,end,"affirmed"),gender[1],head["side"]))
    if {r.side for r in actors}!={"左","右"}:
        return ()
    if any(not modal and (_SIDE_IDENTITY.match(clause) or _OTHER_IDENTITY.match(clause)
                or _IDENTITY.match(clause) or _FRAME_UNCERTAINTY.search(clause))
            for _,clause,modal in parts[3:]):
        return ()
    return tuple(actors)


def mutual_gaze_predicate(text: str, genders: tuple[str, str]):
    """An exact plural reciprocal claim with a compatible known pair."""
    match=re.fullmatch(r"(?P<pronoun>她们|他们|两人|二人)(?:都|相互)?(?:看向|望向|注视|凝视|看着|看)(?P<target>彼此|对方)",text)
    if not match or match["pronoun"]=="她们" and set(genders)!={"female"}:
        return None
    return match.span("target")


def mutual_side_gaze(text: str, roster: tuple[SideActor,...]):
    """Only the immediately adjacent, affirmative group gaze of this pair."""
    if len(roster)!=2:
        return None
    from .goal_claims import local_question
    end=roster[1].clause.end
    for start,clause,modal in scoped_clauses(text):
        if start<=end:
            continue
        if (modal or text[start:start+len(clause)]!=clause or local_question(text,start,clause)
                or not re.fullmatch(r"[，,；;\s]+",text[end:start])):
            return None
        bounds=mutual_gaze_predicate(clause,(roster[0].gender,roster[1].gender))
        if not bounds:
            return None
        a,b=bounds
        return (AuthorSpan(clause,start,start+len(clause),"affirmed"),
                AuthorSpan(clause[a:b],start+a,start+b,"affirmed"))
    return None

def bound_mutual_gaze_matches(fact, value):
    """Verify an admitted reciprocal target against both exact side heads."""
    from .intent_planner import _SIDE_IDENTITY, _gender_evidence
    relation=fact.get("relation")
    raw=fact.get("raw")
    canonical=fact.get("canonical")
    if not isinstance(relation,dict) or relation.get("object_role")!="live_subject" or not isinstance(raw,str):
        return False
    a,b=fact.get("entity"),relation.get("target_entity")
    if not isinstance(a,dict) or not isinstance(b,dict):
        return False
    left,right=a.get("raw"),b.get("raw")
    if not isinstance(left,str) or not isinstance(right,str):
        return False
    heads=(_SIDE_IDENTITY.fullmatch(left),_SIDE_IDENTITY.fullmatch(right))
    genders=(_gender_evidence(left),_gender_evidence(right))
    if not all(heads) or heads[0]["side"]==heads[1]["side"] or not all(genders):
        return False
    bounds=mutual_gaze_predicate(raw,(genders[0][1],genders[1][1]))
    spans=(a.get("span"),b.get("span"))
    if not bounds or not all(isinstance(span,list) and len(span)==2 and all(type(v) is int for v in span) for span in spans):
        return False
    start,stop=bounds
    return (all(0<=span[0]<span[1]<=fact["span"][0] and span[1]-span[0]==len(name)
                for span,name in zip(spans,(left,right)))
            and spans[0]!=spans[1] and relation.get("object_raw")==raw[start:stop]
            and relation.get("object_span")==[fact["span"][0]+start,fact["span"][0]+stop]
            and isinstance(value,dict) and value.get("target")==canonical and value.get("description")==raw
            and fact.get("polarity")=="affirmed" and isinstance(canonical,str)
            and bool(re.fullmatch(r"subject:[a-z][a-z0-9_-]*",canonical))
            and canonical!=f"subject:{fact.get('owner')}")
