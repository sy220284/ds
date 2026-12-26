"""Content-bound early method audit entries for the quality inventory.

This review distinguishes a checked human-readable design contract and successful
renderer witnesses from actual image quality, which is not asserted.
"""
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
import json


def _digest(content) -> str:
    return sha256(json.dumps(content, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode()).hexdigest()


@lru_cache(maxsize=1)
def _ledger() -> dict:
    return json.loads(files("ds").joinpath("review_data", "early_method_reviews.json").read_text(encoding="utf-8"))


def early_method_review_rows(methods: dict | None = None) -> dict:
    """Lookup by (inventory kind, registry id); changed content never inherits review.

    Pending actual-lens ownership is intentionally not a completed audit;
    successful render witnesses never assert real image or physical calibration.
    """
    if methods is None:
        from .methods import load_methods
        methods = load_methods()
    out = {}
    for identity, review in _ledger()["reviewed_methods"].items():
        actual = methods.get(identity)
        if actual is None:
            continue
        valid = _digest(actual) == review["definition_sha256"]
        pending = review.get("unresolved_contract", {})
        method_state = "changed_needs_review" if not valid else ("pending_runtime_contract" if pending else "reviewed")
        key = ("method", identity)
        out[key] = {"audit_state": method_state, "review_note": review["review_note"],
                    "review_scope": _ledger()["scope"], "definition_sha256": review["definition_sha256"],
                    **({"unresolved_contract": pending} if pending else {})}
        for name, spec in actual["params"].items():
            row = review["parameters"].get(name)
            ok = valid and row is not None and _digest(spec) == row["definition_sha256"]
            status = "changed_needs_review" if not ok else (
                "pending_runtime_contract" if name == pending.get("parameter") else "reviewed")
            out[("method_param", identity + ":" + name)] = {
                "audit_state": status,
                **({"review_scope": _ledger()["scope"], "review_evidence": row} if row else {}),
            }
            checked_choices = [] if row is None else row.get("choices", [])
            for index, value in enumerate(spec.get("choices", [])):
                stored = checked_choices[index] if index < len(checked_choices) else None
                reviewed = ok and stored is not None and value == stored["value"] and stored["status"] == "rendered"
                out[("enum_choice", identity + ":" + name + ":" + str(index))] = {
                    "audit_state": "reviewed" if reviewed else "changed_needs_review",
                    **({"review_scope": _ledger()["scope"], "review_evidence": stored} if stored else {}),
                }
    return out


def early_retired_registrations() -> list[dict]:
    """Audit-only retirements, never runtime compatibility aliases."""
    result = []
    for row in _ledger()["retired_choices"]:
        result.append({"kind":"retired_registration",
            "id": row["method_id"] + ":" + row["parameter"] + ":" + row["retired"],
            "axis": "method_param", "label": row["retired"], "value": row["replacement"],
            "shape": "retirement", "reason": row["reason"], "audit_state":"reviewed_retirement"})
    for row in _ledger()["retired_parameters"]:
        result.append({"kind":"retired_registration",
            "id": row["method_id"] + ":" + row["parameter"],
            "axis": "method_param", "label": row["parameter"], "value": row["replacement"],
            "shape": "retirement", "reason": row["reason"], "audit_state":"reviewed_retirement"})
    return result
