"""Exact owner-scoped propositions reused by planning and final admission.

No inference from arbitrary prose. Quoted, hypothetical and multi-owner
unbound words never become a personal exclusion. A confirmed residual cannot
waive a contradiction proved by these complete clauses.
"""
from dataclasses import dataclass
import re

from .author_facts import field_text, scoped_clauses

_ACTIVE = {"specified", "inherited", "variable"}
_NEG = r"(?:不要|禁止|不得|不许|避免|别|勿|不)"
_GARMENT = r"(?:[一-龥A-Za-z]{0,12})(?:衬衫|上衣|裙子|裙|长裤|短裤|裤子|外套|夹克|卫衣|T恤|背心|西装|羽绒服|帽子|鞋子|衣服)"
_HAIR = r"(?:披肩散发|披肩长发|短发|长发|寸头|光头|高马尾|低马尾|马尾|盘发|发髻|丸子头)"
_HAIR_FORM = re.compile(r"(?:头发)?(?:扎成|梳成)(?P<v>"+_HAIR+r")")
# Explicit, directional implication; a generic positive does not entail a
# narrower subtype. Keep lexical author witnesses for the conflict message.
_ENTAILS = {
    ("hair", "高马尾"): ("马尾",), ("hair", "低马尾"): ("马尾",),
    ("time_of_day", "夜晚"): ("夜间",), ("time_of_day", "夜间"): ("夜晚",),
    ("time_of_day", "深夜"): ("夜晚", "夜间"), ("time_of_day", "午夜"): ("夜晚", "夜间"),
}
_TIME = r"(?:清晨|早晨|午后|傍晚|黄昏|夜晚|夜间|深夜|正午|黎明|凌晨|午夜)"
_SIDE = r"左手|右手|双手"
_HOLD = re.compile(r"(?P<side>"+_SIDE+r")(?:轻轻|自然|稳稳)?(?:拿着|拿|握着|握住|握|端着|端|捧着|捧|持着|持|手持)(?:一杯|一只|一部|一本|一朵)?(?:咖啡杯|咖啡|水杯|手机|书本|书籍|书|花束|花|雨伞)")
_EMPTY = re.compile(r"(?P<side>"+_SIDE+r")(?:空着|空手|不持物|不拿东西|不拿道具|不持道具)")
_CLOSED = r"(?:闭眼|闭目|合眼|双眼紧闭|双眼闭合|眼睛闭合|眼睛紧闭|闭上双眼)"
_CAMERA = r"(?:看向镜头|看镜头|看相机|看向相机|注视镜头|直视镜头|对视镜头)"
_CLOSED_GAZE = re.compile(_CLOSED+_CAMERA)
_FACE_ABSENT = re.compile(r"(?:脸|脸部|面部|正脸)完全不可见")
_BACK = re.compile(r"(?:背对镜头|后脑勺朝向镜头)")
_PIXEL = re.compile(r"(?:(?:分辨率|尺寸|画布)[：:]?\s*)?(?P<w>[1-9]\d{0,5})\s*[×xX]\s*(?P<h>[1-9]\d{0,5})(?:\s*像素)?")
_RATIO = re.compile(r"(?:(?:横幅|竖幅|画幅|宽高比)[：:]?\s*)?(?P<w>[1-9]\d{0,5})\s*[:：/]\s*(?P<h>[1-9]\d{0,5})")
_LABEL = re.compile(r"^(?:人物|外貌|发型|服装|时段|手势|动作|视线|排除项|排除|负面提示)[：:]\s*")
_OWNER = re.compile(r"^(?:一位|一个|一名)?(?:女生|女性|女子|男生|男性|男子|人物|主体)(?:正在)?")

@dataclass(frozen=True)
class Fact:
    axis: str
    value: str
    positive: bool
    text: str
    path: str


def _clauses(text):
    # scoped_clauses masks quotations; a masked source clause is not exact.
    if not isinstance(text,str):
        return []
    return [word.strip() for start,word,question in scoped_clauses(text)
            if not question and word == text[start:start+len(word)]]


def _fact(phrase, path, axis=None, negative=False):
    negative = negative or bool(re.match(r"^(?:排除项|排除|负面提示)[：:]",phrase))
    value = _LABEL.sub("",phrase)
    if axis is None:
        value = _OWNER.sub("",value)
    for key, pattern in (("clothing",_GARMENT),("hair",_HAIR),("time_of_day",_TIME)):
        if axis and axis != key:
            continue
        # A bare garment is only an actual fact if the typed field or the
        # negative slot establishes it. A noun in an environment is not worn.
        verb = r"(?:身穿|穿着|穿)" if key == "clothing" else r""
        m = re.fullmatch(r"(?P<neg>"+_NEG+r")?"+verb+r"(?P<v>"+pattern+r")",value)
        if m is None and (axis == key or negative or key!="clothing"):
            m = re.fullmatch(r"(?P<neg>"+_NEG+r")?(?P<v>"+pattern+r")",value)
        if m:
            return Fact(key,m["v"],not (negative or m["neg"]),phrase,path)
        if key == "hair" and (form := _HAIR_FORM.fullmatch(value)):
            return Fact(key,form["v"],not negative,phrase,path)
    return None


