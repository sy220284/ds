"""Small exact goal-control bindings, not general natural-language inference.

Only tokens the planner already recognizes, in a recoverable unquoted source
slice, provide evidence for a path-qualified edit. Never edit a substring of
an arbitrary goal or synthesize a new intent from catalog similarity.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
import math
import re
from typing import Any

from .literal_text import _unquoted_characters
from .typed_values import ARABIC_DECIMAL, NUMBER_TOKEN, bounded_integer, canonical_ratio, exact_number, narrow_numeric, ratio_literal_match, focal_number, ratio_directions, RATIO_DIRECTION

_ACTIVE = {"specified", "inherited", "variable"}


@dataclass(frozen=True)
class GoalClaim:
    path: str
    value: str | float
    start: int
    end: int
    phrase: str
    token: str
    exact_source_binding: bool = False


def _actor_axis(path: str) -> str:
    if path.startswith(("subjects.", "character.")):
        return path.rsplit(".", 1)[-1]
    return path


def _gaze_literal(value: Any) -> str | None:
    from .gaze_semantics import literal_gaze_target
    return literal_gaze_target(value)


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
        from .shot_semantics import CAMERA_ANGLE_CLAUSE
        if isinstance(value,dict):
            value=value.get("vertical")
        _ANGLE_CLAUSE=CAMERA_ANGLE_CLAUSE
        return re.sub(r"^机位(?!与|放低|抬高|略低于|略高于|比眼睛)", "", value) if isinstance(value, str) and re.fullmatch(_ANGLE_CLAUSE, value) else None
    if axis == "body_orientation":
        from .author_facts import scoped_clauses
        # This axis is owned by the actual subject; it is not face or gaze.
        # Recognize the exact stored front fact, even alongside other
        # independent body details, without trusting represented content.
        clauses = scoped_clauses(value)
        affirmative = {text.strip() for _,text,uncertain in clauses if not uncertain}
        if "正面" in affirmative and not any(re.fullmatch(r"背对镜头|背向镜头|侧面|背面|(?:躯干|身体)(?:朝向?|转向)(?:左|右)(?:边|侧)?", word) for word in affirmative):
            return "正面"
        return None
    if axis == "head_pose":
        from .author_facts import head_facing_literal
        return head_facing_literal(value)
    if axis == "hair":
        from .intent_planner import _HAIR_PHRASE
        return value if isinstance(value, str) and re.fullmatch(_HAIR_PHRASE, value) else None
    if axis == "gaze":
        from .gaze_semantics import canonical_gaze_target, literal_gaze_fact, pronoun_gaze_fact
        if isinstance(value, dict) and isinstance(value.get("target"), str):
            target = canonical_gaze_target(value["target"])
            description = value.get("description")
            bound = pronoun_gaze_fact(description)
            fact = bound[1:] if bound else literal_gaze_fact(description)
            # A proved, independently named source target cannot be
            # certified by a record with incompatible exact gaze prose.
            # Other object/actor/distance descriptions stay unmeasured.
            from .gaze_semantics import known_gaze_target, vocabulary_gaze_key
            from .semantic_vocabulary import bound_description_facts
            if known_gaze_target(target):
                target_key = vocabulary_gaze_key(target)
                facts = [(key,affirmed) for kind,key,affirmed,_ in bound_description_facts(description)
                         if kind=="gaze"]
                if fact:
                    facts.append((vocabulary_gaze_key(fact[0]),fact[1]))
                # A compatible direction qualifier need not establish the
                # exact authored endpoint. Keep source certification strict.
                if any((affirmed and target_key != key) or (not affirmed and target_key == key)
                       for key,affirmed in facts):
                    return None
            return target
        if (atom := pronoun_gaze_fact(value)) and atom[2]:
            return atom[1]
        return "camera:lens" if value == "camera:lens" else _gaze_literal(value)
    return None


def goal_pieces(scene: dict) -> list[tuple[int, str]]:
    """Use the planner's actual lexical source spans, not a second search."""
    from .intent_planner import MAX_CLAUSES, MAX_TEXT, _clause_sources
    goal = scene.get("goal")
    if not isinstance(goal, str) or len(goal) > MAX_TEXT:
        return []
    pieces = _clause_sources(goal)
    if len(pieces) > MAX_CLAUSES:
        return []
    eligible = {index for index, _ in _unquoted_characters(goal)}
    result = []
    # A proved single-frame selection replaces temporal source clauses only
    # in this current-fact view. All original source offsets remain exact.
    temporal={}
    fields=scene.get("fields")
    from .temporal_capture import has_temporal_syntax
    if isinstance(fields,dict) and has_temporal_syntax(goal):
        from .intent_planner import _owners
        from .temporal_capture import matching_frames
        temporal={start:group for group in matching_frames(goal,pieces,_owners(scene),fields)
                  for start,_ in group.parts}
    for piece in pieces:
        if group:=temporal.get(piece.offsets[0]):
            if piece.offsets[0]==group.parts[0][0] and group.current:
                result.append((group.current.span[0],group.current.raw))
            continue
        witness = piece.witness((0,len(piece.text)))
        if witness is None or goal[witness.start:witness.end] != witness.text:
            return []
        if all(index in eligible for index in range(witness.start, witness.end)):
            result.append((witness.start, witness.text))
    return result


