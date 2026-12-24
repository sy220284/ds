"""Offline single-portrait proposals using the same planner and delivery validators as the CLI."""
import re

from .compiler import compile_scene
from .frame_coordination import require_coordination
from .intent_planner import plan_intent, apply_plan
from .render.render_service import prepare_render_prompt
from .shot_options import shot_options
from .workflow import WorkflowError


def _defaults(scene):
    fields = scene["fields"]
    defaults = {}

    def fill(path, value):
        if path not in fields or fields[path] == {"status": "unknown", "value": None}:
            fields[path] = {"status": "specified", "value": value, "source": "create:portrait"}
            defaults[path] = value

    fill("aspect_ratio", "4:5")
    if not fields.get("scene", {}).get("value"):
        raise WorkflowError("create_scene", "请提供地点，例如「场景：雨后街角」。", "scene")
    return defaults


def _rank(pool, count, scene):
    """Greedy coverage of scale, viewpoint and position after hard constraints."""
    goal = scene["goal"]
    fields = scene["fields"]
    moving = any(k.endswith((".action", ".pose", ".hand_gesture")) for k in fields)
    direction = next((r["value"] for k, r in fields.items() if k.endswith(".gaze")), "")
    target = .5
    if isinstance(direction, str):
        if re.fullmatch(r"(?:看向|看着|注视)左(?:边|侧|方)", direction):
            target = 2/3
        elif re.fullmatch(r"(?:看向|看着|注视)右(?:边|侧|方)", direction):
            target = 1/3
    prefer = "environment" if "环境人像" in goal else "portrait" if moving else "waist"
    chosen = []

    def features(row):
        x, _, width, height = row["box"]
        return row["id"].split("/")[-1].split("-")[0], x+width/2, height, row["camera.angle"]

    def score(row):
        family, x, height, angle = features(row)
        fit = (family == prefer) + (1 - abs(x-target)*1.5)
        novelty = min((2*(family != f) + abs(x-cx) + abs(height-h) + .6*(angle != a)
                       for f, cx, h, a in map(features, chosen)), default=0)
        return fit + novelty

    remaining = list(pool)
    while remaining and len(chosen) < count:
        best = max(remaining, key=score)
        remaining.remove(best)
        chosen.append(best)
    return chosen


def create_portraits(text, *, count=1, direction=None, closed=False, avoid=()):
    if not 1 <= count <= 8:
        raise WorkflowError("create_count", "候选数为 1 至 8。", "count")
    plan = plan_intent({"text": text})
    if plan["constraints"]["profile"] != "portrait" or plan["constraints"]["subject_count"] != 1:
        raise WorkflowError("create_subject", "请明确一位人物和场景，多人或无人场景请使用 plan。", "text")
    scene = apply_plan(plan, "literal")
    defaults = _defaults(scene)
    fields = scene["fields"]
    styled = bool(fields.get("style", {}).get("value"))
    if styled and direction is not None:
        raise WorkflowError("create_style", "已指定风格，请勿另选方向。", "direction")
    explore = [] if styled else [direction if direction is not None else "natural-snapshot"]
    if explore and direction is None:
        defaults["direction"] = explore[0]
        # Keep facial detail out of distant views. These are editing hints,
        # not fabricated clothing, props, a gaze target, or a new action.
        if "texture" not in fields:
            defaults["texture"] = "保留真实材质和自然明暗过渡，避免过度锐化与磨皮"
            fields["texture"] = {"status": "specified", "value": defaults["texture"], "source": "create:portrait"}
    args = dict(expand=True, explore=explore, closed=closed)
    preview = shot_options(scene, avoid=avoid, **args)
    options = []
    for row in _rank(preview["options"], count, scene):
        selected = shot_options(scene, select=row["id"], **args)
        compiled = require_coordination(compile_scene(selected, delivery=True))
        if not compiled["ok"]:
            raise WorkflowError("create_blocked", "候选未通过最终交付验证。", "fields",
                                details={"issues": compiled["issues"][:6]})
        rendered = prepare_render_prompt(compiled, "compact", None)
        options.append({"id": row["id"], "scene": selected, "prompt": rendered["prompt"]})
    return {"options": options, "defaults": defaults, "questions": plan["questions"],
            "shortfall": count-len(options), "actual_image": "not_inspected", "backend_called": False}
