"""Opt-in literal routing for dense, finished single-frame art briefs.

The bounded grammar classifies whole clauses, not arbitrary keyword hits.
Unknown or conditional wording remains in the goal and requires review; a
catalog match is a suggestion, never permission to apply recipe defaults.
"""
from __future__ import annotations

from collections import Counter
import re

from .core.literal_text import _unquoted_characters
from .mature_catalog import (effect_hint, registry_index, catalog_options, pending_catalog_options)

MATURE_SOURCE = "intent:literal + mature"

def mature_scene(scene: dict) -> bool:
    return any(row.get("source") in (MATURE_SOURCE, "default:mature:portrait")
               for row in scene.get("fields", {}).values() if isinstance(row,dict))

# Finite author affirmation prefix, never stripped from questions/quotes or
# negated phrases. Keep the actual utterance verbatim in the source field.
_AFFIRM = r"(?:(?:明确(?:要求)?|要求|必须|务必)\s*)?"
_HEAD_SHOULDER = _AFFIRM + r"(?:近距离)?头肩(?:特写|近景|近摄)"
_HAIR_ORNAMENT = _AFFIRM + (
    r"(?:(?:头戴|佩戴|配戴|戴着)?(?:(?:华丽|精致|古风|传统|金属雕花|宝石|流苏)(?:的)?){0,3}(?:发饰|头饰)"
    r"|金属雕花[、与和]宝石(?:和|与|、)流苏发饰)"
)
_NO_HAIR_ORNAMENT = _AFFIRM + (
    r"(?:(?:不要|禁止|不出现|不戴|不佩戴|不允许|勿|别|避免|无|不使用)"
    r"(?:佩戴|出现|使用)?(?:任何|所有)?(?:发饰|头饰))"
)
_VISIBLE_SKIRT = _AFFIRM + (
    r"(?:裙摆(?:必须|务必)?(?:完整|全部)(?:入画|可见|出现在画面(?:中|内))"
    r"|(?:完整|全部)呈现裙摆|(?:完整|全部)裙摆(?:入画|可见))"
)

