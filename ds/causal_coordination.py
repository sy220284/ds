"""Typed, authored single-frame cause/response links; no inferred NLP or physics.

Visual roles answer *where attention goes*. Causal actions answer *why a
particular actor is doing a declared visible task*. Neither proves pixels.
"""
from __future__ import annotations

from .body_contacts import contact_hand_targets, explicit_empty_hand_path, object_contact_matches
from .action_stages import detached_stage_parts, _stage_claims
from .frame_visibility import excluded_anchor_ids, subject_part_visible, _lists, _scopes

ROOT = "fields.scene.value.controls"
KINDS = {"event_response": "因当前事件", "parallel_task": "同帧独立任务"}
ACTIONS = {"shield_free_hand": "空手遮挡", "hold": "持稳", "operate": "操作",
           "carry": "携带", "turn_head": "转头", "look": "注视", "express": "神情反应"}
HANDS = {"left": "左", "right": "右"}
HEAD_DIRECTIONS = {"forward":"正前方","left":"左","right":"右","up":"上","down":"下",
                   "up_left":"左上","up_right":"右上","down_left":"左下","down_right":"右下"}
MOUTHS = {"closed":"唇线闭合","pressed":"双唇轻抿","parted":"双唇微张","smile":"自然笑意"}
HAND_ACTIONS = {"shield_free_hand", "hold", "operate", "carry"}
OBJECT_ACTIONS = {"hold", "operate", "carry"}
ACTION_KEYS = {**{action: {"hand", "target"} for action in HAND_ACTIONS},
               "turn_head":{"head_direction"}, "look":{"target"}, "express":{"mouth"}}
ACTION_OPTIONALS = {"shield_free_hand":{"hand_contact"}, "look":{"gaze_scope"}}


def _obj(value):
    return value if isinstance(value, dict) else {}


def _active(fields, path):
    row = _obj(fields.get(path))
    return row.get("value") if row.get("status") in ("specified", "inherited", "variable") else None


def prop_anchors(target, anchors, bindings, objects):
    """Use an explicit binding first, then the existing exact ID/label rule."""
    matched = {key for key, ref in bindings.items() if ref == target}
    if matched:
        return matched
    identity = target.removeprefix("object:")
    if identity in anchors and identity not in bindings:
        return {identity}
    label = _obj(objects.get(identity)).get("label")
    matches = {key for key, row in anchors.items() if key not in bindings and row["label"] == label}
    return matches if len(matches) == 1 else set()


def _entity_anchors(target, anchors, bindings, objects):
    if target.startswith("anchor:"):
        return {target[7:]} if target[7:] in anchors else set()
    if target.startswith("object:"):
        return prop_anchors(target, anchors, bindings, objects)
    return {key for key, ref in bindings.items() if ref == target}


def _visible_reference(target, anchors, bindings, objects, subjects, scene, excluded, framing_excluded):
    """Return unknown entity as None; only explicit exclusion is hidden."""
    from .global_layout_controls import _known_target
    if target.startswith("anchor:"):
        if target[7:] not in anchors:
            return None
    elif not _known_target(target, subjects, objects, bindings):
        return None
    # Offscreen direct subject is not its reflection.
    if target.startswith("subject:") and _scopes(scene).get(target[8:], {}).get("mode") == "offscreen":
        return False
    ids = _entity_anchors(target, anchors, bindings, objects)
    return not (target in framing_excluded or (ids and ids <= excluded))


def _same_target(a, b, objects, detached):
    return (a == b or object_contact_matches(a, b, objects, detached=detached)
            or object_contact_matches(b, a, objects, detached=detached))


def _shape_conflict(left, right):
    # Smile (expression) is compatible with a closed or parted lip line.
    # Only the explicitly opposed lip openings are incompatible.
    return ((left in {"closed","pressed"} and right == "parted")
            or (right in {"closed","pressed"} and left == "parted"))


