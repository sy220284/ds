"""Bounded author clauses that veto an incompatible automatic visual value.

Not a general prose classifier. Unknown or represented conditions remain
unresolved; exact physical clauses retain their source slice.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from collections.abc import Sequence

from .author_facts import field_text, scoped_clauses
from .core.scene_contract import _SUBJECT_RE, _ALIAS_RE

_ACTOR = r"(?:(?:一位|这位|同一位)?(?:女生|女性|女子|人物|主体|她|男生|男性|男子|他)(?:的)?)?"
_NOT = r"(?:不要|禁止|避免|排除|不许|不得|别|勿|不)"
_MOUTH = r"(?:微张嘴|微张唇|嘴唇微张|唇部微张|微微张嘴)"
_MOUTH_EXCLUDED = re.compile(_ACTOR + _NOT + _MOUTH)
_HAIR_TIED = re.compile(_ACTOR + r"(?P<literal>扎起头发|扎头发|把头发扎起来|头发扎起来|头发扎起)")
_SPOTS = re.compile(r"(?:(?:画面|背景)(?:中|里)?)?" + _NOT +
                    r"(?:出现|添加|保留)?(?:任何|所有)?(?:背景)?(?:亮斑|光斑)(?:出现|入画)?")
_MOUTH_BARE = re.compile(_MOUTH)
_SPOTS_BARE = re.compile(r"(?:任何|所有)?(?:背景)?(?:亮斑|光斑)")
_CAMERA_VETOES = {
    "camera_down": r"(?:俯拍|俯视|俯看)",
    "camera_up": r"(?:仰拍|仰视)",
    "camera_high": r"高机位(?:俯拍|俯视)?",
    "camera_low": r"低机位(?:仰拍|仰视)?",
    "camera_top": r"(?:顶拍|顶视|垂直俯拍|垂直顶拍)",
}
_CAMERA_PROPOSALS = {**_CAMERA_VETOES,
    "camera_down": r"俯拍|俯视|俯看|顶拍|顶视",
    "camera_high": r"高机位|较高|略高|上方梯段|顶拍|顶视",
    "camera_low": r"低机位",
}


# Whole author clauses for the added frame-space relations. A general
# left/right negative-space request is not a measured contact with the
# frame; only explicit shoulder-to-frame contact is a hard geometric veto.
_FRAME_HEAD_BACKGROUND = (
    r"(?:让)?(?:头肩|头部|肩颈)(?:的)?后(?:面|方)?(?:有|保留)(?:连续)?背景"
    r"|(?:让)?(?:背景(?:结构|线条?|边线)|已有结构(?:边线|交接点))(?:避开|绕开)(?:头部|头肩|发顶|肩颈)"
)
_FRAME_TOP = r"(?:让)?(?:头顶|发顶)(?:上方)?(?:留白|留空|留边|留出(?:可辨)?空隙)"
_FRAME_SIDE = {
    side: rf"(?:让)?(?:{side}(?:侧|边)(?:肩(?:臂|部|线)?与画(?:面)?边(?:缘)?(?:之间)?)?)(?:留白|留空|留边|留出(?:可辨)?空隙)"
    for side in ("左", "右")
}
_FRAME_POSITIVE_OPPOSITES = {
    "frame_head_background": (r"(?:让)?(?:头肩|头部|肩颈)(?:的)?后(?:面|方)?(?:没有|无)(?:连续的?)?背景"
                              r"|(?:让)?(?:(?:头肩|头部)(?:的)?后(?:面|方)?)?背景(?:结构|线条?|边线)(?:穿过|横穿)(?:头部|头肩|肩颈)"),
    "frame_top_space": r"(?:让)?(?:头顶|发顶)(?:上方)?(?:紧贴画边|贴(?:近)?画边|(?:无|不)(?:留白|留空|留边))",
    "frame_left_space": r"(?:让)?左侧肩臂(?:紧贴|贴近|贴)画边",
    "frame_right_space": r"(?:让)?右侧肩臂(?:紧贴|贴近|贴)画边",
}


@dataclass(frozen=True)
class DefaultVeto:
    source: str
    text: str
    literal: str


def exact_default_vetoes(scene: Any, *, declared_prefixes: Sequence[str] | None = None) -> dict[str, DefaultVeto]:
    fields = scene.get("fields", {})
    prefixes = set(declared_prefixes) if declared_prefixes is not None else {p.rsplit(".",1)[0]+"." for p in fields if _SUBJECT_RE.fullmatch(p) or _ALIAS_RE.fullmatch(p)}
    result: dict[str, DefaultVeto] = {}
    for path, source in (("goal",scene.get("goal")),("negative",field_text(fields,"negative"))):
        negative = path == "negative"
        for _, clause, uncertain in scoped_clauses(source):
            if uncertain:
                continue
            text = clause.strip()
            if _SPOTS.fullmatch(text) or negative and _SPOTS_BARE.fullmatch(text):
                result["spots"] = DefaultVeto(path,text,text)
            for axis, pattern in _CAMERA_VETOES.items():
                if re.fullmatch(_NOT + r"(?:采用|使用)?" + pattern, text) or negative and re.fullmatch(pattern,text):
                    result[axis] = DefaultVeto(path,text,text)
            if len(prefixes) != 1:
                continue
            if _MOUTH_EXCLUDED.fullmatch(text) or negative and _MOUTH_BARE.fullmatch(text):
                result["expression"] = DefaultVeto(path,text,text)
            if not negative and (match := _HAIR_TIED.fullmatch(text)):
                result["hair"] = DefaultVeto(path,text,match["literal"])
    return result


def frame_clearance_vetoes(scene):
    """Global, whole-clause author directions about the actual frame."""
    fields = scene.get("fields", {})
    result = {}
    # Frame relations are global, not guessed actor actions. Accept only
    # whole current author clauses; generated composition/depth never
    # supply their own veto evidence.
    patterns = {
        "frame_head_background": _FRAME_HEAD_BACKGROUND,
        "frame_top_space": _FRAME_TOP,
        "frame_left_space": _FRAME_SIDE["左"],
        "frame_right_space": _FRAME_SIDE["右"],
    }
    sources = [("goal",scene.get("goal")),("negative",field_text(fields,"negative"))]
    for path in ("composition","framing","depth"):
        row = fields.get(path,{})
        if isinstance(row,dict) and not str(row.get("source","")).startswith(("shot:","default:","direction:")):
            sources.append((path,field_text(fields,path)))
    for path,text in sources:
        if not isinstance(text,str) or not re.search(r"头顶|发顶|头肩|头部|肩|留白|留空|留边|画边|画面边",text):
            continue
        for _,clause,uncertain in scoped_clauses(text):
            if uncertain:
                continue
            word=clause.strip()
            for axis,pattern in patterns.items():
                if (re.fullmatch(_NOT + "(?:" + pattern + ")",word)
                        or path=="negative" and re.fullmatch(pattern,word)
                        or path!="negative" and re.fullmatch(_FRAME_POSITIVE_OPPOSITES[axis],word)):
                    result[axis]=DefaultVeto(path,word,word)
    return result


def _frame_layout_conflicts(scene,vetoes):
    if not ({"frame_top_space","frame_left_space","frame_right_space"} & vetoes.keys()):
        return []
    fields=scene.get("fields",{})
    row=fields.get("layout",{})
    if not isinstance(row,dict) or not str(row.get("source","")).endswith(":auto") or not str(row.get("source","")).startswith("shot:"):
        return []
    from .core.numeric import finite_number
    from .frame_visibility import motion_part_visible
    value=row.get("value")
    if not isinstance(value,dict) or not isinstance(value.get("anchors"),list):
        return []
    result=[]
    for anchor in value["anchors"]:
        if (not isinstance(anchor,dict) or not anchor.get("subject") or not anchor.get("keep",True)
                or anchor.get("role") not in ("人物全身","人物上半身","人物大腿以上","人物头肩","头肩")):
            continue
        box=anchor.get("box")
        if not isinstance(box,list) or len(box)!=4 or not all(finite_number(v) for v in box):
            continue
        x,y,w,_=box
        owner=anchor["subject"]
        if ("frame_top_space" in vetoes and y>1e-8 and motion_part_visible(scene,owner,"head")):
            result.append({"severity":"error","code":"DEFAULT_VISUAL_CONFLICT","path":"layout",
                           "message":"作者明确不要头顶留白，但当前自动人物框仍有正的上方留边；请明确贴顶裁切或重新规划。"})
        if ({"frame_left_space","frame_right_space"} & vetoes.keys()
                and motion_part_visible(scene,owner,"shoulders")):
            for axis,gap,label in (("frame_left_space",x,"左侧"),("frame_right_space",1-x-w,"右侧")):
                if axis in vetoes and "肩" in vetoes[axis].text and gap>1e-8:
                    result.append({"severity":"error","code":"DEFAULT_VISUAL_CONFLICT","path":"layout",
                                   "message":f"作者明确要求{label}肩臂与画边不留空，但当前自动人物框仍有正的侧边间隙；请重新规划。"})
    return result


def exact_default_conflicts(scene: Any) -> list[dict[str,str]]:
    """Reject stale generated assumptions without mutating the supplied scene."""
    from .composition_policy import SOURCE, owned_default_value
    fields = scene.get("fields", {})
    vetoes = {**exact_default_vetoes(scene), **frame_clearance_vetoes(scene)}
    result = _frame_layout_conflicts(scene,vetoes)
    for path,row in fields.items():
        if row.get("status") not in ("specified","variable","inherited"):
            continue
        value,source = row.get("value"),row.get("source")
        axis = path.rsplit(".",1)[-1] if _SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path) else path
        conflict = ((axis == "expression" and "expression" in vetoes and source == SOURCE
                     and owned_default_value(path,value) and isinstance(value,str) and "微张" in value)
                    or (axis == "hair" and "hair" in vetoes and source == "default:person" and value == "披肩散发")
                    or (axis =="composition" and "spots" in vetoes and isinstance(source,str) and source.startswith("shot:")
                        and isinstance(value,str) and ("背景亮斑避开脸部边缘" in value or "背景亮斑避开人物轮廓" in value))
                    or (axis=="composition" and isinstance(source,str) and source.startswith("shot:") and isinstance(value,str)
                        and (("frame_head_background" in vetoes and "轮廓与背景分离" in value)
                             or ("frame_top_space" in vetoes and "头顶留" in value))))
        if axis == "camera.angle" and isinstance(source,str) and source.startswith("shot:") and isinstance(value,str):
            # Match its positive view declaration, not a later avoidance
            # instruction (e.g. near oblique rather than a vertical top shot).
            view=re.split(r"[，,；;。]",value,maxsplit=1)[0]
            conflict = conflict or any(key in vetoes and re.search(pattern,view) for key,pattern in _CAMERA_PROPOSALS.items())
        if conflict:
            result.append({"severity":"error","code":"DEFAULT_VISUAL_CONFLICT","path":path,
                           "message":"自动视觉建议与作者明确约束冲突；请先修订该字段。"})
    return result
