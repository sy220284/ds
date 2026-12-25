"""Explicit series budgets over authored paths, never over generated pixels."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from .actor_applicability import canonical_actor_path, stored_actor_path
from .appearance_controls import appearance_lock_owner
from .core.scene_contract import _known_path
from .validation.scene_validation import validate_scene
from .workflow import WorkflowError, _value_key

_ACTIVE = {'specified', 'inherited', 'variable'}
_POLICY_KEYS = {'must_lock', 'allow', 'max_changed_axes', 'repeats'}
_PRODUCTION_PREFIXES = ('production.blocking.', 'production.look.', 'production.capture.', 'production.timeline.')


def _stable(path: str) -> str:
    return canonical_actor_path(path)


def _leaves(value: Any, prefix: str) -> dict[str, Any]:
    if type(value) is dict and value:
        out = {}
        for key, item in value.items():
            out.update(_leaves(item, f'{prefix}.{key}'))
        return out
    return {prefix: value}


def _value(record: Any) -> Any:
    if type(record) is dict and type(record.get('status')) is str and record.get('status') in _ACTIVE:
        return ('active', _value_key(record.get('value'), 'fields'))
    return ('inactive',)


def _visual(scene: dict) -> dict:
    result = {_stable(path): _value(record) for path, record in scene['fields'].items()}
    # Metadata affecting identity/coherence are immutable under a variation budget.
    for path in ('refs', 'coherence', 'profile', 'schema_version'):
        result[path] = _value_key(scene.get(path), path)
    for path, value in _leaves(scene.get('production', {}), 'production').items():
        result[path] = _value_key(value, path)
    return result


def _changed(before: dict, after: dict) -> list[str]:
    a, b = _visual(before), _visual(after)
    return [path for path in sorted(a.keys() | b.keys())
            if a.get(path, ('inactive',)) != b.get(path, ('inactive',))]


def _strings(raw: Any, key: str) -> list[str]:
    if (type(raw) is not list or any(type(path) is not str or not path for path in raw)
            or len(set(raw)) != len(raw) or len({_stable(path) for path in raw}) != len(raw)):
        raise WorkflowError('invalid_variation_policy', '须为不重复的明确字段路径列表', f'variation.{key}')
    return raw


def prepare_variation(baseline: dict | None, policy: Any, count: int) -> dict:
    """Validate opt-in policy; materialize explicit locks on a private baseline copy."""
    if baseline is None:
        raise WorkflowError('variation_baseline_required', '变化预算复核需明确的 --baseline 场景')
    if not validate_scene(baseline)['ok']:
        raise WorkflowError('invalid_series_baseline', '变化预算的基准须为有效 SceneSpec')
    if (type(policy) is not dict or set(policy) - _POLICY_KEYS
            or not {'must_lock', 'allow'} <= set(policy)):
        raise WorkflowError('invalid_variation_policy', '需 must_lock、allow 及可选额度和重复意图', 'variation')
    locks = _strings(policy['must_lock'], 'must_lock')
    allowed = _strings(policy['allow'], 'allow')
    limit = policy.get('max_changed_axes', len(allowed))
    if type(limit) is not int or not 0 <= limit <= len(allowed):
        raise WorkflowError('invalid_variation_policy', '额度须为 0 到 allow 长度之间的整数', 'variation.max_changed_axes')
    prepared = deepcopy(baseline)
    fields = prepared['fields']
    for requested_path in locks:
        path = stored_actor_path(fields, requested_path)
        record = fields.get(path)
        if (not _known_path(path) or type(record) is not dict
                or record.get('status') not in _ACTIVE or 'value' not in record):
            raise WorkflowError('invalid_variation_lock', '先在基准中明确此字段的值再锁定', path)
        record['locked'] = True
        if record['status'] == 'variable':
            record['status'] = 'specified'
    fixed = {_stable(path) for path in prepared.get('coherence', {}).get('fixed', {})}
    prod = _leaves(prepared.get('production', {}), 'production')
    for path in allowed:
        if _known_path(path):
            stored_path = stored_actor_path(fields, path)
            if (fields.get(stored_path, {}).get('locked') or _stable(path) in fixed
                    or appearance_lock_owner(prepared, stored_path)):
                raise WorkflowError('variation_lock_conflict', '此维度已有固定归属，不能同时开放变化', path)
        elif not path.startswith(_PRODUCTION_PREFIXES) or path not in prod:
            raise WorkflowError('invalid_variation_axis', '使用完整 SceneSpec 字段或基准已有的制作层叶路径；不接受通配符或模块授权', path)
        if _protected_production(prepared, path):
            raise WorkflowError('variation_lock_conflict', '此制作层属性属于已锁定的视觉维度', path)
    repeats = policy.get('repeats', [])
    if type(repeats) is not list:
        raise WorkflowError('invalid_repeat_intent', 'repeats 须为镜头对列表', 'variation.repeats')
    seen = set()
    for record in repeats:
        if (type(record) is not dict or set(record) != {'left', 'right', 'reason'}
                or type(record.get('left')) is not int or type(record.get('right')) is not int
                or not 0 <= record['left'] < record['right'] < count
                or type(record.get('reason')) is not str or not record['reason'].strip()
                or len(record['reason']) > 300):
            raise WorkflowError('invalid_repeat_intent', '需 0 起算 left<right 的有效镜头索引和 1–300 字原因', 'variation.repeats')
        pair = (record['left'], record['right'])
        if pair in seen:
            raise WorkflowError('invalid_repeat_intent', '同一镜头对只声明一次', 'variation.repeats')
        seen.add(pair)
    return prepared


def _protected_production(baseline: dict, path: str) -> bool:
    """Hold concrete typed counterparts, not guessed relations in prose."""
    from .visual_locks import palette_lock_owner

    return palette_lock_owner(baseline, path) is not None


def _colors_only(path: str, before: dict, after: dict) -> bool:
    if path == 'palette' or path.startswith('production.look.palette.'):
        return True
    if path.endswith(('.iris_color', '.hair_color', '.skin_tone')):
        return True
    # Only explicit typed color properties qualify; prose isn't color-parsed.
    left, right = before['fields'], after['fields']
    a = left.get(stored_actor_path(left, path), {})
    b = right.get(stored_actor_path(right, path), {})
    if a.get('status') not in _ACTIVE or b.get('status') not in _ACTIVE:
        return False
    av, bv = a.get('value'), b.get('value')
    if type(av) is not dict or type(bv) is not dict:
        return False
    x, y = _leaves(av, ''), _leaves(bv, '')
    changes = [key for key in x.keys() | y.keys() if x.get(key) != y.get(key)]
    return bool(changes) and all(key.rsplit('.', 1)[-1] in {'color', 'colour', 'hue'} for key in changes)


def _text_only(paths: list[str], before: dict, after: dict) -> bool:
    left, right = before['fields'], after['fields']
    return bool(paths) and all(
        type(left.get(stored_actor_path(left, path), {}).get('value')) is str
        and type(right.get(stored_actor_path(right, path), {}).get('value')) is str
        for path in paths
    )


def variation_report(scenes: list[dict], baseline: dict, policy: dict, pairs: list[dict]) -> dict:
    allowed = {_stable(path) for path in policy['allow']}
    limit = policy.get('max_changed_axes', len(allowed))
    frames, all_issues = [], []
    for index, scene in enumerate(scenes):
        paths = _changed(baseline, scene)
        issues = [{'code': 'undeclared_variation_axis', 'index': index, 'path': path}
                  for path in paths if path not in allowed or _protected_production(baseline, path)]
        if len(paths) > limit:
            issues.append({'code': 'variation_budget_exceeded', 'index': index,
                           'used': len(paths), 'limit': limit})
        frames.append({'index': index, 'changed_axes': paths, 'budget_used': len(paths), 'violations': issues})
        all_issues.extend(issues)
    # Existing wardrobe locks permit authored drape/motion but not changed cuts,
    # material or color. Reuse that projection instead of freezing all garments.
    from .production import _locked_look_drift
    for issue in _locked_look_drift(baseline, scenes):
        index = issue['frame'] - 1
        row = {'code': 'locked_production_look', 'index': index,
               'path': issue['path'], 'related_paths': issue['related_paths']}
        frames[index]['violations'].append(row)
        all_issues.append(row)
    repeats = {(x['left'], x['right']): x['reason'] for x in policy.get('repeats', [])}
    report_pairs = []
    for pair in pairs:
        left, right = pair['left'], pair['right']
        changed = _changed(scenes[left], scenes[right])
        verdict = pair['assessment']
        structural = verdict['kind'] == 'confirmed_distinct'
        if not changed:
            category = 'repeated_specification'
        elif structural:
            category = 'structural_distinction'
        elif all(_colors_only(path, scenes[left], scenes[right]) for path in changed):
            category = 'color_only'
        elif all(path in {'material', 'texture', 'post', 'aesthetics'} or path.endswith('.clothing') for path in changed):
            category = 'surface_or_styling_only'
        elif (verdict['prose_changed_axes'] or _text_only(changed, scenes[left], scenes[right])) and not verdict['structured_changed_axes']:
            category = 'prose_change_unconfirmed'
        else:
            category = 'visual_change_unconfirmed'
        reason = repeats.get((left, right))
        warnings = []
        if not structural and reason is None:
            warnings.append({'code': 'visual_variety_not_established',
                             'message': '这些已写参数尚未证明构图有明确变化；颜色、造型或措辞变化单独列出。'})
        if reason is not None and structural:
            warnings.append({'code': 'repeat_has_structural_change',
                             'message': '已声明前后呼应，但规格包含结构变化；保留原始差异结论。'})
        report_pairs.append({'left': left, 'right': right,
                             'intent': 'intentional_repeat' if reason is not None else 'independent',
                             **({'reason': reason} if reason is not None else {}),
                             'classification': category, 'changed_axes': changed,
                             'visual_distinction_established': structural, 'warnings': warnings})
    return {'ok': not all_issues, 'allowed_axes': sorted(allowed),
            'must_lock': sorted(_stable(path) for path in policy['must_lock']),
            'max_changed_axes': limit, 'frames': frames, 'pairs': report_pairs,
            'violations': all_issues, 'actual_image': 'not_inspected',
            'scope': '变化额度按每镜相对基准的实际值或启用状态计算；来源和画面目标不计数。结构差异仅指已写规格。'}
