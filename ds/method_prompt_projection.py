"""Model-only projection of registered nonvisual method parameters.

The generated coordinates and chosen values remain in the source recipe.
For legacy text fields, source tags alone are not sufficient evidence: require
the whole canonical rendered instruction, including its deterministic scaffold.
Never remove a matching phrase from an author's free-text parameter.
"""
from __future__ import annotations

import re

_STOCHASTIC = frozenset(("pattern-random", "pattern-scatter"))
_SEED = "随机种子={seed}；"
_PARAMETER = re.compile(r"\{([a-z_]+)\}")
_NUMBER = r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"


def compact_scaffold_instruction(rendered: dict) -> tuple[str, dict | None]:
    """Only suppress the seed at its registered template slot."""
    text = rendered["instruction"]
    method = rendered["id"]
    if method not in _STOCHASTIC:
        return text, None
    from .methods import _expand, method_schema

    template = method_schema(method)["template"]
    if template.count(_SEED) != 1:
        return text, None
    parameters = rendered["parameters"]
    prefix = _expand(template.split(_SEED, 1)[0], parameters)
    seed = parameters["seed"]
    token = _expand(_SEED, parameters)
    if not text.startswith(prefix + token):
        return text, None
    return (prefix + text[len(prefix + token):],
            {"method": method, "parameter": "seed", "value": seed})


def _candidate_matches(text: str, method: str) -> list:
    """Recover parameters from this exact owned template, not arbitrary tokens."""
    from .methods import MethodError, method_schema, render_method

    schema = method_schema(method)
    template = schema["template"]
    # This parser is deliberately limited to the two stochastic schemas:
    # one unrestricted string and the remaining bounded scalar arguments.
    before, marker, tail = template.partition("{elements}")
    if not marker:
        return []
    pattern = []
    pos = 0
    for match in _PARAMETER.finditer(tail):
        name = match[1]
        if schema["params"][name]["type"] not in {"number", "integer"}:
            return []
        pattern.extend((re.escape(tail[pos:match.start()]), f"(?P<{name}>{_NUMBER})"))
        pos = match.end()
    pattern.append(re.escape(tail[pos:]))
    suffix = re.compile("".join(pattern))
    delimiter = tail.split("{", 1)[0]
    if not delimiter:
        return []
    starts = [m.start() for m in re.finditer(re.escape(before), text)
              if m.start() == 0 or text[m.start()-1] == "；"]
    if len(starts) > 8:
        return []
    candidates = []
    for start in starts:
        element_start = start + len(before)
        positions = [m.start() + element_start for m in
                     re.finditer(re.escape(delimiter), text[element_start:])]
        if len(positions) > 8:
            return []
        for end in positions:
            match = suffix.match(text, end)
            if match is None:
                continue
            params = {"elements": text[element_start:end]}
            try:
                params.update({key: float(value) if any(c in value for c in ".eE") else int(value)
                               for key, value in match.groupdict().items()})
                rendered = render_method(method, params)
            except (ValueError, OverflowError, MethodError):
                continue
            original = rendered["instruction"]
            stop = start + len(original)
            if not text.startswith(original, start) or (stop != len(text) and text[stop] != "；"):
                continue
            projected, trace = compact_scaffold_instruction(rendered)
            if trace:
                candidates.append((start, stop, projected, trace))
    return candidates


def compact_method_composition(text: str, source: str | None) -> tuple[str, list[dict]]:
    """Remove only proven generated metadata; ambiguous ownership stays literal."""
    if not isinstance(source, str) or len(text) > 65_536:
        return text, []
    methods = _STOCHASTIC.intersection(
        tag.removeprefix("method:") for tag in source.split(" + ") if tag.startswith("method:")
    )
    candidates = []
    for method in sorted(methods):
        matches = _candidate_matches(text, method)
        # Repeated or nested identical recipes cannot establish unique textual
        # ownership. Retain them rather than guess which part was authored.
        if len(matches) == 1:
            candidates.extend(matches)
    candidates.sort(key=lambda row: row[0])
    if any(a[1] > b[0] for a, b in zip(candidates, candidates[1:])):
        return text, []
    for start, stop, projected, _ in reversed(candidates):
        text = text[:start] + projected + text[stop:]
    return text, [row[3] for row in candidates]
