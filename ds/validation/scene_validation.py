"""Normalize and validate SceneSpec; keep operation-boundary diagnostics."""
from __future__ import annotations

from typing import Any
from dataclasses import dataclass

from ..core.domain_errors import OperationError
from ..facial_controls import face_value_problem
from ..wardrobe_controls import garment_palette_problem
from ..person_defaults import discard_default_hair, preset_fields
from ..relations import has_structured_gaze as _has_structured_gaze
from ..core.json_values import JSONValue, _clone_json, _is_text, _meaningful, _sorted_keys
from ..core.scene_types import (
    Assessment, Coverage, FieldRecord, FixedField, InactiveField, Issue,
    SceneFields, SceneSpec, Severity, ValidationResult, VariableField,
    is_issue_records, is_reference_records,
)

from ..core.scene_contract import (
    FACE_MOTION_AXES, _ALIAS_RE, _ASPECT_MAX_RATIO, _ASPECT_MAX_SIDE,
    _ASPECT_RE, _BASE_REQUIRED, _CORE_REQUIRED, _ENTRY_KEYS,
    _REF_ROLES, _REQUIRED_SUBJECT_ATTRS, _STATUSES, _SUBJECT_RE, _TOP_KEYS,
    _TYPED_CAMERA_PATHS, _active, _known_path, is_field_status, is_profile, is_detail_level,
)


# Domain validators still return open dictionaries with heterogeneous extras.
# Prove the required Issue header once at the assessment boundary.
type LegacyIssues = list[Issue | dict[str, Any]]


def checked_scene[T](scene: T, command: str, *,
                     candidate_index: int | None = None,
                     defer_angle_intent: bool = False,
                     defer_linked_context: bool = False) -> T:
    validation = validate_scene(scene, strict=False)
    errors = [item for item in validation["issues"] if item["severity"] == "error"]
    from ..linked_method_contract import LINKED_REVIEW_CODES
    remaining = [item for item in errors
                 if not (defer_angle_intent and item["code"] == "OPTICS_ANGLE_INTENT_CONFLICT")
                 and not (defer_linked_context and item["code"] in LINKED_REVIEW_CODES)]
    if not validation["ok"] and remaining:
        output = command if candidate_index is None else f"{command} candidate {candidate_index}"
        error = OperationError("invalid_scene_output", f"{output} would return an invalid scene")
        if candidate_index is not None:
            error.data["error"]["candidate_index"] = candidate_index
        error.data["issues"] = validation["issues"]
        error.data["coverage"] = validation["coverage"]
        raise error
    return scene


def _issue(code: str, path: str, message: str, *, severity: Severity = "error") -> Issue:
    return {"severity": severity, "code": code, "path": path, "message": message}


def _reference_metadata(raw: object, issues: LegacyIssues) -> list[JSONValue] | None:
    if type(raw) is not list:
        issues.append(_issue("INVALID_REFS", "refs", "refs 须为引用记录数组。"))
        return None
    try:
        refs = _clone_json(raw)
    except ValueError as error:
        issues.append(_issue("INVALID_REFS", "refs", str(error)))
        return None

    assert type(refs) is list  # Cloning a JSON array preserves its type.
    seen: set[str] = set()
    for index, record in enumerate(refs):
        path = f"refs[{index}]"
        if type(record) is not dict:
            issues.append(_issue("INVALID_REFS", path, "引用须为含 id、role 的对象。"))
            continue
        identity = record.get("id")
        role = record.get("role")
        if not _is_text(identity) or not identity or identity.strip() != identity:
            issues.append(_issue("INVALID_REFS", path, "引用 id 须为非空字符串，且首尾无空格。"))
        elif identity in seen:
            issues.append(_issue("INVALID_REFS", path, "引用 id 不得重复。"))
        else:
            seen.add(identity)
        if type(role) is not str or role not in _REF_ROLES:
            issues.append(_issue("INVALID_REFS", path, f"引用 role 须为 {', '.join(_REF_ROLES)}。"))
        if any(key not in ("id", "role", "subject", "path", "note") for key in record):
            issues.append(_issue("INVALID_REFS", path, "引用只支持 id、role、subject、path、note。"))
        for key in ("subject", "path", "note"):
            if key in record and not _is_text(record[key]):
                issues.append(_issue("INVALID_REFS", path, f"引用的 {key} 须为 UTF-8 字符串。"))
    return refs


