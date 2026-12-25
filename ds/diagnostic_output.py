"""CLI-only diagnostic projection. Never modify a successful result or source."""
from __future__ import annotations

from hashlib import sha256
import json
from copy import deepcopy

MAX_ERROR_BYTES = 64 * 1024


def _json_bytes(value, *, compact=False):
    if compact:
        return json.dumps(value, ensure_ascii=False, allow_nan=False,
                          sort_keys=True, separators=(',', ':')).encode('utf-8')
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      indent=2).encode('utf-8')


def omit_compile_source(result, source):
    """Retain diagnostics and shape; input remains editable outside the receipt."""
    if result.get('ok'):
        return result
    return {**result, 'scene': None, 'sections': [], 'prompt_blocks': [], 'prompt': None,
            'source_trace': {'status': 'omitted',
                             'sha256': sha256(_json_bytes(source, compact=True)).hexdigest(),
                             'hash_basis': 'canonical_input_json_utf8',
                             'hint': '重新运行 compile --json --include-source 可查看失败时的完整诊断和归一化原稿。'}}


def _preview(text, limit):
    raw = text.encode('utf-8')
    if len(raw) <= limit:
        return text
    return raw[:limit].decode('utf-8', errors='ignore') + f'…[截断；{len(raw)} UTF-8 bytes]'


def _limited(value, *, text_limit, nodes, depth=0):
    """Bound reflected payloads, prioritizing codes, paths and root issues."""
    nodes[0] -= 1
    if isinstance(value, str):
        return _preview(value, text_limit)
    if type(value) not in (list, dict):
        return value
    if depth >= 8 or nodes[0] <= 0:
        return None
    if isinstance(value, list):
        result = []
        for item in value:
            if nodes[0] <= 0 or len(result) >= 24:
                break
            result.append(_limited(item, text_limit=text_limit, nodes=nodes, depth=depth + 1))
        return result
    preferred = ('ok', 'status', 'prompt_scope', 'coordination_status', 'handoff_version', 'prompt', 'error', 'issues',
                 'code', 'path', 'severity', 'message', 'source_trace', 'source_scene_sha256')
    keys = [key for key in preferred if key in value]
    keys.extend(key for key in value if key not in preferred)
    result = {}
    for key in keys:
        if nodes[0] <= 0 or len(result) >= 32:
            break
        # Do not silently rename/truncate a machine field key. The projection
        # metadata declares missing details; keep bounded original keys only.
        if len(key.encode('utf-8')) > 256:
            continue
        result[key] = _limited(value[key], text_limit=text_limit, nodes=nodes, depth=depth + 1)
    return result


