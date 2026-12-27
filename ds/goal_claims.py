"""Small exact goal-control bindings, not general natural-language inference.

Only tokens the planner already recognizes, in a recoverable unquoted source
slice, provide evidence for a path-qualified edit. Never edit a substring of
an arbitrary goal or synthesize a new intent from catalog similarity.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any

from .literal_text import _unquoted_characters

_ACTIVE = {"specified", "inherited", "variable"}


@dataclass(frozen=True)
class GoalClaim:
    path: str
    value: str | float
    start: int
    end: int
    phrase: str
    token: str


def _actor_axis(path: str) -> str:
    if path.startswith(("subjects.", "character.")):
        return path.rsplit(".", 1)[-1]
    return path


def _gaze_literal(value: Any) -> str | None:
    from .intent_planner import _GAZE_CLAUSE
    if not isinstance(value, str):
        return None
    from .author_facts import gaze_landing_target
    if (landing := gaze_landing_target(value)) is not None:
        return landing
    if re.fullmatch(_GAZE_CLAUSE, value):
        target = re.sub(r"^(?:看向|望向|看着|注视|对视|看)", "", value)
        return "camera:lens" if target in ("镜头", "相机") else target
    # Exact independent polarity literals also provide source evidence for
    # the four explicit directions, including on pre-dense-parser drafts.
    from .literal_polarity import literal_polarities

    facts = literal_polarities(value)
    if len(facts) == 1 and facts[0][0] == "gaze" and facts[0][2] and facts[0][3] == value:
        return facts[0][1]
    return None


def control_value(path: str, entry: Any) -> str | float | None:
    """Only normalize known exact control values; ignore arbitrary prose."""
    if not isinstance(entry, dict) or entry.get("status") not in _ACTIVE:
        return None
    value = entry.get("value")
    axis = _actor_axis(path)
    if axis in ("camera.lens_mm", "camera.equivalent_focal_mm"):
        if type(value) not in (int, float):
            return None
        try:
            number = float(value)
        except (OverflowError, ValueError):
            return None
        return number if math.isfinite(number) and number > 0 else None
    if axis == "aspect_ratio":
        return value if isinstance(value, str) and re.fullmatch(r"[1-9]\d{0,5}:[1-9]\d{0,5}", value) else None
    if axis == "framing":
        from .intent_planner import _SHOT_CLAUSE
        return value if isinstance(value, str) and re.fullmatch(_SHOT_CLAUSE, value) else None
    if axis == "camera.angle":
        from .intent_planner import _ANGLE_CLAUSE
        return re.sub(r"^机位(?!与|放低|抬高)", "", value) if isinstance(value, str) and re.fullmatch(_ANGLE_CLAUSE, value) else None
    if axis == "hair":
        from .intent_planner import _HAIR_PHRASE
        return value if isinstance(value, str) and re.fullmatch(_HAIR_PHRASE, value) else None
    if axis == "gaze":
        if isinstance(value, dict) and isinstance(value.get("target"), str):
            target = value["target"]
            return "camera:lens" if target in ("镜头", "相机", "camera:lens") else target
        return "camera:lens" if value == "camera:lens" else _gaze_literal(value)
    return None


def goal_pieces(scene: dict) -> list[tuple[int, str]]:
    from .intent_planner import MAX_CLAUSES, MAX_TEXT, _clauses
    goal = scene.get("goal")
    if not isinstance(goal, str) or len(goal) > MAX_TEXT:
        return []
    pieces = _clauses(goal)
    if len(pieces) > MAX_CLAUSES:
        return []
    eligible = {index for index, _ in _unquoted_characters(goal)}
    cursor = 0
    result = []
    for piece in pieces:
        start = goal.find(piece, cursor)
        if start == -1:
            # Fail closed: a token with no recoverable source span is not an
            # authorization to replace a different occurrence.
            return []
        cursor = start + len(piece)
        if all(index in eligible for index in range(start, cursor)):
            result.append((start, piece))
    return result


@dataclass(frozen=True)
class FigureHeightEvidence:
    """Recoverable full-figure scale clause, or its unresolved alternative."""
    height: float | None
    start: int
    end: int
    text: str
    excluded_height: float | None = None


_CN_DIGITS = "零一二三四五六七八九"
_PERCENT = r"[0-9]{1,3}(?:[.][0-9]+)?"
_CHENG = r"[一二三四五六七八九十]成(?:[零一二三四五六七八九半])?"
_HEIGHT_MAGNITUDE = rf"(?:{_PERCENT}\s*[%％]|{_CHENG})"
_HEIGHT_NUMBER = rf"(?:{_PERCENT}|{_CHENG})"
_FIGURE_HEIGHT = re.compile(
    r"(?P<negative1>不要|禁止|避免|不得|不许)?人物(?:全身|从头到脚)?"
    r"(?P<negative2>不要|禁止|避免|不得|不许|不)?(?:只|仅|约)?(?:占(?:画面高度|画面高|画高|高度|高)|画高)\s*(?:的\s*)?"
    rf"(?P<negative3>不要|禁止|避免|不得|不许)?(?P<low>{_HEIGHT_NUMBER})\s*(?P<percent>[%％])?"
    rf"(?:\s*(?P<range>[-–—至到~～])\s*(?P<high>{_HEIGHT_MAGNITUDE}))?")
_FIGURE_ALTERNATIVE = re.compile(rf"[\s，,、]*(?:或(?:者)?|还是)\s*(?:人物(?:全身|从头到脚)?(?:只|仅|约)?(?:占(?:画面高度|画面高|画高|高度|高)|画高)\s*(?:的\s*)?)?{_HEIGHT_MAGNITUDE}(?:\s*(?:吗)?[？?])?(?=$|[\s，,。；;？！?])")


def _parse_height(text):
    if "成" not in text:
        return float(text) / 100.
    left, right = text.split("成", 1)
    return round((10 if left == "十" else _CN_DIGITS.index(left)) / 10. + (
        .05 if right == "半" else _CN_DIGITS.index(right) / 100. if right else 0.), 10)


_FIGURE_QUESTION = re.compile(r"\s*(?:吗(?:[？?]|$)|[？?])")


def local_question(goal: str, start: int, piece: str) -> bool:
    """A question belongs to its own bounded clause, not the entire goal."""
    return bool(re.search(r"是否|要不要|能否|可否|或者|还是|吗$", piece)
                or re.match(r"\s*(?:[？?]|吗(?:[？?]|$)|[，,、]\s*(?:或(?:者)?|还是))",
                            goal[start + len(piece):]))


def figure_height_claims(scene: dict, *, pieces: list[tuple[int,str]] | None = None) -> list[FigureHeightEvidence]:
    """Read only exact unquoted scale clauses; inspect their local source tail.

    The planner splits on punctuation and can omit a question mark or put an
    alternative in the next piece. Do not turn that first piece into a chosen
    value. A question about an unrelated background/color is not a question of
    the preceding figure scale. Unknown extra prose is not parsed.
    """
    goal=scene.get("goal")
    if not isinstance(goal,str):return []
    eligible={index for index,_ in _unquoted_characters(goal)}
    masked="".join(ch if index in eligible else " " for index,ch in enumerate(goal))
    result=[]
    for start,piece in (goal_pieces(scene) if pieces is None else pieces):
        match=_FIGURE_HEIGHT.match(piece)
        if not match:continue
        if "成" not in match["low"] and not match["percent"] and not match["range"]:
            continue
        end=start+match.end()
        # Local suffix only. Never scan another unrelated question to negate
        # a proven numeric declaration.
        unresolved=_FIGURE_ALTERNATIVE.match(masked[end:]) or _FIGURE_QUESTION.match(masked[end:])
        if unresolved:
            end+=unresolved.end()
            result.append(FigureHeightEvidence(None,start,end,goal[start:end]))
        elif match.end()==len(piece):
            value = _parse_height(match["low"])
            negative = any(match[f"negative{i}"] for i in (1,2,3))
            if match["range"]:
                result.append(FigureHeightEvidence(None,start,end,goal[start:end]))
            elif negative:
                result.append(FigureHeightEvidence(None,start,end,goal[start:end],excluded_height=value))
            else:
                result.append(FigureHeightEvidence(value,start,end,goal[start:end]))
    return result


def goal_claims(scene: dict, *, pieces: list[tuple[int, str]] | None = None) -> list[GoalClaim]:
    """Extract exact global controls and uniquely bound gaze/hair from goal slices."""
    from .intent_planner import (
        _ANGLE_CLAUSE, _FRAME_PAIRS, _HAIR_PHRASE, _LENS_CLAUSE, _RATIO_CLAUSE, _SHOT_CLAUSE,
        _label, _owners, _ratio_value, _subject_path, _equivalent_lens_match,
    )
    from .scene_contract import _ALIAS_RE, _SUBJECT_RE
    from .shot_semantics import directional_frame
    fields = scene.get("fields")
    if not isinstance(fields, dict) or any(not isinstance(path, str) for path in fields):
        return []
    owners = _owners(scene)
    mixed = any(_ALIAS_RE.fullmatch(path) for path in fields) and any(_SUBJECT_RE.fullmatch(path) for path in fields)
    unique = len(owners) == 1 and not mixed
    claims: list[GoalClaim] = []
    for origin, piece in (goal_pieces(scene) if pieces is None else pieces):
        if local_question(scene["goal"], origin, piece):
            continue
        label = _label(piece)
        if label:
            axis, text = label
            prefix = re.match(r"[^:：]+[:：]\s*", piece)
            if prefix is None or not text:
                continue
            offset = prefix.end()
        else:
            axis, text, offset = None, piece, 0

        def add(path: str, value: str | float, start: int, end: int,
                phrase: str | None = None) -> None:
            token = text[start:end]
            claims.append(GoalClaim(path, value, origin + offset + start, origin + offset + end,
                                    token if phrase is None else phrase, token))

        if axis in (None, "framing", "aspect_ratio"):
            pair = next((match for pattern in _FRAME_PAIRS if (match := pattern.fullmatch(text))), None)
            if pair:
                oriented = directional_frame(pair["shot"])
                add("framing", oriented[2] if oriented else pair["shot"], *pair.span("shot"))
                add("aspect_ratio", _ratio_value(pair["ratio"]), *pair.span("ratio"))
                continue
            if axis in (None, "aspect_ratio") and re.fullmatch(_RATIO_CLAUSE, text):
                add("aspect_ratio", _ratio_value(text), 0, len(text))
                continue
            if axis in (None, "framing") and (oriented := directional_frame(text)):
                add("framing", oriented[2], 0, len(text))
                continue
            if axis in (None, "framing") and re.fullmatch(_SHOT_CLAUSE, text):
                add("framing", text, 0, len(text))
                continue

        if axis in (None, "camera.equivalent_focal_mm"):
            lens = _equivalent_lens_match(text, full=False)
            if lens is None and axis == "camera.equivalent_focal_mm":
                lens = re.match(_LENS_CLAUSE, text, re.I)
            if lens and (lens.end() == len(text) or re.fullmatch(
                r"(?:的|下的)?(?:环境肖像|肖像|人像|静物|风景|画面|取景|拍摄)", text[lens.end():]
            )):
                numeric=float(lens[1])
                if math.isfinite(numeric):
                    phrase=lens[0][:lens.start(2)] if lens[2] else lens[0]
                    add("camera.equivalent_focal_mm", numeric, *lens.span(1), phrase=phrase)
                if lens[2]: add("camera.angle", lens[2], *lens.span(2))
                continue
            if axis == "camera.equivalent_focal_mm" and re.fullmatch(r"\d+(?:\.\d+)?", text):
                numeric=float(text)
                if math.isfinite(numeric): add("camera.equivalent_focal_mm", numeric, 0, len(text))
                continue

        if axis in (None, "camera.lens_mm", "camera.angle"):
            if axis in (None, "camera.lens_mm"):
                if _equivalent_lens_match(text):
                    continue
                lens = re.match(_LENS_CLAUSE, text, re.I)
                # "50mm镜头的环境肖像" is a bounded lens specification,
                # not arbitrary text following a number.
                if lens and (lens.end() == len(text) or re.fullmatch(
                    r"(?:的|下的)?(?:环境肖像|肖像|人像|静物|风景|画面|取景|拍摄)", text[lens.end():]
                )):
                    numeric = float(lens[1])
                    if math.isfinite(numeric):
                        # The numeric review evidence must survive a disjoint
                        # edit to the angle in this same compound token.
                        phrase = lens[0][:lens.start(2)] if lens[2] else lens[0]
                        add("camera.lens_mm", numeric, *lens.span(1), phrase=phrase)
                    if lens[2]:
                        add("camera.angle", lens[2], *lens.span(2))
                    continue
                if axis == "camera.lens_mm" and re.fullmatch(r"\d+(?:\.\d+)?", text):
                    numeric = float(text)
                    if math.isfinite(numeric):
                        add("camera.lens_mm", numeric, 0, len(text))
                    continue
            if axis in (None, "camera.angle") and re.fullmatch(_ANGLE_CLAUSE, text):
                add("camera.angle", re.sub(r"^机位(?!与|放低|抬高)", "", text), 0, len(text))
                continue

        if unique and axis in (None, "gaze") and (target := _gaze_literal(text)) is not None:
            add(_subject_path(owners[0], "gaze"), target, 0, len(text))
            continue
        # Explicit hairstyle declaration/change only, never a hair word in
        # unbounded narrative, represented people, or a different actor.
        if unique and axis == "hair" and re.fullmatch(_HAIR_PHRASE, text):
            add(_subject_path(owners[0], "hair"), text, 0, len(text))
        elif unique and axis is None:
            hair = re.fullmatch(
                r"(?:(?:同一位|同一名|同一|这位|该位)?(?:女性|女生|女子|男性|男生|男子|人物|主体))?"
                r"(?:改成|换成|保持|仍为|仍然为|仍然是|是)?\s*(" + _HAIR_PHRASE + r")", text)
            if hair:
                add(_subject_path(owners[0], "hair"), hair[1], *hair.span(1))
    return claims


def equivalent(path: str, a: Any, b: Any) -> bool:
    """Aspect ratios represent proportions, not the author's unreduced spelling."""
    if path == "aspect_ratio" and isinstance(a, str) and isinstance(b, str):
        left = re.fullmatch(r"([1-9]\d{0,5}):([1-9]\d{0,5})", a)
        right = re.fullmatch(r"([1-9]\d{0,5}):([1-9]\d{0,5})", b)
        if left and right:
            return int(left[1]) * int(right[2]) == int(left[2]) * int(right[1])
    return a == b