@dataclass(frozen=True)
class HeightConstraint:
    """A typed full-figure fraction bound, not an automatically chosen scale.

    The height/excluded_height adapters stay empty for ranges, bounds,
    approximations and alternatives. Executable ranges have a separate
    joint-geometry design witness, never an authored point. An affirmative
    approximation may use its nominal value as a design choice, without
    designating an author tolerance. Unresolved alternatives fail closed.
    """
    operator: str
    lower: Fraction | None
    upper: Fraction | None


@dataclass(frozen=True)
class FigureHeightEvidence:
    """Recoverable full-figure scale clause, or its unresolved constraint."""
    height: float | None
    start: int
    end: int
    text: str
    excluded_height: float | None = None
    constraint: HeightConstraint | None = None


_CHENG = rf"(?:{ARABIC_DECIMAL}|[一二两三四五六七八九十半])成(?:[零一二三四五六七八九半0-9０-９])?"
_FRACTION = rf"(?:{NUMBER_TOKEN}分之{NUMBER_TOKEN}|一半)"
_PERCENT = rf"(?:百分之{NUMBER_TOKEN}|{NUMBER_TOKEN}\s*[%％])"
_HEIGHT_MAGNITUDE = rf"(?:{_PERCENT}|{_CHENG}|{_FRACTION})"
_HEIGHT_NUMBER = rf"(?:{_HEIGHT_MAGNITUDE}|{NUMBER_TOKEN})"
_HEIGHT_BOUND = r"至少|不低于|不小于|大于等于|至多|最多|不超过|不高于|小于等于|超过|低于|小于|大于"
_HEIGHT_OWNER = r"人物(?:全身|从头到脚|身形)?|身形|身高所"
_HEIGHT_PREFIX = (
    rf"(?P<negative1>不要|禁止|避免|不得|不许)?(?P<figure_owner>{_HEIGHT_OWNER})?"
    r"(?P<negative2>不要|禁止|避免|不得|不许|不(?!低于|小于|超过|高于))?(?:只|仅)?(?P<approx1>约|大约|大概)?"
    rf"(?P<pre_operator>{_HEIGHT_BOUND})?"
    r"(?:占(?:画面高度|画面高|画高|高度|高)|画高)\s*(?:的\s*)?"
)
_FIGURE_HEIGHT_PREFIX = re.compile(_HEIGHT_PREFIX)
_FIGURE_HEIGHT = re.compile(
    _HEIGHT_PREFIX +
    r"(?P<negative3>不要|禁止|避免|不得|不许)?"
    rf"(?P<operator>{_HEIGHT_BOUND}|约|大约|大概)?"
    rf"(?P<low>{_HEIGHT_NUMBER})(?:\s*(?P<range>[-–—至到~～])\s*(?P<high>{_HEIGHT_NUMBER}))?"
    r"(?P<approx2>左右|上下|附近)?")
_FIGURE_ALTERNATIVE = re.compile(rf"[\s，,、]*(?:或(?:者)?|还是)\s*(?:人物(?:全身|从头到脚)?(?:只|仅|约)?(?:占(?:画面高度|画面高|画高|高度|高)|画高)\s*(?:的\s*)?)?{_HEIGHT_MAGNITUDE}(?:\s*(?:吗)?[？?])?(?=$|[\s，,。；;？！?])")


def _height_unit(text: str) -> str | None:
    if text.startswith("百分之") or text.endswith(("%", "％")):
        return "percent"
    if "成" in text:
        return "cheng"
    if "分之" in text or text == "一半":
        return "fraction"
    return None


