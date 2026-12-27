"""Single-view clauses and observable portrait cues from the solo atlas."""
import re

# Camera height and optical-axis pitch are independent (pp. 22–25).
HEIGHT = r"(?:低机位|高机位|腰高机位|胸高机位|眼高机位|机位与(?:腰部?|胸部?|眼睛)等高)"
LEVEL = r"(?:保持)?镜头水平"
LEVEL_VIEW = rf"(?:{HEIGHT}，?)?{LEVEL}"
HEIGHT_VIEW = rf"(?:{LEVEL_VIEW}|{HEIGHT})"


def join_angle(a, b):
    if not isinstance(a, str) or not isinstance(b, str):
        return None
    for height, pitch in ((a, b), (b, a)):
        if re.fullmatch(HEIGHT, height) and (
                re.fullmatch(LEVEL, pitch) or (height, pitch) in
                (("低机位", "仰拍"), ("高机位", "俯拍"))):
            if re.fullmatch(LEVEL, pitch):
                if height.startswith("机位与"):
                    height = height[3] + "高机位"
                return height + "，" + pitch
            return height + pitch
    return None


def camera_height(value):
    if not isinstance(value, str):
        return None
    m = re.fullmatch(rf"({HEIGHT})(?:，?{LEVEL}|[俯仰]拍(?:\s*\d+(?:\.\d+)?\s*[°度])?)?", value)
    if m:
        return m[1][3] if m[1].startswith("机位与") else m[1][0]
    return None


ESTABLISHING = ("环境大远景", "大远景")
GROUND = ("保留脚下地面", "鞋底下留出地面", "脚下留出地面")


# Only an explicit crosswind and a joint, passive response (p. 334).
WIND = re.compile(r"风从([左右])侧?(?:吹)?向([左右])侧?")
DRIFT = re.compile(r"(?:头发|发丝|长发)(?:和|与)裙摆向([左右])侧?飘[动起]?")
NAMED_LIGHT = r"(?:伦勃朗式?光|蝴蝶光|负补光|侧光分割|正面柔光|逆光轮廓|阴影柔和)"


# A named main-light mode is not another independently aimed lamp.
# Negative fill reduces existing reflection; it is not a competing main mode.
_MAIN_LIGHT = ("伦勃朗光", "蝴蝶光", "正面柔光", "侧光分割")
_SILHOUETTE = r"(?:侧脸|人物)?剪影"
_LIGHT_TOKEN = NAMED_LIGHT + r"|(?:左侧光|右侧光|左侧逆光|右侧逆光)|" + _SILHOUETTE


# Strength is an authored attribute of a mechanism, not a new mechanism.
# Retain each original token as a conflict witness. No EV or measurement is
# inferred from qualitative strength, and no other prose is generalized.
_STRENGTH = r"(?:(?:强烈|较强|明显|轻微|略微|较弱|强|弱|轻)(?:的)?)?"
_NAMED_MODE = re.compile(rf"{_STRENGTH}(?P<mode>{_LIGHT_TOKEN})")
_REMBRANDT_ALIAS = re.compile(rf"{_STRENGTH}伦勃朗")
# Parse a complete sequence of named mechanisms, not a global split on
# conjunction characters (e.g. the 和 within 阴影柔和 is part of a name).
_NAMED_ITEM = rf"{_STRENGTH}(?:{_LIGHT_TOKEN}|伦勃朗)"
_NAMED_LIST = re.compile(rf"{_NAMED_ITEM}(?:\s*[＋+与和]\s*{_NAMED_ITEM})*")


def named_light_claims(value):
    """Exact locally affirmed named mechanisms and unaltered source tokens."""
    from .fact_closure import _clauses
    claims = []
    for word in _clauses(value):
        word = re.sub(r"^(?:光线|布光|主光)[:：]\s*", "", word)
        if not _NAMED_LIST.fullmatch(word):
            continue
        parts = [match[0] for match in re.finditer(_NAMED_ITEM, word)]
        # The painter's name alone is not light evidence, but a known lighting
        # mechanism in the same exact joined list disambiguates its alias.
        named = any(_NAMED_MODE.fullmatch(part) for part in parts)
        local = []
        for part in parts:
            if match := _NAMED_MODE.fullmatch(part):
                mode = match["mode"].replace("伦勃朗式光", "伦勃朗光")
            elif named and _REMBRANDT_ALIAS.fullmatch(part):
                mode = "伦勃朗光"
            else:
                break
            local.append((mode, part))
        else:
            claims.extend(local)
    return tuple(dict.fromkeys(claims))


