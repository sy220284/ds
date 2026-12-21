"""Small, authored readability contracts. No pixels or free-text intent inference."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any

_ACTIVE = ("specified", "inherited", "variable")
_WIDE = {"全景", "远景", "大远景", "极远景", "环境远景", "wide", "long", "wide_shot", "long_shot", "full_shot", "extreme_long_shot"}
_IRIS = re.compile(r"(?:subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.iris_color")
_LOCAL_ACTION = re.compile(r"(?P<owner>subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.(?:action|interaction)")
_HAND = re.compile(r"(?P<owner>subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.(?P<part>hands|left_hand|right_hand)")
_HANDS = {"hands": {"left", "right"}, "双手": {"left", "right"}, "手部": {"left", "right"},
          "left-hand": {"left"}, "left_hand": {"left"}, "左手": {"left"},
          "right-hand": {"right"}, "right_hand": {"right"}, "右手": {"right"}}
_CROPPED = {f"{noun}{tail}": sides for noun, sides in (("双手", {"left", "right"}), ("左手", {"left"}), ("右手", {"right"}))
            for tail in ("不入画", "不得入画", "被裁掉")}
_CROPPED.update({f"裁掉{noun}": sides for noun, sides in (("双手", {"left", "right"}), ("左手", {"left"}), ("右手", {"right"}))})


def composition_guard_schema() -> dict:
    return {
        "wide_shots": sorted(_WIDE),
        "primary_iris": "focus.value.primary 精确指向有值的 subjects.<id>.iris_color 或 character.iris_color；也支持 layout.attention 首项为绑定主体的 iris/<id>-iris 锚点。",
        "hands": "framing.visible，或 action/interaction.value.must_show 中的 hands/left-hand/right-hand、subjects.<id>.hands/left_hand/right_hand；本地主体动作中的未限定 hands 只指该主体。",
        "excluded": "framing.excluded 同类标识，或 framing/negative 中完整的裁掉双手/左手/右手、双手/左手/右手不入画等短句。",
        "boundary": "远景虹膜仅提醒，不判成图失败；动作未声明 must_show 时不推断必须露手。自由叙述、标签、引文和不认识的 ID 不作视觉事实。",
    }


def _value(fields: dict, path: str) -> Any:
    entry = fields.get(path)
    return entry.get("value") if type(entry) is dict and entry.get("status") in _ACTIVE else None


def _token(value: Any) -> str:
    return value.strip() if type(value) is str else ""


def _list(value: Any) -> list:
    return value if type(value) is list else []


def _primary_iris(fields: dict) -> list[tuple[str, str]]:
    matches = []
    focus = _value(fields, "focus")
    if type(focus) is dict:
        primary = _token(focus.get("primary"))
        if _IRIS.fullmatch(primary) and _value(fields, primary) is not None:
            matches.append((primary, "focus.primary"))
    layout = _value(fields, "layout")
    if type(layout) is dict:
        attention = _list(layout.get("attention"))
        if attention:
            for anchor in _list(layout.get("anchors")):
                if type(anchor) is not dict:
                    continue
                owner = _token(anchor.get("subject"))
                identity = anchor.get("id")
                path = f"subjects.{owner}.iris_color"
                if (owner and identity == attention[0] and identity in ("iris", f"{owner}-iris")
                        and _IRIS.fullmatch(path) and _value(fields, path) is not None):
                    matches.append((path, "layout.attention[0]"))
    return matches


def _hands(value: Any, owner: str = "*") -> set[tuple[str, str]]:
    token = _token(value)
    match = _HAND.fullmatch(token)
    if match:
        owner = match["owner"]
        token = match["part"]
    return {(owner, side) for side in _HANDS.get(token, set())}


def validate_composition_guards(fields: dict, clauses: Callable[[str], Iterable[str]]) -> list[dict]:
    issues = []
    framing = _value(fields, "framing")
    shot = _token(framing.get("shot") if type(framing) is dict else framing)
    primary = _primary_iris(fields)
    if shot in _WIDE and primary:
        issues.append({
            "severity": "warning", "code": "COHERENCE_IRIS_SCALE_WARNING", "path": "framing",
            "message": "已声明长景别且虹膜为首要视觉目标；请核对主体占比或改用近景。这里只提示规格间的可读性风险，未检查成图。",
            "related_paths": sorted({path for pair in primary for path in pair}),
        })

    required: list[tuple[set, str]] = []
    excluded: list[tuple[set, str]] = []
    if type(framing) is dict:
        for key, collection in (("visible", required), ("excluded", excluded)):
            for token in _list(framing.get(key)):
                if hands := _hands(token):
                    collection.append((hands, f"framing.{key}"))
    for path in sorted(key for key in fields if type(key) is str):
        local = _LOCAL_ACTION.fullmatch(path)
        if path != "interaction" and local is None:
            continue
        value = _value(fields, path)
        if type(value) is dict:
            owner = local["owner"] if local else "*"
            for token in _list(value.get("must_show")):
                if hands := _hands(token, owner):
                    required.append((hands, f"{path}.must_show"))
    for path in ("framing", "negative"):
        for clause in clauses(path):
            clean = clause.strip().rstrip("。.!！").strip()
            if sides := _CROPPED.get(clean):
                excluded.append(({("*", side) for side in sides}, path))
    conflicts = set()
    for needed, source in required:
        for banned, location in excluded:
            if any(s1 == s2 and (o1 == o2 or "*" in (o1, o2)) for o1, s1 in needed for o2, s2 in banned):
                conflicts.add((location, source))
    for location in sorted({p[0] for p in conflicts}):
        issues.append({
            "severity": "error", "code": "COHERENCE_HAND_VISIBILITY_CONFLICT", "path": location,
            "message": "同一只手被明确要求展示，却又被指定出画或裁掉；请统一动作展示与裁切要求。",
            "related_paths": sorted({source for loc, source in conflicts if loc == location}),
        })
    return issues