def _parse_height(text: str, *, inherited_unit: str | None = None) -> Fraction | None:
    text = re.sub(r"\s", "", narrow_numeric(text))
    unit = _height_unit(text)
    if unit == "percent":
        number = text[3:] if text.startswith("百分之") else text[:-1]
        value = exact_number(number)
        return value / 100 if value is not None else None
    if unit == "cheng":
        left, right = text.split("成", 1)
        value = Fraction(1,2) if left=="半" else exact_number(left)
        if value is None or value > 10 or (right and value.denominator != 1):
            return None
        tail = 5 if right=="半" else bounded_integer(right) if right else 0
        return value/10 + Fraction(tail)/100 if tail is not None else None
    if unit == "fraction":
        if text == "一半":
            return Fraction(1,2)
        denominator, numerator = map(exact_number, text.split("分之", 1))
        return numerator / denominator if denominator and numerator is not None else None
    # Only a same-quantity interval can carry an omitted unit across its
    # endpoints. Never promote an unqualified scalar to a percentage.
    if inherited_unit in ("percent", "cheng"):
        value = exact_number(text)
        return value / (100 if inherited_unit=="percent" else 10) if value is not None else None
    return None


def _height_constraint(match: re.Match[str]) -> HeightConstraint | None:
    low_text, high_text = match["low"], match["high"]
    low = _parse_height(low_text, inherited_unit=_height_unit(high_text) if high_text else None)
    if low is None:
        return None
    negative = any(match[f"negative{i}"] for i in (1,2,3))
    # A quantifier attaches to the same occupancy relation on either side
    # of the predicate. Two qualifiers are not silently collapsed to one.
    pre, post = match["pre_operator"], match["operator"]
    if pre and post:
        return HeightConstraint("unresolved_bound", low, None)
    operator = pre or post
    approximate = bool(match["approx1"] or match["approx2"] or operator in ("约","大约","大概"))
    if high_text:
        high = _parse_height(high_text, inherited_unit=_height_unit(low_text))
        if high is None:
            return None
        # Reverse/conflicting/compound constraints remain pending. The
        # solver must not reorder a literal interval or guess its midpoint.
        kind = "exclude_interval" if negative else "interval"
        if operator or approximate or high < low:
            kind = "unresolved_interval"
        return HeightConstraint(kind, low, high)
    if operator in ("至少","不低于","不小于","大于等于","超过","大于"):
        kind = "gt" if operator in ("超过","大于") else "gte"
        return HeightConstraint("unresolved_bound" if negative or approximate else kind, low, None)
    if operator in ("至多","最多","不超过","不高于","小于等于","低于","小于"):
        kind = "lt" if operator in ("低于","小于") else "lte"
        return HeightConstraint("unresolved_bound" if negative or approximate else kind, None, low)
    if approximate:
        return HeightConstraint("unresolved_approx" if negative else "approx", low, low)
    return HeightConstraint("exclude" if negative else "exact", low, low)


# Pixel height is a frame-relative quantity only when the author also
# supplies one unambiguous output canvas. A default size or an object's
# dimensions are not a scale denominator.
_FIGURE_PIXEL_HEIGHT = re.compile(
    rf"(?:人物(?:全身|身形)?|身形)(?P<approx>约|大约|大概)?(?:高|高度(?:为|是)?)\s*"
    rf"(?P<pixels>{ARABIC_DECIMAL})\s*(?:像素|px)(?P<around>左右|上下|附近)?", re.I)


