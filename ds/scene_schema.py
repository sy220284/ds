"""Compatibility imports; implementation lives in ds.validation.scene_schema."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .validation import scene_schema as _implementation
else:
    from importlib import import_module as _import_module
    _implementation = _import_module(".validation.scene_schema", __package__)
from .validation.scene_schema import (
    annotations as annotations,
    Any as Any,
    AGE as AGE,
    GENDER as GENDER,
    HAIR as HAIR,
    scene_schema as scene_schema,
)

__all__ = [
    "annotations",
    "Any",
    "AGE",
    "GENDER",
    "HAIR",
    "scene_schema",
]

_ACTIVE = _implementation._ACTIVE
_ALIAS_RE = _implementation._ALIAS_RE
_ASPECT_RE = _implementation._ASPECT_RE
_BASE_REQUIRED = _implementation._BASE_REQUIRED
_BLOCK_LABELS = _implementation._BLOCK_LABELS
_COMMON_PATHS = _implementation._COMMON_PATHS
_CORE_REQUIRED = _implementation._CORE_REQUIRED
_ENTRY_KEYS = _implementation._ENTRY_KEYS
_OPTIONAL_SUBJECT_ATTRS = _implementation._OPTIONAL_SUBJECT_ATTRS
_PROFILES = _implementation._PROFILES
_REF_ROLES = _implementation._REF_ROLES
_REQUIRED_SUBJECT_ATTRS = _implementation._REQUIRED_SUBJECT_ATTRS
_REQUIRED_TOP_KEYS = _implementation._REQUIRED_TOP_KEYS
_SUBJECT_ATTRS = _implementation._SUBJECT_ATTRS
_SUBJECT_RE = _implementation._SUBJECT_RE
_TOP_KEYS = _implementation._TOP_KEYS
