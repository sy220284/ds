"""Narrow checks for explicitly incompatible states of one actor in one frame.

No pose or facial state is inferred from mood, preferences, time sequences,
head orientation, camera distance or pixels. Only named authored facts and
short whole-value declarations are recognized.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import re
from typing import Any

from .explicit_visibility import _mouth_fact, _plain
from .relations import CAMERA_GAZE_TARGET

__all__ = ["validate_face_guards"]

_ACTIVE = ("specified", "inherited", "variable")
_ID = r"[a-z0-9][a-z0-9_-]{0,47}"
_SUBJECT_PATH = re.compile(rf"subjects\.({_ID})\.[a-z][a-z_0-9]*")
_TARGET = re.compile(rf"(object|subject):({_ID})")
_FACE_AXES = ("eyelids", "mouth_expression", "gaze", "expression", "gaze_expression")
_OFFSCREEN = {"offscreen:left", "offscreen:right", "offscreen:up", "offscreen:down"}
_CAMERA = {CAMERA_GAZE_TARGET, "镜头"}
_CAMERA_PROSE = {"看镜头", "看向镜头", "直视镜头", "凝视镜头", "注视镜头", "视线落在镜头", "目光直视镜头"}
_CLOSED_EYES = {
    "闭眼", "闭目", "闭着眼", "双眼闭合", "双眼完全闭合", "双眼闭上", "双眼紧闭", "眼睛紧闭",
    "闭眼微笑", "闭眼浅笑", "闭目微笑",
}
_CLOSED_LIPS = {"闭唇", "闭口", "抿嘴", "双唇轻抿", "嘴唇闭合"}
_VISIBLE_TEETH = {"露齿", "牙齿可见", "上齿可见", "张嘴笑露齿"}


def _object(value: Any) -> dict:
    return value if type(value) is dict else {}


def _active(entry: Any) -> Any:
    row = _object(entry)
    return row.get("value") if row.get("status") in _ACTIVE else None


def _subjects(fields: dict) -> dict[str, str]:
    names = {match[1]: f"subjects.{match[1]}" for path in fields
             if type(path) is str and (match := _SUBJECT_PATH.fullmatch(path))}
    if not names and any(f"character.{axis}" in fields for axis in (*_FACE_AXES, "appearance", "hair", "pose", "clothing")):
        names["main"] = "character"
    return names


def _actor_facts(
    fields: dict, prefix: str, gaze: Any, gaze_path: str,
) -> dict[str, set[str]]:
    facts: dict[str, set[str]] = defaultdict(set)

    def state(value: Any, key: str, path: str) -> None:
        if key == "lids":
            if value == "closed":
                facts["closed_eyes"].add(path)
                facts["typed_closed_eyes"].add(path)
            elif value in ("open", "half_open"):
                facts["typed_open_eyes"].add(path)
        elif key == "mouth":
            if value in ("closed", "pressed"):
                facts["closed_lips"].add(path)
                facts["typed_closed_lips"].add(path)
            elif value in ("parted", "open"):
                facts["typed_parted_lips"].add(path)
        elif key == "teeth_visible":
            if value is True:
                facts["visible_teeth"].add(path)
            elif value is False:
                facts["hidden_teeth"].add(path)

    for axis in _FACE_AXES:
        path = f"{prefix}.{axis}"
        value = _active(fields.get(path))
        if value is None:
            continue
        data = _object(value)
        if axis == "eyelids":
            state(data.get("state") if data else value, "lids", f"{path}.state" if data else path)
        elif axis == "mouth_expression":
            state(data.get("state") if data else value, "mouth", f"{path}.state" if data else path)
        elif axis == "gaze_expression" and data.get("attention") in ("soft","focused","relaxed","sharp"):
            facts["visible_attention"].add(f"{path}.attention")
        elif axis in ("gaze", "expression"):
            state(data.get("lids"), "lids", f"{path}.lids")
            state(data.get("mouth"), "mouth", f"{path}.mouth")
        if axis in ("mouth_expression", "expression"):
            state(data.get("teeth_visible"), "teeth_visible", f"{path}.teeth_visible")
        words = _plain(data.get("description") if data else value)
        source = f"{path}.description" if data else path
        if axis != "mouth_expression" and words in _CLOSED_EYES:
            facts["closed_eyes"].add(source)
        if axis in ("mouth_expression", "expression"):
            if words in _CLOSED_LIPS or _mouth_fact(words) == "closed":
                facts["closed_lips"].add(source)
            if words in _VISIBLE_TEETH or _mouth_fact(words) == "exposed":
                facts["visible_teeth"].add(source)
    for key in ("lids", "mouth"):
        state(_object(gaze).get(key), key, f"{gaze_path}.{key}")
    return facts


def _direct_targets(fields: dict, prefix: str, actor: str, gaze: Any, gaze_path: str,
                    subjects: dict[str, str], objects: dict, labels: Counter) -> set[str]:
    def exterior(value: Any) -> bool:
        if type(value) is not str or not value or value.strip() != value:
            return False
        if value in _CAMERA or value in _OFFSCREEN or value in subjects:
            return True
        if match := _TARGET.fullmatch(value):
            scope, ident = match.groups()
            return ident in (subjects if scope == "subject" else objects)
        # An exact, unique declared object label can stand in for that object.
        return labels[value] == 1

    local_path = f"{prefix}.gaze"
    local = _active(fields.get(local_path))
    found = set()
    if exterior(_object(local).get("target")):
        found.add(f"{local_path}.target")
    from .goal_claims import _gaze_literal
    if _plain(local) in _CAMERA | _CAMERA_PROSE | _OFFSCREEN or _gaze_literal(local) is not None:
        found.add(local_path)
    mapping = _object(_object(_active(fields.get("interaction"))).get("gaze_targets"))
    if exterior(mapping.get(actor)):
        found.add(f"interaction.gaze_targets.{actor}")
    if exterior(_object(gaze).get("target")):
        found.add(f"{gaze_path}.target")
    return found


def _issue(code: str, actor: str, primary: set[str], other: set[str], message: str) -> dict:
    path = min(primary)
    return {"severity":"error", "code":code, "path":path,
            "message": f"主体 {actor}：{message}",
            "related_paths": sorted((primary | other) - {path})}


def validate_face_guards(fields: Any, production: Any = None) -> list[dict]:
    """Reject an explicit conflicting gaze/eyelid or teeth/lip declaration.

    A blinking state or head/eye direction alone is not sustained closure or
    an authored visual target. The legacy expression/smile pair retains its
    original coherence diagnostic rather than raising a duplicate issue here.
    """
    fields = _object(fields)
    subjects = _subjects(fields)
    blocking = _object(_object(production).get("blocking"))
    actors = _object(blocking.get("actors"))
    objects = {key: row for key, row in _object(blocking.get("objects")).items()
               if type(key) is str and re.fullmatch(_ID, key) and type(row) is dict
               and row.get("kind") in ("prop", "support")
               and type(row.get("label")) is str and row["label"].strip()}
    labels = Counter(row["label"] for row in objects.values())
    issues = []
    for actor, prefix in sorted(subjects.items()):
        blocking_path = f"production.blocking.actors.{actor}.gaze"
        gaze = _object(actors.get(actor)).get("gaze")
        facts = _actor_facts(fields, prefix, gaze, blocking_path)
        from .expression_families import local_composite_conflicts
        for conflict in local_composite_conflicts(fields,prefix):
            path=prefix+"."+conflict["axis"]
            issues.append(_issue("FACE_LOCAL_COMPOSITE_CONFLICT",actor,{path},{prefix+".expression"},
                                 "综合神情与独立局部可见形态明确冲突，请统一状态。"))
        if facts["closed_eyes"] and (targets := _direct_targets(fields, prefix, actor, gaze, blocking_path, subjects, objects, labels)):
            issues.append(_issue("FACE_GAZE_EYELIDS_CONFLICT", actor, facts["closed_eyes"], targets,
                                 "同一画面声明双眼闭合，又明确注视外部目标；请统一眼睑与视线。"))
        if facts["closed_eyes"] and facts["visible_attention"]:
            issues.append(_issue("FACE_GAZE_ATTENTION_CONFLICT",actor,facts["closed_eyes"],facts["visible_attention"],
                                 "双眼闭合时不能呈现明确可见的眼神注意力。"))
        if facts["closed_eyes"] and facts["typed_open_eyes"]:
            issues.append(_issue("FACE_EYELIDS_STATE_CONFLICT", actor, facts["closed_eyes"], facts["typed_open_eyes"],
                                 "同一画面把眼睑同时设为闭合和打开或半开；请统一眼睑状态。"))
        if facts["closed_lips"] and facts["typed_parted_lips"]:
            issues.append(_issue("FACE_MOUTH_STATE_CONFLICT", actor, facts["closed_lips"], facts["typed_parted_lips"],
                                 "同一画面把嘴唇同时设为闭合或轻抿和微张；请统一嘴唇状态。"))
        if facts["hidden_teeth"] and facts["visible_teeth"]:
            issues.append(_issue("FACE_TEETH_VISIBILITY_CONFLICT", actor, facts["hidden_teeth"], facts["visible_teeth"],
                                 "同一画面把牙齿同时设为不可见和可见；请统一神态、笑容与嘴部状态。"))
        if facts["closed_lips"] and facts["visible_teeth"]:
            issues.append(_issue("FACE_MOUTH_EXPRESSION_CONFLICT", actor, facts["closed_lips"], facts["visible_teeth"],
                                 "同一画面声明双唇闭合，又明确露齿；请统一嘴部与表情。"))
    return sorted(issues, key=lambda row: (row["path"], row["code"]))
