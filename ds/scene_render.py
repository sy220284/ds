"""Compatibility imports; implementation lives in ds.render.scene_render."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .render import scene_render as _implementation
else:
    from importlib import import_module as _import_module
    _implementation = _import_module(".render.scene_render", __package__)
from .render.scene_render import (
    annotations as annotations,
    json as json,
    Mapping as Mapping,
    Any as Any,
    PromptBlock as PromptBlock,
    Section as Section,
    face_prompt_parts as face_prompt_parts,
    format_garment_palette as format_garment_palette,
)

__all__ = [
    "annotations",
    "json",
    "Mapping",
    "Any",
    "PromptBlock",
    "Section",
    "face_prompt_parts",
    "format_garment_palette",
]

_has_structured_gaze = _implementation._has_structured_gaze
_join_clauses = _implementation._join_clauses
_remaining_goal = _implementation._remaining_goal
_tidy_prose_boundaries = _implementation._tidy_prose_boundaries
_ALIAS_RE = _implementation._ALIAS_RE
_BLOCK_LABELS = _implementation._BLOCK_LABELS
_CAMERA_PATHS = _implementation._CAMERA_PATHS
_CONSTRAINT_PATHS = _implementation._CONSTRAINT_PATHS
_DIMENSIONS = _implementation._DIMENSIONS
_KEY_LABELS = _implementation._KEY_LABELS
_MODEL_LABELS = _implementation._MODEL_LABELS
_PROSE_KEYS = _implementation._PROSE_KEYS
_SUBJECT_ATTRS = _implementation._SUBJECT_ATTRS
_SUBJECT_PROMPT_LABELS = _implementation._SUBJECT_PROMPT_LABELS
_SUBJECT_RE = _implementation._SUBJECT_RE
_TYPED_CAMERA_PATHS = _implementation._TYPED_CAMERA_PATHS
_VISUAL_DETAIL_PATHS = _implementation._VISUAL_DETAIL_PATHS
_VISUAL_SCENE_PATHS = _implementation._VISUAL_SCENE_PATHS
_active = _implementation._active
_field_label = _implementation._field_label
_format_value = _implementation._format_value
_continuity_for_prompt = _implementation._continuity_for_prompt
_format_gaze_projection = _implementation._format_gaze_projection
_FRAME_COLOR_LANGUAGE = _implementation._FRAME_COLOR_LANGUAGE
_FRAME_MEDIUM_LANGUAGE = _implementation._FRAME_MEDIUM_LANGUAGE
_format_global_visual_modes = _implementation._format_global_visual_modes
_sections = _implementation._sections
_layout_preview = _implementation._layout_preview
_prompt_blocks = _implementation._prompt_blocks
_PRODUCTION_BLOCKS = _implementation._PRODUCTION_BLOCKS
_assembled_prompt = _implementation._assembled_prompt

_join_model_clauses = _implementation._join_model_clauses

_format_visual_value = _implementation._format_visual_value
_VISUAL_PROPERTY_LABELS = _implementation._VISUAL_PROPERTY_LABELS