def _field_entry(path: str, raw: object, issues: LegacyIssues) -> FieldRecord | None:
    if type(raw) is not dict:
        issues.append(_issue("INVALID_FIELD", path, "字段须为含 status 和 value 的对象。"))
        return None

    keys = _sorted_keys(raw)
    if len(keys) != len(raw) or any(key not in _ENTRY_KEYS for key in keys):
        issues.append(_issue("INVALID_FIELD", path, "字段只支持 value、status、source、locked。"))
        return None
    status = raw.get("status")
    if not is_field_status(status):
        issues.append(_issue("INVALID_STATUS", path, f"status 须为 {', '.join(_STATUSES)}。"))
        return None
    source: str | None = None
    if "source" in raw:
        source_value = raw["source"]
        if not _is_text(source_value) or not source_value.strip():
            issues.append(_issue("INVALID_SOURCE", path, "source 须为非空 UTF-8 字符串。"))
            return None
        source = source_value
    locked: bool | None = None
    if "locked" in raw:
        locked_value = raw["locked"]
        if type(locked_value) is not bool:
            issues.append(_issue("INVALID_LOCK", path, "locked 须为布尔值。"))
            return None
        locked = locked_value
    if locked and status not in ("specified", "inherited"):
        issues.append(_issue("LOCK_CONFLICT", path, "仅有具体值的指定或继承字段可以锁定。"))
        return None

    raw_value: object = raw.get("value")
    if status == "unknown" or status == "not_applicable":
        if raw_value is not None:
            issues.append(_issue("STATUS_VALUE_CONFLICT", path, "未决定或不适用状态不得携带画面值。"))
            return None
        inactive: InactiveField = {"value": None, "status": status}
        if source is not None:
            inactive["source"] = source
        if locked is not None:
            inactive["locked"] = False
        return inactive

    try:
        value = _clone_json(raw_value)
    except ValueError as error:
        issues.append(_issue("INVALID_VALUE", path, str(error)))
        return None
    subject_path = _SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path)
    if subject_path and (problem := face_value_problem(path.rsplit(".", 1)[1], value)):
        issues.append(_issue("FACE_INVALID_VALUE", path, problem))
        return None
    if subject_path and path.endswith(".physiology"):
        from ..physiology import physiology_value_problem

        if problem := physiology_value_problem(value):
            issues.append(_issue("PHYSIOLOGY_INVALID_VALUE", path, problem))
            return None
    if value is None or not _meaningful(value):
        issues.append(_issue("EMPTY_VALUE", path, "有效状态需要非空画面值；待定请用 unknown。"))
        return None
    if path == "scene" and (type(value) not in (str, list, dict)
                            or (type(value) is list and any(not _is_text(v) or not v.strip() for v in value))):
        issues.append(_issue("INVALID_VALUE", path, "场景须为可见场景文字、文字数组或含场景描述/controls 的对象；不能用裸数字或数字数组代替。"))
        return None
    if path == "scene" and type(value) is dict and "description" in value:
        desc = value["description"]
        if not ((_is_text(desc) and desc.strip()) or
                (type(desc) is list and desc and all(_is_text(v) and v.strip() for v in desc))):
            issues.append(_issue("INVALID_VALUE", "scene.description", "场景 description 须为非空可见文字或文字数组。"))
            return None
    if subject_path and path.endswith(".garment_palette") and (problem := garment_palette_problem(value)):
        issues.append(_issue("GARMENT_PALETTE_VALUE", path, problem))
        return None
    if path in ("camera.lens_mm", "camera.equivalent_focal_mm", "camera.aperture"):
        if (type(value) is not int and type(value) is not float) or value <= 0:
            issues.append(_issue("INVALID_VALUE", path, "焦距、光圈数值须为正数。"))
            return None
    if path == "aspect_ratio" and (type(value) is not str or not _ASPECT_RE.fullmatch(value)):
        issues.append(_issue("INVALID_ASPECT_RATIO", path, "填两个正整数，以冒号分隔，例如 3:2。"))
        return None
    if path == "aspect_ratio":
        assert isinstance(value, str)  # The exact-type check above established this.
        # 格式合法仍须数值合理：拦 99999:1 这类格式对、数值荒谬的透传。
        w, h = (int(part) for part in value.split(":"))
        if max(w, h) > _ASPECT_MAX_SIDE or max(w, h) / min(w, h) > _ASPECT_MAX_RATIO:
            issues.append(_issue(
                "INVALID_ASPECT_RATIO", path,
                f"画幅每边至多 {_ASPECT_MAX_SIDE}，宽高比至多 {_ASPECT_MAX_RATIO}:1；请填真实输出需求。"))
            return None

    if status == "variable":
        variable: VariableField = {"value": value, "status": status}
        if source is not None:
            variable["source"] = source
        if locked is not None:
            variable["locked"] = False
        return variable
    fixed: FixedField = {"value": value, "status": status}
    if source is not None:
        fixed["source"] = source
    if locked is not None:
        fixed["locked"] = locked
    return fixed


