"""Compatibility imports; implementation lives in ds.core.json_values."""

from .core import json_values as _implementation
from .core.json_values import (
    annotations as annotations,
    math as math,
    Iterable as Iterable,
    TypeGuard as TypeGuard,
    JSONScalar as JSONScalar,
    JSONObject as JSONObject,
    JSONNonNull as JSONNonNull,
    JSONValue as JSONValue,
)

__all__ = [
    "annotations",
    "math",
    "Iterable",
    "TypeGuard",
    "JSONScalar",
    "JSONObject",
    "JSONNonNull",
    "JSONValue",
]

_is_text = _implementation._is_text
_sorted_keys = _implementation._sorted_keys
_clone_json = _implementation._clone_json
_meaningful = _implementation._meaningful
