"""Literal-aware text boundaries; preserve authored wording and source offsets."""

from __future__ import annotations

from collections.abc import Iterator


def _join_clauses(parts: list[str], separator: str = "；") -> str:
    """Combine clauses without rewriting an input sentence or duplicating punctuation."""
    rendered: list[str] = []
    for part in parts:
        if rendered and not rendered[-1].rstrip().endswith(("。", "；", "！", "？", ";", "!", "?")):
            rendered.append(separator)
        rendered.append(part)
    return "".join(rendered)


_PROSE_LITERALS = {
    "“": "”", "‘": "’", "「": "」", "『": "』", "《": "》", '"': '"', "'": "'", "`": "`",
}

_PROSE_BRACKETS = {"（": "）", "【": "】", "〔": "〕", "(": ")", "[": "]", "{": "}"}


def _unquoted_characters(text: str) -> Iterator[tuple[int, str]]:
    """Visit boundaries outside literal text and parenthetical detail."""
    stack: list[str] = []
    literal = ""
    escaped = False
    for index, char in enumerate(text):
        if literal:
            if char == literal and not escaped:
                literal = ""
            escaped = char == "\\" and not escaped
            continue
        if char == "'" and 0 < index < len(text) - 1 and (
            text[index - 1].isascii() and text[index - 1].isalnum()
            and text[index + 1].isascii() and text[index + 1].isalnum()
        ):
            continue  # e.g. O'Neil does not open a quoted passage.
        if char in _PROSE_LITERALS:
            literal = _PROSE_LITERALS[char]
        elif stack and char == stack[-1]:
            stack.pop()
        elif char in _PROSE_BRACKETS:
            stack.append(_PROSE_BRACKETS[char])
        elif not stack:
            yield index, char


def _join_model_clauses(parts: list[str], separator: str = "；") -> str:
    """Join visible fragments at an outer boundary without editing quoted content.

    A dangling comma, enumeration mark or colon immediately before a new
    independent fragment is replaced by the requested separator. A final
    standalone fragment, parentheses, and literals remain untouched.
    """
    nonempty = [part for part in parts if part]
    result: list[str] = []
    for index, part in enumerate(nonempty):
        if index == len(nonempty) - 1:
            result.append(part)
            break
        if part.rstrip().endswith(("。", "；", "！", "？", ";", "!", "?")):
            result.append(part)
            continue
        boundary = len(part.rstrip())
        outside = {offset for offset, _ in _unquoted_characters(part)}
        while boundary and boundary - 1 in outside and part[boundary - 1] in "，、,：:":
            boundary -= 1
        if boundary != len(part.rstrip()):
            part = part[:boundary] + part[len(part.rstrip()):]
        result.extend((part, separator))
    return "".join(result)


def _opening_clauses(text: str) -> Iterator[tuple[str, int]]:
    """Yield literal clause keys and end offsets, ignoring neutral end marks."""
    start = 0
    for index, char in _unquoted_characters(text):
        if char not in "。；！？":
            continue
        end = index + 1
        # A question or exclamation can carry intent; don't fold it into a statement.
        key = text[start:index if char in "。；" else end].strip()
        yield key, end
        start = end
    if start < len(text):
        yield text[start:].strip(), len(text)


# A following explicit contrast, inference or sequence marker can refer to
# its predecessor, even when both have individually recognizable values.
# This intentionally errs toward retaining prose (not interpreting syntax).
_DEPENDENT_START = (
    "但", "然而", "不过", "却", "而是", "而非", "而不是", "反而", "相反", "并非", "并不是",
    "因此", "因而", "所以", "从而", "以此", "于是", "否则", "不然",
    "同时", "与此同时", "并且", "而且", "随后", "然后", "接着", "继而", "随即",
    "再看", "再把", "再让",
)


def _connected_clause_indices(clauses: list[str]) -> set[int]:
    """Keep explicit connective clauses with their nearest nonempty predecessor.

    Mark the entire linked chain, not just the leading matching clause. A
    quotation or parenthetical note at the beginning is not a connective; the
    literal-aware callers supply the original clause text unchanged.
    """
    protected: set[int] = set()
    predecessor = None
    for index, clause in enumerate(clauses):
        text = clause.lstrip()
        if not text:
            continue
        if text.startswith(_DEPENDENT_START):
            protected.add(index)
            if predecessor is not None:
                protected.add(predecessor)
        predecessor = index
    return protected


def _remaining_goal(goal: str, scene: str) -> str:
    """Remove only identical initial clauses; never guess semantic equivalence."""
    if goal.strip() == scene.strip():
        return ""
    end = 0
    clauses = list(_opening_clauses(goal))
    connected = _connected_clause_indices([clause for clause, _ in clauses])
    for index, ((goal_clause, offset), (scene_clause, _)) in enumerate(zip(clauses, _opening_clauses(scene))):
        if index in connected or not goal_clause or goal_clause != scene_clause:
            break
        end = offset
    return goal[end:].lstrip(" \t\r\n；;") if end else goal


def _tidy_prose_boundaries(text: str) -> str:
    """Suppress semicolons after sentence punctuation outside literal passages."""
    if not any(ch in text for ch in "；;"):
        return text
    omit: set[int] = set()
    previous_index = -1
    after_stop = False
    for index, char in _unquoted_characters(text):
        if index != previous_index + 1:
            after_stop = False  # A literal or parenthetical passage interrupted the boundary.
        if char in "；;" and after_stop:
            omit.add(index)
        elif char not in " \t":
            after_stop = char in "。！？!?"
        previous_index = index
    return "".join(char for index, char in enumerate(text) if index not in omit) if omit else text
