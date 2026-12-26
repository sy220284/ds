"""Validate opt-in authored portrait blocking, not anatomy or generated pixels."""

from __future__ import annotations

import re
from typing import Any

from .action_stages import actor_stage_text, validate_action_stages
from .body_contacts import validate_contacts, describe_contacts, contact_hand_targets
from .relations import gaze_target_key
from .onboarding import blocking_hint

__all__ = ["validate_blocking", "describe_blocking", "describe_shared_holds"]

_BASE = "production.blocking"
_ID = r"[a-z0-9][a-z0-9_-]{0,47}"
_ATTRS = "appearance|hair|clothing|pose|action|expression|mouth_expression|gaze|interaction"
_ACTOR_PATH = re.compile(rf"subjects\.({_ID})\.(?:{_ATTRS})")
_ALIAS_PATH = re.compile(rf"character\.(?:{_ATTRS})")
_OBJECT_ID = re.compile(_ID)
_ACTIVE = ("specified", "inherited", "variable")
_PHASES = {
    "rest":"保持静止姿态","prepare":"动作即将开始","reach":"肢体正朝目标伸出",
    "contact":"刚接触到目标","hold":"动作停在持稳的阶段","transfer":"动作停在交接中",
    "release":"动作停在松开的瞬间","step":"动作停在迈步途中","airborne":"身体处于离地腾空瞬间",
    "land":"动作停在着地瞬间","recover":"动作进入回收阶段",
}
_DIRECTIONS = {
    "forward":"正前方","left":"左","right":"右","up":"上","down":"下",
    "up_left":"左上","up_right":"右上","down_left":"左下","down_right":"右下",
}
_LIDS = {"open":"睁开","half_open":"半开","closed":"闭合","blinking":"停在眨动瞬间"}
_MOUTH = {"closed":"闭合","parted":"微张","open":"张开","smile":"呈笑弧","pressed":"轻抿"}
_WEIGHTS = {"left":"左侧承重","right":"右侧承重","both":"两侧共同承重"}
_HANDS = {"left":"左","right":"右"}
_GAZE_KEYS = {"target","head_direction","eye_direction","lids","mouth"}
_ACTOR_KEYS = {"phase","airborne","support","hands","gaze","action_stage","contacts"}
_OFFSCREEN = {"offscreen:left":"画外左侧","offscreen:right":"画外右侧",
              "offscreen:up":"画外上方","offscreen:down":"画外下方"}
_CAMERA = "camera:lens"


def _issue(code: str, path: str, message: str) -> dict[str,str]:
    if (code in {"BLOCKING_INVALID_POLICY", "BLOCKING_INVALID_OBJECTS", "BLOCKING_INVALID_OBJECT",
                "BLOCKING_INVALID_ACTORS", "BLOCKING_INVALID_ACTOR",
                "BLOCKING_INVALID_SUPPORT", "BLOCKING_INVALID_WEIGHT", "BLOCKING_NOT_SUPPORT"}
            or (code in {"BLOCKING_UNKNOWN_KEY", "BLOCKING_INVALID_TARGET", "BLOCKING_UNKNOWN_TARGET"}
                and (".support" in path or ".objects" in path))):
        message += " " + blocking_hint()
    return {"severity":"error","code":code,"path":path,"message":message}


def _policy(scene: Any) -> tuple[bool, Any]:
    if not isinstance(scene,dict) or not isinstance(scene.get("production"),dict):
        return False,None
    production = scene["production"]
    return "blocking" in production, production.get("blocking")


def _objects_and_subjects(scene: dict) -> tuple[dict,set[str]]:
    fields = scene.get("fields")
    if not isinstance(fields,dict):
        return {},set()
    subjects = set()
    for path in fields:
        if not isinstance(path,str):
            continue
        if match := _ACTOR_PATH.fullmatch(path):
            subjects.add(match[1])
        elif _ALIAS_PATH.fullmatch(path):
            subjects.add("main")
    return fields, subjects


def _text(value: Any, *, limit: int) -> bool:
    if not isinstance(value,str) or not value.strip() or len(value) > limit:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _slug(value: Any) -> bool:
    return isinstance(value,str) and bool(_OBJECT_ID.fullmatch(value))


def _extra(item: dict, allowed: set[str], base: str, issues: list) -> None:
    for key in sorted(item.keys() - allowed,key=repr):
        issues.append(_issue("BLOCKING_UNKNOWN_KEY",f"{base}.{key}","此动作关系属性未定义。"))


