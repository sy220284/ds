"""Optional SceneSpec camera geometry for an ideal rectilinear thin lens.

References for the optical model:
- Edmund Optics, Understanding Focal Length and Field of View
  https://www.edmundoptics.com/knowledge-center/application-notes/imaging/understanding-focal-length-and-field-of-view/
- Stanford, Marc Levoy et al., Depth of Field
  https://graphics.stanford.edu/courses/cs178-14/applets/dof.html

No camera profile, sensor crop or image-generator optical model is inferred.
The declared sensor is the effective rectangular imaging area for the
reported field of view. The reported depth of field is geometric, not a
promise about pixels, diffraction, rendering, lens distortion or focus breathing.
"""

from __future__ import annotations

from .core.json_values import _nonempty_text as _text

import math
import re
from typing import Any

from .core.numeric import finite_number
from .shot_semantics import STAIR_PORTRAIT_ANGLE, STAIR_PORTRAIT_PAIR_ANGLE, STAIR_PORTRAIT_PITCH

__all__ = ["CAMERA_FIELDS", "camera_report", "camera_schema", "format_camera", "format_camera_field", "validate_camera"]

CAMERA_FIELDS = {
    "camera.equivalent_focal_mm": "全画幅等效焦距",
    "camera.sensor": "有效感光区域",
    "camera.focus_distance_m": "对焦距离",
    "camera.orientation": "机位旋转",
    "camera.circle_of_confusion_mm": "弥散圈",
}
_ACTIVE = ("specified", "inherited", "variable")
_NUMERIC_FIELDS = (
    "camera.lens_mm", "camera.equivalent_focal_mm", "camera.aperture", "camera.focus_distance_m", "camera.circle_of_confusion_mm",
)
_ORIENTATION_AXES = ("yaw_deg", "pitch_deg", "roll_deg")
_35MM_DIAGONAL = math.hypot(36, 24)
_COC_DIVISOR = 1500
_ASPECT = re.compile(r"([1-9][0-9]{0,5}):([1-9][0-9]{0,5})")
_UNSET = object()

# These are complete unambiguous direction declarations, not keywords to
# search for in descriptions, examples, comparisons or multi-shot notes.
_VERTICAL_INTENT = re.compile(
    r"(?:(?:(?:从|由)\s*(?P<site>[\w· -]{1,32}))?(?P<site_direction>正上方|正下方)\s*)?"
    r"(?:镜头\s*)?(?P<direction>垂直俯拍|垂直顶拍|垂直仰拍|垂直向下拍摄|垂直向上拍摄)"
    r"[。.!！]?"
)
_AMBIGUOUS_SITE = re.compile(r"不是|并非|而非|不要|避免|无需|非|除|或|如果|相对|基于|参考|假设|之前|之后")
_DOWNWARD_TERMS = {"垂直俯拍", "垂直顶拍", "垂直向下拍摄"}
_VERTICAL_TOLERANCE_DEG = 1
# Only complete, maintained generated-shot wording has direction evidence.
# Do not infer rotation from a camera's *position* or from arbitrary clauses.
_SHOT_PITCH_TERMS = {
    STAIR_PORTRAIT_ANGLE: f"俯拍{abs(STAIR_PORTRAIT_PITCH)}度",
    STAIR_PORTRAIT_PAIR_ANGLE: f"俯拍{abs(STAIR_PORTRAIT_PITCH)}度",
    "从远处略高的位置俯看": "俯拍",
    "低机位略向上仰拍": "仰拍",
    "高机位斜俯视，展开地面层次": "俯拍",
    "从人物斜前方较高一段楼梯中距明显斜俯拍，镜头向斜下方，人物与机位间保留连续阶面，避免贴脸或垂直顶拍": "俯拍",
}
_REGISTERED_PITCH = re.compile(
    r"(?P<modifier>低机位|高机位|轻微)?(?P<direction>俯拍|仰拍)"
    r"(?:\s*(?P<degrees>\d{1,2}(?:\.\d+)?)\s*(?:度|°))?"
)

