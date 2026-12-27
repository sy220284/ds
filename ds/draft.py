"""Scaffold a SceneSpec from a brief; only portrait draft may seed one role ID."""

from __future__ import annotations

from .core.json_values import _nonempty_text as _text

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass
import re
from typing import Any

from .validation.scene_schema import scene_schema
from .core.scene_types import Assessment
from .validation.scene_validation import _PreparedAssessment, _prepare_assessment, _complete_assessment
from .onboarding import brief_help
from .person_defaults import preset_fields

__all__ = ["DraftError", "build_draft"]

_BRIEF_KEYS = {"schema_version", "profile", "detail_level", "goal", "subjects", "fields", "prepare", "refs", "coherence", "production", "provenance"}
_PRIORITY = {
    key: index for index, key in enumerate((
        "subjects", "product", "scene", "appearance", "hair", "clothing", "pose", "action",
        "expression", "gaze", "mouth_expression", "interaction", "composition", "framing", "aspect_ratio",
        "layout", "depth", "occlusion", "light", "palette", "material", "texture", "style",
        "aesthetics", "camera.angle", "camera.lens_mm", "camera.equivalent_focal_mm",
    ))
}


class DraftError(ValueError):
    """A malformed brief or an explicitly authored scene conflict."""

    def __init__(
        self, code: str, message: str, path: str | None = None, *, details: dict | None = None
    ) -> None:
        self.code = code
        self.path = path
        self.details = details
        super().__init__(message)


def _errors(report: Mapping[str, Any]) -> list[dict[str, str]]:
    return [row for row in report.get("issues", ()) if row.get("severity") == "error"]


def _path_key(path: str) -> tuple[int, str]:
    attr = path.rsplit(".", 1)[-1] if path.startswith(("subjects.", "character.")) else path
    return _PRIORITY.get(attr, len(_PRIORITY)), path


def _label(path: str, schema: dict) -> str:
    if path == "subjects":
        return "人物主体"
    if path.startswith("subjects.") and path.count(".") == 2:
        _, subject, attr = path.split(".")
        return f"主体 {subject} · {schema['subject_attributes'].get(attr, attr)}"
    if path.startswith("character.") and path.count(".") == 1:
        attr = path.split(".")[-1]
        return f"主体 · {schema['subject_attributes'].get(attr, attr)}"
    return schema["dimensions"].get(path, path)


def _allow_na(path: str, schema: dict, profile: str) -> bool:
    required = schema["required"]
    if path.startswith(("subjects.", "character.")):
        return path.rsplit(".", 1)[-1] in required["each_declared_subject_or_not_applicable"]
    if profile == "product" and path in {"product", *required.get("product_with_value", [])}:
        return False
    return path in required["all_profiles"]["or_not_applicable"]


def _draft_dimensions(scene: dict, coverage: dict) -> dict:
    from .unified_mode import dimension_coverage
    return dimension_coverage(scene, coverage["required"], coverage["missing"])


@dataclass
class _DraftScaffold:
    scene: dict[str, Any]
    schema: dict[str, Any]
    prepared: _PreparedAssessment
    editable: Assessment
    prepare: list[str]
    scaffolded: set[str]


