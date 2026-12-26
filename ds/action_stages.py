"""Authored instantaneous action/prop phases, not a prose interpreter."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
import re
from typing import Any

from .body_contacts import (contact_hand_targets, explicit_empty_hand_path,
                            hand_contact_path, object_contact_matches, PARTS)
from .everyday_action_stages import EVERYDAY_PHASES

_BASE = 'production.blocking'
_ID = r'[a-z0-9][a-z0-9_-]{0,47}'
_SUBJECT = re.compile(rf'(?:subjects\.({_ID})|character)\.[a-z_]+')
_ACTION_FIELD = re.compile(rf'(?:subjects\.({_ID})|character)\.(?:action|pose)')
_TARGET = re.compile(rf'object:({_ID})')
_HAND_TARGET = re.compile(rf'(object|subject):({_ID})')
_HANDS_REQUIRED = {'jar_open': 2, 'prop_lift': 2, 'luggage_lift': 1}
_PHASE_HANDS_REQUIRED = {('hand_transfer', 'shared'): 2,
                         ('hand_transfer', 'offering'): 1, ('hand_transfer', 'received'): 1,
                         ('button_knob', 'pressing'): 1, ('button_knob', 'turning'): 1,
                         ('insert_remove', 'aligning'): 1, ('insert_remove', 'inserting'): 1,
                         ('insert_remove', 'removing'): 1,
                         ('tool_action', 'approach'): 1, ('tool_action', 'working'): 1,
                         ('tool_action', 'withdraw'): 1}
_ACTIVE = ('specified', 'inherited', 'variable')
_STAGE_KEYS = {'action', 'phase', 'target'}
_DESTINATION_ACTIONS = {'insert_remove', 'tool_action', 'small_addition'}
# Only a closed vs explicitly not-closed opening is proven incompatible.
# Different generic partially/open phases may have compatible silhouettes;
# do not infer their exact angle or mechanics. These facts are about the
# same target, never the target's parent or another separately bound part.
_OPENING_STATES = {
    'umbrella_close': {'collapse':'not_closed','fasten_strap':'closed','secured':'closed'},
    'open_close': {'opening':'not_closed','open':'not_closed','closing':'not_closed','closed':'closed'},
}

# Each family below models exclusive physical states of the same prop. Never
# infer these from the goal, an asset's display name, or arbitrary description.
_PHASE_TEXT = {
    'jar_open': {
        'grip': '罐盖仍完整旋合，一只手稳住罐身，另一只手包住盖缘，尚未开始转动',
        'twist': '罐身由一只手反向稳住，另一只手旋动盖缘，盖仍与螺纹接合，没有同时拿离',
        'separated': '盖已经离开罐口，罐口与盖之间存在可见间隙，一手持盖、另一手稳住罐身',
    },
    'prop_lift': {
        'supported': '物件底部仍接触原支撑面，双手托住两侧受力点，还没有离面',
        'clearance': '物件刚离开原支撑面，底缘留出窄小间隙，双手继续托住且前臂承担重量',
        'held': '物件完全离开原支撑面并被双手持稳，手指贴合受力边缘，肘部靠近身体',
    },
    'luggage_lift': {
        'grounded': '行李底部仍落地，手指已环住提柄，提柄尚未拉紧',
        'tension': '行李底部仍接触地面，提柄已经拉紧，手腕与提柄受力方向连成一线',
        'clearance': '行李底部刚离地，手臂沿提柄承受向下的重量，身体向另一侧作小幅配重',
    },
    'umbrella_close': {
        'collapse': '伞面仍部分张开，伞骨正在向中杆收拢，尚未开始绕束带',
        'fasten_strap': '伞面已合拢，手正把束带绕向伞布，束带尚未扣好',
        'secured': '伞面已合拢，束带已扣好，手不再绕束带',
    },
}


_PHASE_TEXT.update(EVERYDAY_PHASES)

def action_stage_schema() -> dict:
    return {
        'field_action_stage': 'subjects.<id>.action/pose 的 value.action_stage；单主体 character 别名也可用。',
        'actor_action_stage': f'{_BASE}.actors.<id>.action_stage；原 phase 继续独立描述接触或身体阶段。',
        'frame_action': f'{_BASE}.frame_action；需额外填写 subject。明确这一镜的即时动作，不解析 goal 文本。',
        'required': ['action', 'phase', 'target'],
        'destination': {'required_for': sorted(_DESTINATION_ACTIONS), 'reference':'object:<id>，与 target 不同的已声明目标物或支撑面。'},
        'target': 'object:<id>，已声明的 blocking 道具或 timeline 道具。',
        'actions': {key: dict(phases) for key, phases in _PHASE_TEXT.items()},
        'scope': '同一镜、同一道具的明确物理状态；同一动作内阶段互斥，收伞与通用开闭共享闭合轴。不同道具、独立绑定部件或不同镜头分别检查。',
        'hand_contacts': {'minimum': dict(_HANDS_REQUIRED),
                          'phase_minimum': {family: {phase: n for (a, phase), n in _PHASE_HANDS_REQUIRED.items() if a == family}
                                            for family in sorted({a for a, _ in _PHASE_HANDS_REQUIRED})},
                          'scope': '只按已声明的接触判冲突；未填的一侧保持未知；明确空手不能承担持物动作，不自动添手。'},
        'optional_part': '仅 jar_open/separated 可写 part: object:<盖ID>，目标必须为不同且已声明的道具；若 part_of 已声明，须属于罐身；由同一静帧的声明共享，分离部件不再计入原物持握。',
    }


def _mapping(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _issue(code: str, path: str, message: str, **details: Any) -> dict:
    return {'severity': 'error', 'code': code, 'path': path, 'message': message, **details}


def _blocking(scene: dict) -> dict:
    return _mapping(_mapping(scene.get('production')).get('blocking'))


def _props(scene: dict) -> dict[str, str]:
    production = _mapping(scene.get('production'))
    props = {key: '' for key in _mapping(_mapping(production.get('timeline')).get('props'))}
    for identity, record in _mapping(_blocking(scene).get('objects')).items():
        item = _mapping(record)
        if item.get('kind') == 'prop':
            label = item.get('label')
            props[identity] = ' '.join(label.split()) if isinstance(label, str) else ''
        elif item.get('kind') == 'support':
            props.pop(identity, None)
    return props


def has_field_stage(path: str, value: Any) -> bool:
    return bool(_ACTION_FIELD.fullmatch(path) and isinstance(value, dict) and 'action_stage' in value)


def _stage_claims(scene: dict) -> list:
    """Collect explicitly authored active claims across the three entry points."""
    fields = _mapping(scene.get('fields'))
    layers = _blocking(scene)
    claims = []
    if 'frame_action' in layers:
        value = layers['frame_action']
        claims.append((f'{_BASE}.frame_action', value, _mapping(value).get('subject'), True))
    for path, record in fields.items():
        if not isinstance(path, str):
            continue
        entry = _mapping(record)
        if entry.get('status') not in _ACTIVE:
            continue
        value = entry.get('value')
        if has_field_stage(path, value):
            identity = _ACTION_FIELD.fullmatch(path)[1] or 'main'
            claims.append((f'fields.{path}.value.action_stage', value['action_stage'], identity, False))
    for identity, record in _mapping(layers.get('actors')).items():
        if isinstance(record, dict) and 'action_stage' in record:
            claims.append((f'{_BASE}.actors.{identity}.action_stage', record['action_stage'], identity, False))
    return claims


def detached_stage_parts(scene: dict) -> set[str]:
    """Known detached parts are not current contacts on their former parent.

    Call after stage validation; this does not infer any part from prose.
    """
    return {raw['part'] for _, raw, _, _ in _stage_claims(scene)
            if isinstance(raw, dict) and raw.get('action') == 'jar_open'
            and raw.get('phase') == 'separated' and isinstance(raw.get('part'), str)}


def validate_action_stages(scene: dict) -> list[dict]:
    """Join only explicit claims; different frames are never compared here."""
    claims = _stage_claims(scene)
    if not claims:
        return []
    fields = _mapping(scene.get('fields'))
    layers = _blocking(scene)
    subjects = {match[1] or 'main' for path in fields if isinstance(path, str)
                and (match := _SUBJECT.fullmatch(path))}
    props = _props(scene)
    issues: list[dict] = []
    joined = defaultdict(list)
    valid_claims = []
    parts = defaultdict(list)
    destinations = defaultdict(list)
    actors = _mapping(layers.get('actors'))
    objects = _mapping(layers.get('objects'))
    for path, raw, subject, frame in claims:
        required = _STAGE_KEYS | ({'subject'} if frame else set())
        if not isinstance(raw, dict) or not required <= raw.keys() or raw.keys() - required - {'part', 'destination'}:
            issues.append(_issue('ACTION_STAGE_INVALID_DECLARATION', path,
                                 '动作阶段需 action、phase、target；整镜焦点还需 subject。'))
            continue
        if not isinstance(subject, str) or subject not in subjects:
            issues.append(_issue('ACTION_STAGE_UNKNOWN_SUBJECT', f'{path}.subject', '动作主体须对应已声明人物。'))
            continue
        action, phase, target = (raw[key] for key in ('action', 'phase', 'target'))
        if not isinstance(action, str) or action not in _PHASE_TEXT:
            issues.append(_issue('ACTION_STAGE_UNKNOWN_ACTION', f'{path}.action', '选择已定义的动作阶段族。'))
            continue
        if not isinstance(phase, str) or phase not in _PHASE_TEXT[action]:
            issues.append(_issue('ACTION_STAGE_UNKNOWN_PHASE', f'{path}.phase', '选择此动作族定义的阶段。'))
            continue
        match = _TARGET.fullmatch(target) if isinstance(target, str) else None
        if not match:
            issues.append(_issue('ACTION_STAGE_INVALID_TARGET', f'{path}.target', '目标须使用 object:<id>。'))
            continue
        if match[1] not in props:
            issues.append(_issue('ACTION_STAGE_UNKNOWN_TARGET', f'{path}.target', '先声明该动作对应的道具。'))
            continue
        destination = raw.get('destination')
        if action in _DESTINATION_ACTIONS or 'destination' in raw:
            dest = _TARGET.fullmatch(destination) if isinstance(destination,str) else None
            if action not in _DESTINATION_ACTIONS or not dest or destination == target or dest[1] not in objects:
                issues.append(_issue('ACTION_STAGE_CONTEXT_REQUIRED', f'{path}.destination',
                                     '插取、工具操作、小量添加需另一个已声明的 destination: object:<id>；其他动作不使用 destination。'))
                continue
        if 'part' in raw:
            part = raw['part']
            part_id = _TARGET.fullmatch(part) if isinstance(part, str) else None
            if action != 'jar_open' or phase != 'separated' or not part_id or part == target or part_id[1] not in props:
                issues.append(_issue('ACTION_STAGE_INVALID_PART', f'{path}.part',
                                     '独立的盖只在盖已分离时声明，并且必须是与罐身不同的已登记道具。'))
                continue
            # A free-standing lid ID is allowed. If its original membership
            # is authored, however, it must lead to the jar in this claim.
            if 'part_of' in _mapping(objects.get(part_id[1])) and not object_contact_matches(part, target, objects):
                issues.append(_issue('ACTION_STAGE_PART_OWNER_CONFLICT', f'{path}.part',
                                     '已登记的盖归属于其他物件，不能作为本罐已分离的盖。',
                                     related_paths=[f'{_BASE}.objects.{part_id[1]}.part_of']))
                continue
            parts[(target, action, phase)].append((path, part))
        if destination is not None:destinations[(target, action)].append((path,destination))
        joined[(target, action)].append((path, phase))
        valid_claims.append((path, subject, target, action, phase))
    for scope, rows in destinations.items():
        if len({v for _,v in rows}) > 1:
            issues.append(_issue('ACTION_STAGE_DESTINATION_CONFLICT',rows[0][0]+'.destination','同一动作的目的地声明不一致。',related_paths=[p+'.destination' for p,_ in rows[1:]]))
    chosen_parts = {}
    part_conflicts = set()
    for scope, rows in parts.items():
        values = {part for _, part in rows}
        if len(values) == 1:
            chosen_parts[scope] = next(iter(values))
        else:
            part_conflicts.add(scope)
            first, *other = sorted(f'{path}.part' for path, _ in rows)
            issues.append(_issue('ACTION_STAGE_PART_CONFLICT', first,
                                 '同一静帧的同一罐身不能声明两个不同的盖。', related_paths=other))
    # A valid separation is a shared fact of the current frame, across
    # subjects and action families, not just the jar_open claim itself.
    detached = set(chosen_parts.values())
    checked = set()
    for path, subject, target, action, phase in valid_claims:
        key = (subject, target, action, phase)
        scope = (target, action, phase)
        needed = _PHASE_HANDS_REQUIRED.get((action, phase), _HANDS_REQUIRED.get(action))
        if needed is None or key in checked or scope in part_conflicts:
            continue
        checked.add(key)
        actor = _mapping(actors.get(subject))
        actor_path = f'{_BASE}.actors.{subject}'
        empty = explicit_empty_hand_path(actor, actor_path)
        hands = contact_hand_targets(actor)
        contacts = {}
        for side in ('left', 'right'):
            contact = hands.get(side)
            explicit = _HAND_TARGET.fullmatch(contact) if isinstance(contact, str) else None
            if isinstance(contact,str) and contact.startswith('body:'):
                pieces = contact.split(':')
                if len(pieces)==3 and pieces[1] in subjects and pieces[2] in PARTS:
                    contacts[side] = contact
            if explicit:
                kind, identity = explicit.groups()
                if (kind == 'subject' and identity in subjects) or (
                    kind == 'object' and _mapping(objects.get(identity)).get('kind') in ('prop', 'support')
                ):
                    contacts[side] = contact
        part = chosen_parts.get(scope)
        if part:
            # Two distinct roles; an unspecified side may fill either without
            # adding its contact to the specification or to the blocking prose.
            def matches(contact, ref):
                return object_contact_matches(contact, ref, objects, detached=detached)
            fits = any(all(side not in contacts or matches(contacts[side], ref)
                           for side, ref in zip(('left', 'right'), pair))
                       for pair in ((target, part), (part, target)))
            conflicting = [side for side, ref in contacts.items()
                           if not any(matches(ref, expected) for expected in (target, part))]
            if not fits and not conflicting:
                conflicting = list(contacts)  # both hands assigned the same role
        else:
            # Without an explicit separated part, keep the old exact target
            # rule for jar_open/separated; membership alone cannot say which
            # component remains attached at this instant.
            separated = action == 'jar_open' and phase == 'separated'
            conflicting = [side for side, ref in contacts.items()
                           if not (ref == target if separated else object_contact_matches(ref, target, objects, detached=detached))]
            fits = 2 - len(conflicting) >= needed
        if empty or not fits:
            issues.append(_issue(
                'ACTION_STAGE_HAND_CONTACT_CONFLICT', path,
                f'此瞬间需要 {needed} 只手完成指定道具动作，当前明确的手部接触与动作不相容。',
                related_paths=[empty] if empty else [hand_contact_path(actor, side, actor_path) for side in conflicting],
                target=target, subject=subject, required_hands=needed,
            ))
    for (target, action), rows in sorted(joined.items()):
        distinct_phases = {phase for _, phase in rows}
        if len(distinct_phases) == 1:
            continue
        paths = sorted({path for path, _ in rows})
        states = '；'.join(text for phase, text in _PHASE_TEXT[action].items() if phase in distinct_phases)
        issues.append(_issue('ACTION_STAGE_CONFLICT', paths[0],
                             f'同一镜的同一道具声明了互斥阶段：{states}。请选择一个瞬间，或拆成不同镜头。',
                             related_paths=paths[1:], target=target))
    # Same-target claims from these two families share the opening state.
    # Preserve unrelated families/parts and avoid double-reporting an
    # already ambiguous phase within one family.
    for target in sorted({target for target, action in joined if action in _OPENING_STATES}):
        umbrella = joined.get((target,'umbrella_close'), [])
        generic = joined.get((target,'open_close'), [])
        if not umbrella or not generic:
            continue
        umbrella_phases = {phase for _,phase in umbrella}
        generic_phases = {phase for _,phase in generic}
        if len(umbrella_phases)!=1 or len(generic_phases)!=1:
            continue
        left, right = next(iter(umbrella_phases)), next(iter(generic_phases))
        if _OPENING_STATES['umbrella_close'][left] != _OPENING_STATES['open_close'][right]:
            paths = sorted({path for path,_ in umbrella+generic})
            issues.append(_issue('ACTION_STAGE_CONFLICT', paths[0],
                                 '同一镜的同一道具在收伞阶段和开闭阶段声明了互斥的闭合状态；请选择一个瞬间。',
                                 related_paths=paths[1:], target=target))
    return issues


def stage_text(scene: dict, raw: Any) -> str:
    value = _mapping(raw)
    action, phase, target = (value.get(key) for key in ('action', 'phase', 'target'))
    if not all(isinstance(x, str) for x in (action, phase, target)):
        return ''
    state = _PHASE_TEXT.get(action, {}).get(phase)
    match = _TARGET.fullmatch(target)
    if not state or not match:
        return ''
    label = _props(scene).get(match[1]) or ('雨伞' if action == 'umbrella_close' else '道具')
    destination = value.get('destination')
    if action in _DESTINATION_ACTIONS and isinstance(destination,str) and destination.startswith('object:'):
        obj = _mapping(_mapping(_blocking(scene).get('objects')).get(destination[7:]))
        name = obj.get('label')
        if isinstance(name,str) and name.strip():label += ' → ' + ' '.join(name.split())
    return f'{label}：{state}'


def _same_stage(left: Any, right: Any) -> bool:
    # Optional part metadata constrains the same shared stage; it does not
    # create a second visible beat when declared in another envelope.
    return isinstance(left, dict) and isinstance(right, dict) and all(
        left.get(key) == right.get(key) for key in (_STAGE_KEYS | {'destination'})
    )


def _field_stage_owner(scene: dict, subject: str, raw: dict) -> str | None:
    fields = _mapping(scene.get('fields'))
    roots = (f'subjects.{subject}', 'character') if subject == 'main' else (f'subjects.{subject}',)
    for attribute in ('action', 'pose'):
        for root in roots:
            path = f'{root}.{attribute}'
            record = _mapping(fields.get(path))
            if (record.get('status') in _ACTIVE
                    and _same_stage(_mapping(record.get('value')).get('action_stage'), raw)):
                return path
    return None


def actor_stage_text(scene: dict, subject: str, raw: Any) -> str:
    if isinstance(raw, dict) and not _field_stage_owner(scene, subject, raw):
        return stage_text(scene, raw)
    return ''


def frame_stage_text(scene: Mapping[str, Any]) -> str:
    blocking = _blocking(scene)
    record = _mapping(blocking.get('frame_action'))
    subject = record.get('subject')
    if not isinstance(subject, str):
        return ''
    raw = {key: record[key] for key in (_STAGE_KEYS | {'destination','part'}) if key in record}
    if (_field_stage_owner(scene, subject, raw)
            or _same_stage(_mapping(_mapping(blocking.get('actors')).get(subject)).get('action_stage'), raw)):
        return ''
    text = stage_text(scene, raw)
    return f'本镜停在主体 {subject} 的这一刻，{text}' if text else ''


def field_stage_text(scene: Mapping[str, Any], path: str, raw: Any) -> str:
    """Prefer active action over pose for one identically scoped stage cue."""
    match = _ACTION_FIELD.fullmatch(path)
    if not match or not isinstance(raw, dict):
        return ''
    return stage_text(scene, raw) if _field_stage_owner(scene, match[1] or 'main', raw) == path else ''