def _is_choice(value: Any, options: dict) -> bool:
    return isinstance(value,str) and value in options


def _reference(value: Any, role: str, path: str, actor: str, objects: dict, subjects: set,
               issues: list) -> str | None:
    if not isinstance(value,str):
        issues.append(_issue("BLOCKING_INVALID_TARGET",path,"使用带前缀的主体或物件 ID。"))
        return None
    if role == "gaze" and (value == _CAMERA or value in _OFFSCREEN):
        return value
    kind, marker, identity = value.partition(":")
    if marker != ":" or kind not in {"object","subject"} or not _slug(identity):
        issues.append(_issue("BLOCKING_INVALID_TARGET",path,"引用须为 object:<id> 或 subject:<id>；视线还可指向镜头或画外。"))
        return None
    if (kind == "object" and identity not in objects) or (kind == "subject" and identity not in subjects):
        issues.append(_issue("BLOCKING_UNKNOWN_TARGET",path,"动作目标没有在场景中明确声明。"))
        return None
    if role == "support":
        if kind == "object" and objects[identity]["kind"] != "support":
            issues.append(_issue("BLOCKING_NOT_SUPPORT",path,"承重物件须明确声明为 support。"))
            return None
        if kind == "subject" and identity == actor:
            issues.append(_issue("BLOCKING_SELF_SUPPORT",path,"不能把该主体本身作为外部支撑。"))
            return None
    return value


def _active(entry: Any) -> Any:
    if isinstance(entry,dict) and entry.get("status") in _ACTIVE:
        return entry.get("value")
    return None


def _existing_targets(fields: dict, actor: str) -> list[str]:
    explicit = []
    paths = [f"subjects.{actor}.gaze"]
    if actor == "main":
        paths.append("character.gaze")
    for path in paths:
        item = _active(fields.get(path))
        if isinstance(item,dict) and isinstance(item.get("target"),str):
            explicit.append(item["target"])
        elif item == _CAMERA:
            explicit.append(item)
    interaction = _active(fields.get("interaction"))
    if isinstance(interaction,dict) and isinstance(interaction.get("gaze_targets"),dict):
        target = interaction["gaze_targets"].get(actor)
        if isinstance(target,str):
            explicit.append(target)
    return explicit


def _canonical_existing_target(value: str, objects: dict, subjects: set) -> str | None:
    shaped = gaze_target_key(value,subjects)
    if shaped is None:
        return None  # Existing invalid references belong to the base compiler.
    kind,key = shaped
    if kind == "subject":
        return f"subject:{key}"
    if kind == "camera":
        return _CAMERA
    if key in _OFFSCREEN or key.startswith("object:"):
        return key
    matches = [identity for identity,item in objects.items() if item["label"] == key]
    # Only an exact, unique authored object label can join the two namespaces.
    return f"object:{matches[0]}" if len(matches) == 1 else key


def _validate_support(support: Any, path: str, actor: str, objects: dict, subjects: set, issues: list) -> None:
    if not isinstance(support,dict):
        issues.append(_issue("BLOCKING_INVALID_SUPPORT",path,"承重须填写支撑目标与左侧、右侧或双侧。"))
        return
    _extra(support,{"target","weight"},path,issues)
    _reference(support.get("target"),"support",f"{path}.target",actor,objects,subjects,issues)
    if not _is_choice(support.get("weight"),_WEIGHTS):
        issues.append(_issue("BLOCKING_INVALID_WEIGHT",f"{path}.weight","承重侧只支持 left、right 或 both。"))


def _validate_hands(hands: Any, path: str, actor: str, objects: dict, subjects: set, issues: list) -> None:
    if not isinstance(hands,dict):
        issues.append(_issue("BLOCKING_INVALID_HANDS",path,"分别声明 left 或 right 的一个接触目标。"))
        return
    _extra(hands,set(_HANDS),path,issues)
    for side in _HANDS:
        if side not in hands:
            continue
        loc = f"{path}.{side}"
        target = hands[side]
        if isinstance(target,list):
            issues.append(_issue("BLOCKING_MULTIPLE_CONTACTS",loc,"同一只手只能声明一个主要接触目标。"))
        else:
            _reference(target,"hand",loc,actor,objects,subjects,issues)


