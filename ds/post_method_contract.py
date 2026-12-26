"""Narrow author-binding and same-region obligations for registered post recipes.

No new geometry or physical light is inferred. A regional control is only
materializable after its region is explicitly selected; exact prior recipe
roundtrips, not labels or arbitrary substrings, identify existing effects.
"""
from __future__ import annotations

from .core.domain_errors import OperationError
from .linked_method_contract import _matches

REGIONAL = frozenset(("ds-post-film-edge-leak", "ds-post-local-colour-mist"))
RETRO = "ds-post-retro-edge-falloff"
POST_RECIPES = REGIONAL | {RETRO}
_ACTIVE = {"specified", "inherited", "variable"}


def require_post_region(result: dict, overrides: dict | None) -> None:
    identity = result.get("id")
    if identity not in REGIONAL:
        return
    region = (overrides or {}).get("region")
    # The schema/render baseline is useful as an example but an unspecified
    # free edge is not a witnessed placement, even when explicitly passed.
    if not isinstance(region, str) or region == "画边可见空隙":
        raise OperationError(
            "method_region_required",
            "请选择实际可用的画边/背景区域；不将配方默认空隙当成确认。先查看参数枚举，再用 --params 明确 region。",
            method_id=identity, parameter="region", path="post",
            next_command=["ds", "method", "schema", identity, "--json"],
        )


def post_recipe_parameters(entry, identity: str) -> tuple[list[dict], bool]:
    """Existing complete parameters and whether all claimed source layers agree.

    A stale provenance label is not a recipe witness. A claimed recipe with
    clipped or ambiguous text is not safe to append another of the same kind.
    """
    if not isinstance(entry, dict) or entry.get("status") not in _ACTIVE:
        return [], True
    source = entry.get("source")
    token = "method:" + identity
    if not isinstance(source, str):
        return [], True
    count = source.split(" + ").count(token)
    if not count:
        return [], True
    value = entry.get("value")
    text = value.get("description") if isinstance(value, dict) else value
    matches, complete = _matches(identity, text, parameters=True)
    spans = {(start, end) for start, end, _ in matches}
    exact = (complete and len(matches) == len(spans) == count and all(
        a[1] <= b[0] or b[1] <= a[0]
        for i, a in enumerate(matches) for b in matches[i+1:]))
    return ([params for _, _, params in matches], True) if exact else ([], False)


def recipe_region(identity: str, params: dict) -> str:
    return params.get("region", "") if identity in REGIONAL else "whole_edge"


def require_post_append_compatible(entry, result: dict) -> None:
    identity = result.get("id")
    if identity not in POST_RECIPES:
        return
    previous, complete = post_recipe_parameters(entry, identity)
    selected = result["parameters"]
    region = recipe_region(identity, selected)
    if not complete:
        raise OperationError(
            "method_append_conflict",
            "旧成像配方的来源与正文无法准确核对；请重新确认或明确修订 post，不继续叠加。",
            path="post", method_id=identity, verification="unresolved",
            next_command=["ds", "method", "schema", identity, "--json"],
        )
    for prior in previous:
        if recipe_region(identity, prior) == region and prior != selected:
            raise OperationError(
                "method_append_conflict",
                "同一成像手法在同一区域只能保留一组参数；先明确修订旧 post 区域，再选择替换，不叠加矛盾参数。",
                path="post", method_id=identity, region=region, previous=prior, requested=selected,
                next_command=["ds", "method", "schema", identity, "--json"],
            )


def post_recipe_conflicts(entry) -> list[tuple[str, str]]:
    """Detect conflicting active, exact recipes in already persisted content."""
    conflicts = []
    for identity in sorted(POST_RECIPES):
        rows, complete = post_recipe_parameters(entry, identity)
        if not complete:
            continue  # No exact recipe evidence from an unresolved source claim.
        seen: dict[str, dict] = {}
        for params in rows:
            region = recipe_region(identity, params)
            if region in seen and seen[region] != params:
                conflict = (identity, region)
                if conflict not in conflicts:
                    conflicts.append(conflict)
            else:
                seen[region] = params
    return conflicts


def unbound_post_regions(entry) -> list[str]:
    """An old persisted generic-edge example is still not a selected region."""
    rows, complete = post_recipe_parameters(entry, "ds-post-film-edge-leak")
    return ["ds-post-film-edge-leak"] if complete and any(
        row.get("region") == "画边可见空隙" for row in rows) else []
