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


@dataclass(frozen=True)
class FrameAxes:
    body: str | None = None
    distance: str | None = None


def frame_axes(value: object) -> FrameAxes | None:
    if not isinstance(value, str):
        return None
    if re.fullmatch(FULL_WITH_DISTANCE, value):
        return FrameAxes("full", "远景" if "远景" in value else "全景")
    if value in ("远景", "全景", "中景", "近景"):
        return FrameAxes(distance=value)
    if value in TYPED_SHOTS:
        return FrameAxes(body=TYPED_SHOTS[value])
    return None


def joined_full_distance(left: object, right: object) -> str | None:
    """Merge only the witnessed full-figure/distance pairs this planner offers."""
    a, b = frame_axes(left), frame_axes(right)
    if not a or not b or (a.body and b.body and a.body != b.body) or (
            a.distance and b.distance and a.distance != b.distance):
        return None
    body, distance = a.body or b.body, a.distance or b.distance
    return "全身" + distance if body == "full" and distance in ("远景", "全景") else None


def canonical_frame(value: str) -> str:
    axes = frame_axes(value)
    if axes and axes.body == "full" and axes.distance in ("远景", "全景"):
        return "全身" + axes.distance
    return value


def candidate_frame(value: str) -> str:
    """A full-figure distance choice selects the existing intact distant box."""
    axes = frame_axes(value)
    return axes.distance if axes and axes.body == "full" and axes.distance else value


# Existing final geometry/visibility readers can recognize intact figures even
# when a separate distance axis was authored, without losing the public prose.
TYPED_SHOTS.update(dict.fromkeys(("全身远景", "远景全身", "全身全景", "全景全身"), "full"))
