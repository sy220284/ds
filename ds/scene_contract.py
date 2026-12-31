"""Compatibility imports; implementation lives in ds.core.scene_contract."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import scene_contract as _implementation
else:
    from importlib import import_module as _import_module
    _implementation = _import_module(".core.scene_contract", __package__)
from .core.scene_contract import (
    annotations as annotations,
    re as re,
    Mapping as Mapping,
    TypeGuard as TypeGuard,
    DetailLevel as DetailLevel,
    FieldStatus as FieldStatus,
    Profile as Profile,
    STATIC_APPEARANCE_AXES as STATIC_APPEARANCE_AXES,
    APPEARANCE_AXES as APPEARANCE_AXES,
    BODY_MOTION_AXES as BODY_MOTION_AXES,
    WARDROBE_AXES as WARDROBE_AXES,
    SCENE_PRECISION_AXES as SCENE_PRECISION_AXES,
    VISUAL_REFERENCE_AXES as VISUAL_REFERENCE_AXES,
    FACE_MOTION_AXES as FACE_MOTION_AXES,
    is_field_status as is_field_status,
    is_profile as is_profile,
    is_detail_level as is_detail_level,
)

__all__ = [
    "annotations",
    "re",
    "Mapping",
    "TypeGuard",
    "DetailLevel",
    "FieldStatus",
    "Profile",
    "STATIC_APPEARANCE_AXES",
    "APPEARANCE_AXES",
    "BODY_MOTION_AXES",
    "WARDROBE_AXES",
    "SCENE_PRECISION_AXES",
    "VISUAL_REFERENCE_AXES",
    "FACE_MOTION_AXES",
    "is_field_status",
    "is_profile",
    "is_detail_level",
]

_ACTIVE = _implementation._ACTIVE
_STATUSES = _implementation._STATUSES
_PROFILES = _implementation._PROFILES
_REQUIRED_TOP_KEYS = _implementation._REQUIRED_TOP_KEYS
_TOP_KEYS = _implementation._TOP_KEYS
_REF_ROLES = _implementation._REF_ROLES
_ENTRY_KEYS = _implementation._ENTRY_KEYS
_SUBJECT_ATTRS = _implementation._SUBJECT_ATTRS
_REQUIRED_SUBJECT_ATTRS = _implementation._REQUIRED_SUBJECT_ATTRS
_OPTIONAL_SUBJECT_ATTRS = _implementation._OPTIONAL_SUBJECT_ATTRS
_EARLY = _implementation._EARLY
_DIMENSIONS = _implementation._DIMENSIONS
_BASE_REQUIRED = _implementation._BASE_REQUIRED
_CORE_REQUIRED = _implementation._CORE_REQUIRED
_COMMON_PATHS = _implementation._COMMON_PATHS
_VISUAL_SCENE_PATHS = _implementation._VISUAL_SCENE_PATHS
_VISUAL_DETAIL_PATHS = _implementation._VISUAL_DETAIL_PATHS
_TYPED_CAMERA_PATHS = _implementation._TYPED_CAMERA_PATHS
_CAMERA_PATHS = _implementation._CAMERA_PATHS
_CONSTRAINT_PATHS = _implementation._CONSTRAINT_PATHS
_BLOCK_LABELS = _implementation._BLOCK_LABELS
_MODEL_LABELS = _implementation._MODEL_LABELS
_PROSE_KEYS = _implementation._PROSE_KEYS
_SUBJECT_PROMPT_LABELS = _implementation._SUBJECT_PROMPT_LABELS
_SUBJECT_ID = _implementation._SUBJECT_ID
_SUBJECT_RE = _implementation._SUBJECT_RE
_ALIAS_RE = _implementation._ALIAS_RE
_ASPECT_RE = _implementation._ASPECT_RE
_ASPECT_MAX_SIDE = _implementation._ASPECT_MAX_SIDE
_ASPECT_MAX_RATIO = _implementation._ASPECT_MAX_RATIO
_KEY_LABELS = _implementation._KEY_LABELS
_active = _implementation._active
_known_path = _implementation._known_path
_field_label = _implementation._field_label