def _validate_gaze(gaze: Any, path: str, actor: str, objects: dict, subjects: set, fields: dict,
                   issues: list) -> None:
    if not isinstance(gaze,dict) or not gaze:
        issues.append(_issue("BLOCKING_INVALID_GAZE",path,"视线声明须包含目标或可见的头眼面部状态。"))
        return
    _extra(gaze,_GAZE_KEYS,path,issues)
    if "target" in gaze:
        loc = f"{path}.target"
        target = _reference(gaze["target"],"gaze",loc,actor,objects,subjects,issues)
        if target is not None and any(
            existing is not None and existing != target
            for raw in _existing_targets(fields,actor)
            if (existing := _canonical_existing_target(raw,objects,subjects)) is not None
        ):
            issues.append(_issue("BLOCKING_GAZE_CONFLICT",loc,"此目标与主体或全局已明确登记的视线目标不同，请统一。"))
    for name, values in (("head_direction",_DIRECTIONS),("eye_direction",_DIRECTIONS),
                         ("lids",_LIDS),("mouth",_MOUTH)):
        if name in gaze and not _is_choice(gaze[name],values):
            issues.append(_issue("BLOCKING_INVALID_GAZE",f"{path}.{name}","使用此项目可选的方向或可见状态。"))


def _validate_object_parts(objects: dict, issues: list) -> None:
    """Validate only authored membership; labels do not establish ownership."""
    parents = {}
    for identity, item in objects.items():
        if 'part_of' not in item:
            continue
        target = item['part_of']
        path = f'{_BASE}.objects.{identity}.part_of'
        if not isinstance(target, str) or not target.startswith('object:') or not _slug(target[7:]):
            issues.append(_issue('BLOCKING_PART_INVALID_PARENT', path, '部件归属须为 object:<已声明对象ID>。'))
            continue
        parent = target[7:]
        if parent not in objects or parent == identity:
            issues.append(_issue('BLOCKING_PART_INVALID_PARENT', path, '部件须归属于另一个已声明对象。'))
            continue
        parents[identity] = parent
    reported = set()
    for identity in parents:
        trail = []
        node = identity
        while node in parents:
            if node in trail:
                cycle = frozenset(trail[trail.index(node):])
                if cycle not in reported:
                    issues.append(_issue('BLOCKING_PART_CYCLE', f'{_BASE}.objects.{node}.part_of',
                                         '部件归属形成循环；请指向真实的上级对象。'))
                    reported.add(cycle)
                break
            trail.append(node)
            node = parents[node]


def _validate_shared_holds(value: Any, objects: dict, subjects: set, actors: dict, issues: list) -> None:
    """Validate opt-in two-owner contact bookkeeping, not force or balance."""
    base = f'{_BASE}.shared_holds'
    if not isinstance(value, list) or len(value) > 16:
        issues.append(_issue('BLOCKING_SHARED_INVALID', base, '共同持物须为最多16项的数组。'))
        return
    seen_objects, seen_hands = set(), set()
    for index, hold in enumerate(value):
        path = f'{base}.{index}'
        if not isinstance(hold, dict) or set(hold) != {'object', 'grips'}:
            issues.append(_issue('BLOCKING_SHARED_INVALID', path, '共同持物项仅包含 object 与 grips。'))
            continue
        target = hold['object']
        if not isinstance(target, str) or not target.startswith('object:') or target[7:] not in objects:
            issues.append(_issue('BLOCKING_SHARED_OBJECT', path+'.object', '共同道具须为已声明的 object:<id>。'))
            continue
        if objects[target[7:]]['kind'] != 'prop' or target in seen_objects:
            issues.append(_issue('BLOCKING_SHARED_OBJECT', path+'.object', '共同道具须为 prop，且每个道具仅声明一次。'))
        seen_objects.add(target)
        grips = hold['grips']
        if not isinstance(grips, list) or len(grips) != 2:
            issues.append(_issue('BLOCKING_SHARED_GRIPS', path+'.grips', '为恰好两个人分别填写一只手和一个握位。'))
            continue
        owners, parts = set(), set()
        for j, grip in enumerate(grips):
            loc = f'{path}.grips.{j}'
            if not isinstance(grip, dict) or set(grip) != {'actor', 'hand', 'part'}:
                issues.append(_issue('BLOCKING_SHARED_GRIP', loc, '握位仅包含 actor、hand 与 part。'))
                continue
            who, hand, part = grip['actor'], grip['hand'], grip['part']
            if not isinstance(who, str) or who not in subjects or who in owners:
                issues.append(_issue('BLOCKING_SHARED_ACTOR', loc+'.actor', '参与者须为两个不同且已声明的人物。'))
                continue
            owners.add(who)
            if not isinstance(hand, str) or hand not in _HANDS or (who, hand) in seen_hands:
                issues.append(_issue('BLOCKING_SHARED_HAND', loc+'.hand', '每位人物使用明确的 left 或 right 手，不能重复分配。'))
                continue
            seen_hands.add((who, hand))
            if not isinstance(part, str) or not part.startswith('object:') or part[7:] not in objects:
                issues.append(_issue('BLOCKING_SHARED_PART', loc+'.part', '握位须为已声明的 object:<部位ID>。'))
                continue
            if part in parts or objects[part[7:]].get('part_of') != target:
                issues.append(_issue('BLOCKING_SHARED_PART', loc+'.part', '两个握位须不同，且 part_of 均明确指向共同道具。'))
            parts.add(part)
            actor = actors.get(who, {})
            hands = contact_hand_targets(actor) if isinstance(actor, dict) else {}
            if not isinstance(hands, dict) or hands.get(hand) != part:
                issues.append(_issue('BLOCKING_SHARED_CONTACT', loc, '该人物的 hands 或 contacts 接触须精确指向对应握位。'))


