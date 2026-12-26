"""Explicit gaze relations for normalized SceneSpec fields.

Only opted-in fields are compared.  A target is a declared bare subject ID,
an explicit subject:<id> reference, the camera:lens role, a declared
object:<id> reference, or a literal string. 镜头 is the exact legacy camera
label; other labels are not inferred.
"""
from __future__ import annotations

import re
from typing import Any

__all__ = [
    "CAMERA_GAZE_TARGET", "check_gaze_relations", "explicit_gaze_target",
    "gaze_target_key", "gaze_target_label", "prepare_gaze_prompt_value", "gaze_object_labels",
]

_ACTIVE = ("specified", "inherited", "variable")
_SUBJECT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_SUBJECT_GAZE = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.gaze\Z")
_SUBJECT_PREFIX = "subject:"
_OBJECT_PREFIX = "object:"
_INTERACTION = "interaction"
_MAP = "gaze_targets"
CAMERA_GAZE_TARGET = "camera:lens"
_CAMERA_LABEL = "镜头"

Target = tuple[str, str]
Problem = tuple[str, str]


def _text(value: Any) -> bool:
    if type(value) is not str or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _local_subject(path: str) -> str | None:
    if path == "character.gaze":
        return "main"
    match = _SUBJECT_GAZE.fullmatch(path)
    return match[1] if match else None


def _as_active_object(entry: Any) -> dict | None:
    if type(entry) is not dict or entry.get("status") not in _ACTIVE:
        return None
    value = entry.get("value")
    return value if type(value) is dict else None


def _local_gaze_target(entry: Any) -> Any:
    value = _as_active_object(entry)
    if value is not None:
        return value.get("target")
    if type(entry) is dict and entry.get("status") in _ACTIVE and entry.get("value") == CAMERA_GAZE_TARGET:
        return CAMERA_GAZE_TARGET
    return None


def gaze_object_labels(scene: Any) -> dict[str, str]:
    """Find explicit blocking or layout objects without inferring a label."""
    from .global_layout_controls import layout_object_labels

    labels = {identity: label or "所绑定物件" for identity, label in layout_object_labels(scene).items()}
    owner = scene
    for key in ("production", "blocking", "objects"):
        if not isinstance(owner, dict):
            return labels
        owner = owner.get(key)
    if not isinstance(owner, dict):
        return labels
    labels.update({
        identity: " ".join(item["label"].split())
        for identity, item in owner.items()
        if isinstance(identity, str) and _SUBJECT_ID.fullmatch(identity)
        and isinstance(item, dict) and item.get("kind") in ("prop", "support")
        and _text(item.get("label"))
    })
    return labels


def gaze_object_aliases(scene: Any) -> dict[str, set[str]]:
    """All visible anchor carriers for labels of directly bound objects.

    Unbound anchors have their own identity. Reflections and subjects cannot
    establish a direct object alias even if their labels are identical.
    """
    from .global_layout_controls import _bindings, _declared_entity_tokens, _structure
    from .frame_visibility import excluded_anchor_ids
    fields, _, anchors, _, _, controls = _structure(scene)
    excluded = excluded_anchor_ids(scene)
    hidden_refs = _declared_entity_tokens(fields, "excluded")
    bindings = _bindings(anchors, controls)
    aliases: dict[str, set[str]] = {}
    for anchor, row in anchors.items():
        ref = bindings.get(anchor, "anchor:" + anchor)
        label = row.get("label")
        if anchor in excluded or ref in hidden_refs or not _text(label):
            continue
        aliases.setdefault(" ".join(label.split()), set()).add(ref)
    return {label: refs for label, refs in aliases.items()
            if any(ref.startswith("object:") for ref in refs)}


