"""Finite solo-portrait evidence and normalized silhouette planning.

A pose box encloses the visible silhouette. Its height is not an estimate of
stature. Never infer identity, motion or body dimensions from percentage alone.
"""
import re

from .goal_claims import goal_pieces

BACKSTEP = r"(?:倒退(?:着)?走|倒着走|向后退(?:一步)?|后退一步|倒退一步)"
STRIDE = r"(?:奔跑|跑步|跑动|走路|行走|迈步|跨步|上楼梯|下楼梯|踢球)"
JUMP = r"(?:跳跃|跳起|起跳|腾空|跃起|落地)"
LOW = r"(?:蹲下|蹲着|蹲姿|半蹲|跪姿|跪坐|跪下|蹲在.+|系鞋带|双手触地)"
SEAT = r"(?:坐着|坐姿|坐下|盘腿坐|坐在.+)"
LYING = r"(?:侧躺|侧卧|平躺|仰卧|俯卧|趴着|躺下|躺在.+)(?:一手撑头(?:听人说话)?)?"
UPPER = r"(?:双手抱臂|双臂交叉|双手插兜|双手插袋|抬手遮阳|挥手|双手合十|手指贴在嘴唇上)"
FACE = r"(?:打哈欠|哈欠打到一半|打了个哈欠|眨眼|闭眼|眼睛半闭|嘴唇张开|闭眼微笑|抿嘴|微笑|大笑)"
FOOT = r"(?:一脚刚落地另一脚脚尖还没离地|脚尖先落地|脚跟抬起|重心后移)"
KINDS = (("lying", LYING), ("seated", SEAT), ("low", LOW), ("backstep", BACKSTEP),
         ("stride", STRIDE), ("jump", JUMP), ("foot", FOOT), ("upper", UPPER), ("face", FACE))
LABELS = {"lying":"卧姿全身", "low":"低姿全身", "seated":"坐姿全身", "jump":"腾跃全身"}
FACE_SIZE = re.compile(r"(?:脸部?|面部|头部)(?:仅|只)?占(?:画高|画面高度)\s*(\d{1,3}(?:\.\d+)?)"
                       r"(?:[%％]?\s*[-–—至~～]\s*(\d{1,3}(?:\.\d+)?))?\s*[%％]")
HEADS = re.compile(r"([四五六七八九十]|[4-9](?:\.\d+)?|10)头身")


def kind(text):
    if not isinstance(text, str) or re.search(r'[？?“”「」"否]|不要|未必|或者|还是|图案|画作|海报', text):
        return None
    return next((key for key, pattern in KINDS if re.fullmatch(pattern, text)), None)


def actor_facts(fields):
    """Only inspect the unique actor's current fields, not the surrounding scene."""
    facts = set()
    for path, row in fields.items():
        if not path.startswith(("subjects.", "character.")) or not path.endswith(
                (".pose", ".action", ".hand_gesture", ".footwork", ".expression")):
            continue
        if row.get("status") not in ("specified", "inherited", "variable") or str(row.get("source","")).startswith("default:"):
            continue
        value = row.get("value")
        if isinstance(value, str):
            for part in re.split("[，,；;。]", value):
                if k := kind(part.strip()):
                    facts.add(k)
    return facts


def pose_kind(fields):
    facts = actor_facts(fields)
    return next((name for name, _ in KINDS if name in facts), None)


def crop_compatible(value, scale):
    """Exempt only wholly understood local actions from the full-body guard."""
    if not isinstance(value, str):
        return False
    allowed = {"face"}
    if scale == "半身":
        allowed.add("upper")
    parts = [part.strip() for part in re.split("[，,；;。]", value) if part.strip()]
    return bool(parts) and all(kind(part) in allowed for part in parts)


def face_claims(scene):
    goal = scene.get("goal", "")
    for start, piece in goal_pieces(scene):
        match = FACE_SIZE.fullmatch(piece)
        if match and not re.match(r"\s*(?:[?？吗]|[，,]?\s*(?:或|还是))", goal[start+len(piece):]):
            yield start, piece, float(match[1])/100, float(match[2] or match[1])/100