def _explicit_canvas_height(goal, pieces):
    from .delivery_contract import delivery_pixel_claim, delivery_pixel_dimensions
    from .author_facts import clause_modality
    sizes = set()
    for start, piece in pieces:
        match = delivery_pixel_claim(piece)
        if not match or not match["label"] or match["label"] == "尺寸":
            continue
        if clause_modality(piece) or local_question(goal,start,piece):
            return None
        size = delivery_pixel_dimensions(match)
        if size is None:
            return None
        sizes.add((size["width_px"],size["height_px"]))
    return next(iter(sizes))[1] if len(sizes)==1 else None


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
    # An elided figure is licensed only by the immediately preceding
    # unquoted actor clause; an environment's dimensions never become body size.
    complete=goal_pieces(scene) if pieces is None else None
    for start,piece in (complete if complete is not None else pieces or []):
        match=_FIGURE_HEIGHT.match(piece)
        if not match:
            pixel = _FIGURE_PIXEL_HEIGHT.fullmatch(piece)
            if pixel is None:
                continue
            end = start + len(piece)
            if (goal[start:end] != piece or not all(i in eligible for i in range(start,end))
                    or local_question(goal,start,piece)):
                continue
            if complete is None:
                complete=goal_pieces(scene)
            canvas_height=_explicit_canvas_height(goal,complete)
            value=exact_number(pixel["pixels"])
            if canvas_height is None or value is None or value <= 0:
                continue
            fraction=value/canvas_height
            approx=bool(pixel["approx"] or pixel["around"])
            result.append(FigureHeightEvidence(
                None if approx else float(fraction),start,end,piece,
                constraint=HeightConstraint("approx" if approx else "exact",fraction,fraction)))
            continue
        if not match["figure_owner"]:
            from .intent_planner import _has_person_cue
            if complete is None:
                complete=goal_pieces(scene)
            preceding=next(((i,t) for i,t in reversed(complete) if i+len(t)<=start),None)
            if not preceding or not re.fullmatch(r"\s*[，,]\s*", goal[preceding[0]+len(preceding[1]):start]) or not _has_person_cue(preceding[1]):
                continue
        constraint = _height_constraint(match)
        if constraint is None:
            continue
        end=start+match.end()
        if start < 0 or goal[start:end] != piece[:match.end()] or not all(i in eligible for i in range(start,end)):
            # Even supplied candidate slices must prove unquoted source
            # ownership; a repeated or represented number is not a claim.
            continue
        # Local suffix only. Never scan another unrelated question to negate
        # a proven numeric declaration.
        unresolved=_FIGURE_ALTERNATIVE.match(masked[end:]) or _FIGURE_QUESTION.match(masked[end:])
        if unresolved:
            end+=unresolved.end()
            result.append(FigureHeightEvidence(None,start,end,goal[start:end],
                                               constraint=HeightConstraint("choice",None,None)))
        elif match.end()==len(piece):
            value = float(constraint.lower) if constraint.lower is not None else None
            result.append(FigureHeightEvidence(
                value if constraint.operator=="exact" else None,start,end,goal[start:end],
                excluded_height=value if constraint.operator=="exclude" else None,
                constraint=constraint))
    return result


