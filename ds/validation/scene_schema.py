"""Machine-readable SceneSpec schema assembled from domain contracts."""
from __future__ import annotations

from typing import Any

from ..person_defaults import AGE, GENDER, HAIR
from ..delivery_contract import DEFAULT_PORTRAIT_ASPECT
from ..core.scene_contract import (
    _ACTIVE, _ALIAS_RE, _ASPECT_RE, _BASE_REQUIRED, _BLOCK_LABELS,
    _COMMON_PATHS, _CORE_REQUIRED, _ENTRY_KEYS, _OPTIONAL_SUBJECT_ATTRS,
    _PROFILES, _REF_ROLES, _REQUIRED_SUBJECT_ATTRS, _REQUIRED_TOP_KEYS,
    _SUBJECT_ATTRS, _SUBJECT_RE, _TOP_KEYS,
)


def scene_schema() -> dict[str, Any]:
    """Return the SceneSpec v1 machine-readable contract used by the CLI."""
    from ..coherence import coherence_schema
    from ..composition_plan import composition_plan_schema
    from ..frame_visibility import visibility_schema
    from ..production import production_schema

    from ..physiology import physiology_schema
    from ..global_layout_controls import global_layout_controls_schema
    from ..global_look_controls import global_look_controls_schema
    from ..global_scene_controls import global_scene_controls_schema
    from ..camera_look import camera_look_schema
    from ..palette_relations import palette_relation_schema

    return {
        "schema_version": 1,
        "portrait_workflow": {
            "create": {"input": "single_person_text", "max_count": 8, "default_direction": "natural-snapshot",
                       "default_aspect_ratio": DEFAULT_PORTRAIT_ASPECT, "output": ["scene", "prompt"], "backend_called": False},
            "shot-options": {"expand": "--expand", "history_limit": 32, "select": "direction/shot"},
            "frame-review": {"flag": "--measure-figures", "unit": "fraction_of_frame",
                             "metrics": ["center_x", "center_y", "height_fraction"],
                             "center_tolerance": 0.03, "height_tolerance": "min(0.02, 0.15 * target)",
                             "manual": True, "failure_output": "correction_prompt"},
        },
        "top_level_keys": list(_TOP_KEYS),
        "required_top_level_keys": list(_REQUIRED_TOP_KEYS),
        "refs": {
            "type": "array",
            "required_record_keys": ["id", "role"],
            "optional_record_keys": ["subject", "path", "note"],
            "roles": list(_REF_ROLES),
            "id_unique": True,
            "prompt": False,
            "dereferenced": False,
        },
        "coherence": {**coherence_schema(), "prompt": False},
        "production": production_schema(),
        "delivery": {
            "strict": True,
            "requires_explicit_product_identity": True,
            "validates_reference_subjects": True,
        },
        "profiles": list(_PROFILES),
        "detail_levels": {"unified": "Canonical new authoring policy: assess all advertised dimensions; require actual applicable constraints, never invent unspecified values",
                          "core": "Legacy saved basic admission",
                          "professional": "Legacy saved full explicit admission (also older SceneSpecs with no level)"},
        "default_detail_level_for_new_authoring": "unified",
        "provenance": {"content_authority": "Author-owned content; no implicit personal defaults", "original_goal": "Original request retained on revision; never rendered", "goal_review": "Exact prior palette fragments awaiting explicit goal correction", "intent_review": "Pending or explicitly accepted original prose; delivery requires matching accepted goal", "method_parameter_receipts": "Internal exact active-method selection origins; never rendered", "author_subject_bindings": "Explicit source-entity to subject ID bindings, tied to the exact goal and rechecked for delivery; never rendered"},
        # Only `draft` uses this placeholder policy when no subjects are supplied.
        # A supplied SceneSpec is never rewritten by validation or compilation.
        "draft_subject_defaults": {"portrait": ["a"], "scene": [], "product": []},
        "person_defaults": {"age": AGE, "gender": GENDER, "hair": HAIR,
                            "policy": "omitted fields only; preserve explicit values, unknown and not_applicable"},
        "field_entry": {
            "keys": list(_ENTRY_KEYS),
            "active_statuses": list(_ACTIVE),
            "inactive_statuses": ["unknown", "not_applicable"],
            "lockable_statuses": ["specified", "inherited"],
            "renderable_value": "nonempty UTF-8 JSON value",
        },
        "dimensions": dict(_COMMON_PATHS),
        "composition_plan": composition_plan_schema(),
        "global_controls": {
            "layout": global_layout_controls_schema(),
            "look": global_look_controls_schema(),
            "scene": global_scene_controls_schema(),
            "camera_look": camera_look_schema(),
            "palette_relations": palette_relation_schema(),
        },
        "required": {
            "core": sorted(_CORE_REQUIRED),
            "conditional_camera": "Confirmed nonphotographic media do not require lens or camera angle; supplied camera values remain validated",
            "all_profiles": {
                "with_value": sorted(path for path, na in _BASE_REQUIRED.items() if not na),
                "or_not_applicable": sorted(path for path, na in _BASE_REQUIRED.items() if na),
            },
            "product_with_value": ["material", "texture"],
            "portrait_min_subjects": 1,
            "each_declared_subject_with_value": [
                attr for attr, allow_na in _REQUIRED_SUBJECT_ATTRS.items() if not allow_na
            ],
            "each_declared_subject_or_not_applicable": [
                attr for attr, allow_na in _REQUIRED_SUBJECT_ATTRS.items() if allow_na
            ],
            "multiple_subjects": "interaction or an interaction entry for each subject",
            "expression_alternative": "If general expression is absent, any active authored facial motion axis can stand in for it.",
        },
        "subject_path_pattern": rf"^{_SUBJECT_RE.pattern}$",
        "single_subject_alias_pattern": rf"^{_ALIAS_RE.pattern}$",
        "subject_attributes": dict(_SUBJECT_ATTRS),
        "optional_subject_attributes": list(_OPTIONAL_SUBJECT_ATTRS),
        "physiology": physiology_schema(),
        "frame_visibility": visibility_schema(),
        "special_value_types": {
            "scene": "visible prose, nonempty array of visible text, or descriptive object with optional typed controls; description, if present, is nonempty visible text or an array of such text",
            "aspect_ratio": rf"^{_ASPECT_RE.pattern}$",
            "camera.lens_mm": "positive actual physical focal length in mm",
            "camera.equivalent_focal_mm": "optional positive 35mm equivalent focal-length view intention in mm; never an actual focal length",
            "camera.aperture": "positive JSON f-number",
            "camera.sensor": "{width_mm,height_mm,name?}; explicit active area in mm",
            "camera.focus_distance_m": "positive number in metres, distinct from focal length",
            "camera.orientation": "{yaw_deg?,pitch_deg?,roll_deg?}; camera orientation, not subject gaze",
            "camera.circle_of_confusion_mm": "positive optional criterion in mm",
            "light": "legacy visible description, or typed rig with lights and optional reference_light",
            "subjects.*.gaze_expression": "visible prose or {attention?: soft|focused|relaxed|sharp, phase?: settled|noticing|releasing, description?: text}; independent of gaze target",
            "subjects.*.eyelids": "visible prose or {state?: open|half_open|closed|blinking, asymmetry?: left_higher|right_higher|unspecified for open/half_open, description?: text}",
            "subjects.*.mouth_expression": "visible prose or {state?: closed|pressed|parted|open, smile_intensity?: none|subtle|clear|broad, smile_phase?: emerging|held|fading, corner?: both|left|right, teeth_visible?: bool, description?: text}",
            "subjects.*.brow_expression": "visible prose or {state: rest|inner_up|inner_in|outer_peak_up|tail_up|even_raise, side?: both|left|right|single as applicable, intensity?: subtle|clear, phase?: settled|held|emerging|releasing as applicable, description?: text}",
            "subjects.*.cheek_expression": "visible prose or {state: rest|lift|puff, side?: both|left|right|single as applicable, intensity?: subtle|clear, phase?: settled|held|emerging|releasing, description?: text}",
            "subjects.*.jaw_expression": "visible prose or {state: rest|drop|brace|tuck, side?: both|left|right|single only for brace, intensity?: subtle|clear, phase?: settled|held|emerging|releasing, description?: text}",
            "subjects.*.garment_palette": "garment-only {colors:[{color,region,hex?,percent?,role?}],description?}; supplied percentages sum to 100",
            "subjects.*.expression": "visible prose or {description?, lids?: eyelid state, mouth?: mouth state, teeth_visible?: bool}",
            "mood": "visible emotional reading and evidence; free text or {tone,description?,intensity?}",
            "grading": "visible tonal and colour response; free text or {tonal_scale?,black_point?,white_point?,colour_treatment?,grain?,description?}; optional camera look {camera_look:{method,parameters},grain?}",
        },
        "prompt_block_order": list(_BLOCK_LABELS),
        "layout": {
            "field": "layout",
            "coordinates": "0–1 box [x, y, w, h], x increases rightward, y downward",
            "anchors": "array of {id,label,role,box,keep?,layer?,subject?}",
            "safe": "optional {left,right,top,bottom} insets",
            "reserved": "optional array of {id,label,box} clear areas",
        },
        "structured_rules": {
            "interaction.participants": "array of distinct, declared subject IDs; accompany with visible action",
            "interaction.gaze_targets": "map from declared subject ID to an exact gaze target",
            "subject.gaze": "optional {target,description?}; subject:<id> references a person; camera:lens (or 镜头) identifies the lens",
            "framing": "visible and excluded identifiers must not intersect",
            "continuity": (
                "locked_fields must reference entries with locked=true; varied_fields must reference "
                "unlocked variable entries; the two sets cannot overlap"
            ),
        },
    }
