"""Exact owner-scoped propositions reused by planning and final admission.

No inference from arbitrary prose. Quoted, hypothetical and multi-owner
unbound words never become a personal exclusion. A confirmed residual cannot
waive a contradiction proved by these complete clauses.
"""
from dataclasses import dataclass
import re

from .author_facts import field_text, scoped_clauses, EMPTY_HAND_CLAUSE, HAND_REQUIREMENT
from .gaze_semantics import CLOSED_EYELIDS, CLOSED_FACING_CAMERA, retracted_closed_eyelid_spans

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
_SIDE = r"左手|右手|双手|两手"
# An obligation asserts the requested current-frame state, not a new action
# phase or an optional alternative. Preserve the complete raw witness.
# Compose equivalent receiver/orientation forms at the shared fact owner.
_CAMERA_VIEW = r"(?:镜头|相机)"
_FACE_ABSENT = re.compile(r"(?:脸|脸部|面部|正脸)(?:完全)?(?:不可见|不入画|在画外)")
_HEAD_BACK = re.compile(r"后脑勺朝向" + _CAMERA_VIEW)
_BACK = re.compile(r"(?:背(?:对|向)|后脑勺朝向)" + _CAMERA_VIEW)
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


def _hand_state(text, inherited_side=None):
    """Complete actor-local state; only an explicit conjunction supplies an omitted side."""
    core = re.sub(r"^同时", "", _OWNER.sub("", _LABEL.sub("",text)))
    from .author_facts import book_turn_hands
    if core=="空手":
        return "双手","empty"
    if hands:=book_turn_hands(core):
        return ("双手" if len(hands)==2 else {"left":"左手","right":"右手"}[hands[0]]), "engaged"
    from .semantic_domains import hand_gesture_atom
    # A real primary held object is proved by the shared object grammar.
    # Touch or bracing support does not establish a carried object.
    candidates = (core, inherited_side+core) if inherited_side else (core,)
    for word in candidates:
        if match := EMPTY_HAND_CLAUSE.fullmatch(word):
            return match["side"], "empty"
        # Obligation syntax and the two equivalent bilateral owner labels
        # do not change the action or its proved physical object.
        normalized=re.sub(r"^("+_SIDE+r")"+HAND_REQUIREMENT,
                          lambda m: "双手" if m[1]=="两手" else m[1],word)
        normalized=re.sub(r"^(左手|右手|双手)(?:手持)",r"\1持",normalized)
        anonymous=re.match(r"^(?:一只手|另一只手|一手|另一手|手里|手中)",normalized)
        if anonymous:
            normalized="左手"+normalized[anonymous.end():]
        if (atom:=hand_gesture_atom(normalized)) and atom.get("contact") in (None,"hold","pinch"):
            return ("any" if anonymous else {"left":"左手","right":"右手","both":"双手"}[atom["hand"]]), "held"
    return None


