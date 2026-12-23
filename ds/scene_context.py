"""Small explicit context policy; never infer a new scene or rewrite artistic intent."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

_ACTIVE = {'specified', 'inherited', 'variable'}
_NONPHOTO = re.compile(r'水彩(?:画|插画)?|水墨|国画|油画|版画|剪纸|纸雕|矢量插画|平面插画|像素画|像素艺术|watercolou?r|ink painting|oil painting|vector illustration', re.I)
_PHOTO = re.compile(r'摄影|照片|相机|photo|camera', re.I)


def nonphotographic_medium(fields: dict) -> bool:
    """Only explicit whole-frame medium or unambiguous authored style counts."""
    for path in ('style', 'aesthetics', 'post'):
        entry = fields.get(path, {})
        if entry.get('status') not in _ACTIVE:
            continue
        value = entry.get('value')
        if isinstance(value, dict) and value.get('scope') == 'whole_frame':
            medium = value.get('render_medium')
            if medium in ('photography', '3d'):
                return False
            if medium == 'illustration':
                return True
    value = fields.get('style', {}).get('value')
    return isinstance(value, str) and bool(_NONPHOTO.search(value)) and not bool(_PHOTO.search(value))


def _text(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        return False
    return True


def provenance_issues(scene: dict) -> list[dict]:
    raw = scene.get('provenance')
    if raw is None and 'provenance' not in scene:
        return []
    invalid = not isinstance(raw, dict) or set(raw) - {'original_goal', 'goal_review'}
    if not invalid:
        invalid = not _text(raw.get('original_goal'))
    if not invalid and 'goal_review' in raw:
        rows = raw['goal_review']
        invalid = not isinstance(rows, list) or any(
            not isinstance(row, dict) or set(row) != {'path', 'previous_fragments'}
            or not _text(row.get('path'))
            or not isinstance(row.get('previous_fragments'), list)
            or not all(_text(item) for item in row['previous_fragments'])
            for row in rows
        )
    if invalid:
        return [{'severity':'error','code':'INVALID_PROVENANCE','path':'provenance',
                 'message':'provenance 仅保存 original_goal 和 goal_review；来源记录不进入提示词。'}]
    issues = []
    goal = scene.get('goal', '')
    for row in raw.get('goal_review', []):
        fragments = [item for item in row['previous_fragments'] if item in goal]
        if fragments:
            issues.append({'severity':'error','code':'GOAL_STALE_VALUE','path':'goal',
                'related_path':row['path'],
                'message':f"{row['path']} 已修改，但 goal 仍包含旧描述「{'、'.join(fragments)}」。请用 revise 的 goal 与当前字段一起明确修订；不会猜测删除原意。"})
    return issues


def _fragments(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if len(value.strip()) >= 2 else []
    if isinstance(value, list):
        return [part for item in value for part in _fragments(item)]
    if isinstance(value, dict):
        # Textual fields only: never substitute IDs, ratios or boolean flags in prose.
        return [part for key, item in value.items() if key in ('description', 'color', 'name')
                for part in _fragments(item)]
    return []


def _replace_unquoted(text: str, old: str, new: str) -> str:
    # Compiler's tokenizer already protects quoted lettering and parenthetical
    # design notes. Replacement never edits a label or literal inside them.
    from .compiler import _unquoted_characters
    eligible = {index for index, _ in _unquoted_characters(text)}
    result, start = [], 0
    while True:
        found = text.find(old, start)
        if found < 0:
            result.append(text[start:])
            break
        result.append(text[start:found])
        end = found + len(old)
        result.append(new if all(index in eligible for index in range(found, end)) else old)
        start = end
    return ''.join(result)


def revise_goal_context(before: dict, after: dict, changes: dict) -> None:
    """Preserve source; sync only an exact complete old prose value.

    Partial palette matches need an explicit goal revision. No semantic rewrite,
    unbounded history, external lookup or implicit deletion is performed.
    """
    explicit = 'goal' in changes
    goal = changes.get('goal', before['goal'])
    provenance = deepcopy(before.get('provenance', {}))
    reviews = [row for row in provenance.get('goal_review', [])
               if any(fragment in goal for fragment in row['previous_fragments'])] if explicit else list(provenance.get('goal_review', []))
    changed = goal != before['goal']
    for path, new in changes.items():
        if path == 'goal':
            continue
        old = before['fields'][path].get('value')
        if old == new or explicit:
            continue
        if isinstance(old, str) and isinstance(new, str) and len(old.strip()) >= 2 and old in goal:
            updated = _replace_unquoted(goal, old, new)
            changed = changed or updated != goal
            goal = updated
        elif path == 'palette':
            leftovers = [item for item in _fragments(old) if item in goal and item not in _fragments(new)]
            if leftovers:
                reviews = [row for row in reviews if row['path'] != path]
                reviews.append({'path':path, 'previous_fragments':leftovers})
                changed = True
    after['goal'] = goal
    if changed or provenance:
        provenance.setdefault('original_goal', before['goal'])
        if reviews:
            provenance['goal_review'] = reviews
        else:
            provenance.pop('goal_review', None)
        after['provenance'] = provenance
