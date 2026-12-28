"""Opt-in compact renderer receipt; keep the source SceneSpec as the authority."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from hashlib import sha256
import json
from typing import Any, Literal

from ..delivery_contract import DeliveryError, expected_manifest
from ..frame_visibility import project_frame
from ..core.scene_types import HandoffReceipt, SceneSpec


HANDOFF_VERSION: Literal[3] = 3


def _obj(value: object) -> dict[str, Any]:
    return value if type(value) is dict else {}


def _source_sha256(source: object) -> str:
    # Hash input before normalization/default application, independent of object
    # ordering/JSON whitespace. Arrays and all authored values remain ordered.
    payload = json.dumps(source, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':'), allow_nan=False).encode('utf-8')
    return sha256(payload).hexdigest()


def handoff_receipt(compiled: Mapping[str, Any], source: dict[str, Any] | SceneSpec, *, prompt_style: str,
                    delivery: bool, require_coordination: bool,
                    layout_policy: dict[str, str] | None = None, error: dict[str, object] | None = None,
                    historical: bool = False, _frame: tuple[Any, Any] | None = None,
                    backend_profile: dict[str, Any] | None = None) -> HandoffReceipt:
    """Project a compiled result without re-rendering, relaxing or adding constraints.

    The receipt is an admission report, not a replacement for the editable
    SceneSpec or a call to a model. Audit fields are not additional prompt text.
    """
    admitted = bool(compiled.get('ok')) and error is None
    if admitted and not historical:
        from .unified_prompt import PROMPT_PROJECTION_VERSION
        if (compiled.get('prompt_style') != 'unified'
                or compiled.get('prompt_projection', {}).get('version') != PROMPT_PROJECTION_VERSION):
            raise ValueError('统一交付回执只接受当前版本的统一提示词投影；请重新编译。')
    from ..flow_contract import intent_delivery_issue

    # "admitted" is retained as success under the requested compilation
    # policy. It is not by itself permission to use a draft for delivery.
    pending = admitted and bool(intent_delivery_issue(source))
    normalized = _obj(compiled.get('scene'))
    fields = _obj(normalized.get('fields'))
    production = _obj(normalized.get('production'))
    visible = (_frame[0] if _frame is not None else project_frame(normalized)[0]) if compiled.get('ok') else normalized
    visible_production = _obj(visible.get('production'))
    # Preserve the order of reference records: reference-edit prose refers to
    # these ordinals. Never open paths or claim the attachments were sent.
    refs = normalized.get('refs', [])
    try:
        planned = expected_manifest(normalized)['delivery'] if normalized else None
    except DeliveryError:
        # Invalid delivery is already covered in the compiler diagnostics.
        planned = None
    author_constraints: dict[str, object] = {
        'locked_fields': {path: row for path, row in fields.items() if row.get('locked')},
        'coherence': normalized.get('coherence', {}),
        **{path: fields[path] for path in ('negative', 'continuity', 'framing') if path in fields},
    }
    result: HandoffReceipt = {
        'handoff_version': 1 if historical else HANDOFF_VERSION,
        'ok': admitted,
        'status': 'admitted' if admitted else 'blocked',
        'prompt_scope': ('blocked' if not admitted else 'draft_preview' if pending
                         else 'delivery_admitted' if delivery else 'specification_preview'),
        'coordination_status': compiled.get('coordination_status'),
        'prompt': compiled.get('prompt') if admitted else None,
        'prompt_style': compiled.get('prompt_style', prompt_style) if historical else 'unified',
        'issues': compiled.get('issues', []),
        'coverage': compiled.get('coverage', {}),
        'source_scene_sha256': _source_sha256(source),
        'source_hash_basis': 'canonical_input_json_utf8',
        'policy': {'delivery': delivery, 'require_coordination': require_coordination,
                   'layout_control': layout_policy or {}},
        'aspect_ratio': _obj(fields.get('aspect_ratio')).get('value'),
        'delivery': planned,
        'refs': refs,
        'reference_bindings': production.get('reference_bindings', []),
        'reference_edits': visible_production.get('reference_edits', []),
        'author_constraints': author_constraints,
        'backend_called': False,
        'actual_image': 'not_inspected',
    }
    if 'prompt_projection' in compiled:
        # Lines duplicate the exact prompt, not additional requirements.
        result['prompt_projection'] = {key: value for key, value in compiled['prompt_projection'].items()
                                       if key != 'lines'}
    if admitted and 'director_plan' in compiled:
        result['director_plan'] = compiled['director_plan']
    if 'goal_projection' in compiled:
        result['goal_projection'] = compiled['goal_projection']
    if 'frame_projection' in compiled:
        result['frame_projection'] = compiled['frame_projection']
    if 'render_preflight' in compiled:
        result['render_preflight'] = compiled['render_preflight']
        if admitted and backend_profile is not None:
            # Bind the exact caller-supplied capability snapshot without copying
            # its contents or path into the delivery receipt.
            result['backend_profile_sha256'] = _source_sha256(backend_profile)
    if error is not None:
        # Preserve preflight in the same top-level location on either success
        # or failure. Keep the original error code/message and other details.
        result['error'] = {key: value for key, value in error.items() if key != 'preflight'}
        if 'preflight' in error:
            result['render_preflight'] = error['preflight']
    return deepcopy(result)
