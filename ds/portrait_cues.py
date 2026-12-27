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


def portrait_conflicts(lights, weather, motions, add, *, movement, framing):
    model = next((w for w in lights if re.fullmatch(r"伦勃朗式?光|蝴蝶光|侧光分割", w)), None)
    dark = next((w for w in lights if re.fullmatch(r"(?:侧脸|人物)?剪影", w)), None)
    if model and dark:
        add("light", model, dark, "面部塑形光需要可见的脸部明暗，剪影会隐去这些细节，请选定一种效果。")
    drifts = {m[0]: m[1] for w in motions if (m := DRIFT.fullmatch(w))}
    if drifts:
        from .shot_semantics import frame_axes
        axes = frame_axes(framing)
        if axes and axes.body in ("half", "head"):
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


def light_cue(value):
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