def validate_blocking(scene: Any) -> list[dict[str,str]]:
    """Check only explicitly authored targets, phases, and support consistency."""
    present, policy = _policy(scene)
    if not present:
        return validate_action_stages(scene) if isinstance(scene, dict) else []
    if not isinstance(policy,dict):
        return [_issue("BLOCKING_INVALID_POLICY",_BASE,"动作关系须为包含 actors 和可选 objects 的对象。")]
    issues: list[dict[str,str]] = []
    _extra(policy,{"objects","actors","frame_action","shared_holds"},_BASE,issues)
    raw_objects = policy.get("objects",{})
    actors = policy.get("actors")
    if not isinstance(raw_objects,dict) or len(raw_objects) > 64:
        issues.append(_issue("BLOCKING_INVALID_OBJECTS",f"{_BASE}.objects","动作物件须为不超过 64 个 ID 的对象。"))
        raw_objects = {}
    if not isinstance(actors,dict) or len(actors) > 32:
        issues.append(_issue("BLOCKING_INVALID_ACTORS",f"{_BASE}.actors","动作主体须为不超过 32 个 ID 的对象。"))
        actors = {}
    fields, subjects = _objects_and_subjects(scene)
    objects = {}
    for identity,item in raw_objects.items():
        path = f"{_BASE}.objects.{identity}"
        if not _slug(identity) or not isinstance(item,dict):
            issues.append(_issue("BLOCKING_INVALID_OBJECT",path,"物件须使用稳定 ID 和对象信息。"))
            continue
        _extra(item,{"kind","label","part_of"},path,issues)
        kind = item.get("kind")
        if kind not in ("prop","support") or not _text(item.get("label"),limit=160):
            issues.append(_issue("BLOCKING_INVALID_OBJECT",path,"物件需写可见称呼，kind 为 prop 或 support。"))
            continue
        objects[identity] = item
    _validate_object_parts(objects, issues)
    for identity,actor in actors.items():
        path = f"{_BASE}.actors.{identity}"
        if not _slug(identity) or identity not in subjects:
            issues.append(_issue("BLOCKING_UNKNOWN_ACTOR",path,"动作主体须对应场景中已声明的人物 ID。"))
            continue
        if not isinstance(actor,dict) or not actor:
            issues.append(_issue("BLOCKING_INVALID_ACTOR",path,"填写这一人物的至少一项动作或视线声明。"))
            continue
        _extra(actor,_ACTOR_KEYS,path,issues)
        phase = actor.get("phase")
        if "phase" in actor and not _is_choice(phase,_PHASES):
            issues.append(_issue("BLOCKING_INVALID_PHASE",f"{path}.phase","请选择已定义的可见动作阶段。"))
        airborne = actor.get("airborne")
        if "airborne" in actor and type(airborne) is not bool:
            issues.append(_issue("BLOCKING_INVALID_AIRBORNE",f"{path}.airborne","腾空声明须为 true 或 false。"))
        if phase == "airborne" and airborne is False:
            issues.append(_issue("BLOCKING_PHASE_AIRBORNE_CONFLICT",f"{path}.airborne","动作阶段已声明腾空，airborne 不能为 false。"))
        if phase == "land" and airborne is True:
            issues.append(_issue("BLOCKING_PHASE_AIRBORNE_CONFLICT",f"{path}.airborne","已经着地的瞬间不能同时声明身体腾空。"))
        if "support" in actor:
            if airborne is True or phase == "airborne":
                issues.append(_issue("BLOCKING_AIRBORNE_SUPPORT",f"{path}.support","腾空瞬间不能同时声明受外物或他人承托重量。"))
            _validate_support(actor["support"],f"{path}.support",identity,objects,subjects,issues)
        if "hands" in actor:
            _validate_hands(actor["hands"],f"{path}.hands",identity,objects,subjects,issues)
        if "contacts" in actor:
            issues.extend(validate_contacts(actor, identity, objects, subjects, f"{path}.contacts"))
        if "gaze" in actor:
            _validate_gaze(actor["gaze"],f"{path}.gaze",identity,objects,subjects,fields,issues)
    if "shared_holds" in policy:
        _validate_shared_holds(policy["shared_holds"], objects, subjects, actors, issues)
    issues.extend(validate_action_stages(scene))
    return issues