# The maintained atlas rule commits to a vertical view independently of
# its roll/composition parameters. Match its exact provenance AND invariant
# wording, never an arbitrary sentence that happens to mention 90 degrees.
_VERTICAL_PRESET_SOURCE = "method:atl-03-948d90b1b3b0"
_VERTICAL_PRESET_LEAD = "光轴直指地面（约 90° 俯视），相机绕光轴旋转 "

_ASSUMPTIONS = (
    "理想直线投影、薄透镜几何；鱼眼、变形镜头等不能据此计算真实视角。",
    "视场按明确给出的有效感光宽高计算；不按输出画幅自动假设裁切。",
    "景深是按所选弥散圈估计的可接受清晰范围；默认用有效感光对角线/1500，不是固定物理常量。",
    "景深按从薄透镜主平面测量的距离计算，不计衍射、像差、呼吸、计算摄影或生成模型误差；近摄需另行校准。",
    "俯仰以水平视线为零，向上为正；偏航和横滚按作者设定的机位参考方向，不推断绝对方位。",
)


def camera_schema() -> dict[str, Any]:
    """Machine-readable contract for the optional camera fields."""
    return {
        "fields": {
            "camera.equivalent_focal_mm": "positive equivalent view intention in mm; not physical focal length",
            "camera.sensor": {
                "width_mm": "positive number",
                "height_mm": "positive number",
                "name": "optional descriptive string; no dimensions inferred",
            },
            "camera.focus_distance_m": "positive number; thin-lens principal plane to focus plane",
            "camera.orientation": {
                key: {"finite": True, "unit": "deg", "optional": True}
                for key in _ORIENTATION_AXES
            },
            "camera.circle_of_confusion_mm": "optional positive override; otherwise use sensor diagonal/1500",
        },
        "orientation_min_axes": 1,
        "conventions": {
            "yaw_deg": "positive turns right",
            "pitch_deg": "0 is level; positive looks up, negative looks down",
            "roll_deg": "positive rotates camera clockwise looking through it",
        },
        "angle_consistency": {
            "vertical_down_deg": -90,
            "vertical_up_deg": 90,
            "tolerance_deg": _VERTICAL_TOLERANCE_DEG,
            "scope": "explicit single-view vertical language or the vertical top-down atlas preset, with active typed pitch",
        },
        "model": "rectilinear_thin_lens",
    }


def _issue(code: str, path: str, message: str) -> dict[str, str]:
    return {"severity": "error", "code": code, "path": path, "message": message}


def _value(fields: dict, path: str) -> Any:
    item = fields.get(path)
    return (
        item.get("value") if type(item) is dict and item.get("status") in _ACTIVE
        else _UNSET
    )


def _number(value: Any) -> bool:
    return finite_number(value)


def _positive(value: Any) -> bool:
    return _number(value) and value > 0


def _float_or_none(value: Any) -> float | None:
    if not _number(value):
        return None
    try:
        result = float(value)
    except OverflowError:
        return None
    return result if math.isfinite(result) else None


def _positive_float(value: Any) -> float | None:
    result = _float_or_none(value)
    return result if result is not None and result > 0 else None


def _unknown_keys(value: dict, known: set[str]) -> list[str]:
    return sorted(key for key in value if type(key) is str and key not in known)


def _sensor_issues(sensor: Any) -> list[dict[str, str]]:
    path = "camera.sensor"
    if type(sensor) is not dict or any(not _text(key) for key in sensor):
        return [_issue("OPTICS_INVALID_SENSOR", path, "有效感光区须为含 width_mm、height_mm 的对象。")]
    issues = [
        _issue("OPTICS_UNKNOWN_SENSOR_KEY", f"{path}.{key}", "未知的感光区属性。")
        for key in _unknown_keys(sensor, {"width_mm", "height_mm", "name"})
    ]
    for axis in ("width_mm", "height_mm"):
        if not _positive(sensor.get(axis)):
            issues.append(_issue("OPTICS_INVALID_DIMENSION", f"{path}.{axis}", "有效宽高须为大于零的有限毫米数值。"))
    if "name" in sensor and not _text(sensor["name"]):
        issues.append(_issue("OPTICS_INVALID_SENSOR_NAME", f"{path}.name", "感光区名称须为非空文字。"))
    return issues