def gaze_object_display_labels(scene: Any) -> dict[str, str]:
    """Use an authored unique object name, or a unique visible direct alias.

    A reflection, unrelated anchor or hidden anchor cannot distinguish two props.
    A unique registered name remains an independent physical declaration,
    regardless of unbound or reflected representations with that same name.
    """
    labels = gaze_object_labels(scene)
    aliases = gaze_object_aliases(scene)
    registered: dict[str, set[str]] = {}
    for identity, label in labels.items():
        registered.setdefault(label, set()).add("object:" + identity)
    display = {}
    for identity, label in labels.items():
        ref = "object:" + identity
        direct = {r for r in aliases.get(label, set()) if r.startswith("object:")}
        if registered[label] | direct == {ref}:
            display[identity] = label
        else:
            candidates = sorted(alias for alias, refs in aliases.items()
                                if refs | registered.get(alias, set()) == {ref})
            if len(candidates) == 1:
                display[identity] = candidates[0]
    return display


def gaze_object_is_hidden(scene: Any, identity: str) -> bool:
    """An explicitly excluded direct object is not a new visible gaze binding."""
    from .global_layout_controls import _bindings, _declared_entity_tokens, _structure
    from .frame_visibility import excluded_anchor_ids
    fields, _, anchors, blocking, _, controls = _structure(scene)
    ref = "object:" + identity
    if ref in _declared_entity_tokens(fields, "excluded"):
        return True
    direct = {key for key, value in _bindings(anchors, controls).items() if value == ref}
    # A declared direct object does not become invisible merely because one
    # of its other representations was excluded.
    registered = isinstance(blocking.get("objects"), dict) and identity in blocking["objects"]
    return not registered and (not direct or direct <= excluded_anchor_ids(scene))


def _target(value: Any, subject_ids: set[str],
            object_labels: dict[str, str] | None = None,
            object_aliases: dict[str, set[str]] | None = None) -> tuple[Target | None, Problem | None]:
    if not _text(value) or value.strip() != value:
        return None, ("INVALID_GAZE_TARGET", "视线目标须为首尾无空白的非空字符串。")
    if value.startswith(_SUBJECT_PREFIX):
        identity = value[len(_SUBJECT_PREFIX):]
        if not _SUBJECT_ID.fullmatch(identity):
            return None, ("INVALID_GAZE_TARGET", "主体引用应写为 subject:<id>，且 <id> 格式须有效。")
        if identity not in subject_ids:
            return None, ("UNDECLARED_SUBJECT", f"视线指向未声明的主体：{identity}。")
        return ("subject", identity), None
    if object_labels is not None and value.startswith(_OBJECT_PREFIX):
        identity = value[len(_OBJECT_PREFIX):]
        if not _SUBJECT_ID.fullmatch(identity):
            return None, ("INVALID_GAZE_TARGET", "物件引用应写为 object:<id>，且 <id> 格式须有效。")
        if identity not in object_labels:
            return None, ("UNDECLARED_OBJECT", f"视线物件未登记：{identity}；请登记到动作物件表，或将现有布局锚点绑定到此 ID。")
        return ("object", identity), None
    if value in subject_ids:
        return ("subject", value), None
    if value in (CAMERA_GAZE_TARGET, _CAMERA_LABEL):
        return ("camera", CAMERA_GAZE_TARGET), None
    if object_labels is not None:
        registered = {"object:" + identity for identity, label in object_labels.items() if label == value}
        aliases = (object_aliases or {}).get(value, set())
        # Canonical registered names are physical object declarations, not
        # guesses about unbound anchors or a reflected representation.
        matches = registered | ({ref for ref in aliases if ref.startswith("object:")} if registered else aliases)
        if len(matches) == 1:
            return ("object", next(iter(matches))[7:]), None
        if len(matches) > 1:
            return None, ("AMBIGUOUS_GAZE_TARGET", "多个不同物件共用此视线目标称呼；请明确 object:<id> 或唯一称呼。")
    return ("literal", value), None


