"""Finite canonical classes for explicit current-shot declarations.

These exact aliases share the catalog and final goal guards' vocabulary.
They are not searched as substrings of descriptions or used to infer framing.
"""

from dataclasses import dataclass
import re

TYPED_SHOTS = {
    "full_body": "full", "full-body": "full", "全身": "full", "全身人像": "full",
    "half_body": "half", "half-body": "half", "waist_up": "half", "半身": "half", "半身人像": "half", "上半身": "half",
    "three_quarter": "three_quarter", "three-quarter": "three_quarter", "七分身": "three_quarter", "膝上景": "three_quarter",
    "headshot": "head", "face_close_up": "head", "头肩近景": "head", "面部特写": "head", "脸部特写": "head",
}


# The legacy public framing string can express two independent declarations:
# how much of the person is visible and how far the scene is framed. Keep the
# exact finite grammar here rather than asking each consumer to substring-match
# a prose description (which might mention a skirt or in-frame photograph).
FULL_WITH_DISTANCE = r"(?:全身(?:远景|全景)|(?:远景|全景)全身)"
SHOT_PREFIX = r"(?:单人|双人|人物|拍摄)?"
SHOT_CLAUSE = SHOT_PREFIX + r"(?:" + FULL_WITH_DISTANCE + r"|全身|七分身|膝上景|半身|中景|近景|远景|头肩近景|脸部特写|面部特写|特写|大特写|全景)"
_DISTANCE_ALIASES = {"远景":"远景", "全景":"全景", "中景":"中景", "近景":"近景",
                     "long":"远景", "long_shot":"远景", "wide":"全景", "wide_shot":"全景"}
_FULL_VISIBLE = re.compile(r"(?:人物|主体)?(?:从头到脚|头脚)(?:完整)?(?:入画|可见|出现)")
_FRAME_KEYS = ("shot","shot_size","shot_scale","scale","kind","setting","description","distance_class","size","景别")


@dataclass(frozen=True)
class FrameAxes:
    body: str | None = None
    distance: str | None = None
    body_conflict: bool = False
    distance_conflict: bool = False


def exact_frame_axes(value: object) -> FrameAxes | None:
    """Exact public control token, including the finite actor/shot prefix."""
    if not isinstance(value, str):
        return None
    text = re.sub(r"^"+SHOT_PREFIX, "", value.strip(), count=1)
    if re.fullmatch(FULL_WITH_DISTANCE, text):
        return FrameAxes("full", "远景" if "远景" in text else "全景")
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


def joined_full_distance(left: object, right: object) -> str | None:
    """Merge only the witnessed full-figure/distance pairs this planner offers."""
    a, b = exact_frame_axes(left), exact_frame_axes(right)
    if not a or not b or (a.body and b.body and a.body != b.body) or (
            a.distance and b.distance and a.distance != b.distance):
        return None
    body, distance = a.body or b.body, a.distance or b.distance
    return "全身" + distance if body == "full" and distance in ("远景", "全景") else None


def canonical_frame(value: str) -> str:
    axes = exact_frame_axes(value)
    if axes and axes.body == "full" and axes.distance in ("远景", "全景"):
        return "全身" + axes.distance
    return value


def candidate_frame(value: str) -> str:
    """A full-figure distance choice selects the existing intact distant box."""
    axes = exact_frame_axes(value)
    if axes and axes.body == "full" and axes.distance:
        return axes.distance
    # Only the solo candidate planner chooses these crop defaults.
    # Distance-only vocabulary stays independent in authored SceneSpecs.
    return {"中景": "半身", "近景": "面部特写", "头肩近景": "面部特写",
            "脸部特写": "面部特写", "特写": "面部特写"}.get(value, value)


# Existing final geometry/visibility readers can recognize intact figures even
# when a separate distance axis was authored, without losing the public prose.
TYPED_SHOTS.update(dict.fromkeys(("全身远景", "远景全身", "全身全景", "全景全身"), "full"))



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
