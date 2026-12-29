"""Cross-domain checks on authored frame facts, not image or language inference."""
from __future__ import annotations

import re
from .body_contacts import contact_hand_targets, contact_layout_issues
from .frame_visibility import excluded_anchor_ids, subject_part_visible, _lists, _scopes
from .global_layout_controls import _bindings, _structure, _existing_gaze, _known_target, _OFFSCREEN, _CAMERA
from .global_scene_controls import _field_value
from .causal_coordination import validate_causal_actions, prop_anchors as _prop_anchors, independent_prop_targets
from .action_stages import detached_stage_parts

from .author_facts import FIRST_READ as _LEAD, goal_primary_targets, excluded_primary_targets

_ROOT = "fields.scene.value.controls"


def _obj(value):
    return value if isinstance(value, dict) else {}


def _value(fields, key):
    return _field_value(fields, key)


def _exact_anchor(raw, anchors):
    hits = [key for key,row in anchors.items() if raw in (row["label"], "anchor:"+key)]
    return hits[0] if len(hits) == 1 else None


def priority_claims(value, anchors):
    """Read explicit anchor aliases or narrowly scoped conventional clauses.

    Unknown remaining prose is not silently considered validated by a matching
    first clause. Return the known prefix and whether more review is needed.
    """
    if isinstance(value, dict) and set(value) == {"anchor"}:
        raw = value["anchor"]
        return ([raw.removeprefix("anchor:")], False) if isinstance(raw,str) else ([],True)
    if not isinstance(value,str):
        return [], value is not None
    if (exact := _exact_anchor(value.strip(), anchors)) is not None:
        return [exact], False
    clauses = [part.strip() for part in re.split(r"[，,；;。]", value.strip()) if part.strip()]
    if not clauses:
        return [], True
    first = _LEAD.fullmatch(clauses[0])
    if first is None or (anchor := _exact_anchor(first[1].strip(), anchors)) is None:
        return [], True
    claims = [anchor]
    for clause in clauses[1:]:
        match = re.fullmatch(r"(?:再看|然后看|其次看|最后看|第二眼看|再读)\s*(.+)", clause)
        if not match or (anchor := _exact_anchor(match[1].strip(), anchors)) is None:
            return claims, True
        claims.append(anchor)
    return claims, False


def goal_primary_resolution(goal, anchors):
    """Affirmative first-read claims against existing visible anchor labels.

    Generic 人物/主体 is only resolved when one declared actor anchor exists.
    Unknown targets remain conditional; don't fabricate an entity or answer a
    quoted/negated/questionable request.
    """
    claims=[]; unbound=[]
    actor_anchors=[key for key,row in anchors.items() if row.get("subject")]
    for raw in goal_primary_targets(goal):
        identity=_exact_anchor(raw,anchors)
        if identity is None and raw in ("人物","主体") and len(actor_anchors)==1:
            identity=actor_anchors[0]
        if identity is None:
            unbound.append(raw)
        else:
            claims.append(identity)
    return list(dict.fromkeys(claims)),list(dict.fromkeys(unbound))


def goal_primary_claims(goal, anchors):
    """Narrow compatibility helper for the resolved primary anchor IDs."""
    return goal_primary_resolution(goal,anchors)[0]


def priority_anchor(value, anchors):
    claims, _ = priority_claims(value, anchors)
    return claims[0] if claims else None


def controls_for(scene):
    return _obj(_obj(_value(scene["fields"], "scene")).get("controls"))