def _label(target: Target, object_labels: dict[str, str] | None = None, subject_labels: dict[str, str] | None = None) -> str:
    kind, value = target
    if kind == "subject":
        return (subject_labels or {}).get(value, f"主体 {value}")
    if kind == "object" and object_labels is not None:
        return object_labels.get(value, "所绑定物件")
    if kind == "literal":
        return {
            "offscreen:left": "画外左侧", "offscreen:right": "画外右侧",
            "offscreen:up": "画外上方", "offscreen:down": "画外下方",
        }.get(value, value)
    return _CAMERA_LABEL if kind == "camera" else value


def gaze_target_key(value: Any, subject_ids: set[str],
                    object_labels: dict[str, str] | None = None,
                    object_aliases: dict[str, set[str]] | None = None) -> Target | None:
    """Return a comparable key for an explicit target, not for containing prose."""
    return _target(value, subject_ids, object_labels, object_aliases)[0]


def gaze_target_label(value: str, subject_ids: set[str],
                      object_labels: dict[str, str] | None = None) -> str:
    """Project a valid target to the same human label used by the compiler."""
    target = gaze_target_key(value, subject_ids, object_labels)
    return _label(target, object_labels) if target is not None else value


def explicit_gaze_target(fields: dict, path: str) -> str | None:
    """Read a checked actor's target locally or from its global gaze declaration."""
    actor = _local_subject(path)
    if actor is None:
        return None
    local = _local_gaze_target(fields.get(path))
    if isinstance(local, str):
        return local
    common = _as_active_object(fields.get(_INTERACTION))
    if common is not None:
        mapped = common.get(_MAP)
        if isinstance(mapped, dict) and isinstance(mapped.get(actor), str):
            return mapped[actor]
    return None


def _portable_path(source: str, base: str) -> str:
    return f"{base}.{source}" if _SUBJECT_ID.fullmatch(source) else base


def check_gaze_relations(fields: dict, subject_ids: set[str],
                         object_labels: dict[str, str] | None = None,
                         display_labels: dict[str, str] | None = None,
                         object_aliases: dict[str, set[str]] | None = None) -> list[dict[str, str]]:
    """Validate active opt-in declarations and exact incompatible polarity."""
    issues = []
    local: dict[str, tuple[str, Target]] = {}

    def add(code: str, path: str, message: str) -> None:
        issues.append({"severity": "error", "code": code, "path": path, "message": message})

    def check_display(target: Target | None, path: str) -> None:
        if target and target[0] == "object" and display_labels is not None and target[1] not in display_labels:
            add("GAZE_OBJECT_LABEL_REQUIRED", path,
                "此物件与其他实体共用称呼；请设置唯一可读标签或明确绑定可见区别。")

    for path, entry in fields.items():
        actor = _local_subject(path)
        if actor is None:
            continue
        value = _as_active_object(entry)
        if value is not None and "target" in value:
            if "description" in value and not _text(value["description"]):
                add("INVALID_GAZE_DESCRIPTION", path, "结构化视线的 description 须为非空文字。")
        elif _local_gaze_target(entry) != CAMERA_GAZE_TARGET:
            continue
        target, problem = _target(_local_gaze_target(entry), subject_ids, object_labels, object_aliases)
        if problem:
            add(problem[0], path, problem[1])
        elif target is not None:
            check_display(target, path)
            local[actor] = (path, target)
            if target == ("camera", CAMERA_GAZE_TARGET) and value is not None:
                from .literal_polarity import literal_polarities

                for axis, key, affirmative, phrase in literal_polarities(value.get("description")):
                    if axis == "gaze" and key == CAMERA_GAZE_TARGET and not affirmative:
                        add("GAZE_DESCRIPTION_CONFLICT", path,
                            f"结构化视线目标为镜头，但同一主体 description 明确要求「{phrase}」；请明确一项。")
                        issues[-1]["source_text"] = phrase
                        break

    common = _as_active_object(fields.get(_INTERACTION))
    if common is not None and _MAP in common:
        map_path = f"{_INTERACTION}.{_MAP}"
        targets = common[_MAP]
        if type(targets) is not dict:
            add("INVALID_GAZE_TARGETS", map_path, "gaze_targets 须为主体 ID 到目标字符串的对象。")
        else:
            for actor, value in targets.items():
                if not _text(actor) or not _SUBJECT_ID.fullmatch(actor):
                    add("INVALID_GAZE_TARGETS", map_path, "gaze_targets 的键须为有效主体 ID。")
                    continue
                path = _portable_path(actor, map_path)
                if actor not in subject_ids:
                    add("UNDECLARED_SUBJECT", path, f"gaze_targets 指定了未声明的注视主体：{actor}。")
                    continue
                mapped, problem = _target(value, subject_ids, object_labels, object_aliases)
                if problem:
                    add(problem[0], path, problem[1])
                    continue
                check_display(mapped, path)
                paired = local.get(actor)
                if mapped is not None and paired is not None and paired[1] != mapped:
                    local_path, local_target = paired
                    add("GAZE_TARGET_CONFLICT", local_path,
                        f"主体 {actor} 的视线目标不一致：全局为「{_label(mapped, object_labels)}」，"
                        f"主体字段为「{_label(local_target, object_labels)}」。")
    return sorted(issues, key=lambda row: (row["path"], row["code"], row["message"]))


