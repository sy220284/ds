"""Local, copy-on-write workflow operations on JSON SceneSpec v1 objects."""

from __future__ import annotations

import math
import random
import re
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from copy import deepcopy
from typing import Any

from .appearance_controls import appearance_lock_owner
from .scene_context import revise_goal_context

Scene = dict[str, Any]
Record = dict[str, Any]
ACTIVE = frozenset({"specified", "inherited", "variable"})
INACTIVE = frozenset({"unknown", "not_applicable"})
PROFILES = frozenset({"portrait", "scene", "product"})
MAX_VARIANTS = 1000
MAX_VARIANT_CHECKS = 4096
_PATH_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_][A-Za-z0-9_-]*)*")


class WorkflowError(ValueError):
    """A stable machine code and optional dot path, plus a human message."""

    def __init__(
        self, code: str, message: str, path: str | None = None, *,
        details: dict[str, Any] | None = None,
    ):
        self.code = code
        self.path = path
        self.details = details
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
    # Transactions may repair stale semantic values, but malformed metadata
    # must never reach downstream services that assume its structural shape.
    from .scene_context import provenance_issues
    malformed = [row for row in provenance_issues(dict(scene)) if row["code"] == "INVALID_PROVENANCE"]
    if malformed:
        raise WorkflowError("invalid_scene", malformed[0]["message"], "provenance", details={"issues": malformed})
    for name in ("coherence", "production"):
        if name in scene and not isinstance(scene[name], Mapping):
            raise WorkflowError("invalid_scene", "制作或一致性模块必须为 JSON 对象", name)
    if "refs" in scene and not isinstance(scene["refs"], list):
        raise WorkflowError("invalid_scene", "引用须为数组", "refs")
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
    unlock: Iterable[str] = (), *,
    _defer_default_lifecycle: bool = False,
    _defer_atlas_reframe: bool = False,
) -> Scene:
    """Set existing fields and/or goal atomically; unlock applies to this edit only."""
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
        if path == "goal":
            _check_goal(value)
            continue
        record = _find_field(fields, path)
        if record["status"] == "not_applicable":
            raise WorkflowError("not_applicable", "不适用字段不能直接填写", path)
        if record.get("locked") and path not in unlocked:
            raise WorkflowError("locked_field", "字段已锁定，需要显式指定完整解锁路径", path)
        modified[path] = (
            _active_value_key(value, path) != _value_key(record.get("value"), path)
        )
        if modified[path] and (owner := appearance_lock_owner(scene, path)):
            raise WorkflowError("locked_field", "该外貌细节受上级字段或身份规格保护", path, details={"related_path": owner})

    result = deepcopy(dict(scene))
    for path, value in changes.items():
        if path != "goal":
            _assign(result["fields"][path], value, changed=modified[path])
    from .person_defaults import discard_default_hair
    discard_default_hair(result["fields"], result)
    revise_goal_context(dict(scene), result, dict(changes))
    from .default_lifecycle import claim_field, reconcile_default_lifecycle, replaceable_default, replaceable_shot_composition, require_atlas_reframe
    if not _defer_atlas_reframe:
        require_atlas_reframe(scene, result, changes)
    for path in changes:
        if replaceable_default(scene, path):
            claim_field(result, path)
        elif path == "composition" and replaceable_shot_composition(scene):
            result["fields"][path].pop("source", None)
    if not _defer_default_lifecycle:
        reconcile_default_lifecycle(scene, result, explicit_paths=changes)
    _require_scene_goal_decision(scene, result, changes)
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


