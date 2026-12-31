"""Bounded author camera controls, shared by parsing, evidence and admission.

A named shooting distance is not an optical focus distance, and a lateral
camera translation is not yaw. Rotation is relative to the authored camera
reference; no absolute world azimuth, projection or crop is inferred.
"""
from dataclasses import dataclass
from math import isfinite
import re

from .typed_values import NUMBER_TOKEN, exact_number
from .core.numeric import finite_number

_METRIC = rf"(?P<approx>约|大约|大概)?\s*(?P<number>{NUMBER_TOKEN})\s*(?P<unit>厘米|cm|米|m)"
_LINK = r"\s*(?:为|是|[:：])?\s*"
_DISTANCE = re.compile(
    r"(?:(?:拍摄距离|机位距离)|(?:相机|机位)(?:距离|距|离)(?P<ref>人物|主体|她|他))"
    + _LINK + _METRIC, re.I)
_FOCUS = re.compile(r"(?:实际)?对焦距离" + _LINK + _METRIC, re.I)
_ROTATION = re.compile(
    r"(?:(?:相机|机位|镜头)(?:的)?)?(?P<axis>偏航(?:角)?|横滚(?:角)?)"
    + _LINK + rf"(?P<direction>向右(?:转)?|右转|向左(?:转)?|左转|顺时针(?:转)?|逆时针(?:转)?)?"
    rf"\s*(?P<sign>[+\-−])?(?P<number>{NUMBER_TOKEN})\s*(?:度|°)")
_ROLL_TILT = re.compile(r"(?:相机|镜头)(?:向)?(?P<direction>左|右)倾(?:斜)?\s*(?P<number>"+NUMBER_TOKEN+r")\s*(?:度|°)")
# Qualitative horizontal placement is a translation relative to an actual
# subject. It is NOT the camera's yaw, world azimuth, distance or focal plane.
_PLACEMENT_TERMS = {
    "左前方":"front_left", "右前方":"front_right", "正前方":"front", "前方":"front",
    "左侧":"left", "右侧":"right", "左后方":"rear_left", "右后方":"rear_right",
    "正后方":"rear", "后方":"rear",
}
_PLACEMENT_NAMES = {"front_left":"左前方","front_right":"右前方","front":"前方",
                    "left":"左侧","right":"右侧","rear_left":"左后方","rear_right":"右后方","rear":"后方"}
_PLACEMENT_ACTOR = r"(?:人物|主体|她|他)"
_PLACEMENT_DIRECTION = "(?:" + "|".join(_PLACEMENT_TERMS) + ")"
_PLACEMENT_LABEL = r"(?:(?:机位|相机位置|水平方位)[:：]\s*)?"
_PLACEMENT = re.compile(_PLACEMENT_LABEL + r"(?:相机|机位)(?:在|位于|置于|设在)"
    r"(?P<ref>" + _PLACEMENT_ACTOR + r")的?(?P<side>" + _PLACEMENT_DIRECTION + r")(?:位置)?")
_PLACEMENT_VIEW = re.compile(_PLACEMENT_LABEL + r"从(?P<ref>" + _PLACEMENT_ACTOR
    + r")的?(?P<side>" + _PLACEMENT_DIRECTION + r")拍摄")

_ORIENTATION_KEYS = {"camera.yaw": "yaw_deg", "camera.roll": "roll_deg"}


@dataclass(frozen=True)
class CameraControl:
    path: str
    axis: str
    number: float | None
    field_text: str | None = None
    reference: str | None = None
    approximate: bool = False
    placement: str | None = None

    @property
    def valid(self):
        return self.placement is not None if self.axis=="camera.placement" else self.number is not None

    @property
    def value(self):
        if not self.valid:
            return None
        if self.axis=="camera.placement":
            return {"horizontal":self.field_text}
        if self.path == "camera.orientation":
            return {_ORIENTATION_KEYS[self.axis]: self.number}
        return self.field_text if self.path == "camera.distance" else self.number

    @property
    def canonical(self):
        if self.axis=="camera.placement":
            return {"reference":"subject","side":self.placement}
        if self.path == "camera.distance":
            return {"distance_m":self.number,"reference":"subject" if self.reference else "unspecified",
                    **({"approximate":True} if self.approximate else {})}
        return self.number


def _meters(match):
    value = exact_number(match["number"])
    if value is None:
        return None
    if match["unit"].lower() in ("厘米", "cm"):
        value /= 100
    numeric = float(value)
    return numeric if numeric > 0 and isfinite(numeric) else None