def _identifiers(value: Any, key: str, path: str, issues: LegacyIssues) -> set[str]:
    if type(value) is not list or any(type(item) is not str or not item.strip() for item in value):
        issues.append(_issue("INVALID_RELATION", path, f"{key} 须为非空标识组成的数组。"))
        return set()
    if len(set(value)) != len(value):
        issues.append(_issue("INVALID_RELATION", path, f"{key} 不得重复。"))
    return set(value)


def _check_relations(fields: dict, subject_ids: set[str], issues: LegacyIssues) -> None:
    common = fields.get("interaction")
    common_na = common is not None and common["status"] == "not_applicable"
    for path, entry in fields.items():
        if not _active(entry):
            continue
        subject = _SUBJECT_RE.fullmatch(path)
        alias = _ALIAS_RE.fullmatch(path)
        local_interaction = (
            (subject and subject[2] == "interaction") or (alias and alias[1] == "interaction")
        )
        if common_na and local_interaction:
            issues.append(_issue("INTERACTION_CONFLICT", path, "全局交互标为不适用，但主体写有交互。"))
        value = entry["value"]
        if type(value) is not dict:
            continue

        if (path == "interaction" or local_interaction) and "participants" in value:
            named = _identifiers(value["participants"], "participants", path, issues)
            if not any(_meaningful(item) for key, item in value.items() if key != "participants"):
                issues.append(_issue("MISSING_VISIBLE_RELATION", path, "列出主体时，也要说明可见的动作或关系。"))
            unknown = sorted(named - subject_ids)
            if unknown:
                issues.append(_issue("UNDECLARED_SUBJECT", path, f"交互引用了未声明的主体：{', '.join(unknown)}。"))
            elif path == "interaction" and len(named) < 2:
                issues.append(_issue("INVALID_RELATION", path, "全局交互的 participants 至少列两个主体。"))
            elif local_interaction and (subject[1] if subject else "main") not in named:
                issues.append(_issue("INVALID_RELATION", path, "主体交互的 participants 须包含该主体。"))

        if path == "framing":
            visible = _identifiers(value["visible"], "visible", path, issues) if "visible" in value else set()
            excluded = _identifiers(value["excluded"], "excluded", path, issues) if "excluded" in value else set()
            if visible & excluded:
                issues.append(_issue("FRAMING_CONFLICT", path, f"入画和出画要求冲突：{', '.join(sorted(visible & excluded))}。"))

        if path == "continuity":
            fixed = _identifiers(value["locked_fields"], "locked_fields", path, issues) if "locked_fields" in value else set()
            varied = _identifiers(value["varied_fields"], "varied_fields", path, issues) if "varied_fields" in value else set()
            undefined = sorted((fixed | varied) - fields.keys())
            if undefined:
                issues.append(_issue("UNDECLARED_FIELD", path, f"连续性引用了未定义的字段：{', '.join(undefined)}。"))
            actual_locks = {key for key, field in fields.items() if field.get("locked", False)}
            lock_mismatch = sorted((fixed & fields.keys()) - actual_locks)
            if lock_mismatch:
                issues.append(_issue(
                    "CONTINUITY_LOCK_MISMATCH", path,
                    f"连续性写为固定，但字段记录未设 locked=true：{', '.join(lock_mismatch)}。",
                ))
            conflicting = (fixed | actual_locks) & varied
            if conflicting:
                issues.append(_issue(
                    "CONTINUITY_CONFLICT", path,
                    f"固定字段与变化字段冲突：{', '.join(sorted(conflicting))}。",
                ))
            variation_mismatch = sorted(
                key for key in (varied & fields.keys()) - conflicting
                if fields[key]["status"] != "variable"
            )
            if variation_mismatch:
                issues.append(_issue(
                    "CONTINUITY_VARIATION_MISMATCH", path,
                    f"连续性写为变化，但字段记录未设 status=variable：{', '.join(variation_mismatch)}。",
                ))


