"""Structural contracts for records produced by validation and rendering.

A SceneSpec describes normalized structure, not complete coverage or render
admission. Open domain metadata remains separate; these are ordinary dicts.
"""

from typing import Literal, NotRequired, TypedDict, TypeGuard

from .json_values import JSONObject, JSONNonNull, JSONValue

type Profile = Literal["portrait", "scene", "product"]
type DetailLevel = Literal["core", "professional", "unified"]
type FieldStatus = Literal["specified", "inherited", "variable", "unknown", "not_applicable"]
type Severity = Literal["error", "warning"]
type CoordinationStatus = Literal["ready", "needs_review", "blocked"]


class FixedField(TypedDict):
    value: JSONNonNull
    status: Literal["specified", "inherited"]
    source: NotRequired[str]
    locked: NotRequired[bool]


class VariableField(TypedDict):
    value: JSONNonNull
    status: Literal["variable"]
    source: NotRequired[str]
    locked: NotRequired[Literal[False]]


class InactiveField(TypedDict):
    value: None
    status: Literal["unknown", "not_applicable"]
    source: NotRequired[str]
    locked: NotRequired[Literal[False]]


type ActiveField = FixedField | VariableField
type FieldRecord = ActiveField | InactiveField
type SceneFields = dict[str, FieldRecord]


class ReferenceRecord(TypedDict):
    id: str
    role: str
    subject: NotRequired[str]
    path: NotRequired[str]
    note: NotRequired[str]


class SceneSpec(TypedDict):
    schema_version: Literal[1]
    goal: str
    profile: Profile
    fields: SceneFields
    refs: NotRequired[list[ReferenceRecord]]
    detail_level: NotRequired[DetailLevel]
    provenance: NotRequired[JSONValue]
    coherence: NotRequired[JSONValue]
    production: NotRequired[JSONValue]


class Issue(TypedDict):
    """Required diagnostic header; domain-specific additional keys are retained."""

    severity: Severity
    code: str
    path: str
    message: str
    method_ids: NotRequired[list[str]]


def is_issue_records(value: object) -> TypeGuard[list[Issue]]:
    """Prove the header at the legacy producer boundary, without rewriting rows."""
    return type(value) is list and all(
        type(row) is dict and row.get("severity") in ("error", "warning")
        and isinstance(row.get("severity"), str)
        and all(isinstance(row.get(key), str) for key in ("code", "path", "message"))
        for row in value
    )


def is_reference_records(value: object) -> TypeGuard[list[ReferenceRecord]]:
    """Prove shape after existing reference validation; retain record/key order."""
    return type(value) is list and all(
        type(row) is dict and all(isinstance(row.get(key), str) for key in ("id", "role"))
        and all(key not in row or isinstance(row[key], str) for key in ("subject", "path", "note"))
        for row in value
    )


class Coverage(TypedDict):
    required: list[str]
    missing: list[str]
    resolved: list[str]
    not_applicable: list[str]
    unknown: list[str]
    by_status: dict[FieldStatus, list[str]]
    derived: NotRequired[dict[str, list[str]]]


class Assessment(TypedDict):
    ok: bool
    issues: list[Issue]
    coverage: Coverage
    coordination_status: CoordinationStatus


class ValidationResult(Assessment):
    capabilities: dict[str, object]
    dimension_coverage: NotRequired[dict[str, object]]


class Section(TypedDict):
    path: str
    label: str
    text: str


class PromptBlock(TypedDict):
    id: str
    label: str
    text: str
    paths: list[str]


class GoalOmission(TypedDict):
    path: Literal["goal"]
    reason: Literal["exact_literal_already_rendered", "superseded_author_correction", "non_current_temporal_phase"]
    value: str
    represented_by: list[str]
    source_span: NotRequired[list[int]]


class GoalProjection(TypedDict):
    omitted: list[GoalOmission]


class CompileResult(Assessment):
    prompt: str | None
    sections: list[Section]
    prompt_blocks: list[PromptBlock]
    scene: SceneSpec | None
    goal_projection: NotRequired[GoalProjection]
    frame_projection: NotRequired[JSONObject]
    director_plan: NotRequired[dict[str, object]]
    # The render service may attach this to the same legacy-style dict.
    # Core compile_scene does not populate it.
    render_preflight: NotRequired[object]


class OperationErrorData(TypedDict):
    ok: Literal[False]
    error: dict[str, object]
    issues: NotRequired[object]
    coverage: NotRequired[object]
    preflight: NotRequired[object]
    audit: NotRequired[object]
    production: NotRequired[object]


class HandoffPolicy(TypedDict):
    delivery: bool
    require_coordination: bool
    layout_control: dict[str, str]


class HandoffReceipt(TypedDict):
    """Stable receipt envelope; flexible domain artifacts remain open."""

    handoff_version: Literal[1, 3]
    ok: bool
    status: Literal["admitted", "blocked"]
    prompt_scope: Literal["draft_preview", "specification_preview", "delivery_admitted", "blocked"]
    coordination_status: object
    prompt: object
    prompt_style: object
    issues: object
    coverage: object
    source_scene_sha256: str
    source_hash_basis: Literal["canonical_input_json_utf8"]
    policy: HandoffPolicy
    aspect_ratio: object
    delivery: object
    refs: object
    reference_bindings: object
    reference_edits: object
    author_constraints: dict[str, object]
    backend_called: Literal[False]
    actual_image: Literal["not_inspected"]
    prompt_projection: NotRequired[object]
    goal_projection: NotRequired[object]
    frame_projection: NotRequired[object]
    director_plan: NotRequired[object]
    render_preflight: NotRequired[object]
    backend_profile_sha256: NotRequired[str]
    error: NotRequired[dict[str, object]]