# (whole-clause pattern, destination, exact catalog equivalent if proven).
# Values are literal rather than defaults from a method's parameter schema.
_RULES = [
    (r"电影感(?:肖像|人像|摄影)", "style", "atl-12-a13fcf090379"),
    (r"(?i:3d摄影|3d渲染|轻写实3d摄影)|轻写实三维摄影|专业人像摄影质感", "style", None),
    (r"(?:(?:暗色|深色|黑色|浅色|纯色|中性(?:色|灰)?)(?:摄影|花卉|棚拍|虚化|模糊)?|花卉)背景", "scene", None),
    (r"繁花元素作为虚化点缀出现在画面边缘|(?:花瓣|花卉|繁花)(?:虚化|朦胧)(?:点缀)?(?:于|在)?画面边缘", "scene", None),
    (_HEAD_SHOULDER, "framing", "atl-02-d75a4d2a92ee"),
    (r"(?:胸上近景|半身|全身|七分身|面部特写|脸部特写|大特写|近景|远景)", "framing", None),
    (r"(?:近距离)?人物特写(?:呈现)?", "framing", "atl-02-d75a4d2a92ee"),
    (r"非对称(?:夸张视角|构图|布局)|不对称构图", "composition", "atl-23-725c9f8d4f6d"),
    (r"居中构图|中心构图|对称构图|三分线构图", "composition", None),
    (r"强透视构图|夸张透视构图|强烈透视构图", "composition", None),
    (r"正面镜头|镜头正面", "camera.angle", None),
    (r"(?:双眼|眼神|目光)(?:锐利有神|锐利|凌厉有神|凌厉|坚定有神)", "@gaze_expression", None),
    (r"直视镜头|看向镜头|注视镜头|对视镜头", "@gaze", "atl-22-0f5621eff52b"),
    (r"她?姿态(?:慵懒|自然|松弛|优雅)|慵懒姿态", "@pose", None),
    (r"(?:左手|右手)?(?:食指|指尖|手指)(?:轻轻|轻)?(?:放在(?:下)?嘴唇上|轻触(?:下)?(?:嘴唇|唇)|触碰(?:下)?(?:嘴唇|唇))", "@hand_gesture", None),
    (r"(?:浓密)?(?:凌乱|散乱)?(?:飘逸|飘动)?(?:的)?(?:长发|黑发)(?:自然垂落)?(?:、发丝随风扬起)?|发丝肌理真实、根根分明|发丝随风扬起", "@hair", None),
    (r"肌肤白皙如玉|肤色白皙|肌肤白皙", "@skin_tone", None),
    (r"真实皮肤肌理自然可见|真实自然的皮肤纹理|自然皮肤肌理", "@skin_finish", "ds-27-skin-finish"),
    (r"五官精致清晰|五官清晰", "@appearance", None),
    (r"气质(?:忧郁|慵懒|优雅|清冷|疏离)(?:、(?:忧郁|慵懒|优雅|清冷|疏离))*", "mood", None),
    (r"典雅高级情绪氛围|纯欲氛围", "mood", None),
    (_HAIR_ORNAMENT, "@ornament", None),
    (_AFFIRM + r"(?:身着|身穿|穿着)?(?:层叠垂坠(?:的)?)?(?:华丽|精致)?古风(?:服饰|衣装|衣袍|装束)", "@clothing", None),
    (_AFFIRM + r"古风(?:造型|风格)", "style", None),
    (r"衣料褶皱繁复清晰|衣料褶皱清晰", "@clothing_detail", None),
    (r"层叠垂坠(?:的)?衣领|层叠叠领|层叠垂坠叠领", "@clothing_detail", None),
    (r"衣领边缘刺绣|衣缘刺绣", "@garment_pattern", None),
    (r"(?:侧上方)?伦勃朗(?:式)?光(?:从画面一侧强烈照亮面部与肩颈)?", "light", "atl-05-c808a8a8d8cf"),
    (r"(?:形成)?高反差明暗对比|强明暗对比|高反差布光", "light", None),
    (r"面部精准对焦|眼部精准对焦|主体超清晰", "focus", None),
    (r"浅景深(?:背景虚化突出人物主体|背景虚化)?|虚化背景|背景虚化|模糊背景|背景模糊", "focus", "atl-09-c0cf259a2251"),
    (r"古旧冷调雾感胶片滤镜|冷调胶片滤镜", "grading", None),
    (r"浅色调与深色调交织|局部通透高光|深色压暗|亮色提亮", "grading", None),
    (r"低饱和暗调|低饱和配色", "palette", "atl-06-d3ccce0b5d3d"),
    (r"轻微胶片颗粒|细微胶片颗粒", "post", "precision-post-luminance-grain"),
    (r"局部锐化", "post", None),
    (r"层次丰富写意|现场感|光影美学|精致光影|高细节", "aesthetics", None),
]
_COMPILED = [(re.compile(pattern), path, catalog_id) for pattern, path, catalog_id in _RULES]
# New exact surface literals. These are not catalogue selections, nor
# licence to reinterpret earlier saved previews under a different grammar.
_CURRENT_RULES = [
    (re.compile(r"(?:丝绸|丝缎|绸缎)(?:刺绣)?衣料"), "@garment_material", None),
    (re.compile(r"(?:红花|红色花朵|鲜红花朵)位于画面边缘并虚化"), "scene", None),
    (re.compile(r"低饱和冷(?:色)?调"), "palette", None),
]
_IDENTITY_SHOT = re.compile(
    r"(?P<person>(?:一位|一名|一个)(?:[一-龥]{0,12})古风(?:少女|女子))"
    r"以(?P<shot>近距离人物特写)呈现"
)
_GAP = re.compile(r"(?i:lomo\s*效果|ue渲染|hdr效果)|轻度局部漏光|红朦雾感|小写实[·•.]*")
_GAZE_PAIR = re.compile(r"(?P<quality>(?:双眼|眼神|目光)(?:锐利有神|锐利|凌厉有神|凌厉|坚定有神))(?P<direction>直视镜头|看向镜头|注视镜头|对视镜头)")
_HIDE_HAND = re.compile(r"(?:(?:不要|禁止|勿|不)(?:让)?(?:食指|手指|指尖|手部|手)(?:轻)?(?:触碰|接触|贴|入画|可见)(?:下)?(?:嘴唇|唇)?|(?:手部|触唇手指|手指|手)不(?:入画|可见)|不要拍到手|不要拍手)")
_FACE_LOCK = re.compile(r"(?:参考图)?(?:人物)?面部特征为强制约束|强制保持参考图人物面部特征")
_VAGUE_ROSTER = re.compile(r"(?:两|二|三|四|五|多|几|数|[2-9])\s*(?:位|名|个)(?:[一-龥]{0,8})少女")
_SINGLE_ROSTER = re.compile(r"一(?:位|名|个)(?:[一-龥]{0,12})古风(?:少女|女子)")


