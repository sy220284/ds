"""Frame-local performance controls: shape and visual identity live elsewhere."""
from __future__ import annotations

from typing import Any

from .core.scene_contract import FACE_MOTION_AXES as FACE_MOTION_AXES
from .local_facial_controls import LOCAL_STATES, local_value_problem, local_prompt_parts

FACE_MOTION_ALIASES = {
    "gaze_expression": ("眼神", "眼神状态", "目光质感", "眼神力度"),
    "eyelids": ("眼睑", "眼皮", "眨眼", "眼睑开合"),
    "brow_expression": ("动态眉", "眉肌", "眉毛动作"),
    "cheek_expression": ("脸颊", "面颊变化", "颊肌"),
    "mouth_expression": ("嘴角", "唇态", "嘴部状态", "嘴唇动态", "口部状态", "笑容", "笑意", "笑"),
    "jaw_expression": ("下颌张力", "下巴状态", "下颌放松"),
}
GAZE_ATTENTION = {"soft":"视线从容停在已确定的落点", "focused":"目光稳定聚焦于已有落点", "relaxed":"保留注视方向，目光放松而不刻意盯紧", "sharp":"眼神锐利、集中而有神"}
GAZE_PHASES = {"settled":"注视已经停稳", "noticing":"眼神停在刚捕捉到细节的一瞬", "releasing":"注意力由实转松"}
EYE_STATES = {"open":"眼睁开", "half_open":"眼睑半开", "closed":"眼睑闭合", "blinking":"眨眼瞬间"}
EYE_ASYMMETRY = {"left_higher":"人物自身左上睑略高于右侧", "right_higher":"人物自身右上睑略高于左侧", "unspecified":"一侧上睑略高，另一侧自然落下，不限定左右"}
MOUTH_STATES = {"closed":"嘴唇闭合", "pressed":"嘴唇轻抿", "parted":"嘴唇微启", "open":"嘴唇张开"}
# Broad composite emotions can mention smiling without asserting an aperture.
EXPRESSION_MOUTH_STATES = {**MOUTH_STATES, "smile":"带笑意"}
MOUTH_SMILES = {"none":"无笑意", "subtle":"浅笑", "clear":"明显笑意", "broad":"大幅笑意"}
MOUTH_PHASES = {"emerging":"笑意刚起", "held":"保持笑弧", "fading":"笑意正在回落"}
MOUTH_CORNERS = {"both":"双侧嘴角", "left":"主体左侧嘴角为主", "right":"主体右侧嘴角为主"}

_TYPED_KEYS = {
    "gaze_expression": {"attention", "phase", "description"},
    "eyelids": {"state", "description", "asymmetry"},
    "mouth_expression": {"state", "teeth_visible", "description", "smile_intensity", "smile_phase", "corner"},
}
_FACT_KEYS = {"lids", "mouth", "teeth_visible"}


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def face_value_problem(axis: str, value: Any) -> str | None:
    if axis in FACE_MOTION_AXES and isinstance(value, str):
        return None  # Legacy-friendly visible prose; do not infer hidden properties.
    if axis in LOCAL_STATES:
        return local_value_problem(axis,value)
    if axis == "gaze_expression":
        if not isinstance(value,dict) or not value or set(value)-_TYPED_KEYS[axis]:
            return "只声明眼神注意力、时相或可见描述；视线目标在 gaze 中声明。"
        for key,choices in (("attention",GAZE_ATTENTION),("phase",GAZE_PHASES)):
            if key in value and (not isinstance(value[key],str) or value[key] not in choices):
                return f"{key} 须为 {'、'.join(choices)}。"
        if "description" in value and not _text(value["description"]):
            return "description 须为非空的可见描述。"
        return None
    if axis in _TYPED_KEYS:
        if not isinstance(value, dict) or not value or set(value) - _TYPED_KEYS[axis]:
            return "须为可见描述，或只使用本维度声明的 state、description 等结构化键。"
        states = EYE_STATES if axis == "eyelids" else MOUTH_STATES
        if "state" not in value and not any(k in value for k in ("description", "teeth_visible", "smile_intensity", "smile_phase", "corner", "asymmetry")):
            return "请指定状态、可见描述或露齿情况。"
        if "state" in value and (not isinstance(value["state"], str) or value["state"] not in states):
            return f"state 须为 {'、'.join(states)}。"
        if axis == "eyelids" and "asymmetry" in value:
            if not isinstance(value["asymmetry"],str) or value["asymmetry"] not in EYE_ASYMMETRY:
                return "asymmetry 须为 left_higher、right_higher 或 unspecified。"
            if value.get("state") not in ("open","half_open"):
                return "不对称开合须明确睁开或半开；闭眼时不能声明两侧开度不同。"
        if axis == "mouth_expression":
            for key,choices in (("smile_intensity",MOUTH_SMILES),("smile_phase",MOUTH_PHASES),("corner",MOUTH_CORNERS)):
                if key in value and (not isinstance(value[key],str) or value[key] not in choices):
                    return f"{key} 须为 {'、'.join(choices)}。"
            if value.get("state") in ("closed","pressed") and value.get("teeth_visible") is True:
                return "闭合或轻抿双唇不能同时要求露齿。"
            if value.get("smile_intensity") == "none" and any(k in value for k in ("smile_phase","corner")):
                return "无笑意时不声明笑意相位或笑弧侧向。"
    elif axis in FACE_MOTION_AXES:
        return "请用一段清楚的可见描述。"
    elif axis == "expression" and isinstance(value, dict) and _FACT_KEYS & value.keys():
        for key, states in (("lids", EYE_STATES), ("mouth", EXPRESSION_MOUTH_STATES)):
            if key in value and (not isinstance(value[key], str) or value[key] not in states):
                return f"{key} 须为 {'、'.join(states)}。"
    else:
        return None
    if "teeth_visible" in value and type(value["teeth_visible"]) is not bool:
        return "teeth_visible 须为布尔值。"
    if "description" in value and not _text(value["description"]):
        return "description 须为非空的可见描述。"
    return None