def head_count(scene):
    for start, piece in goal_pieces(scene):
        if re.match(r"\s*[？?]",scene["goal"][start+len(piece):]):
            continue
        if m := HEADS.fullmatch(piece):
            return "四五六七八九十".index(m[1])+4 if not m[1].isascii() else float(m[1])
    return None


def geometry(pose, shot, ratio, x, y, height, scale, exact, face_height=None):
    """Fit a pose-specific envelope, keeping authored heights immutable."""
    family = shot.split("-")[0]
    if scale in ("面部特写","半身"):
        if scale == "面部特写" and face_height is not None:
            height, y = face_height, .5
        return y, height * (.72 if scale == "面部特写" else .64) / ratio, height
    if pose == "lying":
        # A horizontal body fits the width, even on a narrow portrait canvas.
        span = min(.88, 2 * min(x, 1-x) - .06)
        width = (height * 2.4 / ratio if exact else min(span, height / .84 * .9, 1.65 / ratio))
        return (.5 if height > .4 else y), width, (height if exact else width * ratio / 2.4)
    breadth = {"seated":.68, "low":.82, "jump":.62, "stride":.56, "backstep":.54}.get(pose, .42)
    if not exact and family in ("portrait", "envfull"):
        # Fit against canvas width, not output pixels. Don't shrink a side
        # candidate just to keep it on a third: reject it and try the centre.
        height = min(height, {"seated":.74, "low":.66, "jump":.72}.get(pose, .88), .9*ratio/breadth)
        y = .5 if pose in LABELS else y
    return y, height*breadth/ratio, height


def shot_cue(path, value, scene):
    fields = scene["fields"]
    if not isinstance(value, str) or not str(fields.get("layout", {}).get("source","")).startswith("shot:"):
        return None
    if (fields[path].get("locked") or path in scene.get("coherence", {}).get("fixed", {})
            or scene.get("refs") or scene.get("production", {}).get("cast")
            or not path.endswith((".action", ".pose", ".expression", ".hand_gesture"))):
        return None
    if re.search("不要|避免|禁止|并非|不许|？|[?]",scene.get("goal","")):
        return None
    if re.search("脚跟先|重心前|停步",scene.get("goal","")):
        return None
    parts = re.split("[，,；;。]", value)
    first = next((s for s in parts if kind(s)), "")
    k = kind(first)
    if "哈欠打到一半" in parts:
        if re.search("闭眼|睁眼|紧闭|闭目|合眼|眼睑|口罩|捂嘴|闭嘴", scene.get("goal","")):
            return None
        return "下颌刚松开，双唇分开但未张到最大" + ("。" if "眼" in value else "，上眼睑自然下落至半闭。")
    if k == "backstep" and all(part == first or kind(part) == "foot" for part in parts):
        return "后撤脚向身后探出，前脚掌先触地、脚跟仍抬起，重心向后转移。"
    if k == "lying" and not re.search("纵向|竖向|斜向|蜷缩", value):
        return "身体沿画面横向舒展，肩胯贴合承托面，接触处有压痕和阴影。"
    if k == "seated":
        return "坐骨落在支撑面，髋膝自然弯曲，保留腿部前后遮挡。"
    if first in ("蹲下","半蹲","蹲姿","蹲着"):
        return "屈髋屈膝，重心落在双脚之间，膝盖与脚尖同向。"
    if first in ("奔跑","跑步","跑动") and not any(k.endswith(".hand_gesture") and v.get("value") for k,v in fields.items()):
        return "前后腿错开，手臂与对侧腿同步前摆。"
    if first == "系鞋带":
        return "上身俯向鞋面，手指捏住鞋带两端，鞋面与双手同时入画。"
    if first == "抬手遮阳":
        return "手掌位于眉弓上方，手腕和肘部自然弯曲，阴影落在眼周。"
    if first in ("跳起","腾空","跃起"):
        return "双脚离地，脚下与地面投影留出间隔。"
    if first in ("双手插兜","双手插袋"):
        return "取景保留袋口与两侧手腕，手指藏在袋内。"
    return None