def _orientation_issues(orientation: Any) -> list[dict[str, str]]:
    path = "camera.orientation"
    if type(orientation) is not dict or not orientation or any(not _text(key) for key in orientation):
        return [_issue("OPTICS_INVALID_ORIENTATION", path, "至少填写 yaw_deg、pitch_deg、roll_deg 中一个角度。")]
    issues = [
        _issue("OPTICS_UNKNOWN_ORIENTATION_AXIS", f"{path}.{key}", "未知的机位旋转轴。")
        for key in _unknown_keys(orientation, set(_ORIENTATION_AXES))
    ]
    for axis in _ORIENTATION_AXES:
        if axis in orientation:
            angle = orientation[axis]
            if not _number(angle):
                issues.append(_issue("OPTICS_ANGLE_RANGE", f"{path}.{axis}", "角度须为有限数值。旋转可超过一周。"))
    return issues


def _vertical_angle_entry(entry: Any) -> dict:
    """Read the exact scalar or explicit vertical component, never horizontal prose."""
    if not isinstance(entry, dict) or entry.get("status") not in _ACTIVE:
        return {}
    value = entry.get("value")
    if isinstance(value, dict):
        value = value.get("vertical")
    if not _text(value):
        return {}
    return {**entry, "value": value.strip()}


def _explicit_vertical_pitch(fields: dict) -> int | None:
    entry = _vertical_angle_entry(fields.get("camera.angle"))
    if not entry:
        return None
    text = entry["value"]
    match = _VERTICAL_INTENT.fullmatch(text)
    if match is not None:
        if _AMBIGUOUS_SITE.search(match["site"] or ""):
            return None
        down = match["direction"] in _DOWNWARD_TERMS
        location = match["site_direction"]
        if (down and location == "正下方") or (not down and location == "正上方"):
            return None
        return -90 if down else 90

    source = entry.get("source")
    if source == _VERTICAL_PRESET_SOURCE and text.startswith(_VERTICAL_PRESET_LEAD):
        return -90
    return None


def canonical_rotation(angle: float) -> float:
    """Equivalent signed single-turn rotation, without changing authored values."""
    return math.remainder(angle, 360.)


def pitch_elevation(angle: float) -> float:
    """Optical axis elevation; an authored pitch may pass through vertical."""
    turn = canonical_rotation(angle)
    return math.copysign(180 - abs(turn), turn) if abs(turn) > 90 else turn


def _angle_intent_issues(fields: dict, orientation: dict) -> list[dict[str, str]]:
    if "pitch_deg" not in orientation:
        return []
    expected = _explicit_vertical_pitch(fields)
    if expected is None:
        return []
    pitch = orientation["pitch_deg"]
    if abs(canonical_rotation(pitch - expected)) <= _VERTICAL_TOLERANCE_DEG:
        return []
    direction = "垂直俯拍" if expected < 0 else "垂直仰拍"
    return [_issue(
        "OPTICS_ANGLE_INTENT_CONFLICT",
        "camera.orientation.pitch_deg",
        f"机位文字明确要求{direction}，俯仰应接近 {expected:+d}°（容差 {_VERTICAL_TOLERANCE_DEG}°），"
        f"但目前填写 {pitch:g}°。请统一机位描述和俯仰，或删去未确定的俯仰值。",
    )]


