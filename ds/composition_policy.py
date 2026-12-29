"""Versioned, scoped composition preferences. No renderer or image inspection.

Match finite cues only in unquoted, non-question goal pieces and active typed
fields. Cues never create a new actor, object, fact or optical measurement.
Uncertain or negative cues can withhold a soft default, not prove a fact.
"""
from __future__ import annotations

from copy import deepcopy
import re

from .core.scene_contract import _ACTIVE, _SUBJECT_RE, _ALIAS_RE
from .goal_claims import goal_pieces, goal_claims, figure_height_claims, local_question
from .literal_text import _unquoted_characters
from .appearance_controls import appearance_lock_owner
from .shot_language import LIGHTS, gaze_column, light_choice
from .fact_closure import _BACK, _FACE_ABSENT
from .author_facts import PERSON_FIRST

from .palette_relations import DEFAULT_NATURAL_PALETTE
from .delivery_contract import DEFAULT_PORTRAIT_ASPECT, portrait_canvas_size

VERSION = "atlas-quality-v1"
SOURCE = "default:" + VERSION
_EYE_CLOSED = r"闭眼|闭目|合眼|双目紧闭|双眼紧闭|双眼闭合|眼睛紧闭|眼睛闭合|眼睑闭合|双目闭合|闭上双眼|闭上眼睛|闭上眼(?!镜|罩)|合上双眼|合上眼睛|双眼合上|双眼闭着|眼睛闭着"
_CUES = {
    "nonphoto": r"水彩|水墨|油画|版画|版印|插画|动漫|漫画|卡通|黏土|微缩模型|像素画|3D渲染|三维渲染",
    "special": r"证件照|商务肖像|定妆照|婚纱|广告海报|剪影|静物|产品图",
    "back": r"背影|背对观众|人物不露脸|遮住脸|" + _BACK.pattern + "|" + _FACE_ABSENT.pattern,
    "offscreen": r"(?:人物|主体)(?:不入画|在画外|画外|不可见)|无人物|无人场景|空镜",
    "detail": r"(?:仅|只)(?:拍|显示|见)?(?:双手|手部|脚部|双脚|一只眼|眼睛|眼部|局部)|手部特写|脚部特写|眼部特写",
    "face_crop": r"面部特写|脸部特写|头像特写|大头照",
    "person_first": PERSON_FIRST,
    "environment_first": r"环境为主|环境首读|极小(?:人物|身影)|小小(?:人物|身影)|人物(?:主体)?很小|突出环境|环境大远景|大远景",
    "environment": r"环境人像|环境全身|环境肖像",
    "full": r"从头到脚|全身(?:人像|肖像)?|全景|裙摆(?:向[左右]|随风|飘|扬起)",
    "action": r"伸懒腰|伸展身体|伸个懒腰|走路|走过|行走|跑步|奔跑|跑动|跳跃|运动|跳舞|舞蹈|转身|回头|回眸|扭转|伸手|弯腰|坐下|蹲下|躺下|提裙|迈步|玩手机|看手机|看书|阅读",
    "hands": r"手持|持伞|撑伞|拿着|拿起|握住|握着|手里有|玩手机|看手机|看书|阅读|捧着|怀抱|抱着|托着|托住|举着|递出|接过|提着|提起|手提包|提裙|双手|左手|右手|手中",
    "expression": r"哈欠|眨眼|微笑|浅笑|大笑|笑开|哭泣|泪|严肃|悲伤|愤怒|生气|专注|惊喜|恐惧|平静|神情|神态|表情|抿嘴|抿唇|紧抿|闭嘴|唇[部]?紧闭|双唇闭合|双唇紧闭|嘴巴闭合|咬唇|嘟嘴|皱眉|嘴唇|双唇|屏息|憋气|喘息|呼吸",
    "eyes": _EYE_CLOSED + r"|蒙眼|眼罩|墨镜",
    "mask": r"(?:戴|戴着|佩戴|戴上)(?:[^，,。；;]{0,6})?口罩|口罩遮|口罩盖|面罩|氧气罩|口鼻被遮|遮住口鼻|遮住下半张脸",
    "gaze": r"哈欠|眨眼|半闭|视线|目光|眼神|看向|望向|看着|玩手机|看手机|看书|阅读|直视|对视|注视|看镜头|看相机|闭眼|眯眼",
    "ornament": r"背包|挎包|手提包|肩包|书包|手袋|腰包|包袋|(?:拿着|拿起|持|拎着|提着|背着)包|配饰|首饰|饰品|眼镜|墨镜|耳环|耳坠|耳钉|项链|吊坠|手表|腕表|手链|手镯|银镯|戒指|胸针|发饰|发卡|发夹|围巾|丝巾|帽子|领带|腰带|佩戴|戴着|口罩",
    "hair": r"发型|头发|刘海|短发|长发|扎发|马尾|辫子|盘发|光头|秃头|发髻|发丝",
    "skin": r"磨皮|美颜|瓷娃娃|蜡像|皮肤质感|毛孔|肤质|肤色|胎记|雀斑|痣|晒斑|色斑|痘印|疤痕|旧痕",
    "text": r"文字|标题|标牌|路牌|招牌|广告|海报|书页|封面|菜单|字幕|字样|标识|印字|标注|印有|印着|写有|写着|logo|水印|书籍",
    "monochrome": r"黑白|灰阶|单色|单一色|monochrome|grayscale|black_and_white|greyscale",
    "light": r"伦勃朗式?光|蝴蝶光|逆光|侧光|柔光|顶光|自然光|窗光|灯光|光线|光影|夕阳|日落|黄昏|夜景|阳光|高调|低调|背光|补光|纯白背景|黑色背景|霓虹|影棚|棚拍",
    "palette": r"低饱和|高饱和|冷色调|暖色调|配色|色温|冷暖|同色系|邻近色",
    "strong_color": r"高饱和|鲜红(?:色)?(?:的)?(?:花朵|繁花|花瓣)|(?:浓烈|浓郁|浓重|浓厚)(?:的)?(?:暗红|红色|红)(?:的)?雾",
    "rain": r"(?:正在|仍在)?下(?:着)?雨|雨天|大雨|暴雨|持续降雨",
    "clear_sun": r"(?:晴空|晴天|晴朗无云|无云晴日).{0,5}(?:烈日|硬日光|硬阳光|直射日光)|晴朗无云",
    "ratio": r"画幅[:： ]?(?:未知|待定|不适用|未定|无要求)|横幅|横构图|竖幅|竖构图|方幅|正方形|宽画幅|宽屏|(?<!头身比)(?<!\d)\d+\s*[:：/]\s*\d+",
    "size": r"分辨率|像素(?!插画|画|簇|风|艺术)|\d+\s*[x×]\s*\d+|多格|拼图|多图|\b[248]k\b",
}
_QUESTION = re.compile(r"[？?]|是否|要不要|能否|可否|或者|还是|吗(?:$|[，,。；;？！?])|[0-9]\s*%[，, ]*或\s*[0-9]")
_SOFT_ACTOR = ("expression", "physiology", "gaze", "pose", "hand_gesture", "ornament", "hair_style", "skin_finish")


_DEFAULT_VALUES = {
    "aspect_ratio":DEFAULT_PORTRAIT_ASPECT,
    "gaze":{"target":"offscreen:left","description":"视线自然落在画外明确方向，不直视镜头。"},
    "ornament":"不额外添加随身包或装饰性配饰，保留明确指定的随身物。",
    "expression": "眉眼舒展，唇部放松微张，抓住神情刚起的一刻。",
    "hair_style": "发尾略有动势，少量发丝贴近面颊。",
    "hand_gesture": "入画的手自然放松，不持道具。",
    "pose": "肩线放松，一侧略低，躯干微转。",
    "skin_finish":"自然细腻的真实肤质，肤色均匀，细小毛孔低反差可辨，保留自然血色，不磨皮，不主动新增局部标记。",
    "texture":"保留真实材质和自然明暗过渡，避免过度锐化。",
    "style":"自然电影感写实摄影，保留生活抓拍的自然纹理，后期克制",
    "aesthetics":"真实动作与生活痕迹优先，装饰和特效不抢主体",
    "light":"沿用场景中可解释的自然光和环境反射，亮暗自然过渡",
    "palette":DEFAULT_NATURAL_PALETTE,
}


# An implicit photographic medium is compatible with a strong authored
# accent or effect, but its low-saturation/restraint defaults are not.
_STRONG_COLOR_DEFAULTS = {
    "style": "自然电影感写实摄影，保留生活抓拍的自然纹理",
    "aesthetics": "真实动作与生活痕迹优先",
    "palette": "保留已明确的颜色及其强度",
}