def replacement(claim: GoalClaim, entry: Any) -> str | None:
    """Render a new value in the proven token, or require explicit author review."""
    from .intent_planner import _ANGLE_CLAUSE, _RATIO_CLAUSE, _SHOT_CLAUSE
    path, old = claim.path, claim.token
    new = control_value(path, entry)
    if new is None:
        return None
    if path in ("camera.lens_mm", "camera.equivalent_focal_mm"):
        # Preserve the original units/angle; only the numeric span changes.
        value = str(int(new)) if new.is_integer() else str(new)
        return value if re.fullmatch(r"\d+(?:\.\d+)?", value) else None
    if path == "aspect_ratio":
        ratio = re.fullmatch(_RATIO_CLAUSE, old)
        if ratio is None:
            return None
        directions = set(re.findall(r"横幅|竖幅", old))
        left, right = map(int, new.split(":"))
        if len(directions) > 1 or directions and left == right:
            return None
        if directions:
            old_left, old_right = map(int, claim.value.split(":"))
            if ("横幅" in directions and old_left <= old_right) or ("竖幅" in directions and old_left >= old_right):
                return None
        start, end = ratio.span(1)
        token = old[:start] + new + old[end:]
        return re.sub(r"横幅|竖幅", "横幅" if left > right else "竖幅", token) if directions else token
    if path == "framing":
        return new if isinstance(new, str) and re.fullmatch(_SHOT_CLAUSE, new) else None
    if path == "camera.angle":
        value = "机位" + new if old.startswith("机位") and not old.startswith(("机位与","机位放低","机位抬高")) else new
        return value if re.fullmatch(_ANGLE_CLAUSE, value) else None
    if _actor_axis(path) == "hair":
        return new
    if _actor_axis(path) == "gaze":
        prefix = re.match(r"(?:视线|目光)(?:落在|落向|停在)|看向|看着|望向|注视|对视|看", old)
        if prefix is None:
            return None
        target = {"camera:lens":"镜头","offscreen:left":"画外左侧","offscreen:right":"画外右侧",
                  "offscreen:up":"画外上方","offscreen:down":"画外下方"}.get(new,new)
        value = prefix[0] + target
        return value if _gaze_literal(value) == new else None
    return None