def _source_tokens(text: str):
    """Yield unquoted punctuation-delimited clauses with exact source offsets."""
    boundaries = [i + 1 for i, char in _unquoted_characters(text) if char in "，,；;。！？!?\n"]
    start = 0
    for stop in [*boundaries, len(text)]:
        if stop <= start:
            continue
        raw = text[start:stop]
        left = len(raw) - len(raw.lstrip())
        cleaned = raw.strip().rstrip("，,；;。！？!?\n").rstrip()
        if cleaned:
            yield start + left, start + left + len(cleaned), cleaned, raw.rstrip().endswith(("?", "？"))
        start = stop


def mature_roster(text: str, inferred, uncertain):
    from .author_facts import scoped_matches
    plural = scoped_matches(text,_VAGUE_ROSTER,physical_owner=True)
    single = scoped_matches(text,_SINGLE_ROSTER,physical_owner=True)
    if any(row.state!="negated" for row in plural) or sum(row.state=="affirmed" for row in single)>1:
        return None, True
    if inferred is None and not uncertain and any(row.state=="affirmed" for row in single):
        return 1, False
    return inferred, uncertain


def _field_value(path: str, phrase: str) -> str:
    if path == "framing" and phrase != "头肩近景" and re.fullmatch(_HEAD_SHOULDER, phrase):
        # Preserve the visible shoulder class, never silently convert to face-only.
        return "头肩近景；" + phrase
    if path == "framing" and re.fullmatch(r"(?:近距离)?人物特写(?:呈现)?", phrase):
        # A close portrait is not automatically a face-only crop.
        return "近景；" + phrase
    return phrase


