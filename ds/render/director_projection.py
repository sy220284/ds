"""One model-facing projection of the source-grounded director plan."""
from __future__ import annotations

from typing import Any


def ready_relations(plan: object) -> list[dict[str, Any]]:
    """Select exactly the ready, reviewable cues; conditional advice is metadata."""
    if not isinstance(plan, dict):
        return []
    return [row for row in plan.get("relations", [])
            if row.get("status") == "ready" and row.get("cue") and row.get("observation")][:4]


def director_prompt_row(plan: object, rendered: str) -> str | None:
    """Append only missing exact cues, never a second copy or internal relation IDs."""
    cues: list[str] = []
    for row in ready_relations(plan):
        cue = row["cue"]
        if cue not in rendered and cue not in cues:
            cues.append(cue)
    return "画面关系：" + "".join(cues) if cues else None