def merge_scenes(base: Mapping[str, Any], overlay: Mapping[str, Any], *,
                 preserve_goal: bool = False, replace_goal: bool = False) -> Scene:
    """Apply fields; an overlay goal is not author permission to replace the goal.

    Default exact field-literal synchronization remains available. Strict
    preservation additionally rejects any submitted different goal or sync;
    explicit replacement authorizes the supplied goal, not a guessed one.
    """
    if preserve_goal and replace_goal:
        raise WorkflowError("goal_policy_conflict", "--preserve-goal 与 --replace-goal 互斥。", "goal")
    fields = _scene_fields(base)
    overlay = _mapping(overlay, "overlay")
    extras = set(overlay) - {"fields", "goal", "schema_version", "profile"}
    if extras:
        key = min(extras, key=repr)
        raise WorkflowError("unsupported_overlay", f"不能覆盖未定义或受保护的场景属性 {key!r}")
    for key in ("schema_version", "profile"):
        if key in overlay and (type(overlay[key]) is not type(base[key]) or overlay[key] != base[key]):
            raise WorkflowError("scene_mismatch", "叠加层不能改变场景版本或类型", key)
    submitted_goal = overlay.get("goal", base["goal"])
    _check_goal(submitted_goal)
    if replace_goal and "goal" not in overlay:
        raise WorkflowError("overlay_goal_required", "--replace-goal 需要明确提供 overlay.goal。", "goal")
    if preserve_goal and submitted_goal != base["goal"]:
        raise WorkflowError("goal_change_not_allowed", "--preserve-goal 不接受不同的叠加目标；移除 overlay.goal 或明确选择 --replace-goal。", "goal")
    goal = submitted_goal if replace_goal else base["goal"]
    merged = merge_fields(fields, overlay.get("fields"))
    for path in overlay["fields"]:
        owner = appearance_lock_owner(base, path)
        if owner and _value_key(merged[path].get("value"), path) != _value_key(fields.get(path, {}).get("value"), path):
            raise WorkflowError("locked_field", "该外貌细节受上级字段或身份规格保护", path, details={"related_path": owner})
    result = deepcopy(dict(base))
    result.update(fields=merged, goal=goal)
    # Include explicitly cleared values in the same context transaction; an
    # inactive overlay may withdraw an exact description still named in goal.
    revised_values = {path: record.get("value") for path, record in merged.items()
                      if path in fields and path in overlay["fields"]}
    if replace_goal:
        revised_values["goal"] = goal
    revise_goal_context(dict(base), result, revised_values)
    from .default_lifecycle import reconcile_default_lifecycle, require_atlas_reframe
    explicit_paths = [path for path, row in overlay["fields"].items() if row.get("status") != "unknown"]
    require_atlas_reframe(base, result, explicit_paths)
    reconcile_default_lifecycle(base, result, explicit_paths=explicit_paths)
    if preserve_goal and result['goal'] != base['goal']:
        raise WorkflowError('goal_change_not_allowed', '字段叠加将同步修改原目标；请明确检查 goal 或移除 --preserve-goal。', 'goal')
    _require_scene_goal_decision(base, result, revised_values, merge=True)
    if not replace_goal:
        from .scene_context import goal_literal_review, provenance_issues
        # A proven atomic textual synchronization can reuse an old fragment
        # as another field's new value; do not mistake that for a stale goal.
        # Unchanged goals still require the canonical removed-literal check.
        review = goal_literal_review(dict(base), result) if result["goal"] == base["goal"] else None
        stale = [issue for issue in provenance_issues(result) if issue["code"] == "GOAL_STALE_VALUE"]
        if review or stale:
            details = review or {"related_path": stale[0]["related_path"], "issues": stale,
                                 "next_action": "revise_goal_or_field_explicitly"}
            raise WorkflowError("goal_context_review_required",
                                "叠加字段会移除 goal 引用的原描述，无法证明目标已同步。请用 ds revise 明确修订目标与字段，或确认 overlay.goal 后使用 --replace-goal。",
                                "goal", details=details)
    from .method_parameter_receipts import preserve_unchanged_parameter_receipts
    preserve_unchanged_parameter_receipts(dict(base), result)
    return result


def _require_scene_goal_decision(before: Mapping, after: Mapping, changes: Mapping, *, merge: bool = False) -> None:
    """Changing an authored setting needs an explicitly considered goal.

    Preserve established exact-literal synchronization. When the old setting
    has no synchronizable wording in the goal, do not guess a new intent or
    silently reuse a possibly stale brief. Even keeping the same goal is a
    valid explicit decision. Filling an unknown scene is not a relocation.
    """
    if 'scene' not in changes:
        return
    from .scene_context import scene_replacement_review
    review=scene_replacement_review(dict(before),dict(after),goal_decision=changes.get('goal'))
    if not review:
        return
    message = ('场景已变，但无法证明原目标的场景描述已同步。请确认 overlay.goal 后使用 --replace-goal，或用 ds revise 明确修订 goal 与字段。'
               if merge else '场景已变，但无法证明原目标的场景描述已同步。请在同一次修订中明确填写 goal（也可确认保留原文）。')
    raise WorkflowError('goal_context_review_required', message,
                        'goal', details=review)


def scene_edit_receipt(before: Mapping, after: Mapping, *, operation: str, explicit_goal: bool,
                       ignored_overlay_goal: bool = False) -> dict:
    """Opt-in read-only mutation receipt, with no new SceneSpec attributes."""
    changed = before['goal'] != after['goal']
    authorization = ('explicit_overlay_goal' if operation == 'merge' else 'explicit_goal_revision') if explicit_goal else (
        'literal_field_synchronization' if changed else 'preserved')
    goal = {'before':before['goal'],'after':after['goal'],'changed':changed,'authorization':authorization}
    if ignored_overlay_goal:
        goal['ignored_overlay_goal'] = True
    from .default_lifecycle import lifecycle_receipt
    defaults = lifecycle_receipt(before, after)
    return {'ok': True, 'scope':'authored_scene_edit', 'scene':deepcopy(after),
            'receipt':{'operation': operation,
                       'goal':goal,
                       **({'default_lifecycle':defaults} if defaults else {}),
                       'changed_paths':[row['path'] for row in diff_scenes(before, after)],
                       'actual_image':'not_inspected'}}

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


