"""Delivery checks for a SceneSpec that has passed baseline schema validation.

Checks only explicit field values and exact declared identifiers. No file,
image, referenced resource, natural-language entity or model output is read.
"""

from __future__ import annotations

import re
from typing import Any

from .appearance_controls import APPEARANCE_AXES
from .body_motion import BODY_MOTION_AXES
from .wardrobe_controls import WARDROBE_AXES
from .spatial import spatial_anchor_ids

__all__ = ["validate_readiness", "validate_spatial_contract"]

_ACTIVE = ("specified", "inherited", "variable")
_PERSON_REF_ROLES = frozenset({"identity", "body", "hair", "clothing", "expression", "pose"})
_CORE_PROSE = frozenset({
    "scene", "composition", "framing", "style", "aesthetics", "palette", "light",
    "material", "texture", "depth", "occlusion", "focus", "motion", "post",
    "interaction", "product", "camera.angle", "camera.distance",
})
_SUBJECT_ATTR = "|".join(("appearance", "hair", "clothing", "pose", "action", "expression", "mouth_expression", "gaze", "interaction", *APPEARANCE_AXES, *BODY_MOTION_AXES, *WARDROBE_AXES))
_ID_PATTERN = r"[a-z0-9][a-z0-9_-]{0,47}"
_ID = re.compile(_ID_PATTERN)
_PERSON = re.compile(rf"subjects\.({_ID_PATTERN})\.(?:{_SUBJECT_ATTR})")
_ALIAS = re.compile(rf"character\.(?:{_SUBJECT_ATTR})")


def _issue(code: str, path: str, message: str, **details: str) -> dict[str, str]:
    return {"severity": "error", "code": code, "path": path, "message": message, **details}


def _text(value: Any) -> bool:
    if type(value) is not str or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _active_value(fields: dict, path: str) -> Any:
    entry = fields.get(path)
    if type(entry) is dict and entry.get("status") in _ACTIVE:
        return entry.get("value")
    return None


def _is_core_prose(path: str) -> bool:
    return path in _CORE_PROSE or bool(_PERSON.fullmatch(path) or _ALIAS.fullmatch(path))


def _only_booleans(value: Any) -> bool:
    """Do not confuse JSON presence with a visually informative description."""
    pending = [value]
    seen: set[int] = set()
    has_boolean = False
    while pending:
        item = pending.pop()
        kind = type(item)
        if kind is bool:
            has_boolean = True
        elif kind in (dict, list):
            key = id(item)
            if key not in seen:
                pending.extend(item.values() if kind is dict else item)
                seen.add(key)
        elif item is not None and not (kind is str and not item.strip()):
            return False
    return has_boolean


def _product_identity(value: Any) -> bool:
    return _text(value) or (
        type(value) is dict and any(_text(value.get(key)) for key in ("description", "name"))
    )


def _person_ids(fields: dict) -> set[str]:
    result: set[str] = set()
    for path in fields:
        if type(path) is str:
            match = _PERSON.fullmatch(path)
            if match:
                result.add(match[1])
            elif _ALIAS.fullmatch(path):
                result.add("main")
    return result


def _ids(value: Any) -> set[str]:
    return {item for item in value if type(item) is str and _ID.fullmatch(item)} if type(value) is list else set()


def validate_spatial_contract(fields: Any) -> list[dict[str, str]]:
    """Check exact keep/exclude contradictions shared by compile and reframe.

    Keep defaults to true. Existing typed attention and spatial relations
    also require their anchors to remain. Free text, aliases for labels,
    unmatched identifiers and optional anchors are not interpreted.
    An explicit out/in overlap inside framing alone remains its own baseline
    FRAMING_CONFLICT.
    """
    if type(fields) is not dict:
        return []
    layout = _active_value(fields, "layout")
    framing = _active_value(fields, "framing")
    if type(layout) is not dict or type(layout.get("anchors")) is not list or type(framing) is not dict:
        return []
    excluded = _ids(framing.get("excluded"))
    if not excluded:
        return []

    attention = _ids(layout.get("attention"))
    linked = spatial_anchor_ids(layout)
    issues = []
    for index, anchor in enumerate(layout["anchors"]):
        if type(anchor) is not dict:
            continue
        identity = anchor.get("id")
        if type(identity) is not str or identity not in excluded:
            continue
        path: str
        if anchor.get("keep", True) is True:
            path = f"layout.anchors[{index}]"
        elif identity in linked:
            path = "layout.attention" if identity in attention else "layout.relations"
        else:
            continue
        issues.append(_issue(
            "FRAMING_LAYOUT_CONFLICT",
            "framing.excluded",
            f"布局要求保留锚点「{identity}」，景别却要求它出画。请统一保留或排除要求。",
            related_path=path,
            anchor_id=identity,
        ))
    return issues


def validate_readiness(scene: Any) -> list[dict[str, str]]:
    """Check optional delivery requirements; call baseline schema validation separately."""
    if type(scene) is not dict or type(scene.get("fields")) is not dict:
        return []
    fields = scene["fields"]
    issues = validate_spatial_contract(fields)

    product_required = scene.get("profile") == "product"
    missing_identity = product_required and not _product_identity(_active_value(fields, "product"))
    if missing_identity:
        issues.append(_issue(
            "DELIVERY_PRODUCT_IDENTITY_REQUIRED",
            "product",
            "交付商品图时，请在 product 明确写出物品名称或可见的物品描述。",
            related_path="profile",
        ))
    for path in fields:
        if type(path) is not str or not _is_core_prose(path) or (path == "product" and missing_identity):
            continue
        if type(_active_value(fields, path)) in (int, float) or _only_booleans(_active_value(fields, path)):
            issues.append(_issue(
                "DELIVERY_NONVISUAL_VALUE",
                path,
                "这项只有布尔值或独立数字；交付时请写出能看见的画面细节。",
            ))

    if type(scene.get("refs")) is list:
        people = _person_ids(fields)
        first_base: int | None = None
        for index, reference in enumerate(scene["refs"]):
            if type(reference) is not dict:
                continue
            role = reference.get("role")
            if role == "edit_base":
                if first_base is None:
                    first_base = index
                else:
                    issues.append(_issue(
                        "DELIVERY_MULTIPLE_EDIT_BASES",
                        f"refs[{index}].role",
                        "同一场景只可指定一张编辑底图；其他图片可按不同参考用途绑定。",
                        related_path=f"refs[{first_base}].role",
                    ))
            if "subject" not in reference:
                if len(people) > 1 and type(role) is str and role in _PERSON_REF_ROLES:
                    issues.append(_issue(
                        "DELIVERY_REF_SUBJECT_REQUIRED",
                        f"refs[{index}].subject",
                        "多人物场景中的这类人物参考须明确绑定一个已声明的主体 ID。",
                        related_path="subjects",
                    ))
                continue
            subject = reference["subject"]
            bare_id = type(subject) is str and bool(_ID.fullmatch(subject))
            if not bare_id or subject not in people:
                issues.append(_issue(
                    "DELIVERY_UNDECLARED_REF_SUBJECT",
                    f"refs[{index}].subject",
                    f"引用绑定的主体「{subject}」未声明。" if bare_id
                    else "引用须绑定已声明的准确主体 ID；全局参考可省略 subject。",
                    related_path=f"subjects.{subject}" if bare_id else "subjects",
                ))
    return sorted(issues, key=lambda row: (row["path"], row["code"], row.get("related_path", ""), row.get("anchor_id", "")))
