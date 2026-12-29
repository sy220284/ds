"""Bound selection provenance for the current exact recipe, never inferred from prose.

This is a consistency receipt, not an authentication boundary for arbitrary JSON.
Old scenes and ambiguous recipes have no semantic authority. Compatible light
layers may retain independently proven origins across exact local refinements.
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


def _valid_receipt(receipt: Any) -> bool:
    if not isinstance(receipt, dict) or set(receipt) != _KEYS:
        return False
    parameters = receipt["parameters"]
    origins = receipt["parameter_sources"]
    return (type(receipt["version"]) is int and receipt["version"] == 1
            and _text(receipt["method_id"]) and len(receipt["method_id"]) <= 256
            and isinstance(receipt["entry_digest"], str)
            and bool(re.fullmatch(r"[0-9a-f]{64}", receipt["entry_digest"]))
            and isinstance(parameters, dict) and len(parameters) <= 128
            and all(_text(k) and len(k) <= 128 and _parameter(v) for k, v in parameters.items())
            and isinstance(origins, dict) and set(origins) == set(parameters)
            and all(isinstance(v, str) and v in _ORIGINS for v in origins.values()))


def _rows(receipt: dict | list[dict]) -> list[dict]:
    return receipt if isinstance(receipt, list) else [receipt]


def _pack(rows: list[dict]) -> dict | list[dict]:
    return rows[0] if len(rows)==1 else rows


def valid_method_parameter_receipts(raw: Any) -> TypeGuard[dict]:
    """Only bounded exact receipt data; a multi-layer receipt is light-only."""
    if not isinstance(raw, dict) or len(raw) > 4096:
        return False
    from .core.scene_contract import _known_path
    from .local_light_refinement import LOCAL_LIGHT_RECIPES
    for path, receipt in raw.items():
        if not _text(path) or not _known_path(path) or len(path) > 256:
            return False
        if isinstance(receipt, list):
            if path!="light" or not 2<=len(receipt)<=len(LOCAL_LIGHT_RECIPES)+1:
                return False
            if not all(_valid_receipt(r) for r in receipt):
                return False
            ids={r["method_id"] for r in receipt}
            if len(ids)!=len(receipt) or len(ids-LOCAL_LIGHT_RECIPES)>1:
                return False
            if len({r["entry_digest"] for r in receipt})!=1:
                return False
        elif not _valid_receipt(receipt):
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
        from .local_light_refinement import LOCAL_LIGHT_RECIPES
        token="method:"+method_id
        source=entry.get("source")
        tokens=str(source or "").split(" + ")
        light_detail=(path=="light" and method_id in LOCAL_LIGHT_RECIPES and tokens.count(token)==1)
        primary_light=(path=="light" and method_id not in LOCAL_LIGHT_RECIPES
                       and tokens[0]==token and len(tokens)>1
                       and all(t.removeprefix("method:") in LOCAL_LIGHT_RECIPES for t in tokens[1:]))
        literal_pose=(method_id in POSE_RECIPES and path.endswith(".pose")
                      and entry.get("source")==f"intent:literal + method:{method_id}")
        if (entry.get("status") not in {"specified", "inherited", "variable"}
                or entry.get("locked") or appearance_lock_owner(scene, path)
                or (not literal_pose and not light_detail and not primary_light and source != token)):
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
        if light_detail or primary_light:
            from .local_light_refinement import split_light, description
            from .core.domain_errors import OperationError
            try:
                base,tags,details=split_light(entry)
                if light_detail:
                    return (method_id,parameters,replay["instruction"]) in details
                return tags==[token] and description(base)==replay["instruction"]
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


def _trusted_rows(scene: dict,path: str) -> list[dict]:
    provenance=scene.get("provenance")
    receipts=provenance.get(KEY) if isinstance(provenance,dict) else None
    if not valid_method_parameter_receipts(receipts) or path not in receipts:
        return []
    return [r for r in _rows(receipts[path]) if _matches(scene,path,r)]


def trusted_method_parameter_sources(scene: dict, path: str) -> dict[str, str] | None:
    """Return the most recent verified selection for callers of the single-method API."""
    rows=_trusted_rows(scene,path)
    return deepcopy(rows[-1]["parameter_sources"]) if rows else None


def trusted_method_renders(scene: dict,path: str) -> list[tuple[dict,dict[str,str]]]:
    """Replay independently verified exact selections in recorded order."""
    from .methods import render_method
    selections=[]
    for receipt in _trusted_rows(scene,path):
        origins=deepcopy(receipt["parameter_sources"])
        explicit={k:v for k,v in receipt["parameters"].items() if origins[k]=="explicit"}
        selections.append((render_method(receipt["method_id"],explicit,bundle="bundle_default" in origins.values()),origins))
    return selections


def trusted_method_render(scene: dict, path: str) -> tuple[dict, dict[str, str]] | None:
    selections=trusted_method_renders(scene,path)
    return selections[-1] if selections else None


def record_method_parameter_receipt(scene: dict, path: str, result: dict, *, before: dict | None = None) -> None:
    """Record actual writes and rebind only previously proven unchanged local light layers."""
    provenance=scene.get("provenance",{})
    receipts=provenance.get(KEY,{})
    receipt={
        "version":1,"method_id":result["id"],"parameters":deepcopy(result["parameters"]),
        "parameter_sources":deepcopy(result.get("parameter_sources")),
        "entry_digest":_digest(scene["fields"][path]),
    }
    from .local_light_refinement import LOCAL_LIGHT_RECIPES,split_light
    from .core.domain_errors import OperationError
    retained=[]
    if before is not None and path=="light" and result["id"] in LOCAL_LIGHT_RECIPES:
        try:
            old_base,old_tags,_=split_light(before["fields"].get(path,{}))
            base,tags,_=split_light(scene["fields"][path])
        except OperationError:
            old_base,old_tags,base,tags=None,None,None,None
        if old_tags is not None and old_tags==tags and old_base==base:
            for prior in _trusted_rows(before,path):
                if prior["method_id"]==result["id"]:
                    if _digest(prior["parameters"])==_digest(receipt["parameters"]):
                        receipt["parameter_sources"]={k:"explicit" if prior["parameter_sources"][k]=="explicit" else origin
                                                      for k,origin in receipt["parameter_sources"].items()}
                    continue
                rebound={**deepcopy(prior),"entry_digest":receipt["entry_digest"]}
                if _matches(scene,path,rebound):
                    retained.append(rebound)
    if valid_method_parameter_receipts({path:receipt}) and _matches(scene,path,receipt):
        updated={**receipts,path:_pack([*retained,receipt])}
        if valid_method_parameter_receipts(updated):
            scene.setdefault("provenance",{"original_goal":scene["goal"]})[KEY]=updated
    elif path in receipts:
        receipts.pop(path)
        if not receipts:
            provenance.pop(KEY)


def preserve_explicit_replay(scene: dict, path: str, result: dict) -> None:
    """An exact append replay cannot soften a prior explicit value."""
    rows=_trusted_rows(scene,path)
    for i,receipt in enumerate(rows):
        if receipt["method_id"]!=result["id"] or _digest(receipt["parameters"])!=_digest(result["parameters"]):
            continue
        origins={key:"explicit" if result.get("parameter_sources",{}).get(key)=="explicit" else origin
                 for key,origin in receipt["parameter_sources"].items()}
        updated={**receipt,"parameter_sources":origins}
        if _matches(scene,path,updated):
            rows[i]=updated
            scene["provenance"][KEY][path]=_pack(rows)
        break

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
    for path in receipts:
        rows=_trusted_rows(before,path)
        if not rows:
            continue
        left = before["fields"][path]
        right = after["fields"].get(path)
        if (not isinstance(right, dict) or right.get("locked")
                or right.get("status") != left.get("status")
                and (left.get("status"), right.get("status")) != ("specified", "inherited")
                or _digest({k: v for k, v in left.items() if k != "status"})
                != _digest({k: v for k, v in right.items() if k != "status"})):
            continue
        rebound=[{**deepcopy(receipt),"entry_digest":_digest(right)} for receipt in rows]
        valid=[receipt for receipt in rebound if _matches(after,path,receipt)]
        if valid:
            provenance=after.setdefault("provenance",{"original_goal":after["goal"]})
            provenance.setdefault(KEY,{})[path]=_pack(valid)