def validate_frame_coordination(scene):
    """Call after component validation; all hard errors rely on explicit claims."""
    fields, layout, anchors, blocking, subjects, layout_controls = _structure(scene)
    controls = controls_for(scene)
    excluded = excluded_anchor_ids(scene)
    attention = layout.get("attention", [])
    primary = attention[0] if attention else None
    issues = []

    def issue(code, path, message, severity="warning", **other):
        issues.append({"severity":severity,"code":"HARMONY_"+code,"path":path,"message":message,**other})

    priority = _value(fields, "visual_priority")
    reading_claims, unresolved_priority = priority_claims(priority, anchors)
    focus = reading_claims[0] if reading_claims else None
    if focus is not None:
        if (any(key not in anchors or key in excluded for key in reading_claims)
                or len(set(reading_claims)) != len(reading_claims)
                or (attention and reading_claims != attention[:len(reading_claims)])):
            issue("PRIORITY_CONFLICT", "fields.visual_priority", "第一阅读点与布局顺序或出画声明冲突；只保留一个明确来源。", "error",
                  expected=attention or primary, actual=reading_claims)
        elif unresolved_priority:
            issue("PRIORITY_REVIEW", "fields.visual_priority", "第一阅读点已对应，但其余重心文字未能唯一核对；请同步结构化阅读顺序。")
    elif isinstance(priority, dict) and set(priority) == {"anchor"}:
        issue("PRIORITY_CONFLICT", "fields.visual_priority", "anchor 须引用同帧已声明的锚点。", "error")
    elif primary and priority is not None:
        issue("PRIORITY_REVIEW", "fields.visual_priority", "已有明确布局阅读顺序，但独立重心文字无法精确对应；复核文字是否与第一阅读点一致。")

    # Auto-create carries a complete source brief, including unstructured
    # prose. When an actual first-read phrase resolves to an existing anchor,
    # it is author-owned rather than a second unrelated layout preference.
    # Excluded carriers are removed before automatic region planning. Their
    # absence must not downgrade an explicit incompatible first-read target
    # into merely unbound prose, even if attention is empty or prose accepted.
    goal_targets = goal_primary_targets(scene.get("goal"))
    if contradictory := excluded_primary_targets(fields,scene.get("goal"),goal_targets):
        issue("PRIORITY_CONFLICT","goal",
              "作者明确第一阅读点已被同帧排除；请保留目标入画，或重新选择首读点。",
              "error",actual=contradictory)

    objects = blocking.get("objects", {})
    actors = blocking.get("actors", {})
    bindings = _bindings(anchors, layout_controls)
    detached = detached_stage_parts(scene)
    issues.extend(contact_layout_issues(scene, actors, objects, anchors, bindings, excluded, detached))
    framing_excluded = set(_lists(_obj(_value(fields,"framing")), "excluded"))
    duties = {row["anchor"]: row for row in controls.get("element_duties", []) if "anchor" in row}
    object_duties = {row["object"]: row for row in controls.get("element_duties", []) if "object" in row}
    declared_primary = [key for key,row in duties.items() if row["role"] == "primary"]
    declared_primary += ["object:"+key for key,row in object_duties.items() if row["role"] == "primary"]
    # Compare all explicit first-focus owners even if the attention list is omitted.
    if primary is None and focus in anchors and focus not in excluded:
        primary = focus
    if primary is None and len(declared_primary) == 1:
        declared = declared_primary[0]
        if declared in anchors and declared not in excluded:
            primary = declared
        elif declared.startswith("object:") and declared not in framing_excluded:
            # An object-level visual duty can own a primary point only when
            # it resolves to one visible layout region. Multiple regions
            # or an unbound physical object do not establish which box.
            ids = _prop_anchors(declared, anchors, bindings, objects) - excluded
            if len(ids) == 1:
                primary = next(iter(ids))
    # Compare author goal with the final, derived primary, not just the
    # initially declared attention list.
    layout_source=str(fields.get("layout",{}).get("source",""))
    goal_claims,unbound_primary=goal_primary_resolution(scene.get("goal"),anchors)
    automatic = layout_source.startswith("shot:") and layout_source.endswith(":auto")
    # An exact anchor-backed goal takes precedence over contradictory
    # manual or automatic first-read declarations. Only automatic planning
    # creates a review requirement for an unresolved external goal target.
    if (len(goal_claims)>1 or any(key in excluded or
            (primary is not None and primary!=key) or (focus is not None and focus!=key)
            for key in goal_claims)):
        issue("PRIORITY_CONFLICT","goal",
              "作者明确第一阅读点与已保存的画面布局/重心冲突；请同步修订布局与目标。",
              "error",expected=primary or focus,actual=goal_claims)
    elif automatic and unbound_primary and (primary is not None or focus is not None):
        issue("PRIORITY_REVIEW","goal",
              "作者另有第一阅读点，但未唯一绑定可见锚点；请确认该目标，不能同时指定不同的自动首读。",
              expected=primary or focus,actual=unbound_primary)

    if len(declared_primary) > 1:
        issue("PRIORITY_CONFLICT", _ROOT+".element_duties", "只能声明一个主落点。", "error")
    if priority is not None and not reading_claims and declared_primary and not any(
            row["code"] in {"HARMONY_PRIORITY_REVIEW","HARMONY_PRIORITY_CONFLICT"} for row in issues):
        # With no layout, object-level duties can still own the first focus.
        # Match only exact declared object labels; otherwise keep the prose
        # for review instead of asserting that it agrees.
        object_labels = {"object:"+key:{"label":row["label"]} for key,row in objects.items()}
        object_claims, unknown = priority_claims(priority, object_labels)
        if object_claims and object_claims[0] not in declared_primary:
            issue("PRIORITY_CONFLICT", "fields.visual_priority", "物件重心文字与已声明的唯一主落点不一致。", "error")
        elif not object_claims or unknown or len(object_claims) > 1:
            issue("PRIORITY_REVIEW", "fields.visual_priority", "独立重心文字未能与已声明主落点唯一对应；请核对或用同一明确来源。")
    for key,row in duties.items():
        if key not in anchors or key in excluded:
            issue("ELEMENT_SCOPE", _ROOT+".element_duties", "职责须指向同帧实际可见的锚点。", "error", anchor=key)
        elif primary and ((row["role"] == "primary") != (key == primary)):
            issue("PRIORITY_CONFLICT", _ROOT+".element_duties", "元素职责与唯一阅读起点不一致。", "error", anchor=key)
    for key,row in object_duties.items():
        target = "object:"+key
        if key not in objects:
            issue("ELEMENT_SCOPE", _ROOT+".element_duties", "物件职责必须引用已声明的 blocking.objects ID。", "error", object=key)
            continue
        ids = _prop_anchors(target, anchors, bindings, objects)
        if target in framing_excluded or (ids and ids <= excluded):
            issue("ELEMENT_SCOPE", _ROOT+".element_duties", "元素职责引用了明确出画的物件。", "error", object=key)
        if ids & duties.keys():
            issue("ELEMENT_DUTY_CONFLICT", _ROOT+".element_duties", "同一物件的锚点与物件职责不能重复声明。", "error", object=key)
        if primary and ((row["role"] == "primary") != (primary in ids)):
            issue("PRIORITY_CONFLICT", _ROOT+".element_duties", "物件职责与唯一阅读起点不一致。", "error", object=key)
    claims = {}
    gaze_claims = {}
    relations = controls.get("story_relations", [])
    for index, row in enumerate(relations):
        actor = row["subject"]
        actor_record = _obj(actors.get(actor))
        hands = contact_hand_targets(actor_record)
        path = f"{_ROOT}.story_relations.{index}"
        if _scopes(scene).get(actor, {}).get("mode") == "offscreen":
            issue("REACTION_OUTSIDE_FRAME",path,"叙事明确要求人物可见反应，但人物不在本镜可见范围。","error")
        unresolved = []
        for side in ("left","right"):
            key = side + "_hand_contact"
            declared = row.get(key)
            actual = hands.get(side)
            if declared is None:
                if actual and subject_part_visible(scene,actor,side+"_hand"):
                    unresolved.append(side)
                continue
            previous = claims.setdefault((actor,side), declared)
            if previous != declared or (declared == "free" and actual is not None) or (declared != "free" and actual != declared):
                issue("HAND_CONFLICT",path+"."+key,"反应所需的手部状态与本帧主要接触不一致；请同步 blocking，不能让同一只手同时做两件互斥的事。","error",
                      actor=actor, declared=declared, actual=actual)
            elif not subject_part_visible(scene,actor,side+"_hand"):
                issue("REACTION_OUTSIDE_FRAME",path+"."+key,"叙事要求可见的手部反应，但该手已明确出画。","error")
        gaze = row.get("reaction_gaze_target")
        if gaze is not None:
            known = gaze == _CAMERA or gaze in _OFFSCREEN or _known_target(gaze, subjects, objects, bindings)
            existing = [target for _,target in _existing_gaze(fields, blocking, actor, subjects, objects)]
            existing += [route["target"] for route in layout_controls.get("gaze", []) if route["actor"] == actor]
            previous = gaze_claims.setdefault(actor, gaze)
            if not known or previous != gaze or any(target != gaze for target in existing):
                issue("GAZE_CONFLICT",path+".reaction_gaze_target","反应视线与同帧已声明的注视目标不一致，或引用未知实体。","error")
            elif not existing:
                issue("GAZE_CONFLICT",path+".reaction_gaze_target","反应视线须同时由人物 gaze 或布局视线承载；避免写入两个独立目标。","error")
            elif not any(subject_part_visible(scene,actor, part) for part in ("left_eye","right_eye")):
                issue("REACTION_OUTSIDE_FRAME",path+".reaction_gaze_target","反应视线要求可见眼睛，但双眼明确在画外。","error")
        if unresolved:
            issue("REACTION_REVIEW",path,"反应文字与已占用手部未建立明确对应；核对动作、接触、视线是否由同一事件解释。",actor=actor,hands=unresolved)

    causal_issues, covered_contacts = validate_causal_actions(scene, controls)
    issues.extend(causal_issues)

    # Two different held props can be perfectly reasonable. Do not remove or
    # reject them; request an authored relationship for visible multiple props,
    # even without a layout or attention list. Object duties avoid extra anchors.
    for actor, record in actors.items():
        held = {target for side,target in contact_hand_targets(record).items()
                if subject_part_visible(scene,actor,side+"_hand") and target.startswith("object:")
                and target[7:] in objects and objects[target[7:]]["kind"] == "prop"}
        if len(held) < 2:
            continue
        visible = {}
        for target in held:
            ids = _prop_anchors(target, anchors, bindings, objects)
            if target in framing_excluded or (ids and ids <= excluded):
                continue
            visible[target] = ids - excluded
        if len(independent_prop_targets(visible,objects,detached)) < 2:
            continue
        missing = [objects[target[7:]]["label"] for target, ids in sorted(visible.items())
                   if target not in covered_contacts.get(actor,set()) and target[7:] not in object_duties and not (ids and ids <= duties.keys())]
        if missing:
            issue("PROP_DUTY_REVIEW", _ROOT+".element_duties",
                  "同一人物同时持有多个可见物件，请交代它们与画面目标的关系；可直接绑定物件职责，无需新增布局或道具。", actor=actor, props=missing)
            continue
        unexplained = [objects[target[7:]]["label"] for target in sorted(visible)
                       if target not in covered_contacts.get(actor,set())]
        if not unexplained:
            continue
        # Separate visual weighting from action causality. Gate only when
        # explicit simultaneous action evidence or competing reading targets
        # warrant resolving the unexplained held props.
        competing = sum(bool(ids & set(attention)) for ids in visible.values()) >= 2
        explicit_action = bool(record.get("phase") not in (None,"rest") or record.get("action_stage")
                               or any(r["subject"] == actor for r in relations)
                               or any(r["subject"] == actor for r in controls.get("causal_actions",[])))
        if competing or explicit_action:
            issue("PROP_CAUSAL_REVIEW", _ROOT+".causal_actions",
                  "已明确多个同时持物动作/阅读点；只有视觉职责并不解释为什么此人同时操作这些物件。请为未关联持物声明当前事件反应或独立任务，核对实际手部接触；也可由作者删去无关物件。",
                  actor=actor,props=unexplained)
        else:
            issue("CAUSAL_UNASSESSED",_ROOT+".element_duties",
                  "已提供旧式职责理由，但不足以核验实际动作因果；保留作者意图，未推断其不合理。",actor=actor,props=unexplained)
    return issues


