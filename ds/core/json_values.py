"""Exact JSON value validation and detached copying for SceneSpec inputs."""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import TypeGuard


type JSONScalar = str | int | float | bool | None
type JSONObject = dict[str, JSONValue]
type JSONNonNull = str | int | float | bool | list[JSONValue] | JSONObject
type JSONValue = JSONNonNull | None


def _is_text(value: object) -> TypeGuard[str]:
    if type(value) is not str:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _nonempty_text(value: object) -> TypeGuard[str]:
    """A valid JSON text scalar with at least one non-whitespace character."""
    return _is_text(value) and bool(value.strip())


def _sorted_keys(value: Iterable[object]) -> list[str]:
    return sorted(key for key in value if _is_text(key))


def _clone_json(value: object, depth: int = 0) -> JSONValue:
    """Validate structured input and copy without retaining references."""
    if depth > 32:
        raise ValueError("值嵌套超过 32 层，或存在循环引用。")
    if value is None or type(value) is bool:
        return value
    if _is_text(value):
        return value
    if type(value) is int and value.bit_length() <= 4096:
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if type(value) is list:
        return [_clone_json(item, depth + 1) for item in value]
    if type(value) is dict:
        keys = _sorted_keys(value)
        if len(keys) != len(value):
            raise ValueError("对象键须为有效的 UTF-8 字符串。")
        return {key: _clone_json(value[key], depth + 1) for key in keys}
    raise ValueError("值须为有限数字或其他有效的 UTF-8 JSON 数据。")


def _meaningful(value: object) -> bool:
    if type(value) is str:
        return bool(value.strip())
    if type(value) is list:
        return any(_meaningful(item) for item in value)
    if type(value) is dict:
        return any(_meaningful(item) for item in value.values())
    return value is not None
