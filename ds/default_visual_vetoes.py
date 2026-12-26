"""Bounded author clauses that veto an incompatible automatic visual value.

Not a general prose classifier. Unknown or represented conditions remain
unresolved; exact physical clauses retain their source slice.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from collections.abc import Sequence

from .author_facts import field_text, scoped_clauses
from .core.scene_contract import _SUBJECT_RE, _ALIAS_RE

_ACTOR = r"(?:(?:一位|这位|同一位)?(?:女生|女性|女子|人物|主体|她|男生|男性|男子|他)(?:的)?)?"
_NOT = r"(?:不要|禁止|避免|排除|不许|不得|别|勿|不)"
_MOUTH = r"(?:微张嘴|微张唇|嘴唇微张|唇部微张|微微张嘴)"
_MOUTH_EXCLUDED = re.compile(_ACTOR + _NOT + _MOUTH)
_HAIR_TIED = re.compile(_ACTOR + r"(?P<literal>扎起头发|扎头发|把头发扎起来|头发扎起来|头发扎起)")
_SPOTS = re.compile(r"(?:(?:画面|背景)(?:中|里)?)?" + _NOT +
                    r"(?:出现|添加|保留)?(?:任何|所有)?(?:背景)?(?:亮斑|光斑)(?:出现|入画)?")
_MOUTH_BARE = re.compile(_MOUTH)
_SPOTS_BARE = re.compile(r"(?:任何|所有)?(?:背景)?(?:亮斑|光斑)")


@dataclass(frozen=True)
class DefaultVeto:
    source: str
    text: str
    literal: str


def exact_default_vetoes(scene: Any, *, declared_prefixes: Sequence[str] | None = None) -> dict[str, DefaultVeto]:
    fields = scene.get("fields", {})
    prefixes = set(declared_prefixes) if declared_prefixes is not None else {p.rsplit(".",1)[0]+"." for p in fields if _SUBJECT_RE.fullmatch(p) or _ALIAS_RE.fullmatch(p)}
    result: dict[str, DefaultVeto] = {}
    for path, source in (("goal",scene.get("goal")),("negative",field_text(fields,"negative"))):
        negative = path == "negative"
        for _, clause, uncertain in scoped_clauses(source):
            if uncertain:
                continue
            text = clause.strip()
            if _SPOTS.fullmatch(text) or negative and _SPOTS_BARE.fullmatch(text):
                result["spots"] = DefaultVeto(path,text,text)
            if len(prefixes) != 1:
                continue
            if _MOUTH_EXCLUDED.fullmatch(text) or negative and _MOUTH_BARE.fullmatch(text):
                result["expression"] = DefaultVeto(path,text,text)
            if not negative and (match := _HAIR_TIED.fullmatch(text)):
                result["hair"] = DefaultVeto(path,text,match["literal"])
    return result


def exact_default_conflicts(scene: Any) -> list[dict[str,str]]:
    """Reject stale generated assumptions without mutating the supplied scene."""
    from .composition_policy import SOURCE, owned_default_value
    fields = scene.get("fields", {})
    vetoes = exact_default_vetoes(scene)
    result = []
    for path,row in fields.items():
        if row.get("status") not in ("specified","variable","inherited"):
            continue
        value,source = row.get("value"),row.get("source")
        axis = path.rsplit(".",1)[-1] if _SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path) else path
        conflict = ((axis == "expression" and "expression" in vetoes and source == SOURCE
                     and owned_default_value(path,value) and isinstance(value,str) and "微张" in value)
                    or (axis == "hair" and "hair" in vetoes and source == "default:person" and value == "披肩散发")
                    or (axis =="composition" and "spots" in vetoes and isinstance(source,str) and source.startswith("shot:")
                        and isinstance(value,str) and ("背景亮斑避开脸部边缘" in value or "背景亮斑避开人物轮廓" in value)))
        if conflict:
            result.append({"severity":"error","code":"DEFAULT_VISUAL_CONFLICT","path":path,
                           "message":"自动视觉建议与作者明确约束冲突；请先修订该字段。"})
    return result
