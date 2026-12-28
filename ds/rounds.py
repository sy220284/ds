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
    from .core.scene_contract import _ALIAS_RE, _SUBJECT_RE

    result = {f"subjects.{match[1]}.physiology" for path in fields
              if (match := _SUBJECT_RE.fullmatch(path))}
    if any(_ALIAS_RE.fullmatch(path) for path in fields):
        result.add("character.physiology")
    return result


def _drop_superseded_cast_hair(scene: dict, previous: Mapping, changes: Mapping, decisions: Mapping) -> None:
    """Remove only the old cast hair cue explicitly replaced in this round."""
    from .core.scene_contract import _SUBJECT_RE
    from .identity_contract import _appearance_key

    production = scene.get("production")
    cast = production.get("cast") if type(production) is dict else None
    if type(cast) is not dict:
        return
    for path in changes:
        match = _SUBJECT_RE.fullmatch(path)
        actor = "main" if path == "character.hair" else match[1] if match and match[2] == "hair" else None
        record = cast.get(actor)
        # A narrow hair edit may already have an explicit new-round cast decision.
        if "hair" in decisions.get(actor, {}) or type(record) is not dict or "hair" not in record:
            continue
        old = _appearance_key(previous[path].get("value"))
        current = _appearance_key(scene["fields"][path]["value"])
        if current != old and current != _appearance_key(record["hair"]):
            # Keep the identity record and its other axes exactly as authored.
            # Do not copy arbitrary SceneSpec prose into identity metadata.
            record.pop("hair")



def _resolve_cast_appearance(scene: dict, previous: Mapping, changes: Mapping, decisions: Any) -> None:
    """Resolve changed static authoring axes to existing cast features explicitly."""
    from .core.scene_contract import _ALIAS_RE, _SUBJECT_RE
    from .appearance_controls import _CAST_AXIS
    from .identity_contract import _appearance_key, _detail

    production = scene.get('production')
    cast = production.get('cast') if type(production) is dict else None
    required = {}
    if type(cast) is dict:
        for path in changes:
            match = _SUBJECT_RE.fullmatch(path)
            alias = _ALIAS_RE.fullmatch(path)
            subject, axis = ('main', alias[1]) if alias else (match[1], match[2]) if match else (None, None)
            # Broad hair already has a long-standing explicit supersession rule;
            # its finer stable axes use the same cast ownership as lock guards.
            if subject is None or axis == 'hair' or axis not in _CAST_AXIS:
                continue
            if _appearance_key(previous[path].get('value')) == _appearance_key(scene['fields'][path]['value']):
                continue
            record = cast.get(subject)
            if type(record) is dict:
                axes = set(record) & set(_CAST_AXIS[axis])
                if axes:
                    required.setdefault(subject, set()).update(axes)
    choices = {} if decisions is None else decisions
    if type(choices) is not dict or any(type(value) is not dict for value in choices.values()):
        raise WorkflowError('round_invalid_cast_decisions', '身份决策须按主体和已有身份轴声明。', 'cast_decisions')
    missing = sorted(f'{actor}.{axis}' for actor, axes in required.items() for axis in axes - choices.get(actor, {}).keys())
    extra = sorted(f'{actor}.{axis}' for actor, axes in choices.items() for axis in axes.keys() - required.get(actor, set()))
    if extra or set(choices) - required.keys():
        raise WorkflowError('round_invalid_cast_decisions', '只能决定本轮已改写外貌涉及的已有身份轴。', 'cast_decisions', details={'extra':extra})
    if missing:
        raise WorkflowError('round_cast_decisions_required', '新外貌涉及既有身份档案；明确每项 keep、clear 或 {replace: 新细节}，避免同时输出新旧外貌。', 'cast_decisions', details={'missing':missing})
    for actor, axes in choices.items():
        for axis, decision in axes.items():
            if decision == 'keep':
                continue
            if decision == 'clear':
                cast[actor].pop(axis)
            elif type(decision) is dict and set(decision) == {'replace'} and _detail(decision['replace']):
                cast[actor][axis] = deepcopy(decision['replace'])
            else:
                raise WorkflowError('round_invalid_cast_decisions', '使用 keep、clear 或 {replace: 有效可见细节}。', f'cast_decisions.{actor}.{axis}')

