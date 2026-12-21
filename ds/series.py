"""Compare authored shot specifications, not generated images or semantics."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
import math
import re
import unicodedata
from typing import Any

__all__ = ["audit_series"]

_ACTIVE = {"specified", "inherited", "variable"}
_AXES = ("shot", "arrangement", "angle", "pose", "action", "layout")
_MAX_FRAMES = 100
_MAX_ANCHORS = 256
_EXACT_DELTA = .005
_MATERIAL_CENTER = .065
_MATERIAL_SIZE = .075
_MATERIAL_RELATIVE_SIZE = .30
_RELATIVE_MIN_DELTA = .02
_POSE = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.pose")
_SUBJECT_PATH = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.")
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")

_SHOT = {
    "scale": ("shot", "scale", "shot_size", "shot_scale", "distance_class", "size"),
    "visible": ("visible",),
    "excluded": ("excluded",),
    "crop": ("crop", "crop_boundaries", "cut"),
}
_ARRANGEMENT = {
    "pattern": ("arrangement", "pattern", "structure", "type", "layout"),
    "balance": ("balance", "symmetry", "bias"),
    "position": ("subject_positions", "positions", "position", "placement", "anchors"),
    "lines": ("leading_lines", "lines", "line_direction", "axis"),
}
_ANGLE = {
    "vertical": ("vertical", "height", "elevation"),
    "horizontal": ("horizontal", "azimuth", "azimuthal"),
    "pitch": ("pitch", "pitch_deg"),
    "yaw": ("yaw", "yaw_deg"),
    "roll": ("roll", "roll_deg", "tilt"),
    "view": ("view", "direction", "angle", "position"),
}
_POSE_KEYS = {
    "stance": ("stance", "body", "posture"),
    "action": ("action", "gesture", "movement"),
    "support": ("support", "weight", "weight_bearing", "weight_shift"),
    "orientation": ("orientation", "facing", "direction", "body_angle"),
    "head": ("head", "head_turn"),
    "hands": ("hands", "arms"),
    "left_hand": ("left_hand",),
    "right_hand": ("right_hand",),
    "legs": ("legs", "feet"),
}


@dataclass
class _Value:
    mode: str
    values: dict[str, Any] | str


def _normalize_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    folded = unicodedata.normalize("NFKC", value).casefold()
    out = []
    for index, char in enumerate(folded):
        numeric_neighbour = ((index and folded[index - 1].isdigit())
                             or (index + 1 < len(folded) and folded[index + 1].isdigit()))
        if char.isspace():
            continue
        if unicodedata.category(char).startswith("P") and not (char in "-+.:/" and numeric_neighbour):
            continue
        out.append(char)
    return "".join(out)


def _canonical(value: Any) -> Any:
    if isinstance(value, str):
        return _normalize_text(value) or None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            if math.isfinite(value):
                return value
        except OverflowError:
            pass
    if isinstance(value, list):
        cleaned = [_canonical(item) for item in value]
        return [item for item in cleaned if item is not None] or None
    if isinstance(value, dict):
        cleaned = {key: item for key, val in value.items()
                   if isinstance(key, str) and (item := _canonical(val)) is not None}
        return cleaned or None
    return None


def _select(raw: Any, keys: dict[str, tuple[str, ...]]) -> _Value | None:
    if isinstance(raw, dict):
        selected = {}
        for key, aliases in keys.items():
            for alias in aliases:
                if alias in raw and (value := _canonical(raw[alias])) is not None:
                    if key in {"visible", "excluded"} and isinstance(value, list) and all(
                        isinstance(item, str) for item in value
                    ):
                        value = sorted(set(value))
                    selected[key] = value
                    break
        if selected:
            return _Value("structured", selected)
        raw = raw.get("description")
    text = _normalize_text(raw)
    return _Value("text", text) if text else None


def _active(fields: dict, path: str) -> Any:
    entry = fields.get(path)
    if isinstance(entry, dict) and isinstance(entry.get("status"), str) and entry["status"] in _ACTIVE:
        return entry.get("value")
    return None


def _read_box(box: Any) -> tuple[float, float, float, float] | None:
    if not isinstance(box, list) or len(box) != 4 or not all(
        type(value) in (int, float) and 0 <= value <= 1 for value in box
    ):
        return None
    x, y, width, height = box
    if width <= 0 or height <= 0 or x + width > 1 + 1e-9 or y + height > 1 + 1e-9:
        return None
    return tuple(box)


def _geometry(data: Any) -> tuple[str, dict]:
    if data is None:
        return "absent", {}
    if not isinstance(data, dict) or not isinstance(data.get("anchors"), list) or len(data["anchors"]) > _MAX_ANCHORS:
        return "invalid", {}
    anchors = {}
    seen = set()
    for item in data["anchors"]:
        if not isinstance(item, dict):
            return "invalid", {}
        key, ident, layer = item.get("id"), item.get("subject"), item.get("layer")
        if (not isinstance(key, str) or not _ID.fullmatch(key) or key in seen
                or (ident is not None and (not isinstance(ident, str) or not _ID.fullmatch(ident)))
                or layer not in (None, "foreground", "midground", "background")
                or ("keep" in item and type(item["keep"]) is not bool)):
            return "invalid", {}
        seen.add(key)
        box = _read_box(item.get("box"))
        if box is None:
            return "invalid", {}
        if not ident and (layer == "background" or item.get("keep") is False):
            continue
        anchors[key] = {"box": box, "subject": ident, "role": _normalize_text(item.get("role")), "layer": layer}
    return ("authored" if anchors else "empty"), anchors


def _frame(scene: dict) -> dict:
    fields = scene["fields"]
    observed = {
        "shot": _select(_active(fields, "framing"), _SHOT),
        "arrangement": _select(_active(fields, "composition"), _ARRANGEMENT),
        "angle": _select(_active(fields, "camera.angle"), _ANGLE),
    }
    subject_ids = {match[1] for path in fields if isinstance(path, str)
                   and (match := _SUBJECT_PATH.match(path))}
    poses = {}
    actions = {}
    for path in fields:
        if not isinstance(path, str):
            continue
        match = _POSE.fullmatch(path)
        ident = match[1] if match else ("main" if path == "character.pose" else None)
        if ident is not None:
            subject_ids.add(ident)
            pose = _select(_active(fields, path), _POSE_KEYS)
            if pose is not None:
                poses[ident] = pose
        if path == "character.action" or (path.startswith("subjects.") and path.endswith(".action")):
            actor = "main" if path == "character.action" else path.split(".")[1]
            subject_ids.add(actor)
            detail = _select(_active(fields, path), {**_POSE_KEYS, "phase": ("phase","moment"),
                                                     "object": ("object","prop")})
            if detail is not None:
                actions[actor] = detail
    state, anchors = _geometry(_active(fields, "layout"))
    lens_mm = _canonical(_active(fields, "camera.lens_mm"))
    if type(lens_mm) not in (int, float) or lens_mm <= 0:
        lens_mm = None
    return {**observed, "poses": poses, "actions": actions, "subjects": subject_ids, "geometry": state, "anchors": anchors,
            "lens_mm": lens_mm}


def _compare_value(left: _Value | None, right: _Value | None) -> dict | None:
    if left is None or right is None or left.mode != right.mode:
        return None
    a, b = left.values, right.values
    if left.mode == "text":
        return {"method":"normalized_text", "result":"same" if a == b else "different", "left":a, "right":b}
    common = sorted(set(a) & set(b))
    if not common:
        return None
    changed = [key for key in common if a[key] != b[key]]
    return {"method":"structured", "result":"different" if changed else "same",
            "left":{key:a[key] for key in common}, "right":{key:b[key] for key in common},
            "matched_properties":common, "changed_properties":changed}


def _compare_poses(left: dict, right: dict, key: str = "poses") -> dict | None:
    comparisons = {}
    lp, rp = left[key], right[key]
    for ident in sorted(lp.keys() & rp.keys()):
        result = _compare_value(lp[ident], rp[ident])
        if result is not None:
            comparisons[ident] = result
    if not comparisons:
        return None
    methods = {entry["method"] for entry in comparisons.values()}
    complete = set(comparisons) == left["subjects"] == right["subjects"]
    return {"method":next(iter(methods)) if len(methods) == 1 else "mixed",
            "result":"different" if any(x["result"] == "different" for x in comparisons.values()) else "same",
            "complete":complete, "subjects":comparisons,
            "unmatched_subjects":sorted((left["subjects"] | right["subjects"]) - comparisons.keys())}


def _bind_anchors(left: dict, right: dict) -> list[tuple[str, str, str]]:
    matches = [(key,key,"anchor_id") for key in sorted(left.keys() & right.keys())]
    a_left, b_left = set(left) - set(right), set(right) - set(left)

    for criterion, identity in (
        ("subject", lambda anchor: anchor["subject"]),
        ("role_and_layer", lambda anchor: (anchor["role"],anchor["layer"]) if anchor["role"] else None),
    ):
        by_a, by_b = {}, {}
        for key in sorted(a_left):
            if (label := identity(left[key])) is not None:
                by_a.setdefault(label,[]).append(key)
        for key in sorted(b_left):
            if (label := identity(right[key])) is not None:
                by_b.setdefault(label,[]).append(key)
        for label in sorted(by_a.keys() & by_b.keys(), key=str):
            if len(by_a[label]) == len(by_b[label]) == 1:
                a, b = by_a[label][0], by_b[label][0]
                matches.append((a,b,criterion))
                a_left.remove(a)
                b_left.remove(b)
    return matches


def _compare_geometry(left: dict, right: dict) -> dict | None:
    if left["geometry"] != "authored" or right["geometry"] != "authored":
        return None
    a, b = left["anchors"], right["anchors"]
    matches = _bind_anchors(a,b)
    if not matches:
        return None
    evidence = []
    for lk, rk, bound_by in matches:
        p, q = a[lk], b[rk]
        x1, y1, w1, h1 = p["box"]
        x2, y2, w2, h2 = q["box"]
        center = math.hypot((x1 + w1/2) - (x2 + w2/2), (y1 + h1/2) - (y2 + h2/2))
        sizes = (abs(w2 - w1), abs(h2 - h1))
        size = max(sizes)
        relative_change = any(delta >= _RELATIVE_MIN_DELTA and delta/max(s1,s2) >= _MATERIAL_RELATIVE_SIZE
                              for delta,s1,s2 in zip(sizes,(w1,h1),(w2,h2)))
        moved_owner = p["subject"] is not None and q["subject"] is not None and p["subject"] != q["subject"]
        moved_layer = p["layer"] is not None and q["layer"] is not None and p["layer"] != q["layer"]
        material = center >= _MATERIAL_CENTER or size >= _MATERIAL_SIZE or relative_change or moved_owner or moved_layer
        result = "different" if material else ("near" if max(center,size) > _EXACT_DELTA else "same")
        evidence.append({"left_id":lk,"right_id":rk,"bound_by":bound_by,
                         "left_box":list(p["box"]), "right_box":list(q["box"]),
                         "center_delta":round(center,6),"size_delta":round(size,6),
                         "changed_subject":moved_owner,"changed_layer":moved_layer,"result":result})
    result = "different" if any(e["result"] == "different" for e in evidence) else (
        "near" if any(e["result"] == "near" for e in evidence) else "same")
    unmatched_a, unmatched_b = sorted(a.keys()-{m[0] for m in matches}), sorted(b.keys()-{m[1] for m in matches})
    return {"method":"normalized_geometry","result":result,"anchors":evidence,
            "complete":not unmatched_a and not unmatched_b,"unmatched_left":unmatched_a,"unmatched_right":unmatched_b}


def _pair(left: dict, right: dict, i: int, j: int) -> dict:
    evidence = []
    for axis in _AXES:
        if axis == "pose":
            comparison = _compare_poses(left,right)
        elif axis == "action":
            comparison = _compare_poses(left,right,"actions")
        elif axis == "layout":
            comparison = _compare_geometry(left,right)
        else:
            comparison = _compare_value(left[axis],right[axis])
        if comparison is not None:
            evidence.append({"dimension":axis, **comparison})
    compared = [item["dimension"] for item in evidence]
    changed = [item["dimension"] for item in evidence if item["result"] != "same"]
    substantial_changes = [item["dimension"] for item in evidence if item["result"] == "different"]
    observed_layout = next((item for item in evidence if item["dimension"] == "layout"), None)
    supplied_layouts = left["geometry"] != "absent" and right["geometry"] != "absent"
    invalid_geometry = "invalid" in (left["geometry"], right["geometry"])
    geometry_uncertain = invalid_geometry or (
        supplied_layouts and (observed_layout is None or not observed_layout["complete"]))
    pose_incomplete = bool((left["subjects"] or right["subjects"]) and (
        not any(item["dimension"] == "pose" and item["complete"] for item in evidence)))
    # Actions are optional; if present on only part of a pair, exact sameness is unknown.
    action_uncertain = bool(left["actions"] or right["actions"]) and (
        set(left["actions"]) != set(right["actions"])
        or not any(item["dimension"] == "action" for item in evidence)
    )
    decisive = any(item["result"] == "different" and (
        item["dimension"] == "layout" or (
            item["dimension"] in {"shot","arrangement","angle"} and item["method"] == "structured"))
        for item in evidence)
    sufficient = len(compared) >= 3 and ("arrangement" in compared or "layout" in compared)
    if decisive:
        kind, reason = "distinct", "material_structured_change"
    elif not sufficient or geometry_uncertain:
        kind, reason = "not_comparable", (
            "unmatched_or_invalid_geometry" if geometry_uncertain else "insufficient_shared_axes")
    elif len(substantial_changes) >= 2:
        kind, reason = "distinct", "multiple_observed_changes"
    elif pose_incomplete or action_uncertain:
        kind, reason = "not_comparable", ("incomplete_subject_poses" if pose_incomplete else "unmatched_subject_actions")
    elif changed:
        kind, reason = "near", "limited_observed_difference"
    else:
        kind, reason = "exact", "equal_comparable_descriptions"

    methods = {item["method"] for item in evidence}
    confidence = "insufficient" if kind == "not_comparable" else (
        "textual_heuristic" if methods == {"normalized_text"} else (
            "mixed" if "mixed" in methods or "normalized_text" in methods else "structured"))
    same = [item["dimension"] for item in evidence if item["result"] == "same"]
    priorities = ("arrangement","angle","shot","pose","action","layout")
    suggestions = [axis for axis in priorities if axis in same][:3] if kind in {"exact","near"} else []
    a_mm, b_mm = left["lens_mm"], right["lens_mm"]
    return {"left":i,"right":j,"kind":kind,"reason":reason,"confidence":confidence,
            "compared_dimensions":compared,"changed_dimensions":changed,
            "suggested_axes":suggestions,"evidence":evidence,
            "optics":{"left_lens_mm":a_mm,"right_lens_mm":b_mm,
                      "changed":None if a_mm is None or b_mm is None else a_mm != b_mm}}


def _error(code: str, message: str, **details: Any) -> dict:
    return {"ok":False,"error":{"code":code,"message":message,**details},
            "scenes":[],"pairs":[],"summary":{}}


def audit_series(scenes: Any) -> dict:
    """Audit a batch of SceneSpecs. Equality and difference describe author input only."""
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= _MAX_FRAMES:
        return _error("invalid_series", f"需要 1 到 {_MAX_FRAMES} 个 SceneSpec 组成的数组。", max_frames=_MAX_FRAMES)
    frames = []
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict) or not isinstance(scene.get("fields"), dict):
            return _error("invalid_scene", f"第 {index + 1} 帧需要含 fields 对象的 SceneSpec。", index=index)
        frames.append(_frame(scene))

    pairs = [_pair(frames[a],frames[b],a,b) for a,b in combinations(range(len(frames)),2)]
    counts = Counter(pair["kind"] for pair in pairs)
    summary = {"frames":len(frames),"total_pairs":len(pairs),
               **{key:counts[key] for key in ("exact","near","distinct","not_comparable")}}
    per_scene = []
    for index, frame in enumerate(frames):
        present = [axis for axis in _AXES if (
            (axis == "layout" and frame["geometry"] == "authored") or (axis == "pose" and frame["poses"]) or (axis == "action" and frame["actions"])
            or (axis in {"shot","arrangement","angle"} and frame[axis] is not None))]
        per_scene.append({"index":index,"present_dimensions":present,
                          "missing_dimensions":[axis for axis in _AXES if axis not in present],
                          "geometry":frame["geometry"],"subjects_with_poses":sorted(frame["poses"]),
                          "lens_mm":frame["lens_mm"]})
    return {"ok":True,"scenes":per_scene,"pairs":pairs,"summary":summary,
            "criteria":{"min_shared_axes":3,"near_center_cutoff":_MATERIAL_CENTER,
                        "material_box_size_delta":_MATERIAL_SIZE,"near_rounding_tolerance":_EXACT_DELTA,
                        "relative_material_box_size_delta":_MATERIAL_RELATIVE_SIZE,
                        "minimum_absolute_relative_delta":_RELATIVE_MIN_DELTA},
            "disclaimer":"仅比较已写下的镜头规格；文本匹配基于字面归一化，不判断语义或已经生成的画面。"}