def validate_causal_actions(scene, controls):
    """Return diagnostics and authored actor/contact links with actual evidence."""
    from .global_layout_controls import _bindings, _structure, _existing_gaze, _known_target, _OFFSCREEN, _CAMERA
    fields, _, anchors, blocking, subjects, layout_controls = _structure(scene)
    bindings = _bindings(anchors, layout_controls)
    actors, objects = blocking.get("actors", {}), blocking.get("objects", {})
    excluded = excluded_anchor_ids(scene)
    framing = _obj(_active(fields,"framing"))
    framing_excluded = set(_lists(framing, "excluded"))
    framing_visible = set(_lists(framing, "visible"))
    detached = detached_stage_parts(scene)
    rows = controls.get("causal_actions", [])
    event = controls.get("event_beat", {})
    issues, covered = [], {}
    hand_claims, head_claims, gaze_claims, mouth_claims = {}, {}, {}, {}

    def issue(code, path, message, severity="error", **details):
        issues.append({"severity":severity,"code":"HARMONY_CAUSAL_"+code,
                       "path":path,"message":message,**details})

    def visible(ref):
        return _visible_reference(ref, anchors, bindings, objects, subjects, scene, excluded, framing_excluded)

    unbound = set()

    def review_binding(ref, path):
        if anchors and not _entity_anchors(ref, anchors, bindings, objects) and ref not in unbound:
            unbound.add(ref)
            issue("BINDING_REVIEW",path,
                  "已有布局却无法唯一定位此必须可见的因果承载物；请明确直接实体绑定/唯一标签，不能假定同名或倒影即是该物。",
                  "warning",target=ref)

    event_refs = []
    if "id" in event:
        for key, ref in [("cue",event["cue"]), *[(f"affected.{i}",r) for i,r in enumerate(event.get("affected",[]))]]:
            status = visible(ref)
            if status is None:
                issue("UNKNOWN_CUE", ROOT+".event_beat."+key, "事件线索和受影响对象须引用同帧已声明的锚点或实体。")
            elif not status:
                issue("HIDDEN_CUE", ROOT+".event_beat."+key, "当前事件声明的可见线索或受影响对象已明确出画。")
            else:
                event_refs.append(ref)
                review_binding(ref, ROOT+".event_beat."+key)

    def linked_to_event(target):
        target_ids = _entity_anchors(target, anchors, bindings, objects)
        return any(_same_target(target, ref, objects, detached)
                   or bool(target_ids & _entity_anchors(ref, anchors, bindings, objects))
                   for ref in event_refs)

    for index, row in enumerate(rows):
        path = f"{ROOT}.causal_actions.{index}"
        actor, action = row["subject"], row["action"]
        record = _obj(actors.get(actor))
        gaze = _obj(record.get("gaze"))
        # Match _existing_gaze's canonical namespace; core character specs
        # need not declare pose (or any particular optional face field).
        prefix = ("character" if actor == "main" and not any(
            isinstance(key,str) and key.startswith("subjects.main.") for key in fields)
                  else f"subjects.{actor}")
        if row["kind"] == "event_response" and row["event"] != event.get("id"):
            issue("EVENT_CONFLICT", path+".event", "反应须绑定本帧明确声明的 event_beat.id，不能引用另一个未声明事件。")
        if _scopes(scene).get(actor, {}).get("mode") == "offscreen":
            issue("OUTSIDE_FRAME", path+".subject", "此反应要求人物可见，但该人物已明确出画。")
        target = row.get("target")
        if action in HAND_ACTIONS:
            side = row["hand"]
            desired = "free" if action == "shield_free_hand" else target
            hands = contact_hand_targets(record)
            actual = hands.get(side)
            # A given hand cannot supply two distinct simultaneous contacts.
            previous = hand_claims.setdefault((actor,side), desired)
            for story in controls.get("story_relations", []):
                if story["subject"] == actor and story.get(side+"_hand_contact") is not None:
                    if not _same_target(desired, story[side+"_hand_contact"], objects, detached):
                        issue("HAND_CONFLICT",path+".hand","同一只手的事件反应与叙事接触声明不同。")
            explicit_free = (row.get("hand_contact") == "free"
                             or explicit_empty_hand_path(record,path) is not None
                             or any(story["subject"] == actor and story.get(side+"_hand_contact") == "free"
                                    for story in controls.get("story_relations",[])))
            if not _same_target(previous, desired, objects, detached):
                issue("HAND_CONFLICT",path+".hand","同一只手的因果行动要求互不相容的接触。")
            elif ((actual is not None and not _same_target(actual, desired, objects, detached))
                    or (desired != "free" and actual is None and explicit_empty_hand_path(record,path))):
                issue("HAND_CONFLICT",path+".hand","反应/任务需要的手部状态与同帧 blocking 的明确接触冲突。",
                      actor=actor,expected=desired,actual=actual)
            elif actual is None and (desired != "free" or not explicit_free):
                issue("CONTACT_REVIEW",path+".hand","动作所需手部状态缺少明确空手/接触证据；未填手侧不等于空手或已持物。",
                      "warning",actor=actor,expected=desired)
            elif desired != "free":
                contacts = [contact for contact in record.get("contacts",[])
                            if contact["part"] == side+"_hand"]
                if action == "carry" and any(contact["mode"] in {"touch","lean"} for contact in contacts):
                    issue("CONTACT_MODE_CONFLICT",path+".hand",
                          "携带要求手承担持物；此处明确接触方式仅为轻触或倚靠，不能把它当作承载。")
                elif action == "hold" and any(
                        contact["mode"] == "lean" or
                        (contact["mode"] == "touch" and contact.get("role") != "stabilize"
                         and contact.get("grip") != "fingertip_press")
                        for contact in contacts):
                    issue("CONTACT_MODE_REVIEW",path+".hand",
                          "明确轻触或倚靠尚不足以证明该手稳住物件；可说明支承分工/指腹压稳，或统一接触方式与实际任务。",
                          "warning",actor=actor,expected=desired)
                else:
                    covered.setdefault(actor,set()).add(actual)
            if not subject_part_visible(scene,actor,side+"_hand"):
                issue("OUTSIDE_FRAME",path+".hand","此动作要求可见手部，但该手已明确出画。")
            target_visible = visible(target)
            if action in OBJECT_ACTIONS and (not target.startswith("object:") or target[7:] not in objects):
                issue("UNKNOWN_TARGET",path+".target","持物、操作、携带须引用已声明的 blocking 物件。")
            elif target_visible is None:
                issue("UNKNOWN_TARGET",path+".target","动作须引用同帧已声明的实体或锚点。")
            elif not target_visible:
                issue("OUTSIDE_FRAME",path+".target","此可见动作的承载物已明确出画。")
            else:
                review_binding(target,path+".target")
                if row["kind"] == "event_response" and row["event"] == event.get("id") and not linked_to_event(target):
                    issue("TARGET_REVIEW",path+".target","此物件尚未与事件线索或已声明受影响实体绑定；动机文字不能证明该物属于本事件。请补充 affected 或明确为独立任务。",
                          "warning",target=target)
        elif action == "turn_head":
            direction = row["head_direction"]
            previous = head_claims.setdefault(actor,direction)
            local = _obj(_active(fields,prefix+".gaze")).get("head_direction")
            if previous != direction or any(v is not None and v != direction for v in (gaze.get("head_direction"),local)):
                issue("HEAD_CONFLICT",path+".head_direction","事件所需头部转向与同一人物已有明确转向不同。")
            if not any(subject_part_visible(scene,actor,p) for p in ("face","left_eye","right_eye","mouth","hair")):
                issue("OUTSIDE_FRAME",path,"此反应要求可见头部，头部相关区域已出画。")
        elif action == "look":
            from .face_guards import _actor_facts
            facts = _actor_facts(fields,prefix,gaze,f"production.blocking.actors.{actor}.gaze")
            previous = gaze_claims.setdefault(actor,target)
            known = target == _CAMERA or target in _OFFSCREEN or _known_target(target,subjects,objects,bindings)
            existing = [v for _,v in _existing_gaze(fields,blocking,actor,subjects,objects)]
            existing += [r["target"] for r in layout_controls.get("gaze",[]) if r["actor"]==actor]
            existing += [r["reaction_gaze_target"] for r in controls.get("story_relations",[])
                         if r["subject"]==actor and "reaction_gaze_target" in r]
            if not known or previous != target or any(v != target for v in existing) or facts.get("closed_eyes"):
                issue("GAZE_CONFLICT",path+".target","事件反应视线与同一人物明确的注视目标不同，或引用未知目标。")
            elif not existing:
                issue("GAZE_REVIEW",path+".target","事件视线尚未与人物 gaze 的既有明确目标对应；请同步结构化视线。",
                      "warning")
            scope = row.get("gaze_scope")
            offscreen = target in _OFFSCREEN or (known and target != _CAMERA and visible(target) is False)
            explicitly_visible = (target in framing_visible
                                  or bool(_entity_anchors(target,anchors,bindings,objects)-excluded))
            if (scope == "visible" and offscreen) or (scope == "offscreen" and explicitly_visible):
                issue("GAZE_SCOPE_CONFLICT",path+".gaze_scope","视线目标的画内/画外范围与明确布局或取景互斥。")
            elif offscreen and target not in _OFFSCREEN and scope is None:
                issue("GAZE_SCOPE_REVIEW",path+".target","注视目标已明确出画；若有意注视画外实体，请声明 gaze_scope=offscreen 或画外方向。",
                      "warning")
            elif scope == "offscreen" and not offscreen and target != _CAMERA:
                issue("GAZE_SCOPE_REVIEW",path+".gaze_scope","声明画外目标，但尚无明确出画证据；请核对取景或指定画外方向。",
                      "warning")
            if not any(subject_part_visible(scene,actor,p) for p in ("left_eye","right_eye")):
                issue("OUTSIDE_FRAME",path,"此反应要求眼睛可见，但双眼已出画。")
        elif action == "express":
            state = row["mouth"]
            previous = mouth_claims.setdefault(actor,[])
            states = [gaze.get("mouth"), _obj(_active(fields,prefix+".expression")).get("mouth"),
                      _obj(_active(fields,prefix+".smile")).get("mouth"),
                      _obj(_active(fields,prefix+".mouth_expression")).get("state")]
            from .face_guards import _actor_facts
            facts = _actor_facts(fields,prefix,gaze,f"production.blocking.actors.{actor}.gaze")
            if (any(_shape_conflict(state,v) for v in [*previous,*states] if isinstance(v,str))
                    or state in {"closed","pressed"} and (facts.get("visible_teeth") or facts.get("typed_parted_lips"))
                    or state == "parted" and facts.get("closed_lips")):
                issue("MOUTH_CONFLICT",path+".mouth","反应嘴唇张合与同一人物已有明确状态互斥。")
            previous.append(state)
            if not subject_part_visible(scene,actor,"mouth"):
                issue("OUTSIDE_FRAME",path,"此神情反应要求嘴部可见，但嘴部已出画。")
    # An existing explicit action stage is equally valid evidence of a task;
    # credit its declared object/part/destination, never the free-text name.
    for _, stage, actor, _ in _stage_claims(scene):
        for contact in contact_hand_targets(_obj(actors.get(actor))).values():
            if any(_same_target(contact, target, objects, detached) for key in ("target","destination","part")
                   if isinstance(target := stage.get(key),str)):
                covered.setdefault(actor,set()).add(contact)
    return issues, covered


