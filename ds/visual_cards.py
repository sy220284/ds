"""Read-only, portable visual-method cards abstracted from inspected examples."""

from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
import re

from ._visual_card_data import CARDS

__all__ = [
    "VISUAL_CARD_SCHEMA_VERSION",
    "VisualCardError",
    "get_visual_card",
    "list_visual_cards",
    "validate_visual_card",
]

VISUAL_CARD_SCHEMA_VERSION = 1
_SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
_AXIS = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_CUE_FIELDS = ("composition_cues", "lighting_cues", "acceptance_cues", "failure_cues")
_KEYS = {
    "id", "title", "source", "layout", "locked_axes", "replaceable_slots", *_CUE_FIELDS
}


class VisualCardError(ValueError):
    """A malformed card or an unknown visual-card ID."""

    def __init__(self, code: str, field: str, message: str) -> None:
        self.code = code
        self.field = field
        super().__init__(f"{field}: {message}")


def _bad(path: str, message: str) -> VisualCardError:
    return VisualCardError("INVALID_VISUAL_CARD", path, message)


def _object(value: object, keys: set[str], path: str) -> dict:
    if type(value) is not dict or value.keys() != keys:
        raise _bad(path, f"须为仅包含 {', '.join(sorted(keys))} 的对象")
    return value


def _matches(value: object, pattern: re.Pattern[str]) -> bool:
    return isinstance(value, str) and len(value) <= 96 and bool(pattern.fullmatch(value))


def _text(value: object, path: str) -> None:
    if type(value) is not str or not value.strip():
        raise _bad(path, "须为非空文字")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise _bad(path, "须为有效 UTF-8 文字") from exc


def _number(value: object, path: str) -> None:
    if type(value) is not int or value < 1:
        raise _bad(path, "须为正整数")


def _distinct_cues(value: object, path: str) -> None:
    if type(value) is not list or not value:
        raise _bad(path, "须为非空可见提示数组")
    seen = set()
    for index, cue in enumerate(value):
        _text(cue, f"{path}[{index}]")
        key = cue.strip()
        if key in seen:
            raise _bad(f"{path}[{index}]", "同一栏内提示不可重复")
        seen.add(key)


def validate_visual_card(card: object) -> None:
    """Validate a version-1 record without reading a reference or mutating it."""
    card = _object(card, _KEYS, "card")
    if not _matches(card["id"], _SLUG):
        raise _bad("id", "须为小写连字符编号")
    _text(card["title"], "title")
    source = _object(card["source"], {"catalog", "page", "description"}, "source")
    if not _matches(source["catalog"], _SLUG):
        raise _bad("source.catalog", "须为目录源编号；不接受路径、URL 或附件")
    if source["page"] is not None:
        _number(source["page"], "source.page")
    _text(source["description"], "source.description")

    layout = _object(
        card["layout"], {"kind", "panel_count", "rows", "columns", "panels"}, "layout"
    )
    for name in ("panel_count", "rows", "columns"):
        _number(layout[name], f"layout.{name}")
    if layout["panel_count"] != layout["rows"] * layout["columns"]:
        raise _bad("layout.panel_count", "须等于行数乘列数")
    panels = layout["panels"]
    if type(panels) is not list:
        raise _bad("layout.panels", "须为按行排列的数组")
    if layout["kind"] == "single_frame":
        if layout["panel_count"] != 1 or panels:
            raise _bad("layout.panels", "单幅为 1×1，无独立分格；画内框不计为分格")
    elif layout["kind"] == "comparison_panels":
        if layout["panel_count"] < 2 or len(panels) != layout["panel_count"]:
            raise _bad("layout.panels", "组图须为每个独立分格写明可见区别")
        seen = set()
        for index, panel in enumerate(panels):
            path = f"layout.panels[{index}]"
            panel = _object(panel, {"id", "cue"}, path)
            if not _matches(panel["id"], _SLUG) or panel["id"] in seen:
                raise _bad(path + ".id", "须为组图内唯一的小写连字符编号")
            seen.add(panel["id"])
            _text(panel["cue"], path + ".cue")
    else:
        raise _bad("layout.kind", "只接受 single_frame 或 comparison_panels")

    for name in _CUE_FIELDS:
        _distinct_cues(card[name], name)
    for name in ("locked_axes", "replaceable_slots"):
        group = card[name]
        if type(group) is not dict or not group:
            raise _bad(name, "须为非空的轴编号与说明映射")
        for key, value in group.items():
            if not _matches(key, _AXIS):
                raise _bad(name, "轴编号须使用小写字母、数字、下划线")
            _text(value, f"{name}.{key}")
    shared = card["locked_axes"].keys() & card["replaceable_slots"].keys()
    if shared:
        raise _bad("replaceable_slots", f"不可替换锁定轴：{', '.join(sorted(shared))}")


@lru_cache(maxsize=1)
def _index() -> dict[str, dict]:
    result = {}
    for card in CARDS:
        validate_visual_card(card)
        if card["id"] in result:
            raise _bad("id", f"卡片编号重复：{card['id']}")
        result[card["id"]] = card
    return result


def list_visual_cards() -> list[dict]:
    """Return independent copies of the cards, ordered by stable ID."""
    index = _index()
    return [deepcopy(index[card_id]) for card_id in sorted(index)]


def get_visual_card(card_id: str) -> dict:
    """Look up one card by stable ID, returning an independently editable copy."""
    if type(card_id) is not str or card_id not in _index():
        raise VisualCardError("UNKNOWN_VISUAL_CARD", "id", f"无此视觉手法卡：{card_id!r}")
    return deepcopy(_index()[card_id])