def named_light_tokens(value):
    return tuple(dict.fromkeys(mode for mode, _ in named_light_claims(value)))


def face_receiver_state(scene, actor, *, visible_face=None):
    """Observe actual scope/pose; body-back does not prove head-back."""
    from .fact_closure import _clauses, _BACK, _HEAD_BACK, _FACE_ABSENT, _OWNER, _LABEL
    from .actor_applicability import stored_actor_path
    from .author_facts import field_text
    from .frame_visibility import motion_part_visible, _lists, _token, _owners, _scopes
    fields = scene.get("fields", {})
    if visible_face is None:
        visible_face = motion_part_visible(scene, actor, "face")
    if not visible_face:
        return "hidden"
    # A known hidden face at the current actor or crop beats body orientation.
    words = _clauses(scene.get("goal")) + _clauses(field_text(fields, "framing"))
    for axis in ("pose", "body_orientation", "head_pose"):
        words += _clauses(field_text(fields, stored_actor_path(fields, f"subjects.{actor}.{axis}")))
    words = [_OWNER.sub("", _LABEL.sub("", word)) for word in words]
    if any(_FACE_ABSENT.fullmatch(word) or _HEAD_BACK.fullmatch(word) for word in words):
        return "hidden"
    if any(_BACK.fullmatch(word) or word == "背影" for word in words):
        # Neither a generic body-back posture nor its absent head declaration
        # authorizes specifying triangular facial marks.
        framing = fields.get("framing", {}).get("value")
        framing = framing if isinstance(framing, dict) else {}
        declared = {decoded[1] for token in _lists(framing, "visible")
                    if (decoded := _token(token, _owners(scene))) and decoded[0] == actor}
        scope = _scopes(scene).get(actor, {})
        if scope.get("mode") == "partial":
            declared.update(scope.get("parts", []))
        face_explicit = "face" in declared or {"left_eye", "right_eye", "nose", "mouth"} <= declared
        if not face_explicit and not any(re.fullmatch(
                r"(?:回头|转头)(?:看向|直视|望向)(?:镜头|相机)|(?:回头)?露出(?:脸部|面部|正脸)|(?:脸部|面部|正脸)可见", word)
                for word in words):
            return "unresolved"
    return "visible"


def hair_receiver_conflict(scene, prefix):
    """Exact actor-owned absence versus motion of that same hair."""
    from .fact_closure import _clauses, _OWNER, _LABEL
    from .author_facts import field_text, visual_positive
    fields = scene["fields"]
    def clauses(*texts):
        return [_OWNER.sub("", _LABEL.sub("", part.strip()))
                for text in texts for word in _clauses(text) for part in re.split(r"[＋+]", word)]
    identity_words = clauses(scene.get("goal"), field_text(fields, prefix+"hair"),
                             field_text(fields, prefix+"hair_style"))
    motion_words = clauses(scene.get("goal"), field_text(fields, "motion"),
                           *(field_text(fields, prefix+axis) for axis in ("hair", "hair_style", "action")))
    bald = next((word for word in identity_words if re.fullmatch(r"光头|秃头|没有头发|无头发|剃光头发", word)), None)
    motion = next((word for word in motion_words if visual_positive(word, "wind") or DRIFT.fullmatch(word)), None)
    return (bald, motion) if bald and motion else None


