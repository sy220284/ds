"""Compatibility imports; implementation lives in ds.core.json_values."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import json_values as _implementation
else:
    from importlib import import_module as _import_module
    _implementation = _import_module(".core.json_values", __package__)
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
