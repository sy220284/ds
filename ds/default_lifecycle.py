"""Transaction-only ownership and retirement of atlas composition defaults.

The policy identifies demonstrably incompatible values, not the renderer.
This module never applies new defaults and never edits the source scene.
"""
from __future__ import annotations

from collections.abc import Mapping
from .core.numeric import finite_number

SOURCE = "default:atlas-quality-v1"
_ACTIVE = {"specified", "inherited", "variable"}


def _object(value):
    return value if isinstance(value, Mapping) else {}


def _delivery(scene):
    return _object(_object(scene.get("production")).get("delivery"))


def _record(scene, path):
    return _object(_object(scene.get("fields")).get(path))


def _owned(record):
    return record.get("source") == SOURCE and record.get("status") in _ACTIVE


def replaceable_default(scene, path):
    """An atlas-owned active field without an explicit visual lock or fixed owner."""
    record = _record(scene, path)
    from .visual_director import BODY_DIAGONAL_SOURCE, BODY_DIAGONAL_ACTION
    if (path.endswith(".action") and record.get("source") == BODY_DIAGONAL_SOURCE
            and record.get("status") in _ACTIVE and record.get("value") == BODY_DIAGONAL_ACTION):
        from .visual_locks import field_lock_owner
        return field_lock_owner(scene, path) is None
    if not _owned(record):
        return False
    from .composition_policy import owned_default_value
    if not owned_default_value(path, record.get("value")):
        return False
    from .visual_locks import field_lock_owner
    return field_lock_owner(scene, path) is None


def replaceable_shot_composition(scene):
    """Only the exact generated composition associated with its auto frame.

    A source label alone is not proof: require exact registered output and
    its current figure position. A named automatic method additionally
    requires the paired auto layout. An author may add a visible anchor
    without claiming the generated composition; explicit composition
    revisions (even the same value) drop ownership.
    """
    import re
    from .visual_locks import field_lock_owner
    from .shot_language import automatic_method, shot_position
    row = _record(scene, "composition")
    layout = _record(scene, "layout")
    source = row.get("source")
    if (row.get("status") not in _ACTIVE or not isinstance(source, str)
            or not source.startswith("shot:") or field_lock_owner(scene, "composition")):
        return False
    value = row.get("value")
    if not isinstance(value, str):
        return False
    anchors = _object(layout.get("value")).get("anchors", [])
    if not isinstance(anchors, list):
        return False
    figure = next((a for a in anchors if isinstance(a, Mapping) and a.get("id") == "figure"), None)
    box = figure.get("box") if figure else None
    if (not isinstance(box, list) or len(box) != 4
            or not all(finite_number(n) and -1e-9 <= n <= 1 + 1e-9 for n in box)):
        return False
    x, _, w, _ = box
    cx = x + w / 2
    shot = source.removeprefix("shot:")
    if not re.fullmatch(r"(?:(?:portrait|environment|waist|threequarter|face|headshoulders|envfull|landmark|scale)-(?:left|center|right)|wide-left|center-low|high-right)", shot):
        return False
    if (layout.get("source") == source + ":auto"
            and value == automatic_method(scene["fields"], shot.split("-")[0], cx,goal=scene.get("goal"))):
        return True
    guides = _object(_object(layout.get("value")).get("controls")).get("geometry",[])
    paired_curve = isinstance(guides,list) and any(isinstance(r,Mapping) and r.get("kind")=="open_curve_pair" for r in guides)
    where = shot_position(shot, cx, paired_curve=shot=="high-right" and paired_curve)
    # Both generated forms are exact source-owned phrases: an author veto
    # may have withheld the previous automatic background separation.
    prefixes = ("人物位于"+where+"，轮廓与背景分离","人物位于"+where)
    # R3's landmark-first suffix is owned only when it exactly matches the
    # current reading order and shot-owned composition. A user may explicitly
    # add a true carrier (thereby claiming layout, not composition); the
    # current box and priority still witness the exact generated wording.
    # The earlier source/lock checks exclude author-claimed composition.
    layout_value=_object(layout.get("value"))
    if (box[3]<=.4 and isinstance(layout_value.get("attention",[]),list)
            and all(isinstance(a,Mapping) and isinstance(a.get("id"),str) and isinstance(a.get("label"),str)
                    for a in anchors)):
        from .frame_coordination import goal_primary_resolution
        from .shot_language import environment_line_detail
        known={a["id"]:a for a in anchors}
        _, unbound=goal_primary_resolution(scene.get("goal"),known)
        if any(value == prefix + environment_line_detail(layout_value,unbound_primary=bool(unbound)) for prefix in prefixes):
            return True
    suffix = r"(?:，(?:人物|视线)附近保留干净空间)?(?:。(?:背景亮斑避开(?:人物轮廓|脸部边缘)|按姿态轮廓留边，避免切断关节|用环境线条引向人物，脚底贴合地面|画面边缘避开关节))?(?:；头顶留少量空间，面部大小随半身取景自然变化)?"
    return any(re.fullmatch(re.escape(prefix) + suffix, value) is not None for prefix in prefixes)


