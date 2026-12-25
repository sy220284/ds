"""Explicit effects of bundled optical/exposure techniques, independent of prose.

Only catalog techniques with unambiguous declared models are registered.
The scene owns the resulting typed facts; the source string is provenance.
"""
from copy import deepcopy
import re

from .methods import MethodError

_FOCAL_PLANES = {
    "atl-09-ac28d091ba5c": "split",
    "atl-09-f7da3ca3119d": "stacked",
    "atl-09-8184bf822c9c": "tilted",
}
# (parameter carrying time, reciprocal seconds, declared visible motion intent).
# Rear-curtain sync intentionally contains both a trail and a sharp endpoint.
_CAPTURES = {
    "atl-10-9da784553e1d": ("speed", True, "freeze"),
    "atl-10-3282b86b994b": ("shutter", False, "motion_blur"),
    "atl-10-fea310b59005": ("speed", True, "motion_blur"),
    "atl-10-41f985967b2d": ("shutter", False, "motion_blur"),
    "atl-10-8f93374b2b40": ("shutter", False, "motion_blur"),
    "atl-10-9e6897e37d8e": ("shutter", False, "motion_blur"),
    "atl-10-ba97a56853b5": ("shutter", False, "motion_blur"),
    "atl-10-3d74d23ceef5": ("shutter", False, "motion_blur"),
}


def technique_controls(identity: str, parameters: dict) -> dict:
    """Resolve known catalog effects from their already validated parameters."""
    if identity in _FOCAL_PLANES:
        plane = {"mode": _FOCAL_PLANES[identity]}
        if plane["mode"] == "split":
            near, far = parameters["near_subject"], parameters["far_subject"]
            if near.strip() == far.strip():
                raise MethodError("CONSTRAINT_FAILED", "近区与远区须分别声明可区分的焦点；同类物件也请明确不同区域。", "far_subject", identity)
            plane["zones"] = [near, far]
        if plane["mode"] == "tilted":
            plane["orientation"] = f"{parameters['direction']}，约 {parameters['tilt']}°"
        return {"focal_plane": plane}
    if identity in _CAPTURES:
        param, reciprocal, intent = _CAPTURES[identity]
        seconds = 1 / parameters[param] if reciprocal else parameters[param]
        return {"capture": {"shutter_seconds": seconds, "motion_intent": intent}}
    return {}


def merge_method_controls(result: dict, current, *, append: bool = False):
    """Replace method wording, never unrelated authored focus/motion controls."""
    incoming = result.get("scene_controls", {})
    if type(current) is not dict and not incoming:
        return ((current + "；") if append and isinstance(current, str) else "") + result["instruction"]
    value = deepcopy(current) if type(current) is dict else {}
    controls = value.setdefault("controls", {}) if incoming else value.get("controls", {})
    for key, row in incoming.items():
        old = controls.get(key)
        if old is not None:
            # Do not silently change an existing explicit optical model or append
            # incompatible exposures. Editing those facts is a separate operation.
            if key == "focal_plane":
                def comparable(value, name):
                    if isinstance(value, str):
                        text = value.strip()
                        # The registered tilt result spells an exact numerical
                        # parameter in prose. 3 and 3.0 are the same value;
                        # only recognize this maintained expression.
                        if name == "orientation" and (tilt := re.fullmatch(
                                r"(向下俯倾|侧向倾斜|向上仰倾)，约\s*(\d+(?:\.\d+)?)°", text)):
                            return tilt[1], float(tilt[2])
                        return text
                    if isinstance(value, list):
                        return [comparable(item, name) for item in value]
                    return value
                if any(comparable(old[name], name) != comparable(row[name], name) for name in old.keys() & row.keys()):
                    raise MethodError("METHOD_FOCAL_PLANE_CONFLICT",
                                      "所选焦面模式或区域与已有明确设置不同，请先明确修改焦面。", "focus.controls.focal_plane", result["id"])
                controls[key] = {**row, **old}  # Preserve unrelated and matching authored leaves.
                continue
            if key == "capture":
                from .production import capture_conflicts
                if capture_conflicts(old, row):
                    raise MethodError("CAPTURE_METHOD_CONFLICT",
                                      "所选快门与已有成像意图不同，请先明确修改成像控制。", "motion.controls.capture", result["id"])
            row = {**old, **row}
        controls[key] = row
    old_text = value.get("description") if type(current) is dict else current
    value["description"] = ((old_text + "；") if append and isinstance(old_text, str) else "") + result["instruction"]
    return value