def _rejection_issues(report: Mapping[str, Any]) -> list[dict[str, str]]:
    issues = report.get("issues", ())
    errors = [issue for issue in issues if issue.get("severity") == "error"]
    if any(issue.get("code") == "COORDINATION_REVIEW_REQUIRED" for issue in errors):
        # Retain the concrete blockers behind the coordination envelope, not
        # ordinary advisory warnings. This makes failed variant searches
        # actionable without promoting unrelated suggestions to hard errors.
        from .frame_coordination import coordination_status
        errors.extend(issue for issue in issues if issue.get("severity") != "error"
                      and coordination_status([issue]) == "needs_review")
    return errors


def _variant_search(
    scene: Mapping[str, Any],
    options: Mapping[str, list[Any]],
    count: int,
    seed: int,
    *,
    validator: Callable[[Scene], Mapping[str, Any]] | None = None,
    report: bool = False,
) -> list[Scene] | dict:
    """Sample independent variants, optionally checking and refilling invalid draws.

    The validator returns a report with `ok` and compiler-style `issues`.
    No validator preserves the original structural-only library behavior.
    """
    fields = _scene_fields(scene)
    options = _mapping(options, "options")
    if type(count) is not int or not 1 <= count <= MAX_VARIANTS:
        raise WorkflowError("invalid_count", f"候选数量必须是 1 至 {MAX_VARIANTS} 的整数")
    if type(seed) is not int:
        raise WorkflowError("invalid_seed", "种子必须是整数")
    if not options:
        raise WorkflowError("invalid_options", "至少需要一个变化维度")
    _no_overlap(options)
    if validator is not None:
        base = validator(dict(scene))
        if not base["ok"]:
            raise WorkflowError(
                "invalid_variants_base", "场景底稿含有校验错误；先修正底稿，再生成变体。", "scene",
                details={"issues": _rejection_issues(base), "coverage": base.get("coverage")},
            )

    axes: list[tuple[str, list[Any], int | None]] = []
    size, baseline_rank = 1, 0
    baseline_in_options = True
    for path in sorted(options):
        record = _find_field(fields, path)
        if owner := appearance_lock_owner(scene, path):
            raise WorkflowError("locked_field", "该外貌细节受上级字段或身份规格保护", path, details={"related_path": owner})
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
    def envelope(candidates, *, examined, rejected, exhausted, search_limit, error=None, common_issues=(), suggestions=()):
        return {'ok':error is None, 'status':error['code'] if error else 'complete',
                'scope':'authored_candidate_search', 'seed':seed, 'variants':candidates,
                'validation_mode':'provided_validator' if validator is not None else 'structural_only',
                'axes':[{'path':path,'distinct_options':len(choices),'baseline_included':baseline_position is not None}
                        for path,choices,baseline_position in axes],
                'stats':{'requested':count,'available':available,'examined':examined,
                         'valid':examined-rejected if examined or not available else None,
                         'rejected':rejected,'returned':len(candidates),
                         'exhausted':exhausted,'search_limit':search_limit},
                'common_issues':list(common_issues),'suggestions':list(suggestions),
                **({'error':error} if error else {}), 'actual_image':'not_inspected'}
    if count > available:
        if report:
            return envelope([],examined=0,rejected=0,exhausted=available==0,search_limit=0,
                            error={'code':'insufficient_variants','message':f'仅有 {available} 个非基准、不重复组合，少于请求的 {count} 个。'},
                            suggestions=['add_distinct_options','reduce_count'])
        raise WorkflowError(
            "insufficient_variants", f"有 {available} 个不重复且不同于原图的组合，少于请求的 {count} 个",
            details={
                "requested": count, "available": available, "examined": 0,
                "valid": None, "rejected": 0, "exhausted": False,
                "suggestions": ["add_distinct_options", "reduce_count"],
            },
        )

    def make_candidate(rank: int) -> Scene:
        if baseline_in_options and rank >= baseline_rank:
            rank += 1
        candidate = deepcopy(dict(scene))
        changes = {}
        for path, choices, baseline_position in reversed(axes):
            rank, position = divmod(rank, len(choices))
            if position != baseline_position:
                changes[path] = choices[position]
                _assign(candidate["fields"][path], choices[position], changed=True)
        revise_goal_context(dict(scene), candidate, changes)
        from .default_lifecycle import reconcile_default_lifecycle, require_atlas_reframe
        require_atlas_reframe(scene, candidate, changes)
        reconcile_default_lifecycle(scene, candidate, explicit_paths=options)
        _require_scene_goal_decision(scene, candidate, changes)
        return candidate

    rng = random.Random(seed)
    initial_ranks = _sample_indices(available, count, rng)
    budget = min(available, MAX_VARIANT_CHECKS, max(64, count * 8))
    accepted: list[Scene] = []
    rejections: Counter[tuple[str, str]] = Counter()
    messages: dict[tuple[str, str], str] = {}
    examined = 0

    def check(rank: int) -> None:
        nonlocal examined
        examined += 1
        try:
            candidate = make_candidate(rank)
        except WorkflowError as exc:
            if exc.code not in ('goal_context_review_required', 'atlas_reframe_required'):
                raise
            validation = {'ok': False, 'issues':[{'severity':'error','code':exc.code,
                           'path':exc.path or 'goal','message':str(exc)}]}
        else:
            validation = validator(candidate) if validator is not None else {'ok': True}
            if validation['ok']:
                accepted.append(candidate)
                return
        errors = {}
        for issue in _rejection_issues(validation):
            key = issue["path"], issue["code"]
            errors.setdefault(key, issue.get("message", ""))
        rejections.update(errors.keys())
        for key, message in errors.items():
            messages.setdefault(key, message)

    def summarize_rejections():
        return [{"path": path, "code": code, "count": rejected, "message": messages[(path, code)]}
                for (path, code), rejected in sorted(rejections.items(), key=lambda item: (-item[1], item[0]))[:8]]

    for rank in initial_ranks:
        check(rank)
    if len(accepted) == count:
        return envelope(accepted,examined=examined,rejected=examined-len(accepted),exhausted=examined==available,search_limit=budget,common_issues=summarize_rejections()) if report else accepted

    # Translate a sample from the complement of the initial ranks to the
    # original rank space. Removing k earlier points shifts an index by k.
    skip_edges = [rank - index for index, rank in enumerate(sorted(initial_ranks))]
    for rank in _sample_indices(available - count, budget - count, rng):
        check(rank + bisect_right(skip_edges, rank))
        if len(accepted) == count:
            return envelope(accepted,examined=examined,rejected=examined-len(accepted),exhausted=examined==available,search_limit=budget,common_issues=summarize_rejections()) if report else accepted

    exhausted = examined == available
    summary = summarize_rejections()
    suggestions = ['adjust_options' if exhausted else 'narrow_options','reduce_count']
    if any(row['code']=='goal_context_review_required' for row in summary):
        suggestions.append('use_series_plan_with_explicit_goal')
    if any(row['code']=='atlas_reframe_required' for row in summary):
        suggestions.append('reframe')
    if any(row['code']=='INTENT_CONFIRMATION_REQUIRED' for row in summary):
        suggestions.append('revise_and_confirm_intent')
    if report:
        return envelope([],examined=examined,rejected=examined-len(accepted),exhausted=exhausted,search_limit=budget,
                        error={'code':'insufficient_valid_variants' if exhausted else 'variant_search_limit',
                               'message': f'检查 {examined} 个组合，找到 {len(accepted)} 个有效候选，少于请求的 {count} 个；未返回部分集合。'},
                        common_issues=summary,suggestions=suggestions)
    raise WorkflowError(
        "insufficient_valid_variants" if exhausted else "variant_search_limit",
        (f"已查完 {examined} 个组合，仅有 {len(accepted)} 个通过校验，少于请求的 {count} 个；调整候选值或减少数量。"
         if exhausted else
         f"校验到搜索上限 {budget} 个组合，找到 {len(accepted)} 个有效变体，未达到请求的 {count} 个；缩小候选范围或减少数量。"),
        details={
            "requested": count, "available": available, "examined": examined,
            "valid": len(accepted), "rejected": examined - len(accepted),
            "search_limit": budget, "exhausted": exhausted, "common_issues": summary,
            "suggestions": suggestions,
        },
    )


def variants(
    scene: Mapping[str, Any], options: Mapping[str, list[Any]], count: int, seed: int, *,
    validator: Callable[[Scene], Mapping[str, Any]] | None = None, report: bool = False,
) -> list[Scene] | dict:
    """Legacy list or opt-in count/error envelope; no partial candidate output."""
    try:
        return _variant_search(scene, options, count, seed, validator=validator, report=report)
    except WorkflowError as exc:
        if not report:
            raise
        return {'ok':False,'status':exc.code,'scope':'authored_candidate_search','seed':seed,
                'validation_mode':'provided_validator' if validator is not None else 'structural_only',
                'variants':[], 'axes':[],
                'stats':{'requested':count,'returned':0,'available':None,'examined':0,
                         'valid':None,'rejected':0,'exhausted':False,'search_limit':0},
                'suggestions':['correct_scene_or_options'], 'common_issues':[],
                'actual_image':'not_inspected', 'error':{'code':exc.code,'message':str(exc),
                                                     'path':exc.path,'details':exc.details}}