def _build_draft_scene(brief: Any, *, _historical: bool = False) -> _DraftScaffold:
    """Build and check the editable scene once, independently of report views."""
    schema = scene_schema()
    if type(brief) is not dict:
        raise DraftError("draft_invalid_brief", "简报须为 JSON 对象；运行 ds start 查看填写路径。", "brief", details=brief_help())
    extra = set(brief) - _BRIEF_KEYS
    if extra:
        key = min(extra, key=repr)
        raise DraftError("draft_unknown_key", f"未知简报字段：{key!r}。使用 profile/goal/subjects/fields；运行 ds start 查看示例。", "brief", details=brief_help())
    if "schema_version" in brief and (
        type(brief["schema_version"]) is not int or brief["schema_version"] != schema["schema_version"]
    ):
        raise DraftError("draft_invalid_brief", "只支持场景规格版本 1。", "schema_version")
    goal, profile = brief.get("goal"), brief.get("profile")
    if not _text(goal):
        raise DraftError("draft_invalid_brief", "填写非空画面目标 goal。", "goal", details=brief_help())
    if type(profile) is not str or profile not in schema["profiles"]:
        raise DraftError("draft_invalid_brief", "profile 选择 portrait、scene 或 product。", "profile", details=brief_help())
    fields = brief.get("fields", {})
    if type(fields) is not dict:
        raise DraftError("draft_invalid_brief", "fields 须为点路径到完整字段记录的对象。", "fields", details=brief_help())
    scene = {
        "schema_version": schema["schema_version"], "goal": goal, "profile": profile,
        "fields": deepcopy(fields),
    }
    if "provenance" in brief:
        scene["provenance"] = deepcopy(brief["provenance"])
    from .unified_mode import draft_mode
    level = draft_mode(brief, historical=_historical)
    if "detail_level" in brief or level != "professional":
        scene["detail_level"] = level
    if "refs" in brief:
        scene["refs"] = deepcopy(brief["refs"])
    if "coherence" in brief:
        if "coherence" not in schema["top_level_keys"]:
            raise DraftError("draft_unsupported_coherence", "当前编译器不识别 coherence。", "coherence")
        scene["coherence"] = deepcopy(brief["coherence"])
    if "production" in brief:
        scene["production"] = deepcopy(brief["production"])

    subject_pattern = re.compile(schema["subject_path_pattern"])
    alias_pattern = re.compile(schema["single_subject_alias_pattern"])
    authored_ids = {
        match[1] for path in fields if type(path) is str and (match := subject_pattern.fullmatch(path))
    }
    aliases = any(type(path) is str and alias_pattern.fullmatch(path) for path in fields)
    declared = brief.get("subjects", [])
    if type(declared) is not list or any(
        type(name) is not str or not subject_pattern.fullmatch(f"subjects.{name}.appearance")
        for name in declared
    ) or len(set(declared)) != len(declared):
        raise DraftError("draft_invalid_subjects", "subjects 须为无重复的小写主体 ID 数组。", "subjects")
    if "subjects" in brief and (aliases or not authored_ids <= set(declared)):
        raise DraftError(
            "draft_subject_conflict", "字段只能使用已声明的主体 ID，不能与 character 别名混用。", "subjects",
        )
    if "subjects" not in brief and not authored_ids and not aliases:
        declared = schema["draft_subject_defaults"][profile]
    subject_ids = set(declared) | authored_ids

    prepare = brief.get("prepare", [])
    if type(prepare) is not list or any(type(path) is not str for path in prepare) or len(set(prepare)) != len(prepare):
        raise DraftError("draft_invalid_prepare", "prepare 须为无重复的字段路径数组。", "prepare")
    for path in prepare:
        if path in schema["dimensions"]:
            continue
        member = subject_pattern.fullmatch(path)
        alias = alias_pattern.fullmatch(path)
        if (member and member[1] in subject_ids) or (alias and aliases):
            continue
        if member or alias:
            raise DraftError("draft_subject_conflict", "先声明主体，再为它准备字段。", path)
        raise DraftError("draft_invalid_prepare", "编译器不识别所选字段路径。", path)

    pending = scene["fields"]
    scaffolded: set[str] = set()

    def scaffold(path: str) -> None:
        if path not in pending and path != "subjects":
            pending[path] = {"status": "unknown", "value": None}
            scaffolded.add(path)

    for path in prepare:
        scaffold(path)
    prefixes = [f"subjects.{name}." for name in subject_ids] + (["character."] if aliases else [])
    pending.update(preset_fields(pending, prefixes, scene))
    for name in declared:
        scaffold(f"subjects.{name}.appearance")
    if profile == "product":
        scaffold("product")
    prepared = _prepare_assessment(scene)
    pre_scaffold_count = len(pending)
    for path in sorted(prepared.requirements):
        scaffold(path)
    if len(pending) != pre_scaffold_count:
        # A new authored/scaffold field set must receive a fresh preparation.
        prepared = _prepare_assessment(scene)

    editable, _ = _complete_assessment(scene, prepared, False)
    if not editable["ok"]:
        raise DraftError(
            "draft_invalid_scene", "简报填写的场景数据存在冲突或格式错误；请修正原值。",
            details={"issues": _errors(editable), "coverage": editable["coverage"]},
        )
    return _DraftScaffold(scene, schema, prepared, editable, prepare, scaffolded)