_WIDE_SKIN = "自然肤质，肤色均匀，保留自然血色与明确身份特征，不主动新增局部标记。"
_MID_SKIN = "肤色均匀，低反差的自然肤质纹理，保留自然血色，不磨皮，不主动新增局部标记。"
# A lifecycle tier describes the amount of proposed detail, never the
# person's actual skin or a camera's measured resolving power.
_FINE_SKIN = _DEFAULT_VALUES["skin_finish"]
_VISIBLE_ROLES = {"ordinary_portrait", "emotion_close", "action", "full_figure", "environment_full_figure"}
_NEAR_FAMILIES = {"waist", "face", "threequarter", "headshoulders"}
_BODY_FAMILIES = {"portrait", "envfull", "landmark"}

_LOCAL_FACE_LIGHT = "沿用场景中可解释的自然光和环境反射，主要人物面部局部明暗自然可辨，背景亮形不抢主读"


def implicit_direction_defaults(scene, *, candidate_family=None, candidate_side=None, unresolved=False, _policy=None):
    """Return only natural-snapshot rows traceably seeded, not author values.

    Called only by create's implicit route, never by explicit --direction.
    """
    out={path:{"status":"specified","value":deepcopy(_DEFAULT_VALUES[path]),"source":SOURCE}
         for path,row in _map(scene.get("fields")).items() if path in ("style","aesthetics","light","palette")
         and _map(row).get("source")=="direction:natural-snapshot" and not _map(row).get("locked")}
    fields = scene["fields"]
    policy = _policy if _policy is not None else classify_scene(scene)
    if policy["role"] != "ordinary_portrait" and not policy["facts"]["strong_color"]:
        out = {path: row for path, row in out.items() if path == "light"}
    if policy["facts"]["strong_color"]:
        for path, value in _STRONG_COLOR_DEFAULTS.items():
            if path in out and not fields[path].get("locked"):
                out[path]["value"] = value
    fixed = scene.get("coherence", {}).get("fixed", {})
    if "light" in out:
        if ("light" in fixed or fields["light"].get("locked") or unresolved
                or scene.get("refs") or scene.get("production", {}).get("cast")
                or any(r["fact"] == "light" and r["path"] != "light" for r in policy["evidence"])):
            del out["light"]
        elif candidate_family:
            choice = light_choice(candidate_family, candidate_side)
            out["light"]["value"] = LIGHTS[choice]
    return out


# Preserve retirement of earlier v1 records after tightening automatic prose.
_PREVIOUS = {
    "ornament":"不佩戴额外装饰性配饰。",
    "expression":"神情自然松弛，捕捉表情刚起或正回落、尚未完全消退的一刻，眉眼自然舒展，面颊真实血色，双唇轻松微张。",
    "physiology":{"channels":{"breathing":{"region":"鼻翼下沿","cue":"自然换气尚未完全落定的一帧，鼻翼下沿轻度外展，不抬鼻尖","strength":"subtle","parts":[["nose"]]}}},
    "pose":"肩线自然放松、略不对称，躯干轻微转向，不僵直。",
    "hand_gesture":"入画的手自然放松、空着，不持额外道具；不为手势改变裁切。",
    "hair_style":"保留披肩散发，发尾自然略有动势，少量发丝贴近面颊；不指定风源。",
}
_VARIANTS = {"expression": "眉梢放松，嘴唇微张，保留笑意刚退的瞬间。",
             "pose": "双肩自然错开，重心稍偏向一侧。"}


def owned_default_value(path,value) -> bool:
    """Additional proof for lifecycle: compare to an actual emitted value."""
    key=path.rsplit(".",1)[-1] if isinstance(path,str) and path.startswith(("subjects.","character.")) else path
    if key == "light" and (value == _LOCAL_FACE_LIGHT or value in LIGHTS.values()):return True
    if key == "aspect_ratio" and value == "4:5":return True  # previous owned default
    if key in _PREVIOUS and value == _PREVIOUS[key]:return True
    if key in _VARIANTS and value == _VARIANTS[key]:return True
    if key in _STRONG_COLOR_DEFAULTS and value == _STRONG_COLOR_DEFAULTS[key]:return True
    if key=="skin_finish" and value in (_WIDE_SKIN,_MID_SKIN,"自然真实皮肤质感，细小毛孔与真实血色，不磨皮。"):return True
    from .scene_visual_effects import effect_value
    if effect_value(key,value):return True
    if key=="gaze":
        return value==_DEFAULT_VALUES[key] or value=={**_DEFAULT_VALUES[key],"target":"offscreen:right"}
    return key in _DEFAULT_VALUES and value==_DEFAULT_VALUES[key]


def _map(value):
    return value if isinstance(value, dict) else {}


def _active(record):
    return _map(record).get("status") in _ACTIVE


def _value(fields, path):
    row = _map(fields.get(path))
    return row.get("value") if _active(row) else None


def _is_new_source(row):
    # The source is a concrete director proposal, not a typed author fact.
    from .visual_director import BODY_DIAGONAL_SOURCE
    return _map(row).get("source") in (SOURCE, BODY_DIAGONAL_SOURCE)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _prefixes(fields):
    return sorted({path.rsplit(".", 1)[0]+"." for path in fields if isinstance(path, str) and
                   (_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path))})


def _unquoted(text):
    visible = {index for index, _ in _unquoted_characters(text)}
    return "".join(ch if index in visible else " " for index, ch in enumerate(text))


def _cue_rows(text, path, keys=None):
    """Reuse the exact scoped cue scan, never the candidate classification."""
    from .author_facts import memoized_source_analysis
    key=("composition-cues",text,path,keys is None,*sorted(keys or ()))
    return memoized_source_analysis(key,lambda:_derive_cue_rows(text,path,keys))

def _derive_cue_rows(text, path, keys=None):
    """Record bounded words using the same local author-fact scope."""
    from .author_facts import scoped_clauses, scoped_matches
    clauses = scoped_clauses(text)
    # A ratio printed on an explicitly declared carrier remains text;
    # never infer actual canvas dimensions from its visual payload.
    from .intent_planner import _visible_text_clause
    optical_clauses=([row for row in clauses if not _visible_text_clause(text[row[0]:row[0]+len(row[1])].strip())]
                     if keys is None or keys & {"ratio","size"} else clauses)
    # Depicted shot descriptions cannot constrain the actual body extent.
    from .shot_semantics import represented_frame_clause
    frame_clauses = [row for row in clauses if not represented_frame_clause(row[1].strip())]
    rows=[]
    for key, pattern in _CUES.items():
        if keys is not None and key not in keys:continue
        cue_clauses = (optical_clauses if key in ("ratio","size") else frame_clauses
                       if key in ("full","face_crop","detail","environment","environment_first") else clauses)
        for span in scoped_matches(text, re.compile(pattern,re.I),clauses=cue_clauses):
            if key == "full" and text[span.end:].startswith("裙"):
                continue
            rows.append({"fact":key,"path":path,"state":span.state,"token":span.text})
    return rows


# Hard author-goal admission is narrower than proposal vetoes: only whole,
# unquoted affirmative clauses owned by the single declared subject qualify.
_OWNER_PREFIX = r"(?:(?:一位|这位|同一位)?(?:女性|女生|女子|男性|男生|男子|人物|主体|她|他))?"
_HELD = r"(?P<hand>左手|右手|双手|两手)(?:正)?(?:提着|提起|握住|拿着|拿起|捧着|抱着|托着|托住|举着|接过|撑着|持有|持|拉着|扯着)(?P<object>[^，,。；;！？?]{1,20})"
_NON_LITERAL_OBJECT = re.compile(r"(?:图案|照片|画像|画作|文字|印字|标记|示意图)$")
from .author_facts import ALL_HANDS_EMPTY_CLAUSE
_EMPTY_ALL = re.compile(r"^"+ALL_HANDS_EMPTY_CLAUSE+r"(?=$|[，,、；;。])")


def affirmative_actor_goal(scene:dict, kind:str)->list[dict]:
    """Finite hard-control evidence from intact goal clauses, never guesses."""
    fields=_map(scene.get("fields"));prefixes=_prefixes(fields);goal=scene.get("goal")
    if len(prefixes)!=1 or not isinstance(goal,str):return []
    pattern={"eyes":r"(?:"+_EYE_CLOSED+r")", "hands":_HELD}.get(kind)
    if pattern is None and kind!="gaze":return []
    results=[]
    for start,text in goal_pieces(scene):
        if local_question(goal,start,text):continue
        row={"start":start,"end":start+len(text),"text":text}
        if kind=="gaze":
            from .gaze_semantics import literal_gaze_target
            token=re.sub("^"+_OWNER_PREFIX,"",text,count=1)
            target=literal_gaze_target(token)
            if target is not None:
                row["target"]=target
                results.append(row)
            continue
        match=re.fullmatch(_OWNER_PREFIX+pattern,text)
        if not match:continue
        if kind=="hands":
            if _NON_LITERAL_OBJECT.search(match["object"]):continue
            row["hand"]={"左手":"left_hand","右手":"right_hand","双手":"hands","两手":"hands"}[match["hand"]]
        results.append(row)
    return results


