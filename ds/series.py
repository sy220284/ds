"""Compare authored shot specifications, not generated images or semantics."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
import json
import math
import re
import unicodedata
from typing import Any

from .identity_contract import _compare_appearance_claims
from .layout import validate_layout
from .optics import validate_camera
from .spatial import spatial_anchor_ids

__all__ = ["audit_series"]

_ACTIVE = {"specified", "inherited", "variable"}
_AXES = ("shot", "arrangement", "angle", "orientation", "pose", "action", "layout")
_MAX_FRAMES = 100
_ASSESSMENTS = ("confirmed_distinct", "firm_duplicate", "potential_duplicate", "unconfirmed", "not_comparable")
_FIELD_PATH = re.compile(r"[a-z][a-z0-9_-]*(?:\.[a-z0-9_][a-z0-9_-]*)*")
_EXACT_DELTA = .005
_MATERIAL_CENTER = .065
_MATERIAL_SIZE = .075
_MATERIAL_RELATIVE_SIZE = .30
_RELATIVE_MIN_DELTA = .02
_POSE = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.pose")
_SUBJECT_PATH = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.")

_SHOT = {
    "scale": ("shot", "scale", "shot_size", "shot_scale", "distance_class", "size"),
    "visible": ("visible",),
    "excluded": ("excluded",),
    "subject_visibility": ("subject_visibility",),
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


def _geometry(data: Any) -> tuple[str, dict, dict]:
    if data is None:
        return "absent", {}, {}
    # Audit the same authored geometry that the compiler and reframe accept.
    # The caller may supply partial scene fields, so compare anchor ownership,
    # but do not require a subject body declaration at this standalone boundary.
    if validate_layout(data):
        return "invalid", {}, {}
    linked = spatial_anchor_ids(data)
    anchors = {}
    for item in data["anchors"]:
        key, ident, layer = item["id"], item.get("subject"), item.get("layer")
        if key not in linked and not ident and (layer == "background" or item.get("keep") is False):
            continue
        # The validator permits a floating-point epsilon at the image edge.
        box = tuple(min(1.0, max(0.0, coordinate)) for coordinate in item["box"])
        anchors[key] = {"box":box,"subject":ident,"role":_normalize_text(item["role"]),"layer":layer}
    topology = {"attention":tuple(data.get("attention", ())),"relations":tuple(data.get("relations", ()))}
    return ("authored" if anchors else "empty"), anchors, topology


def _properties(value: _Value | None) -> dict:
    if value is None:
        return {}
    return value.values if value.mode == "structured" else {"description": value.values}


def _arrangement(raw: Any, skeleton: dict | None) -> _Value | None:
    selected = _select(raw, _ARRANGEMENT)
    if skeleton != {}:
        return _Value("structured", {**_properties(selected), "skeleton": skeleton})
    return selected


def _frame(scene: dict) -> dict:
    fields = scene["fields"]
    composition = _active(fields, "composition")
    plan, skeleton = {}, {}
    if isinstance(composition, dict) and "plan" in composition:
        from .composition_plan import composition_evidence

        plan, skeleton = composition_evidence(scene)
    observed = {
        "shot": _select(_active(fields, "framing"), _SHOT),
        "arrangement": _arrangement(composition, skeleton),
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
    state, anchors, topology = _geometry(_active(fields, "layout"))
    if state == "authored":
        controls = _active(fields, "layout").get("controls")
        geometry = controls.get("geometry") if isinstance(controls, dict) else None
        if isinstance(geometry, list):
            topology["guides"] = [{k:v for k,v in row.items() if k != "id"}
                                  for row in geometry if isinstance(row, dict)]
        if isinstance(composition, dict) and "plan" in composition:
            topology["plan"] = plan
    lens_mm = _canonical(_active(fields, "camera.lens_mm"))
    if type(lens_mm) not in (int, float) or lens_mm <= 0:
        lens_mm = None
    equivalent_mm = _canonical(_active(fields, "camera.equivalent_focal_mm"))
    if type(equivalent_mm) not in (int, float) or equivalent_mm <= 0:
        equivalent_mm = None
    orientation = _active(fields, "camera.orientation")
    orientation_invalid = (orientation is not None
                           and bool(validate_camera({"camera.orientation": fields["camera.orientation"]})))
    return {**observed, "orientation": None if orientation_invalid else orientation,
            "orientation_invalid": orientation_invalid, "poses": poses, "actions": actions, "subjects": subject_ids, "geometry": state, "anchors": anchors,
            "topology":topology,"lens_mm":lens_mm,"equivalent_focal_mm":equivalent_mm}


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


def _remap_plan(value, mapping):
    """Rewrite only typed anchor identities of the comparison copy."""
    def token(raw):
        if isinstance(raw, list):
            return [token(item) for item in raw]
        if isinstance(raw, str) and raw.startswith("anchor:"):
            return "anchor:" + mapping.get(raw[7:], raw[7:])
        return raw

    def layer(row):
        return {**row,
                **({"scope": token(row["scope"])} if "scope" in row else {}),
                "bindings": {key: token(item) for key, item in row["bindings"].items()},
                "placements": sorted([{**item, "anchor": mapping.get(item["anchor"], item["anchor"])}
                                      for item in row["placements"]], key=lambda item: item["anchor"])}

    if value is None:
        return None
    if "layers" in value:
        intent = value.get("intent")
        if intent:
            intent = {**intent, "primary": token(intent["primary"]),
                      "supporting": token(intent.get("supporting", []))}
        return {**value, "layers": [layer(row) for row in value["layers"]], "intent": intent}
    return {token(scope): layer(row) for scope, row in value.items()}


def _compare_arrangement(left: _Value | None, right: _Value | None, mapping=None) -> dict | None:
    a, b = _properties(left), _properties(right)
    if "skeleton" not in a and "skeleton" not in b:
        return _compare_value(left, right)

    # Compare scopes directly. A missing plan, a new binding or a prose edit
    # prevents an exact match but cannot by itself establish new geometry.
    x, y = a.get("skeleton", {}), _remap_plan(b.get("skeleton", {}), mapping or {})
    row = _compare_value(_Value("structured", {**a, "skeleton": x}),
                         _Value("structured", {**b, "skeleton": y}))
    if x is None or y is None:
        if "skeleton" not in row["changed_properties"]:
            row["changed_properties"].append("skeleton")
    else:
        row["axis_changes"] = sorted(scope for scope in x.keys() & y.keys()
                                     if x[scope]["axis"] and y[scope]["axis"]
                                     and x[scope]["axis"] != y[scope]["axis"])
    changes = set(row["changed_properties"])
    if changes and changes <= {"skeleton", "description"} and not row.get("axis_changes"):
        row["result"] = "near"
    return row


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


def _compare_attention(left: tuple, right: tuple, a_to_b: dict, b_to_a: dict) -> dict | None:
    if not left and not right:
        return None
    known_first = bool(left and right and left[0] in a_to_b and right[0] in b_to_a)
    first_changed = known_first and a_to_b[left[0]] != right[0]
    missing = not left or not right or any(k not in a_to_b for k in left) or any(k not in b_to_a for k in right)
    mapped_right = tuple(b_to_a.get(key) for key in right)
    if first_changed:
        result = "different"
    elif missing or set(left) != set(mapped_right):
        result = "incomplete"
    else:
        result = "same" if left == mapped_right else "near"
    return {"left":list(left),"right":list(right),"first_focus_changed":first_changed,"result":result}


def _compare_spatial_relations(left: tuple, right: tuple, a_to_b: dict, b_to_a: dict) -> dict | None:
    if not left and not right:
        return None

    def edges(rules: tuple, rename: dict | None = None) -> set:
        values = set()
        for item in rules:
            kind, a, b = item["kind"], item["a"], item["b"]
            if rename is not None:
                a, b = rename[a], rename[b]
            if kind in {"no_overlap", "touch"}:
                a, b = sorted((a,b))
            values.add((kind,a,b))
        return values

    incomplete = (not left or not right or any(
        rule[key] not in translation
        for rules,translation in ((left,a_to_b),(right,b_to_a))
        for rule in rules for key in ("a","b")))
    if incomplete:
        result = "incomplete"
    else:
        # Relation declarations can differ with exactly the same boxes.
        # Report this as authored intent, not proof that the image changed.
        result = "same" if edges(left) == edges(right,b_to_a) else "near"
    return {"left":sorted(edges(left)),"right":sorted(edges(right)),"result":result}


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
    lt, rt = left["topology"], right["topology"]
    a_to_b, b_to_a = ({p:q for p,q,_ in matches},{q:p for p,q,_ in matches})
    attention = _compare_attention(lt["attention"],rt["attention"],a_to_b,b_to_a)
    relations = _compare_spatial_relations(lt["relations"],rt["relations"],a_to_b,b_to_a)
    topology_results = [item["result"] for item in (attention,relations) if item is not None]
    changes = [key for key in ("guides", "plan") if lt.get(key) != (
        _remap_plan(rt.get(key), b_to_a) if key == "plan" else rt.get(key))]
    if "plan" not in changes and any("plan" in t and t["plan"] is None for t in (lt, rt)):
        changes.append("plan")
    if changes:
        topology_results.append("near")
    results = [item["result"] for item in evidence] + topology_results
    result = "different" if "different" in results else "near" if "near" in results else "same"
    unmatched_a, unmatched_b = sorted(a.keys()-a_to_b.keys()), sorted(b.keys()-b_to_a.keys())
    return {"method":"normalized_geometry","result":result,"anchors":evidence,
            "complete":not unmatched_a and not unmatched_b,"unmatched_left":unmatched_a,"unmatched_right":unmatched_b,
            "topology_complete":"incomplete" not in topology_results,
            **({"changed_controls":changes} if changes else {}),
            **({"attention":attention} if attention is not None else {}),
            **({"relations":relations} if relations is not None else {})}


def _compare_orientation(a: dict | None, b: dict | None) -> dict | None:
    if a is None or b is None:
        return None
    shared = sorted(set(a) & set(b))
    if not shared:
        return None
    deltas = {}
    for key in shared:
        diff = abs(float(a[key]) - float(b[key]))
        deltas[key] = min(diff, 360.0 - diff) if key in {"yaw_deg", "roll_deg"} else diff
    return {"method": "relative_orientation", "result": "near" if any(deltas.values()) else "same",
            "delta_deg": deltas, "complete": set(a) == set(b)}


# These vocabularies recognize only conventional authored labels. A free-form
# string in a dict is still prose; JSON nesting cannot make it optical evidence.
_ENUMS = {
    ("shot","scale"):(
        ("大远景","极远景","extreme long shot"),("远景","long shot","wide shot"),
        ("全景","全身","全身镜头","full shot"),("中全景","膝上景","七分身","three_quarter","three-quarter","medium full shot"),
        ("中景","medium shot"),("中近景","medium close-up"),("近景","close shot"),
        ("特写","close-up"),("大特写","extreme close-up"),
    ),
    ("arrangement","pattern"):(
        ("并列","横向并列"),("居中","中心构图","正中"),("中心对称","对称"),
        ("对角线","斜线","对角线构图"),("三角","三角形","三角构图"),("倒三角",),
        ("环形","环形构图"),("放射","放射构图"),("框中框",),("s形",),("z形",),("c形",),("l形",),
    ),
    ("angle","vertical"):(
        ("平视","平拍","eye level"),("俯视","俯拍","高机位"),("仰视","仰拍","低机位"),
        ("垂直顶拍","垂直俯拍","顶拍"),("垂直仰拍",),
    ),
    ("angle","horizontal"):(
        ("正面","正脸","正向","frontal"),("侧面","正侧","profile"),("背面","背向"),
        ("左前","左前方"),("右前","右前方"),("左后","左后方"),("右后","右后方"),
    ),
    ("pose","stance"):(
        ("站姿","站立"),("坐姿","坐着"),("蹲姿","下蹲","蹲着"),
        ("跪姿","跪着"),("躺卧","躺姿"),("单腿站立",),
    ),
}
_KNOWN_ENUMS = {key:{_normalize_text(value):index for index,group in enumerate(groups) for value in group}
                for key,groups in _ENUMS.items()}


def _coded_property(axis: str, key: str, value: Any) -> Any:
    accepted = _KNOWN_ENUMS.get((axis,key))
    if accepted is None or not isinstance(value,str):
        return None
    if axis == "shot" and key == "scale":
        value = re.sub(r"^(?:双人|两人|单人|三人|四人|多人)","",value)
    return accepted.get(value)


def _grade_structured(axis: str, row: dict) -> tuple[bool, bool, bool]:
    """Return known structural evidence, observed change, unverified prose change."""
    method = row["method"]
    if method in {"normalized_geometry", "relative_orientation"}:
        return True, row["result"] != "same", False
    if "subjects" in row:
        details = [_grade_structured(axis, individual) for individual in row["subjects"].values()]
        return (any(detail[0] for detail in details),any(detail[1] for detail in details),
                any(detail[2] for detail in details))
    if method != "structured":
        return False, False, row["result"] != "same"
    known = changed = prose = False
    for key in row["matched_properties"]:
        if key == "skeleton":
            if row.get("axis_changes"):
                known = changed = True
            elif key in row["changed_properties"]:
                prose = True
            elif any(item["axis"] for item in row["left"][key].values()):
                known = True
            continue
        before, after = (_coded_property(axis,key,row[side][key]) for side in ("left","right"))
        if before is not None and after is not None:
            known = True
            changed |= before != after
        elif key in row["changed_properties"]:
            prose = True
    return known, changed, prose


def _assess(raw_kind: str, evidence: list[dict]) -> dict:
    structured, changed, prose = [], [], []
    decisive = False
    for row in evidence:
        axis = row["dimension"]
        known, verified_change, unverified_change = _grade_structured(axis,row)
        if known:
            structured.append(axis)
        if verified_change:
            changed.append(axis)
            decisive |= (axis == "layout" and row["result"] == "different") or axis in {"shot","arrangement","angle"}
        if unverified_change:
            prose.append(axis)
    if decisive:
        kind = "confirmed_distinct"
    elif raw_kind == "not_comparable":
        kind = "not_comparable"
    elif not changed and not prose and raw_kind == "exact" and len(structured) >= 3 and (
        "layout" in structured or "arrangement" in structured
    ):
        kind = "firm_duplicate"
    elif prose or raw_kind == "distinct":
        kind = "unconfirmed"
    else:
        kind = "potential_duplicate"
    return {"kind":kind,"structured_axes":structured,"structured_changed_axes":changed,"prose_changed_axes":prose}


def _pair(left: dict, right: dict, i: int, j: int) -> dict:
    evidence = []
    for axis in _AXES:
        if axis == "pose":
            comparison = _compare_poses(left,right)
        elif axis == "action":
            comparison = _compare_poses(left,right,"actions")
        elif axis == "layout":
            comparison = _compare_geometry(left,right)
        elif axis == "arrangement":
            mapping = {r:l for l,r,_ in _bind_anchors(left["anchors"], right["anchors"])}
            comparison = _compare_arrangement(left[axis], right[axis], mapping)
        elif axis == "orientation":
            comparison = _compare_orientation(left[axis], right[axis])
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
    topology_uncertain = observed_layout is not None and not observed_layout["topology_complete"]
    pose_incomplete = bool((left["subjects"] or right["subjects"]) and (
        not any(item["dimension"] == "pose" and item["complete"] for item in evidence)))
    # Actions are optional; if present on only part of a pair, exact sameness is unknown.
    declared_actions = set(left["actions"]) | set(right["actions"])
    action_evidence = next((item for item in evidence if item["dimension"] == "action"), None)
    action_uncertain = bool(declared_actions) and (
        set(left["actions"]) != set(right["actions"])
        or action_evidence is None or set(action_evidence["subjects"]) != declared_actions
    )
    orientation_match = next((item for item in evidence if item["dimension"] == "orientation"), None)
    orientation_uncertain = (left["orientation_invalid"] or right["orientation_invalid"]
                             or bool((left["orientation"] or right["orientation"]) and
                                     (orientation_match is None or not orientation_match["complete"])))
    decisive = any(item["result"] == "different" and (
        item["dimension"] == "layout" or (
            item["dimension"] in {"shot","arrangement","angle"} and item["method"] == "structured"))
        for item in evidence)
    sufficient = len([axis for axis in compared if axis != "orientation"]) >= 3 and ("arrangement" in compared or "layout" in compared)
    if decisive:
        kind, reason = "distinct", "material_structured_change"
    elif not sufficient or geometry_uncertain:
        kind, reason = "not_comparable", (
            "unmatched_or_invalid_geometry" if geometry_uncertain else "insufficient_shared_axes")
    elif len(substantial_changes) >= 2:
        kind, reason = "distinct", "multiple_observed_changes"
    elif topology_uncertain:
        kind, reason = "not_comparable", "incomplete_layout_intent"
    elif pose_incomplete or action_uncertain:
        kind, reason = "not_comparable", ("incomplete_subject_poses" if pose_incomplete else "unmatched_subject_actions")
    elif orientation_uncertain:
        kind, reason = "not_comparable", "incomplete_camera_orientation"
    elif changed:
        kind, reason = "near", "limited_observed_difference"
    else:
        kind, reason = "exact", "equal_comparable_descriptions"

    methods = {item["method"] for item in evidence}
    confidence = "insufficient" if kind == "not_comparable" else (
        "textual_heuristic" if methods == {"normalized_text"} else (
            "mixed" if "mixed" in methods or "normalized_text" in methods else "structured"))
    same = [item["dimension"] for item in evidence if item["result"] == "same"]
    priorities = ("arrangement","angle","shot","pose","action","layout","orientation")
    suggestions = [axis for axis in priorities if axis in same][:3] if kind in {"exact","near"} else []
    a_mm, b_mm = left["lens_mm"], right["lens_mm"]
    a_eq, b_eq = left["equivalent_focal_mm"], right["equivalent_focal_mm"]
    optics={"left_lens_mm":a_mm,"right_lens_mm":b_mm,
            "changed":None if a_mm is None or b_mm is None else a_mm != b_mm}
    if a_eq is not None or b_eq is not None:
        optics["equivalent_focal_intent"]={"left_mm":a_eq,"right_mm":b_eq,
            "changed":None if a_eq is None or b_eq is None else a_eq != b_eq}
    return {"left":i,"right":j,"kind":kind,"reason":reason,"confidence":confidence,
            "compared_dimensions":compared,"changed_dimensions":changed,
            "suggested_axes":suggestions,"evidence":evidence,"assessment":_assess(kind,evidence),
            "optics":optics}


def _error(code: str, message: str, **details: Any) -> dict:
    return {"ok":False,"error":{"code":code,"message":message,**details},
            "scenes":[],"pairs":[],"summary":{}}


def _stable_path(path: str) -> str:
    return "subjects.main." + path[len("character."):] if path.startswith("character.") else path


def _stable_index(fields: dict) -> dict:
    canonical = {}
    for path, record in fields.items():
        if isinstance(path,str):
            key = _stable_path(path)
            # An ambiguous pair of alias/concrete declarations cannot prove a match.
            canonical[key] = record if key not in canonical else None
    return canonical


def _same_value(left: Any, right: Any) -> bool:
    if isinstance(left,bool) or isinstance(right,bool):
        return type(left) is type(right) and left == right
    if type(left) is dict and type(right) is dict:
        return left.keys() == right.keys() and all(_same_value(left[key],right[key]) for key in left)
    if type(left) is list and type(right) is list:
        return len(left) == len(right) and all(_same_value(a,b) for a,b in zip(left,right))
    return left == right


def _baseline_rules(baseline: dict | None) -> tuple[dict, dict | None]:
    if baseline is None:
        return {}, None
    if type(baseline) is not dict or type(baseline.get("fields")) is not dict:
        return {}, _error("invalid_series_baseline","基准须为包含 fields 的场景规格。")
    known = _stable_index(baseline["fields"])
    rules = {}
    for path, record in baseline["fields"].items():
        if isinstance(path,str) and isinstance(record,dict) and record.get("locked") is True:
            key = _stable_path(path)
            if known[key] is None or record.get("status") not in ("specified","inherited") or "value" not in record:
                return {}, _error("invalid_series_baseline","基准锁定字段无效或重复。",path=key)
            rules[key] = {"value":record["value"],"locked_status":record["status"]}
    policy = baseline.get("coherence", {})
    if type(policy) is not dict or set(policy)-{"fixed"} or type(policy.get("fixed", {})) is not dict:
        return {}, _error("invalid_coherence","coherence 须为包含可选 fixed 路径映射的对象。")
    explicit = set()
    for raw, expected in policy.get("fixed", {}).items():
        if not isinstance(raw,str) or not _FIELD_PATH.fullmatch(raw):
            return {}, _error("invalid_coherence","固定值路径须使用 SceneSpec 点路径。")
        path = _stable_path(raw)
        try:
            json.dumps(expected,ensure_ascii=False,allow_nan=False).encode("utf-8")
        except (ValueError,TypeError,RecursionError):
            return {}, _error("invalid_coherence","固定值须为有限的 JSON 值。",path=path)
        if path in explicit:
            return {}, _error("invalid_coherence","同一固定路径不能重复声明。",path=path)
        explicit.add(path)
        if path in rules and not _same_value(rules[path]["value"],expected):
            return {}, _error("conflicting_fixed_baseline","显式固定值与基准已锁定的值冲突。",path=path)
        rules.setdefault(path, {"value":expected})
    return rules, None


def _continuity(scenes: list, rules: dict, baseline: dict | None) -> dict:
    violations = []
    checked = set(rules)
    for index, scene in enumerate(scenes):
        actual = _stable_index(scene["fields"])
        for path, rule in sorted(rules.items()):
            record = actual.get(path)
            codes = []
            if not isinstance(record,dict) or "value" not in record:
                codes.append("fixed_field_missing")
            else:
                if not _same_value(rule["value"],record["value"]):
                    codes.append("fixed_value_changed")
                if "locked_status" in rule:
                    if record.get("locked") is not True:
                        codes.append("baseline_lock_removed")
                    if record.get("status") != rule["locked_status"]:
                        codes.append("baseline_status_changed")
                elif record.get("status") not in _ACTIVE:
                    codes.append("fixed_field_inactive")
            violations.extend({"index":index,"frame":index+1,"path":path,"code":code} for code in codes)
        if baseline is not None:
            for check in _compare_appearance_claims(baseline, scene):
                path = _stable_path(check.path)
                if path in rules:
                    continue  # Exact locks and coherence.fixed retain their existing contract.
                checked.add(path)
                if check.change:
                    violations.append({
                        "index": index, "frame": index + 1, "path": path,
                        "code": f"protected_appearance_{check.change}",
                        "related_path": _stable_path(check.owner),
                    })
    return {"ok":not violations,"baseline_provided":baseline is not None,
            "checked_fields":sorted(checked),"violations":violations}


def audit_series(scenes: Any, baseline: dict | None = None, *, variation: dict | None = None) -> dict:
    """Compare authored specifications and independently check fixed baseline values."""
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= _MAX_FRAMES:
        return _error("invalid_series", f"需要 1 到 {_MAX_FRAMES} 个 SceneSpec 组成的数组。", max_frames=_MAX_FRAMES)
    frames = []
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict) or not isinstance(scene.get("fields"), dict):
            return _error("invalid_scene", f"第 {index + 1} 帧需要含 fields 对象的 SceneSpec。", index=index)
        frames.append(_frame(scene))

    if variation is not None:
        from .validation.scene_validation import validate_scene
        for index, scene in enumerate(scenes):
            if not validate_scene(scene)["ok"]:
                return _error("invalid_variation_scene", "变化预算复核需有效 SceneSpec。", index=index)
        from .series_variation import prepare_variation
        from .workflow import WorkflowError
        try:
            baseline = prepare_variation(baseline, variation, len(scenes))
        except WorkflowError as exc:
            return _error(exc.code, str(exc), path=exc.path)
    rules, error = _baseline_rules(baseline)
    if error is not None:
        return error
    continuity = _continuity(scenes,rules,baseline)
    pairs = [_pair(frames[a],frames[b],a,b) for a,b in combinations(range(len(frames)),2)]
    assessed = Counter(pair["assessment"]["kind"] for pair in pairs)
    counts = Counter(pair["kind"] for pair in pairs)
    summary = {"frames":len(frames),"total_pairs":len(pairs),
               **{key:counts[key] for key in ("exact","near","distinct","not_comparable")}}
    per_scene = []
    for index, frame in enumerate(frames):
        present = [axis for axis in _AXES if (
            (axis == "layout" and frame["geometry"] == "authored") or (axis == "pose" and frame["poses"]) or (axis == "action" and frame["actions"])
            or (axis in {"shot","arrangement","angle","orientation"} and frame[axis] is not None))]
        per_scene.append({"index":index,"present_dimensions":present,
                          "missing_dimensions":[axis for axis in _AXES if axis not in present],
                          "geometry":frame["geometry"],"subjects_with_poses":sorted(frame["poses"]),
                          "lens_mm":frame["lens_mm"],
                          **({"equivalent_focal_mm":frame["equivalent_focal_mm"]} if frame["equivalent_focal_mm"] is not None else {})})
    result = {"ok":continuity["ok"], "scope":"authored_specification_comparison",
            "scenes":per_scene,"pairs":pairs,"summary":summary,
            "continuity":continuity,"evidence_summary":{kind:assessed[kind] for kind in _ASSESSMENTS},
            "criteria":{"min_shared_axes":3,"near_center_cutoff":_MATERIAL_CENTER,
                        "material_box_size_delta":_MATERIAL_SIZE,"near_rounding_tolerance":_EXACT_DELTA,
                        "relative_material_box_size_delta":_MATERIAL_RELATIVE_SIZE,
                        "minimum_absolute_relative_delta":_RELATIVE_MIN_DELTA},
            "disclaimer":"仅比较已写下的镜头规格；文本匹配基于字面归一化，不判断语义或已经生成的画面。"}

    if variation is not None:
        from .series_variation import variation_report
        result["variation"] = variation_report(scenes, baseline, variation, pairs)
        result["ok"] = result["variation"]["ok"] and continuity["ok"]
    from .facial_audit import audit_facial_performance
    if report := audit_facial_performance(scenes, variation):
        result["facial_performance"] = report
    # The API and CLI share the same production/continuity success signal.
    from .production import production_series_audit
    production = production_series_audit(scenes, baseline)
    if production is not None:
        result["production"] = production
        result["ok"] = result["ok"] and production["ok"]
    return result