def bound_failure(result):
    """Bound failed CLI responses; no effect below budget, no success use."""
    original = _json_bytes(result)
    if len(original) + 1 < MAX_ERROR_BYTES:
        return result
    meta = {'truncated': True, 'original_bytes': len(original) + 1,
            'sha256': sha256(original).hexdigest(),
            'hash_basis': 'pretty_json_utf8_no_trailing_newline',
            'max_bytes': MAX_ERROR_BYTES,
            'hint': '诊断已缩减；部分长字符串、键、列表和深入细节未显示。原输入未修改。'}
    # Reserve a separate budget for each top-level result member so even a
    # very large issues array cannot consume the source/status/view envelope.
    essential = {'ok', 'status', 'prompt_scope', 'coordination_status', 'handoff_version', 'prompt',
                 'scene', 'source_trace', 'source_scene_sha256', 'source_hash_basis',
                 'backend_called', 'actual_image', 'view', 'full_command'}
    for limit, count in ((1024, 64), (512, 48), (256, 32), (128, 16), (64, 8)):
        projected = {key: _limited(value, text_limit=limit, nodes=[count])
                     for key, value in result.items() if key not in essential}
        for key in essential:
            if key not in result:
                continue
            # Source hashes and reference commands are controlled, bounded
            # metadata. Never echo raw scene/prompt on a failed admission.
            value = result[key]
            projected[key] = (_limited(value, text_limit=limit, nodes=[count])
                              if key in {'scene', 'prompt'} else value)
        if projected.get('view') == 'summary' and isinstance(result.get('issues'), list):
            ids = {row.get('id') for row in projected.get('issues', [])
                   if isinstance(row, dict) and row.get('id') is not None}
            # Issue IDs are needed even when the per-child node budget is small.
            for i, row in enumerate(projected.get('issues', [])):
                if isinstance(row, dict) and i < len(result['issues']) and 'id' in result['issues'][i]:
                    row['id'] = result['issues'][i]['id']
                    ids.add(row['id'])

            def filter_refs(value):
                if isinstance(value, dict):
                    for key, child in list(value.items()):
                        if key in {'issue_refs', 'validation_issue_refs'} and isinstance(child, list):
                            known = [ref for ref in child if isinstance(ref, str) and ref in ids]
                            value[key] = known
                            if len(known) != len(child):
                                value[key+'_omitted'] = len(child) - len(known)
                        else:
                            filter_refs(child)
                elif isinstance(value, list):
                    for child in value:
                        filter_refs(child)

            filter_refs(projected)
            projected['summary_issue_counts'] = {'total': len(result['issues']), 'shown': len(ids)}
        projected['diagnostic_projection'] = meta
        if len(_json_bytes(projected)) + 1 <= MAX_ERROR_BYTES:
            return projected
    # Defense in depth: preserve controlled root metadata and core failure
    # details rather than reflecting arbitrary unknown payload fields.
    detail = result.get('error') or next(iter(result.get('issues', [])), {})
    safe = {key: _preview(str(detail[key]), 256)
            for key in ('code', 'path', 'severity', 'message') if key in detail}
    response = {'ok': False, 'error': safe or {'code': 'diagnostic_budget_exceeded'},
                'diagnostic_projection': meta}
    for key in essential - {'scene', 'prompt'}:
        if key in result:
            response[key] = result[key]
    if 'scene' in result:
        response['scene'] = None
    if 'prompt' in result:
        response['prompt'] = None
    return response


def validation_summary(report, *, flags=()):
    """Deduplicate capability blockers while preserving semantic provenance."""
    issues = []
    originals = []

    def register(item, origin):
        normalized = deepcopy(item)
        matches = []
        for original, stored in zip(originals, issues):
            if original == normalized:
                matches.append(stored)
            elif origin == 'capability' and stored['origin'] == 'validation':
                if normalized.get('code') == 'invalid_scene_output':
                    # This wrapper intentionally drops the root severity/code
                    # and optional details. More than one original can share
                    # path+message; refer to every matching original.
                    if all(original.get(k) == normalized.get(k) for k in ('path','message')):
                        matches.append(stored)
                else:
                    # Generic capability wrappers can add advice and omit
                    # severity, but must not merge different actor/props/etc.
                    keyset = set(normalized) - {'fix','example'}
                    if all(original.get(k) == normalized[k] for k in keyset):
                        matches.append(stored)
        if matches:
            for prior in matches:
                for key in ('fix', 'example'):
                    if key in normalized and key not in prior:
                        prior[key] = normalized[key]
            return [prior['id'] for prior in matches]
        stored = {**normalized, 'id': f'issue-{len(issues)+1}', 'origin': origin}
        originals.append(deepcopy(normalized))
        issues.append(stored)
        return [stored['id']]

    def unique_refs(items, origin):
        return list(dict.fromkeys(ref for item in items for ref in register(item, origin)))

    root_refs = unique_refs(report.get('issues', []), 'validation')

    def readiness(value):
        if isinstance(value, list):
            return [readiness(item) for item in value]
        if not isinstance(value, dict):
            return value
        result = {key: readiness(item) for key, item in value.items() if key != 'issues'}
        if 'issues' in value:
            result['issue_refs'] = unique_refs(value['issues'], 'capability')
        return result

    capabilities = readiness(report.get('capabilities', {}))
    return {**{key: deepcopy(value) for key, value in report.items() if key not in ('issues', 'capabilities')},
            'view': 'summary', 'issues': issues, 'validation_issue_refs': root_refs,
            'capabilities': capabilities,
            'full_command': ['ds', 'validate', '<scene>', *flags, '--json'],
            'note': 'capability 来源的条目说明可选报告前提，并非额外场景校验错误。需要完整原格式请去掉 --summary。'}