def parse_mature(text: str, owners: list[str], *, identity_ref: bool = False, historical: bool = False) -> dict:
    from .intent_planner import _parse_text, _record, _subject_path, _recognition_view, _clauses, _label
    from .person_defaults import complete_identity

    view = _recognition_view(text)
    masked = list(text)
    routed = []
    pending = []
    states = {}
    previous = ""
    routed_starts = set()
    rules = _COMPILED if historical else [*_COMPILED, *_CURRENT_RULES]
    negative_scopes = []
    if not historical:
        # Preserve the ordinary grammar's explicit negative-list ownership.
        # A mature synonym inside such a comma list is not an affirmative
        # request merely because it matches an otherwise positive rule.
        cursor = 0
        for clause in _clauses(text):
            offset = text.find(clause, cursor)
            if offset < 0:
                continue
            cursor = offset + len(clause)
            label = _label(_recognition_view(clause))
            if label and label[0] == "negative":
                negative_scopes.append((offset, cursor))
    for start, end, phrase, question in _source_tokens(text):
        # The original text may contain quoted or parenthetical wording;
        # no mature routing may claim authority over a masked literal.
        if view[start:end] != phrase or question or any(a <= start < end <= b for a,b in negative_scopes):
            previous = ""
            continue
        matches = []
        if len(owners) == 1 and (identity := _IDENTITY_SHOT.fullmatch(phrase)):
            for name, axis, catalog_id in (("person", "@appearance", None), ("shot", "framing", "atl-02-d75a4d2a92ee")):
                a, b = identity.span(name)
                matches.append((start+a, start+b, identity[name], axis, catalog_id))
        elif len(owners) == 1 and (gaze_pair := _GAZE_PAIR.fullmatch(phrase)):
            for name, axis, catalog_id in (("quality","@gaze_expression",None),("direction","@gaze","atl-22-0f5621eff52b")):
                a,b = gaze_pair.span(name)
                matches.append((start+a,start+b,gaze_pair[name],axis,catalog_id))
        elif _FACE_LOCK.fullmatch(phrase):
            pending.append({"text": phrase, "reason": ("需核对已声明身份参考的具体面部特征；保留原文。" if identity_ref else "尚未声明可核验的面部身份锚定；保留原文，不创建参考图或身份锁。"), "path": "request", "clause": phrase, "span": [start, end]})
            states[(start,end)] = "conditional"
            if "参考图" in phrase and not identity_ref:
                pending[-1]["path"] = "refs"
        elif re.fullmatch(r"背景|柔和背景|简洁背景|摄影背景|棚拍背景",phrase):
            pending.append({"text":phrase,"reason":"仅背景类型/观感未提供可见环境或背景载体；请明确背景内容，不造地点。","path":"request","clause":phrase,"span":[start,end]})
            states[(start,end)] = "conditional"
        elif (effect := effect_hint(phrase)) or _GAP.fullmatch(phrase):
            reason = (effect[3] + " 可选择目录候选，但不代填参数或宣称已经应用。") if effect else "尚无精确等价的可用控制；保留原文，不冒充渲染引擎、HDR文件或已登记效果。"
            pending.append({"text": phrase, "reason": reason, "path": "request", "clause": phrase, "span": [start, end]})
            states[(start,end)] = effect[2] if effect else "unsupported"
        elif previous == "@ornament" and re.fullmatch(r"金属雕花细节精巧|宝石与流苏点缀", phrase):
            matches.append((start,end,phrase,"@ornament",None))
        elif previous == "@clothing_detail" and phrase == "刺绣、裙摆层次、金属饰品高光锐利":
            # Do not promise a visible skirt in a close portrait. Only the
            # text's explicitly declared visible material/accessory features.
            a = phrase.index("、")
            b = phrase.rindex("、")+1
            matches.extend([(start,start+a,phrase[:a],"@garment_pattern",None),
                            (start+b,end,phrase[b:],"@ornament",None)])
            skirt_start = start+a+1
            skirt_end = start+b-1
            pending.append({"text":text[skirt_start:skirt_end], "reason":"近景不保证裙摆入画；保留衣装设定，待确认实际可见范围。", "path":"request", "clause":phrase,"span":[skirt_start,skirt_end]})
            states[(skirt_start,skirt_end)] = "conditional"
        elif _HIDE_HAND.fullmatch(phrase) or re.fullmatch(_NO_HAIR_ORNAMENT, phrase):
            matches.append((start,end,phrase,"negative",None))
        else:
            for pattern, axis, catalog_id in rules:
                if pattern.fullmatch(phrase) and (not axis.startswith("@") or len(owners) == 1):
                    matches.append((start,end,phrase,axis,catalog_id))
                    break
        if matches or (start,end) in states:
            # Whole clause is accounted for by these individually evidenced
            # spans or an explicit unresolved decision. The ordinary parser
            # gets only remaining source, without swallowing this into scene.
            masked[start:end] = " " * (end-start)
            if not historical:
                routed_starts.add(start)
        if matches:
            previous = matches[-1][3]
            routed.extend(matches)
        else:
            previous = ""

    # The ordinary bounded grammar remains authoritative for explicit
    # labels, ratios, location/identity, and negative/unknown expressions.
    parsed = _parse_text("".join(masked), owners, routed_starts=frozenset(routed_starts))
    parsed["unresolved"].extend(pending)
    # Keep ordinary parser evidence exact, and never silently replace a
    # conflicting authored field. Multiple mature descriptors are compatible
    # for additive surface/visual channels, not for hard framing or viewpoint.
    additive = {"scene","composition","light","focus","style","grading","palette","post","mood","aesthetics",
                "appearance","hair","ornament","clothing","clothing_detail","garment_pattern","negative"}
    if not historical:
        additive.add("garment_material")
    route_values = {}
    mature_identity = set()
    for start, end, phrase, axis, catalog_id in routed:
        path = _subject_path(owners[0], axis[1:]) if axis.startswith("@") else axis
        short = axis.removeprefix("@")
        value = _field_value(path, phrase)
        if short == "appearance" and _SINGLE_ROSTER.search(phrase):
            mature_identity.add(path)
        old = route_values.get(path)
        if old and old != value:
            if short in additive:
                if path=="composition" and ((re.search(r"非对称|不对称",old) and value=="对称构图") or
                        (re.search(r"非对称|不对称",value) and old=="对称构图")):
                    parsed["conflicts"].append({"code":"request_conflict","path":path,
                        "message":"同一画面同时要求对称与非对称构图，请择一。","values":[old,value]})
                    states[(start,end)] = "conflict"
                    continue
                if value not in old.split("；"):
                    value = old + "；" + value
                else:
                    value = old
            else:
                parsed["conflicts"].append({"code":"request_conflict","path":path,
                    "message":"成熟简报同一控制给出不同值，请明确一个。","values":[old,value]})
                states[(start,end)] = "conflict"
                continue
        route_values[path] = value
        parsed["evidence"].append({"path":path,"phrase":phrase,"kind":"literal",
                                    "owner":owners[0].removesuffix(".") if axis.startswith("@") else "frame",
                                    "span":[start,end]})
        states[(start,end)] = "structured"
        parsed.setdefault("mature_matches", []).append({"span":[start,end],"path":path,"catalog_id":catalog_id})
    for path, value in route_values.items():
        old = parsed["fields"].get(path)
        short = path.rsplit(".",1)[-1]
        if old and old["value"] != value:
            if short in additive and isinstance(old["value"],str):
                # Do not duplicate common parser's fragment if already exact.
                if old["value"] not in value.split("；"):
                    value = old["value"] + "；" + value
            else:
                parsed["conflicts"].append({"code":"request_conflict","path":path,
                    "message":"成熟简报与显式控制冲突，请保留一个明确选择。","values":[old["value"],value]})
                for row in parsed["mature_matches"]:
                    if row["path"] == path:
                        states[tuple(row["span"])] = "conflict"
                continue
        original = value
        if path in mature_identity:
            value = complete_identity(value, goal=text)
        row = _record(value)
        if original != value:
            row["source"] = "intent:literal + default:person"
        else:
            row["source"] = MATURE_SOURCE
        parsed["fields"][path] = row
    # Cross-parser polarity: mature directional/contact cues may have been
    # masked for ordinary parsing, so compare same-owner explicit exclusions.
    if len(owners) == 1:
        from .literal_polarity import literal_polarities, polarity_conflict
        negative = parsed["fields"].get("negative",{}).get("value")
        exclusions = [f for chunk in re.split(r"[，,；;。\n]",negative if isinstance(negative,str) else "")
                      for f in literal_polarities(chunk) if not f[2]]
        gaze_path = _subject_path(owners[0], "gaze")
        gaze = route_values.get(gaze_path)
        if gaze:
            facts = [("gaze","camera:lens",True,"camera:lens")] if gaze in ("直视镜头","对视镜头","看向镜头","注视镜头") else literal_polarities(gaze)
            if pair := polarity_conflict([*facts,*exclusions],axis="gaze"):
                parsed["conflicts"].append({"code":"request_conflict","path":gaze_path,"message":"明确正反视线冲突。","values":list(pair)})
        hand_path = _subject_path(owners[0],"hand_gesture")
        if route_values.get(hand_path):
            parsed["mature_lip_contact"] = True
    parsed["conflicts"].extend(mature_visual_conflicts({"goal":text,"fields":parsed["fields"]},owners))
    parsed["mature_states"] = states
    return parsed


