"""Shared, explicit scene roster primitives for selection contracts.

No actor IDs or counts are inferred from authored drawing instructions.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from itertools import product

from .core.scene_contract import _ALIAS_RE, _SUBJECT_RE


# Exact, reviewed choice-specific actor requirements. Keep them in the same
# canonical contract as the registry's explicit min_actors_by_choice, so a
# parameter advisor and the actual renderer/application cannot disagree.
ACTOR_CHOICES = {
    'atl-04-7d2bebc94d76': {'figure_relation': {'身体朝同一斜向伸展': 1, '面部避开斜线边缘': 1}},
    'atl-13-bd4091831155': {'reveal': {'周边人物': 1}},
    'atl-19-48605ced8bd8': {'reset': {'用一个全景重新交代人物位置': 1}},
    'ds-singleframe-circular-horizon': {'relation': {'圆形居中但人物错位': 1}},
    'atl-13-0682a44c0bc4': {'anchor': {'人物头肩所在区域': 1}},
    'atl-13-e0ff6ac57af5': {'anchor': {'主体眼睛': 1, '主体手部': 1}},
    'atl-13-f4209da30ba7': {'from': {'前景手部': 1, '中景面部': 1},
                            'to': {'前景手部': 1, '中景面部': 1}},
    'atl-14-f595550aeeda': {'space': {'人物视线方向': 1}},
    'atl-19-c77a69885b49': {'cut_phase': {'手与道具刚接触的一刻': 1}},
}


def actor_path_parts(path: str) -> tuple[str, str] | None:
    """The declared field grammar, not arbitrary subjects-prefixed text."""
    if not isinstance(path, str):
        return None
    if member := _SUBJECT_RE.fullmatch(path):
        return member[1], member[2]
    if legacy := _ALIAS_RE.fullmatch(path):
        return "main", legacy[1]
    return None


def actor_owners(fields: object) -> dict[str, str]:
    """Map real declared actors to their actual storage prefixes.

    The legacy single-character representation is a different spelling of
    actor main, not an additional actor. Mixed representations are invalid
    SceneSpecs and never provide a resolvable owner for a mutation.
    """
    if not isinstance(fields, Mapping):
        return {}
    named = {}
    legacy = False
    for path in fields:
        if parts := actor_path_parts(path):
            actor, _ = parts
            if path.startswith("character."):
                legacy = True
            else:
                named[actor] = f"subjects.{actor}"
    if legacy:
        return {} if named else {"main": "character"}
    return named


def scene_actor_ids(scene: dict) -> set[str]:
    return set(actor_owners(scene['fields']))


def canonical_actor_prefix(prefix: str) -> str:
    """Comparable owner prefix for typed visibility parts as well as fields."""
    return "subjects.main" if prefix == "character" else prefix


def canonical_actor_path(path: str) -> str:
    """Compare aliases without changing the stored SceneSpec representation."""
    if parts := actor_path_parts(path):
        actor, axis = parts
        return f"subjects.{actor}.{axis}"
    return path


def stored_actor_path(fields: object, path: str) -> str:
    """Resolve the actual path for a declared actor (including omitted axes).

    Unknown/unbound paths are left unchanged for the caller's own validation;
    never fabricate an owner or migrate a legacy scene by writing a new key.
    """
    if parts := actor_path_parts(path):
        actor, axis = parts
        if prefix := actor_owners(fields).get(actor):
            return f"{prefix}.{axis}"
    return path


def resolve_method_path(fields: object, template: str, subject: str | None) -> str:
    return stored_actor_path(fields, template.replace("{subject}", subject or ""))


def actor_count_matches(actors: set[str], requirements: dict) -> bool:
    return requirements.get('min_actors', 0) <= len(actors) <= requirements.get('max_actors', 64)


def method_requirements(record: dict, values: dict | None = None) -> dict:
    """Resolve registered actor dependencies, including existing actor_* inputs."""
    requirements = dict(record.get("requirements", {}))
    actor_parameters = requirements.get("actor_parameters", [name for name in sorted(record["params"])
                                                               if re.fullmatch(r"actor_[a-z]", name)])
    subject_required = any("{subject}" in path for path in (record["target"], *record.get("writes", {})))
    # method_schema exposes both the default selection minimum and the
    # unconditional minimum; re-evaluating its record must not freeze the
    # former as the latter.
    base_minimum = max(requirements.get("base_min_actors", requirements.get("min_actors", 0)),
                       len(actor_parameters) + int(subject_required))
    minimum = base_minimum
    # Keep the strongest declared minimum if a choice occurs in both tables.
    by_choice = {key: dict(counts) for key, counts in requirements.get("min_actors_by_choice", {}).items()}
    for name, counts in ACTOR_CHOICES.get(record["id"], {}).items():
        merged = by_choice.setdefault(name, {})
        for choice, count in counts.items():
            merged[choice] = max(merged.get(choice, 0), count)
    for name, counts in by_choice.items():
        choice = (values or {}).get(name, record["params"][name]["default"])
        minimum = max(minimum, counts.get(choice, 0))
    return {**requirements, "min_actors": minimum,
            **({"base_min_actors": base_minimum, "min_actors_by_choice": by_choice} if by_choice else {}),
            **({"actor_parameters": list(actor_parameters)} if actor_parameters else {})}


def method_actorless_parameter_status(record: dict, *, max_examined: int = 256) -> str:
    """Bounded catalog proof for zero-actor choice-dependent methods.

    A rendered full assignment witnesses the parameter contract only, not
    scene applicability. Impossibility needs exhaustive finite evidence:
    no actor-free enum domain, or every finite combination conflicts with
    canonical constraints involving only those finite parameters. If nonenum
    defaults fail or the enumeration budget is exhausted, leave conditional.
    """
    from .methods import MethodError, _check_constraints, render_method

    if type(max_examined) is not int or max_examined < 1:
        raise ValueError("max_examined 须为正整数。")
    requirements = method_requirements(record)
    if requirements.get("base_min_actors", requirements["min_actors"]) > 0:
        return "impossible"
    by_choice = requirements.get("min_actors_by_choice", {})
    names = []
    domains = []
    for name, spec in record["params"].items():
        if spec["type"] not in ("enum", "boolean"):
            continue
        candidates = spec["choices"] if spec["type"] == "enum" else (False, True)
        allowed = [value for value in candidates if by_choice.get(name, {}).get(value, 0) == 0]
        if not allowed:
            return "impossible"
        # Deterministic, prefer the registered default where it is permitted.
        default = spec["default"]
        names.append(name)
        domains.append(([default] if default in allowed else []) + [value for value in allowed if value != default])
    finite = set(names)
    finite_constraints = [rule for rule in record.get("constraints", [])
                          if rule["left"] in finite and rule["right"] in finite]
    finite_feasible = False
    for index, combination in enumerate(product(*domains)):
        if index >= max_examined:
            return "conditional"
        selected = dict(zip(names, combination, strict=True))
        if method_requirements(record, selected)["min_actors"] != 0:
            continue
        try:
            _check_constraints(finite_constraints, selected, record["id"])
        except MethodError:
            continue
        finite_feasible = True
        try:
            # Canonical renderer validates all parameters and constraints,
            # using registered nonenum defaults for this particular witness.
            witness = render_method(record["id"], selected,
                                    bundle=record.get("parameter_policy") == "explicit")
        except MethodError:
            # Another numeric/text value may succeed. No false impossibility.
            continue
        if witness["requirements"]["min_actors"] == 0:
            return "witness"
    return "conditional" if finite_feasible else "impossible"


def check_method_actors(scene: dict, result: dict, *, subject: str | None = None) -> list[str]:
    """Validate the same declared scene roster for apply and layered plans."""
    from .methods import MethodError, _method_index, _validate_value, _check_constraints

    identity = result.get("id")
    record = _method_index().get(identity) if isinstance(identity, str) else None
    requirements = result.get("requirements", {})
    if record is not None:
        # A rendered report is mutable caller data. For registered recipes,
        # derive the actual actor gate from the same validated parameter
        # contract used by rendering instead of trusting report metadata.
        params = result.get("parameters")
        schema = record["params"]
        sparse = record.get("parameter_policy") == "explicit" and result.get("parameter_mode") != "bundle"
        if (type(params) is not dict or params.keys() - schema.keys()
                or (not sparse and params.keys() != schema.keys())):
            raise MethodError("INVALID_PARAMETERS", "已登记手法须保持完整有效的渲染参数。", method_id=identity)
        for name, value in params.items():
            _validate_value(name, value, schema[name], identity)
        _check_constraints(record.get("constraints", []), params, identity)
        requirements = method_requirements(record, params)
    roster = scene_actor_ids(scene)
    actor_parameters = requirements.get("actor_parameters", [])
    actors = [result["parameters"][key] for key in actor_parameters]
    if subject is not None:
        actors.insert(0, subject)
    if any(actor not in roster for actor in actors):
        raise MethodError("method_unknown_actor", "手法的角色须为已声明主体；不会替你增人。", method_id=result["id"])
    if len(actors) != len(set(actors)):
        raise MethodError("method_duplicate_actor", "各交互角色须是不同的已声明主体。", method_id=result["id"])
    if not actor_count_matches(roster, requirements):
        raise MethodError("method_actor_count", f"该手法要求至少 {requirements.get('min_actors', 0)} 个已声明主体；不会替你增人。", method_id=result["id"])
    return actors
