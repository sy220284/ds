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


def _rain_light_replacement(scene: dict[str, Any], relation: dict[str, Any], row: str) -> bool:
    """An exact, complete source field already occurs in this exact cue.

    No generic substring elision: preserve compound, qualified, unknown,
    explicitly locked light fields and future relation wording.
    """
    from ..visual_locks import field_lock_owner
    value = "霓虹反光"
    path = "fields.light.value"
    light = scene["fields"].get("light", {})
    cue = relation["cue"]
    return (relation["id"] == "environment.rain-umbrella"
            and row == "光线：" + value and light.get("status") == "specified"
            and light.get("value") == value and not field_lock_owner(scene, "light")
            and cue.startswith("让透明伞的透光与已有霓虹反光相呼应")
            and cue.count(value) == 1
            and any(witness.get("path") == path and witness.get("value") == value
                    for witness in relation.get("evidence", [])))


def local_director_rows(plan: object, rows: list[str], *, scene: dict[str, Any],
                        omissions: list[dict]) -> list[str]:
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
        elif identity in ("portrait.context-attention", "portrait.context-wardrobe"):
            # These are complete, source-witnessed design cues for one
            # person. Do not mix action or wardrobe with identity merely
            # because the original brief left that individual field open.
            label="动作与接触" if identity=="portrait.context-attention" else "服装"
            existing=("动作与接触","动作与视线") if identity=="portrait.context-attention" else ("服装",)
            matches=[i for i,line in enumerate(result) if line.startswith("人物：")]
            if len(matches)==1 and not any(line.startswith(name+"：") for name in existing for line in result):
                index=matches[0]+1
                if identity=="portrait.context-attention" and index<len(result) and result[index].startswith("服装："):
                    index+=1
                result.insert(index,label+"："+cue)
                continue
            captions=(*existing,"人物")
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
                if _rain_light_replacement(scene, relation, result[index]):
                    # Keep the original literal in SceneSpec, sections and
                    # evidence, and its one occurrence in the whole cue.
                    result[index] = label + "：" + cue
                    omissions.append({"path":"fields.light.value", "reason":"exact_light_represented_by_director",
                                      "value":scene["fields"]["light"]["value"], "represented_by":["light"],
                                      "director_relation":identity})
                else:
                    separator = "" if result[index].endswith(("。", "；", "！", "？")) else "；"
                    result[index] += separator + cue
                break
        else:
            fallback.append(cue)
    if fallback:
        result.append("画面关系：" + "".join(fallback))
    return result
