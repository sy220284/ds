"""Validate and compile a local SceneSpec without guessing omitted details."""

from __future__ import annotations

from .author_facts import lexical_work_scope
from .core.scene_types import CompileResult, GoalOmission, PromptBlock, Section
from typing import Any

from . import person_defaults as _person_defaults
from .validation.scene_schema import scene_schema as scene_schema
from . import wardrobe_controls as _wardrobe_controls
from . import facial_controls as _facial_controls

from .core import scene_contract as _scene_contract
from .core import literal_text as _literal_text
from .core import json_values as _json_values
from .validation import scene_validation as _scene_validation
from .validation.scene_validation import _assess, validate_scene
from . import relations as _relations
from .render import scene_render as _scene_render
from .render.scene_render import _assembled_prompt, _prompt_blocks, _sections

# Compatibility-only names retain their original objects without widening __all__.
_SUBJECT_ATTRS = _scene_contract._SUBJECT_ATTRS
_DIMENSIONS = _scene_contract._DIMENSIONS
_VISUAL_SCENE_PATHS = _scene_contract._VISUAL_SCENE_PATHS
_VISUAL_DETAIL_PATHS = _scene_contract._VISUAL_DETAIL_PATHS
_TYPED_CAMERA_PATHS = _scene_contract._TYPED_CAMERA_PATHS
_CAMERA_PATHS = _scene_contract._CAMERA_PATHS
_CONSTRAINT_PATHS = _scene_contract._CONSTRAINT_PATHS
_BLOCK_LABELS = _scene_contract._BLOCK_LABELS
_MODEL_LABELS = _scene_contract._MODEL_LABELS
_PROSE_KEYS = _scene_contract._PROSE_KEYS
_SUBJECT_PROMPT_LABELS = _scene_contract._SUBJECT_PROMPT_LABELS
_SUBJECT_RE = _scene_contract._SUBJECT_RE
_ALIAS_RE = _scene_contract._ALIAS_RE
_KEY_LABELS = _scene_contract._KEY_LABELS
_active = _scene_contract._active
_field_label = _scene_contract._field_label
_join_clauses = _literal_text._join_clauses
_remaining_goal = _literal_text._remaining_goal
_tidy_prose_boundaries = _literal_text._tidy_prose_boundaries
face_prompt_parts = _facial_controls.face_prompt_parts
format_garment_palette = _wardrobe_controls.format_garment_palette
_has_structured_gaze = _relations.has_structured_gaze
_format_value = _scene_render._format_value
_continuity_for_prompt = _scene_render._continuity_for_prompt
_format_gaze_projection = _scene_render._format_gaze_projection
_format_global_visual_modes = _scene_render._format_global_visual_modes
_layout_preview = _scene_render._layout_preview
_FRAME_COLOR_LANGUAGE = _scene_render._FRAME_COLOR_LANGUAGE
_FRAME_MEDIUM_LANGUAGE = _scene_render._FRAME_MEDIUM_LANGUAGE
_PRODUCTION_BLOCKS = _scene_render._PRODUCTION_BLOCKS
FACE_MOTION_AXES = _scene_contract.FACE_MOTION_AXES
_ACTIVE = _scene_contract._ACTIVE
_STATUSES = _scene_contract._STATUSES
_PROFILES = _scene_contract._PROFILES
_TOP_KEYS = _scene_contract._TOP_KEYS
_REF_ROLES = _scene_contract._REF_ROLES
_ENTRY_KEYS = _scene_contract._ENTRY_KEYS
_REQUIRED_SUBJECT_ATTRS = _scene_contract._REQUIRED_SUBJECT_ATTRS
_BASE_REQUIRED = _scene_contract._BASE_REQUIRED
_CORE_REQUIRED = _scene_contract._CORE_REQUIRED
_ASPECT_RE = _scene_contract._ASPECT_RE
_ASPECT_MAX_SIDE = _scene_contract._ASPECT_MAX_SIDE
_ASPECT_MAX_RATIO = _scene_contract._ASPECT_MAX_RATIO
_known_path = _scene_contract._known_path
discard_default_hair = _person_defaults.discard_default_hair
preset_fields = _person_defaults.preset_fields
garment_palette_problem = _wardrobe_controls.garment_palette_problem
face_value_problem = _facial_controls.face_value_problem
_is_text = _json_values._is_text
_sorted_keys = _json_values._sorted_keys
_clone_json = _json_values._clone_json
_meaningful = _json_values._meaningful
_issue = _scene_validation._issue
_reference_metadata = _scene_validation._reference_metadata
_field_entry = _scene_validation._field_entry
_identifiers = _scene_validation._identifiers
_check_relations = _scene_validation._check_relations
_requirements = _scene_validation._requirements
AGE = _person_defaults.AGE
GENDER = _person_defaults.GENDER
HAIR = _person_defaults.HAIR
_REQUIRED_TOP_KEYS = _scene_contract._REQUIRED_TOP_KEYS
_OPTIONAL_SUBJECT_ATTRS = _scene_contract._OPTIONAL_SUBJECT_ATTRS
_COMMON_PATHS = _scene_contract._COMMON_PATHS
APPEARANCE_AXES = _scene_contract.APPEARANCE_AXES
BODY_MOTION_AXES = _scene_contract.BODY_MOTION_AXES
WARDROBE_AXES = _scene_contract.WARDROBE_AXES
SCENE_PRECISION_AXES = _scene_contract.SCENE_PRECISION_AXES
VISUAL_REFERENCE_AXES = _scene_contract.VISUAL_REFERENCE_AXES
_EARLY = _scene_contract._EARLY
_SUBJECT_ID = _scene_contract._SUBJECT_ID
_PROSE_LITERALS = _literal_text._PROSE_LITERALS
_PROSE_BRACKETS = _literal_text._PROSE_BRACKETS
_unquoted_characters = _literal_text._unquoted_characters
_opening_clauses = _literal_text._opening_clauses