def declared_pitch(entry: Any) -> tuple[str, float | None, str | None] | None:
    """Exact direction, magnitude and qualifier, or no rotational evidence.

    A positional label such as low/high camera alone is not a pitch.
    Both the goal comparison and numerical-pitch guard consume this same
    evidence; absent magnitude is not a numeric contradiction.
    """
    entry = _vertical_angle_entry(entry)
    if not entry:
        return None
    vertical = _explicit_vertical_pitch({"camera.angle": entry})
    if vertical is not None:
        return ("up" if vertical > 0 else "down"), float(abs(vertical)), None
    # The three maintained method renderers have explicit pitch semantics.
    # Do not search numerical fragments in unrelated author descriptions.
    source=entry.get("source")
    text=entry["value"]
    if source=="method:atl-03-2797b6b61a18" and (match:=re.fullmatch(
            r"从人物(?:斜前上方|左斜上方|右斜上方)往下看，俯角约 (\d{1,2})°；保留[^。]+与脚的位置关系，并留出轮廓空间让头肩与身体分开。",text)):
        return "down",float(match[1]),None
    if source=="method:atl-03-0ed64c1f4d1f" and (match:=re.fullmatch(
            r"把镜头放在距地面约 \d{1,3} cm、向上仰约 (\d{1,2})° 的位置，以[^。]+衬出身体外缘；[^。]+避免近端四肢夺走脸部重心。",text)):
        return "up",float(match[1]),None
    if source=="method:atl-03-e12a8d997102" and re.fullmatch(r"镜头光轴距人物眼睛高度约 -?\d+ cm（上为正），保持水平正拍；[^。]+。",text):
        return "level",0.,None
    from .goal_claims import control_value
    token = control_value("camera.angle", entry) or _SHOT_PITCH_TERMS.get(entry["value"])
    # A finite complete single-view phrase explicitly saying that the
    # optical axis is level, not merely that the camera is at eye height.
    from .shot_semantics import LEVEL_VIEW, camera_axes, camera_pitch
    if (axis := camera_axes(entry["value"])) is not None:
        return camera_pitch(entry["value"]) if not axis.conflict else None
    if re.fullmatch(LEVEL_VIEW, entry["value"]) or token == "平视" or re.fullmatch(
            r"(?:在(?:人物|主体)(?:左前侧|右前侧|正前方|左侧|右侧)|从(?:人物|主体)(?:左前侧|右前侧|正前方|左侧|右侧))平视[。.!！]?",
            entry["value"]):
        return "level", 0., None
    if token == "顶视":
        return "down", 90., None
    if isinstance(token, str) and (angle := _REGISTERED_PITCH.fullmatch(token)):
        return ("up" if angle["direction"] == "仰拍" else "down",
                float(angle["degrees"]) if angle["degrees"] is not None else None,
                angle["modifier"])
    return None


def numeric_pitch(fields: dict) -> float | None:
    """An active, valid numeric optical rotation; yaw and height are not pitch."""
    orientation = _value(fields, "camera.orientation")
    if not isinstance(orientation, dict) or "pitch_deg" not in orientation or _orientation_issues(orientation):
        return None
    return float(orientation["pitch_deg"])


def view_pitch(fields: dict) -> tuple[str, float | None, str | None] | None:
    """One view classification for textual and numeric authoring forms.

    A position, an unrelated rotation axis and an unknown orientation are
    not evidence of pitch. Incompatible declarations are left to validation,
    never used to drive a fallback composition or lighting proposal.
    """
    declared = declared_pitch(fields.get("camera.angle"))
    numeric = numeric_pitch(fields)
    if numeric is None:
        return declared
    if declared and explicit_pitch_conflict(fields, numeric):
        return None
    # Preserve a proved vertical/level classification within its existing
    # numeric tolerance instead of changing the creative view at the boundary.
    if declared and declared[1] in (0.,90.):
        return declared
    elevation = pitch_elevation(numeric)
    return ("up" if elevation > 0 else "down" if elevation < 0 else "level", abs(elevation), None)


def pitch_view_label(pitch: float) -> str:
    """A direction label only. No invented tripod height or shooting distance."""
    pitch = pitch_elevation(pitch)
    if pitch == 0:
        return "镜头保持水平"
    direction = "俯拍" if pitch < 0 else "仰拍"
    return "垂直"+direction if abs(pitch) == 90 else direction