def explicit_all_hands_empty(value):
    """Only explicit both/visible-hands emptiness, not one free hand."""
    return isinstance(value,str) and bool(_EMPTY_ALL.match(_unquoted(value).strip()))


def _author_cue_evidence(scene, fields, prefix, keys=None):
    evidence = []
    # A quoted goal clause is not author shot evidence. Still retain a writing
    # verb outside quotes as a conservative no-text veto.
    for start, piece in goal_pieces(scene):
        rows=_cue_rows(piece,"goal",keys)
        if local_question(scene["goal"], start, piece):
            for row in rows:row["state"]="uncertain"
        evidence.extend(rows)
    goal = scene.get("goal", "")
    from .default_visual_vetoes import exact_default_vetoes
    vetoes = exact_default_vetoes(scene) if keys is None or "expression" in keys else {}
    if "expression" in vetoes:
        evidence.append({"fact":"expression","path":vetoes["expression"].source,"state":"negated","token":vetoes["expression"].text})
    if isinstance(goal,str) and (keys is None or "text" in keys):
        for row in _cue_rows(goal,"goal",{"text"}):
            if row["fact"] == "text" and row not in evidence:
                evidence.append(row)
    for path,row in fields.items():
        if not _active(row) or _is_new_source(row) or str(row.get("source","")).startswith("shot:"):
            continue
        if row.get("source") == "default:person":
            continue
        # Only known semantic owner fields participate, never arbitrary nested
        # object identifiers or represented pictures as action/role evidence.
        if path not in ("scene","framing","style","aesthetics","post","light","palette","weather","time_of_day","negative","composition","aspect_ratio") and not (prefix and path.startswith(prefix)):
            continue
        if path == "negative":
            # Exclusion fields are constraints, not positive facts.
            continue
        for value in _strings(row.get("value")):
            for found in _cue_rows(value,path,keys):
                if found["fact"] in ("full","face_crop","detail","offscreen","environment_first","environment") and path not in ("framing","scene","composition"):
                    continue
                if found["fact"]=="person_first" and path!="composition":
                    continue
                evidence.append(found)
    return evidence


def _typed_look_evidence(production, fields, typed, keys=None):
    def admit(fact, path, token):
        if keys is None or fact in keys:
            typed(fact, path, token)
    look=_map(production.get("look"))
    if _map(look.get("subjects")):
        admit("ornament","production.look.subjects","authored_look")
    from .wardrobe_facts import palette_has_frame_scope
    if palette_has_frame_scope(look):
        admit("palette","production.look.palette","authored_palette")
    for path in ("style","aesthetics","post"):
        value=_map(_value(fields,path))
        if value.get("scope")=="whole_frame" and value.get("render_medium") not in (None,"photography"):
            admit("nonphoto",path,str(value["render_medium"]))
        if value.get("scope")=="whole_frame" and value.get("color_mode") in ("black_and_white","grayscale"):
            admit("monochrome",path,str(value["color_mode"]))


def palette_author_facts(scene):
    """Same bounded author evidence as full classification, without unrelated rules."""
    keys = {"palette", "strong_color", "monochrome"}
    fields = _map(scene.get("fields"))
    prefixes = _prefixes(fields)
    prefix = prefixes[0] if len(prefixes) == 1 else None
    evidence = _author_cue_evidence(scene, fields, prefix, keys)
    def typed(fact, path, token):
        evidence.append({"fact":fact,"path":path,"state":"affirmed","token":token})
    _typed_look_evidence(_map(scene.get("production")), fields, typed, keys)
    return {key:any(row["fact"] == key and row["state"] == "affirmed" for row in evidence) for key in keys}


def classify_scene(scene: dict) -> dict:
    """Classify only recoverably scoped author/typed facts; never inspect pixels."""
    fields = _map(scene.get("fields"))
    production = _map(scene.get("production"))
    prefixes = _prefixes(fields)
    prefix = prefixes[0] if len(prefixes) == 1 else None
    owner = (prefix.split(".")[1] if prefix.startswith("subjects.") else "main") if prefix else None
    evidence = _author_cue_evidence(scene, fields, prefix)
    # Exact typed evidence, not aliases inferred from field names alone.
    def typed(fact,path,token):
        evidence.append({"fact":fact,"path":path,"state":"affirmed","token":token})
    def yes(key): return any(r["fact"]==key and r["state"]=="affirmed" for r in evidence)
    if prefix:
        eyelids = _value(fields,prefix+"eyelids")
        if _map(eyelids).get("state") in ("closed","shut"):
            typed("eyes",prefix+"eyelids","closed")
        for axis in ("pose","action","hand_gesture","interaction","body_balance","body_orientation","head_pose","footwork"):
            if _value(fields,prefix+axis) is not None and not _is_new_source(fields[prefix+axis]):
                typed("action",prefix+axis,axis)
        if _value(fields,prefix+"hand_gesture") is not None and not _is_new_source(fields[prefix+"hand_gesture"]):
            typed("hands",prefix+"hand_gesture","authored_hand_gesture")
        gaze=_value(fields,prefix+"gaze")
        if gaze is not None and not _is_new_source(fields[prefix+"gaze"]):typed("gaze",prefix+"gaze","authored_gaze")
    if production.get("blocking"):
        typed("action","production.blocking","authored_blocking")
        typed("hands","production.blocking","explicit_contact_context")
    _typed_look_evidence(production, fields, typed)
    frame=_value(fields,"framing")
    from .shot_semantics import exact_frame_axes, is_environment_full
    frame_scope = exact_frame_axes(frame)
    if is_environment_full(frame):
        typed("environment_first","framing",frame)
    for path,row in _map(_map(frame).get("subject_visibility")).items():
        mode=_map(row).get("mode")
        if mode=="offscreen":typed("offscreen","framing",path)
        elif mode=="partial":typed("detail","framing",path)
    for container in (frame,_map(frame).get("controls")):
        excluded=_map(container).get("excluded",[])
        if isinstance(excluded,list) and any(isinstance(token,str) and token.startswith(("subject:","subjects.","character.")) for token in excluded):
            typed("detail","framing","explicit_exclusion")
    claims=goal_claims(scene)
    exact_scale=None
    heights=figure_height_claims(scene)
    from .joint_geometry import design_height_claim, approximate_height, height_domains
    has_ranges=any(design_height_claim(row.constraint) for row in heights)
    nominal=[float(row.constraint.lower) for row in heights if approximate_height(row.constraint)]
    domain=height_domains([row.constraint for row in heights],allow_nominal=True) if has_ranges else None
    authored_bounds=[row.constraint for row in heights if not approximate_height(row.constraint)]
    hard_domain=height_domains(authored_bounds) if authored_bounds and nominal else None
    scale_uncertain=any(row.height is None and row.excluded_height is None
                        and not design_height_claim(row.constraint) for row in heights)
    if not scale_uncertain:
        for height in heights:
            if height.height is not None and .01<=height.height<=.98:
                exact_scale=height.height;typed("exact_scale","goal",height.text);break
    # Deliberate role ordering. Author shot clauses take precedence over
    # general mood words. Uncertain cues can only withhold proposals.
    if scene.get("profile") in ("scene","product"):
        role="product_scene"
    elif len(prefixes)!=1:
        role="interaction" if len(prefixes)>1 else "unresolved"
    elif yes("nonphoto"):
        role="nonphoto"
    elif yes("offscreen") or yes("environment_first") or (frame_scope and frame_scope.distance=="远景") or exact_scale is not None and exact_scale<=.25 or bool(domain and max(b[1] for b in domain)<=.25):
        role="environment_establishing"
    elif yes("detail"):
        role="detail_insert"
    elif yes("back"):
        role="back_view"
    elif yes("face_crop"):
        role="emotion_close"
    elif yes("environment"):
        role="environment_full_figure"
    elif yes("full") or exact_scale is not None or bool(domain):
        role="full_figure"
    elif yes("action") or yes("hands"):
        role="action"
    elif yes("special") or yes("monochrome"):
        role="special_portrait"
    else:
        role="ordinary_portrait"
    facts={key:yes(key) for key in _CUES}
    blocked=[]
    if scale_uncertain or has_ranges and domain is None:
        blocked.append({"reason":"scale_choice_required","paths":["goal"],"status":"conditional"})
    if has_ranges and domain == []:
        blocked.append({"reason":"scale_conflict","paths":["goal","layout"],"status":"blocked"})
    if any(row.height is not None and not .01 <= row.height <= .98 for row in heights):
        blocked.append({"reason":"scale_out_of_range","paths":["goal","layout"],"status":"blocked"})
    if len({row.height for row in heights if row.height is not None}) > 1:
        blocked.append({"reason":"scale_conflict","paths":["goal","layout"],"status":"blocked"})
    if yes("rain") and yes("clear_sun"):
        blocked.append({"reason":"authored_weather_light_conflict","paths":["weather","light"]})
    if not _active(fields.get("scene")):
        blocked.append({"reason":"scene_missing","paths":["scene"]})
    heights={"environment_establishing":[.04,.25],"environment_full_figure":[.55,.75],"full_figure":[.80,.88],"ordinary_portrait":[.78,.86]}
    return {"version":VERSION,"role":role,"owner":owner,"prefix":prefix,"facts":facts,"evidence":evidence,
            "blocked":blocked,"exact_scale":exact_scale,"recommended_height":heights.get(role),
            **({"height_domain":domain} if has_ranges and domain is not None else {}),
            **({"nominal_height":nominal[0],"actual_author_domain":hard_domain,"height_domain_scope":"nominal_design_point_not_author_interval"} if len(set(nominal))==1 else {}),
            "claims":[{"path":r.path,"value":r.value} for r in claims],"actual_image":"not_inspected"}