def _same_value(left, right):
    # SceneSpec's JSON semantic equality avoids bool/int conflation.
    from .workflow import _value_key
    return _value_key(left, "atlas_default") == _value_key(right, "atlas_default")


def claim_field(scene, path):
    """An explicit same-value choice is still an author choice."""
    row = _record(scene, path)
    from .visual_director import BODY_DIAGONAL_SOURCE, BODY_DIAGONAL_ACTION
    if (row.get("source") == SOURCE or path.endswith(".action")
            and row.get("source") == BODY_DIAGONAL_SOURCE and row.get("value") == BODY_DIAGONAL_ACTION):
        row.pop("source", None)
        if row.get("status") == "inherited":
            row["status"] = "specified"


def _retire_unbound_auto_method(before, after, explicit):
    """An automatically chosen method is disposable only with exact ownership.

    Author-selected names (even identical text) and locked layouts/methods
    stay authoritative; an unresolved conflict must be reported by validation.
    """
    if "composition" in explicit or "layout" in explicit:
        return False
    from .shot_language import automatic_method, requires_carrier, method_for_frame
    from .visual_locks import field_lock_owner
    old = _record(before,"composition")
    new = _record(after,"composition")
    layout = _record(before,"layout")
    source = old.get("source","")
    name = old.get("value")
    if (not isinstance(source,str) or not source.startswith("shot:") or
            layout.get("source") != source+":auto" or old != new or not requires_carrier(name) or
            field_lock_owner(before,"composition") or field_lock_owner(after,"composition") or
            field_lock_owner(before,"layout") or field_lock_owner(after,"layout") or
            method_for_frame(after.get("fields",{}),goal=after.get("goal")) is not None):
        return False
    figure = next((a for a in _object(layout.get("value")).get("anchors",[]) if a.get("id")=="figure"),None)
    if not figure:
        return False
    x,_,w,_ = figure["box"]
    cx = x+w/2
    family = source.split(":")[1].split("-")[0]
    if automatic_method(before["fields"],family,cx,goal=before.get("goal")) != name:
        return False
    # Keep the same visual region; retire only the stale structural claim.
    position = "画面中轴" if abs(cx-.5)<.001 else "左侧" if cx<.5 else "右侧"
    after["fields"]["composition"] = {"status":"specified","value":f"人物位于{position}，轮廓与背景分离",
                                       "source":source+":retired-structure"}
    return True


def retire_auto_pitch(before,after,explicit_paths=()):
    """Withdraw only an exact generated stair pitch after a camera edit.

    A user-owned or locked orientation remains a binding independent control.
    This is used both by a transaction prefix and the final reconciler.
    """
    explicit=set(explicit_paths)
    from .visual_locks import field_lock_owner
    from .shot_semantics import STAIR_PORTRAIT_PITCH, STAIR_PORTRAIT_LEGACY_PITCH
    old=_record(before,"camera.orientation"); current=_record(after,"camera.orientation")
    if ("camera.orientation" in explicit or old.get("source")!="shot:high-right:auto"
            or current.get("source")!=old.get("source") or old.get("value") not in ({"pitch_deg":STAIR_PORTRAIT_PITCH},{"pitch_deg":STAIR_PORTRAIT_LEGACY_PITCH})
            or not _same_value(old.get("value"),current.get("value"))
            or field_lock_owner(before,"camera.orientation") or field_lock_owner(after,"camera.orientation")
            or _same_value(_record(before,"camera.angle").get("value"),_record(after,"camera.angle").get("value"))):
        return False
    after["fields"].pop("camera.orientation",None)
    return True


