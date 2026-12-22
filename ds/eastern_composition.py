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
_SINGLE_PROJECTIONS = {'rectilinear', 'anamorphic', 'fisheye', 'orthographic'}


def validate_eastern_composition(fields: dict, clauses) -> list[dict]:
    composition = fields.get('composition')
    focus = fields.get('focus')
    if not all(type(e) is dict and type(e.get('status')) is str and e.get('status') in _ACTIVE for e in (composition, focus)):
        return []
    value = composition.get('value')
    # Existing composition can carry a description, so this also preserves
    # structured specifications without scanning unrelated nested data.
    description = value.get('description') if type(value) is dict else value
    source = composition.get('source')
    if type(description) is not str or type(source) is not str:
        return []
    sources = source.split(' + ')
    authored = list(clauses('composition'))
    if not any('method:'+identity in sources and any(line.startswith(marker) for line in authored)
               and (identity != 'east-wandering-view' or any(line.startswith('游观式构图：') for line in authored))
               for identity, marker in _MARKERS.items()):
        return []
    optical = focus.get('value')
    if type(optical) is not dict:
        return []
    controls = optical.get('controls')
    projection = controls.get('projection') if type(controls) is dict else None
    model = projection.get('model') if type(projection) is dict else None
    if type(model) is not str or model not in _SINGLE_PROJECTIONS:
        return []
    return [{
        'severity': 'error', 'code': 'EASTERN_PROJECTION_CONFLICT', 'path': 'composition',
        'message': '已选单画面多视点构图，同时明确了全画面单一光学投影；请保留其中一种。游观可改为“同一视点内的视线游历”。不会替换既定投影。',
        'related_paths': ['focus.controls.projection'],
    }]