def face_prompt_parts(axis: str, value: Any, source: str = "") -> tuple[list[str], dict] | None:
    """Translate typed facts, keep author's prose, and return unrelated legacy keys."""
    if not isinstance(value, dict):
        return None
    if axis in LOCAL_STATES:
        return local_prompt_parts(axis,value)
    if axis not in _TYPED_KEYS and not (axis == "expression" and (
        _FACT_KEYS & value.keys() or _text(value.get("description"))
    )):
        return None
    facts = dict(value)
    desc = facts.pop("description", None)
    pieces = [desc] if desc else []
    if axis == "gaze_expression":
        for key,labels in (("attention",GAZE_ATTENTION),("phase",GAZE_PHASES)):
            if key in facts:
                label=labels[facts.pop(key)]
                if key == "phase" and ((value.get("attention") in ("soft","focused") and value.get("phase")=="settled")
                            or (value.get("attention")=="relaxed" and value.get("phase")=="releasing")):
                    continue  # stock phrase already expresses this compatible phase
                if not desc or label not in desc:pieces.append(label)
        return pieces,facts
    keys = [("state", EYE_STATES if axis == "eyelids" else MOUTH_STATES)] if axis in _TYPED_KEYS else [
        ("lids", EYE_STATES), ("mouth", EXPRESSION_MOUTH_STATES),
    ]
    for key, labels in keys:
        if key in facts:
            state = labels[facts.pop(key)]
            if not desc or state not in desc:
                pieces.append(state)
    if axis=="eyelids" and "asymmetry" in facts:
        label=EYE_ASYMMETRY[facts.pop("asymmetry")]
        if not desc or label not in desc:pieces.append(label)
    if axis=="mouth_expression":
        for key,labels in (("smile_intensity",MOUTH_SMILES),("smile_phase",MOUTH_PHASES),("corner",MOUTH_CORNERS)):
            if key in facts:
                label=labels[facts.pop(key)]
                if not desc or label not in desc:pieces.append(label)
    if "teeth_visible" in facts:
        phrase = "可见牙齿" if facts.pop("teeth_visible") else "不露齿"
        if not desc or phrase not in desc:
            pieces.append(phrase)
    return pieces, facts

# Whole, registered methods own the same canonical mouth axis as assets.
# Aperture is independent of smile strength and visible teeth.
_MOUTH_METHOD_STATES = {
    'atl-22-4c3aa88c57a1': ('open','broad',True),
    'atl-22-6b0575d7e1d3': ('closed','subtle',False),
    'atl-22-7d426d13f623': ('parted','subtle',False),
    'atl-22-db2dfb383f33': ('parted','subtle',True),
    'atl-22-ec84764dcea0': ('pressed','subtle',False),
    'atl-22-f19818213657': ('closed','subtle',False),
}


def method_mouth_value(result: dict) -> dict | None:
    """Return precise canonical state only from an exact registered render."""
    identity=result.get('id')
    if identity not in _MOUTH_METHOD_STATES:return None
    from .methods import render_method
    from .core.domain_errors import OperationError
    replay=render_method(identity,result.get('parameters'))
    if any(replay.get(k)!=result.get(k) for k in ('target','parameters','instruction','writes')):
        raise OperationError('method_mouth_contract','嘴部控制必须来自完整的已登记手法实例。')
    state,intensity,teeth=_MOUTH_METHOD_STATES[identity]
    params=result['parameters']
    value={'description':result['instruction'],'state':state,'teeth_visible':teeth,'smile_intensity':intensity}
    if identity=='atl-22-db2dfb383f33' and params.get('breadth')=='两侧展开明显，但口形仍浅':value['smile_intensity']='clear'
    if identity in ('atl-22-4c3aa88c57a1','atl-22-6b0575d7e1d3','atl-22-7d426d13f623','atl-22-db2dfb383f33'):value['corner']='both'
    if identity=='atl-22-f19818213657':value['corner']='left' if params.get('side')=='人物自身左侧嘴角' else 'right'
    return value


def without_covered_mouth_facts(expression: Any, mouth: Any) -> Any:
    """Only drop repeated typed facts from model projection, never prose."""
    if not isinstance(expression,dict) or not isinstance(mouth,dict):return expression
    result=dict(expression)
    old=expression.get('mouth')
    if (isinstance(old,str) and (old==mouth.get('state') or
            (old=='smile' and mouth.get('smile_intensity') in ('subtle','clear','broad')))):
        result.pop('mouth',None)
    if type(expression.get('teeth_visible')) is bool and expression.get('teeth_visible') is mouth.get('teeth_visible'):
        result.pop('teeth_visible',None)
    return result
