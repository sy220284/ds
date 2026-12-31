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
    # Ordinary colloquial 一百二 = 一百二十; 一百零二 retains units.
    if match['h'] and match['t'] is None and match['u'] and '零' not in text:
        return 100 * digits[match['h']] + 10 * digits[match['u']]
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


RATIO_DIRECTION = r"(?:横幅|竖幅|横版|竖版|横构图|竖构图|横图|竖图)"
# An actual final-image directive is not the numeric text printed on an
# object. The complete prefix binds the following pair to delivery.
_OUTPUT_RATIO_PREFIX = r"(?:实际|最终)(?:照片|成图|出图|输出画面|输出图像)(?:的)?(?:画幅|宽高比|比例)?(?:请)?(?:使用|采用|用|设为|为|是)"
_RATIO_PREFIX = rf"(?:{_OUTPUT_RATIO_PREFIX}|画幅|宽高比|输出比例|{RATIO_DIRECTION})"
_RATIO_LITERAL = rf"{NUMBER_TOKEN}\s*[:：/／比]\s*{NUMBER_TOKEN}"
_LEGACY_RATIO_LITERAL = rf"{ARABIC_DECIMAL}\s*[:：/／]\s*{ARABIC_DECIMAL}"
_DIRECTION_SUFFIX = rf"\s*(?:[，,]\s*)?{RATIO_DIRECTION}"
_SCALAR_RATIO = rf"(?:{RATIO_DIRECTION})?宽高比\s*{ARABIC_DECIMAL}(?:{_DIRECTION_SUFFIX})?"
_LONG_EDGE_RATIO = rf"(?:照片|画面)长边是短边的\s*{ARABIC_DECIMAL}\s*倍{_DIRECTION_SUFFIX}"
RATIO_CLAUSE = (rf"(?:要求)?(?:(?:{_RATIO_PREFIX}\s*{_RATIO_LITERAL}|{_LEGACY_RATIO_LITERAL})(?:{_DIRECTION_SUFFIX})?"
                rf"|{_RATIO_LITERAL}{_DIRECTION_SUFFIX}|{_SCALAR_RATIO}|{_LONG_EDGE_RATIO})")


def ratio_directions(text: str) -> set[str]:
    return {"横幅" if x.startswith("横") else "竖幅" for x in re.findall(RATIO_DIRECTION,text)}


def ratio_literal_match(text: str, *, explicit: bool = False) -> re.Match[str] | None:
    literal = _RATIO_LITERAL if explicit else _LEGACY_RATIO_LITERAL
    # Broad explicit pair syntax is admitted only with a prefix, suffix,
    # or a field-bound caller. Bare decimal pairs remain invalid below.
    match = re.fullmatch(
        rf"(?:要求)?(?P<prefix>{_RATIO_PREFIX})?\s*(?P<ratio>{_RATIO_LITERAL})"
        rf"(?:\s*(?:[，,]\s*)?(?P<direction>{RATIO_DIRECTION}))?",text)
    if match and (match["prefix"] or match["direction"] or explicit or re.fullmatch(literal,match["ratio"])):
        return match
    return None


def output_ratio_literal_match(text: str) -> re.Match[str] | None:
    match=ratio_literal_match(text)
    return match if match and match["prefix"] and re.fullmatch(_OUTPUT_RATIO_PREFIX,match["prefix"]) else None


def _ratio_number(value: Fraction | None) -> str | None:
    if value is None or value <= 0 or max(value.numerator,value.denominator)>_ASPECT_MAX_SIDE:
        return None
    return f"{value.numerator}:{value.denominator}"


def canonical_ratio(text: str, *, explicit: bool = False) -> str | None:
    """Interpret a bound aspect quantity; never infer orientation from a long side alone."""
    if re.fullmatch(_SCALAR_RATIO,text):
        match=re.search(ARABIC_DECIMAL,text)
        return _ratio_number(exact_number(match[0])) if match else None
    if re.fullmatch(_LONG_EDGE_RATIO,text):
        match=re.search(ARABIC_DECIMAL,text)
        value=exact_number(match[0]) if match else None
        if value is None or value<1:
            return None
        return _ratio_number(1/value if "竖幅" in ratio_directions(text) else value)
    match = ratio_literal_match(text, explicit=explicit)
    if match is None:
        return None
    pair = narrow_numeric(re.sub(r"\s+", "", match["ratio"]))
    left, right = re.split(r"[:/比]", pair)
    if re.fullmatch(r"[0-9]+", left) and re.fullmatch(r"[0-9]+", right):
        return f"{left}:{right}"
    if not (explicit or match["prefix"] or match["direction"]):
        return None
    w, h = exact_number(left), exact_number(right)
    if w is None or h is None or w <= 0 or h <= 0 or max(w, h) > _ASPECT_MAX_SIDE:
        return None
    return _ratio_number(w/h)


def focal_number(text: str) -> float | None:
    """Normalize the bounded numeric portion of an already scoped lens operand."""
    value=exact_number(text)
    return float(value) if value is not None and value>0 else None
