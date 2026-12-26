"""Finite scene-side pre/postconditions for registered visual recipes.

This is a specification witness, not a source of inferred geometry or lamps.
Only explicit anchors and affirmative literal light declarations can serve as
proof. Unknown geometry or light sources remain a review, never pixels.
"""
from __future__ import annotations

import re

from .actor_applicability import scene_actor_ids
from .author_facts import scoped_matches, field_text
from .frame_visibility import _scopes

EYE_THIRDS = "atl-04-cf9e3946d821"
EMPTY_SHOT = "atl-11-50e36abc7cc1"
PRACTICAL = "atl-05-4d25c7c404fb"
_STUDIO = frozenset((
    "atl-05-1d520a8d7878",  # butterfly light requires a named artificial key
    "atl-05-6abebc6447ca",  # split key
    "atl-05-8da5252e6c84",  # back light rig
    "atl-05-c808a8a8d8cf",  # Rembrandt key
    "atl-05-e732d82bc90e",  # physical flag
))
_FACE_NAMES = frozenset(("脸", "脸部", "面部", "人物面部", "人物脸部", "脸部特写", "面部特写", "双眼", "眼部", "眼睛"))


def visible_actors(scene):
    scopes = _scopes(scene)
    return {actor for actor in scene_actor_ids(scene) if scopes.get(actor, {}).get("mode") != "offscreen"}


def _anchors(scene):
    row = scene["fields"].get("layout", {})
    layout = row.get("value")
    if row.get("status") not in ("specified", "inherited", "variable") or not isinstance(layout, dict):
        return []
    from .frame_visibility import excluded_anchor_ids
    excluded = set(excluded_anchor_ids(scene))
    return [a for a in layout.get("anchors", []) if a["id"] not in excluded]


def eye_line_conflict(scene, line):
    """A line outside a declared face/eye box cannot contain that eye.

    A whole-body box alone is not a measurement of the eyes. No precise eye
    anchor is invented. A 1% frame tolerance represents the recipe's word
    '附近', not a measured pixel guarantee.
    """
    if line not in ("左侧纵向三分线", "右侧纵向三分线"):
        return None
    actors = visible_actors(scene)
    if len(actors) != 1:
        return None
    actor = next(iter(actors))
    anchors = [a for a in _anchors(scene) if a.get("subject") == actor
               and any(a.get(key) in _FACE_NAMES for key in ("role", "label"))]
    if not anchors:
        return None
    x = 1 / 3 if line.startswith("左") else 2 / 3
    # An eye-specific box narrows the witness; all declared face boxes that
    # are not proven mutually exclusive remain candidates for this one owner.
    eyes = [a for a in anchors if any(a.get(key) in {"双眼", "眼部", "眼睛"} for key in ("role", "label"))]
    boxes = eyes or anchors
    if not any(a["box"][0]-.01 <= x <= a["box"][0]+a["box"][2]+.01 for a in boxes):
        return {"subject": actor, "line": line, "anchor_ids": [a["id"] for a in boxes]}
    return None


def _authored_light_texts(scene):
    fields = scene["fields"]
    # Goal is preserved author wording (including accepted residual text).
    # Generated light proposals and directions cannot witness a physical lamp.
    texts = [scene.get("goal", ""), field_text(fields, "scene")]
    light = fields.get("light", {})
    if not str(light.get("source", "")).startswith(("default:", "direction:", "shot:", "method:")):
        texts.append(field_text(fields, "light"))
    return texts


def _affirmative(texts, cue):
    return any(span.state == "affirmed" for text in texts for span in scoped_matches(text, cue, physical_owner=True))


def light_source_review(scene, identity, params, inventory):
    """Named physical fixtures require real declarations; an abstract lighting
    resemblance is not permission to invent the pictured fixture.
    """
    texts = _authored_light_texts(scene)
    # Authored labels of explicit visible entities are also exact source names.
    labels = {o["label"] for o in inventory if o["kind"] in {"declared_object", "layout_anchor"}}
    exclusion = field_text(scene["fields"], "negative")
    if identity == PRACTICAL:
        value = params.get("visible_fixture")
        if isinstance(value, str) and (_affirmative(texts, re.escape(value)) or value in labels):
            if not re.search(re.escape(value), exclusion):
                return None
        return {"source": value, "reason": "visible_fixture_requires_affirmed_declaration"}
    if identity in _STUDIO:
        # A declared studio/rig is necessary, but not sufficient to replace
        # an affirmative natural source in a single-frame light instruction.
        natural = _affirmative(texts, r"阳光|日光|日落|日出|天光|窗光|月光")
        studio = _affirmative(texts, r"影棚|棚拍|摄影棚|主灯|柔光箱|聚光灯|哑黑旗|黑旗")
        if not studio or natural:
            return {"reason": "studio_light_requires_affirmed_compatible_source",
                    "natural_source_declared": natural, "studio_source_declared": studio}
    return None