def is_oblique_downward(fields: dict) -> bool:
    """Shared explicit downward-view evidence, independent of camera height and translation."""
    pitch = view_pitch(fields)
    return bool(pitch and pitch[0] == "down" and (pitch[1] is None or 0 < pitch[1] < 90))


def is_overhead(fields: dict) -> bool:
    """Only a declared vertical view, never a high camera position alone."""
    pitch = view_pitch(fields)
    return bool(pitch and pitch[:2] == ("down", 90.0))


def explicit_pitch_conflict(fields: dict, pitch: float) -> bool:
    """Does a proposed pitch contradict a complete registered angle declaration?"""
    evidence = declared_pitch(fields.get("camera.angle"))
    if evidence is None:
        return False
    direction, degrees, modifier = evidence
    up = direction == "up"
    if degrees is not None:
        expected = degrees if up else -degrees
        return abs(canonical_rotation(pitch-expected)) > _VERTICAL_TOLERANCE_DEG
    elevation = pitch_elevation(pitch)
    # An explicitly oblique/slight view is not the categorical vertical view.
    # Do not impose arbitrary 15/89-degree aesthetic cutoffs.
    if modifier in ("轻微", "斜") and abs(elevation) == 90:
        return True
    return elevation <= 0 if up else elevation >= 0


def validate_camera(fields: Any) -> list[dict[str, str]]:
    """Check typed values plus explicit vertical declarations; do not guess from prose."""
    if type(fields) is not dict:
        return [_issue("OPTICS_INVALID_FIELDS", "fields", "相机参数需在 SceneSpec 的 fields 对象中填写。")]
    issues = [
        _issue("OPTICS_INVALID_NUMBER", path, "该相机参数须为大于零的有限数值。")
        for path in _NUMERIC_FIELDS
        if (value := _value(fields, path)) is not _UNSET and not _positive(value)
    ]
    from .shot_semantics import camera_axes
    angle = _vertical_angle_entry(fields.get("camera.angle"))
    if (axis := camera_axes(angle.get("value"))) is not None and axis.conflict:
        issues.append(_issue("OPTICS_ANGLE_INTENT_CONFLICT", "camera.angle", "明确俯仰强度或方向与角度数值冲突。"))
    sensor = _value(fields, "camera.sensor")
    if sensor is not _UNSET:
        issues.extend(_sensor_issues(sensor))
    orientation = _value(fields, "camera.orientation")
    if orientation is not _UNSET:
        orientation_issues = _orientation_issues(orientation)
        angle_issues = _angle_intent_issues(fields, orientation) if not orientation_issues else []
        if not orientation_issues and not angle_issues and "pitch_deg" in orientation and explicit_pitch_conflict(fields, orientation["pitch_deg"]):
            angle_issues = [_issue("OPTICS_ANGLE_INTENT_CONFLICT", "camera.orientation.pitch_deg",
                                   "明确机位与俯仰方向或角度数值冲突；请统一机位文字和俯仰角。")]
        issues.extend(orientation_issues or angle_issues)

    focal = _positive_float(_value(fields, "camera.lens_mm"))
    equivalent_intent = _positive_float(_value(fields, "camera.equivalent_focal_mm"))
    if focal is not None and equivalent_intent is not None:
        from .global_scene_controls import optical_estimate_blockers
        measured_sensor = _sensor_report(sensor)
        if measured_sensor is not None and "field_of_view" not in optical_estimate_blockers(fields):
            crop_factor = _positive_float(_35MM_DIAGONAL / measured_sensor["diagonal_mm"])
            actual_equivalent = _positive_float(focal * crop_factor) if crop_factor is not None else None
            if actual_equivalent is not None and not _equivalent_matches(actual_equivalent, equivalent_intent):
                issues.append(_issue(
                    "OPTICS_EQUIVALENT_FOCAL_CONFLICT", "camera.equivalent_focal_mm",
                    "声明的实际焦距和有效感光区域给出的等效视角与等效焦距意图不符；请统一两种参数，不会替换实际焦距。",
                ))
    distance = _positive_float(_value(fields, "camera.focus_distance_m"))
    if focal is not None and distance is not None and distance <= focal / 1000:
        issues.append(_issue(
            "OPTICS_FOCUS_INSIDE_FOCAL_LENGTH", "camera.focus_distance_m",
            "薄透镜的对焦物距须大于实际焦距（比较前已换算为米）。",
        ))
    return sorted(issues, key=lambda issue: (issue["path"], issue["code"]))