def mature_visual_conflicts(scene: dict, owners: list[str]) -> list[dict]:
    """Shared narrow same-axis exclusions for explicitly declared mature cues."""
    from .author_facts import field_text, scoped_clauses
    from .frame_visibility import explicit_body_part_exclusions
    from .intent_planner import _subject_path
    from .shot_semantics import frame_axes

    fields = scene.get("fields",{})
    goal = scene.get("goal","")
    negative = field_text(fields,"negative")
    goal_words = [value.strip() for _,value,question in scoped_clauses(goal) if not question]
    negative_words = [value.strip() for _,value,question in scoped_clauses(negative) if not question]
    exclusions = [*goal_words,*negative_words]
    issues = []
    def add(path, message, value, excluded):
        issues.append({"code":"request_conflict","path":path,"message":message,"values":[value,excluded]})
    # Explicit artistic CG labels are visual intent, not an assertion about
    # the actual renderer. A whole-medium prohibition still contradicts an
    # affirmative cue. UE-specific exclusion does not prohibit other 3D looks.
    from .coherence import _MEDIUM_WORDS, _POST_EXCLUSION_PREFIX
    cg = r"(?:(?:轻写实)?(?:3d摄影|3d渲染|三维摄影)|" + _MEDIUM_WORDS["3d"] + r")"
    ue = r"ue渲染"
    declared = [value.strip() for field in ("style", "aesthetics")
                for _,value,question in scoped_clauses(field_text(fields,field)) if not question]
    declared += goal_words
    def explicit_negative(word):
        return word in negative_words or bool(re.match(
            r"不要|禁止|避免|排除|不得|不许|无|不添加|不使用|不做|不加|勿|别|不采用",word))
    for phrase in declared:
        is_ue = bool(re.fullmatch(ue,phrase,re.I))
        if not is_ue and not re.fullmatch(cg,phrase,re.I):
            continue
        forbidden = r"(?:" + cg + r"|3d(?:效果|风格)?" + ("|" + ue if is_ue else "") + r")"
        # Keep the same finite whole-effect prefix as registered coherence,
        # with the older explicit 勿/别/不采用 author forms.
        prefix = r"(?:" + _POST_EXCLUSION_PREFIX + r"|(?:勿|别|不采用)(?:出现)?)"
        banned = next((word for word in exclusions if explicit_negative(word)
                       and re.fullmatch(prefix+forbidden,word,re.I)),None)
        if banned:
            add("style","相同明确媒介观感被同时要求与排除。",phrase,banned)
            break
    # A plain black-and-white photographic style can deliberately include a
    # local spot color. Only a literal pure/whole-frame monochrome declaration
    # or the existing typed whole-frame color mode prohibits a red fog cue.
    from .coherence import _MONO, _NO_LOCAL_MONO, _COLOR_FIELDS, _color_modes
    # _MONO also accepts a bare 黑白摄影 label for already materialized
    # methods. That label alone is not a pure/no-local-color source claim.
    def pure_mono(word):
        compact = "".join(word.split())
        return (not re.fullmatch(r"(?:黑白|灰阶)摄影",compact)
                and (any(rule.fullmatch(compact) for rule in _MONO)
                     or bool(_NO_LOCAL_MONO.fullmatch(compact))))
    monochrome = next((word for word in goal_words if pure_mono(word)),None)
    for field in _COLOR_FIELDS:
        if monochrome or field == "negative":
            continue
        entry = fields.get(field,{})
        if entry.get("status") not in ("specified","inherited","variable"):
            continue
        value=entry.get("value")
        # Reuse registered coherence for actual structured whole-frame
        # color declarations, not arbitrary prose or stale method labels.
        if isinstance(value,dict) and value.get("scope")=="whole_frame" and value.get("color_mode") in ("black_and_white","grayscale") and ("mono","") in _color_modes(entry,field):
            monochrome = field
        else:
            monochrome = next((word.strip() for _,word,question in scoped_clauses(field_text(fields,field))
                                if not question and pure_mono(word.strip())),None)
    if monochrome:
        for phrase in goal_words:
            effect = effect_hint(phrase)
            if effect and effect[0]=="ds-post-local-colour-mist" and effect[1].get("tint")=="低饱和暗红":
                add("post","明确纯黑白／整幅无彩与局部红色雾感冲突；请统一色彩范围。",phrase,monochrome)
                break
    # For source-only retained effects this guard complements registered
    # recipe validation; confirmed prose may not simply contain both a
    # complete affirmative effect and an explicit whole-effect exclusion.
    from .coherence import _POST_EXCLUSION_PREFIX, _POST_EXCLUSIONS
    for phrase in goal_words:
        effect = effect_hint(phrase)
        if effect and effect[0] in _POST_EXCLUSIONS:
            pattern = _POST_EXCLUSIONS[effect[0]]
            if effect[0] == "ds-post-local-colour-mist":
                pattern = r"(?:" + pattern + r"|红雾|暗红雾感|红朦雾感)"
            banned = next((word for word in exclusions if re.fullmatch(_POST_EXCLUSION_PREFIX + pattern,word)
                           and explicit_negative(word)),None)
            if banned:
                add("post","明确同一成像效果被同时要求与排除。",phrase,banned)
                break
    axes = frame_axes(fields.get("framing",{}).get("value"))
    visible_skirt = next((phrase for phrase in goal_words + [value.strip() for _,value,question in scoped_clauses(field_text(fields,"occlusion")) if not question]
                          if re.fullmatch(_VISIBLE_SKIRT,phrase)),None)
    if len(owners) == 1 and axes and axes.body == "head" and visible_skirt:
        add("framing","明确完整裙摆不能与头肩/面部特写同时成立；衣装设定和实际入画范围须分开。",field_text(fields,"framing"),visible_skirt)
    if len(owners) != 1:
        return issues
    owner=owners[0]
    ornament_path=_subject_path(owner,"ornament")
    ornament=field_text(fields,ornament_path)
    # Both a fresh field and a retained original clause can establish this
    # narrow named accessory; confirmation does not erase an explicit
    # contradictory requirement in an older saved draft.
    ornament_words = [value.strip() for _,value,question in scoped_clauses(ornament) if not question]
    hair_ornament = next((phrase for phrase in [*ornament_words,*goal_words]
                         if re.fullmatch(_HAIR_ORNAMENT,phrase)),None)
    if hair_ornament:
        banned=next((phrase for phrase in exclusions if re.fullmatch(_NO_HAIR_ORNAMENT,phrase)),None)
        if banned:
            add(ornament_path,"同一人物发饰被同时要求佩戴与排除。",hair_ornament,banned)
    hand_path=_subject_path(owner,"hand_gesture")
    hand=field_text(fields,hand_path)
    contact=next((value.strip() for _,value,question in scoped_clauses(hand) if not question and re.fullmatch(
        r"(?:左手|右手)?(?:食指|指尖|手指)(?:轻轻|轻)?(?:放在(?:下)?嘴唇上|轻触(?:下)?(?:嘴唇|唇)|触碰(?:下)?(?:嘴唇|唇))",value.strip())),None)
    if contact:
        actor="main" if owner=="character." else owner
        hidden=explicit_body_part_exclusions(scene,actor)
        # Same-side exclusion is decisive only when the touching hand is
        # specified; an unbound hand may be the other visible hand.
        side = "left_hand" if contact.startswith("左手") else "right_hand" if contact.startswith("右手") else None
        no_contact = next((phrase for phrase in exclusions if _HIDE_HAND.fullmatch(phrase)),None)
        if no_contact or "mouth" in hidden or (side and side in hidden) or {"left_hand","right_hand"} <= hidden:
            add(hand_path,"明确触唇接触点或实际触唇手被排除；不能仅确认原文绕过。",contact,no_contact or "、".join(sorted(hidden)))
    return issues


