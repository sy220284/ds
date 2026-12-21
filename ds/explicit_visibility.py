"""Very small vocabulary for declared phone visibility and lip closure.

Only exact structured identifiers and a few complete phrases are recognized.
No reading of images, analysis of visual intent, or extraction of arbitrary
nouns, relative clauses or instructions about camera operation is performed.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable
from typing import Any

_BODY = "手机实体"
_REFLECTION = "手机倒影"
_PHONE_ALIASES = {
    "手机": _BODY, "手机实体": _BODY, "拍摄手机": _BODY, "拍摄手机实体": _BODY,
    "capture-phone": _BODY, "phone": _BODY, "phone-body": _BODY,
    "手机的倒影": _REFLECTION, "手机倒影": _REFLECTION, "手机的镜中倒影": _REFLECTION,
    "手机镜中倒影": _REFLECTION, "拍摄手机倒影": _REFLECTION, "镜中手机": _REFLECTION,
    "reflected-capture-phone": _REFLECTION, "phone-reflection": _REFLECTION,
}
_WHOLE_PHONE = {"手机", "拍摄手机"}
_NOUN = "|".join(sorted((name for name in _PHONE_ALIASES if not name.isascii()), key=lambda name: (-len(name), name)))
_NEGATIVE = re.compile(rf"(?:画面(?:内|中|里)?)?(?:不出现|不得出现|禁止出现|不展示)(?P<entity>{_NOUN})")
_NOT_IN_FRAME = re.compile(rf"(?P<entity>{_NOUN})(?:不入画|不得入画|不出现在画面内)")
_PAIRED = re.compile(r"(?:拍摄手机|手机)(?:和|与|及)(?:它的|其)?(?:镜中)?倒影(?:均|都)(?:不入画|不得入画|不出现在画面内)")
_POSITIVE = re.compile(rf"(?:部分|完整)?(?P<entity>{_NOUN})(?:部分|完整|必须|务必)?(?:入画|进入画面|出现在画面(?:内|中))")
_MOUTH_PATH = re.compile(r"(?P<owner>subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.(?P<axis>expression|smile)")
_CLOSED = {"闭唇浅笑", "闭唇微笑", "闭唇微笑不露齿", "双唇闭合", "抿唇微笑", "不露齿微笑"}
_EXPOSED = {"大笑露齿", "露齿大笑", "露齿微笑", "露齿笑", "张口露齿", "张嘴露齿"}
_ACTIVE = ("specified", "inherited", "variable")


def _plain(value: Any) -> str:
    if type(value) is not str:
        return ""
    return unicodedata.normalize("NFKC", value).strip().rstrip("。.!").strip().casefold()


def _active(fields: dict, path: str) -> Any:
    entry = fields.get(path)
    return entry.get("value") if type(entry) is dict and entry.get("status") in _ACTIVE else None


def _ban(clause: str) -> set[str]:
    value = _plain(clause)
    if _PAIRED.fullmatch(value):
        return {_BODY, _REFLECTION}
    found = _NEGATIVE.fullmatch(value) or _NOT_IN_FRAME.fullmatch(value)
    if found is None:
        return set()
    name = found["entity"]
    return {_BODY, _REFLECTION} if name in _WHOLE_PHONE else {_PHONE_ALIASES[name]}


def _mouth_fact(value: Any) -> str | None:
    # Unlike document clauses, a statement about one smile must be one
    # unqualified expression. Do not split a sequence or parse negations.
    clean = _plain(value.get("description") if type(value) is dict else value)
    if clean in _CLOSED:
        return "closed"
    if clean in _EXPOSED:
        return "exposed"
    return None


def validate_explicit_visibility(
    fields: dict,
    clauses: Callable[[str], Iterable[str]],
) -> list[dict[str, Any]]:
    """Read explicit existing scene metadata; no new policy keys are needed."""
    bans = set().union(*(_ban(clause) for clause in clauses("negative")))
    visible: dict[str, set[str]] = {}
    framing = _active(fields, "framing")
    if type(framing) is dict and type(framing.get("visible")) is list:
        for entity in framing["visible"]:
            if kind := _PHONE_ALIASES.get(_plain(entity)):
                visible.setdefault(kind, set()).add("framing.visible")
    if bans:
        layout = _active(fields, "layout")
        if type(layout) is dict:
            anchors = layout.get("anchors")
            if type(anchors) is list:
                for index, anchor in enumerate(anchors):
                    if type(anchor) is dict and anchor.get("keep", True) is True:
                        if kind := _PHONE_ALIASES.get(_plain(anchor.get("id"))):
                            visible.setdefault(kind, set()).add(f"layout.anchors[{index}].id")
            attention = layout.get("attention")
            if type(attention) is list:
                for index, identity in enumerate(attention):
                    if kind := _PHONE_ALIASES.get(_plain(identity)):
                        visible.setdefault(kind, set()).add(f"layout.attention[{index}]")
        for clause in clauses("framing"):
            if found := _POSITIVE.fullmatch(_plain(clause)):
                visible.setdefault(_PHONE_ALIASES[found["entity"]], set()).add("framing")
    overlap = bans.intersection(visible)
    issues = []
    if overlap:
        issues.append({
            "severity": "error", "code": "COHERENCE_PHONE_VISIBILITY_CONFLICT", "path": "negative",
            "message": f"「{'、'.join(sorted(overlap))}」被同时指定入画与不入画；请统一景别与限制。",
            "related_paths": sorted(set().union(*(visible[kind] for kind in overlap))),
        })

    for path in sorted(key for key in fields if type(key) is str):
        match = _MOUTH_PATH.fullmatch(path)
        if not match or match["axis"] != "smile":
            continue
        expression = f"{match['owner']}.expression"
        smile_fact = _mouth_fact(_active(fields, path))
        expression_fact = _mouth_fact(_active(fields, expression))
        if smile_fact is not None and expression_fact is not None and smile_fact != expression_fact:
            issues.append({
                "severity": "error", "code": "COHERENCE_MOUTH_EXPRESSION_CONFLICT", "path": path,
                "message": "同一人物同一画面的口部被同时指定为闭唇与露齿；请统一神态和笑容。",
                "related_paths": [expression],
            })
    return issues