def _equivalent_matches(derived: float, intended: float) -> bool:
    # Standard catalog focal-length marks are integer equivalent millimetres.
    # Fractional author controls deserve a narrower comparison; no value is overwritten.
    tolerance = .5 if intended.is_integer() else .05
    return math.isclose(derived, intended, abs_tol=tolerance, rel_tol=0)


def _sensor_report(sensor: Any) -> dict | None:
    if sensor is _UNSET or _sensor_issues(sensor):
        return None
    width = _positive_float(sensor["width_mm"])
    height = _positive_float(sensor["height_mm"])
    if width is None or height is None:
        return None
    diagonal = _positive_float(math.hypot(width, height))
    if diagonal is None:
        return None
    result = {
        "width_mm": width, "height_mm": height, "diagonal_mm": diagonal,
        "aspect_ratio": _positive_float(width / height),
    }
    if "name" in sensor:
        result["name"] = sensor["name"]
    return result


def _depth_of_field(focal, aperture, focus_m, coc, coc_source, invalid_focus: bool) -> dict[str, Any]:
    missing = [key for key, value in (
        ("camera.lens_mm", focal), ("camera.aperture", aperture),
        ("camera.focus_distance_m", focus_m), ("camera.circle_of_confusion_mm", coc),
    ) if value is None]
    result = {
        "status": "unavailable", "near_m": None, "far_m": None, "hyperfocal_m": None,
        "circle_of_confusion_mm": coc, "circle_of_confusion_source": coc_source,
        "missing": missing, "reason": None,
    }
    if invalid_focus:
        result["reason"] = "focus_inside_focal_length"
        return result
    if missing:
        result["reason"] = "missing_or_invalid_input"
        return result

    # H = H0 + f, with H0 = f² / (N c). Sensor defocus criterion c gives:
    # R = (s - f) / H0, near = s / (1 + R), far = s / (1 - R) for R < 1.
    hyperfocal_base_mm = _positive_float((focal / aperture) * (focal / coc))
    focus_mm = _positive_float(focus_m * 1000)
    if hyperfocal_base_mm is None or focus_mm is None:
        result["reason"] = "outside_numeric_range"
        return result
    hyperfocal_m = _positive_float((hyperfocal_base_mm + focal) / 1000)
    relative = (focus_mm - focal) / hyperfocal_base_mm
    near = _positive_float(focus_m / (1 + relative))
    infinite_far = relative >= 1 or math.isclose(relative, 1.0, abs_tol=1e-12, rel_tol=1e-12)
    far = None if infinite_far else _positive_float(focus_m / (1 - relative))
    if hyperfocal_m is None or near is None or (far is None and not infinite_far):
        result["reason"] = "outside_numeric_range"
        return result
    result.update(
        status="infinite_far" if infinite_far else "finite",
        near_m=near,
        far_m=far,
        hyperfocal_m=hyperfocal_m,
    )
    return result