def require_coordination(result):
    """An opt-in delivery gate; old structural validation remains compatible."""
    if not result["ok"] or result["coordination_status"] != "needs_review":
        return result
    blocker = {"severity":"error","code":"COORDINATION_REVIEW_REQUIRED","path":"fields.composition",
               "message":"先处理协调性复核项；规格完整并不代表整体构图协调。"}
    gated = {**result, "ok":False, "issues":[*result["issues"], blocker]}
    # Optional diagnostic reports retain their independent readiness. Only the
    # admission state of the requested prompt must reflect this new blocker.
    capabilities = result.get("capabilities")
    if capabilities is not None and "prompt" in capabilities:
        prompt = capabilities["prompt"]
        gated["capabilities"] = {**capabilities, "prompt": {**prompt, "ready": False,
            "issues": [*prompt["issues"], {"code": blocker["code"], "path": blocker["path"],
                "message": blocker["message"], "fix": "处理现有协调性复核项后重新校验；不要为此添加无关构图手法。"}]}}
    if "prompt" in gated:
        gated.update(prompt="", prompt_blocks=[])
    return gated


def coordination_status(issues):
    if any(row["severity"] == "error" for row in issues):
        return "blocked"
    # Missing a named method category is useful advice, never a requirement to
    # add another method. The gate targets unresolved competing facts/roles.
    advisory = {"HARMONY_PATH_REVIEW","HARMONY_SPACE_REVIEW","HARMONY_WEIGHT_REVIEW","HARMONY_LOOK_REVIEW",
                "HARMONY_OVER_ORCHESTRATION","HARMONY_ROLE_DENSITY","HARMONY_CAUSAL_UNASSESSED"}
    return "needs_review" if any(row["code"] == "GLOBAL_LOOK_REGION_REVIEW_REQUIRED"
                                 or row["code"].startswith("HARMONY_") and row["code"] not in advisory
                                 for row in issues) else "ready"
