"""Canonical model-facing projection with a separate precise semantic trace."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .compact_prompt import _rows
from .director_projection import director_prompt_row
from ..unified_mode import dimension_coverage

PROMPT_PROJECTION_VERSION = 5


def unified_prompt(compiled: Mapping[str, Any], *, exact_layout_control: bool = False,
                   _frame: tuple[Any, Any] | None = None) -> dict[str, Any]:
    if not compiled.get("ok") or not isinstance(compiled.get("prompt"), str):
        return dict(compiled)
    # Non-SceneSpec API results (e.g. legacy adapter stubs) are not enough
    # evidence for semantic projection or a new admitted unified receipt.
    scene = compiled.get("scene")
    if not isinstance(scene, dict) or not isinstance(scene.get("fields"), dict):
        return dict(compiled)
    from ..frame_visibility import project_frame
    frame = _frame if _frame is not None else project_frame(scene)
    trace: list[dict] = []
    rows, omissions = _rows(compiled, compact=True, semantic_trace=trace,
                            exact_layout_control=exact_layout_control, professional=True, _frame=frame)
    output = "\n".join(rows)
    if row := director_prompt_row(compiled.get("director_plan"), output):
        rows.append(row)
        output = "\n".join(rows)
    coverage = compiled["coverage"]
    decisions = dimension_coverage(scene, coverage["required"], coverage["missing"], visible_scene=frame[0])
    return {
        **compiled,
        "prompt": output,
        "prompt_style": "unified",
        "prompt_projection": {
            "version": PROMPT_PROJECTION_VERSION,
            "full_characters": len(compiled["prompt"]),
            "compact_characters": len(output),
            "omitted": omissions,
            "semantic_trace": trace,
            "dimension_coverage": decisions,
            "lines": rows,
        },
    }