def check_geometry(scene, framing, anchors, pieces, add):
    """Cross-check literal requirements against the final frame, including replays."""
    from .figure_scale import full_figure
    from .scene_context import nonphotographic_medium
    fields = scene["fields"]
    figures = [a for a in anchors if full_figure(a)]
    faces = [a for a in anchors if a.get("subject") and a.get("role") == "面部"]
    if framing in ("半身","面部特写"):
        if actor_facts(fields) & {"backstep","stride","jump","foot","low"}:
            add("PORTRAIT_CROP", "framing", scene["goal"], 0, len(scene["goal"]),
                "下肢动作需要保留脚部，不能使用当前裁切。")
        for start, text in pieces:
            if re.match(r"\s*[?？]",scene["goal"][start+len(text):]):
                continue
            token = re.sub(r"^(?:动作|姿势|手势)[:：]", "", text)
            if kind(token) in {"backstep","stride","jump","foot","low"}:
                add("PORTRAIT_CROP", "framing", text, start, start+len(text),
                    "该动作需要保留脚部或下肢，当前裁切无法交付。")
    pose = pose_kind(fields)
    if not pose:
        pose = next((kind(text) for start,text in pieces if kind(text) in LABELS
                     and not re.match(r"\s*[?？]",scene["goal"][start+len(text):])), None)
    if len(figures) == 1:
        _, _, w, h = figures[0]["box"]
        if pose in LABELS and figures[0].get("label") != LABELS[pose] and str(fields["layout"].get("source","")).startswith("shot:"):
            add("PORTRAIT_POSE", "layout", scene["goal"], 0, len(scene["goal"]),
                "姿态已改变，请重新选择与动作一致的人物框。")
        if pose == "lying":
            ratio = fields.get("aspect_ratio", {}).get("value")
            if isinstance(ratio, str) and re.fullmatch(r"[1-9]\d*:[1-9]\d*", ratio):
                a, b = map(int, ratio.split(":"))
                if w*a/b < h and str(fields["layout"].get("source","")).startswith("shot:"):
                    add("PORTRAIT_POSE", "layout", scene["goal"], 0, len(scene["goal"]),
                        "横卧人物无法使用直立框，请调整画幅或取消固定画高。")
    for start, text, lo, hi in face_claims(scene):
        reason = None
        if not 0 < lo <= hi <= 1:
            reason = "请给出有效且递增的画高百分比。"
        elif len(faces) == 1 and not text.startswith("头部"):
            if not lo-.005 <= faces[0]["box"][3] <= hi+.005:
                reason = "面部画高与面部框不一致，请统一目标和布局。"
        elif len(figures) == 1 and pose not in ("lying","seated","low"):
            # Conservative review threshold for realistic standing portraits.
            # Do not impose a fixed head count on every subject or on stylized art.
            count = head_count(scene)
            if count and lo > h/count + .005:
                reason = "脸或头的画高超过指定头身比允许的完整头部高度。"
            elif lo > h*.24 and not nonphotographic_medium(fields):
                reason = "全身与脸部占比不适合常规写实透视，请调整比例或改用面部特写。"
        if reason:
            add("PORTRAIT_PROPORTION", "layout", text, start, start+len(text), reason)


def review_notes(scene, height, crop):
    """Report possible optical/detail limits without changing authored controls."""
    fields = scene["fields"]
    notes = []
    lens = fields.get("camera.lens_mm", {}).get("value")
    angle = str(fields.get("camera.angle", {}).get("value"))
    if not crop and height >= .75 and isinstance(lens, (float,int)) and lens <= 28 and re.search("仰|俯|低机位|高机位", angle):
        notes.append("广角配合大占幅与倾斜机位，近摄时易夸大近端肢体。检查机距和头脚透视。")
    if not crop and pose_kind(fields) != "lying" and height <= .15 and any(k.endswith((".expression",".gaze",".eyelids")) and row.get("value")
                                           for k,row in fields.items()):
        notes.append("人物占幅很小，细微神情可能不可辨。保留原景别，必要时另拍近景。")
    return notes