def independent_prop_targets(targets, objects, detached):
    """Parts of one held object are not automatically unrelated props."""
    def owner(target):
        seen = set()
        while target.startswith("object:") and target not in seen and target not in detached:
            seen.add(target)
            parent = _obj(objects.get(target[7:])).get("part_of")
            if not isinstance(parent,str):
                break
            target = parent
        return target
    return {owner(target) for target in targets}


def format_causal_actions(controls, anchor_labels, object_labels, entity_labels=None):
    """Translate typed owners to visible action prose, not internal graph IDs."""
    from .global_layout_controls import _CAMERA

    def label(target):
        if target.startswith("anchor:"):
            return anchor_labels.get(target[7:], "已声明线索")
        if target.startswith("object:"):
            return object_labels.get(target[7:], (entity_labels or {}).get(target, "已声明物件"))
        if target.startswith("subject:"):
            return "人物 "+target[8:]
        if target == _CAMERA:
            return "镜头"
        return {"offscreen:left":"画外左侧","offscreen:right":"画外右侧",
                "offscreen:up":"画外上方","offscreen:down":"画外下方"}.get(target,
                label(target.removeprefix("reflection:"))+"的倒影" if target.startswith("reflection:") else "已声明目标")
    rendered = []
    event = controls.get("event_beat",{})
    if "cue" in event:
        rendered.append("事件可见线索："+label(event["cue"]) +
                        ("；受影响对象："+"、".join(label(ref) for ref in event["affected"]) if event.get("affected") else ""))
    for row in controls.get("causal_actions",[]):
        action = row["action"]
        prefix = (f"人物 {row['subject']} 的事件反应（动因：{row['motivation']}）："
                  if row["kind"] == "event_response" else
                  f"人物 {row['subject']} 的独立任务（目的：{row['motivation']}）：")
        if action == "shield_free_hand":
            phrase = f"空着的{HANDS[row['hand']]}手遮挡{label(row['target'])}"
        elif action in HAND_ACTIONS:
            phrase = f"{HANDS[row['hand']]}手{ACTIONS[action]}{label(row['target'])}"
        elif action == "turn_head":
            phrase = "头转向"+HEAD_DIRECTIONS[row["head_direction"]]
        elif action == "look":
            phrase = "视线落向"+("画外的" if row.get("gaze_scope") == "offscreen" and not row["target"].startswith("offscreen:") else "")+label(row["target"])
        else:
            phrase = MOUTHS[row["mouth"]]
        rendered.append(prefix+phrase)
    return rendered