def camera_control(text):
    """Recognize a complete, explicitly owned control (including invalid units/range)."""
    if not isinstance(text,str):
        return None
    if m := _PLACEMENT.fullmatch(text) or _PLACEMENT_VIEW.fullmatch(text):
        side=_PLACEMENT_TERMS[m["side"]]
        return CameraControl("camera.angle","camera.placement",None,
            "相机位于人物"+_PLACEMENT_NAMES[side],m["ref"],placement=side)
    if m := _DISTANCE.fullmatch(text):
        prefix = "相机距人物" if m["ref"] else "拍摄距离"
        rendered = prefix + ("约" if m["approx"] else "") + m["number"] + m["unit"]
        return CameraControl("camera.distance","camera.distance",_meters(m),
                             rendered,m["ref"],bool(m["approx"]))
    if m := _FOCUS.fullmatch(text):
        # A typed focus-plane distance is exact: an approximation is not a
        # license to silently create a precise optical estimate.
        return CameraControl("camera.focus_distance_m","camera.focus_distance_m",
                             None if m["approx"] else _meters(m))
    if m := _ROLL_TILT.fullmatch(text):
        exact = exact_number(m["number"])
        return CameraControl("camera.orientation","camera.roll",
            float(exact)*(1 if m["direction"]=="右" else -1) if exact is not None and exact<=180 else None)
    if m := _ROTATION.fullmatch(text):
        axis = "camera.yaw" if m["axis"].startswith("偏航") else "camera.roll"
        exact = exact_number(m["number"])
        direction, sign = m["direction"], m["sign"]
        directions = ({"向右":1,"向右转":1,"右转":1,"向左":-1,"向左转":-1,"左转":-1}
                      if axis == "camera.yaw" else
                      {"顺时针":1,"顺时针转":1,"逆时针":-1,"逆时针转":-1})
        number = None
        if exact is not None and exact <= 180:
            if direction:
                if direction in directions and not sign:
                    number = float(exact)*directions[direction]
            elif sign or exact == 0:
                number = float(exact)*(-1 if sign in ("-", "−") else 1)
        return CameraControl("camera.orientation",axis,number)
    return None


def camera_control_matches(control, value):
    """Re-read the current field, never accept the original prose alone."""
    if not control.valid:
        return False
    if control.axis=="camera.placement":
        current=camera_control(value.get("horizontal")) if isinstance(value,dict) else None
        return bool(current and current.axis==control.axis and current.valid
                    and current.canonical==control.canonical
                    and current.reference in ("人物","主体",control.reference))
    if control.path == "camera.distance":
        current = camera_control(value)
        return bool(current and current.path == control.path and current.valid
                    and current.number==control.number and current.approximate==control.approximate
                    # A more specific subject-bound distance proves the
                    # same generic camera distance, but not the reverse.
                    and (not control.reference or current.reference in ("人物","主体",control.reference)))
    if control.path == "camera.orientation":
        selected = value.get(_ORIENTATION_KEYS[control.axis]) if isinstance(value,dict) else None
    else:
        selected = value
    return finite_number(selected) and selected == control.number



def emitted_camera_literal(control, value):
    """Exact model-facing witness for an already matched author field."""
    if not camera_control_matches(control,value):
        return None
    if control.axis=="camera.placement":
        return value["horizontal"]
    if control.path=="camera.distance":
        return value
    if control.path=="camera.focus_distance_m":
        return f"对焦距离{value}米"
    from .optics import format_camera_field
    key=_ORIENTATION_KEYS[control.axis]
    return format_camera_field(control.path,{key:value[key]})


def camera_control_supported(axis, canonical):
    if axis=="camera.placement":
        return (isinstance(canonical,dict) and set(canonical)=={"reference","side"}
                and canonical["reference"]=="subject" and isinstance(canonical["side"],str)
                and canonical["side"] in _PLACEMENT_NAMES)
    if axis == "camera.distance":
        return (isinstance(canonical,dict)
                and set(canonical) in ({"distance_m","reference"},{"distance_m","reference","approximate"})
                and finite_number(canonical.get("distance_m")) and canonical["distance_m"] > 0
                and canonical.get("reference") in ("subject","unspecified")
                and canonical.get("approximate",True) is True)
    if axis == "camera.focus_distance_m":
        return finite_number(canonical) and canonical > 0
    return (axis in _ORIENTATION_KEYS and finite_number(canonical) and -180 <= canonical <= 180)
