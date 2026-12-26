"""Select authored, editable art routes without inferring intent from prose."""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from .draft import build_draft

__all__ = ["ArtPlanError", "build_art_plan"]


class ArtPlanError(ValueError):
    def __init__(self, code: str, message: str, path: str | None = None, *,
                 details: dict | None = None) -> None:
        self.code = code
        self.path = path
        self.details = details
        super().__init__(message)


_L = "midground"
_F = "foreground"
_B = "background"
_APPROACHES = {
    "coastal-lighthouse": (
        {
            "id": "morning-distance",
            "label": "潮退以后｜海天留白",
            "event": {"name": "潮线退过石阶，访客停步望向塔窗", "phase": "aftermath"},
            "visual_cue": "台阶下缘一道湿色标出刚退去的水线；访客肩膀放松，侧眼望向远处塔窗。",
            "negative_space": ("连续的低纹理海天留白", [.05, .04, .90, .34]),
            "anchors": (
                ("face", "停步抬眼的侧脸", [.22, .47, .14, .16], _L, True),
                ("tower", "远岬完整灯塔", [.73, .43, .08, .23], _B, False),
                ("tide", "下一级石阶的湿色水线", [.19, .82, .41, .04], _F, False),
            ),
            "lighting": "左后方低晨光薄薄掠过颊缘，海天漫射抬亮暗面；远海细雾只减反差，不盖住脸和塔。",
            "light_angles": (-125, 14),
            "color": "大面积海盐灰蓝与浅石白，极少暖杏只留在颧缘；外套为低饱和青灰。",
            "scene": "远岬上立着一座石白灯塔，宽缓石阶斜向开阔潮坪；中景只有一位访客。",
            "guide": ("horizon", "远处低平海线", "连续低反差，避开颈部与颊缘，不压住侧脸"),
            "air": {"medium": "mist", "region": "远海贴近水面的低处", "density": "light",
                    "cue": "远岬边缘仍可辨，近处不铺雾"},
            "depth": {"foreground": "石阶和退潮湿线", "midground": "偏左的停步访客",
                      "background": "远处灯塔、海线与空天"},
            "framing": "横幅环境肖像，访客偏左、远塔偏右，近侧眼和塔顶都入画；侧脸不对相机。",
            "aspect": "3:2",
            "lens": 45,
            "camera": "与访客近侧眼等高，略偏其侧前方，水平取景",
            "wardrobe": "青灰亚麻外衣，领口利落，保留自然布纹",
            "pose": "走到石阶上停住，脚下稳，肩自然下沉，只用头和眼转向远塔",
            "expression": "近侧眼睑舒展，嘴角中性，保留刚停下来的一瞬",
            "gaze": "灯塔塔窗",
            "material": "海边旧石、亚麻、湿石上的薄水膜",
            "texture": "近景石面与皮肤保留纹理，远塔只保留辨识轮廓",
        },
        {
            "id": "wind-caught-letter",
            "label": "风翻一页｜近景动作",
            "event": {"name": "海风掀起信纸一角，访客伸手压住", "phase": "in_progress"},
            "visual_cue": "坐姿访客的食指压在纸面，未受压的一角翘向海风来向的反侧；近侧眼看手，不看镜头。",
            "negative_space": ("手、纸前方的未摆物石台", [.64, .62, .26, .17]),
            "anchors": (
                ("paper", "压住的信纸和指尖", [.36, .56, .23, .19], _F, True),
                ("face", "自然垂目的侧脸", [.20, .30, .21, .18], _L, True),
                ("tower", "右上清楚可认的灯塔轮廓", [.71, .17, .105, .18], _B, False),
                ("head", "访客完整头顶与发际轮廓", [.14, .10, .35, .39], _L, True),
            ),
            "attention": ("paper", "face", "tower"),
            "safe": {"top": .08},
            "focus": "纸与指尖最清楚，近侧眼清楚；远处细节略柔，但塔顶灯室与白塔身轮廓可辨，不用重虚化。",
            "lighting": "乳白云层透下左侧柔光，浅石台给手和下颌少量回光；只让纸角边缘略亮。",
            "light_angles": (-55, 34),
            "color": "燕麦白、低饱和雾绿与浅海蓝；纸白保持细节，远塔不比纸亮。",
            "scene": "一处虚构海岸，访客坐在面朝灯塔的宽石台旁，只一张没有字的薄信纸。",
            "guide": ("leading_line", "前臂与石台侧边", "先落指尖与翘纸角，再看低垂的眼和远塔"),
            "depth": {"foreground": "指尖、薄信纸与石台近沿", "midground": "访客近侧眼",
                      "background": "平静的浅海；右上远塔与天空分开，较人物次要"},
            "framing": "竖幅稍松的侧上方半身景，纸角、指尖、近侧眼与发顶完整；头顶留空约一成画高。灯塔留在右上，约占画高六分之一，低反差但不是模糊小点。",
            "aspect": "4:5",
            "lens": 50,
            "camera": "从侧前方高于眼平略向下看，机位稍退，不贴面裁切；保留指尖动作与右上远塔",
            "wardrobe": "燕麦白棉麻长袖，浅雾绿上衣，只在接触处留真实袖褶",
            "pose": "坐骨落在坐面、身体自然微前倾，右手食指压在同一张纸上，左手留在近侧腿面",
            "expression": "眼睑自然下垂、眉心松开，嘴唇轻合",
            "gaze": "压在石台上的信纸一角",
            "material": "未经涂布的薄纸、哑光旧石、柔软棉麻",
            "texture": "指腹压平处纸无反折，翘角有薄边透亮；远景避免无目的大光斑",
        },
        {
            "id": "first-glimpse",
            "label": "转过坡口｜明暗开合",
            "event": {"name": "访客转过坡口，第一次望到灯塔", "phase": "onset"},
            "visual_cue": "前脚刚踏进亮处，后脚仍在柔暗的坡内；下巴沿坡口方向轻抬，塔露出完整顶窗。",
            "negative_space": ("坡口向海敞开的亮空气", [.47, .52, .36, .16]),
            "anchors": (
                ("tower", "坡口另一端的灯塔顶窗", [.73, .21, .12, .24], _B, False),
                ("step", "踏进亮处的前脚", [.41, .78, .16, .10], _F, True),
                ("face", "抬眼的访客侧脸", [.26, .38, .13, .16], _L, True),
            ),
            "lighting": "淡太阳光由坡口右侧进入，坡内只留有层次的柔暗；明暗交界标记前脚落地。",
            "light_angles": (108, 23),
            "color": "软橄榄青与冷浅岩灰占侧边，坡口是微暖骨白，暗侧不过黑。",
            "scene": "窄岩道转向外海，曲折坡壁形成不闭合的天然框；只一位访客在坡口跨步。",
            "guide": ("frame_edge", "左坡壁和右侧开口边", "先露出塔窗，再沿侧向斜线回到人物跨步"),
            "depth": {"foreground": "坡口下缘及前脚落点", "midground": "转过坡口的访客",
                      "background": "光亮海岬和灯塔"},
            "framing": "横幅全身，坡壁压在边侧，四肢与塔冠不裁；框景不是洞口剪影。",
            "aspect": "4:3",
            "lens": 35,
            "camera": "低于眼平、在开口侧前方，步幅和远塔都能读出",
            "wardrobe": "朴素软橄榄青外层、骨白内搭，裤脚能分清两条腿的动作",
            "pose": "前脚刚着地，后脚跟轻抬，重心沿两脚过渡，躯干略转向坡外",
            "expression": "近侧眼轻抬，唇线放松，无夸张惊讶或摆拍笑容",
            "gaze": "坡口之外的灯塔顶窗",
            "material": "削面岩石、粗纱外衣、松散但不飞扬的细砂",
            "texture": "坡壁近端有粗细反差，亮面保留石纹，侧脸用自然回光分离",
        },
    ),
}