def _hand_states(word):
    if one := _hand_state(word):
        return (one,)
    # Only complete asserted operands participate. In particular a temporal
    # sequence (先…随后…), choice, quote or question does not share a current state.
    for link in re.finditer(r"并且|同时|又|且|并|还",word):
        first = _hand_state(word[:link.start()])
        if first and (second := _hand_state(word[link.end():],first[0])):
            return first,second
    return ()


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
    from .author_facts import visual_fact_conflicts
    # The parser, strict compiler and model projection all use the same
    # bounded correction grammar. Current field truth must agree with the
    # explicit replacement; historical clauses cannot oppose a new exclusion.
    correction_conflicts=[]
    from .intent_planner import has_wardrobe_revision
    if unique and has_wardrobe_revision(goal):
        from .intent_planner import _clause_sources, _wardrobe_corrections, _owners
        sources=_clause_sources(goal)
        corrections=_wardrobe_corrections(goal,sources,_owners({"fields":fields}))
        current=field_text(fields,prefix+"clothing")
        resolved=list(goal)
        for part in sources:
            correction=corrections.get(part.offsets[0])
            if not correction or correction.replacement_text is None:
                continue
            if current != correction.replacement_text:
                if correction.replacement:
                    correction_conflicts.append({"code":"request_conflict","path":prefix+"clothing",
                        "message":"服装更正的最终取值与当前字段不一致；请同步修改目标原文或服装字段。",
                        "values":[part.text,current]})
            else:
                for pos in part.offsets:
                    resolved[pos]=" "
        goal="".join(resolved)
    from .temporal_capture import has_temporal_syntax
    if unique and prefix.startswith("subjects.") and isinstance(goal,str) and has_temporal_syntax(goal):
        from .intent_planner import _clause_sources
        from .temporal_capture import groups
        owner=prefix.split(".")[1]
        current_goal=list(goal)
        for group in groups(goal,_clause_sources(goal),[owner]):
            if not (current:=group.current):
                continue
            path=prefix+current.axis
            actual=field_text(fields,path)
            if actual!=current.raw:
                correction_conflicts.append({"code":"request_conflict","path":path,
                    "message":"已选定的当前瞬间与字段不一致；请同步修改目标或该字段。",
                    "values":[current.raw,actual]})
            else:
                for start,end in group.parts:
                    current_goal[start:end]=" "*(end-start)
        goal="".join(current_goal)
    if unique and (retired:=retracted_closed_eyelid_spans(goal)):
        current_goal=list(goal)
        for start,end in retired:
            current_goal[start:end]=" "*(end-start)
        goal="".join(current_goal)
    result=correction_conflicts+vocabulary_conflicts(fields,goal,prefixes)+visual_fact_conflicts(fields,goal,prefixes)
    seen={(r["path"],*r["values"]) for r in result}
    def add(path,a,b,message):
        key=(path,a,b)
        if key not in seen:
            seen.add(key)
            result.append({"code":"request_conflict","path":path,"message":message,"values":[a,b]})
    goal_words=_clauses(goal)
    neg_words=_clauses(field_text(fields,"negative"))
    # Reuse the roster's exact physical/represented scope, rather than
    # letting a previously created cast or prose confirmation certify it.
    if prefixes:
        from .intent_planner import (_ABSENT_LIVE, _entity_scope, _count_details,
            _PRODUCT_MODIFIER, _CARRIER_MODIFIER, _PAST_ACTOR, _EMBEDDED_CARRIER)
        absence = next((word for word in goal_words if _ABSENT_LIVE.fullmatch(word)), None)
        from .visual_method_witness import visible_actors
        if absence and (visible:=visible_actors({"fields":fields})):
            add("subjects",absence,str(len(visible)),"明确要求画面无人，与当前可见真人主体冲突；请移除错误主体或声明其出画。")
        elif (not absence and isinstance(goal,str)
                and (re.search(_EMBEDDED_CARRIER,goal) or any(pattern.search(goal) for pattern in
                     (_PRODUCT_MODIFIER,_CARRIER_MODIFIER,_PAST_ACTOR)))
                and any(str(fields.get(pre+"appearance",{}).get("source","")) in
                        ("default:person","intent:literal","intent:literal + default:person","brief:identity","declared:subject")
                        for pre in prefixes)
                and (visible:=visible_actors({"fields":fields}))):
            # Only generated or previously extracted identity can be
            # invalidated by a nominal product/depiction. An explicitly supplied cast is
            # not erased by a product noun elsewhere in its brief.
            nonlive = next((word for word in goal_words
                            if (scope:=_entity_scope(word)).nominal_nonlive or scope.represented),None)
            if nonlive and _count_details(goal_words)[0] in (0,None):
                add("subjects",nonlive,str(len(prefixes)),"当前原文只证明非真人载体，不能为其补一个真人默认身份；请明确创作主体。")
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
        from .delivery_contract import delivery_pixel_claim
        a=ratios[0]
        for word in goal_words:
            if (m:=delivery_pixel_claim(word, allow_bare=True)) and int(a["w"])*int(m["h"])!=int(a["h"])*int(m["w"]):
                add("aspect_ratio",a[0],word,"明确像素宽高与画幅不一致；请统一交付尺寸和画幅。")
    from .body_contacts import literal_primary_hand_conflicts
    for contact_path,first,second in literal_primary_hand_conflicts(fields,goal,prefixes):
        add(contact_path,first,second,"同一只手同时占用两个不同的主要操作、握持或承托目标；请明确当前动作阶段或分别分配双手。")
    # The same literal route cannot both transmit through and explicitly
    # be completely blocked by its own medium. This endpoint requires no
    # assumptions about the scene's other emitters, layers or actors.
    from .portrait_cues import transmitted_light_relation
    light_words=goal_words+_clauses(field_text(fields,"light"))
    for word in dict.fromkeys(light_words):
        raw=re.sub(r"^(?:光线|布光)[:：]\s*","",word)
        relation=transmitted_light_relation(raw)
        if relation and relation.get("opacity")=="opaque":
            add("light",word,word,"同一明确光路不能穿透其已声明完全不透光的介质；请改为透光材质或明确另一条绕行光路。")
    # Global source and tone constraints are not conditional on a portrait
    # owner. Match the typed origin or equivalent direct receiver relation,
    # never infer a facial key or a color on an unnamed object.
    from .portrait_cues import source_origin_relation, source_direction_evidence, source_axis_conflicts
    from .palette_intent import global_tone_clause
    current_lights=_clauses(field_text(fields,"light"))
    entry=fields.get("light",{})
    value=entry.get("value") if entry.get("status") in _ACTIVE else None
    # The existing simple structured light field owns this exact direction
    # leaf. Do not infer a physical source from an arbitrary title or metadata.
    if isinstance(value,dict) and isinstance(direction:=value.get("direction"),str):
        current_lights.extend(_clauses(direction))
    current_directions=list(source_direction_evidence(current_lights))
    for word in goal_words:
        if source_origin_relation(word):
            for identity,axes,_ in source_direction_evidence([word]):
                if not any(k==identity and all(actual.get(a)==v for a,v in axes.items())
                           for k,actual,_ in current_directions):
                    add("light",word,field_text(fields,"light"),"作者明确的光源方向未保留；请同步修订原文与光位。")
        if tone:=global_tone_clause(word):
            if tone not in {global_tone_clause(w) for w in _clauses(field_text(fields,"palette"))}:
                add("palette",word,field_text(fields,"palette"),"作者明确的整体色调未保留；请同步修订原文与配色。")
    for first,second in source_axis_conflicts(goal_words+current_lights):
        add("light",first,second,"同一明确光源的方向或颜色相互冲突，请明确独立光源角色或选定一致取值。")
    # Complete, scope-bound opposing propositions. Do not convert prose
    # into invented numeric values or treat an aesthetic tradeoff as a law.
    # Whole-frame assertions remain applicable to landscapes and products.
    pairs=(
        ("framing",False,r"(?:禁止|不要|不得|不允许|不进行)(?:自动)?裁切",
         r"(?:自动|后期)(?:裁掉|裁去|裁切掉|裁剪掉)[^，,；;。]+","禁止自动裁切与明确自动裁掉画面元素冲突。"),
        ("scene",False,r"(?:无|没有|不要|禁止出现)(?:任何)?(?:文字|可读文字)",
         r"(?:墙面|墙上|背景|画面|招牌|广告牌|海报)(?:上|中|里)?(?:有|出现|保留)(?:清晰可读的|清晰的|可读的)?文字","明确排除全部文字与实际可读文字载体冲突。"),
        ("light",False,r"(?:无|没有|不出现)(?:任何)?(?:可见)?阴影",
         r"(?:脸上|脸部|面部|墙面|地面)(?:上)?(?:有|出现)?(?:一道|一片|一块)?(?:清晰的?|硬光|硬边)(?:阴影|影子)","全帧明确无阴影与同帧可见阴影冲突。"),
        ("scene",False,r"(?:纯色|单一纯色|均匀纯色)背景",
         r"(?:画面)?背景(?:中|里)?(?:有|出现|保留)(?:密集的?|连续的?|清楚可辨的?)?(?:建筑|房屋|树木|山峰|街道|人群|窗户)","纯色背景与同一背景的明确可辨景物冲突。"),
        ("framing",True,r"(?:人像|人物|主体)(?:占满|充满|几乎占满)(?:整个)?(?:画面高度|画高)",
         r"(?:同时)?(?:画面中)?(?:人物|主体|人像)(?:非常|极其|特别)小","同一主体不能既占满画高又在同一画面中极小。"),
    )
    for path,actor_local,left,right,message in pairs:
        if actor_local and not unique:
            continue
        words=goal_words+_clauses(field_text(fields,path))
        negative=next((w for w in words+neg_words if re.fullmatch(left,w)),None)
        if negative and (positive:=next((w for w in words if re.fullmatch(right,w)),None)):
            add(path,negative,positive,message)
    if not unique:
        return result
    from .frame_visibility import literal_extent_conflicts
    for first,second in literal_extent_conflicts(fields, goal, words=goal_words):
        add("framing",first,second,"明确景别与必须入画或排除的身体部位冲突，请统一可见范围。")
    # The same source-owned, complete route and phase accepted by the
    # planner must survive later field changes. Never infer a route from a
    # noun in the background, or bind an unconfirmed multi-actor clause.
    from .author_facts import PATH_GAZE_PHASE, actor_predicate, walking_atom
    from .intent_planner import _IDENTITY, _predicate_place, _clause_sources, qualified_exterior, _visible_text_clause
    from .portrait_cues import DRIFT, local_light_relation
    def require_literal(path, raw):
        current=field_text(fields,path)
        if raw not in _clauses(current):
            add(path,raw,current,"明确的主体动作或物理关系未保留在当前字段；请同步修订原文与字段。")
    # Known everyday activities and their support are source-owned too.
    # Reuse the resolver rather than certifying a previously parsed report
    # after someone changes its activity, footwork or location.
    from .author_facts import DAILY_ACTIVITY,TIPTOE_REACH,daily_activity_parts
    if isinstance(goal,str) and (DAILY_ACTIVITY.search(goal) or TIPTOE_REACH.search(goal)):
        from .intent_planner import _front_actor_place,_request_actor_start,_actor_predicate_with_place,_unique_actor_scope,_owners
        sources=_clause_sources(goal)
        owners=_owners({"fields":fields})
        affirmed=[(i,i+len(w)) for i,w,q in scoped_clauses(goal)
                  if not q and w==goal[i:i+len(w)]]
        for part in sources:
            word=part.text
            if not any(a<=part.offsets[0] and part.offsets[-1]<b for a,b in affirmed):
                continue
            identity=_IDENTITY.match(word,_request_actor_start(word))
            front=_front_actor_place(word)
            if not (identity or front or _unique_actor_scope(sources,part,owners)):
                continue
            start=front[0].end() if front else identity.end() if identity else 0
            predicate,place=_actor_predicate_with_place(word,start,prefix,allow_bare=bool(identity))
            if not predicate or not (parts:=daily_activity_parts(predicate.text)):
                continue
            if front:
                require_literal("scene",word[:front[1]])
            elif place:
                require_literal("scene",place.group())
            for axis,raw,_ in parts:
                path=prefix+axis
                if axis=="action":
                    normalize=lambda w:re.sub(r"^(?:正在|正)","",w)
                    if any(normalize(w)==normalize(raw) for w in _clauses(field_text(fields,path))):
                        continue
                require_literal(path,raw)
    # An admitted pronoun-owned exact hand operand may not disappear or
    # silently change its contact object during a later scene transaction.
    from .gaze_semantics import BOUND_ACTOR_PRONOUN
    if isinstance(goal,str) and any(BOUND_ACTOR_PRONOUN.match(word) for word in goal_words):
        from .intent_planner import _owners, source_pronoun_hand
        sources=_clause_sources(goal)
        owners=_owners({"fields":fields})
        current_hands=_clauses(field_text(fields,prefix+"hand_gesture"))
        for part in sources:
            if part.text not in goal_words or not BOUND_ACTOR_PRONOUN.match(part.text):
                continue
            if bound:=source_pronoun_hand(goal,sources,part,owners):
                start,_=bound
                if part.text not in current_hands and part.text[start:] not in current_hands:
                    add(prefix+"hand_gesture",part.text,field_text(fields,prefix+"hand_gesture"),
                        "明确指代人物的实际手部接触与当前字段不一致；请同步修订原文和字段。")
    # A complete static body predicate may follow an open
    # physical place. Reuse the literal actor/source parser at final
    # admission rather than rediscovering a venue from a substring.
    from .author_facts import manner_core
    from .body_vocabulary import STATIC_POSE_TOKEN, static_pose_literal, static_pose_entails, body_value_facts
    if isinstance(goal,str) and STATIC_POSE_TOKEN.search(goal):
        from .intent_planner import _unique_actor_scope, _owners
        from .goal_claims import local_question
        from .author_facts import clause_modality
        from .semantic_domains import pose_atom, location_atom, pieces
        sources=_clause_sources(goal)
        owners=_owners({"fields":fields})
        for part in sources:
            word=part.text
            if (not STATIC_POSE_TOKEN.search(word) or local_question(goal,part.offsets[0],word)
                    or clause_modality(word)):
                # The lexer may split away a local question mark. Recheck
                # the original author scope, just as the planner does.
                continue
            start=0
            identity=_IDENTITY.match(word)
            scope=_unique_actor_scope(sources,part,owners)
            # A same-clause explicit identity is its own antecedent;
            # the shared scope helper returns None rather than True for it.
            if scope is False or (scope is None and not identity):
                continue
            if identity:
                start=identity.end()
            place=_predicate_place(word,start)
            if place:
                start=place.end()
            predicate=actor_predicate(word,start,prefix)
            if not predicate or predicate.axis!="pose" or not (required:=static_pose_literal(manner_core(predicate.text))):
                continue
            path=prefix+"pose"
            current=field_text(fields,path)
            actual_keys=set()
            # A broad actual state cannot prove a specialized support
            # topology (e.g. a generic kneel cannot replace one knee).
            parent_key={"standing":"standing","seated":"seated","crouching":"squat",
                        "kneeling":"kneel","lying":"lying"}
            for token,_,_ in pieces(current):
                if literal:=static_pose_literal(manner_core(token)):
                    actual_keys.add(literal.body_key)
                elif (state:=pose_atom(token)) in parent_key:
                    actual_keys.add(parent_key[state])
            if not any(static_pose_entails(key,required.body_key) for key in actual_keys):
                actual_keys.update(key for axis,key in body_value_facts("pose",fields.get(path,{}).get("value"))
                                   if axis=="body")
            if not any(static_pose_entails(key,required.body_key) for key in actual_keys):
                add(path,predicate.text,current,"作者明确的身体姿态与当前姿态不相容或未保留；不得以通用姿态替换具体支撑状态。")
            if place and (expected:=location_atom(place.group())):
                actual=field_text(fields,"scene")
                places=[a[0] for token,_,_ in pieces(actual) if (a:=location_atom(token))]
                if expected[0] not in places:
                    add("scene",place.group(),actual,"作者的明确地点与当前场景不一致；不得把身体姿态谓词并入地点。")
    # A complete opening creative actor carries only a grammatical gender
    # and the explicitly declared location, never an external identity.
    from .intent_planner import initial_locative_actor, _FEMALE_CUE, _MALE_CUE
    if (isinstance(goal,str) and re.match(r"\s*(?:她|他)(?:在|位于|于)",goal)
            and (initial:=initial_locative_actor([part.text for part in _clause_sources(goal)]))):
        gender,place=initial
        actual=field_text(fields,prefix+"appearance")
        expected,opposite=(_FEMALE_CUE,_MALE_CUE) if gender=="她" else (_MALE_CUE,_FEMALE_CUE)
        if not expected.search(actual) or opposite.search(actual):
            add(prefix+"appearance",gender,actual,"明确的首句创作主体性别与当前人物字段不一致。")
        require_literal("scene",place)
    # A source-proved qualifying parenthesis is not a generic negation
    # scan across quotes. Reprove the same complete actor/venue relation.
    if isinstance(goal,str) and ("（" in goal or "(" in goal or re.search(r"画(?:面|内)[左右上下](?:侧|边)",goal)):
        for part in _clause_sources(goal):
            if (part.text.startswith(("画面","画内")) and _visible_text_clause(part.text)=="scene"):
                from .semantic_domains import pieces
                current_scene=field_text(fields,"scene")
                if current_scene and not any(actual==part.text for actual,_,_ in pieces(current_scene)):
                    add("scene",part.text,current_scene,"明确的画内文字载体未保留在当前场景字段。")
            if qualified:=qualified_exterior(part.text):
                _,relation,_=qualified
                require_literal("scene",relation["venue"])
                require_literal("scene",relation["outer"])
                require_literal("negative",relation["excluded"])
                require_literal(prefix+"pose",relation["verb"][0]+"着")
                # A retained correct exterior cannot coexist with an
                # independently asserted same-venue interior location.
                interior=r"(?:在|位于)?"+re.escape(relation["venue"])+r"(?:的)?(?:里面|内部|内)"
                for current in _clauses(field_text(fields,"scene")):
                    if re.fullmatch(interior,current):
                        add("scene",relation["outer"],current,"同一人物不能同时位于同一场地墙外和内部。")
    from .author_facts import BOOK_PAGE_TURN, chair_book_activity, excluded_local_objects
    from .semantic_domains import page_corner_claim, page_corner_value, current_book_turn, book_turn_before
    from .intent_planner import _unique_actor_scope, _owners
    if any(BOOK_PAGE_TURN.fullmatch(word) or chair_book_activity(word) or page_corner_claim(word) for word in goal_words):
        sources=_clause_sources(goal)
        owners=_owners({"fields":fields})
        for part in sources:
            word=part.text
            activity=chair_book_activity(word)
            corner=page_corner_claim(word)
            turn=BOOK_PAGE_TURN.fullmatch(word)
            if not (turn or activity or corner) or not _unique_actor_scope(sources,part,owners):
                continue
            bound_corner=bool(corner and ("书页" in corner["target"] or book_turn_before(sources,part,owners)))
            if turn:
                require_literal(prefix+"action",word)
            if activity:
                require_literal(prefix+"pose",word[slice(*activity[0])])
                require_literal(prefix+"action",word[slice(*activity[1])])
            if bound_corner:
                require_literal(prefix+"hand_gesture",page_corner_value(word))
                if "书页" not in corner["target"] and not current_book_turn(field_text(fields,prefix+"action")):
                    add(prefix+"action",word,field_text(fields,prefix+"action"),"书页一角的关联依赖当前翻书动作，不能移除其实际对象。")
            if (turn or activity or bound_corner) and "book" in excluded_local_objects(fields,goal):
                add(prefix+"action",word,"书本排除","书页接触和翻书动作不能与同一实际书本排除同时成立。")
    from .shot_language import shadow_diagonal_claim, shadow_diagonal_carrier, shadow_diagonal_rendering, shadow_face_position
    from .intent_planner import _unique_actor_scope, _owners
    for word in goal_words:
        if shadow_diagonal_claim(word):
            if ("对角线构图" not in _clauses(field_text(fields,"composition"))
                    and not shadow_diagonal_rendering(fields,goal=goal)):
                require_literal("composition","对角线构图")
            require_literal("light",word)
            if not shadow_diagonal_carrier(fields,goal=goal):
                add("light",word,field_text(fields,"light"),"明确的阴影斜边需要保留唯一实际受光面，不能被排除或替换。")
        if shadow_face_position(word):
            sources=_clause_sources(goal)
            matching=[part for part in sources if part.text==word]
            if len(matching)==1 and _unique_actor_scope(sources,matching[0],_owners({"fields":fields})):
                require_literal("light",word)
                for current in _clauses(field_text(fields,"light"))+goal_words:
                    if shadow_face_position(current) not in (None,shadow_face_position(word)):
                        add("light",word,current,"同一人物面部不能同时位于同一阴影边缘之外和阴影内部。")
                if shadow_face_position(word):
                    from .portrait_cues import face_receiver_state
                    actor=prefix.split(".")[1] if prefix.startswith("subjects.") else "main"
                    if face_receiver_state({"fields":fields,"goal":goal},actor,visible_face=True)!="visible":
                        add("light",word,"面部不可确认","明确的脸部与阴影边界关系需要已知可见面部。")
                    for path in ("pose","head_pose","body_orientation","framing"):
                        current=field_text(fields,path if path=="framing" else prefix+path)
                        if any(_FACE_ABSENT.fullmatch(part) or _HEAD_BACK.fullmatch(part) for part in _clauses(current)):
                            add("light",word,current,"明确的脸部与阴影边界关系需要可见面部。")
    from .atlas_scene_plan import landmark_background_blur_claim
    from .portrait_cues import FACE_SHARP_CLAIM, FACE_SOFT_CLAIM
    from .palette_intent import accessory_accent_claim
    focus_words=_clauses(field_text(fields,"focus"))
    for word in goal_words:
        if soft:=landmark_background_blur_claim(word):
            require_literal("scene",soft["place"])
            require_literal("focus",word)
            from .author_facts import excluded_carriers
            if soft["target"] in excluded_carriers(fields,goal):
                add("scene",word,soft["target"],"已指定实际背景载体，不能同时排除同一载体。")
        if FACE_SHARP_CLAIM.fullmatch(word) or accessory_accent_claim(word):
            from .intent_planner import _unique_actor_scope, _owners
            sources=_clause_sources(goal)
            matching=[part for part in sources if part.text==word]
            if len(matching)==1 and _unique_actor_scope(sources,matching[0],_owners({"fields":fields})):
                if FACE_SHARP_CLAIM.fullmatch(word):
                    require_literal("focus",word)
                    for current in focus_words+goal_words:
                        if FACE_SOFT_CLAIM.fullmatch(current):
                            add("focus",word,current,"同一面部不能同时作为最清晰区域和失焦区域。")
                    from .portrait_cues import face_receiver_state
                    actor=prefix.split(".")[1] if prefix.startswith("subjects.") else "main"
                    if any(_BACK.fullmatch(_OWNER.sub("",part)) or part=="背影"
                           for part in goal_words+_clauses(field_text(fields,prefix+"body_orientation"))):
                        if face_receiver_state({"fields":fields,"goal":goal},actor,visible_face=True)!="visible":
                            add("focus",word,"背对镜头","面部最清晰与当前背向人物缺少可见脸部证明，请明确回头或改选焦点。")
                    for path in ("pose","head_pose","body_orientation","framing"):
                        current=field_text(fields,path if path=="framing" else prefix+path)
                        if any(_FACE_ABSENT.fullmatch(part) or _HEAD_BACK.fullmatch(part) for part in _clauses(current)):
                            add("focus",word,current,"已经指定面部清晰焦点，当前可见面部被排除。")
                elif accent:=accessory_accent_claim(word):
                    require_literal(prefix+"ornament",accent["item"])
                    require_literal(prefix+"garment_palette",word)
                    for neg in neg_words+goal_words:
                        if re.fullmatch(r"(?:不要|禁止|不戴|不佩戴|不使用|不出现)"+re.escape(accent["item"]),neg):
                            add(prefix+"ornament",word,neg,"明确强调色载体与同一佩戴物排除冲突。")
    from .semantic_domains import garment_layer, main_garment, wardrobe_color_claim
    from .intent_planner import _WEAR
    wardrobe_context=False
    slots={}
    for word in goal_words:
        if (optical:=local_light_relation(word)) and optical["kind"] in ("emitter_color","reflected_appearance"):
            # Re-prove the same unique actor from the goal, independently of
            # the current field. Removal of a proved behind-actor reflection
            # must not remove its own check; ambiguous references remain
            # pending rather than being interpreted as physical constraints.
            reference=optical.get("actor")
            if reference:
                from .intent_planner import _clause_sources, _unique_actor_scope, _BOUND_PRONOUN, _owners
                sources=_clause_sources(goal)
                matching=[part for part in sources if part.text==word]
                bound=len(matching)==1 and _unique_actor_scope(
                    sources,matching[0],_owners({"fields":fields}),_BOUND_PRONOUN.fullmatch(reference))
            else:
                bound=True
            if bound:
                require_literal("light",word)
        if wardrobe_color_claim(word):
            from .intent_planner import _clause_sources, _unique_actor_scope, _owners
            sources=_clause_sources(goal)
            matching=[part for part in sources if part.text==word]
            if len(matching)==1 and _unique_actor_scope(sources,matching[0],_owners({"fields":fields})):
                require_literal(prefix+"clothing",word)
        if main_garment(word):
            require_literal(prefix+"clothing",word)
            wardrobe_context=True
        wear_start=_IDENTITY.match(word)
        if re.match(_WEAR,word[wear_start.end():] if wear_start else word):
            wardrobe_context=True
        if (layer:=garment_layer(word)) and (not word.startswith("脚踩") or wardrobe_context):
            require_literal(prefix+"clothing",word)
            if layer[0] in slots and slots[layer[0]]!=word:
                add(prefix+"clothing",slots[layer[0]],word,"同一服装层指定不同衣物；请明确叠穿顺序或选定当前服装。")
            slots.setdefault(layer[0],word)
            wardrobe_context=True
        if phase:=PATH_GAZE_PHASE.fullmatch(word):
            require_literal(prefix+"action",phase["phase"])
            require_literal(prefix+"gaze",phase["gaze"])
        if (drift:=DRIFT.fullmatch(word)) and drift["passive"]:
            require_literal("motion",word)
        # Exact standalone path verb or one whose beginning is anchored by
        # the very same identity and location grammar used during planning.
        if "沿" not in word:
            continue
        start=0
        if identity:=_IDENTITY.match(word):
            start=identity.end()
            if place:=_predicate_place(word,start):
                start=place.end()
        if start<len(word) and (predicate:=actor_predicate(word,start,prefix)) and predicate.axis=="action" and walking_atom(predicate.text)=="walk_along_wall":
            require_literal(prefix+"action",predicate.text)
    # "双手未扶栏杆" excludes a hand support relation, not a torso
    # leaning pose or unrelated hand/object interaction.
    from .author_facts import HAND_SUPPORT_EXCLUSION, LOCAL_LEG_LOAD, LOCAL_LEG_FLEX
    from .intent_planner import _actor_location
    for word in goal_words:
        if LOCAL_LEG_LOAD.fullmatch(word):
            require_literal(prefix+"body_balance",word)
        if LOCAL_LEG_FLEX.fullmatch(word):
            require_literal(prefix+"footwork",word)
        if "靠在" in word and (identity:=_IDENTITY.match(word)) and (localized:=_actor_location(word,identity.end())) and localized.role in ("靠在","倚靠在","斜靠在"):
            a,b=localized.predicate
            require_literal(prefix+"pose",word[a:b])
            a,b=localized.anchor
            require_literal("scene",word[a:b])
    from .semantic_domains import hand_endpoint_atoms
    surface_ids={"栏杆":"railing","扶手":"handrail","墙面":"wall","墙":"wall"}
    exclusions=[]
    for word in goal_words+_clauses(field_text(fields,"negative")):
        if m:=HAND_SUPPORT_EXCLUSION.fullmatch(word):
            sides={"left","right"} if m["hand"] in ("双手","两手") else {"left"} if m["hand"]=="左手" else {"right"}
            exclusions.append((sides,surface_ids[m["target"]],word))
    if exclusions:
        for word in goal_words+_clauses(field_text(fields,prefix+"hand_gesture")):
            for side,axis,target,role,_ in hand_endpoint_atoms(word):
                if role=="surface" and axis in ("contact.support","hold"):
                    for sides,excluded,raw in exclusions:
                        if side in sides and target==excluded:
                            add(prefix+"hand_gesture",raw,word,"已明确排除该手对结构的扶持，不能同时要求同侧手承担该接触。")
    from .portrait_motion import support_phase_conflicts
    support_phase_conflicts(fields, goal_words, prefix, add)
    # One named-light/motion conflict path for both intent planning and
    # strict final admission; use the real actor and current crop.
    from .portrait_cues import portrait_conflicts, hair_receiver_conflict
    scene = {"fields": fields, "goal": goal}
    actor = "main" if prefix == "character." else prefix.split(".")[1]
    portrait_conflicts(light_words,
                       goal_words + _clauses(field_text(fields, "weather")),
                       goal_words + _clauses(field_text(fields, "motion")), add,
                       framing=field_text(fields, "framing"),
                       scene=scene, actor=actor,
                       movement=goal_words + [field_text(fields, axis) for axis in
                                              ("weather", "motion", prefix + "action", prefix + "pose")])
    if pair := hair_receiver_conflict(scene, prefix):
        from .author_facts import HAIR_ADJUST
        message = ("当前主体已声明无发，不能同时要求整理不存在的头发。" if HAIR_ADJUST.fullmatch(pair[1])
                   else "当前主体已声明无发，不能同时要求该主体发丝随风飘动。")
        add(prefix+"hair", pair[0], pair[1], message)
    # Explicit headwear exclusion is bound to the actual actor. A depicted
    # person's hat does not supply that actor's ornament.
    from .author_facts import HEADWEAR_EXCLUSION, HEADWEAR_POSITIVE
    from .intent_planner import _BOUND_PRONOUN, _clause_sources, _unique_actor_scope, _owners
    hats=[]
    for word in _clauses(field_text(fields,"negative"))+goal_words:
        tail=word
        if pronoun:=_BOUND_PRONOUN.match(word):
            tail=word[pronoun.end():]
            if not HEADWEAR_EXCLUSION.fullmatch(tail):
                continue
            sources=_clause_sources(goal)
            current=[part for part in sources if part.text==word]
            if len(current)!=1 or not _unique_actor_scope(sources,current[0],_owners({"fields":fields}),pronoun):
                continue
        if exclusion:=HEADWEAR_EXCLUSION.fullmatch(tail):
            hats.append((exclusion["hat"],word))
    if hats:
        for path in (prefix+"ornament",prefix+"clothing"):
            for word in _clauses(field_text(fields,path)):
                if actual:=HEADWEAR_POSITIVE.fullmatch(word):
                    for excluded,raw in hats:
                        if excluded=="帽子" or actual["hat"]==excluded:
                            add(path,raw,word,"同一实际人物已要求不佩戴该帽饰，当前衣饰字段与其冲突。")
    words=goal_words+_clauses(field_text(fields,prefix+"hand_gesture"))+_clauses(field_text(fields,prefix+"action"))
    held,empty={},{}
    for word in words:
        for owner,state in _hand_states(word):
            table = held if state in ("held","engaged") else empty
            for side in ("左手","右手") if owner in ("双手","两手") else (owner,):
                table.setdefault(side,word)
    for side in sorted(held.keys() & empty.keys()):
        add(prefix+"hand_gesture",held[side],empty[side],"同一侧手同时要求持物或操作物件和空手；请明确接触关系。")
    if "any" in held and {"左手","右手"} <= empty.keys():
        add(prefix+"hand_gesture",held["any"],empty["左手"],"明确至少一只手持物与双手空着互斥；不能凭空分配左右手。")
    # Exact known target-directed gaze can be present solely in a retained
    # literal goal. Accepting prose cannot make it coexist with closed eyes.
    from .goal_claims import _gaze_literal, control_value
    def literal(word):
        return _OWNER.sub("",_LABEL.sub("",word))
    for word in goal_words:
        phrase=literal(word)
        if CLOSED_FACING_CAMERA.fullmatch(phrase):
            # Both source-owned constraints must survive replay.
            from .author_facts import head_facing_literal
            lids=fields.get(prefix+"eyelids",{}).get("value")
            head=fields.get(prefix+"head_pose",{}).get("value")
            if not isinstance(lids,dict) or lids.get("state")!="closed":
                add(prefix+"eyelids",word,str(lids),"原文明确闭眼，不能在回放中改为睁眼或丢失。")
            if not head_facing_literal(head):
                add(prefix+"head_pose",word,str(head),"原文明确朝向镜头，不能在回放中丢失此朝向。")
            continue
        if (closure:=CLOSED_EYELIDS.match(phrase)) and _gaze_literal(phrase[closure.end():]) is not None:
            add(prefix+"gaze",word,word,"明确闭眼与注视外部目标互斥；朝向目标但闭眼可以保留。")
    gaze=fields.get(prefix+"gaze",{})
    actual=control_value(prefix+"gaze",gaze)
    if isinstance(gaze.get("value"),dict):
        from .gaze_semantics import GAZE_LOCATION_TARGETS
        if actual not in ("camera:lens","offscreen:left","offscreen:right","offscreen:up","offscreen:down",*GAZE_LOCATION_TARGETS):
            actual=None
    gaze_goal=next((w for w in goal_words if _gaze_literal(literal(w)) is not None),None)
    closed=next((w for w in goal_words+_clauses(field_text(fields,prefix+"eyelids"))
                 +_clauses(field_text(fields,prefix+"expression")) if CLOSED_EYELIDS.fullmatch(literal(w)) or CLOSED_FACING_CAMERA.fullmatch(literal(w))),None)
    if not closed:
        for axis,key in (("eyelids","state"),("expression","lids")):
            row=fields.get(prefix+axis,{})
            value=row.get("value")
            if row.get("status") in _ACTIVE and isinstance(value,dict) and value.get(key)=="closed":
                closed=value.get("description","双眼闭合")
                break
    if (gaze_goal or actual) and closed:
        add(prefix+"gaze",closed,gaze_goal or actual,"已明确双眼闭合，不能同时注视外部目标。")
    direct_goal=next((w for w in goal_words if _gaze_literal(literal(w))=="camera:lens"),None)
    direct=bool(direct_goal) or actual=="camera:lens"
    pose_words=goal_words+_clauses(field_text(fields,prefix+"pose"))+_clauses(field_text(fields,prefix+"head_pose"))+_clauses(field_text(fields,prefix+"body_orientation"))
    if direct and any(_BACK.fullmatch(literal(w)) for w in pose_words) and (absent:=next((w for w in pose_words if _FACE_ABSENT.fullmatch(literal(w))),None)):
        # Only a definitely unavailable face plus stated rear view; do not
        # reject an ordinary body-back turn or infer a mirror from no source.
        add(prefix+"gaze",absent,direct_goal or "camera:lens","已明确背对镜头且脸完全不可见，不能同时直接注视镜头。")
    return result