def coverage_report(text: str, parsed: dict, receipt: dict, candidate: dict | None, *, conflicts: list[dict]) -> dict:
    """Every nonempty source clause has a disposition and actionable evidence."""
    source_rows = receipt["spans"]
    catalog = {tuple(x["span"]):x for x in parsed.get("mature_matches",[])}
    states = parsed.get("mature_states",{})
    rows = []
    index = registry_index()
    blocked_paths = {row["path"] for row in conflicts if "path" in row}
    # Reuse actual source span boundaries where necessary, without counting
    # lexical fragments as separate artistic requirements.
    for start,end,phrase,_ in _source_tokens(text):
        boundaries = { start,end }
        for a,b in states:
            if start <= a < b <= end:
                boundaries.update((a,b))
        ends = sorted(boundaries)
        for a,b in zip(ends,ends[1:]):
            piece = text[a:b]
            if not piece.strip(" 、，,；;。!?！？\n"):
                continue
            state = states.get((a,b))
            matched = catalog.get((a,b))
            overlapping = [r for r in source_rows if r["span"][0]<b and r["span"][1]>a]
            paths = sorted({p for r in overlapping for p in r["paths"]})
            # Do not claim a match if validation/ownership dropped its value.
            if matched and matched["path"] in blocked_paths:
                state = "conflict"
            elif state in {"structured","matched_method","matched_asset"} and (
                    not matched or candidate is None or matched["path"] not in paths):
                state = "conflict" if parsed["conflicts"] else "retained"
            if state is None:
                state = "structured" if overlapping and all(r["state"]=="structured" for r in overlapping) else "retained"
            # A suggestion is tied to the exact accepted literal path, not
            # to coincidental substring hits or stale catalog source labels.
            options = []
            if not conflicts and candidate is not None:
                if state == "structured" and matched:
                    options = catalog_options(index,piece,matched["path"],matched["catalog_id"],candidate=candidate)
                    exact = next((o for o in options if o["relation"]=="exact" and o["catalog_kind"] in ("asset","method")),None)
                    if exact:
                        state = "matched_" + exact["catalog_kind"]
                elif state in {"conditional","analogical","unsupported"}:
                    options = pending_catalog_options(index,piece)
            row = {"span":[a,b],"text":piece,"state":state,"paths":paths,
                   "retained_in_goal":bool(candidate and piece in candidate.get("goal",""))}
            if options:
                row["catalog_options"] = options
                primary = next((o for o in options if state=="matched_"+o["catalog_kind"] and o["relation"]=="exact"),options[0])
                row["catalog_id"] = primary["catalog_id"]
                row["catalog_kind"] = primary["catalog_kind"]
                row["parameters_bound"] = False
                row["applied"] = False
                row["match_scope"] = "visual_technique_not_parameter_or_asset_selection"
                row["next_action"] = primary["next_action"]+"；仅预览，不自动应用默认参数。"
            else:
                row["next_action"] = ("保留文字设定并通过现有字段校验。" if state=="structured" else
                    "核实条件与原文后显式确认，或在对应字段/素材中补充；不猜测。")
            if state == "retained" and piece in ("以","呈现") and _IDENTITY_SHOT.fullmatch(phrase):
                row["role"] = "syntactic_connector"
                row["next_action"] = "语法连接保留，不是需要补库的独立视觉控制。"
            rows.append(row)
    return {"scope":"source_clauses_not_image_verification","spans":rows,
            "counts":dict(Counter(row["state"] for row in rows)),
            "note":"匹配表示已有等价手法的发现，不代表实际应用参数或成图验收。"}


def compound_parts(clause: str):
    """Known combined grammatical clauses, complete source coverage only."""
    if match := _IDENTITY_SHOT.fullmatch(clause):
        return (match["person"], match["shot"])
    if match := _GAZE_PAIR.fullmatch(clause):
        return (match["quality"], match["direction"])
    return ()
