"""Report authored facial performance separately from geometry and identity."""

from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
from importlib import resources
import json
import re
import unicodedata
from typing import Any

from .coherence import _clauses, _descriptions
from .facial_controls import EYE_STATES, FACE_MOTION_AXES, MOUTH_STATES, EXPRESSION_MOUTH_STATES

__all__ = ["audit_facial_performance"]

_ACTIVE = {"specified", "inherited", "variable"}
_SUBJECT = re.compile(r"(?:subjects\.([a-z0-9][a-z0-9_-]{0,47})|character)\.([a-z_]+)")
_EXPRESSION = "expression"
_AXES = (*FACE_MOTION_AXES, _EXPRESSION)
_EYE_FACT = {
    **{label: state for state, label in EYE_STATES.items()},
    "睁眼": "open", "闭眼": "closed", "半开": "half_open",
}
_MOUTH_FACT = {label: state for state, label in MOUTH_STATES.items()}
_SMILE_SYNONYMS = {
    "浅笑": "浅笑", "微笑": "浅笑",
    "闭唇浅笑": "闭唇浅笑", "闭唇微笑": "闭唇浅笑",
}
_FACT_AXIS = {"asymmetry":"eyelids","attention":"gaze_expression","phase":"gaze_expression","lids": "eyelids", "mouth": "mouth_expression", "teeth_visible": "mouth_expression", "smile_intensity":"mouth_expression", "smile_phase":"mouth_expression", "corner":"mouth_expression"}
from .local_facial_controls import LOCAL_STATES as _LOCAL_STATES, local_value_problem
_FACT_AXIS.update({f"{axis}:{key}":axis for axis in _LOCAL_STATES
                   for key in ("state","side","intensity","phase")})
_EYE_AXES = {"gaze_expression", "eyelids"}
_FACE_TARGETS = {"face", "faces", "面部", "人物面部", "脸部", "五官", "面孔"}
_NEAR_EYE_TARGETS = {"near-eye", "近侧眼"}
_BACK = {"背影", "背面", "背后视角", "正后方背影", "背后观察视点", "rear", "rear_view", "back_view"}
_BACK_PRESENT = {
    "从主体背后观察，头肩与背部方向可读，正面五官不入画",
    "只看到背影", "仅保留背影", "从身后观察",
}
_FACE_EXCLUDED_PRESENT = {"面部不入画", "面部不得入画", "脸部不入画", "脸部不得入画", "正脸不入画", "五官不入画"}
_LONG = {"远景", "大远景", "极远景", "环境远景", "long", "long_shot", "extreme_long_shot"}
_PRIMARY_FACE_AXES = set(_AXES) | {"gaze", "iris_color", "face_shape", "face", "eye_shape"}


def _mapping(value: Any) -> dict:
    return value if type(value) is dict else {}


def _list(value: Any) -> list:
    return value if type(value) is list else []


def _text(value: Any) -> str:
    if type(value) is not str:
        return ""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return ""
    return unicodedata.normalize("NFC", value).strip().removesuffix("。").strip()


def _active(entry: Any) -> Any:
    status = _mapping(entry).get("status")
    return entry.get("value") if type(status) is str and status in _ACTIVE else None


