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


def local_director_rows(plan: object, rows: list[str]) -> list[str]:
    """Place system relations by the owner paragraph, keeping authored prose intact.

    A missing/ambiguous paragraph is not license to guess a new owner. Use the
    ordinary cross-element paragraph for that remainder (including pairs).
    The ready plan and its full cue/observation are unchanged for replay.
    """
    result = list(rows)
    fallback = []
    for relation in ready_relations(plan):
        cue = relation["cue"]
        if any(cue in row for row in result) or cue in fallback:
            continue
        identity, kind = relation["id"], relation["kind"]
        if identity == "portrait.focus-gesture":
            captions = ("眼神表现", "对焦与景深", "手势")
        elif identity == "portrait.hair-rhythm":
            captions = ("构图", "人物")
        elif identity == "motion.walk-space":
            captions = ("构图", "动作与接触")
        elif identity == "portrait.context-attention":
            captions = ("动作与接触", "人物")
        elif identity == "portrait.context-wardrobe":
            captions = ("服装", "人物")
        elif kind == "light_material" or identity.startswith("light.") or identity == "environment.rain-umbrella":
            captions = ("光线",)
        elif identity == "color.edge-depth":
            captions = ("场景", "配色")
        elif identity == "color.bound-haze":
            captions = ("后期", "影调与调色", "配色")
        elif identity.startswith("camera."):
            captions = ("拍摄参数", "景别与裁切")
        elif kind == "color_depth":
            captions = ("配色", "对焦与景深")
        else:
            captions = ()
        for label in captions:
            matches = [index for index, row in enumerate(result) if row.startswith(label + "：")]
            if len(matches) == 1:
                index = matches[0]
                separator = "" if result[index].endswith(("。", "；", "！", "？")) else "；"
                result[index] += separator + cue
                break
        else:
            fallback.append(cue)
    if fallback:
        result.append("画面关系：" + "".join(fallback))
    return result
