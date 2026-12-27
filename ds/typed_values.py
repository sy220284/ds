"""Bounded number tokens, independent of author ownership and source offsets.

Only normalize the already identified number token. Never transform a whole
brief or infer a unit from another subject, a quoted label, or a free number.
"""
from __future__ import annotations

from fractions import Fraction
import re

from .core.scene_contract import _ASPECT_MAX_SIDE

_DECIMAL_TRANSLATION = str.maketrans("０１２３４５６７８９．％：／", "0123456789.%:/")
ARABIC_DECIMAL = r"[0-9０-９]+(?:[.．][0-9０-９]+)?"
HAN_INTEGER = r"[零一二两三四五六七八九十百]+"
NUMBER_TOKEN = rf"(?:{ARABIC_DECIMAL}|{HAN_INTEGER})"


def narrow_numeric(text: str) -> str:
    """One-to-one width conversion, limited to the numeric token."""
    return text.translate(_DECIMAL_TRANSLATION)


def bounded_integer(text: str) -> int | None:
    """Canonicalize the small explicit integer vocabulary (not ranges)."""
    text = narrow_numeric(text)
    if text.isascii() and text.isdecimal():
        return int(text) if len(text) <= 3 else None
    digits = dict(zip('零一二三四五六七八九', range(10))) | {'两': 2}
    if text in digits:
        return digits[text]
    match = re.fullmatch(r'(?:(?P<h>[一二两三四五六七八九])百零?)?'
                         r'(?:(?P<t>[一二两三四五六七八九]?)十)?'
                         r'(?P<u>[一二三四五六七八九])?', text)
    if not match or not text or (match['h'] is None and match['t'] is None):
        return None
    # 一百二 is ambiguous shorthand; do not silently select 102 or 120.
    if match['h'] and match['t'] is None and match['u'] and '零' not in text:
        return None
    return (100 * digits.get(match['h'], 0) +
            (10 * digits.get(match['t'], 1) if match['t'] is not None else 0) +
            digits.get(match['u'], 0))


def exact_number(text: str) -> Fraction | None:
    """Decimal/integer value as exact rational arithmetic, not binary float."""
    text = narrow_numeric(text)
    if len(text) > 32:
        return None
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text):
        return Fraction(text)
    integer = bounded_integer(text)
    return Fraction(integer) if integer is not None else None


_RATIO_PREFIX = r"(?:画幅|宽高比|输出比例|横幅|竖幅)"
_RATIO_LITERAL = rf"{NUMBER_TOKEN}\s*[:：/／比]\s*{NUMBER_TOKEN}"
_LEGACY_RATIO_LITERAL = rf"{ARABIC_DECIMAL}\s*[:：/／]\s*{ARABIC_DECIMAL}"
RATIO_CLAUSE = rf"(?:{_RATIO_PREFIX}\s*{_RATIO_LITERAL}|{_LEGACY_RATIO_LITERAL})(?:\s*(?:横幅|竖幅))?"


def ratio_literal_match(text: str, *, explicit: bool = False) -> re.Match[str] | None:
    literal = _RATIO_LITERAL if explicit else _LEGACY_RATIO_LITERAL
    return re.fullmatch(
        rf"(?P<prefix>{_RATIO_PREFIX})?\s*(?P<ratio>(?(prefix){_RATIO_LITERAL}|{literal}))"
        r"(?:\s*(?P<direction>横幅|竖幅))?", text
    )


def canonical_ratio(text: str, *, explicit: bool = False) -> str | None:
    """Interpret a bound aspect-ratio token, never an unscoped decimal pair."""
    match = ratio_literal_match(text, explicit=explicit)
    if match is None:
        return None
    pair = narrow_numeric(re.sub(r"\s+", "", match["ratio"]))
    left, right = re.split(r"[:/比]", pair)
    if re.fullmatch(r"[0-9]+", left) and re.fullmatch(r"[0-9]+", right):
        # Preserve the established positive integer spelling and the
        # validator's existing component-size and ratio limits.
        return f"{left}:{right}"
    if not (explicit or match["prefix"] or match["direction"]):
        return None
    w, h = exact_number(left), exact_number(right)
    if w is None or h is None or w <= 0 or h <= 0 or max(w, h) > _ASPECT_MAX_SIDE:
        return None
    ratio = w / h
    return f"{ratio.numerator}:{ratio.denominator}"
