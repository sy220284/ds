"""Exact polarity facts, only within an already established owner/field.

The whole value must consist of finite standalone gaze/expression clauses.
Unknown words, conditionals, another actor, quotations and parenthetical
passages are not interpreted. This is not general negation recognition.
"""
from __future__ import annotations

import re

from .literal_text import _unquoted_characters

from .gaze_semantics import literal_gaze_fact, negative_gaze_operands
# Expression and gaze are separate axes even when a source joins them.
_POSITIVE = {"微笑": ("expression", "微笑")}
_NEGATIVE = {prefix + "微笑": ("expression", "微笑")
             for prefix in ("不", "不要", "绝不", "勿", "别", "禁止")}


def literal_polarities(text: object) -> list[tuple[str, str, bool, str]]:
    """Return (axis, canonical fact, affirmative, original clause) or no proof."""
    if not isinstance(text, str) or not text or len(text) > 12000:
        return []
    # A masked phrase can mention a control without declaring it.
    if sum(1 for _ in _unquoted_characters(text)) != len(text):
        return []
    clean=text.strip().rstrip("。；;")
    if group:=negative_gaze_operands(clean):
        return [("gaze",target,False,raw) for raw,_,_,target in group]
    clauses = re.split(r"[，,；;。\n]", clean)
    facts = []
    for clause in clauses:
        phrase = clause.strip()
        if phrase in _POSITIVE:
            facts.append((*_POSITIVE[phrase], True, phrase))
        elif phrase in _NEGATIVE:
            facts.append((*_NEGATIVE[phrase], False, phrase))
        else:
            if gaze := literal_gaze_fact(phrase):
                facts.append(("gaze", gaze[0], gaze[1], phrase))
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
