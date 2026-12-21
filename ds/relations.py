"""Explicit gaze relations for normalized SceneSpec fields.

Only opted-in fields are compared.  A target is a declared bare subject ID,
an explicit subject:<id> reference, or a literal string.  Literal strings
are exact labels: free prose is not parsed and synonyms are not inferred.
"""
from __future__ import annotations

import re
from typing import Any

__all__ = ["check_gaze_relations", "prepare_gaze_prompt_value"]

_ACTIVE = ("specified", "inherited", "variable")
_SUBJECT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_SUBJECT_GAZE = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.gaze\Z")
_SUBJECT_PREFIX = "subject:"
_INTERACTION = "interaction"
_MAP = "gaze_targets"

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


def _target(value: Any, subject_ids: set[str]) -> tuple[Target | None, Problem | None]:
    if not _text(value) or value.strip() != value:
        return None, ("INVALID_GAZE_TARGET", "视线目标须为首尾无空白的非空字符串。")
    if value.startswith(_SUBJECT_PREFIX):
        identity = value[len(_SUBJECT_PREFIX):]
        if not _SUBJECT_ID.fullmatch(identity):
            return None, ("INVALID_GAZE_TARGET", "主体引用应写为 subject:<id>，且 <id> 格式须有效。")
        if identity not in subject_ids:
            return None, ("UNDECLARED_SUBJECT", f"视线指向未声明的主体：{identity}。")
        return ("subject", identity), None
    if value in subject_ids:
        return ("subject", value), None
    return ("literal", value), None


def _label(target: Target) -> str:
    kind, value = target
    return f"主体 {value}" if kind == "subject" else value


def _portable_path(source: str, base: str) -> str:
    return f"{base}.{source}" if _SUBJECT_ID.fullmatch(source) else base


def check_gaze_relations(fields: dict, subject_ids: set[str]) -> list[dict[str, str]]:
    """Validate active opt-in declarations without inspecting descriptions."""
    issues = []
    local: dict[str, tuple[str, Target]] = {}

    def add(code: str, path: str, message: str) -> None:
        issues.append({"severity": "error", "code": code, "path": path, "message": message})

    for path, entry in fields.items():
        actor = _local_subject(path)
        value = _as_active_object(entry)
        if actor is None or value is None or "target" not in value:
            continue
        if "description" in value and not _text(value["description"]):
            add("INVALID_GAZE_DESCRIPTION", path, "结构化视线的 description 须为非空文字。")
        target, problem = _target(value["target"], subject_ids)
        if problem:
            add(problem[0], path, problem[1])
        elif target is not None:
            local[actor] = (path, target)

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
                mapped, problem = _target(value, subject_ids)
                if problem:
                    add(problem[0], path, problem[1])
                    continue
                paired = local.get(actor)
                if mapped is not None and paired is not None and paired[1] != mapped:
                    local_path, local_target = paired
                    add("GAZE_TARGET_CONFLICT", local_path,
                        f"主体 {actor} 的视线目标不一致：全局为「{_label(mapped)}」，"
                        f"主体字段为「{_label(local_target)}」。")
    return sorted(issues, key=lambda row: (row["path"], row["code"], row["message"]))


def _caption_key(base: str, remaining: dict) -> str:
    while base in remaining:
        base = "结构化" + base
    return base


def prepare_gaze_prompt_value(path: str, value: Any, fields: dict, subject_ids: set[str]) -> Any:
    """Return a human-readable projection, preserving the input and old prose.

    None means the interaction held only gaze declarations already presented
    in local structured gaze sections.  All other interaction keys are kept.
    """
    if type(value) is not dict:
        return value
    if _local_subject(path) is not None and "target" in value:
        target, _ = _target(value["target"], subject_ids)
        if target is not None:
            remaining = {key: item for key, item in value.items() if key != "target"}
            return {_caption_key("视线目标", remaining): _label(target), **remaining}
    if path != _INTERACTION or type(value.get(_MAP)) is not dict:
        return value

    pairs = value[_MAP]
    if any(not _text(actor) or actor not in subject_ids for actor in pairs):
        return value
    sentences = []
    for actor in sorted(pairs):
        target, _ = _target(pairs[actor], subject_ids)
        if target is None:
            return value
        local_path = f"subjects.{actor}.gaze"
        if actor == "main" and local_path not in fields:
            local_path = "character.gaze"
        local_value = _as_active_object(fields.get(local_path))
        local_target = _target(local_value["target"], subject_ids)[0] if (
            local_value is not None and "target" in local_value
        ) else None
        if target != local_target:
            sentences.append(f"主体 {actor} 看向{_label(target)}")
    remaining = {key: item for key, item in value.items() if key != _MAP}
    if sentences:
        remaining[_caption_key("视线关系", remaining)] = "；".join(sentences)
    return remaining or None
