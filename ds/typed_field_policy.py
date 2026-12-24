"""Catalog selection must not silently erase independent authored structure."""
from __future__ import annotations


# These fields own an independently authored controls envelope.  Framing and
# interaction have their own merge rules; projections own a special focus path.
_CONTROL_FIELDS = frozenset({'light', 'palette', 'material', 'texture', 'style', 'post', 'scene', 'focus', 'motion'})


def lost_typed_keys(path: str, old, new) -> list[str]:
    if not isinstance(old, dict):
        return []
    protected = set()
    if path in _CONTROL_FIELDS and 'controls' in old:
        protected.add('controls')
    if path == 'light' and 'lights' in old:
        protected.update(k for k in ('lights', 'reference_light') if k in old)
    if path == 'palette':
        protected.update(old.keys() - {'description'})
    if path == 'grading' and 'camera_look' in old:
        protected.add('camera_look')
    if not isinstance(new, dict):
        return sorted(protected)
    return sorted(key for key in protected if key not in new or new[key] != old[key])