def camera_report(fields: Any) -> dict[str, Any]:
    """Return JSON-safe optional estimates and their assumptions, without rendering pixels."""
    from .global_scene_controls import optical_estimate_blockers

    issues = validate_camera(fields)
    blockers = optical_estimate_blockers(fields)
    if type(fields) is not dict:
        fields = {}
    authored_sensor = _value(fields, "camera.sensor")
    sensor = _sensor_report(authored_sensor)
    focal = _positive_float(_value(fields, "camera.lens_mm"))
    equivalent_intent = _positive_float(_value(fields, "camera.equivalent_focal_mm"))
    aperture = _positive_float(_value(fields, "camera.aperture"))
    focus_m = _positive_float(_value(fields, "camera.focus_distance_m"))
    from .camera_intent import camera_control
    distance_control=camera_control(_value(fields,"camera.distance"))
    shooting_distance=(distance_control.canonical if distance_control and distance_control.path=="camera.distance"
                       and distance_control.valid else None)
    camera_angle=_value(fields,"camera.angle")
    placement_control=camera_control(camera_angle.get("horizontal")) if isinstance(camera_angle,dict) else None
    shooting_placement=(placement_control.canonical if placement_control and placement_control.axis=="camera.placement"
                        and placement_control.valid else None)
    authored_coc = _value(fields, "camera.circle_of_confusion_mm")
    coc = _positive_float(authored_coc)
    coc_source = "explicit" if coc is not None else None
    if authored_coc is _UNSET and sensor is not None:
        coc = _positive_float(sensor["diagonal_mm"] / _COC_DIVISOR)
        if coc is not None:
            coc_source = "sensor_diagonal/1500"
    authored_orientation = _value(fields, "camera.orientation")
    orientation = (
        {key: authored_orientation[key] for key in _ORIENTATION_AXES if key in authored_orientation}
        if authored_orientation is not _UNSET and not _orientation_issues(authored_orientation)
        else None
    )
    angle = crop = equivalent = estimated_actual = None
    estimate_source = None
    equivalence_status = "not_requested" if equivalent_intent is None else "unverified_sensor"
    notes: list[str] = []
    if authored_sensor is not _UNSET and sensor is None and not _sensor_issues(authored_sensor):
        notes.append("有效感光尺寸已声明，但对角线超出数值计算范围；不推断视角。")
    if "field_of_view" in blockers:
        notes.append(blockers["field_of_view"])
    if equivalent_intent is not None and "field_of_view" in blockers:
        equivalence_status = "nonrectilinear_view"
    if sensor is not None and "field_of_view" not in blockers:
        crop = _positive_float(_35MM_DIAGONAL / sensor["diagonal_mm"])
        if equivalent_intent is not None and crop is not None:
            estimated_actual = _positive_float(equivalent_intent / crop)
            if estimated_actual is not None:
                estimate_source = "equivalent_focal_and_declared_effective_sensor"
                if focal is None:
                    equivalence_status = "derived_estimate_only"
                else:
                    derived = _positive_float(focal * crop)
                    equivalence_status = ("consistent" if derived is not None and _equivalent_matches(derived, equivalent_intent)
                                          else "conflict")
    if equivalent_intent is not None:
        if equivalence_status == "unverified_sensor":
            notes.append("已声明全画幅等效视角意图；缺少有效感光区域，不能核对或推导实际焦距。")
        elif equivalence_status == "derived_estimate_only":
            notes.append("按已声明有效感光范围换算出实际焦距设计估计；该估计不是作者声明的镜头物理焦距，不据此承诺景深。")
    if sensor is not None and focal is not None and "field_of_view" not in blockers:
        angle = {
            name: 2 * math.degrees(math.atan2(sensor[axis] / 2, focal))
            for name, axis in (
                ("horizontal", "width_mm"), ("vertical", "height_mm"), ("diagonal", "diagonal_mm"),
            )
        }
        equivalent = _positive_float(focal * crop) if crop is not None else None
        notes.append(f"按有效感光范围估算，画面横向纳入约 {angle['horizontal']:.1f}°，纵向约 {angle['vertical']:.1f}°。")
    aspect = _value(fields, "aspect_ratio")
    matched_ratio = _ASPECT.fullmatch(aspect) if type(aspect) is str else None
    if sensor is not None and matched_ratio is not None and sensor["aspect_ratio"] is not None:
        authored_ratio = int(matched_ratio[1]) / int(matched_ratio[2])
        if not math.isclose(authored_ratio, sensor["aspect_ratio"], rel_tol=1e-6):
            notes.append(f"输出画幅 {aspect} 与感光范围比例不同；以上未按输出画幅自动裁切。")

    invalid_focus = any(row["code"] == "OPTICS_FOCUS_INSIDE_FOCAL_LENGTH" for row in issues)
    dof = _depth_of_field(focal, aperture, focus_m, coc, coc_source, invalid_focus)
    if "depth_of_field" in blockers:
        dof.update(status="unavailable", reason="nonstandard_projection_or_focus_plane",
                   near_m=None, far_m=None, hyperfocal_m=None)
        if blockers["depth_of_field"] not in notes:
            notes.append(blockers["depth_of_field"])
    if dof["status"] in ("finite", "infinite_far"):
        far = "无穷远" if dof["far_m"] is None else f"{dof['far_m']:.3g} 米"
        notes.append(
            f"对焦平面在 {focus_m:.3g} 米处；按所用清晰度标准，预计从 {dof['near_m']:.3g} 米到 {far} 内可接受清晰。"
        )
    return {
        "ok": not issues, "issues": issues,
        "model": "authored_special_optics" if blockers else "rectilinear_thin_lens",
        **({"estimate_blockers": blockers} if blockers else {}),
        "focal_length_mm": focal, "aperture_f_number": aperture, "focus_distance_m": focus_m,
        # An authored shooting-distance intention is not proof of an axial
        # focus plane, magnification, perspective, or an implied crop.
        **({"shooting_distance_intent":shooting_distance} if shooting_distance else {}),
        **({"shooting_placement_intent":shooting_placement} if shooting_placement else {}),
        "sensor": sensor, "orientation": orientation,
        "fov_deg": angle, "diagonal_crop_factor_35mm": crop, "focal_length_35mm_eq": equivalent,
        "equivalent_focal_intent_mm": equivalent_intent, "equivalence_status": equivalence_status,
        "estimated_actual_focal_length_mm": estimated_actual, "actual_focal_estimate_source": estimate_source,
        "depth_of_field": dof, "visual_notes": notes, "assumptions": list(_ASSUMPTIONS),
    }


