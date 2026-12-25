"""Same-frame manual portrait criteria derived from admitted shot evidence.

No image decoding, no inferred landmark coordinates, and no hidden-body
requirements. The caller owns the review fingerprint and observation state.
"""
from __future__ import annotations

import re

from .composition_policy import classify_scene
from .core.scene_contract import BODY_MOTION_AXES, FACE_MOTION_AXES
from .figure_scale import full_figure
from .portrait_motion import anatomy_plan, motion_witnesses
from .scene_context import nonphotographic_medium
from .scene_visual_effects import effect_value

_ACTIVE = {"specified", "inherited", "variable"}
_MOTION_LABELS = {
    "action": "动作", "pose":"姿态", "expression":"神情", "gaze":"视线",
    **BODY_MOTION_AXES, **FACE_MOTION_AXES,
}
_FACE_AXES = {"expression","gaze","head_pose",*FACE_MOTION_AXES}
_BODY_AXES = {"pose","body_balance","body_orientation"}
_KINDS = {"portrait_motion","portrait_anatomy","portrait_appearance",
          "portrait_lighting","portrait_composition"}


def add_portrait_checks(scene, anchors, add, identify):
    """Extend generated solo photo checklists with observable current facts."""
    fields = scene["fields"]
    if not str(fields.get("layout",{}).get("source","")).startswith("shot:") or nonphotographic_medium(fields):
        return
    visible = [a for a in anchors.values() if a.get("subject") and a.get("keep",True)]
    if len(visible) != 1:
        return
    anchor=visible[0]
    actor=anchor["subject"]
    prefix="character." if actor=="main" and any(p.startswith("character.") for p in fields) else "subjects."+actor+"."
    if not any(p.startswith(prefix) for p in fields):
        return
    policy=classify_scene(scene)
    if policy["prefix"] != prefix or policy["role"] in ("detail_insert","interaction","unresolved","nonphoto"):
        # Unsupported or indirect scopes retain the base review contract.
        return
    full=full_figure(anchor)
    face=anchor.get("role") == "面部"
    h=anchor["box"][3]
    far=full and h<.25 and anchor.get("label") not in ("卧姿全身",)
    face_hidden=policy["facts"]["back"] or policy["facts"]["mask"]
    def visible_axis(axis):
        if axis=="footwork":return full and not far
        if axis in _BODY_AXES or axis=="hand_gesture":return not face and not far
        if axis in _FACE_AXES:
            return not far and not face_hidden
        return not far or axis=="action"
    seen_sources=set()
    for witness in motion_witnesses(scene):
        if witness["actor"] != actor:
            continue
        for axis, cue in witness["axes"].items():
            if not visible_axis(axis):
                continue
            expected={"actor":actor,"phase":witness["phase"],"axis":axis,"declared":cue}
            add(identify("portrait.motion",actor,witness["phase"],axis,witness["source"]),
                "portrait_motion",f"{_MOTION_LABELS.get(axis,axis)}在当前帧符合动作相位；指出可见依据",
                expected,"fields."+witness["source"],evidence_required=True)
            seen_sources.add(witness["source"])
    # Typed/explicit facts can exist even when their precedence prevents any
    # proposed cue. Never make their coverage depend on a generated witness.
    for axis,label in _MOTION_LABELS.items():
        path=prefix+axis
        row=fields.get(path,{})
        if (path in seen_sources or row.get("status") not in _ACTIVE or
                str(row.get("source","")).startswith("default:") or not visible_axis(axis)):
            continue
        val=row.get("value")
        if val in (None,"",{},[]):
            continue
        add(identify("portrait.motion",actor,"author",axis),"portrait_motion",
            f"可见{label}符合明确事实；不能辨别时填待确认",
            {"actor":actor,"axis":axis,"declared":val},"fields."+path,evidence_required=True)
    if full and (reference:=anatomy_plan(scene,h)):
        add(identify("portrait.anatomy",actor),"portrait_anatomy",
            "可见人体各段、关节及透视关系自然；不以姿态外接框高度推断实际身高",
            {"actor":actor,"reference":reference},"fields.layout.value.anchors",evidence_required=True)

    # Visible neutral skin/wardrobe details are assessed, not invisible pores.
    for axis,label in (("skin_finish","可辨皮肤的总体肤色和自然质感"),
                       ("ornament","可见配饰和随身物"),
                       ("hand_gesture","入画的手和所持物")):
        path=prefix+axis
        row=fields.get(path,{})
        if (row.get("status") not in _ACTIVE or not row.get("value") or far
                or axis=="skin_finish" and face_hidden or axis in ("ornament","hand_gesture") and face
                or axis=="hand_gesture" and not str(row.get("source","")).startswith("default:")):
            continue
        required=not(axis=="hand_gesture" and not full)
        add(identify("portrait.appearance",actor,axis),"portrait_appearance",
            f"{label}与声明一致；无清晰依据时填待确认",
            {"actor":actor,"axis":axis,"declared":row["value"]},"fields."+path,
            required=required,evidence_required=True)

    light=fields.get("light",{})
    value=light.get("value")
    if (light.get("status") in _ACTIVE and isinstance(value,str) and
            (effect_value("light",value) or re.search("侧光|逆光|背光|顶光|窗光|受光|阴影|亮暗|明暗",value))):
        add("portrait.lighting","portrait_lighting",
            "受光与阴影方向、主体轮廓和背景层次符合光线设计，指出实际亮暗区域",
            {"declared":value},"fields.light",evidence_required=True)
    comp=fields.get("composition",{})
    value=comp.get("value")
    if (comp.get("status") in _ACTIVE and isinstance(value,str) and
            re.search("三分|对称|中轴|引导|轮廓|留白|框景|透视|空间|居中|边缘",value)):
        add("portrait.composition","portrait_composition",
            "指定构图手法可辨，主体位置、留白、轮廓与环境结构相互协调",
            {"declared":value},"fields.composition",evidence_required=True)


def correction_for(results):
    """Repair only observed portrait failures, with all verified passes protected."""
    relevant=[r for r in results if r["kind"] in _KINDS]
    failed=[r for r in relevant if r["state"]=="fail" and r.get("note")]
    if not failed:
        return {}
    preserve=[r for r in results if r["state"]=="pass"]
    def brief(row):
        return {"id":row["id"],"label":row["label"],**({"note":row["note"]} if row.get("note") else {})}
    lines=["只修正以下已观察到的失败项，其他未检查的事实不推断为失败。"]
    from .render.scene_render import _format_visual_value
    def target(row):
        expected = row["expected"]
        value = expected.get("declared", expected.get("reference", {}).get("prose", row["label"]))
        return _format_visual_value(value, path=row["source"].removeprefix("fields."))
    lines.extend(f"{r['label']}；实际偏差：{r['note']}；目标：{target(r)}。" for r in failed)
    if preserve:
        lines.append("保持以下已通过的检查项，不为修正其他维度而改变：")
        lines.extend(r["label"] for r in preserve)
    return {"portrait_correction":{"failed":[brief(r) for r in failed],
            "preserve":[brief(r) for r in preserve],
            "unknown":[brief(r) for r in relevant if r["state"]=="unknown" or r["state"]=="fail" and not r.get("note")],
            "prompt":"\n".join(lines),"scope":"manual_observed_failures_only","actual_image":"not_inspected"}}