def goal_claims(scene: dict, *, pieces: list[tuple[int, str]] | None = None) -> list[GoalClaim]:
    """Extract exact global controls and uniquely bound gaze/hair from goal slices."""
    from .intent_planner import (
        _ANGLE_CLAUSE, _FRAME_PAIRS, _HAIR_PHRASE, _LENS_CLAUSE, _SHOT_CLAUSE,
        _label, _owners, _ratio_value, _subject_path, _equivalent_lens_match,
    )
    from .scene_contract import _ALIAS_RE, _SUBJECT_RE
    from .shot_semantics import directional_frame, front_framing
    fields = scene.get("fields")
    if not isinstance(fields, dict) or any(not isinstance(path, str) for path in fields):
        return []
    owners = _owners(scene)
    mixed = any(_ALIAS_RE.fullmatch(path) for path in fields) and any(_SUBJECT_RE.fullmatch(path) for path in fields)
    unique = len(owners) == 1 and not mixed
    claims: list[GoalClaim] = []
    if pieces is None:
        pieces = goal_pieces(scene)
    else:
        goal = scene.get("goal")
        if not isinstance(goal, str):
            return []
        eligible = {index for index, _ in _unquoted_characters(goal)}
        pieces = [(origin, piece) for origin, piece in pieces
                  if origin >= 0 and goal[origin:origin+len(piece)] == piece
                  and all(index in eligible for index in range(origin,origin+len(piece)))]
    source_parts = None
    for origin, piece in pieces:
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
                phrase: str | None = None, exact_source_binding: bool = False) -> None:
            token = text[start:end]
            claims.append(GoalClaim(path, value, origin + offset + start, origin + offset + end,
                                    token if phrase is None else phrase, token, exact_source_binding))

        if unique and axis in (None, "framing") and (front := front_framing(text)):
            # Independent goal witnesses: replacing the shot must not erase
            # the adjacent body-orientation requirement.
            add("framing", front[2], *front.span(2))
            add(_subject_path(owners[0], "body_orientation"), front[1], *front.span(1))
            continue

        if axis in (None, "framing", "aspect_ratio"):
            pair = next((match for pattern in _FRAME_PAIRS if (match := pattern.fullmatch(text))), None)
            if pair:
                oriented = directional_frame(pair["shot"])
                add("framing", oriented[2] if oriented else pair["shot"], *pair.span("shot"))
                add("aspect_ratio", _ratio_value(pair["ratio"]), *pair.span("ratio"))
                continue
            if axis in (None, "aspect_ratio") and (ratio := canonical_ratio(text, explicit=axis=="aspect_ratio")) is not None:
                add("aspect_ratio", ratio, 0, len(text))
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
                numeric=focal_number(lens[1])
                if numeric is not None and math.isfinite(numeric):
                    phrase=lens[0][:lens.start(2)] if lens[2] else lens[0]
                    add("camera.equivalent_focal_mm", numeric, *lens.span(1), phrase=phrase)
                if lens[2]: add("camera.angle", lens[2], *lens.span(2))
                continue
            if axis == "camera.equivalent_focal_mm" and re.fullmatch(NUMBER_TOKEN, text):
                numeric=focal_number(text)
                if numeric is not None and math.isfinite(numeric): add("camera.equivalent_focal_mm", numeric, 0, len(text))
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
                    numeric = focal_number(lens[1])
                    if numeric is not None and math.isfinite(numeric):
                        # The numeric review evidence must survive a disjoint
                        # edit to the angle in this same compound token.
                        phrase = lens[0][:lens.start(2)] if lens[2] else lens[0]
                        add("camera.lens_mm", numeric, *lens.span(1), phrase=phrase)
                    if lens[2]:
                        add("camera.angle", lens[2], *lens.span(2))
                    continue
                if axis == "camera.lens_mm" and re.fullmatch(NUMBER_TOKEN, text):
                    numeric = focal_number(text)
                    if numeric is not None and math.isfinite(numeric):
                        add("camera.lens_mm", numeric, 0, len(text))
                    continue
            if axis in (None, "camera.angle"):
                from .shot_semantics import labeled_camera_value
                key = re.split(r"[:：]",piece,maxsplit=1)[0].strip() if label else ""
                normalized = labeled_camera_value(key,text)
                if normalized and re.fullmatch(_ANGLE_CLAUSE, normalized):
                    add("camera.angle", re.sub(r"^机位(?!与|放低|抬高|略低于|略高于|比眼睛)", "", normalized), 0, len(text))
                    continue

        # An independently witnessed head facing direction is not an eye
        # destination. Replay the same lexical owner scope used by admission.
        if unique and axis in (None, "head_pose"):
            from .author_facts import head_facing_literal
            if direction := head_facing_literal(text):
                from .intent_planner import _clause_sources, _unique_actor_scope
                if source_parts is None:
                    source_parts = _clause_sources(scene["goal"])
                current = next((p for p in source_parts if p.offsets[0] == origin and p.text == piece), None)
                if current and _unique_actor_scope(source_parts, current, owners):
                    add(_subject_path(owners[0], "head_pose"), direction, 0, len(text), exact_source_binding=True)
                    continue
        if unique and axis in (None, "gaze") and (target := _gaze_literal(text)) is not None:
            # A definite concrete endpoint is not interchangeable with a
            # generic direction or a different object. Bind it only when the
            # same source partition establishes the actual singleton owner.
            from .gaze_semantics import concrete_gaze_target
            exact_binding = False
            if concrete_gaze_target(target):
                from .intent_planner import _clause_sources, _unique_actor_scope
                if source_parts is None:
                    source_parts = _clause_sources(scene["goal"])
                current = next((p for p in source_parts if p.offsets[0] == origin and p.text == piece), None)
                exact_binding = bool(current and _unique_actor_scope(source_parts,current,owners))
            add(_subject_path(owners[0], "gaze"), target, 0, len(text), exact_source_binding=exact_binding)
            continue
        if unique and axis is None:
            from .gaze_semantics import pronoun_gaze_fact
            if pronoun_gaze_fact(text):
                from .intent_planner import _clause_sources, source_pronoun_gaze
                if source_parts is None:
                    source_parts = _clause_sources(scene["goal"])
                current = next((p for p in source_parts if p.offsets[0] == origin and p.text == text), None)
                bound = source_pronoun_gaze(scene["goal"], source_parts, current, owners) if current else None
                if bound and bound[2]:
                    start, target, _ = bound
                    add(_subject_path(owners[0], "gaze"), target, start, len(text),
                        phrase=text, exact_source_binding=True)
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
    # Front-facing head and explicit eye direction are separate authored
    # controls in the same frame. The presence of a lens-facing head is
    # not evidence of lens gaze; require the actually bound eye direction
    # instead of certifying a later direct-lens gaze as merely compatible.
    if unique and any(c.path == _subject_path(owners[0], "head_pose")
                      and c.value == "front_to_camera" for c in claims):
        from .intent_planner import _clause_sources, _unique_actor_scope
        if source_parts is None:
            source_parts = _clause_sources(scene["goal"])
        for index, claim in enumerate(claims):
            if claim.path != _subject_path(owners[0], "gaze") or claim.exact_source_binding:
                continue
            current = next((p for p in source_parts if p.offsets[0] == claim.start
                            and p.text == claim.token), None)
            if current and _unique_actor_scope(source_parts,current,owners):
                claims[index] = replace(claim, exact_source_binding=True)
    return claims


