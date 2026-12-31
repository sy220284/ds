"""Compatibility imports; implementation lives in ds.validation.scene_validation."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .validation import scene_validation as _implementation
else:
    from importlib import import_module as _import_module
    _implementation = _import_module(".validation.scene_validation", __package__)
from .validation.scene_validation import (
    annotations as annotations,
    Any as Any,
    OperationError as OperationError,
    face_value_problem as face_value_problem,
    garment_palette_problem as garment_palette_problem,
    discard_default_hair as discard_default_hair,
    preset_fields as preset_fields,
    JSONValue as JSONValue,
    Assessment as Assessment,
    Coverage as Coverage,
    FieldRecord as FieldRecord,
    FixedField as FixedField,
    InactiveField as InactiveField,
    Issue as Issue,
    SceneFields as SceneFields,
    SceneSpec as SceneSpec,
    Severity as Severity,
    ValidationResult as ValidationResult,
    VariableField as VariableField,
    is_issue_records as is_issue_records,
    is_reference_records as is_reference_records,
    FACE_MOTION_AXES as FACE_MOTION_AXES,
    is_field_status as is_field_status,
    is_profile as is_profile,
    is_detail_level as is_detail_level,
    LegacyIssues as LegacyIssues,
    checked_scene as checked_scene,
    validate_scene as validate_scene,
)

__all__ = [
    "annotations",
    "Any",
    "OperationError",
    "face_value_problem",
    "garment_palette_problem",
    "discard_default_hair",
    "preset_fields",
    "JSONValue",
    "Assessment",
    "Coverage",
    "FieldRecord",
    "FixedField",
    "InactiveField",
    "Issue",
    "SceneFields",
    "SceneSpec",
    "Severity",
    "ValidationResult",
    "VariableField",
    "is_issue_records",
    "is_reference_records",
    "FACE_MOTION_AXES",
    "is_field_status",
    "is_profile",
    "is_detail_level",
    "LegacyIssues",
    "checked_scene",
    "validate_scene",
]

_has_structured_gaze = _implementation._has_structured_gaze
_clone_json = _implementation._clone_json
_is_text = _implementation._is_text
_meaningful = _implementation._meaningful
_sorted_keys = _implementation._sorted_keys
_ALIAS_RE = _implementation._ALIAS_RE
_ASPECT_MAX_RATIO = _implementation._ASPECT_MAX_RATIO
_ASPECT_MAX_SIDE = _implementation._ASPECT_MAX_SIDE
_ASPECT_RE = _implementation._ASPECT_RE
_BASE_REQUIRED = _implementation._BASE_REQUIRED
_CORE_REQUIRED = _implementation._CORE_REQUIRED
_ENTRY_KEYS = _implementation._ENTRY_KEYS
_REF_ROLES = _implementation._REF_ROLES
_REQUIRED_SUBJECT_ATTRS = _implementation._REQUIRED_SUBJECT_ATTRS
_STATUSES = _implementation._STATUSES
_SUBJECT_RE = _implementation._SUBJECT_RE
_TOP_KEYS = _implementation._TOP_KEYS
_TYPED_CAMERA_PATHS = _implementation._TYPED_CAMERA_PATHS
_active = _implementation._active
_known_path = _implementation._known_path
_issue = _implementation._issue
_reference_metadata = _implementation._reference_metadata
_field_entry = _implementation._field_entry
_identifiers = _implementation._identifiers
_check_relations = _implementation._check_relations
_requirements = _implementation._requirements
_assess = _implementation._assess