def _retire_body_diagonal(before, after, explicit):
    """A generated walking proposal is owned by its original composition/site.

    It is not an author edit; never remove a changed, claimed or locked action.
    The caller reflows its generated box after retiring the motion. If the
    author's method still has no carrier, strict validation requests a replan.
    """
    from .visual_director import BODY_DIAGONAL_SOURCE, BODY_DIAGONAL_ACTION, diagonal_body_plan
    from .visual_locks import field_lock_owner
    from .shot_language import structural_carrier
    fields = _object(after.get("fields"))
    dropped = {}
    for path, old in _object(before.get("fields")).items():
        current = _record(after, path)
        if (not path.endswith(".action") or path in explicit or
                old.get("source") != BODY_DIAGONAL_SOURCE or old.get("value") != BODY_DIAGONAL_ACTION
                or old.get("status") not in _ACTIVE or current.get("status") not in _ACTIVE
                or current.get("source") != BODY_DIAGONAL_SOURCE or current.get("value") != BODY_DIAGONAL_ACTION
                or field_lock_owner(before, path) or field_lock_owner(after, path)):
            continue
        name = _record(after, "composition").get("value")
        if (name != "对角线构图" or not _same_value(_record(before, "scene").get("value"), _record(after, "scene").get("value"))
                or structural_carrier(fields, name, goal=after.get("goal"))
                or diagonal_body_plan(after, propose=True) is None):
            fields.pop(path)
            dropped[path] = "director_body_diagonal_retired"
    return dropped


def reconcile_default_lifecycle(before, after, *, explicit_paths=(), explicit_delivery=False):
    """Retire only unchanged, unlocked atlas defaults in the final transaction.

    The after scene is a private, fully assembled copy. By comparing old and
    new ownership we never treat a simultaneous author edit as disposable.
    Return removed paths and the policy's concrete incompatibility reasons.
    """
    explicit = set(explicit_paths)
    retired_body = _retire_body_diagonal(before, after, explicit)
    from .portrait_motion import reflow_generated_pose
    reflow_generated_pose(before, after, explicit)
    retired_structure = _retire_unbound_auto_method(before,after,explicit)
    retired_pitch = retire_auto_pitch(before,after,explicit)
    for path in explicit:
        if replaceable_default(before, path):
            claim_field(after, path)
    delivery = _delivery(after)
    if explicit_delivery and delivery.get("source") == SOURCE:
        delivery.pop("source", None)
    fields = _object(after.get("fields"))
    old_fields = _object(before.get("fields"))
    # Fast and byte-compatible path for every pre-atlas specification.
    if not any(_owned(row) for row in fields.values() if isinstance(row, Mapping)) and delivery.get("source") != SOURCE:
        return {**retired_body, **({"composition":"scene_structure_retired"} if retired_structure else {}),**({"camera.orientation":"camera_angle_replaced"} if retired_pitch else {})}

    from .composition_policy import inapplicable_defaults

    incompatible = inapplicable_defaults(after)
    removed = {**retired_body, **({"composition":"scene_structure_retired"} if retired_structure else {}),**({"camera.orientation":"camera_angle_replaced"} if retired_pitch else {})}
    for path, reason in incompatible.items():
        if path.startswith("production.delivery."):
            continue
        old = _object(old_fields.get(path))
        record = _record(after, path)
        if (path not in explicit and _owned(old) and _owned(record)
                and _same_value(old.get("value"), record.get("value"))
                and replaceable_default(before, path) and replaceable_default(after, path)):
            fields.pop(path)
            removed[path] = reason

    old_delivery = _delivery(before)
    if not explicit_delivery and old_delivery.get("source") == delivery.get("source") == SOURCE:
        from .delivery_contract import owned_portrait_canvas
        size = {key: old_delivery.get(key) for key in ("width_px", "height_px")}
        owned_size = (("production.delivery.size", size),) if owned_portrait_canvas(*size.values()) else ()
        for path, expected in (("production.delivery.text", {"text": {"mode": "none"}}), *owned_size):
            keys = expected.keys()
            if (path in incompatible and all(key in old_delivery and key in delivery
                                             and _same_value(old_delivery[key], expected[key])
                                             and _same_value(delivery[key], expected[key])
                                             for key in keys)):
                for key in keys:
                    delivery.pop(key)
                removed[path] = incompatible[path]
        # The marker belongs only to our size/text decisions, never to other
        # count/quality/format/independent values. Do not delete their module.
        if not any(key in delivery for key in ("width_px", "height_px", "text")):
            delivery.pop("source", None)
    return removed


