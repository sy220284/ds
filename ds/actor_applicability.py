"""Shared, explicit scene roster primitives for selection contracts.

No actor IDs or counts are inferred from authored drawing instructions.
"""
from __future__ import annotations

import re

_SUBJECT = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.[^.]+\Z")


def scene_actor_ids(scene: dict) -> set[str]:
    fields = scene['fields']
    result = {m[1] for path in fields if (m := _SUBJECT.fullmatch(path))}
    if any(path.startswith('character.') for path in fields):
        result.add('main')
    return result


def actor_count_matches(actors: set[str], requirements: dict) -> bool:
    return requirements.get('min_actors', 0) <= len(actors) <= requirements.get('max_actors', 64)


def method_requirements(record: dict, values: dict | None = None) -> dict:
    """Resolve registered actor dependencies, including existing actor_* inputs."""
    requirements = dict(record.get("requirements", {}))
    actor_parameters = requirements.get("actor_parameters", [name for name in sorted(record["params"])
                                                               if re.fullmatch(r"actor_[a-z]", name)])
    subject_required = any("{subject}" in path for path in (record["target"], *record.get("writes", {})))
    base_minimum = max(requirements.get("min_actors", 0), len(actor_parameters) + int(subject_required))
    minimum = base_minimum
    by_choice = requirements.get("min_actors_by_choice", {})
    for name, counts in by_choice.items():
        choice = (values or {}).get(name, record["params"][name]["default"])
        minimum = max(minimum, counts.get(choice, 0))
    return {**requirements, "min_actors": minimum,
            **({"base_min_actors": base_minimum} if by_choice else {}),
            **({"actor_parameters": list(actor_parameters)} if actor_parameters else {})}


def check_method_actors(scene: dict, result: dict, *, subject: str | None = None) -> list[str]:
    """Validate the same declared scene roster for apply and layered plans."""
    from .methods import MethodError

    requirements = result.get("requirements", {})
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