def equivalent(path: str, a: Any, b: Any) -> bool:
    """Compare exact registered controls without erasing distinct shot axes."""
    if path == "aspect_ratio" and isinstance(a, str) and isinstance(b, str):
        left = re.fullmatch(r"([1-9]\d{0,5}):([1-9]\d{0,5})", a)
        right = re.fullmatch(r"([1-9]\d{0,5}):([1-9]\d{0,5})", b)
        if left and right:
            return int(left[1]) * int(right[2]) == int(left[2]) * int(right[1])
    if path == "framing" and isinstance(a, str) and isinstance(b, str):
        from .shot_semantics import SHOT_CLAUSE, exact_frame_axes, is_environment_full
        # A full-body photograph and a full-body shot are the same explicit
        # scope. Keep distance, actor-count qualifiers and environment intent
        # independent; never match an arbitrary description or garment word.
        if re.fullmatch(SHOT_CLAUSE, a) and re.fullmatch(SHOT_CLAUSE, b):
            left, right = exact_frame_axes(a), exact_frame_axes(b)
            count = lambda v: next((p for p in ("单人", "双人") if v.startswith(p)), None)
            if (left is not None and left == right and count(a) == count(b)
                    and is_environment_full(a) == is_environment_full(b)):
                return True
    return a == b


def replacement(claim: GoalClaim, entry: Any) -> str | None:
    """Render a new value in the proven token, or require explicit author review."""
    from .intent_planner import _ANGLE_CLAUSE, _SHOT_CLAUSE
    path, old = claim.path, claim.token
    new = control_value(path, entry)
    if new is None:
        return None
    if path in ("camera.lens_mm", "camera.equivalent_focal_mm"):
        # Preserve the original units/angle; only the numeric span changes.
        value = str(int(new)) if new.is_integer() else str(new)
        return value if re.fullmatch(r"\d+(?:\.\d+)?", value) else None
    if path == "aspect_ratio":
        ratio = ratio_literal_match(old, explicit=True)
        if ratio is None:
            return "画幅" + new if canonical_ratio(old) is not None else None
        directions = ratio_directions(old)
        left, right = map(int, new.split(":"))
        if len(directions) > 1 or directions and left == right:
            return None
        if directions:
            old_left, old_right = map(int, claim.value.split(":"))
            if ("横幅" in directions and old_left <= old_right) or ("竖幅" in directions and old_left >= old_right):
                return None
        start, end = ratio.span("ratio")
        token = old[:start] + new + old[end:]
        return re.sub(RATIO_DIRECTION, "横幅" if left > right else "竖幅", token) if directions else token
    if path == "framing":
        return new if isinstance(new, str) and re.fullmatch(_SHOT_CLAUSE, new) else None
    if path == "camera.angle":
        value = "机位" + new if old.startswith("机位") and not old.startswith(("机位与","机位放低","机位抬高","机位略低于","机位略高于","机位比眼睛")) else new
        return value if re.fullmatch(_ANGLE_CLAUSE, value) else None
    if _actor_axis(path) == "hair":
        return new
    if _actor_axis(path) == "gaze":
        from .gaze_semantics import object_gaze_target
        # An object-directed lexical relation does not authorize creating or
        # changing the referenced physical prop in a field-only edit.
        if object_gaze_target(new) or object_gaze_target(claim.value):
            return None
        prefix = re.match(r"(?:视线|目光)(?:落在|落向|停在)|看向|看着|望向|注视|对视|看", old)
        if prefix is None:
            return None
        target = {"camera:lens":"镜头","offscreen:left":"画外左侧","offscreen:right":"画外右侧",
                  "offscreen:up":"画外上方","offscreen:down":"画外下方"}.get(new,new)
        value = prefix[0] + target
        return value if _gaze_literal(value) == new else None
    return None
