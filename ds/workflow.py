"""Local, copy-on-write workflow operations on JSON SceneSpec v1 objects."""

from __future__ import annotations

import math
import random
import re
from collections.abc import Iterable, Mapping
from copy import deepcopy
from typing import Any

Scene = dict[str, Any]
Record = dict[str, Any]
ACTIVE = frozenset({"specified", "inherited", "variable"})
INACTIVE = frozenset({"unknown", "not_applicable"})
PROFILES = frozenset({"portrait", "scene", "product"})
MAX_VARIANTS = 1000
_PATH_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_][A-Za-z0-9_-]*)*")


class WorkflowError(ValueError):
    """A stable machine code and optional dot path, plus a human message."""

    def __init__(self, code: str, message: str, path: str | None = None):
        self.code = code
        self.path = path
        super().__init__(f"{path}: {message}" if path is not None else message)


def _mapping(value: Any, path: str) -> Mapping:
    if not isinstance(value, Mapping):
        raise WorkflowError("invalid_object", "需要 JSON 对象", path)
    return value


def _path(path: Any) -> str:
    if not isinstance(path, str) or not _PATH_RE.fullmatch(path):
        raise WorkflowError("invalid_path", f"无效字段路径 {path!r}")
    return path


def _ancestors(path: str):
    while "." in path:
        path = path.rsplit(".", 1)[0]
        yield path


def _no_overlap(paths: Iterable[str]) -> None:
    owners = {_path(path) for path in paths}
    for path in sorted(owners):
        for ancestor in _ancestors(path):
            if ancestor in owners:
                raise WorkflowError("cross_ownership", f"与上级字段 {ancestor} 重叠", path)


def _find_field(fields: Mapping, path: Any) -> Record:
    path = _path(path)
    if path in fields:
        return fields[path]
    ancestor = next((name for name in _ancestors(path) if name in fields), None)
    overlap = ancestor or next(
        (name for name in sorted(fields) if name.startswith(path + ".")), None
    )
    if overlap is not None:
        raise WorkflowError("cross_ownership", f"与现有字段 {overlap} 重叠；请使用完整字段路径", path)
    raise WorkflowError("unknown_field", "字段不存在；请先在场景层中声明该字段", path)