def _requirements(profile: str, fields: dict, members: set[str], aliased: bool, detail_level: str = "professional") -> dict[str, bool]:
    from ..scene_context import nonphotographic_medium
    core = detail_level in ("core", "unified")
    required = dict(_CORE_REQUIRED if core else _BASE_REQUIRED)
    # A declared equivalent viewing angle is sufficient for a visual design;
    # equipment-specific actual focal length is optional and never manufactured.
    if _active(fields.get("camera.equivalent_focal_mm")):
        required.pop("camera.lens_mm", None)
    if nonphotographic_medium(fields):
        required.pop("camera.lens_mm", None)
        required.pop("camera.angle", None)
    from ..global_scene_controls import effective_projection_model
    if effective_projection_model(fields) in ("orthographic", "oblique"):
        # A strict parallel view is not defined by a physical focal length.
        required.pop("camera.lens_mm", None)
    if profile == "product":
        if core:
            required["product"] = False
        else:
            required.update(material=False, texture=False)
    if profile == "portrait" and not (members or aliased):
        required["subjects"] = False
    prefixes = [f"subjects.{key}." for key in sorted(members)]
    if aliased:
        prefixes.append("character.")
    from ..global_layout_controls import layout_gaze_actor_ids

    layout_gaze = layout_gaze_actor_ids(fields)
    for prefix in prefixes:
        actor = "main" if prefix == "character." else prefix.split(".")[1]
        for attr, allow_na in _REQUIRED_SUBJECT_ATTRS.items():
            if core and attr != "appearance":
                continue
            if attr == "hair" and prefix + attr not in fields and any(
                _active(fields.get(prefix + axis)) for axis in ("hair_style", "hair_topology")
            ):
                continue
            if attr == "gaze" and prefix + attr not in fields and actor in layout_gaze:
                continue
            if attr == "expression" and prefix + attr not in fields and any(
                _active(fields.get(prefix + axis)) for axis in FACE_MOTION_AXES
            ):
                continue  # An authored facial channel can replace a redundant general description.
            required[prefix + attr] = allow_na
    if len(members) > 1:
        common = fields.get("interaction")
        if not all(
            (item := fields.get(f"subjects.{key}.interaction")) is not None
            and item["status"] != "unknown"
            for key in members
        ):
            required["interaction"] = True
        if common is not None and _active(common) and type(common["value"]) is dict:
            participants = common["value"].get("participants")
            if type(participants) is list and all(type(item) is str for item in participants):
                for key in members - set(participants):
                    required[f"subjects.{key}.interaction"] = True
    return required


@dataclass
class _PreparedAssessment:
    """One normalized input and the rules common to all admission policies.

    The later policy checks still run independently: strict rejection can
    short-circuit a guard that must run for an editable baseline scene.
    """
    issues: LegacyIssues
    fields: SceneFields
    requirements: dict[str, bool]
    shape_ok: bool
    refs: list[JSONValue] | None
    production: JSONValue
    aliases: bool
    checked_scene: dict[str, Any] | None