def _number_text(value: int | float) -> str:
    """Keep explicit author precision in prompt text."""
    return str(value)


def format_camera_field(path: str, value: Any) -> str:
    """Describe an authored optional field; never invent missing-parameter values."""
    if path == "camera.sensor":
        if _sensor_issues(value):
            raise ValueError("有效感光区域无效")
        size = f"{_number_text(value['width_mm'])} × {_number_text(value['height_mm'])} mm"
        return f"{value['name']}（{size}）" if "name" in value else size
    if path == "camera.orientation":
        if _orientation_issues(value):
            raise ValueError("机位旋转无效")
        phrases = (
            ("yaw_deg", "偏航", "向右转", "向左转", "朝向正前方"),
            ("pitch_deg", "俯仰", "向上仰", "向下俯", "保持水平"),
            ("roll_deg", "横滚", "顺时针转", "逆时针转", "不旋转画框"),
        )
        result = []
        for key, label, positive, negative, zero in phrases:
            if key not in value:
                continue
            angle = value[key]
            description = (
                f"{positive if angle > 0 else negative} {_number_text(abs(angle))}°"
                if angle != 0
                else zero
            )
            if key == "pitch_deg" and abs(canonical_rotation(angle)) > 90:
                description += "（越过垂直方向，光轴朝向反侧）"
            result.append(f"{label}：{description}")
        return "；".join(result)
    if path in ("camera.equivalent_focal_mm", "camera.focus_distance_m", "camera.circle_of_confusion_mm"):
        if not _positive(value):
            raise ValueError("相机数值须大于零")
        unit = "米" if path == "camera.focus_distance_m" else "mm"
        return f"{_number_text(value)} {unit}"
    raise ValueError("不是可格式化的可选机位字段")


def format_camera(fields: dict) -> str:
    """Format only active optional authored camera fields for a prompt."""
    return "；".join(
        f"{label}：{format_camera_field(path, value)}"
        for path, label in CAMERA_FIELDS.items()
        if (value := _value(fields, path)) is not _UNSET
    )