def _utf8_text(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _value_key(value: Any, path: str) -> Any:
    """A hashable JSON equality key, ignoring object key order, not value types."""
    def freeze(v: Any, depth: int) -> Any:
        if depth > 32:
            raise WorkflowError("invalid_value", "JSON 值存在循环引用或嵌套超过 32 层", path)
        if v is None:
            return ("null",)
        if isinstance(v, bool):
            return ("boolean", v)
        if (isinstance(v, int) and v.bit_length() <= 4096) or (
            isinstance(v, float) and math.isfinite(v)
        ):
            return ("number", v)
        if _utf8_text(v):
            return ("string", v)
        if isinstance(v, list):
            return ("array", tuple(freeze(item, depth + 1) for item in v))
        if isinstance(v, dict) and all(_utf8_text(k) for k in v):
            return ("object", tuple((k, freeze(v[k], depth + 1)) for k in sorted(v)))
        raise WorkflowError("invalid_value", "仅接受有限数值和有效 UTF-8 JSON 值", path)

    return freeze(value, 0)


def _has_content(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(_has_content(item) for item in value)
    if isinstance(value, dict):
        return any(_has_content(item) for item in value.values())
    return value is not None


def _active_value_key(value: Any, path: str) -> Any:
    key = _value_key(value, path)
    if not _has_content(value):
        raise WorkflowError("invalid_value", "有效字段必须填写非空值", path)
    return key


def _check_record(record: Any, path: str) -> None:
    record = _mapping(record, path)
    extras = set(record) - {"value", "status", "source", "locked"}
    if extras:
        raise WorkflowError("invalid_field", f"字段记录包含未定义属性 {min(extras, key=repr)!r}", path)
    status = record.get("status")
    if not isinstance(status, str) or (status not in ACTIVE and status not in INACTIVE):
        raise WorkflowError("invalid_field", "字段状态无效或缺失", path)
    if "source" in record and (not _utf8_text(record["source"]) or not record["source"].strip()):
        raise WorkflowError("invalid_field", "来源必须是非空 UTF-8 字符串", path)
    if "locked" in record and not isinstance(record["locked"], bool):
        raise WorkflowError("invalid_field", "锁定值必须是布尔值", path)
    if record.get("locked") and status not in {"specified", "inherited"}:
        raise WorkflowError("invalid_field", "只有已指定或继承的字段可以锁定", path)
    if status in ACTIVE:
        _active_value_key(record.get("value"), path)
    elif record.get("value") is not None:
        raise WorkflowError("invalid_field", "待确认或不适用字段的值必须为空", path)


def _fields(raw: Any) -> Mapping[str, Record]:
    fields = _mapping(raw, "fields")
    _no_overlap(fields)
    for path, record in fields.items():
        _check_record(record, path)
    return fields


def _scene_fields(scene: Any) -> Mapping[str, Record]:
    scene = _mapping(scene, "scene")
    if type(scene.get("schema_version")) is not int or scene["schema_version"] != 1:
        raise WorkflowError("invalid_scene", "仅支持 SceneSpec v1", "schema_version")
    if not isinstance(scene.get("profile"), str) or scene["profile"] not in PROFILES:
        raise WorkflowError("invalid_scene", "profile 必须是 portrait、scene 或 product", "profile")
    _check_goal(scene.get("goal"))
    return _fields(scene.get("fields"))


def _check_goal(goal: Any) -> None:
    if not _utf8_text(goal) or not goal.strip():
        raise WorkflowError("invalid_scene", "goal 必须是非空字符串", "goal")


def _assign(record: Record, value: Any, *, changed: bool) -> None:
    if not changed:
        return
    record["value"] = deepcopy(value)
    if record["status"] == "unknown":
        record["status"] = "specified"
    # A changed value no longer inherits the previous value's evidence.
    elif record["status"] == "inherited":
        record["status"] = "specified"
    record.pop("source", None)


def revise_scene(
    scene: Mapping[str, Any],
    changes: Mapping[str, Any],
    unlock: Iterable[str] = (),
) -> Scene:
    """Set raw values on existing fields; an exact unlock applies to this edit only."""
    fields = _scene_fields(scene)
    changes = _mapping(changes, "changes")
    _no_overlap(changes)

    if isinstance(unlock, (str, bytes, Mapping)) or not isinstance(unlock, Iterable):
        raise WorkflowError("invalid_unlock", "unlock 必须提供一组完整字段路径")
    unlocked = set()
    for path in unlock:
        record = _find_field(fields, path)
        if not record.get("locked") or path not in changes:
            raise WorkflowError("invalid_unlock", "仅可解锁本次修改的已锁定字段", path)
        unlocked.add(path)

    modified = {}
    for path, value in changes.items():
        record = _find_field(fields, path)
        if record["status"] == "not_applicable":
            raise WorkflowError("not_applicable", "不适用字段不能直接填写", path)
        if record.get("locked") and path not in unlocked:
            raise WorkflowError("locked_field", "字段已锁定，需要显式指定完整解锁路径", path)
        modified[path] = (
            _active_value_key(value, path) != _value_key(record.get("value"), path)
        )

    result = deepcopy(dict(scene))
    for path, value in changes.items():
        _assign(result["fields"][path], value, changed=modified[path])
    return result


def merge_fields(*layers: Mapping[str, Record]) -> dict[str, Record]:
    """Merge weak-to-strong field layers without bypassing ownership or locks.

    Untouched specified values become inherited. An unknown overlay defers to
    an existing record; not_applicable is an explicit decision, not a fallback.
    """
    validated = [_fields(layer) for layer in layers]
    _no_overlap(path for layer in validated for path in layer)
    merged: dict[str, Record] = {}
    from_layer: dict[str, int] = {}
    for index, layer in enumerate(validated):
        for path, record in layer.items():
            previous = merged.get(path)
            if previous is not None and record["status"] == "unknown":
                continue
            if previous is not None and previous.get("locked"):
                same_value = _value_key(record.get("value"), path) == _value_key(
                    previous.get("value"), path
                )
                if (
                    not same_value
                    or record["status"] not in {"specified", "inherited"}
                    or record.get("locked") is False
                ):
                    raise WorkflowError("locked_field", "继承的锁定字段不能被覆盖或解锁", path)
                continue
            merged[path] = deepcopy(dict(record))
            from_layer[path] = index
    for path, record in merged.items():
        if from_layer[path] < len(validated) - 1 and record["status"] == "specified":
            record["status"] = "inherited"
    return merged


def merge_scenes(base: Mapping[str, Any], overlay: Mapping[str, Any]) -> Scene:
    """Apply a partial scene overlay (fields, optional goal and matching identity)."""
    fields = _scene_fields(base)
    overlay = _mapping(overlay, "overlay")
    extras = set(overlay) - {"fields", "goal", "schema_version", "profile"}
    if extras:
        key = min(extras, key=repr)
        raise WorkflowError("unsupported_overlay", f"不能覆盖未定义或受保护的场景属性 {key!r}")
    for key in ("schema_version", "profile"):
        if key in overlay and (type(overlay[key]) is not type(base[key]) or overlay[key] != base[key]):
            raise WorkflowError("scene_mismatch", "叠加层不能改变场景版本或类型", key)
    goal = overlay.get("goal", base["goal"])
    _check_goal(goal)
    merged = merge_fields(fields, overlay.get("fields"))
    result = deepcopy(dict(base))
    return {**result, "fields": merged, "goal": goal}


def diff_scenes(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return sorted, independent snapshots of changed fields and root metadata."""
    before_fields = _scene_fields(before)
    after_fields = _scene_fields(after)
    diffs = []
    for left, right, exclude in (
        (before, after, {"fields"}),
        (before_fields, after_fields, set()),
    ):
        for key in (set(left) | set(right)) - exclude:
            old, new = left.get(key), right.get(key)
            if key in left and key in right and _value_key(old, key) == _value_key(new, key):
                continue
            diffs.append({"path": key, "before": deepcopy(old), "after": deepcopy(new)})
    return sorted(diffs, key=lambda entry: entry["path"])


def _sample_indices(size: int, count: int, rng: random.Random) -> list[int]:
    """Floyd's sampler; never constructs the population, even above sys.maxsize."""
    seen: set[int] = set()
    indices = []
    for right in range(size - count, size):
        pick = rng.randrange(right + 1)
        index = right if pick in seen else pick
        seen.add(index)
        indices.append(index)
    rng.shuffle(indices)
    return indices


def variants(
    scene: Mapping[str, Any],
    options: Mapping[str, list[Any]],
    count: int,
    seed: int,
) -> list[Scene]:
    """Sample independent, distinct variants, excluding a fully unchanged scene."""
    fields = _scene_fields(scene)
    options = _mapping(options, "options")
    if type(count) is not int or not 1 <= count <= MAX_VARIANTS:
        raise WorkflowError("invalid_count", f"候选数量必须是 1 至 {MAX_VARIANTS} 的整数")
    if type(seed) is not int:
        raise WorkflowError("invalid_seed", "种子必须是整数")
    if not options:
        raise WorkflowError("invalid_options", "至少需要一个变化维度")
    _no_overlap(options)

    axes: list[tuple[str, list[Any], int | None]] = []
    size, baseline_rank = 1, 0
    baseline_in_options = True
    for path in sorted(options):
        record = _find_field(fields, path)
        if record["status"] != "variable" or record.get("locked"):
            raise WorkflowError("non_variable_axis", "仅未锁定的可变字段可作为变化维度", path)
        options_for_path = options[path]
        if not isinstance(options_for_path, list) or not options_for_path:
            raise WorkflowError("invalid_options", "每个变化维度需要非空 JSON 数组", path)

        baseline = _value_key(record["value"], path)
        choices: list[Any] = []
        seen: set[Any] = set()
        baseline_position = None
        for option in options_for_path:
            key = _active_value_key(option, path)
            if key in seen:
                continue
            if key == baseline:
                baseline_position = len(choices)
            choices.append(option)
            seen.add(key)
        if baseline_position is None:
            baseline_in_options = False
        baseline_rank = baseline_rank * len(choices) + (baseline_position or 0)
        size *= len(choices)
        axes.append((path, choices, baseline_position))

    available = size - int(baseline_in_options)
    if count > available:
        raise WorkflowError("insufficient_variants", f"有 {available} 个不重复且不同于原图的组合，少于请求的 {count} 个")

    result = []
    for rank in _sample_indices(available, count, random.Random(seed)):
        if baseline_in_options and rank >= baseline_rank:
            rank += 1
        new_scene = deepcopy(dict(scene))
        for path, choices, baseline_position in reversed(axes):
            rank, position = divmod(rank, len(choices))
            _assign(
                new_scene["fields"][path],
                choices[position],
                changed=position != baseline_position,
            )
        result.append(new_scene)
    return result
