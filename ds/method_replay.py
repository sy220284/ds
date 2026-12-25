"""Conservative source-qualified replay of registered append recipes.

No new SceneSpec metadata is introduced. Exact canonical recipe evidence and
active linked writes, not arbitrary substring equality, justify a no-op.
"""
from __future__ import annotations

from .core.domain_errors import OperationError
from .linked_method_contract import _matches
from .methods import _method_index, render_method

_ACTIVE = {"specified", "inherited", "variable"}


def _description(value):
    if isinstance(value, dict):
        return value.get("description", value.get("action", value.get("relation", value.get("scene"))))
    return value


def unchanged_nonprose(before, after):
    if isinstance(before, str) and isinstance(after, str):
        return True
    if not isinstance(before, dict) or not isinstance(after, dict):
        return False
    for key in ("description", "action", "relation", "scene"):
        if isinstance(before.get(key), str) and isinstance(after.get(key), str):
            return ({k: v for k, v in before.items() if k != key}
                    == {k: v for k, v in after.items() if k != key})
    return before == after


def replay_registered_append(fields, primary, writes, result):
    """Return True only for an already materialized, exact registered write."""
    identity = result["id"]
    if identity not in _method_index() or result.get("parameter_mode") is not None:
        return False
    canonical = render_method(identity, result["parameters"])
    if any(canonical.get(key) != result.get(key) for key in
           ("target", "parameters", "instruction", "writes", "scene_controls")):
        return False
    entry = fields.get(primary, {})
    if entry.get("status") not in _ACTIVE:
        return False
    source = entry.get("source", "")
    if not isinstance(source, str):
        return False
    tokens = source.split(" + ")
    token = "method:" + identity
    count = tokens.count(token)
    text = _description(entry.get("value"))
    if not count or not isinstance(text, str):
        return False

    # Source and complete append-boundary matches must both agree. A prose
    # occurrence in an author note, or extra ambiguous matches, cannot prove
    # an application. For layers with a later method, decode only complete
    # registered recipes (including parameters) through the bounded parser.
    matches, complete = _matches(identity, text, parameters=True)
    spans = {(start, end) for start, end, _ in matches}
    unambiguous = complete and len(spans) == count and len(matches) == count and all(
        a[1] <= b[0] or b[1] <= a[0]
        for i, a in enumerate(matches) for b in matches[i + 1:])
    instruction = canonical["instruction"]
    latest = tokens[-1] == token and (text == instruction or text.endswith("；" + instruction))
    if identity == "atl-04-cf9e3946d821" and (unambiguous or not latest or count > 1):
        # This recipe sets one principal subject's eye on a vertical thirds
        # line. The two lines are exclusive in that same composition owner.
        # Different methods/actors/layers are not prohibited by this rule.
        chosen = canonical["parameters"].get("subject_line")
        for _, _, prior in matches:
            previous = prior.get("subject_line")
            if {previous, chosen} == {"左侧纵向三分线", "右侧纵向三分线"}:
                raise OperationError("method_append_conflict",
                                     ("同一主体不能同时落在左右两条纵向三分线；请明确替换原手法。"
                                      if unambiguous else "旧三分线配方的参数证据存在歧义；无法证明新旧落位相容，请明确替换原手法。"),
                                     path=primary, method_id=identity,
                                     parameter="subject_line", previous=previous, requested=chosen,
                                     verification="exact" if unambiguous else "ambiguous")
        if not complete or (not unambiguous and not matches):
            raise OperationError("method_append_conflict", "旧三分线配方无法准确核对；请明确替换原手法。",
                                 path=primary, method_id=identity, parameter="subject_line",
                                 requested=chosen, verification="unresolved")

    # For ordinary recipe templates require an exact parameter roundtrip.
    # If template rendering incorporates a scaffold or typed projection, a
    # latest exact full suffix is still strong evidence, provided no extra
    # unproven earlier occurrences can be mistaken for that write.
    exact = unambiguous and any(params == canonical["parameters"] for _, _, params in matches)
    if not exact and not latest:
        return False
    for path, value in writes.items():
        if path == primary:
            continue
        old = fields.get(path, {})
        if old.get("status") not in _ACTIVE or old.get("value") != value or old.get("source") != token:
            return False
    controls = canonical.get("scene_controls", {})
    if controls:
        current = entry.get("value")
        if not isinstance(current, dict) or any(current.get("controls", {}).get(key) != value
                                                for key, value in controls.items()):
            return False
    return True
