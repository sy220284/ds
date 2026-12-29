"""Bound selection provenance for the current exact recipe, never inferred from prose.

This is a consistency receipt, not an authentication boundary for arbitrary JSON.
Old scenes and ambiguous/combined recipes have no semantic authority.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import re
from typing import Any, TypeGuard

KEY = "method_parameter_receipts"
_KEYS = {"version", "method_id", "parameters", "parameter_sources", "entry_digest"}
_ORIGINS = {"explicit", "catalog_default", "bundle_default"}


def _text(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > 65536:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _parameter(value: Any) -> bool:
    return type(value) in (bool, int) or (type(value) is float and math.isfinite(value)) or _text(value)


def valid_method_parameter_receipts(raw: Any) -> TypeGuard[dict]:
    """Only bounded structured receipt data; current-state mismatch is not a schema error."""
    if not isinstance(raw, dict) or len(raw) > 4096:
        return False
    from .core.scene_contract import _known_path
    for path, receipt in raw.items():
        if not _text(path) or not _known_path(path) or len(path) > 256 or not isinstance(receipt, dict) or set(receipt) != _KEYS:
            return False
        parameters = receipt["parameters"]
        origins = receipt["parameter_sources"]
        if (type(receipt["version"]) is not int or receipt["version"] != 1
                or not _text(receipt["method_id"]) or len(receipt["method_id"]) > 256
                or not isinstance(receipt["entry_digest"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", receipt["entry_digest"])
                or not isinstance(parameters, dict) or len(parameters) > 128
                or not all(_text(k) and len(k) <= 128 and _parameter(v) for k, v in parameters.items())
                or not isinstance(origins, dict) or set(origins) != set(parameters)
                or not all(isinstance(v, str) and v in _ORIGINS for v in origins.values())):
            return False
    return True


def _digest(entry: dict) -> str:
    data = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _matches(scene: dict, path: str, receipt: dict) -> bool:
    from .actor_applicability import actor_path_parts, resolve_method_path
    from .appearance_controls import appearance_lock_owner
    from .methods import MethodError, render_method

    fields = scene.get("fields", {})
    if not isinstance(fields, dict):
        return False
    entry = fields.get(path)
    method_id = receipt["method_id"]
    if not isinstance(entry, dict):
        return False
    try:
        from .method_observable_parts import POSE_RECIPES
        from .catchlight_contract import CATCHLIGHT
        light_detail=(method_id==CATCHLIGHT and path=="light"
                      and str(entry.get("source","")).split(" + ")[-1]==f"method:{CATCHLIGHT}")
        literal_pose=(method_id in POSE_RECIPES and path.endswith(".pose")
                      and entry.get("source")==f"intent:literal + method:{method_id}")
        if (entry.get("status") not in {"specified", "inherited", "variable"}
                or entry.get("locked") or appearance_lock_owner(scene, path)
                or (not literal_pose and not light_detail and entry.get("source") != f"method:{method_id}")):
            return False
        if _digest(entry) != receipt["entry_digest"]:
            return False
        parameters, origins = receipt["parameters"], receipt["parameter_sources"]
        explicit = {name: value for name, value in parameters.items() if origins[name] == "explicit"}
        bundle = "bundle_default" in origins.values()
        replay = render_method(method_id, explicit, bundle=bundle)
        if (_digest(replay["parameters"]) != _digest(parameters)
                or replay.get("parameter_sources") != origins):
            return False
        subject = actor_path_parts(path)
        if resolve_method_path(fields, replay["target"], subject[0] if subject else None) != path:
            return False
        value = entry.get("value")
        if light_detail:
            from .catchlight_contract import _base, refine_catchlight
            from .core.domain_errors import OperationError
            try:
                base,tags,params=_base(entry)
                prior={**entry,"value":base,"source":" + ".join(tags) if tags else None}
                exact=refine_catchlight(prior,replay)
                return params==parameters and exact==(value,entry.get("source"))
            except OperationError:
                return False
        if path.endswith(".mouth_expression"):
            from .facial_controls import method_mouth_value
            return value == method_mouth_value(replay)
        if path.endswith((".brow_expression", ".cheek_expression", ".jaw_expression")):
            from .local_facial_controls import method_local_value
            return value == method_local_value(replay)
        if (path.endswith(".gaze") and replay.get("gaze", {}).get("mode") == "preserve"):
            param = replay["gaze"]["param"]
            ref = replay["parameters"].get(param)
            if isinstance(ref, str) and ref.startswith("object:"):
                from .relations import gaze_object_display_labels
                if not isinstance(value, dict) or value.get("target") != ref:
                    return False
                label = gaze_object_display_labels(scene).get(ref[7:])
                if label is None:
                    return False
                # Verify against the current registered ID and readable label,
                # never an old receipt or matching label alone.
                projected = render_method(method_id, {**parameters, param: label})
                return value.get("description") == projected["instruction"]
        if isinstance(value, dict):
            value = value.get("description")
        if literal_pose:
            from .method_observable_parts import _pose_base
            base,ids,complete=_pose_base(entry)
            return (complete and bool(base) and ids=={method_id}
                    and value==base+"；"+replay["instruction"]
                    and value.count(replay["instruction"])==1)
        return isinstance(value, str) and value == replay["instruction"]
    except (MethodError, KeyError, TypeError, ValueError, UnicodeError):
        return False


def valid_gaze_parameter_binding(scene: dict, path: str, receipt: dict) -> bool:
    """A field lock removes editing authority, not a verified target binding.

    Verify the actual source entry modulo only a newly added true lock.
    Never restore trusted replay authority on the locked field.
    """
    if _matches(scene, path, receipt):
        return True
    entry = scene.get("fields", {}).get(path, {})
    if entry.get("locked") is not True:
        return False
    unlocked = {**scene, "fields": {**scene["fields"], path: {
        k: v for k, v in entry.items() if k != "locked"}}}
    return _matches(unlocked, path, receipt)


def trusted_method_parameter_sources(scene: dict, path: str) -> dict[str, str] | None:
    """A defensive copy for a current exact active recipe; never recover old origins."""
    provenance = scene.get("provenance")
    if not isinstance(provenance, dict):
        return None
    receipts = provenance.get(KEY)
    if not valid_method_parameter_receipts(receipts) or path not in receipts:
        return None
    receipt = receipts[path]
    return deepcopy(receipt["parameter_sources"]) if _matches(scene, path, receipt) else None


def trusted_method_render(scene: dict, path: str) -> tuple[dict, dict[str, str]] | None:
    """Replay the actual recorded parameter selection, without parsing prose.

    The active field, original target and complete canonical instruction
    have already been verified by trusted_method_parameter_sources.
    """
    origins = trusted_method_parameter_sources(scene, path)
    if origins is None:
        return None
    from .methods import render_method
    receipt = scene["provenance"][KEY][path]
    explicit = {name: value for name, value in receipt["parameters"].items()
                if origins[name] == "explicit"}
    replay = render_method(receipt["method_id"], explicit, bundle="bundle_default" in origins.values())
    return replay, origins


def record_method_parameter_receipt(scene: dict, path: str, result: dict) -> None:
    """Call only after a real method write; never reconstruct old selections."""
    provenance = scene.get("provenance", {})
    receipts = provenance.get(KEY, {})
    receipt = {
        "version": 1,
        "method_id": result["id"],
        "parameters": deepcopy(result["parameters"]),
        "parameter_sources": deepcopy(result.get("parameter_sources")),
        "entry_digest": _digest(scene["fields"][path]),
    }
    from .catchlight_contract import CATCHLIGHT
    if result["id"]==CATCHLIGHT:
        previous=trusted_method_parameter_sources(scene,path)
        prior=receipts.get(path,{})
        if previous and prior.get("method_id")==result["id"] and prior.get("parameters")==receipt["parameters"]:
            # Reapplying the exact same detail cannot erase earlier explicit
            # authorship just because this call omitted an unchanged knob.
            receipt["parameter_sources"]={key:"explicit" if previous.get(key)=="explicit" else origin
                                          for key,origin in receipt["parameter_sources"].items()}
    if valid_method_parameter_receipts({path: receipt}) and _matches(scene, path, receipt):
        updated = {**receipts, path: receipt}
        if not valid_method_parameter_receipts(updated):
            return
        provenance = scene.setdefault("provenance", {"original_goal": scene["goal"]})
        provenance[KEY] = updated
    elif path in receipts:
        receipts.pop(path)
        if not receipts:
            provenance.pop(KEY)


def preserve_explicit_replay(scene: dict, path: str, result: dict) -> None:
    """An exact append replay cannot turn an explicit choice into a soft default.

    If the replay newly specifies an existing exact value, keep that extra
    authorship information. No historic receipt is inferred for a legacy scene.
    """
    previous = trusted_method_parameter_sources(scene, path)
    if previous is None:
        return
    receipt = scene["provenance"][KEY][path]
    if (receipt["method_id"] != result["id"]
            or _digest(receipt["parameters"]) != _digest(result["parameters"])):
        return
    origins = {key: "explicit" if result.get("parameter_sources", {}).get(key) == "explicit" else origin
               for key, origin in previous.items()}
    updated = {**receipt, "parameter_sources": origins}
    if _matches(scene, path, updated):
        scene["provenance"][KEY][path] = updated


def unchanged_except_receipts(before: dict, after: dict) -> bool:
    """Do not mistake extra explicit replay authorship for a changed field."""
    def without_receipts(scene: dict) -> dict:
        copy = dict(scene)
        if isinstance(copy.get("provenance"), dict):
            copy["provenance"] = {key: value for key, value in copy["provenance"].items() if key != KEY}
        return copy
    return without_receipts(before) == without_receipts(after)


def preserve_unchanged_parameter_receipts(before: dict, after: dict) -> None:
    """Rebind a verified recipe across value-preserving transaction metadata.

    An inherited status alone does not turn a real catalog default into an
    unknown author parameter. Never infer provenance from equal prose: only
    an exact receipt trusted against the original scene may be carried.
    """
    receipts = before.get("provenance", {}).get(KEY)
    if not valid_method_parameter_receipts(receipts):
        return
    for path, receipt in receipts.items():
        if trusted_method_parameter_sources(before, path) is None:
            continue
        left = before["fields"][path]
        right = after["fields"].get(path)
        if (not isinstance(right, dict) or right.get("locked")
                or right.get("status") != left.get("status")
                and (left.get("status"), right.get("status")) != ("specified", "inherited")
                or _digest({k: v for k, v in left.items() if k != "status"})
                != _digest({k: v for k, v in right.items() if k != "status"})):
            continue
        rebound = {**deepcopy(receipt), "entry_digest": _digest(right)}
        if _matches(after, path, rebound):
            provenance = after.setdefault("provenance", {"original_goal": after["goal"]})
            provenance.setdefault(KEY, {})[path] = rebound