def bounded_fact_conflicts(fields, goal, prefixes):
    """Conflict rows use actual field paths and original phrase witnesses."""
    if not isinstance(fields,dict):
        return []
    unique = len(prefixes)==1
    prefix = prefixes[0] if unique else ""
    from .semantic_vocabulary import vocabulary_conflicts
    result=vocabulary_conflicts(fields,goal,prefixes)
    seen={(r["path"],*r["values"]) for r in result}
    def add(path,a,b,message):
        key=(path,a,b)
        if key not in seen:
            seen.add(key)
            result.append({"code":"request_conflict","path":path,"message":message,"values":[a,b]})
    goal_words=_clauses(goal)
    neg_words=_clauses(field_text(fields,"negative"))
    facts=[]
    for path,words,neg in (("goal",goal_words,False),("negative",neg_words,True)):
        for word in words:
            fact=_fact(word,path,negative=neg)
            if fact and (fact.axis=="time_of_day" or unique):facts.append(fact)
    for axis in ("time_of_day","hair","clothing"):
        if axis!="time_of_day" and not unique:continue
        path=axis if axis=="time_of_day" else prefix+axis
        for word in _clauses(field_text(fields,path)):
            if fact:=_fact(word,path,axis=axis):facts.append(fact)
    positives={}
    for fact in facts:
        if fact.positive:
            for value in (fact.value, *_ENTAILS.get((fact.axis,fact.value), ())):
                positives.setdefault((fact.axis,value),fact)
    for fact in facts:
        key=(fact.axis,fact.value)
        if not fact.positive and key in positives:
            path=fact.axis if fact.axis=="time_of_day" else prefix+fact.axis
            add(path,positives[key].text,fact.text,"同一可见属性同时被明确要求与排除；请选定一个。")
    # The exact pixel pair is a real delivery requirement, not a ratio of
    # an in-frame object; a quoted label or qualified noun does not match.
    ratios=[m for x in _clauses(field_text(fields,"aspect_ratio"))+goal_words if (m:=_RATIO.fullmatch(x))]
    if ratios:
        a=ratios[0]
        for word in goal_words:
            if (m:=_PIXEL.fullmatch(word)) and int(a["w"])*int(m["h"])!=int(a["h"])*int(m["w"]):
                add("aspect_ratio",a[0],word,"明确像素宽高与画幅不一致；请统一交付尺寸和画幅。")
    if not unique:
        return result
    words=goal_words+_clauses(field_text(fields,prefix+"hand_gesture"))+_clauses(field_text(fields,prefix+"action"))
    held,empty={},{}
    for word in words:
        for pattern,table in ((_HOLD,held),(_EMPTY,empty)):
            if m:=pattern.fullmatch(_OWNER.sub("",word)):
                for side in ("左手","右手") if m["side"]=="双手" else (m["side"],):
                    table.setdefault(side,word)
    for side in sorted(held.keys() & empty.keys()):
        add(prefix+"hand_gesture",held[side],empty[side],"同一侧手同时要求持物和空手；请明确接触关系。")
    for word in goal_words:
        if _CLOSED_GAZE.fullmatch(_OWNER.sub("",word)):
            add(prefix+"gaze",word,word,"明确闭眼与直接注视镜头互斥；朝镜头方向闭眼可以保留。")
    gaze=fields.get(prefix+"gaze",{})
    v=gaze.get("value") if gaze.get("status") in _ACTIVE else None
    # Direct gaze and eye closure may both survive as exact residual goals.
    # An admission receipt confirms the prose, not a physical impossibility.
    def literal(word):
        return _OWNER.sub("",_LABEL.sub("",word))
    direct_goal=next((w for w in goal_words if re.fullmatch(_CAMERA,literal(w))),None)
    direct=bool(direct_goal) or (isinstance(v,str) and (v=="camera:lens" or re.fullmatch(_CAMERA,v))) or (isinstance(v,dict) and v.get("target") in ("camera:lens","镜头","相机"))
    closed=next((w for w in goal_words+_clauses(field_text(fields,prefix+"eyelids"))
                 +_clauses(field_text(fields,prefix+"expression")) if re.fullmatch(_CLOSED,literal(w))),None)
    if direct and closed:
        add(prefix+"gaze",closed,direct_goal or "camera:lens","已明确双眼闭合，不能同时直接注视镜头。")
    pose_words=goal_words+_clauses(field_text(fields,prefix+"pose"))+_clauses(field_text(fields,prefix+"head_pose"))
    if direct and any(_BACK.fullmatch(literal(w)) for w in pose_words) and (absent:=next((w for w in pose_words if _FACE_ABSENT.fullmatch(literal(w))),None)):
        # Only a definitely unavailable face plus stated rear view; do not
        # reject an ordinary body-back turn or infer a mirror from no source.
        add(prefix+"gaze",absent,direct_goal or "camera:lens","已明确背对镜头且脸完全不可见，不能同时直接注视镜头。")
    return result