def _withheld(policy, key):
    return any(r["fact"]==key for r in policy["evidence"])


def _candidate_family(scene):
    fields=_map(scene.get("fields")); frame=_value(fields,"framing")
    if isinstance(frame,str):
        if "头肩近景" in frame:return "headshoulders"
        if "面部特写" in frame:return "face"
        if "七分身" in frame or "膝上景" in frame:return "threequarter"
        if "半身" in frame:return "waist"
        if "远景" in frame:return "environment"
        if "全身" in frame or "全景" in frame:return "portrait"
    return None


def _visible_body(scene, family):
    if family in _BODY_FAMILIES:
        return True
    if family != "scale":
        return False
    # Exact large-scale controls are not scenery just because the family is
    # called scale. The source-owned box remains the only numeric authority.
    anchors = _map(_value(scene["fields"], "layout")).get("anchors", [])
    return (len(anchors) == 1 and _map(anchors[0]).get("subject") and
            isinstance(_map(anchors[0]).get("box"), list) and len(anchors[0]["box"]) == 4
            and anchors[0]["box"][3] >= .45)



def _skin_default_for_frame(scene, owner, family):
    """Qualify implicit skin detail from an actual kept, visible-scale anchor.

    Shot families describe body scope, not measured pixel resolution. A
    waist/thigh portrait can preserve natural texture without inviting the
    model to pull focus to invisible pore detail. Only a readable close
    face/head-shoulder first-read receives the finest *proposed* finish.
    Unknown, stale, small or environmental layouts remain coarse.
    """
    from .shot_semantics import READABLE_PARTIAL_HEIGHT
    from .core.numeric import finite_number
    from .frame_visibility import motion_part_visible
    if (family in (*_BODY_FAMILIES, "environment", "scale") or not isinstance(owner, str)
            or not motion_part_visible(scene, owner, "face")):
        return _WIDE_SKIN
    layout = _map(_value(scene["fields"], "layout"))
    raw = layout.get("anchors")
    if not isinstance(raw, list):
        return _WIDE_SKIN
    anchors = [a for a in raw
               if isinstance(a, dict) and a.get("keep", True) and a.get("subject") == owner
               and isinstance(box := a.get("box"), list) and len(box) == 4
               and finite_number(box[3]) and READABLE_PARTIAL_HEIGHT <= box[3] <= 1]
    if not anchors:
        return _WIDE_SKIN
    attention = layout.get("attention")
    first = attention[0] if isinstance(attention, list) and attention else None
    if first is None and len(raw) == 1:
        first = anchors[0].get("id")
    if any(a.get("id") == first and a.get("role") in ("面部", "人物头肩", "头肩")
           for a in anchors) and family not in ("waist", "threequarter"):
        return _FINE_SKIN
    if any(a.get("role") in ("面部", "人物头肩", "头肩", "人物上半身", "人物大腿以上")
           for a in anchors):
        return _MID_SKIN
    return _WIDE_SKIN

def _readable_environment_body(scene, policy, family):
    """Coarse visible full-figure scale, not actual pixel inspection."""
    if (policy["facts"]["back"] or policy["facts"]["detail"] or policy["facts"]["offscreen"]
            or family in _NEAR_FAMILIES):
        return False
    layout = _map(_value(scene["fields"],"layout"))
    anchors = layout.get("anchors")
    if not isinstance(anchors,list):
        return False
    anchor = next((a for a in anchors if isinstance(a,dict) and a.get("subject")==policy["owner"]), {})
    box=anchor.get("box")
    return bool(anchor.get("role")=="人物全身" and isinstance(box,list) and len(box)==4
                and isinstance(box[3],(int,float)) and box[3]>=.30)


def _passive_hold_gaze(scene, policy, family):
    """A held cup/book/etc need not consume the person's line of sight.

    Restrict the default to a verified nearby passive hold with no authored
    action. Reading or operating a phone is not a passive hold. Author gaze,
    eye state and other explicit constraints are checked by the usual gate.
    """
    from .portrait_motion import local_object_capture
    prefix=policy["prefix"]
    return bool(family in ("waist","threequarter") and policy["role"]=="action" and prefix
                and _value(scene["fields"],prefix+"hand_gesture") is not None
                and _value(scene["fields"],prefix+"action") is None
                and local_object_capture(scene,policy["owner"]))


def _canvas_mismatch(scene):
    fields = _map(scene.get("fields"))
    ratio = _value(fields, "aspect_ratio")
    if ratio is None:
        return False
    expected = portrait_canvas_size(ratio)
    if expected is None:
        return True
    delivery = _map(_map(scene.get("production")).get("delivery"))
    size = delivery.get("width_px"), delivery.get("height_px")
    return delivery.get("source") == SOURCE and size != (None, None) and size != expected


def _incompatible(scene, policy, family):
    """Dependencies invalidate soft defaults only, not explicit author values."""
    f=policy["facts"];prefix=policy["prefix"];fields=_map(scene.get("fields"));production=_map(scene.get("production"))
    result={}
    def paths(axes,why):
        if prefix:
            result.update({prefix+axis:why for axis in axes})
    near = family in _NEAR_FAMILIES or family is None
    body = _visible_body(scene, family)
    passive_gaze = _passive_hold_gaze(scene,policy,family)
    if policy["role"] not in _VISIBLE_ROLES or not (near or body):
        paths(_SOFT_ACTOR,"role_or_crop_not_visible_portrait")
        result["texture"]="role_or_crop_not_visible_portrait"
    elif policy["role"] not in ("ordinary_portrait","emotion_close") or not near:
        # Authored movement/frame scale suppresses invented momentary acting,
        # not identity-neutral appearance or a bag restriction on visible body.
        paths(("expression","physiology","pose","hair_style")+(() if passive_gaze else ("gaze",)),"action_or_wide_crop")
        result["texture"]="action_or_wide_crop"
    if not prefix:return result
    authored=lambda axis: prefix+axis in fields and not _is_new_source(fields[prefix+axis])
    from .optics import is_overhead
    if is_overhead(fields):
        paths(("gaze","expression","physiology","skin_finish","pose"),"overhead_visibility_unknown")
    if _value(fields, "focus") is not None:
        paths(("skin_finish", "gaze", "expression"), "author_focus_plane")
    if _withheld(policy,"eyes") or authored("eyelids"):
        paths(("gaze","expression","physiology"),"author_eye_state")
        result["light"]="author_eye_state"
    if _withheld(policy,"mask"):
        paths(("expression","physiology","skin_finish","hair_style","ornament"),"author_face_coverage")
    if _withheld(policy,"expression") or any(authored(axis) for axis in ("expression","physiology","mouth_expression","brow_expression","cheek_expression","jaw_expression","gaze_expression")):
        paths(("expression","physiology"),"author_expression_or_physiology")
    if _withheld(policy,"gaze") or authored("gaze") or authored("head_pose"):
        paths(("gaze",),"author_gaze_or_orientation")
    if _withheld(policy,"hands") or _withheld(policy,"action"):
        paths(("hand_gesture","pose","expression","physiology")+(() if passive_gaze else ("gaze",)),"author_action_or_contact")
    if _withheld(policy,"ornament") or authored("ornament"):
        paths(("ornament",),"author_accessory_context")
    hair=_map(fields.get(prefix+"hair"))
    if _withheld(policy,"hair") or hair.get("source")!="default:person" or authored("hair_topology") or authored("hair_color"):
        paths(("hair_style",),"author_hair_context")
    if _withheld(policy,"skin") or any(authored(k) for k in ("skin_tone","skin_detail","skin_region")):
        paths(("skin_finish",),"author_skin_context")
    if family in ("face","headshoulders"):paths(("pose","hand_gesture","ornament","hair_style"),"face_crop_no_body_default")
    if family == "headshoulders":paths(("hand_gesture",),"head_shoulders_no_unbound_hands")
    if f["monochrome"] or f["palette"]:result["palette"]="author_color_context"
    if f["light"]:result["light"]="author_light_context"
    if f["text"]:result["production.delivery.text"]="author_text_context"
    if _canvas_mismatch(scene):result["production.delivery.size"]="author_aspect_changed"
    if production.get("cast") or production.get("reference_edits") or scene.get("refs"):
        paths(_SOFT_ACTOR,"author_reference_or_identity")
    return result


