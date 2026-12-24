"""Explicit single-frame Eastern composition compatibility checks.

Method provenance alone is not evidence: the authored instruction must still
contain the multi-view declaration. No inferred style and no pixel judgement.
"""
from __future__ import annotations

_ACTIVE = {'specified', 'inherited', 'variable'}
_MARKERS = {
    'east-scattered-viewpoints': '散点透视：单画面多视点组织',
    'east-wandering-view': '观察方式为多视点连续空间',
}
SINGLE_PROJECTIONS = frozenset({'rectilinear', 'anamorphic', 'fisheye', 'orthographic', 'oblique'})


def is_multiview_method(identity, params) -> bool:
    """Resolve a selected method's actual view semantics, not its style label."""
    return identity == 'east-scattered-viewpoints' or (
        identity == 'east-wandering-view' and params.get('projection_mode') == '多视点连续空间')


def legacy_multiview_methods(fields: dict, clauses=None) -> set[str]:
    """Only an authored method clause with matching provenance is evidence."""
    composition = fields.get('composition')
    if not (type(composition) is dict and type(composition.get('status')) is str and composition.get('status') in _ACTIVE):
        return set()
    value = composition.get('value')
    # Existing composition can carry a description, so this also preserves
    # structured specifications without scanning unrelated nested data.
    description = value.get('description') if type(value) is dict else value
    source = composition.get('source')
    if type(description) is not str or type(source) is not str:
        return set()
    sources = source.split(' + ')
    if clauses is None:
        from .coherence import _clauses
        authored = list(_clauses(description))
    else:
        authored = list(clauses('composition'))
    return {identity for identity, marker in _MARKERS.items()
            if 'method:'+identity in sources and any(line.startswith(marker) for line in authored)
            and (identity != 'east-wandering-view' or any(line.startswith('游观式构图：') for line in authored))}


def validate_eastern_composition(fields: dict, clauses) -> list[dict]:
    focus = fields.get('focus')
    if not (type(focus) is dict and type(focus.get('status')) is str and focus.get('status') in _ACTIVE):
        return []
    if not legacy_multiview_methods(fields, clauses):
        return []
    optical = focus.get('value')
    if type(optical) is not dict:
        return []
    controls = optical.get('controls')
    projection = controls.get('projection') if type(controls) is dict else None
    model = projection.get('model') if type(projection) is dict else None
    if type(model) is not str or model not in SINGLE_PROJECTIONS:
        return []
    return [{
        'severity': 'error', 'code': 'EASTERN_PROJECTION_CONFLICT', 'path': 'composition',
        'message': '已选单画面多视点构图，同时明确了全画面单一光学投影；请保留其中一种。游观可改为“同一视点内的视线游历”。不会替换既定投影。',
        'related_paths': ['focus.controls.projection'],
    }]
