"""Authored instantaneous action/prop phases, not a prose interpreter."""
from __future__ import annotations

from collections import defaultdict
import re
from typing import Any

_BASE = 'production.blocking'
_ID = r'[a-z0-9][a-z0-9_-]{0,47}'
_SUBJECT = re.compile(rf'(?:subjects\.({_ID})|character)\.[a-z_]+')
_ACTION_FIELD = re.compile(rf'(?:subjects\.({_ID})|character)\.(?:action|pose)')
_TARGET = re.compile(rf'object:({_ID})')
_HAND_TARGET = re.compile(rf'(object|subject):({_ID})')
_HANDS_REQUIRED = {'jar_open', 'prop_lift', 'luggage_lift'}
_ACTIVE = ('specified', 'inherited', 'variable')
_STAGE_KEYS = {'action', 'phase', 'target'}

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


def action_stage_schema() -> dict:
    return {
        'field_action_stage': 'subjects.<id>.action/pose 的 value.action_stage；单主体 character 别名也可用。',
        'actor_action_stage': f'{_BASE}.actors.<id>.action_stage；原 phase 继续独立描述接触或身体阶段。',
        'frame_action': f'{_BASE}.frame_action；需额外填写 subject。明确这一镜的即时动作，不解析 goal 文本。',
        'required': ['action', 'phase', 'target'],
        'target': 'object:<id>，已声明的 blocking 道具或 timeline 道具。',
        'actions': {key: dict(phases) for key, phases in _PHASE_TEXT.items()},
        'scope': '同一镜、同一道具、同一动作的明确物理状态；不同道具或不同镜头分别检查。',
        'hand_contacts': '开罐、托举、提行李至少需有一只手接触对应道具。仅当双手明确绑定到了其他目标才判冲突；未填的一侧保持未知。',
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


def validate_action_stages(scene: dict) -> list[dict]:
    """Join only explicit claims; different frames are never compared here."""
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
    if not claims:
        return []
    subjects = {match[1] or 'main' for path in fields if isinstance(path, str)
                and (match := _SUBJECT.fullmatch(path))}
    props = _props(scene)
    issues: list[dict] = []
    joined = defaultdict(list)
    hand_checked = set()
    actors = _mapping(layers.get('actors'))
    objects = _mapping(layers.get('objects'))
    for path, raw, subject, frame in claims:
        required = _STAGE_KEYS | ({'subject'} if frame else set())
        if not isinstance(raw, dict) or set(raw) != required:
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
        joined[(target, action)].append((path, phase))
        contact_check = (subject, target, action)
        if action in _HANDS_REQUIRED and contact_check not in hand_checked:
            hand_checked.add(contact_check)
            hands = _mapping(_mapping(actors.get(subject)).get('hands'))
            elsewhere = []
            for side in ('left', 'right'):
                contact = hands.get(side)
                explicit = _HAND_TARGET.fullmatch(contact) if isinstance(contact, str) else None
                if not explicit or contact == target:
                    continue
                kind, identity = explicit.groups()
                if (kind == 'subject' and identity in subjects) or (
                    kind == 'object' and _mapping(objects.get(identity)).get('kind') in ('prop', 'support')
                ):
                    elsewhere.append(f'{_BASE}.actors.{subject}.hands.{side}')
            # Do not guess that a separate object is part of the prop, and do not
            # demand matching contacts from a side that was not authored.
            if len(elsewhere) == 2:
                issues.append(_issue(
                    'ACTION_STAGE_HAND_CONTACT_CONFLICT', path,
                    '主体的双手已明确接触其他目标；这一动作瞬间仍需有手接触所声明的道具。',
                    related_paths=elsewhere, target=target, subject=subject,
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
    return f'{label}：{state}'


def _field_stage_owner(scene: dict, subject: str, raw: dict) -> str | None:
    fields = _mapping(scene.get('fields'))
    roots = (f'subjects.{subject}', 'character') if subject == 'main' else (f'subjects.{subject}',)
    for attribute in ('action', 'pose'):
        for root in roots:
            path = f'{root}.{attribute}'
            record = _mapping(fields.get(path))
            if (record.get('status') in _ACTIVE
                    and _mapping(record.get('value')).get('action_stage') == raw):
                return path
    return None


def actor_stage_text(scene: dict, subject: str, raw: Any) -> str:
    if isinstance(raw, dict) and not _field_stage_owner(scene, subject, raw):
        return stage_text(scene, raw)
    return ''


def frame_stage_text(scene: dict) -> str:
    blocking = _blocking(scene)
    record = _mapping(blocking.get('frame_action'))
    subject = record.get('subject')
    if not isinstance(subject, str):
        return ''
    raw = {key: record.get(key) for key in _STAGE_KEYS}
    if (_field_stage_owner(scene, subject, raw)
            or _mapping(_mapping(blocking.get('actors')).get(subject)).get('action_stage') == raw):
        return ''
    text = stage_text(scene, raw)
    return f'本镜停在主体 {subject} 的这一刻，{text}' if text else ''


def field_stage_text(scene: dict, path: str, raw: Any) -> str:
    """Prefer active action over pose for one identically scoped stage cue."""
    match = _ACTION_FIELD.fullmatch(path)
    if not match or not isinstance(raw, dict):
        return ''
    return stage_text(scene, raw) if _field_stage_owner(scene, match[1] or 'main', raw) == path else ''
