"""Reviewed assembly families, not claims of equal generated pixels.

A mood supplies a narrative intent; an aesthetics asset supplies the specific
execution mechanism. The paired roles still have independent writes. Ordinary
discovery presents the family once, with explicit alternate controls, instead
of reporting two nearly redundant suggestions as a choice of distinct effects.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from functools import lru_cache
from importlib.resources import files
import json


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


# Each projected mood retains the original intent and any instruction not
# already supplied by the exact registered companion mechanism. No substring
# similarity, inferred intent, or generated image comparison is involved.
EFFECT_FAMILIES = {
    "quiet-focus": ("mood-serene", "aesthetics-quiet-focal-point",
                    "安静、克制；保留已有主体、具体行动与真实表面，不把安静简化为空镜。"),
    "scale-awe": ("mood-monumental", "aesthetics-scale-and-awe",
                  "恢宏、崇高；主体行动或受力点仍清楚，不靠堆砌细节。"),
    "warm-connection": ("mood-warm-intimate", "aesthetics-warmth-through-contact",
                        "温暖、亲近；保留自然物色与真实距离，不用满幅暖色替代关系。"),
    "connected-solitude": ("mood-solitary", "aesthetics-solitude-with-world",
                           "独处、疏离；保留正在进行的动作，不将孤独简化为闭眼或低头。"),
    "anchored-dream": ("mood-dreamlike", "aesthetics-dream-with-anchor",
                       "轻盈、梦幻；光色可适度偏离日常。"),
    "mystery-reveal": ("mood-mysterious", "aesthetics-mystery-by-reveal",
                       "未知、悬念。"),
    "anticipatory-tension": ("mood-tense", "aesthetics-tension-before-event",
                             "紧张、悬置；不靠扭曲五官或随意倾斜画面。"),
    "time-through-traces": ("mood-nostalgic", "aesthetics-nostalgia-through-wear",
                            "回忆、时间流逝；一两处旧物、旧工艺或磨耗提示年代，保留当下行动。"),
    "celebration-rhythm": ("mood-euphoric", "aesthetics-energy-with-rest",
                           "释放、欢庆；已有相互回应或反复节奏时，用它们组织能量，保留一个视觉重心。"),
    "ritual-awe": ("mood-sacred", "aesthetics-ritual-order",
                   "庄严、敬畏；已有的人物动作保持克制。"),
    "one-surreal-anomaly": ("mood-surreal-unease", "aesthetics-unease-by-one-anomaly",
                           "熟悉中的不协调；以一处明确的尺度、重力或物件关系异常为焦点。"),
}

# A bare affect word is not evidence of a particular bodily symptom, pose,
# additional supporting actor or exposure. Explicit dimension/ID selection and
# richer phrase searches bypass this discovery-only gate.
_BARE_AFFECT = frozenset(("安静", "克制", "恢宏", "史诗", "崇高", "亲近", "温暖", "孤独",
                          "疏离", "梦幻", "神秘", "悬念", "紧张", "怀旧", "回忆", "欢庆",
                          "庄严", "敬畏", "超现实", "轻盈", "空灵", "低落", "沉思", "俏皮",
                          "轻快", "不安", "坚韧", "清冷", "忧郁"))


@lru_cache(maxsize=1)
def _review():
    return json.loads(files("ds").joinpath("review_data", "assembly_vocabulary_review.json").read_text(encoding="utf-8"))


def assembly_review_record(kind, identity, value):
    """Return a frozen review disposition only for the precise catalog payload."""
    row = _review()["records"].get(f"{kind}:{identity}")
    if row is None:
        return None
    return {**row, "audit_state": "reviewed" if digest(value) == row["digest"] else "changed_needs_review"}


def _reviewed_asset(row):
    # All actual selection preconditions and writes are part of the witness,
    # not only the public ID or prose. Discovery adds these presentation keys.
    payload = {key: value for key,value in row.items() if key not in (
        "kind", "dimension", "match", "catalog_kind", "next_command", "usage",
        "matched_by", "matched_write_paths", "context_note")}
    review = assembly_review_record("asset", row["id"], payload)
    return review is not None and review["audit_state"] == "reviewed"


def group_effect_choices(rows, query, *, atom_records=None, explicit_kind=None):
    """Group reviewed role alternatives; never claim interchangeable writes.

    Input has already honoured profile and actual-dimension filters. The
    caller invokes this only with no explicit dimension or exact ID.
    """
    rows = [deepcopy(row) for row in rows]
    if query in _BARE_AFFECT:
        # These are bare effect searches, not requests to make a face blush or
        # hand tremble. Keep global techniques and template candidates; retain
        # subject- and preset-specific assets through explicit axis searches.
        def ungrounded_subject(row):
            if row.get("match", {}).get("kind") in ("id", "exact_name"):
                return False
            kind = row.get("catalog_kind")
            if kind == "asset" and row.get("kind") == "preset":
                return True
            if kind not in ("asset", "method") or kind == "method" and explicit_kind == "method":
                return False
            if row.get("target", "").startswith(("subjects.", "character.")) or row.get("target") == "interaction":
                return True
            # A global mood can legitimately require an existing subject
            # (e.g. fatigue/continuing action); the normal profile filter
            # handles those explicit actor contracts. Do not hide the mood.
            return kind == "asset" and row.get("dimension") not in ("mood", "aesthetics", "style") and (
                row.get("requirements", {}).get("min_actors", 0) > 0
                or "subject" in row.get("bindings", {}).values())
        rows = [row for row in rows if not ungrounded_subject(row)]
    qualified = {row["id"]: row for row in rows
                 if row.get("catalog_kind") == "asset"
                 and row.get("match", {}).get("kind") not in ("id", "exact_name")
                 and _reviewed_asset(row)}
    remove = set()
    atom_records = atom_records or {}
    for family, (intent, mechanism, _) in EFFECT_FAMILIES.items():
        if intent not in qualified and mechanism not in qualified:
            continue
        # When a generic affect retrieves only the intent row (e.g. 紧张),
        # advertise its distinct execution role as an optional next step.
        main_role, other_role = ("mood_intent", "execution_mechanism") if intent in qualified else (
            "execution_mechanism", "mood_intent")
        main_id, alternate_id = (intent, mechanism) if intent in qualified else (mechanism, intent)
        main = qualified[main_id]
        alternate = qualified.get(alternate_id)
        if alternate is None:
            # A counterpart explicitly displayed by exact name must not be
            # removed; still preserve separate exact-name retrieval results.
            if any(r["id"] == alternate_id and r.get("catalog_kind") == "asset" for r in rows):
                continue
            raw = atom_records.get(alternate_id)
            if not raw or not _reviewed_asset(raw):
                continue
            alternate = {"id": raw["id"], "name": raw["name"], "dimension": raw["target"],
                         "next_command": ["ds", "assets", "show", raw["id"], "--json"]}
        main["effect_family"] = {
            "id": family, "role": main_role,
            "other_role": {"id": alternate["id"], "name": alternate["name"],
                           "dimension": alternate["dimension"], "role": other_role,
                           "next_command": alternate["next_command"]},
            "note": "同一审美效果的目标与执行策略。分别写不同字段，不等价、不自动同时应用。",
        }
        if alternate_id in qualified:
            remove.add(alternate_id)
            # Preserve family position (strongest retrieved role's first position).
            first = min(rows.index(main), rows.index(alternate))
            rows.remove(main)
            rows.insert(first, main)
    return [row for row in rows if row.get("catalog_kind") != "asset" or row["id"] not in remove]


def covered_mood_projection(scene):
    """Return exact-source pair projection and evidence; never mutate a SceneSpec."""
    fields = scene.get("fields", {})
    mood, aesthetic = fields.get("mood", {}), fields.get("aesthetics", {})
    fixed = scene.get("coherence", {}).get("fixed", {})
    if any(row.get("status") not in ("specified", "inherited", "variable") or row.get("locked")
           for row in (mood, aesthetic)) or {"mood", "aesthetics"} & fixed.keys():
        return None
    for family, (intent, mechanism, projection) in EFFECT_FAMILIES.items():
        if mood.get("source") != "asset:" + intent or aesthetic.get("source") != "asset:" + mechanism:
            continue
        # A user edit can retain the provenance label, so compare both exact
        # reviewed value digests. Changed content, including added prose, stays.
        values = _review()["pair_values"]
        if digest(mood.get("value")) != values[intent] or digest(aesthetic.get("value")) != values[mechanism]:
            return None
        return {"family": family, "projection": projection, "mood_asset": intent,
                "aesthetics_asset": mechanism, "source_mood": deepcopy(mood["value"])}
    return None


def assembly_inventory_records():
    """Enumerate actual assembly definitions, including resolved style contracts.

    The evidence inventory calls this independently of the ordinary asset fact
    registry, because an affect/recipe is not an observed physical proposition.
    """
    from .assets import load_asset_catalog
    from .directions import list_directions
    from .style_presets import list_style_presets, get_style_preset
    from .scene_templates import list_scene_templates, get_scene_template
    from .visual_cards import list_visual_cards
    from .art_routes import list_routes, get_route
    from .frame_recipes import list_frame_recipes, get_frame_recipe
    catalog = load_asset_catalog()
    for row in catalog["assets"]:
        if row["target"] in {"mood", "aesthetics", "style"}:
            yield "asset", row["id"], row
    for row in catalog["presets"]:
        yield "asset_preset", row["id"], row
    for row in list_directions(include_writes=True):
        yield "direction", row["id"], row
    for row in list_style_presets()["presets"]:
        yield "style_preset", row["id"], get_style_preset(row["id"])
    for row in list_scene_templates():
        yield "template", row["id"], get_scene_template(row["id"])
    for row in list_visual_cards():
        yield "visual_card", row["id"], row
    for row in list_routes()["routes"]:
        yield "route", row["id"], get_route(row["id"])
    for row in list_frame_recipes():
        yield "frame_recipe", row["id"], get_frame_recipe(row["id"])


def assembly_inventory_review():
    """Map each live key to its frozen reviewed disposition (or explicit drift)."""
    return {(kind, identity): assembly_review_record(kind, identity, value)
            for kind, identity, value in assembly_inventory_records()}