def inapplicable_defaults(scene:dict)->dict[str,str]:
    """Narrow invalidation, not merely the complement of new suggestions.

    A current role preference can be different without contradicting an older
    pose or expression. Only confirmed scope change/coupled author facts cancel
    corresponding soft proposals. Caller decides exact ownership and locks.
    """
    policy=classify_scene(scene); f=policy["facts"]; prefix=policy["prefix"]; fields=_map(scene.get("fields")); role=policy["role"]
    result={}
    def paths(axes,reason):
        targets=[prefix] if prefix else _prefixes(fields)
        for target in targets:
            result.update({target+axis:reason for axis in axes})
    def authored(axis):return prefix and _active(fields.get(prefix+axis)) and not _is_new_source(fields[prefix+axis])
    if role in ("environment_establishing","detail_insert","back_view","nonphoto","product_scene","interaction"):
        paths(tuple(axis for axis in _SOFT_ACTOR if axis!="ornament"
                    or role!="environment_establishing"
                    or not _readable_environment_body(scene,policy,_candidate_family(scene))),
              "author_role_or_visibility_changed")
        if role=="nonphoto":
            result.update({path:"author_medium_changed" for path in ("style","texture","light","palette","aesthetics")})
        else:
            result.update({path:"author_role_or_visibility_changed" for path in ("light","palette","texture")})
    if role=="emotion_close" or _candidate_family(scene)=="face":
        paths(("pose","hand_gesture","ornament","hair_style"),"author_face_crop")
    if prefix:
        row = fields.get(prefix+"skin_finish", {})
        # Retire a stale automatic high-detail proposal on a scope downgrade;
        # no author-edit or lock is removed by this policy. The mutation
        # transaction owns retirement and future fresh default selection.
        if _is_new_source(row):
            tiers = (_WIDE_SKIN, _MID_SKIN, _FINE_SKIN)
            current = row.get("value")
            if current == "自然真实皮肤质感，细小毛孔与真实血色，不磨皮。":
                current = _FINE_SKIN
            family = _candidate_family(scene)
            anchors = _map(_value(fields,"layout")).get("anchors")
            downgrade_evidence = (family in (*_BODY_FAMILIES, "environment", "scale", "waist", "threequarter")
                                  or isinstance(anchors, list) and bool(anchors))
            expected = _skin_default_for_frame(scene, policy["owner"], family)
            if downgrade_evidence and current in tiers and tiers.index(current) > tiers.index(expected):
                paths(("skin_finish",), "close_detail_not_visible")
    from .optics import is_overhead
    if is_overhead(fields):
        paths(("gaze","expression","physiology","skin_finish","pose"),"overhead_visibility_unknown")
    if f["eyes"]:
        paths(("gaze","expression","physiology"),"author_eye_state")
    if f["mask"]:
        paths(("expression","physiology","skin_finish","hair_style","ornament"),"author_face_coverage")
    from .default_visual_vetoes import exact_default_vetoes
    if "expression" in exact_default_vetoes(scene) or f["expression"] or any(authored(a) for a in ("expression","physiology","mouth_expression","brow_expression","cheek_expression","jaw_expression")):
        paths(("expression","physiology"),"author_expression_or_physiology")
    if affirmative_actor_goal(scene,"gaze") or authored("head_pose"):
        paths(("gaze",),"author_gaze_or_orientation")
    if prefix and any(r["fact"]=="gaze" and r["state"]=="affirmed" and r["token"] in ("玩手机","看手机","看书","阅读")
           and r["path"] in ("goal",prefix+"action",prefix+"hand_gesture") for r in policy["evidence"]):
        paths(("gaze",),"author_attention_activity")
    if f["hands"] or authored("hand_gesture"):
        paths(("hand_gesture",),"author_hand_contact")
    if authored("action") or any(authored(a) for a in ("body_balance","body_orientation","head_pose","footwork")):
        paths(("pose",),"author_body_motion")
    if f["ornament"] or authored("ornament"):
        paths(("ornament",),"author_accessory_context")
    if f["hair"] or authored("hair_topology") or authored("hair_color") or prefix and _map(fields.get(prefix+"hair")).get("source")!="default:person" and authored("hair"):
        paths(("hair_style",),"author_hair_context")
    if f["skin"] or any(authored(a) for a in ("skin_tone","skin_detail","skin_region")):
        paths(("skin_finish",),"author_skin_context")
    if f["monochrome"]:result["palette"]="author_monochrome"
    if f["special"] and any(r["token"]=="剪影" and r["state"]=="affirmed" for r in policy["evidence"]):
        result["light"]="author_silhouette"
    if f["text"]:result["production.delivery.text"]="author_text_context"
    if _canvas_mismatch(scene):
        result["production.delivery.size"]="author_aspect_changed"
    # Scene-specific soft design is not portable to a different scene/crop.
    from .scene_visual_effects import effect_value, expected_effects
    _, expected = expected_effects(scene, _candidate_family(scene), policy)
    for path in ("light", "depth", "palette"):
        row = fields.get(path, {})
        if _is_new_source(row) and effect_value(path, row.get("value")) and row.get("value") != expected.get(path):
            result[path] = "scene_visual_effect_context_changed"
    return result


def unresolved_author_text(scene:dict) -> bool:
    """Bounded planner residual check for explicit expanded-shot briefs.

    Do not build, apply or infer a fresh plan; only ask the existing literal
    parser which parts of the saved goal it cannot account for. Its proposed
    fields are ignored. Create already has its own actual plan questions.
    """
    from .intent_planner import MAX_TEXT, MAX_CLAUSES, _clauses, _owners, _parse_text
    goal=scene.get("goal")
    if not isinstance(goal,str) or len(goal)>MAX_TEXT or len(_clauses(goal))>MAX_CLAUSES:
        return True
    parsed=_parse_text(goal,_owners(scene))
    return bool(parsed["unresolved"] or parsed["conflicts"])


