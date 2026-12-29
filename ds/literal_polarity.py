"""Exact polarity facts, only within an already established owner/field.

The whole value must consist of finite standalone gaze/expression clauses.
Unknown words, conditionals, another actor, quotations and parenthetical
passages are not interpreted. This is not general negation recognition.
"""
from __future__ import annotations

import re

from .literal_text import _unquoted_characters

_CAMERA = ("看镜头", "看向镜头", "对视镜头", "看相机", "直视镜头", "注视镜头", "看向相机")
_POSITIVE = {phrase: ("gaze", "camera:lens") for phrase in _CAMERA}
_POSITIVE["微笑"] = ("expression", "微笑")
# Distinct explicitly known targets, not arbitrary nouns or actor names.
for _target in ("窗外", "远方", "远处", "前方", "左侧", "右侧", "上方", "下方"):
    for _verb in ("看向", "注视", "看着", "看"):
        _POSITIVE[_verb + _target] = ("gaze", _target)

_NEGATIVE = {prefix + phrase: atom for phrase, atom in _POSITIVE.items()
             for prefix in ("不", "不要", "绝不", "勿", "别", "禁止")}
# A complete actor-owned camera-avoidance clause expresses negative gaze,
# without selecting any positive direction or target.
CAMERA_AVOIDANCE = ("避开镜头", "避开相机")
_NEGATIVE.update({phrase: ("gaze", "camera:lens") for phrase in CAMERA_AVOIDANCE})


def literal_polarities(text: object) -> list[tuple[str, str, bool, str]]:
    """Return (axis, canonical fact, affirmative, original clause) or no proof."""
    if not isinstance(text, str) or not text or len(text) > 12000:
        return []
    # A masked phrase can mention a control without declaring it.
    if sum(1 for _ in _unquoted_characters(text)) != len(text):
        return []
    clauses = re.split(r"[，,；;。\n]", text.strip().rstrip("。；;"))
    facts = []
    for clause in clauses:
        phrase = clause.strip()
        if phrase in _POSITIVE:
            facts.append((*_POSITIVE[phrase], True, phrase))
        elif phrase in _NEGATIVE:
            facts.append((*_NEGATIVE[phrase], False, phrase))
        else:
            from .author_facts import directional_gaze_fact
            if direction := directional_gaze_fact(phrase):
                facts.append(("gaze", direction[0], direction[1], phrase))
            else:
                return []
    return facts


def polarity_conflict(facts, *, axis: str) -> tuple[str, str] | None:
    """Two complete opposite declarations for the same canonical fact."""
    positives = {key: phrase for kind, key, yes, phrase in facts if kind == axis and yes}
    for kind, key, yes, phrase in facts:
        if kind == axis and not yes and key in positives:
            return positives[key], phrase
    return None