def _label(token: str, objects: dict, names: dict | None = None) -> str:
    if token == _CAMERA:
        return "镜头"
    if token in _OFFSCREEN:
        return _OFFSCREEN[token]
    kind, identity = token.split(":",1)
    if kind == "subject":
        return (names or {}).get(identity, f"主体 {identity}")
    return " ".join(objects[identity]["label"].split())


def describe_blocking(scene: Any, *, names: dict[str, str] | None = None) -> list[str]:
    """Project only valid, visible statements; never infer force or render geometry."""
    present, policy = _policy(scene)
    if not present or validate_blocking(scene):
        return []
    objects = policy.get("objects",{})
    descriptions = []
    from .person_labels import actor_display_names

    passed_names = names
    names = actor_display_names(scene) if names is None else names
    for identity,actor in sorted(policy["actors"].items()):
        clauses = []
        phase = actor.get("phase")
        if phase:
            clauses.append(_PHASES[phase])
        if text := actor_stage_text(scene, identity, actor.get("action_stage")):
            clauses.append(text)
        if actor.get("airborne") is True and phase != "airborne":
            clauses.append("身体腾空")
        if "support" in actor:
            support = actor["support"]
            clauses.append(f'{_WEIGHTS[support["weight"]]}，支撑来自{_label(support["target"],objects,names)}')
        hands = actor.get("hands",{})
        detailed_parts = {row["part"] for row in actor.get("contacts", [])}
        for side,label in _HANDS.items():
            if side in hands and side + "_hand" not in detailed_parts:
                clauses.append(f"{label}手接触{_label(hands[side],objects,names)}")
        clauses.extend(describe_contacts(actor, objects, names))
        gaze = actor.get("gaze",{})
        if "target" in gaze:
            clauses.append(f'视线落在{_label(gaze["target"],objects,names)}')
        for key, prefix, mapping in (("head_direction","头部转向",_DIRECTIONS),("eye_direction","眼睛朝",_DIRECTIONS),
                                     ("lids","眼睑",_LIDS),("mouth","嘴唇",_MOUTH)):
            if key in gaze:
                clauses.append(prefix+mapping[gaze[key]])
        if clauses:
            descriptions.append(f"{names.get(identity, '主体 '+identity)}："+"；".join(clauses)+"。")
    descriptions.extend(describe_shared_holds(scene, names=passed_names))
    return descriptions


def describe_shared_holds(scene: Any, *, names: dict[str, str] | None = None) -> list[str]:
    """Describe only an explicit, valid shared contract once per full scene."""
    present, policy = _policy(scene)
    if not present or not isinstance(policy, dict) or not policy.get('shared_holds') or validate_blocking(scene):
        return []
    objects = policy.get('objects', {})
    from .person_labels import actor_display_names

    names = actor_display_names(scene, fallback="人物") if names is None else names

    def person(identity):
        return names.get(identity, "人物 " + identity)

    lines = []
    for hold in policy['shared_holds']:
        links = [f"{person(g['actor'])}的{_HANDS[g['hand']]}手握住{_label(g['part'], objects)}" for g in hold['grips']]
        lines.append('两位人物共同持稳'+_label(hold['object'], objects)+'；'+'；'.join(links)+'。')
    return lines
