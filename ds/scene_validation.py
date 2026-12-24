"""Reject invalid scene outputs at operation boundaries, retaining diagnostics."""
from __future__ import annotations

from typing import Any

from .domain_errors import OperationError


def checked_scene(scene: dict[str, Any], command: str, *,
                   candidate_index: int | None = None,
                   defer_angle_intent: bool = False) -> dict[str, Any]:
    from .compiler import validate_scene

    validation = validate_scene(scene, strict=False)
    errors = [item for item in validation["issues"] if item["severity"] == "error"]
    deferred = (defer_angle_intent and errors and
                all(item["code"] == "OPTICS_ANGLE_INTENT_CONFLICT" for item in errors))
    if not validation["ok"] and not deferred:
        output = command if candidate_index is None else f"{command} candidate {candidate_index}"
        error = OperationError("invalid_scene_output", f"{output} would return an invalid scene")
        if candidate_index is not None:
            error.data["error"]["candidate_index"] = candidate_index
        error.data.update(issues=validation["issues"], coverage=validation["coverage"])
        raise error
    return scene