def portrait_conflicts(lights, weather, motions, add, *, movement, framing, scene=None, actor=None):
    evidence = {}
    for word in lights:
        for mode, original in named_light_claims(word):
            evidence.setdefault(mode, original)
    main = [original for mode, original in evidence.items() if mode in _MAIN_LIGHT]
    dark = next((original for mode, original in evidence.items() if re.fullmatch(_SILHOUETTE, mode)), None)
    if main and dark:
        add("light", main[0], dark, "同一人物面部塑形主光与剪影互斥，请选择可见的面部明暗或完整暗轮廓。")
    if len(main) > 1:
        add("light", main[0], main[1], "同一人物同一帧指定了不同主光塑形，请选定主光；负补光等辅助方式可以另行保留。")
    if main and scene is not None:
        face_state = face_receiver_state(scene, actor)
        if face_state == "hidden":
            add("light", main[0], "面部不可见", "当前面部不可见，不能指定可观察的面部主光塑形；请选择轮廓受光或调整可见范围。")
        elif face_state == "unresolved":
            add("light", main[0], "背对镜头", "人物背对镜头，当前未确认可见面部，请明确头部转向/脸部可见范围，或改用可见轮廓受光。")
    drifts = {m[0]: m[1] for w in motions if (m := DRIFT.fullmatch(w))}
    if drifts:
        from .shot_semantics import frame_axes
        axes = frame_axes(framing)
        if axes and axes.body in ("half", "head", "head_shoulders"):
            add("framing", next(iter(drifts)), str(framing), "当前裁切无法同时展示头发与裙摆，请改用全身取景或只保留发丝动势。")
    if any(re.search(r"旋转|转身|转圈|奔跑|跑动|风扇|鼓风|阵风|湍流|乱流", w) for w in movement):
        return
    winds = {m[0]: m[2] for w in weather if (m := WIND.fullmatch(w)) and m[1] != m[2]}
    if len(set(winds.values())) > 1 or len(set(drifts.values())) > 1:
        path, claims = ("weather", winds) if len(set(winds.values())) > 1 else ("motion", drifts)
        a = next(iter(claims))
        b = next(x for x in claims if claims[x] != claims[a])
        add(path, a, b, "同一时刻指定了相反的方向，请选定风向与飘动方向。")
    elif winds and drifts:
        wind, drift = next(iter(winds)), next(iter(drifts))
        if winds[wind] != drifts[drift]:
            add("motion", wind, drift, "风向与头发、裙摆的飘动方向相反，请统一方向或说明额外的运动原因。")


# Light names alone do not tell the generator where a shadow should end.
# Keep observations separate from the prompt (pp. 35–37, 121–123).
FACE_LIGHT = {
    "伦勃朗光": ("rembrandt", "主光从侧上方照入，鼻影与面颊暗部相接，暗侧眼下留一小块三角亮面。",
              "暗侧眼下的亮面是否收在颧部，没有延伸到嘴角？"),
    "蝴蝶光": ("butterfly", "主光在脸部正前上方，鼻下短影居中，影尖止于上唇之前。",
             "鼻影是否居中、短小，和上唇分开？"),
    "正面柔光": ("front-soft", "两颊受光接近，鼻翼与下颌保留柔软的明暗过渡。",
              "亮面是否柔和，鼻翼与下颌是否仍有立体感？"),
    "侧光分割": ("split", "主光从脸的一侧横向照入，明暗交界沿鼻梁分开两颊，暗侧保留眼眶轮廓。",
              "两侧面颊明度是否明显不同，暗侧轮廓是否可读？"),
    "负补光": ("negative-fill", "减少暗侧环境反光，让面颊暗部加深，下颌轮廓仍与背景分开。",
             "暗侧是否有层次，下颌是否与背景粘连？"),
}


def _single_light_cue(value):
    if not isinstance(value, str):
        return None
    if value == "正面柔光；阴影柔和":
        value = "正面柔光"
    if value in ("逆光轮廓", "左侧逆光", "右侧逆光"):
        return ("rim", "亮边沿受光侧的发梢和肩头断续出现，背光侧自然收暗，避免整圈描边。",
                "亮边是否随发丝和肩部转折自然中断？")
    if value in ("左侧光", "右侧光"):
        return ("side", "迎光侧颧部较亮，鼻影落向背光侧，远离光源的面颊逐渐转暗。",
                "鼻影方向与指定光源是否一致？")
    return FACE_LIGHT.get(value.replace("伦勃朗式光", "伦勃朗光"))


def light_cue(value):
    """Keep one main visual mechanism and all compatible auxiliaries together."""
    tokens = named_light_tokens(value)
    if not tokens:
        return _single_light_cue(value)
    main = [token for token in tokens if token in _MAIN_LIGHT]
    if len(main) > 1 or main and any(re.fullmatch(_SILHOUETTE, token) for token in tokens):
        return None
    # Only purely named fields get a named visual recipe. Avoid interpreting
    # a named fragment in a prose setup with different target ownership.
    from .fact_closure import _clauses
    for word in _clauses(value):
        if not named_light_tokens(word):
            return None
    ordered = main + [token for token in tokens if token not in main]
    cues = [cue for token in ordered if (cue := _single_light_cue(token))]
    if not cues:
        return None
    # A rim affects distinct receivers and needs its own visibility witness.
    # Preserve its standalone behavior, never bundle its unverified marks.
    cues = [cue for cue in cues if cue[0] != "rim"] or cues
    name = cues[0][0]
    return (name, "".join(cue[1] for cue in cues), "".join(cue[2] for cue in cues))