def propose_defaults(scene:dict, *, candidate_family=None, candidate_shot=None, unresolved_text=False, _policy=None):
    """Pure suggestions for one selected shot, never replace input fields."""
    policy=_policy if _policy is not None else classify_scene(scene); fields=_map(scene.get("fields")); production=_map(scene.get("production")); prefix=policy["prefix"]
    receipt={"version":VERSION,"source":SOURCE,"role":policy["role"],"status":"skipped","applied":[],"skipped":[],"unresolved_author_text":bool(unresolved_text),"actual_image":"not_inspected"}
    if policy["blocked"] or policy["role"] not in (*_VISIBLE_ROLES, "environment_establishing") or not prefix or scene.get("refs") or production.get("cast") or production.get("reference_edits") or production.get("timeline"):
        receipt["skipped"].append({"path":"portrait","reason":"no_fresh_visible_scope_or_required_fact"})
        return {},None,receipt
    family=candidate_family or _candidate_family(scene)
    unsuitable=_incompatible(scene,policy,family)
    fixed=_map(_map(scene.get("coherence")).get("fixed")); additions={}
    def fill(path,value):
        if path in fields or path in fixed or appearance_lock_owner(scene,path):
            reason="author_field_unknown_na_or_protected"
        elif path in unsuitable:
            reason=unsuitable[path]
        else:
            additions[path]={"status":"specified","value":value,"source":SOURCE};return
        receipt["skipped"].append({"path":path,"reason":reason})
    def actor(axis,value):fill(prefix+axis,value)
    # Planned canvas size is independent of the actor's visible local
    # anatomy. Keep old 4:5 explicit-size defaults in their prior scope.
    delivery=None
    canvas=_value(fields,"aspect_ratio")
    size=portrait_canvas_size(canvas)
    ordinary_near=family in _NEAR_FAMILIES and policy["role"]=="ordinary_portrait"
    if (size and (size==portrait_canvas_size(DEFAULT_PORTRAIT_ASPECT) or ordinary_near)
            and "delivery" not in production and not _withheld(policy,"size")):
        delivery={"count":1,"independent":True,"width_px":size[0],"height_px":size[1],"source":SOURCE}
        if ordinary_near and not _withheld(policy,"text") and "negative" not in fields:
            delivery["text"]={"mode":"none"}
        elif ordinary_near:
            receipt["skipped"].append({"path":"production.delivery.text","reason":"author_text_context"})
    else:receipt["skipped"].append({"path":"production.delivery","reason":"author_geometry_or_delivery"})
    def finish():
        receipt["applied"]=[*additions,*(["production.delivery"] if delivery else [])]
        if receipt["applied"]:receipt["status"]="applied"
        return additions,delivery,receipt
    if policy["role"]=="environment_establishing":
        # At an independently readable full-figure scale, omission of
        # additional bags is visible without specifying expression, skin
        # microdetail, footwear, gesture or a new pose. Unknown/offscreen or
        # tiny figures retain their original sparse defaults.
        if not unresolved_text and _readable_environment_body(scene,policy,family):
            if _withheld(policy,"ornament"):
                receipt["skipped"].append({"path":prefix+"ornament","reason":"author_accessory_context"})
            elif not _withheld(policy,"mask"):
                # This one coarse appearance constraint is independent of
                # the general close-portrait role guard above.
                unsuitable.pop(prefix+"ornament",None)
                actor("ornament",_DEFAULT_VALUES["ornament"])
        return finish()
    if policy["role"]=="emotion_close":
        # Clean, neutral skin appearance is distinct from inventing facial
        # expression or body detail. Eyes-closed close-ups may still have visible
        # skin; author skin choices, face coverings and identity locks veto it.
        # Unresolved text with a skin cue is conservatively excluded by
        # _incompatible above. Do not add physical or identity details.
        if family == "face" and not policy["facts"]["special"]:
            actor("skin_finish", _skin_default_for_frame(scene, policy["owner"], family))
        return finish()
    # Independent appearance constraints survive ordinary visible body and
    # action crops. They may not construct a new pose or perform an action.
    near = family in _NEAR_FAMILIES
    body = _visible_body(scene, family)
    ordinary_near = near and policy["role"] == "ordinary_portrait"
    if not ordinary_near and (near or body):
        for axis in ("skin_finish","ornament","hand_gesture"):
            if unresolved_text:
                receipt["skipped"].append({"path":prefix+axis,"reason":"unresolved_author_text"})
            elif axis == "hand_gesture" and not body:
                receipt["skipped"].append({"path":prefix+axis,"reason":"not_known_visible_hands"})
            else:
                value = _skin_default_for_frame(scene, policy["owner"], family) if axis == "skin_finish" else deepcopy(_DEFAULT_VALUES[axis])
                actor(axis,value)
        if not unresolved_text and _passive_hold_gaze(scene,policy,family):
            gaze=deepcopy(_DEFAULT_VALUES["gaze"])
            if candidate_shot and candidate_shot.endswith("-left"):
                gaze["target"]="offscreen:right"
            actor("gaze",gaze)
        return finish()
    # All face- and body-local cues need the selected crop to expose that area.
    if ordinary_near:
        for axis in ("expression","physiology","gaze","pose","hand_gesture","ornament","hair_style","skin_finish"):
            if axis == "physiology":
                receipt["skipped"].append({"path": prefix+axis, "reason":"explicit_physiology_only"})
            elif axis in ("expression", "gaze", "pose", "hair_style"):
                # A scene label and a close crop explain which anatomy is
                # visible, not the action, emotion, eye target or wind state.
                # Preserve author/locked values and action-grounded branches;
                # do not manufacture the same micro-pose in every location.
                receipt["skipped"].append({"path": prefix+axis, "reason":"no_grounded_motion_or_attention"})
            elif unresolved_text:
                receipt["skipped"].append({"path":prefix+axis,"reason":"unresolved_author_text"})
            elif family=="face" and axis in ("hand_gesture","ornament"):
                receipt["skipped"].append({"path":prefix+axis,"reason":"face_crop_no_body_default"})
            else:
                value = _skin_default_for_frame(scene, policy["owner"], family) if axis == "skin_finish" else deepcopy(_DEFAULT_VALUES[axis])
                actor(axis,value)
        # Skin finish already has a concrete, scoped proposal above. A new
        # generic texture instruction says nothing about a visible receiver.
        # Retain legacy lifecycle ownership of the old value, not emission.
    else:
        for axis in _SOFT_ACTOR:receipt["skipped"].append({"path":prefix+axis,"reason":"candidate_crop_not_close_ordinary_portrait"})
    return finish()


def face_read_intent(scene, policy):
    fields = _map(scene.get("fields"))
    prefix = policy["prefix"] or ""
    role = policy["role"]
    # A head turn alone is not a full-body movement. Prefer facial reading
    # only if no authored action/contact or explicit full-frame intent exists.
    body_action = any(_value(fields,prefix+axis) is not None for axis in
                      ("pose","action","hand_gesture","interaction","body_balance","body_orientation","footwork"))
    body_cues = any(row["fact"] == "action" and row["state"] == "affirmed"
                    and row["token"] not in ("回头","回眸","转头","回望","head_pose")
                    for row in policy["evidence"])
    return (role in ("ordinary_portrait","action","emotion_close")
                 and (policy["facts"]["expression"] or policy["facts"]["gaze"]
                      or _value(fields,prefix+"expression") is not None
                      or _value(fields,prefix+"head_pose") in ("正侧面", "头顶朝向镜头", "自然回头，具体转向未指定")
                      or any(row["state"]=="affirmed" and row["token"] in ("回头","回眸","转头","回望") for row in policy["evidence"]))
                 and not body_action and not body_cues and not policy["facts"]["hands"]
                 and not policy["facts"]["back"])