def _prepare_assessment(scene: object) -> _PreparedAssessment:
    from ..global_layout_controls import validate_global_layout
    from ..global_look_controls import split_look_controls, validate_global_look
    from ..global_scene_controls import validate_global_scene

    issues: LegacyIssues = []
    fields: SceneFields = {}
    requirements: dict[str, bool] = {}
    shape_ok = False
    refs = None
    production = None
    aliases = False
    checked_scene: dict[str, Any] | None = None

    if type(scene) is not dict:
        issues.append(_issue("INVALID_SCENE", "$", "场景规格须为 JSON 对象。"))
    else:
        keys = _sorted_keys(scene)
        for key in keys:
            if key not in _TOP_KEYS:
                issues.append(_issue("UNKNOWN_KEY", key, "不支持的顶层字段。"))
        if len(keys) != len(scene):
            issues.append(_issue("INVALID_SCENE", "$", "顶层键须为有效的 UTF-8 字符串。"))
        if type(scene.get("schema_version")) is not int or scene["schema_version"] != 1:
            issues.append(_issue("SCHEMA_VERSION", "schema_version", "仅支持整数版本 1。"))
        goal = scene.get("goal")
        if not _is_text(goal) or not goal.strip():
            issues.append(_issue("INVALID_GOAL", "goal", "需要非空 UTF-8 画面目标。"))
        from ..scene_context import provenance_issues
        issues.extend(provenance_issues(scene))
        detail_level = scene.get("detail_level", "professional")
        if detail_level not in ("core", "professional", "unified"):
            issues.append(_issue("INVALID_DETAIL_LEVEL", "detail_level", "detail_level 须为 unified，或历史 core / professional。"))
        profile = scene.get("profile")
        if not is_profile(profile):
            issues.append(_issue("INVALID_PROFILE", "profile", "profile 须为 portrait、scene 或 product。"))
        if "refs" in scene:
            refs = _reference_metadata(scene["refs"], issues)
        raw_fields = scene.get("fields")
        if type(raw_fields) is not dict:
            issues.append(_issue("INVALID_FIELDS", "fields", "fields 须为按照字段路径索引的对象。"))
        else:
            paths = _sorted_keys(raw_fields)
            if len(paths) != len(raw_fields):
                issues.append(_issue("INVALID_FIELD_PATH", "fields", "路径须为有效的 UTF-8 字符串。"))
            subject_ids: set[str] = set()
            aliases = False
            for path in paths:
                if not _known_path(path):
                    issues.append(_issue("UNKNOWN_PATH", path, "不支持的字段路径；请查阅场景规格。"))
                    continue
                match = _SUBJECT_RE.fullmatch(path)
                if match:
                    subject_ids.add(match[1])
                elif _ALIAS_RE.fullmatch(path):
                    aliases = True
                normalized = _field_entry(path, raw_fields[path], issues)
                if normalized is not None:
                    fields[path] = normalized
            if aliases and subject_ids:
                issues.append(_issue("AMBIGUOUS_SUBJECT", "character", "单主体别名不得与 subjects.<id> 字段混用。"))
            if not issues:
                prefixes = [f"subjects.{name}." for name in subject_ids] + (["character."] if aliases else [])
                discard_default_hair(fields, scene)
                fields.update(preset_fields(fields, prefixes, scene))
            shape_ok = not issues
            requirements = _requirements(profile, fields, subject_ids, aliases, detail_level) if is_profile(profile) else {}
            if shape_ok and detail_level == "unified":
                from ..person_defaults import reference_identity_axes
                from ..frame_visibility import field_frame_visible
                for owner, axes in reference_identity_axes(scene).items():
                    if owner not in subject_ids and not (aliases and owner == "main"):
                        continue
                    prefix = "character." if aliases and owner == "main" else f"subjects.{owner}."
                    if ("hair" in axes and field_frame_visible({**scene, "fields": fields}, prefix+"hair")
                            and not any(_active(fields.get(prefix+axis)) and
                                        fields[prefix+axis].get("source") != "default:atlas-quality-v1"
                                        for axis in ("hair_style", "hair_topology"))):
                        requirements[prefix+"hair"] = True
            declared_subject_ids = subject_ids | ({"main"} if aliases else set())
            _check_relations(fields, declared_subject_ids, issues)
            if any(_active(fields.get(key)) for key in (*_TYPED_CAMERA_PATHS, "camera.lens_mm", "camera.aperture")):
                from ..optics import validate_camera

                issues.extend(validate_camera(fields))
            from ..linked_method_contract import linked_method_issues
            issues.extend(linked_method_issues(fields))
            light = fields.get("light")
            if light is not None and _active(light) and type(light["value"]) is dict and "lights" in light["value"]:
                from ..lighting import validate_light

                issues.extend(validate_light(split_look_controls("light", light["value"])[0], subject_ids=declared_subject_ids))
            layout = fields.get("layout")
            if layout is not None and _active(layout):
                from ..layout import validate_layout

                issues.extend(validate_layout(layout["value"], subject_ids=declared_subject_ids))
            if _has_structured_gaze(fields):
                from ..relations import check_gaze_relations, gaze_object_labels, gaze_object_display_labels, gaze_object_aliases

                issues.extend(check_gaze_relations(fields, declared_subject_ids, gaze_object_labels(scene), gaze_object_display_labels(scene), gaze_object_aliases(scene)))
                from ..method_parameter_receipts import KEY, valid_method_parameter_receipts, valid_gaze_parameter_binding
                receipts = scene.get("provenance", {}).get(KEY) if isinstance(scene.get("provenance"), dict) else None
                if valid_method_parameter_receipts(receipts):
                    for path, receipt in receipts.items():
                        if (path.endswith(".gaze") and receipt["method_id"] == "atl-22-06af02aa0b17"
                                and isinstance(receipt["parameters"].get("target"), str)
                                and receipt["parameters"]["target"].startswith("object:")
                                and path in fields and fields[path].get("source") == "method:" + receipt["method_id"]
                                and not valid_gaze_parameter_binding(scene, path, receipt)):
                            issues.append(_issue("STALE_GAZE_BINDING", path, "视线方法的物件引用或描述已改变；请重新明确选择并应用该方法。"))


            from ..coherence import validate_coherence

            if "coherence" in scene and scene["coherence"] is None:
                issues.append(_issue("COHERENCE_INVALID_POLICY", "coherence", "风格基准须为对象。"))
            issues.extend(validate_coherence(fields, scene.get("coherence")))
            checked_scene = {"profile": profile, "fields": fields, "refs": refs or [], "goal": scene.get("goal")}
            if "coherence" in scene:
                checked_scene["coherence"] = scene["coherence"]
            if "production" in scene:
                from ..production import validate_production

                try:
                    production = _clone_json(scene["production"])
                    checked_scene["production"] = production
                except ValueError:
                    issues.append(_issue("INVALID_PRODUCTION", "production", "制作规格需要有效的 JSON。"))
                else:
                    issues.extend(validate_production(checked_scene))
            else:
                from ..action_stages import validate_action_stages
                from ..delivery_contract import validate_delivery_manifest

                issues.extend(validate_action_stages(checked_scene))
                issues.extend(validate_delivery_manifest(checked_scene))
            from ..spatial_perception import validate_selected_methods
            issues.extend(validate_selected_methods(fields))
            issues.extend(validate_global_scene(fields, subject_ids=declared_subject_ids))
            issues.extend(validate_global_look(fields, scene={**checked_scene, "goal": scene.get("goal")}))
            from ..palette_relations import palette_relation_issues
            issues.extend(palette_relation_issues(checked_scene))
            from ..camera_look import validate_camera_look
            issues.extend(validate_camera_look(checked_scene))
            issues.extend(validate_global_layout(checked_scene))
    return _PreparedAssessment(issues, fields, requirements, shape_ok, refs, production, aliases, checked_scene)