def _carry_unresolved_goal_reviews(before: Mapping, after: dict) -> None:
    """Keep only old, unquoted field fragments still at odds with this round."""
    prior = before.get("provenance", {})
    reviews = prior.get("goal_review", [])
    if not reviews:
        return
    from .scene_context import _contains_unquoted, _goal_fragments
    from .goal_claims import control_value, equivalent, goal_claims

    unresolved = []
    claims = None
    for row in reviews:
        path = row["path"]
        record = after["fields"].get(path, {})
        active = record.get("status") in ACTIVE
        fragments = _goal_fragments(path, record.get("value")) if active else []
        control = control_value(path, record)
        pending = []
        for fragment in row["previous_fragments"]:
            if not _contains_unquoted(after["goal"], fragment):
                continue
            # Only the same owning field can restore a textual fact, with
            # the same literal boundary contract used by goal edits.
            if any(_contains_unquoted(value, fragment) for value in fragments):
                continue
            if control is not None:
                if claims is None:
                    claims = goal_claims(after)
                if any(claim.path == path and fragment in (claim.phrase, claim.token)
                       and equivalent(path, claim.value, control) for claim in claims):
                    continue
            pending.append(fragment)
        if pending:
            unresolved.append({"path": path, "previous_fragments": pending})
    if unresolved:
        provenance = after.setdefault("provenance", {"original_goal": prior["original_goal"]})
        provenance["goal_review"] = unresolved


def start_round(
    scene: dict[str, Any], goal: str, *, changes: dict[str, Any] | None = None,
    lock: tuple[str, ...] | list[str] = (),
    cast_decisions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fork a single prompt. Do not alter the original scene or global state.

    Visual values and current reference declarations can be reused. Field
    locks, cast policies, old series/shot directives and physiology do not propagate.
    Physiology may be explicitly re-authored for a declared subject. Changed
    static identity details resolve any corresponding existing cast features
    by explicit decisions, rather than retaining conflicting prior cues. An
    explicitly replaced broad hair field supersedes a differing cast hair cue.
    A continuing shot or series should use the original revise/series route.
    """
    original_fields = _scene_fields(scene)
    _check_goal(goal)
    if isinstance(changes, Mapping) and "goal" in changes and changes["goal"] != goal:
        raise WorkflowError("round_goal_conflict", "新一轮目标与 changes.goal 不一致；只指定一个目标。", "goal")
    if type(lock) not in (tuple, list) or any(type(path) is not str or not path for path in lock):
        raise WorkflowError("round_invalid_locks", "本轮锁定需要明确的字段路径列表。", "lock")
    if len(set(lock)) != len(lock):
        raise WorkflowError("round_duplicate_lock", "同一个字段只锁定一次。", "lock")
    result = deepcopy(scene)
    result["goal"] = goal
    result.pop("provenance", None)
    fields = result["fields"]
    from .default_lifecycle import reconcile_default_lifecycle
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
        # The independent-round --goal already explicitly confirms the new context.
        result = revise_scene(result, {"goal":goal, **changes}, _defer_default_lifecycle=True)
        fields = result["fields"]
    _resolve_cast_appearance(result, original_fields, changes or {}, cast_decisions)
    if changes is not None:
        _drop_superseded_cast_hair(result, original_fields, changes, cast_decisions or {})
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
    reconcile_default_lifecycle(scene, result, explicit_paths=(*lock, *(changes or {})))
    from .flow_contract import refresh_intent_review
    from .method_parameter_receipts import preserve_unchanged_parameter_receipts
    refresh_intent_review(scene, result, explicit_purpose=True)
    # A new independent round is not a way to discard a still contradictory
    # setting/medium/control. Preserve just the prior brief as a draft witness
    # when the retained values demonstrably conflict; old locks are unaffected.
    from .scene_context import edited_goal_conflicts
    prior_provenance = scene.get("provenance")
    prior_goal = (prior_provenance.get("original_goal", scene["goal"])
                  if isinstance(prior_provenance, dict) else scene["goal"])
    if edited_goal_conflicts(result, prior_goal=prior_goal):
        result.setdefault("provenance", {"original_goal": prior_goal})

    # A new goal may resolve a prior review, but a punctuation or prose edit
    # is not evidence that a still-mentioned, mismatched field was repaired.
    _carry_unresolved_goal_reviews(scene, result)
    preserve_unchanged_parameter_receipts(scene, result)
    return result