def _caption_key(base: str, remaining: dict) -> str:
    while base in remaining:
        base = "结构化" + base
    return base


def prepare_gaze_prompt_value(path: str, value: Any, fields: dict, subject_ids: set[str],
                              object_labels: dict[str, str] | None = None, subject_labels: dict[str, str] | None = None,
                              display_labels: dict[str, str] | None = None,
                              object_aliases: dict[str, set[str]] | None = None) -> Any:
    """Return a human-readable projection, preserving the input and old prose.

    None means the interaction held only gaze declarations already presented
    in local structured gaze sections.  All other interaction keys are kept.
    """
    projected = object_labels if display_labels is None else display_labels
    if type(value) is str and value == CAMERA_GAZE_TARGET and _local_subject(path) is not None:
        return f"看向{_CAMERA_LABEL}"
    if type(value) is not dict:
        return value
    if _local_subject(path) is not None and "target" in value:
        target, _ = _target(value["target"], subject_ids, object_labels, object_aliases)
        if target is not None:
            remaining = {key: item for key, item in value.items() if key != "target"}
            return {_caption_key("视线目标", remaining): _label(target, projected, subject_labels), **remaining}
    if path == _INTERACTION and subject_labels is not None:
        participants = value.get("participants")
        if isinstance(participants, list) and all(isinstance(actor, str) and actor in subject_ids for actor in participants):
            value = {**value, "participants": [subject_labels.get(actor, f"主体 {actor}") for actor in participants]}
    if path != _INTERACTION or type(value.get(_MAP)) is not dict:
        return value

    pairs = value[_MAP]
    if any(not _text(actor) or actor not in subject_ids for actor in pairs):
        return value
    sentences = []
    for actor in sorted(pairs):
        target, _ = _target(pairs[actor], subject_ids, object_labels, object_aliases)
        if target is None:
            return value
        local_path = f"subjects.{actor}.gaze"
        if actor == "main" and local_path not in fields:
            local_path = "character.gaze"
        local_target = gaze_target_key(_local_gaze_target(fields.get(local_path)), subject_ids, object_labels, object_aliases)
        if target != local_target:
            actor_label = (subject_labels or {}).get(actor, f"主体 {actor}")
            sentences.append(f"{actor_label} 看向{_label(target, projected, subject_labels)}")
    remaining = {key: item for key, item in value.items() if key != _MAP}
    if sentences:
        remaining[_caption_key("视线关系", remaining)] = "；".join(sentences)
    return remaining or None


def has_structured_gaze(fields: dict) -> bool:
    from .core.scene_contract import _active

    return any(
        _active(item) and (
            (path.endswith(".gaze") and (
                type(item["value"]) is dict or item["value"] == CAMERA_GAZE_TARGET
            ))
            or (path == "interaction" and type(item["value"]) is dict and "gaze_targets" in item["value"])
        )
        for path, item in fields.items()
    )