def _complete_assessment(scene: object, prepared: _PreparedAssessment, strict: bool,
                         delivery: bool = False, *, _draft_intent_preview: bool = False) -> tuple[Assessment, SceneSpec | None]:
    issues = list(prepared.issues)
    fields, requirements = prepared.fields, prepared.requirements
    shape_ok, refs, production, aliases = prepared.shape_ok, prepared.refs, prepared.production, prepared.aliases
    if prepared.checked_scene is not None:
        # Delivery can replace its reference list; it cannot affect the
        # baseline checked scene or normalized authored reference records.
        assert type(scene) is dict
        checked_scene = dict(prepared.checked_scene)
        from ..readiness import validate_readiness, validate_spatial_contract
        if not any(i["severity"] == "error" for i in issues):
            from ..global_layout_controls import frame_fit_issues
            from ..scene_templates import guide_issues
            # Permit editing a source frame before cropping; never export an invalid fit.
            composition_entry = fields.get("composition")
            composition = composition_entry["value"] if composition_entry is not None else None
            if strict or delivery or (isinstance(composition, dict) and "plan" in composition):
                issues.extend(frame_fit_issues(checked_scene))
            issues.extend(guide_issues(checked_scene))
        from ..composition_plan import validate_composition_plan
        issues.extend(validate_composition_plan(checked_scene))
        from ..frame_visibility import validate_frame_visibility

        visibility_issues = validate_frame_visibility(checked_scene)
        issues.extend(visibility_issues)
        if not any(row["severity"] == "error" for row in issues):
            from ..figure_scale import figure_scope_conflicts
            issues.extend(figure_scope_conflicts({**checked_scene, "goal": scene.get("goal")}))
            from ..atlas_scene_plan import validate_atlas_scene_plan
            issues.extend(validate_atlas_scene_plan({**checked_scene, "goal": scene.get("goal")}))
        if not visibility_issues:
            from ..catalog_semantic_guards import validate_catalog_semantics

            issues.extend(validate_catalog_semantics({**checked_scene, "goal": scene.get("goal")}, strict=strict or delivery))
            from ..directions import direction_format_issues
            issues.extend(direction_format_issues(checked_scene))
        # Final author controls carry exact source spans and concrete
        # field-related paths. Give their diagnostic precedence, while
        # the general vocabulary/asset gate still runs for otherwise
        # admissible strict scenes and all non-strict mutations.
        # The exact global shot axes are already normalized. Their
        # contradictions must not hide the author-source diagnostic:
        # changing one of two current values may still violate the goal.
        # Other structural/visibility errors continue to short-circuit.
        source_diagnostic_safe_errors = {"FRAME_DISTANCE_CONFLICT", "FRAME_SHOT_SCALE_CONFLICT", "SHOT_AUTO_EFFECT_FACT_CONFLICT"}
        if (strict or delivery) and not any(
                row["severity"] == "error" and row["code"] not in source_diagnostic_safe_errors for row in issues):
            from ..goal_semantics import goal_literal_issues
            issues.extend(goal_literal_issues({**checked_scene, "goal": scene["goal"]}))
        if not any(row["severity"] == "error" for row in issues):
            from ..semantic_vocabulary import vocabulary_scene_issues
            issues.extend(vocabulary_scene_issues({**checked_scene, "goal": scene.get("goal")}))
        if not any(row["severity"] == "error" for row in issues):
            from ..frame_coordination import validate_frame_coordination
            issues.extend(validate_frame_coordination({**checked_scene, "goal": scene.get("goal")}))

        from ..single_frame_method_contract import single_frame_method_issues
        for method_issue in single_frame_method_issues(checked_scene):
            # A concrete crop contradiction may already have a more precise
            # author/typed diagnostic. Keep that path and enrich its method
            # evidence instead of reporting a second competing diagnosis.
            same = next((row for row in issues if row["code"] == method_issue["code"]
                         and row["path"] == method_issue["path"]), None)
            if same is not None and method_issue["code"] == "FRAME_SHOT_SCALE_CONFLICT":
                same["method_ids"] = method_issue["method_ids"]
            else:
                issues.append(method_issue)
        from ..default_visual_vetoes import exact_default_conflicts
        issues.extend(exact_default_conflicts({**checked_scene, "goal": scene.get("goal")}))
        from ..wardrobe_facts import wardrobe_material_issues
        issues.extend(wardrobe_material_issues({**checked_scene, "goal": scene.get("goal")}))
        from ..face_guards import validate_face_guards

        issues.extend(validate_face_guards(fields, production))
        if delivery:
            if "production" in checked_scene:
                from ..production import references_for_delivery

                checked_scene["refs"] = references_for_delivery(checked_scene)
            issues.extend(validate_readiness(checked_scene))
        else:
            issues.extend(validate_spatial_contract(fields))


    derived: dict[str, list[str]] = {}
    if shape_ok and not any(row["severity"] == "error" for row in issues):
        from ..wardrobe_facts import wardrobe_coverage
        derived = wardrobe_coverage(scene)
        from ..identity_contract import _cast, _detail
        for actor, cast in _cast(scene).items():
            prefix = "character." if aliases and actor == "main" else f"subjects.{actor}."
            if isinstance(cast, dict):
                if any(_detail(cast.get(axis)) for axis in ("face", "body")):
                    derived[prefix+"appearance"] = [f"production.cast.{actor}"]
                if _detail(cast.get("hair")):
                    derived[prefix+"hair"] = [f"production.cast.{actor}.hair"]
        assert type(scene) is dict  # shape_ok only follows a dictionary input.
        if scene.get("profile") == "product":
            # A person's garment is not evidence about the product's substance.
            derived.pop("material", None)
            derived.pop("texture", None)
        derived = {path: sources for path, sources in derived.items()
                   if path in requirements and (path not in fields or fields[path]["status"] == "unknown")}
    if shape_ok and type(scene) is dict:
        from ..flow_contract import intent_delivery_issue
        issues.extend(intent_delivery_issue(scene, delivery=delivery, _draft_intent_preview=_draft_intent_preview))
    missing: list[str] = []
    invalid_paths = {issue["path"] for issue in issues}
    for path, allow_na in sorted(requirements.items()):
        if path in derived:
            continue
        item = fields.get(path)
        if _active(item) or (allow_na and item is not None and item["status"] == "not_applicable"):
            continue
        missing.append(path)
        if path in invalid_paths:
            continue
        issue_code = "MISSING_REQUIRED"
        message = "请明确画面值；如无关，可标为 not_applicable。" if allow_na else "请明确画面值。"
        if path == "subjects":
            message = "人像需要至少一个 subjects.<id>.<attr> 主体。"
        elif path == "interaction":
            message = "请说明全局交互，或为每个主体单独交代交互。"
        if item is not None and item["status"] == "not_applicable":
            issue_code = "REQUIRED_NOT_APPLICABLE"
        issues.append(_issue(issue_code, path, message, severity="error" if strict else "warning"))

    bins = {status: [path for path, item in fields.items() if item["status"] == status] for status in _STATUSES}
    coverage: Coverage = {
        "required": sorted(requirements),
        "missing": missing,
        "resolved": sorted(path for path, item in fields.items() if _active(item)),
        "not_applicable": bins["not_applicable"],
        "unknown": bins["unknown"],
        "by_status": bins,
    }
    if derived:
        coverage["derived"] = derived
    issues.sort(key=lambda row: (row["path"], row["severity"], row["code"], row["message"]))
    normalized_scene: SceneSpec | None = None
    if shape_ok:
        # Shape checks above have already proven these exact raw members.
        assert type(scene) is dict
        goal = scene["goal"]
        profile = scene["profile"]
        assert _is_text(goal) and is_profile(profile)
        normalized_scene = {"schema_version": 1, "goal": goal, "profile": profile, "fields": fields}
        if "provenance" in scene:
            normalized_scene["provenance"] = _clone_json(scene["provenance"])
        if "detail_level" in scene:
            detail = _clone_json(scene["detail_level"])
            assert is_detail_level(detail)
            normalized_scene["detail_level"] = detail
        if refs is not None:
            assert is_reference_records(refs)  # Invalid metadata cannot reach shape_ok.
            normalized_scene["refs"] = refs
    if normalized_scene is not None and type(scene) is dict and "coherence" in scene:
        try:
            normalized_scene["coherence"] = _clone_json(scene["coherence"])
        except ValueError:
            normalized_scene = None
    if normalized_scene is not None and type(scene) is dict and "production" in scene and production is not None:
        normalized_scene["production"] = production
    from ..frame_coordination import coordination_status
    assert is_issue_records(issues)  # Internal legacy diagnostic header, not input admission.
    return {"ok": not any(row["severity"] == "error" for row in issues), "issues": issues, "coverage": coverage,
            "coordination_status": coordination_status(issues)}, normalized_scene


def _assess(scene: object, strict: bool, delivery: bool = False, *,
            _draft_intent_preview: bool = False) -> tuple[Assessment, SceneSpec | None]:
    return _complete_assessment(scene, _prepare_assessment(scene), strict, delivery,
                                _draft_intent_preview=_draft_intent_preview)


def validate_scene(scene: object, strict: bool = False, *, delivery: bool = False,
                   _dimension_ledger: bool = False) -> ValidationResult:
    """Check type, modality coverage and explicitly structured conflicts."""
    from ..capabilities import capability_readiness

    prepared = _prepare_assessment(scene)
    result, normalized = _complete_assessment(scene, prepared, strict or delivery, delivery)
    baseline = _complete_assessment(scene, prepared, False)[0] if strict or delivery else result
    answer: ValidationResult = {**result, 'capabilities': capability_readiness(normalized or scene, result, baseline)}
    if normalized is not None and baseline["ok"] and (
            _dimension_ledger or normalized.get("detail_level") == "unified"):
        from ..unified_mode import dimension_coverage
        answer["dimension_coverage"] = dimension_coverage(normalized, result["coverage"]["required"],
                                                             result["coverage"]["missing"])
    return answer