__all__ = ["compile_scene", "scene_schema", "validate_scene"]


def compile_scene(scene: object, strict: bool = True, *, delivery: bool = False) -> CompileResult:
    """Compile visual-first Chinese prose without discarding active fields."""
    return _compile_with_projection(scene, strict, delivery=delivery)[0]


@lexical_work_scope()
def _compile_with_projection(scene: object, strict: bool = True, *, delivery: bool = False,
                             _draft_intent_preview: bool = False
                             ) -> tuple[CompileResult, tuple[Any, Any] | None]:
    """Compile once and retain the request-local view outside the wire result."""
    result, normalized_scene = _assess(scene, strict or delivery, delivery, _draft_intent_preview=_draft_intent_preview)
    sections: list[Section] = []
    blocks: list[PromptBlock] = []
    production_text = {}
    frame_projection = None
    frame_view = None
    goal_omissions: list[GoalOmission] = []
    director_plan = None
    if result["ok"] and normalized_scene is not None:
        from .frame_visibility import project_frame

        frame_view = project_frame(normalized_scene)
        visible_scene, frame_projection = frame_view
        from .visual_director import build_visual_director
        director_plan = build_visual_director(dict(normalized_scene), visible_scene=visible_scene)
        visible_sections, model_text = _sections(visible_scene)
        sections = _sections(normalized_scene)[0] if frame_projection is not None else visible_sections
        blocks = _prompt_blocks(visible_sections, model_text, visible_scene["fields"], scene_spec=visible_scene)
        if "production" in normalized_scene:
            from .production import describe_production

            production_text = describe_production(visible_scene)
        # All output modes share exact, model-only quick-plan cleanup. Use
        # the actual remaining output as evidence, never raw/hidden fields.
        from .prompt_goal import _literal_goal_projection
        if goal := model_text.get("goal"):
            rest = _prompt_blocks(visible_sections, {**model_text, "goal": None},
                                  visible_scene["fields"], scene_spec=visible_scene)
            rendered = _assembled_prompt(rest, production_text)
            projected_goal, goal_omissions = _literal_goal_projection(
                goal, visible_scene["fields"], model_text, rendered,
                declared_fields=normalized_scene["fields"])
            if goal_omissions:
                blocks = _prompt_blocks(visible_sections, {**model_text, "goal": projected_goal},
                                        visible_scene["fields"], scene_spec=visible_scene)
    compiled: CompileResult = {
        **result,
        "prompt": _assembled_prompt(blocks, production_text),
        "sections": sections,
        "prompt_blocks": blocks,
        "scene": normalized_scene,
    }
    if director_plan and director_plan["relations"]:
        from .render.director_projection import director_prompt_row
        compiled["director_plan"] = director_plan
        if compiled["prompt"] and (row := director_prompt_row(director_plan, compiled["prompt"])):
            compiled["prompt"] += "\n" + row
    if goal_omissions:
        compiled["goal_projection"] = {"omitted": goal_omissions}
    if frame_projection is not None:
        compiled["frame_projection"] = frame_projection
    return compiled, frame_view