def has_atlas_shot_geometry(scene):
    """Any shot-generated frame is owned by its original canvas geometry."""
    layout = _record(scene, "layout")
    return layout.get("status") in _ACTIVE and str(layout.get("source", "")).startswith("shot:")


def require_atlas_reframe(before, after, explicit_paths=None):
    """A ratio edit cannot silently reinterpret an existing atlas shot's boxes.

    An explicit field edit supplies its authorized paths. In every entry
    point, only actually changed geometry counts, not a repeated declaration
    or a recipe that rewrites the identical normalized box.
    """
    if not has_atlas_shot_geometry(before):
        return
    if explicit_paths is None:
        paths = {path for path in ("aspect_ratio", "layout")
                 if not _same_value(_record(before,path).get("value"), _record(after,path).get("value"))}
    else:
        paths = set(explicit_paths)
    if "aspect_ratio" not in paths:
        return
    if "layout" in paths:
        def boxes(scene):
            anchors=_object(_record(scene,"layout").get("value")).get("anchors",[])
            if not isinstance(anchors,list):
                return []
            return sorted(tuple(box) for row in anchors if isinstance(row,Mapping)
                          and isinstance(box:=row.get("box"),list) and len(box)==4
                          and all(finite_number(n) and -1e-9 <= n <= 1 + 1e-9 for n in box))
        new_boxes=boxes(after)
        if new_boxes and new_boxes!=boxes(before):
            return
    old, new = _record(before, "aspect_ratio"), _record(after, "aspect_ratio")
    if old.get("status") not in _ACTIVE or new.get("status") not in _ACTIVE:
        return
    from .goal_claims import equivalent
    if not equivalent("aspect_ratio", old.get("value"), new.get("value")):
        from .workflow import WorkflowError
        raise WorkflowError("atlas_reframe_required",
                            "此画面含原画幅生成的构图框；请用 ds reframe --ratio NEW --plan 保留必保锚点，或明确同时修订 layout。",
                            "aspect_ratio", details={"next_action":"reframe", "related_path":"layout"})


def lifecycle_receipt(before, after):
    """Describe source-owned retirements and author adoptions without new scene state."""
    retired = []
    claimed = []
    old_fields = _object(before.get("fields"))
    new_fields = _object(after.get("fields"))
    for path, old in old_fields.items():
        if not isinstance(old, Mapping) or not _owned(old):
            continue
        new = _object(new_fields.get(path))
        if path not in new_fields and replaceable_default(before, path):
            retired.append(path)
        elif (new.get("source") != SOURCE and _same_value(old.get("value"), new.get("value"))
              and replaceable_default(before, path)):
            claimed.append(path)
    old_delivery, new_delivery = _delivery(before), _delivery(after)
    if old_delivery.get("source") == SOURCE:
        if "text" in old_delivery and "text" not in new_delivery:
            retired.append("production.delivery.text")
        if "width_px" in old_delivery and "height_px" in old_delivery and not (
                "width_px" in new_delivery or "height_px" in new_delivery):
            retired.append("production.delivery.size")
        if new_delivery.get("source") != SOURCE and all(
                _same_value(old_delivery.get(key), new_delivery.get(key))
                for key in ("width_px", "height_px", "text")):
            claimed.append("production.delivery")
    if not retired and not claimed:
        return {}
    from .composition_policy import inapplicable_defaults
    reasons = inapplicable_defaults(after) if retired else {}
    return {"retired": [{"path": path, "reason": reasons.get(path, "retired_source_default")}
                        for path in sorted(retired)],
            "claimed": sorted(claimed)}