_REQUEST_KEYS = {"goal", "approach", "subject"}
_SUBJECT = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")


def _field(value: Any) -> dict:
    return {"status": "specified", "value": value}


def _text(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > 500:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _build_route(data: dict, goal: str, subject: str) -> dict:
    event = data["event"]
    negative_title, negative_box = data["negative_space"]
    cue = data["visual_cue"]
    guide, carrier, effect = data["guide"]
    azimuth, elevation = data["light_angles"]
    anchors = []
    for name, label, box, layer, person in data["anchors"]:
        anchor = {"id": name, "label": label, "box": box, "layer": layer,
                  "role": "人物" if name in {"face", "head"} else "视觉线索", "keep": True}
        if person:
            anchor["subject"] = subject
        anchors.append(anchor)
    anchor_labels = {anchor["id"]: anchor["label"] for anchor in anchors}
    attention = list(data.get("attention", anchor_labels))
    layout = {"anchors": anchors, "attention": attention,
              "reserved": [{"id": "negative-space", "label": negative_title, "box": negative_box}]}
    if "safe" in data:
        layout["safe"] = data["safe"]
    controls = {
        "event_beat": {"event": event["name"], "phase": event["phase"], "evidence": cue},
        "spatial_guides": [{"kind": guide, "carrier": carrier, "cue": effect}],
    }
    if "air" in data:
        controls["atmospheric_media"] = [data["air"]]
    fields = {
        "scene": _field({"description": data["scene"], "controls": controls}),
        "composition": _field(f"保留{negative_title}；{effect}。"),
        "framing": _field(data["framing"]),
        "aspect_ratio": _field(data["aspect"]),
        "layout": _field(layout),
        "depth": _field(data["depth"]),
        "palette": _field(data["color"]),
        "style": _field("自然环境人像摄影，保留实景质感，轻后期"),
        "aesthetics": _field("用可见的停顿或动作讲清一帧；留白清亮，人物与环境各有层次，不做海报或拼版"),
        "light": _field({"description": data["lighting"], "lights": [
            {"id": "natural-key", "role": "key", "label": "自然场景主光", "target": {"kind": "scene"},
             "azimuth_deg": azimuth, "elevation_deg": elevation, "quality": "soft"}
        ]}),
        "material": _field(data["material"]),
        "texture": _field(data["texture"]),
        "camera.equivalent_focal_mm": _field(data["lens"]),
        "camera.angle": _field(data["camera"]),
        f"subjects.{subject}.appearance": _field("一位虚构成年访客，自然眉形和皮肤纹理"),
        f"subjects.{subject}.hair": _field("符合真实人物结构的自然整理发束，风中保留少量边缘散发"),
        f"subjects.{subject}.clothing": _field(data["wardrobe"]),
        f"subjects.{subject}.pose": _field(data["pose"]),
        f"subjects.{subject}.expression": _field(data["expression"]),
        f"subjects.{subject}.gaze": _field({"target": data["gaze"]}),
    }
    if "focus" in data:
        fields["focus"] = _field(data["focus"])
    brief = {"profile": "portrait", "goal": goal, "subjects": [subject], "fields": fields}
    review = build_draft(brief)
    if not review["ready"]:
        raise ArtPlanError("art_plan_template_incomplete", "样案没有通过场景严格检查。", "approach",
                           details={"route": data["id"], "issues": review["next"]})
    return {
        "id": data["id"], "label": data["label"], "event": event, "visual_cue": cue,
        "focal_order": [anchor_labels[name] for name in attention],
        "negative_space": {"label": negative_title, "box": negative_box},
        "lighting": data["lighting"], "color": data["color"], "brief": brief,
    }


def build_art_plan(request: Any) -> dict:
    """Build an art plan only from an explicitly selected authored approach."""
    if not isinstance(request, dict):
        raise ArtPlanError("art_plan_invalid_request", "艺术方案请求须为 JSON 对象。")
    extra = request.keys() - _REQUEST_KEYS
    if extra:
        key = min(extra, key=repr)
        raise ArtPlanError("art_plan_unknown_key", f"未知方案字段：{key!r}；可用 {', '.join(sorted(_REQUEST_KEYS))}。", str(key),
                           details={"available": sorted(_REQUEST_KEYS)})
    goal = request.get("goal")
    if not _text(goal):
        raise ArtPlanError("art_plan_invalid_goal", "goal 须为 1–500 个字符的非空目标。", "goal")
    approach = request.get("approach")
    if not isinstance(approach, str) or approach not in _APPROACHES:
        raise ArtPlanError("art_plan_unknown_approach",
                           f"请显式选择已有样案方向：{', '.join(sorted(_APPROACHES))}。", "approach",
                           details={"available": sorted(_APPROACHES)})
    subject = request.get("subject", "a")
    if not isinstance(subject, str) or not _SUBJECT.fullmatch(subject):
        raise ArtPlanError("art_plan_invalid_subject", "subject 须为小写稳定主体 ID。", "subject")
    routes = [_build_route(deepcopy(route), goal, subject) for route in _APPROACHES[approach]]
    return {"version": 1, "source": "authored_templates", "approach": approach, "goal": goal, "routes": routes}
