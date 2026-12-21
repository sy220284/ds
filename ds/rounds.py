"""Start an independent prompt from authored values, not old constraints."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import re
from typing import Any

from .workflow import ACTIVE, WorkflowError, _check_goal, _scene_fields, revise_scene

__all__ = ["start_round"]

_PHYSIOLOGY = re.compile(r"(?:subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.physiology")


def _declared_physiology(fields: Mapping) -> set[str]:
    # Use the same declaration rules as SceneSpec, not a prefix heuristic:
    # an unknown subjects.<id>.invented_key cannot register a new person.
    from .compiler import _ALIAS_RE, _SUBJECT_RE

    result = {f"subjects.{match[1]}.physiology" for path in fields
              if (match := _SUBJECT_RE.fullmatch(path))}
    if any(_ALIAS_RE.fullmatch(path) for path in fields):
        result.add("character.physiology")
    return result


def start_round(
    scene: dict[str, Any], goal: str, *, changes: dict[str, Any] | None = None,
    lock: tuple[str, ...] | list[str] = (),
) -> dict[str, Any]:
    """Fork a single prompt. Do not alter the original scene or global state.

    Visual values and current reference declarations can be reused. Field
    locks, cast policies, old series/shot directives and physiology do not propagate.
    Physiology may be explicitly re-authored for a declared subject.
    A continuing shot or series should use the original revise/series route.
    """
    original_fields = _scene_fields(scene)
    _check_goal(goal)
    if type(lock) not in (tuple, list) or any(type(path) is not str or not path for path in lock):
        raise WorkflowError("round_invalid_locks", "本轮锁定需要明确的字段路径列表。", "lock")
    if len(set(lock)) != len(lock):
        raise WorkflowError("round_duplicate_lock", "同一个字段只锁定一次。", "lock")
    result = deepcopy(scene)
    result["goal"] = goal
    fields = result["fields"]
    for path, record in list(fields.items()):
        if _PHYSIOLOGY.fullmatch(path):
            # A physical cue belongs to that past instant, including its prior
            # unknown/not-applicable state, source and any old one-frame lock.
            fields.pop(path)
        else:
            record.pop("locked", None)
    # The previous continuity clause can refer to prior lock budgets or
    # ask to remain the same in natural language. Neither belongs to a
    # new, explicitly independent prompt.
    fields.pop("continuity", None)
    coherence = result.get("coherence")
    if type(coherence) is dict:
        coherence.pop("fixed", None)
        if not coherence:
            result.pop("coherence")
    production = result.get("production")
    if type(production) is dict:
        production.pop("timeline", None)
        production.pop("reference_edits", None)
        cast = production.get("cast")
        if type(cast) is dict:
            for record in cast.values():
                if type(record) is dict:
                    record.pop("fixed", None)
                    record.pop("approved_changes", None)
        blocking = production.get("blocking")
        if type(blocking) is dict:
            blocking.pop("frame_action", None)
            actors = blocking.get("actors")
            if type(actors) is dict and type(changes) is dict:
                for identity, record in list(actors.items()):
                    path = "character.action" if identity == "main" and "character.action" in fields else f"subjects.{identity}.action"
                    if (type(record) is dict and "action_stage" in record and path in changes
                            and fields.get(path, {}).get("value") != changes[path]):
                        record.pop("action_stage")
                        if not record:
                            actors.pop(identity)
        if not production:
            result.pop("production")

    physiology_changes = (
        {path for path in changes if type(path) is str and _PHYSIOLOGY.fullmatch(path)}
        if isinstance(changes, Mapping) else set()
    )
    physiology_locks = {path for path in lock if _PHYSIOLOGY.fullmatch(path)}
    allowed_physiology = _declared_physiology(original_fields) if physiology_changes or physiology_locks else set()
    if changes is not None:
        # Prepare only this one optional leaf; all normal revise validations
        # still run, including unknown/deep paths and invalid values.
        for path in sorted(physiology_changes & allowed_physiology):
            fields[path] = {"status": "unknown", "value": None}
        result = revise_scene(result, changes)
        fields = result["fields"]
    for path in lock:
        if path not in fields:
            if path in allowed_physiology:
                raise WorkflowError("round_lock_requires_value", "先给本轮生理表现明确的值，再锁定。", path)
            raise WorkflowError("round_unknown_lock", "只能锁定这次规格中的已有字段。", path)
        record = fields[path]
        if record.get("status") not in ACTIVE:
            raise WorkflowError("round_lock_requires_value", "先给本轮字段明确的值，再锁定。", path)
        if record["status"] == "variable":
            record["status"] = "specified"
        record["locked"] = True
    return result