def rank_candidates(pool, count, scene, *, contextual=False, direction_id=None, excluded=None, _design=None):
    """Select legal candidates only. Weight evidence, then explore diversity."""
    policy=classify_scene(scene);role=policy["role"];fields=_map(scene.get("fields"));prefix=policy["prefix"] or ""
    direction = _value(fields, prefix+"gaze")
    target = gaze_column(direction)
    gaze_side_known = direction is not None and target != .5
    preferred={"ordinary_portrait":"portrait","emotion_close":"face","environment_full_figure":"envfull","environment_establishing":"environment","action":"portrait","full_figure":"portrait"}.get(role)
    context_requires_environment = False
    context = None
    if contextual:
        from .atlas_scene_plan import eligible_landmarks
        landmark = eligible_landmarks(scene, policy)
        if landmark and role in ("ordinary_portrait", "environment_full_figure") and policy["exact_scale"] is None and _value(fields, "framing") in (None, "全身", "全景"):
            preferred = "envfull"
        from .scene_visual_effects import scene_context_for
        context = scene_context_for(scene, _design["physical"] if _design else None)[0]
        if context and not policy["blocked"]:
            if role == "ordinary_portrait" and context["environment_preferred"] and _value(fields, "framing") is None:
                preferred = "envfull"
                context_requires_environment = True
            if target == .5 and direction is None and policy["exact_scale"] is None:
                target = context["position"]
    from .portrait_motion import pose_kind, local_object_capture
    from .directions import direction_shot_prior
    author_primary = [row["policy"]["author_primary"] for row in pool
                      if (row.get("policy") or {}).get("author_primary")]
    # The direction is a soft preference, never evidence that an authored
    # first reader is a different target or that it is visible.
    prior = None if author_primary else direction_shot_prior(direction_id)
    face_read = face_read_intent(scene, policy)
    authored_frame = _value(fields,"framing") is not None or policy["exact_scale"] is not None or bool(policy.get("height_domain"))
    from .shot_semantics import frame_axes
    declared_axes = frame_axes(_value(fields,"framing"))
    # Color/medium does not decide subject size. Keep the existing special
    # portrait color/default policy, but ordinary monochrome portraits need
    # the same readable full-figure geometry as ordinary color portraits.
    mono_portrait=(role in ("ordinary_portrait","special_portrait") and not policy["facts"]["special"]
                   and (policy["facts"]["monochrome"] or direction_id=="documentary-monochrome"))
    mechanism_fixed = bool(policy["exact_scale"] is not None or policy.get("height_domain") or declared_axes and declared_axes.body in ("half","three_quarter","head","head_shoulders"))
    if role=="action" and not authored_frame and any(row["id"].split("/")[-1].startswith(("waist-","threequarter-")) for row in pool) and local_object_capture(scene,policy["owner"]):
        preferred = "waist"
    elif face_read and not authored_frame:
        preferred = "waist" if _value(fields,prefix+"head_pose") or policy["facts"]["gaze"] else "face"
    elif prior and role == "ordinary_portrait" and not authored_frame and not face_read and not context_requires_environment:
        preferred = prior["family"]
    if mono_portrait and not authored_frame and not face_read and not context_requires_environment:
        preferred="portrait"
    if author_primary and role == "ordinary_portrait" and not authored_frame:
        kinds = {row["kind"] for row in author_primary if row["status"] == "resolved"}
        if kinds == {"face"}:
            preferred = "face"
        elif "subject" in kinds and "environment" not in kinds:
            preferred = "waist"
    # A resolved explicit first read is stronger than later emphasis, even
    # a standalone positive person-first wording. Unresolved author targets
    # remain conditional rather than being replaced with a default reader.
    if author_primary:
        kinds={r.get("kind") for r in author_primary if r["status"]=="resolved"}
        person_first=bool(kinds and kinds<={"face","subject"})
    else:
        person_first=policy["facts"]["person_first"]
    if (contextual and person_first and role in ("full_figure","ordinary_portrait","environment_full_figure")
            and not face_read and policy["exact_scale"] is None
            and _value(fields,"framing") in (None,"全身","全景")
            and any((r.get("policy") or {}).get("landmark_plan") for r in pool)):
        preferred="portrait"
    if role == "special_portrait" and not authored_frame and not author_primary and any(
            r["fact"] == "special" and r["token"] == "剪影" and r["state"] == "affirmed"
            for r in policy["evidence"]):
        preferred = "waist"
    if role == "back_view" and not authored_frame and not author_primary:
        preferred = "portrait"
    # For a readable stair portrait, select the admitted nearby high view
    # rather than the architectural overview. Respect an explicit camera
    # direction, framing, face-first request, and named first reader.
    from .optics import is_oblique_downward
    camera = _value(fields,"camera.angle")
    stair_candidates = [row for row in pool if row["id"].endswith("/high-right")
                        and .50 <= row["box"][3] <= .65 and row["box"][1]+row["box"][3] >= .88]
    # First reader and coverage are separate. A readable, explicitly bound
    # subject can lead a near stair view without filling a close portrait's
    # box; a different author target or unresolved reader cannot be replaced.
    stair_subject = any((p := (row.get("policy") or {}).get("author_primary", {})).get("status") == "resolved"
                        and p.get("kind") == "subject" for row in stair_candidates)
    near_stair = bool(contextual and not prior and not face_read
        and (not author_primary and not person_first or stair_subject)
        and (camera is None or is_oblique_downward(fields)) and stair_candidates)
    if near_stair:
        preferred = "high"
        if direction is None:
            target=2/3
    placement_preference = (prior["placement"] if prior and direction is None
                            and not _value(fields,"composition") and policy["exact_scale"] is None else None)
    if placement_preference == "center":
        target = .5
    elif placement_preference == "side" and target == .5 and not context_requires_environment:
        if not contextual:
            from .scene_visual_effects import scene_context_for
            context = scene_context_for(scene, _design["physical"] if _design else None)[0]
        target = context["position"] if context and context["position"] != .5 else 1/3
    if any(row["id"].split("/")[-1].startswith("headshoulders-") for row in pool):
        # A centre crop retains the broad shoulder silhouette at the
        # largest compatible scale unless the author requests another side.
        preferred = "headshoulders"
        if direction is None and not _value(fields,"composition"):
            target = .5
    if pose_kind(fields) == "lying" and direction is None:
        target = .5
    if contextual and context is None and not prior and not author_primary and target == .5:
        from .visual_director import walking_space_intent
        if (_design["walk_space"] if _design is not None else walking_space_intent(scene, policy)):
            # Choose a feasible side, not a crop or smaller body by default.
            target = 1/3

    # A soft family prior cannot ask for a partial view excluded by the
    # complete-figure default. Preserve context-driven legal full options.
    families = {row["id"].split("/")[-1].split("-")[0] for row in pool}
    # A proved face-sharp hierarchy prefers a readable *full* portrait
    # over an otherwise environment-preferred default. It is not a crop
    # request and does not override explicit scene-first framing or scale.
    from .portrait_cues import FACE_SHARP_CLAIM
    focus_value=_value(fields,"focus")
    if (not authored_frame and not author_primary and not policy["facts"]["environment_first"]
            and role in ("ordinary_portrait","environment_full_figure","full_figure")
            and "portrait" in families and isinstance(focus_value,str)
            and any(FACE_SHARP_CLAIM.fullmatch(part.strip()) for part in focus_value.split("；"))):
        preferred="portrait"
    if preferred in ("waist", "face", "threequarter", "headshoulders") and preferred not in families:
        preferred = "portrait" if "portrait" in families else "envfull" if "envfull" in families else None
    def features(row):
        x,_,w,h=row["box"]
        return row["id"].split("/")[-1].split("-")[0],x+w/2,h,row["camera.angle"]
    # For an open vista, reserve space for the surroundings. This preference
    # is only for our own soft plans, never for a supplied visual direction.
    vista = (contextual and role == "ordinary_portrait" and not _value(fields, prefix+"gaze")
             and not _value(fields, "composition")
             and re.fullmatch(r"(?:在|位于)?(?:海边|海岸|山谷|山谷里)", str(_value(fields, "scene"))))
    if vista and target==.5:
        target=1/3
    # A bound authored position outranks scene/direction/gaze placement
    # priors. The actual geometry gate still proves it; this merely avoids
    # penalizing a legal centred/side composition against another prior.
    from .shot_language import CENTER, authored_side
    author_composition = _value(fields,"composition")
    if author_composition in (*CENTER,"中心对称","对称构图"):
        target = .5
    elif side := authored_side(author_composition):
        target = 1/3 if side == "左" else 2/3
    elif author_composition in ("左侧留白","左侧大面积留白","右侧留白","右侧大面积留白"):
        target = 2/3 if author_composition.startswith("左") else 1/3
    # A close portrait with no author-bound column should not move the
    # torso inward and then still lose visible height merely for a generic
    # street/scene side prior. Compare like-for-like admitted body crops,
    # not full-figure height or different mechanisms.
    if not author_composition and not gaze_side_known and len(families)==1 and families<= {"waist","threequarter"}:
        center_heights=[h for row in pool for _,x,h,_ in [features(row)]
                        if abs(x-.5)<=1e-8 and (row.get("policy") or {}).get("partial_frame_fit",{}).get("lower_body_boundary")==1.]
        side_heights=[h for row in pool for _,x,h,_ in [features(row)] if abs(x-.5)>1e-8]
        if center_heights and side_heights and max(center_heights)>max(side_heights)+1e-8:
            target=.5

    def reading(row):
        receipt=row.get("policy") or {}
        landmark_plan=receipt.get("landmark_plan")
        primary=receipt.get("author_primary")
        if primary:
            return primary.get("kind") if primary["status"]=="resolved" else "conditional"
        if landmark_plan:
            if landmark_plan.get("primary_status")=="conditional_unbound_author_target":
                return "conditional"
            return "environment" if landmark_plan["primary"]!="figure" else "subject"
        return (receipt.get("planned_geometry") or {}).get("primary_read")

    def admission_failure(row):
        """Only hard authored reading decisions exclude legal alternatives.

        A person-first full-figure landmark proposal uses the existing
        environment-full scale budget for its actual aspect ratio/carrier.
        This is a planned readable figure, not a claim that tall background
        architecture cannot be higher. Explicit scale takes precedence.
        """
        from .shot_semantics import frame_axes, READABLE_FULL_FIGURE_HEIGHT
        authored_axes=frame_axes(_value(fields,"framing"))
        explicit_distance=bool(authored_axes and authored_axes.distance=="远景")
        explicit_open_space=bool(re.fullmatch(r"大面积(?:海天|天空|环境|背景)?留白",
                                              str(_value(fields,"composition"))))
        if (mono_portrait and not person_first and policy["exact_scale"] is None and not policy.get("height_domain")
                and not explicit_distance and not explicit_open_space and pose_kind(fields)!="lying"):
            actual_axes=frame_axes(row.get("framing"))
            if actual_axes and actual_axes.body not in ("half","three_quarter","head","head_shoulders") and (
                    actual_axes.body=="full" or actual_axes.distance in ("全景","远景")):
                if row["box"][3]+1e-9<READABLE_FULL_FIGURE_HEIGHT:
                    return "shot_monochrome_scale"
        if not person_first:
            return None
        receipt=row.get("policy") or {}
        landmark_plan=receipt.get("landmark_plan")
        if reading(row) not in ("subject","face") or landmark_plan and landmark_plan.get("primary")!="figure":
            return "shot_person_first_reader"
        if policy["exact_scale"] is not None or policy.get("height_domain") or explicit_distance or explicit_open_space:
            # An authored distance, exact height or required empty region can
            # still give its first read to a small figure. Priority != scale.
            return None
        if pose_kind(fields)=="lying":
            # A reclining figure's screen height alone does not establish
            # smallness; its admitted horizontal extent is independent.
            return None
        if not landmark_plan:
            actual_axes=frame_axes(row.get("framing"))
            if actual_axes and actual_axes.body not in ("half","three_quarter","head","head_shoulders") and (
                    actual_axes.body=="full" or actual_axes.distance in ("全景","远景")):
                return "shot_person_first_scale" if row["box"][3]+1e-9<READABLE_FULL_FIGURE_HEIGHT else None
            return None  # do not infer full-body height from partial/unknown crop
        figure=next((a for a in landmark_plan["anchors"] if a.get("subject")),None)
        other=[a for a in landmark_plan["anchors"] if a.get("role")=="地标完整可辨"]
        if not figure:
            return "shot_person_first_reader"
        from .figure_scale import full_figure
        if not full_figure(figure) or not other:
            return None
        from .atlas_scene_plan import landmark_figure_height, _ENVELOPES
        from .layout_geometry import _ratio
        ratio=_ratio(fields)
        known=[a["label"] for a in other if a.get("label") in _ENVELOPES]
        if ratio is None or not known:
            return None   # no proven invalid scale, avoid false exclusion
        landmark=max(known,key=_ENVELOPES.__getitem__)
        minimum=round(landmark_figure_height("envfull",ratio,landmark),4)
        return "shot_person_first_scale" if figure["box"][3]+1e-9<minimum else None

    def explain(row):
        family,x,h,_=features(row)
        receipt=row.get("policy") or {}
        primary=receipt.get("author_primary")
        scene_read=reading(row)
        # The preferred framing/role mechanism gets one contribution only.
        # Hierarchy is a binding constraint above, not another copy of the
        # family score. Context is already used in preferred/target selection.
        fit=10 if not mechanism_fixed and preferred and family==preferred else 0
        position_score=10*(1-min(1,abs(x-target)*1.5))
        interval=policy.get("recommended_height")
        # Each admitted landmark family has an independently realizable
        # screen budget. The ordinary role interval must not charge the
        # same alternative choice twice after the mechanism fit penalty.
        if family in ("portrait","envfull") and receipt.get("landmark_plan") and policy["exact_scale"] is None:
            from .atlas_scene_plan import landmark_figure_height, _ENVELOPES
            from .layout_geometry import _ratio
            ratio=_ratio(fields)
            known=[a["label"] for a in receipt["landmark_plan"]["anchors"] if a.get("role")=="地标完整可辨" and a["label"] in _ENVELOPES]
            if known and ratio is not None:
                planned=landmark_figure_height(family,ratio,max(known,key=_ENVELOPES.__getitem__))
                if planned is not None:
                    interval=[round(planned,4),round(planned,4)]
        if not policy.get("height_domain") and family in ("portrait","environment","envfull","landmark","scale","wide","center","high") and (interval and role!="ordinary_portrait" or policy["exact_scale"] is not None):
            distance=(abs(h-policy["exact_scale"]) if policy["exact_scale"] is not None else
                      max(interval[0]-h,h-interval[1],0))
            geometry=position_score+10*(1-min(1,distance/.35))
            geometry_max=20
            geometry_reason="planned_box_position_and_role_height"
        else:
            # A visible partial crop is not the full-body height and is not
            # scored using another family proxy for that absent measurement.
            geometry=position_score
            geometry_max=10
            geometry_reason="planned_box_position_author_height_domain_admitted" if policy.get("height_domain") else "planned_box_position_only"
        lighting=receipt.get("lighting_plan")
        unverified=isinstance(lighting,str) and lighting.startswith(("scene:night_unspecified:","scene:night_shop:"))
        light_reason=("author_light_preserved_not_scored" if _active(fields.get("light"))
                      else "conditional_light_source_not_scored" if unverified
                      else "candidate_lighting_plan_not_scored" if lighting else "unknown_not_scored")
        vista_room=bool(vista and family in ("waist", "portrait", "envfull", "landmark") and abs(x-.5)>.1)
        axes={"intent":{"score":None if mechanism_fixed or not preferred else fit,"max":None if mechanism_fixed or not preferred else 10,
                        "reason":"author_frame_admitted_not_scored" if mechanism_fixed else "preferred_shot_mechanism" if fit else "alternative_or_unspecified_mechanism"},
              "hierarchy":{"score":None,"max":None,"reason":"bound_first_reader" if scene_read in ("face","subject","environment") else "no_bound_reader_evidence"},
              "geometry":{"score":round(geometry,4),"max":geometry_max,"reason":geometry_reason,"gaze_side_known":gaze_side_known},
              "light_color":{"score":None,"max":None,"reason":light_reason,"plan":lighting},
              "context":{"score":None,"max":None,"reason":"vista_negative_space" if vista_room else "context_used_in_mechanism_and_position_not_scored_again"}}
        return {"version":"atlas-ranking-v2","score":round(fit+geometry,4),"axes":axes,"actual_image":"not_inspected",
                "kind":"bounded_heuristic_not_aesthetic_probability","score_scope":"planned_mechanism_and_geometry_fit_only",
                "decision":{"person_first":person_first,"primary_read":scene_read or "conditional",
                            "preferred_family":preferred,"direction_prior":prior,
                            "author_frame_preserved":authored_frame,
                            **({"author_primary":primary} if primary else {})}}

    # Admit before ranking. Exact bound readers win over unresolved ones,
    # and explicitly person-first landmark plans cannot be outvoted by
    # novel environmental shots. A truthful shortfall beats a false match.
    resolved_pool=[r for r in pool if (r.get("policy") or {}).get("author_primary",{}).get("status")=="resolved"]
    remaining=[]
    for row in pool:
        reason=("shot_author_primary_unbound" if resolved_pool and row not in resolved_pool else admission_failure(row))
        if reason is None:
            remaining.append(row)
        elif excluded is not None:
            excluded.append({"id":row["id"],"reason":reason,
                             "status":"conditional" if reason=="shot_author_primary_unbound" else "disabled",
                             "message":{"shot_author_primary_unbound":"已有能绑定作者首读的候选，不用未绑定候选补数。",
                                        "shot_person_first_reader":"人物为主要求实际布局人物首读，不用地标首读或未证明首读的候选补数。",
                                        "shot_person_first_scale":"人物为主要求保留当前画幅与场景下的可读人物尺度，不用远景小人物补数。",
                                        "shot_monochrome_scale":"黑白色彩要求本身不代表远景小人物；未指定远景或人物缩小时保留可读尺度。"}[reason]})
    explanations={r["id"]:explain(r) for r in remaining}
    chosen=[];out=[]
    def score(r):return explanations[r["id"]]["score"]
    def mechanism(r):
        _,_,h,angle=features(r)
        plan=r.get("policy") or {}
        method=plan.get("composition_method") or {}
        return (str(r.get("framing")),round(h,2),str(angle),method.get("id"),plan.get("lighting_plan"))
    while remaining and len(out)<count:
        best_score=max(map(score,remaining))
        # First choice is the absolute best planned fit. Later portraits can
        # trade only a bounded soft preference for a genuinely different
        # actual mechanism: 2.5 points for exact scale/person priority,
        # otherwise 5 (half a mechanism preference). Merely moving into
        # another column can break ties, not jump a better-fit same shot.
        # No novelty points alter intrinsic fit or trade hard author intent.
        if not chosen:
            best=max(remaining,key=score)
        else:
            comparable=[r for r in remaining if score(r)>=best_score-(2.5 if person_first or policy["exact_scale"] is not None else 5)]
            used={mechanism(r) for r in chosen}
            columns={round(features(r)[1],3) for r in chosen}
            def novelty(r):
                _,x,h,angle=features(r)
                separation=min(abs(x-cx)+abs(h-ch)+.25*(angle!=ca) for _,cx,ch,ca in map(features,chosen))
                return (mechanism(r) not in used, score(r),
                        direction is None and round(x,3) not in columns, separation)
            best=max(comparable,key=novelty)
        remaining.remove(best)
        chosen.append(best)
        out.append((best,explanations[best["id"]]))
    return out