@lru_cache(maxsize=1)
def _emotion_ids() -> frozenset[str]:
    """Source only opts in bundled composite assets; it is not facial evidence."""
    try:
        asset_file = resources.files("ds").joinpath("asset_data", "facial_expressions.json")
        value = json.loads(asset_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    return frozenset(item["id"] for item in value["assets"]
                     if item["id"].startswith("emotion-") and item["target"].endswith(".expression"))


def _face_facts(axis: str, raw: Any) -> dict:
    value = _mapping(raw)
    facts = {}
    if axis in ("eyelids", _EXPRESSION):
        name = value.get("state" if axis == "eyelids" else "lids")
        if type(name) is str and name in EYE_STATES:
            facts["lids"] = name
        elif axis == "eyelids" and (known := _EYE_FACT.get(_text(raw))):
            facts["lids"] = known
    if axis=="eyelids" and isinstance(value.get("asymmetry"),str):
        facts["asymmetry"]=value["asymmetry"]
    if axis in ("mouth_expression", _EXPRESSION):
        name = value.get("state" if axis == "mouth_expression" else "mouth")
        if type(name) is str and name in (MOUTH_STATES if axis == "mouth_expression" else EXPRESSION_MOUTH_STATES):
            facts["mouth"] = name
        elif axis == "mouth_expression" and (known := _MOUTH_FACT.get(_text(raw))):
            facts["mouth"] = known
        if type(value.get("teeth_visible")) is bool:
            facts["teeth_visible"] = value["teeth_visible"]
        if axis=="mouth_expression":
            for key in ("smile_intensity","smile_phase","corner"):
                if isinstance(value.get(key),str):facts[key]=value[key]
    if axis in _LOCAL_STATES and not local_value_problem(axis,raw):
        for key in ("state","side","intensity","phase"):
            if isinstance(value.get(key),str):
                facts[f"{axis}:{key}"]=value[key]
    if axis == "gaze_expression":
        for key in ("attention","phase"):
            if isinstance(value.get(key),str):facts[key]=value[key]
    return facts


def _feature(axis: str, entry: dict) -> dict | None:
    raw = _active(entry)
    facts = _face_facts(axis, raw)
    if axis == _EXPRESSION and not facts:
        source = _text(entry.get("source"))
        if not source.startswith("asset:emotion-") or source.removeprefix("asset:") not in _emotion_ids():
            return None
    raw_text = _text(raw) or _text(_mapping(raw).get("description"))
    if not raw_text and not facts:
        return None
    text = _SMILE_SYNONYMS.get(raw_text,raw_text) if axis in ("mouth_expression",_EXPRESSION) else raw_text
    # Known complete state prose and the matching typed declaration are equivalent.
    coded_text = (_EYE_FACT if axis == "eyelids" else _MOUTH_FACT if axis == "mouth_expression" else {})
    equivalent = "" if raw_text in coded_text and facts else text
    return {"text": raw_text, "normalized": equivalent, "facts": facts}


def _subject_cast(scene: dict, subject: str) -> str:
    production = _mapping(scene.get("production"))
    cast = _mapping(_mapping(production.get("cast")).get(subject))
    return _text(cast.get("id"))


def _faces(scene: dict) -> dict[str, dict]:
    subjects: dict[str, dict] = {}
    for path, entry in scene["fields"].items():
        match = _SUBJECT.fullmatch(path) if type(path) is str else None
        if match and match[2] in _AXES:
            actor = match[1] or "main"
            feature = _feature(match[2], _mapping(entry))
            if feature:
                axes = subjects.setdefault(actor,{})
                axes[match[2]] = feature
    return subjects


def _primary_face(fields: dict, subject: str) -> bool:
    focus = _mapping(_active(fields.get("focus")))
    primary = _text(focus.get("primary"))
    match = _SUBJECT.fullmatch(primary)
    if match and (match[1] or "main") == subject and match[2] in _PRIMARY_FACE_AXES:
        return True
    layout = _mapping(_active(fields.get("layout")))
    order = _list(layout.get("attention"))
    if not order:
        return False
    candidates = _FACE_TARGETS | _NEAR_EYE_TARGETS | {"iris", f"{subject}-face", f"{subject}-iris", f"{subject}-near-eye"}
    return any(_mapping(anchor).get("subject") == subject and _mapping(anchor).get("id") == order[0]
               and any(_mapping(anchor).get("id") == token for token in candidates)
               for anchor in _list(layout.get("anchors")))


def _warning(code: str, message: str, **details: Any) -> dict:
    return {"code": code, "message": message, **details}


def _visibility(scene: dict, subject: str, signature: dict) -> list[dict]:
    fields = scene["fields"]
    frame = _active(fields.get("framing"))
    frame_dict = _mapping(frame)
    shot = _text(frame_dict.get("shot")) or _text(frame_dict.get("scale")) or _text(frame)
    from .frame_visibility import _allowed, _lists, _scopes, _PARTS

    excluded = {_text(item) for item in _lists(frame_dict, "excluded")}
    owner = "character" if subject == "main" else "subjects."+subject
    scoped_face = {f"{subject}-face",f"subjects.{subject}.face",owner+".face"}
    scoped_eye = {f"{subject}-near-eye",f"subjects.{subject}.near_eye",owner+".near_eye"}
    axes = sorted(signature)
    scope = _mapping(_scopes(scene).get(subject))
    if scope.get("mode") == "offscreen":
        return [_warning("FACIAL_FACE_EXCLUDED", "人物已明确出画，保留的神态仅为作者规格，不能在本镜读到。",
                         subject=subject, axes=axes, path="framing.subject_visibility")]
    outside = []
    parts = scope.get("parts")
    included = scope.get("include_fields", [])
    # Audit may receive incomplete or invalid SceneSpecs; do not invent a
    # visibility warning from malformed scope or call the projector on it.
    if (scope.get("mode") == "partial" and type(parts) is list and parts
            and all(type(p) is str and p in _PARTS for p in parts)
            and type(included) is list and all(type(p) is str for p in included)):
        outside = sorted(signature.keys() - _allowed(scope))
        if outside == axes:
            return [_warning("FACIAL_FACE_EXCLUDED", "本镜可见范围不含这些已声明的神态，保留的神态仅为作者规格。",
                             subject=subject, axes=axes, path="framing.subject_visibility")]
    if excluded & (_FACE_TARGETS | scoped_face):
        return [_warning("FACIAL_FACE_EXCLUDED","规格明确将面部排除在画外；这些神态可能无法在这一镜读到。",
                         subject=subject,axes=axes,path="framing.excluded")]
    angle = _active(fields.get("camera.angle"))
    angle_dict = _mapping(angle)
    specified_back = next((path for path, value in (("framing",frame),("camera.angle",angle)) if any(
        _text(clause) in _BACK_PRESENT for text in _descriptions(value) for clause in _clauses(text)
    )), None)
    if shot in _BACK or specified_back or any(_text(value) in _BACK for value in (
        angle, angle_dict.get("horizontal"), angle_dict.get("view"), angle_dict.get("description"),
    )):
        return [_warning("FACIAL_BACK_VIEW","规格明确为背影或背面角度；面部神态应由其他可见细节或镜头承接。",
                         subject=subject,axes=axes,path="framing" if shot in _BACK else specified_back or "camera.angle")]
    if clause_path := next((path for path in ("framing","negative") if any(
        _text(clause) in _FACE_EXCLUDED_PRESENT
        for text in _descriptions(_active(fields.get(path))) for clause in _clauses(text)
    )),None):
        return [_warning("FACIAL_FACE_EXCLUDED","规格明确将面部排除在画外；这些神态可能无法在这一镜读到。",
                         subject=subject,axes=axes,path=clause_path)]
    out = []
    if outside:
        out.append(_warning("FACIAL_PARTIAL_SCOPE", "部分已声明神态超出本镜可见范围，仅作为作者规格保留。",
                            subject=subject, axes=outside, path="framing.subject_visibility"))
    eye_axes = sorted(_EYE_AXES & signature.keys())
    if _EXPRESSION in signature and "lids" in signature[_EXPRESSION]["facts"]:
        eye_axes.append(_EXPRESSION)
    if eye_axes and excluded & (_NEAR_EYE_TARGETS | scoped_eye):
        out.append(_warning("FACIAL_NEAR_EYE_EXCLUDED","规格明确将近侧眼排除在画外；检查远侧眼是否能表达这组变化。",
                            subject=subject,axes=eye_axes,path="framing.excluded"))
    if shot in _LONG and _primary_face(fields,subject):
        out.append(_warning("FACIAL_PRIMARY_FACE_IN_LONG_SHOT","远景把明确的面部细节设为第一焦点；建议核对主体占比或补近景。",
                            subject=subject,axes=axes,path="framing"))
    return out


def _facts(axes: dict) -> dict:
    explicit = defaultdict(set)
    for feature in axes.values():
        for key, value in feature["facts"].items():
            explicit[key].add(value)
    # Do not let a difference in contradictory/missing claims masquerade as a
    # positive result. SceneSpec validation reports those issues independently.
    return {key: next(iter(values)) for key,values in explicit.items() if len(values)==1}


def _visibly_distinct_fact(key: str, a: str | bool, b: str | bool) -> bool:
    if a == b:
        return False
    if key == "lids":
        # Blinking denotes a transition and may coincide with either endpoint
        # in one still. Its label alone does not prove a visibly distinct frame.
        return "blinking" not in (a,b)
    if key == "mouth":
        # A smile can coexist with open or closed lips; "closed" and "pressed"
        # overlap unless another fact distinguishes the two descriptions.
        return bool({a,b}&{"parted","open"}) and "smile" not in (a,b)
    if key == "asymmetry":
        return "unspecified" not in (a,b)
    if key in ("smile_phase","attention","phase") or key.endswith((":phase",":intensity")):
        # Qualitative amplitude or phase alone cannot establish different
        # still images. State/explicit side can distinguish authored geometry.
        return False
    if key.endswith(":side"):
        return "single" not in (a,b)
    if key == "smile_intensity":
        return bool({a,b}&{"none","broad"})
    return True  # Explicit visible-teeth boolean or corner-side declaration.


def _pair(left: dict, right: dict, subject: str, index: int, reason: str | None) -> dict:
    shared = sorted(left.keys() & right.keys())
    a, b = _facts(left), _facts(right)
    changed_facts = [key for key in sorted(a.keys() & b.keys()) if _visibly_distinct_fact(key,a[key],b[key])]
    confirmed = sorted({_FACT_AXIS[key] for key in changed_facts})
    different = [axis for axis in shared if left[axis] != right[axis]]
    extra_left = sorted(left.keys() - right.keys())
    extra_right = sorted(right.keys() - left.keys())
    equivalent = [axis for axis in different if (
        left[axis]["normalized"],left[axis]["facts"]) == (right[axis]["normalized"],right[axis]["facts"])]
    if confirmed:
        classification = "confirmed_change"
    elif not shared:
        classification = "insufficient_overlap"
    elif extra_left or extra_right:
        classification = "partial_signature"
    elif not different:
        classification = "same_signature"
    elif different == equivalent:
        classification = "equivalent_expression"
    else:
        classification = "unconfirmed_change"
    messages = {
        "same_signature": ("FACIAL_SIGNATURE_REPEATED", "相邻镜头的同一人物使用相同神态签名。"),
        "equivalent_expression": ("FACIAL_EQUIVALENT_DESCRIPTION", "相邻镜头仅更换同义写法，没有建立新的可见神态变化。"),
        "insufficient_overlap": ("FACIAL_OVERLAP_MISSING", "两镜没有可比的同一神态轴，不能以缺项判断神态已变化。"),
        "partial_signature": ("FACIAL_PARTIAL_COMPARISON", "两镜只覆盖部分相同神态轴，新增或缺失字段不等于可见变化。"),
        "unconfirmed_change": ("FACIAL_VARIATION_UNCONFIRMED", "文字不同，未写出可核对的结构化变化；建议明确眼睑、唇部或露齿差异。"),
    }
    return {"left":index,"right":index+1,"subject":subject,"classification":classification,
            "intent":"intentional_repeat" if reason is not None else "independent",
            **({"reason":reason} if reason is not None else {}),
            "shared_axes":shared,"left_only_axes":extra_left,"right_only_axes":extra_right,
            "equivalent_axes":equivalent,"different_authored_axes":different,
            "confirmed_changed_axes":confirmed,"changed_facts":changed_facts,
            "warnings":[_warning(*messages[classification])] if reason is None and classification in messages else []}


def audit_facial_performance(scenes: list[dict], variation: dict | None = None) -> dict | None:
    """Compare adjacent, explicitly authored performances; never score rendered pixels."""
    by_frame = [_faces(scene) for scene in scenes]
    if not any(by_frame):
        return None
    frames = []
    for index, (scene, subjects) in enumerate(zip(scenes,by_frame)):
        if subjects:
            frames.append({"index":index,"subjects":[{"subject":subject,
                                   "signature":{axis:{"text":feature["text"],"facts":feature["facts"]}
                                                for axis,feature in sorted(signature.items())}}
                                   for subject,signature in sorted(subjects.items())],
                           "warnings":[warning for subject,signature in sorted(subjects.items())
                                       for warning in _visibility(scene,subject,signature)]})
    repeats = {(record["left"],record["right"]):record["reason"]
               for record in (variation or {}).get("repeats",[])}
    pairs = []
    for index, (left,right) in enumerate(zip(by_frame,by_frame[1:])):
        for subject in sorted(left.keys() & right.keys()):
            a, b = (_subject_cast(scene,subject) for scene in scenes[index:index+2])
            if a and b and a != b:
                continue
            pairs.append(_pair(left[subject],right[subject],subject,index,repeats.get((index,index+1))))
    counts = Counter(pair["classification"] for pair in pairs)
    return {"version":1,"frames":frames,"pairs":pairs,
            "summary":{"observed_frames":len(frames),"compared_adjacent_subjects":len(pairs),
                       "classification_counts":dict(sorted(counts.items()))},
            "actual_image":"not_inspected",
            "scope":"仅比较相邻镜头中同一已声明主体的神态规格；新叶与综合神态独立于人物外形、画风、几何和成图验收。"}