def build_draft(
    brief: Any,
    *,
    delivery_validator: Callable[[dict[str, Any]], Mapping[str, Any]] | None = None,
    _historical: bool = False,
) -> dict[str, Any]:
    """Build an editable SceneSpec and a readiness list from a structured brief.

    Required but unsupplied values and explicitly prepared optional paths are
    unknown. A provided delivery validator may impose stricter readiness rules;
    normal compiler validation remains the authority for editable scene shape.
    """
    draft = _build_draft_scene(brief, _historical=_historical)
    scene, schema, editable = draft.scene, draft.schema, draft.editable
    pending, profile, level = scene["fields"], scene["profile"], scene.get("detail_level", "professional")
    prepare, scaffolded = draft.prepare, draft.scaffolded
    review = (delivery_validator(scene) if delivery_validator is not None
              else _complete_assessment(scene, draft.prepared, True)[0])
    review_coverage = review.get("coverage") or {}
    coverage = deepcopy(editable["coverage"])
    required = set(coverage["required"]) | set(review_coverage.get("required", ()))
    missing = set(coverage["missing"]) | set(review_coverage.get("missing", ()))
    if profile == "product":
        required.add("product")
        if pending["product"]["status"] not in schema["field_entry"]["active_statuses"]:
            missing.add("product")
    coverage["required"] = sorted(required)
    coverage["missing"] = sorted(missing)

    actions = []
    unresolved = _errors(review)
    product_identity_issue = next((
        issue for issue in unresolved
        if issue["path"] == "product" and issue["code"] == "DELIVERY_PRODUCT_IDENTITY_REQUIRED"
    ), None) if "product" in missing else None
    for path in sorted(missing, key=_path_key):
        allow_na = _allow_na(path, schema, profile)
        if path == "subjects":
            action, message = "declare_subjects", "先声明至少一位人物的稳定 ID，再写人物字段。"
        elif allow_na:
            action, message = "fill_or_mark_not_applicable", "填写画面值；确实无关时，标为不适用。"
        else:
            action, message = "fill", "填写拍到或明确设计的画面值。"
        item = {
            "path": path, "label": _label(path, schema), "action": action,
            "required": True, "message": message,
        }
        if path == "product" and product_identity_issue is not None:
            # Filling the missing value also resolves the delivery diagnostic.
            item.update(message=product_identity_issue["message"], code=product_identity_issue["code"])
        actions.append(item)
    for issue in unresolved:
        path = issue["path"]
        if issue is product_identity_issue or (
            path in missing and issue["code"] in {"MISSING_REQUIRED", "REQUIRED_NOT_APPLICABLE"}
        ):
            continue
        actions.append({
            "path": path, "label": _label(path, schema), "action": "resolve_issue",
            "required": True, "message": issue["message"], "code": issue["code"],
        })
    for issue in review["issues"]:
        if issue["severity"] == "warning" and issue["code"].startswith("HARMONY_"):
            actions.append({"path": issue["path"], "label": "整体协调性", "action": "review_coordination",
                            "required": False, "message": issue["message"], "code": issue["code"]})
    blocking_paths = {item["path"] for item in actions}
    for path in sorted(set(prepare) - blocking_paths, key=_path_key):
        if pending[path]["status"] == "unknown":
            actions.append({
                "path": path, "label": _label(path, schema), "action": "fill_optional",
                "required": False, "message": "需要用到这个维度时再填写。",
            })
    return {
        "scene": scene, "ready": bool(review["ok"]) and not missing,
        "readiness": "delivery" if delivery_validator is not None else "strict",
        "coordination_status": review.get("coordination_status", editable["coordination_status"]),
        "next": actions, "coverage": coverage, "scaffolded": sorted(scaffolded, key=_path_key),
        **({"dimension_coverage": _draft_dimensions(scene, coverage)} if level == "unified" else {}),
    }
