"""Author-given identity anchors and scoped references for production scenes.

Scene-specific pose, expression and gaze are not identities. Reference
bindings authorize scope by record ID; this module never opens any media.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, NamedTuple

from .wardrobe_controls import WARDROBE_AXES
from .appearance_controls import APPEARANCE_AXES, appearance_lock_owner, disabled_marks_instruction

__all__ = ["audit_identity", "describe_identity", "validate_identity"]

_SUBJECT = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.[a-z_]+")
_SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,95}")
_FEATURES = {"face": "面部", "body": "体型", "hair": "发型", "marks": "辨识标记"}
_CAST_KEYS = {*_FEATURES, "id", "revision", "label", "fixed", "approved_changes"}
_BINDING_KEYS = {"ref_id", "subject", "parts", "regions", "priority"}
_ACTIVE = ("specified", "inherited", "variable")
_PERSON_ROLES = {"identity", "body", "hair", "clothing", "expression", "pose"}
_PERSON_PARTS = {
    "face", "eyes", "nose", "mouth", "skin", "body", "hands", "hair", "marks",
    "clothing", "pose", "action", "expression", "mouth_expression", "gaze",
}
_GLOBAL_PARTS = {
    "scene", "background", "camera", "framing", "composition", "light", "lighting", "style",
    "palette", "material", "texture", "product",
}
_SCOPES = {
    "identity": {"face", "eyes", "nose", "mouth", "skin", "body", "hair", "marks", "hands"},
    "body": {"body", "hands", "skin", "marks"},
    "hair": {"hair"}, "clothing": {"clothing"},
    "expression": {"expression", "mouth_expression", "gaze", "eyes", "mouth"},
    "pose": {"pose", "body", "action", "hands"},
    "scene": {"scene", "background", "product"},
    "composition": {"composition", "framing", "background"},
    "camera": {"camera", "framing"}, "light": {"light", "lighting"},
    "style": {"style", "palette"}, "material": {"material", "texture"},
    "edit_base": _PERSON_PARTS | _GLOBAL_PARTS, "other": _PERSON_PARTS | _GLOBAL_PARTS,
}
_LABELS = {
    "shape": "形状", "eyes": "眼睛", "nose": "鼻部", "mouth": "唇部", "jaw": "下颌",
    "brows": "眉形", "skin": "皮肤", "color": "色泽", "length": "长度",
    "texture": "纹理", "build": "体型", "proportions": "比例", "parting": "分缝",
    "location": "位置", "description": "",
}


def _issue(code: str, path: str, message: str, related_path: str | None = None) -> dict[str, str]:
    result = {"severity": "error", "code": code, "path": path, "message": message}
    if related_path is not None:
        result["related_path"] = related_path
    return result


def _obj(value: Any) -> dict:
    return value if type(value) is dict else {}


def _text(value: Any) -> bool:
    if type(value) is not str or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).split())


def _subject_keys(scene: dict) -> dict[str, str]:
    owners = {}
    for path in _obj(scene.get("fields")):
        if type(path) is not str:
            continue
        subject = _SUBJECT.fullmatch(path)
        if subject:
            owners[subject[1]] = f"subjects.{subject[1]}"
        elif path.startswith("character."):
            owners["main"] = "character"
    return owners


def _detail(value: Any, depth: int = 0) -> bool:
    if depth > 3:
        return False
    if _text(value):
        return True
    if type(value) is list:
        return bool(value) and all(_detail(item, depth + 1) for item in value)
    if type(value) is dict:
        keys = [key for key in value if _text(key)]
        return (
            bool(keys) and len(keys) == len(value) == len({_norm(key) for key in keys})
            and all(_detail(value[key], depth + 1) for key in keys)
        )
    return False


def _unknown(obj: dict, allowed: set[str]) -> bool:
    return any(type(key) is not str or key not in allowed for key in obj)


def _declaration(value: Any, options: set | dict) -> set[str] | None:
    if type(value) is not list or any(type(item) is not str or item not in options for item in value):
        return None
    items = set(value)
    return items if len(items) == len(value) else None


def _revision(value: Any) -> bool:
    return (type(value) is int and 0 <= value <= 2**53 - 1) or _text(value)


def _validate_cast(raw: Any, owners: dict) -> list[dict[str, str]]:
    path = "production.cast"
    if type(raw) is not dict:
        return [_issue("IDENTITY_INVALID_CAST", path, "人物身份规格须按已声明主体 ID 使用对象。")]
    issues: list[dict[str, str]] = []
    used: dict[str, str] = {}
    for subject, record in sorted(raw.items(), key=lambda pair: pair[0] if type(pair[0]) is str else ""):
        is_slug = type(subject) is str and bool(_SLUG.fullmatch(subject))
        known = is_slug and subject in owners
        where = f"{path}.{subject}" if is_slug else path
        if not known:
            issues.append(_issue("IDENTITY_UNKNOWN_SUBJECT", where, "人物身份规格只能绑定已声明的主体。", "fields"))
        if type(record) is not dict or _unknown(record, _CAST_KEYS):
            issues.append(_issue("IDENTITY_INVALID_CAST_RECORD", where, "身份记录需要规定字段的对象。"))
            continue
        identifier = record.get("id")
        if type(identifier) is not str or not _SLUG.fullmatch(identifier):
            issues.append(_issue("IDENTITY_INVALID_ID", f"{where}.id", "请填写稳定的小写身份 ID。"))
        elif identifier in used:
            issues.append(_issue("IDENTITY_DUPLICATE_ID", f"{where}.id", "不同主体不得重复使用同一身份 ID。", used[identifier]))
        else:
            used[identifier] = f"{where}.id"
        if not _revision(record.get("revision")):
            issues.append(_issue("IDENTITY_INVALID_REVISION", f"{where}.revision", "身份版本须为非空文本或非负安全整数。"))
        if "label" in record and not _text(record["label"]):
            issues.append(_issue("IDENTITY_INVALID_LABEL", f"{where}.label", "人物称呼须为非空可读文本。"))
        for key in _FEATURES.keys() & record.keys():
            if not _detail(record[key]):
                issues.append(_issue("IDENTITY_INVALID_DETAIL", f"{where}.{key}", "身份细节须为可见描述或描述分组。"))
        fixed = _declaration(record.get("fixed", []), _FEATURES)
        approved = _declaration(record.get("approved_changes", []), _FEATURES)
        if fixed is None:
            issues.append(_issue("IDENTITY_INVALID_POLICY", f"{where}.fixed", "固定项须从面部、体型、发型、辨识标记中选，且不得重复。"))
        if approved is None:
            issues.append(_issue("IDENTITY_INVALID_POLICY", f"{where}.approved_changes", "获准变化的项须为已知身份维度，且不得重复。"))
        if fixed is not None:
            for key in sorted(fixed):
                if key not in record:
                    issues.append(_issue("IDENTITY_FIXED_DETAIL_REQUIRED", f"{where}.fixed", "固定前须填写对应可见细节。", f"{where}.{key}"))
            if approved is not None and fixed & approved:
                issues.append(_issue("IDENTITY_POLICY_CONFLICT", f"{where}.approved_changes", "同一身份维度不能同时固定又允许变化。", f"{where}.fixed"))
    return issues


def _nonempty_box(box: Any) -> bool:
    if type(box) is not list or len(box) != 4 or any(
        type(v) not in (int, float) or not 0 <= v <= 1 for v in box
    ):
        return False
    x, y, w, h = box
    return w > 0 and h > 0 and x + w <= 1 + 1e-9 and y + h <= 1 + 1e-9


def _validate_bindings(raw: Any, scene: dict, owners: dict) -> list[dict[str, str]]:
    path = "production.reference_bindings"
    if type(raw) is not list:
        return [_issue("IDENTITY_INVALID_BINDINGS", path, "参考绑定须为数组。")]
    refs = scene.get("refs")
    refs_by_id = {
        item["id"]: (index, item) for index, item in enumerate(refs)
        if type(item) is dict and _text(item.get("id"))
    } if type(refs) is list else {}
    used: dict[str, str] = {}
    issues = []
    for index, binding in enumerate(raw):
        where = f"{path}[{index}]"
        if type(binding) is not dict or _unknown(binding, _BINDING_KEYS):
            issues.append(_issue("IDENTITY_INVALID_BINDING", where, "参考绑定须包含有效的归属和使用范围。"))
            continue
        ref_id = binding.get("ref_id")
        ref_index, reference = refs_by_id.get(ref_id, (None, {})) if _text(ref_id) else (None, {})
        if ref_index is None:
            issues.append(_issue("IDENTITY_UNKNOWN_REFERENCE", f"{where}.ref_id", "绑定必须指向已声明的引用记录。", "refs"))
        else:
            if ref_id in used:
                issues.append(_issue("IDENTITY_DUPLICATE_BINDING", f"{where}.ref_id", "同一引用记录只能绑定一次，请合并范围。", used[ref_id]))
            else:
                used[ref_id] = f"{where}.ref_id"
        role = reference.get("role")
        scoped = _SCOPES.get(role) if type(role) is str else None
        parts = _declaration(binding.get("parts"), _PERSON_PARTS | _GLOBAL_PARTS)
        if not parts:
            issues.append(_issue("IDENTITY_INVALID_PARTS", f"{where}.parts", "请列明不重复的已知使用部位或用途。"))
        elif scoped is not None and parts - scoped:
            issues.append(_issue("IDENTITY_REFERENCE_ROLE_CONFLICT", f"{where}.parts", "选择的使用范围超出该引用角色。", f"refs[{ref_index}].role"))
        owner = binding.get("subject", reference.get("subject"))
        ref_owner = reference.get("subject")
        if "subject" in binding and ref_owner is not None and owner != ref_owner:
            issues.append(_issue("IDENTITY_REFERENCE_OWNER_CONFLICT", f"{where}.subject", "绑定主体与引用记录已有归属不同。", f"refs[{ref_index}].subject"))
        needs_owner = (type(role) is str and role in _PERSON_ROLES) or bool(parts and parts & _PERSON_PARTS)
        if owner is not None or needs_owner or "subject" in binding:
            if type(owner) is not str or owner not in owners:
                issues.append(_issue("IDENTITY_REFERENCE_SUBJECT_REQUIRED", f"{where}.subject", "人物或身体部位参考须归属一个已声明的主体。", "fields"))
        regions = binding.get("regions", {})
        if type(regions) is not dict:
            issues.append(_issue("IDENTITY_INVALID_REGIONS", f"{where}.regions", "区域须按部位标注。"))
        else:
            for part, box in regions.items():
                loc = f"{where}.regions.{part}" if type(part) is str and part in _PERSON_PARTS | _GLOBAL_PARTS else f"{where}.regions"
                if parts is None or type(part) is not str or part not in parts:
                    issues.append(_issue("IDENTITY_REGION_NOT_BOUND", loc, "区域对应的部位必须在 parts 中声明。", f"{where}.parts"))
                elif not _nonempty_box(box):
                    issues.append(_issue("IDENTITY_INVALID_REGION", loc, "区域按 [x,y,宽,高] 填写，且须是画面内的非空归一化矩形。"))
        priority = binding.get("priority")
        if "priority" in binding and (type(priority) is not int or not 0 <= priority <= 100):
            issues.append(_issue("IDENTITY_INVALID_PRIORITY", f"{where}.priority", "优先级须为 0–100 的整数，仅记录作者的参考顺序。"))
    return issues


def validate_identity(scene: Any) -> list[dict[str, str]]:
    """Validate explicit cast and reference bindings without touching media."""
    if type(scene) is not dict or "production" not in scene:
        return []
    production = scene["production"]
    if type(production) is not dict:
        return [_issue("IDENTITY_INVALID_PRODUCTION", "production", "制作规格须为对象。")]
    owners = _subject_keys(scene)
    issues = []
    if "cast" in production:
        cast_errors = _validate_cast(production["cast"], owners)
        issues.extend(cast_errors)
        if not cast_errors:
            # Compare only explicit, unambiguous identity facts in the same
            # frame; do not infer identity from references or arbitrary prose.
            from .person_defaults import _positive_cues
            fields = _obj(scene.get("fields"))
            for subject, actor in production["cast"].items():
                head = owners[subject]
                prefix = head if head == "character" else f"subjects.{subject}"
                current = _obj(fields.get(prefix+".appearance"))
                age_pattern = r"(?<!\d)([0-9]{1,3})岁"
                if current.get("status") in _ACTIVE and isinstance(current.get("value"), str):
                    age = set(re.findall(age_pattern, _positive_cues(current["value"])))
                    cast_age = set(re.findall(age_pattern, _positive_cues("；".join(_render_detail(actor[axis]) for axis in ("face","body") if axis in actor))))
                    if len(age) == len(cast_age) == 1 and age != cast_age:
                        issues.append(_issue("IDENTITY_FRAME_AGE_CONFLICT", prefix+".appearance",
                                             "本镜明确年龄与当前人物档案冲突；请统一年龄，不自动替换作者设定。",
                                             f"production.cast.{subject}"))
                hair = _obj(fields.get(prefix+".hair"))
                if hair.get("status") in _ACTIVE and isinstance(hair.get("value"), str) and "hair" in actor:
                    def hair_group(text):
                        # Loose/fully tied and shaved/cropped are exclusive;
                        # length or color alone does not decide hairstyle.
                        groups = {group for group, pattern in
                                  (("loose",r"披肩散发|披肩长发|完全散开"),("tied",r"高马尾|低马尾|马尾|发髻|盘发"),
                                   ("cropped",r"寸头|光头|秃头")) if re.search(pattern,_positive_cues(text))}
                        return groups
                    a, b = hair_group(hair["value"]), hair_group(_render_detail(actor["hair"]))
                    if len(a) == len(b) == 1 and a != b:
                        issues.append(_issue("IDENTITY_FRAME_HAIR_CONFLICT", prefix+".hair",
                                             "本镜明确发型与人物档案冲突；请统一发型，不自动替换固定档案。",
                                             f"production.cast.{subject}.hair"))
    if "reference_bindings" in production:
        issues.extend(_validate_bindings(production["reference_bindings"], scene, owners))
    return sorted(issues, key=lambda item: (item["path"], item["code"], item.get("related_path", "")))


def _render_detail(value: Any) -> str:
    if type(value) is str:
        return value.strip()
    if type(value) is list:
        return "、".join(_render_detail(item) for item in value)
    parts = []
    for key, item in sorted(value.items(), key=lambda pair: _norm(pair[0])):
        label = _LABELS.get(key, "")
        if not label and key != "description" and any("\u3400" <= c <= "\u9fff" for c in key):
            label = key.strip()
        detail = _render_detail(item)
        parts.append(f"{label}：{detail}" if label else detail)
    return "；".join(parts)


def _cast(scene: Any) -> dict:
    return _obj(_obj(_obj(scene).get("production")).get("cast"))


def describe_identity(scene: Any, *, names: dict[str, str] | None = None) -> list[str]:
    """Return only authored visual identity details for a model-facing prompt."""
    from .person_labels import actor_display_names, cast_label

    owners = _subject_keys(_obj(scene))
    cast = _cast(scene)
    names = actor_display_names(_obj(scene)) if names is None else names
    lines = []
    for subject in sorted(owners):
        record = _obj(cast.get(subject))
        parts = [
            f"{caption}：{_render_detail(record[key])}"
            for key, caption in _FEATURES.items()
            if key in record and _detail(record[key])
        ]
        if parts:
            person = ("主体" if subject == "main" and owners[subject] == "character"
                      and not cast_label(_obj(scene), subject) else names.get(subject, f"主体 {subject}"))
            lines.append(f"{person}的辨识细节：{'；'.join(parts)}")
    return lines


def _canonical(value: Any) -> Any:
    if type(value) is str:
        return _norm(value)
    if type(value) is list:
        return [_canonical(item) for item in value]
    if type(value) is dict:
        return {_norm(key): _canonical(item) for key, item in value.items() if _text(key)}
    return value


def _revision_key(value: Any) -> str:
    return _norm(value) if _text(value) else str(value) if _revision(value) else ""


class _AppearanceCheck(NamedTuple):
    path: str
    owner: str
    change: str | None


_NO_CLAIM = object()
_MARKS_OFF = disabled_marks_instruction("atl-24-c3831e358467", {"pattern": "无"})


def _appearance_key(value: Any) -> Any:
    """Canonical authored equality, not a semantic or visual similarity test."""
    if type(value) is str:
        return ("text", _norm(value))
    if type(value) is bool:
        return ("boolean", value)
    if type(value) in (int, float):
        return ("number", value)
    if type(value) is list:
        return ("array", tuple(_appearance_key(item) for item in value))
    if type(value) is dict:
        return ("object", tuple((key, _appearance_key(value[key])) for key in sorted(k for k in value if _text(k))))
    return ("null", value)


def _appearance_claim(fields: dict, path: str, axis: str) -> Any:
    entry = _obj(fields.get(path))
    value = entry.get("value")
    if entry.get("status") not in _ACTIVE or value is None:
        return _NO_CLAIM
    if axis == "skin_detail" and type(value) is str and _norm(value) == _MARKS_OFF:
        # The exact built-in no-add instruction declares no new visual identity.
        # Arbitrary prose such as "无雀斑" is not assumed to preserve a mark.
        return _NO_CLAIM
    return _appearance_key(value)


def _compare_appearance_claims(
    baseline: dict, shot: dict, *, cast_policy: bool = False, subject: str | None = None,
) -> list[_AppearanceCheck]:
    """Apply the same explicit lock ownership used by method/revise to a shot.

    Field locks and cast policy are audited independently by their existing
    report channels. A crop or absent observation cannot relax an authorship
    lock, and no identity value is derived from framing prose.
    """
    before_heads = _subject_keys(baseline)
    after_heads = _subject_keys(shot)
    before_fields = _obj(baseline.get("fields"))
    after_fields = _obj(shot.get("fields"))
    scoped = {"fields": {}} if cast_policy else {"fields": before_fields, "coherence": baseline.get("coherence")}
    if cast_policy:
        scoped["production"] = _obj(baseline.get("production"))
    axes = tuple(APPEARANCE_AXES) if cast_policy else ("appearance", "hair", "clothing", *APPEARANCE_AXES, *WARDROBE_AXES)
    checks = []
    for actor, before_head in sorted(before_heads.items()):
        if subject is not None and actor != subject:
            continue
        after_head = after_heads.get(actor, before_head)
        for axis in axes:
            before, after = f"{before_head}.{axis}", f"{after_head}.{axis}"
            owner = appearance_lock_owner(scoped, before)
            if owner is None:
                continue
            left = _appearance_claim(before_fields, before, axis)
            right = _appearance_claim(after_fields, after, axis)
            if left is _NO_CLAIM and right is _NO_CLAIM:
                continue
            change = (
                "added" if left is _NO_CLAIM else
                "missing" if right is _NO_CLAIM else
                "changed" if left != right else None
            )
            checks.append(_AppearanceCheck(after, owner, change))
    return checks


def _audit_subject_fields(
    baseline: dict, shot: dict, subject: str, fixed: set[str], prefix: str,
) -> list[dict[str, str]]:
    base_head = _subject_keys(baseline).get(subject)
    shot_head = _subject_keys(shot).get(subject)
    if base_head is None or shot_head is None:
        return []
    base_fields, shot_fields = _obj(baseline.get("fields")), _obj(shot.get("fields"))
    cast_scope = {"production": _obj(baseline.get("production"))}
    issues = []
    for attr in ("appearance", "hair"):
        before, after = f"{base_head}.{attr}", f"{shot_head}.{attr}"
        left, right = _obj(base_fields.get(before)), _obj(shot_fields.get(after))
        # Compare only an authored baseline claim, never infer missing broad text
        # from the structured cast record or from another frame.
        if left.get("status") not in _ACTIVE:
            continue
        locked = left.get("locked") is True
        if locked or (attr == "hair" and "hair" in fixed):
            related = f"baseline.fields.{before}"  # Keep the existing diagnostic path.
        elif owner := appearance_lock_owner(cast_scope, before):
            related = f"baseline.{owner}"
        else:
            continue
        if (
            _canonical(left.get("value")) != _canonical(right.get("value"))
            or right.get("status") not in _ACTIVE or (locked and right.get("locked") is not True)
        ):
            issues.append(_issue(
                "IDENTITY_SUBJECT_FIELD_DRIFT", f"{prefix}.fields.{after}",
                "人物在画面中的受保护身份字段变化或缺失。", related,
            ))
    return issues


def audit_identity(baseline: Any, scenes: Any) -> list[dict[str, str]]:
    """Compare approved identity details and guarded live fields against the baseline.

    Inputs should already pass scene and identity validation. The baseline
    lock and approval policy is authoritative and is never inferred from shots.
    """
    from .visual_locks import protected_reference_bindings

    base = _cast(baseline)
    protected_bindings = protected_reference_bindings(_obj(baseline), _obj(baseline))
    if not base and not protected_bindings:
        return []
    if type(scenes) is not list:
        return [_issue("IDENTITY_INVALID_AUDIT_SCENES", "scenes", "系列身份复核需要场景数组。")]
    issues = []
    for index, shot in enumerate(scenes):
        current = _cast(shot)
        prefix = f"scenes[{index}]"
        for subject in sorted(key for key in base if type(key) is str and _SLUG.fullmatch(key)):
            source = _obj(base[subject])
            target = _obj(current.get(subject))
            left = f"baseline.production.cast.{subject}"
            right = f"{prefix}.production.cast.{subject}"
            if not target:
                issues.append(_issue("IDENTITY_CAST_MISSING", right, "该镜头缺少基准人物身份。", left))
                continue
            if source.get("id") != target.get("id"):
                issues.append(_issue("IDENTITY_ID_DRIFT", f"{right}.id", "该镜头替换了人物身份 ID。", f"{left}.id"))
            if _revision_key(source.get("revision")) != _revision_key(target.get("revision")):
                issues.append(_issue("IDENTITY_REVISION_DRIFT", f"{right}.revision", "该镜头使用不同身份版本；请先更新基准再开始系列复核。", f"{left}.revision"))
            fixed = _declaration(source.get("fixed", []), _FEATURES) or set()
            approved = _declaration(source.get("approved_changes"), _FEATURES) if "approved_changes" in source else None
            target_fixed = _declaration(target.get("fixed", []), _FEATURES) or set()
            target_approved = _declaration(target.get("approved_changes"), _FEATURES)
            if not fixed <= target_fixed or (approved is not None and (target_approved is None or not target_approved <= approved)):
                issues.append(_issue("IDENTITY_POLICY_DRIFT", right, "镜头不得解除基准固定项，或扩大基准批准的变化范围。", left))
            for key in _FEATURES:
                if _canonical(source.get(key)) == _canonical(target.get(key)):
                    continue
                if key in fixed:
                    issues.append(_issue("IDENTITY_FIXED_DRIFT", f"{right}.{key}", "基准固定的身份细节变化或缺失。", f"{left}.{key}"))
                elif approved is not None and key not in approved:
                    issues.append(_issue("IDENTITY_CHANGE_NOT_APPROVED", f"{right}.{key}", "此身份维度不在基准批准的变化范围内。", f"{left}.{key}"))
            issues.extend(_audit_subject_fields(_obj(baseline), _obj(shot), subject, fixed, prefix))
            for check in _compare_appearance_claims(_obj(baseline), _obj(shot), cast_policy=True, subject=subject):
                if check.change:
                    label = {"added": "新增", "changed": "改动", "missing": "漏写"}[check.change]
                    issues.append(_issue(
                        "IDENTITY_APPEARANCE_AXIS_DRIFT", f"{prefix}.fields.{check.path}",
                        f"受基准身份约束的外貌细分在此镜头被{label}。",
                        f"baseline.{check.owner}",
                    ))
        projected = protected_reference_bindings(_obj(shot), _obj(baseline))
        for subject, bindings in sorted(protected_bindings.items()):
            if _canonical(bindings) != _canonical(projected.get(subject, {})):
                issues.append(_issue(
                    "IDENTITY_REFERENCE_DRIFT", f"{prefix}.production.reference_bindings",
                    f"主体 {subject} 的固定身份参考、部位或参考区域变化或缺失。",
                    "baseline.production.reference_bindings",
                ))

    return issues
