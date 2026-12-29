"""Visible cues for the single-person shot planner, derived from the chosen frame."""
from __future__ import annotations

import re

METHODS = {
    "三分构图": "atl-04-cf9e3946d821",
    "三分法": "atl-04-cf9e3946d821",
    "对角线构图": "atl-04-7d2bebc94d76",
    "框中框": "atl-04-f67358ac8452",
    "框中框构图": "atl-04-f67358ac8452",
    "中心对称": "atl-04-82cdb3b49e65",
    "对称构图": "atl-04-82cdb3b49e65",
    "向心构图": "pattern-radial",
    "引导线": "atl-04-05aa77ec19ba",
    "引导线构图": "atl-04-05aa77ec19ba",
}
CENTER = ("人物居中", "主体居中", "中心构图")


def gaze_column(gaze):
    if isinstance(gaze, dict):
        gaze = gaze.get("target")
    if isinstance(gaze, str):
        from .author_facts import gaze_landing_target
        gaze = gaze_landing_target(gaze) or gaze
        if re.fullmatch(r"(?:看向|看着|注视)?左(?:边|侧|方)|offscreen:left", gaze):
            return 2/3
        if re.fullmatch(r"(?:看向|看着|注视)?右(?:边|侧|方)|offscreen:right", gaze):
            return 1/3
    return .5


def shot_position(shot, x, *, paired_curve=False):
    """Use actual fitted centres, not the nominal side candidate's name."""
    if paired_curve and x > .69:
        return "右下区域"
    if shot == "wide-left":
        return "左下三分点"
    if abs(x-.5) < 1e-8:
        return "画面中轴"
    side = "左" if x < .5 else "右"
    if shot.split("-")[0] in ("portrait", "envfull", "waist", "threequarter", "headshoulders") and min(abs(x-1/3), abs(x-2/3)) > .025:
        return "画面偏" + side + "的位置"
    return side + "侧三分线"


def authored_side(value):
    """Exact qualitative position, not an inferred golden point."""
    if isinstance(value,str) and (match := re.fullmatch(
            r"(?:人物|主体)(?:要|应)?(?:位于|在|靠近?)画面(?:偏)?([左右])(?:侧|边|方)?(?:的?位置)?", value.strip())):
        return match[1]
    return None


# Qualitative room is a relation between the actor and the frame, not a
# second composition technique or an automatic small-person prescription.
FACE_SIDE_MARGIN = .06
GAZE_ROOM_MARGIN = .25


def authored_face_clearance(value):
    return isinstance(value,str) and bool(re.fullmatch(r"(?:人物(?:的)?)?(?:脸|脸部|面部)(?:不|不要|别)(?:贴边|贴画面边缘)",value.strip()))


def authored_gaze_room(value):
    if isinstance(value,str) and (match := re.fullmatch(
            r"(?:留出|保留)(?:画面)?([左右])(?:边|侧|方)(?:的)?(?:视线|目光)空间",value.strip())):
        return match[1]
    return None


def authored_pillar_between(value):
    """Exact ordinal column anchors, not a guessed spatial position."""
    if not isinstance(value,str):return None
    match=re.fullmatch(r"(?:人物|主体)(?:位于|在)(第[一二三四五六七八九十0-9]{1,3}根)(?:立柱)?"
                       r"(?:与|和)(第[一二三四五六七八九十0-9]{1,3}根)立柱之间",value.strip())
    return tuple(part+"立柱" for part in match.groups()) if match and match[1]!=match[2] else None


def allows_position(value, x, gaze):
    if side := authored_side(value):
        return x < .5 if side=="左" else x > .5
    if value in ("左侧留白", "右侧留白", "左侧大面积留白", "右侧大面积留白"):
        return x > .5 if value.startswith("左") else x < .5
    if value in CENTER or value in ("中心对称", "对称构图"):
        return x == .5
    if value in ("三分构图", "三分法"):
        target = gaze_column(gaze)
        return x != .5 and target in (.5, x)
    return True


_CARRIER_PATTERNS = {
    "atl-04-f67358ac8452": r"拱形窗(?:框)?|拱窗|拱廊|拱门|门洞|窗框|窗边|窗前|窗畔|落地窗|柱廊|鸟居|洞口|洞穴入口",
    "atl-04-7d2bebc94d76": r"楼梯|旋梯|斜坡|坡道|石桥|古桥|拱桥|木桥|廊桥|栏杆|斜边",
    "atl-04-82cdb3b49e65": r"拱廊|柱廊|长廊|建筑走廊|对称建筑|鸟居|对称拱门",
    "pattern-radial": r"拱廊|柱廊|长廊|建筑走廊|放射状地砖|放射线|同心圆",
    "atl-04-05aa77ec19ba": r"拱廊|柱廊|长廊|建筑走廊|石桥|古桥|拱桥|木桥|廊桥|楼梯|旋梯|站台|街巷|花径|步行街|轨道|道路|栏杆",
}


# A shadow edge can carry the dominant geometry without a sloped object.
# The receiving surface and visible shape are separate from an unknown
# emitter, direction, or caster. Only complete affirmative claims qualify.
_SHADOW_DIAGONAL = re.compile(
    r"(?:主对角线|对角线构图(?:的主线)?)(?:来自|由|取自)(?P<surface>墙上|墙面上|墙壁上|地面上)(?:的)?"
    r"(?P<shape>三角(?:形)?阴影|斜向阴影|斜线阴影)(?:形成|构成)?")
_SHADOW_FACE_POSITION = re.compile(
    r"(?:人物(?:的)?|主体(?:的)?)?(?:脸|脸部|面部)(?:保持在|处于|位于|落在|在)"
    r"(?P<area>(?:同一)?阴影(?:的)?边缘(?:之外|外侧)|同一阴影(?:内|中))")

def shadow_diagonal_claim(text):
    return _SHADOW_DIAGONAL.fullmatch(text) if isinstance(text,str) else None

def shadow_face_position(text):
    match = _SHADOW_FACE_POSITION.fullmatch(text) if isinstance(text,str) else None
    return ("outside" if "边缘" in match["area"] else "inside") if match else None

def shadow_diagonal_carrier(fields, *, goal=None):
    from .author_facts import excluded_carriers, field_text, scoped_clauses
    text = field_text(fields,"light")
    matches = [m for start,clause,uncertain in scoped_clauses(text)
               if not uncertain and clause == text[start:start+len(clause)]
               and (m:=shadow_diagonal_claim(clause.strip()))]
    if len(matches)!=1:
        return None
    match=matches[0]
    if match["surface"].startswith("墙") and "墙面" in excluded_carriers(fields,goal):
        return None
    return match["surface"]+"的"+match["shape"]


def shadow_diagonal_rendering(fields, *, goal=None):
    """Exact equivalent registry rendering, not arbitrary prose or receipt labels."""
    from .author_facts import field_text
    from .methods import render_method
    if not (carrier:=shadow_diagonal_carrier(fields,goal=goal)):
        return False
    current=field_text(fields,"composition")
    for direction in ("左下到右上","右下到左上","左上到右下","右上到左下"):
        params={"diagonal_direction":direction,"diagonal_element":carrier,
                "figure_relation":"面部避开斜线边缘"}
        if current==render_method("atl-04-7d2bebc94d76",params)["instruction"]:
            return True
    return False


def structural_carrier(fields, name, *, goal=None):
    """A carrier is a literal scene entity, not the method's example default."""
    pattern = _CARRIER_PATTERNS.get(METHODS.get(name))
    if pattern is None:
        return None
    if METHODS.get(name) == "atl-04-7d2bebc94d76" and (shadow := shadow_diagonal_carrier(fields,goal=goal)):
        return shadow
    from .atlas_scene_plan import scene_carriers
    match = re.search(pattern, scene_carriers(fields,goal=goal))
    return match.group() if match else None


def requires_carrier(name):
    return isinstance(name, str) and METHODS.get(name) in _CARRIER_PATTERNS


def environment_line_detail(layout, *, unbound_primary=False):
    """The exact generated suffix follows the already chosen reading point.
    Shared with ownership retirement/admission, not a new carrier inference.
    """
    destination = next((a["label"] for a in layout["anchors"] if a.get("role") == "地标完整可辨"
                        and layout.get("attention", [])[:1] == [a["id"]]), "人物")
    if unbound_primary:
        return "。人物脚底贴合地面"
    if destination != "人物":
        return f"。利用可见环境线条引向{destination}，人物脚底贴合地面"
    return "。用环境线条引向人物，脚底贴合地面"



def automatic_method(fields, family, x, *, goal=None):
    """Select a distinct, evidenced spatial design, not mere x-position."""
    if family in ("face", "scale", "high", "wide"):
        return None
    from .atlas_scene_plan import landmark_for
    if x == .5 and not landmark_for(fields,goal=goal) and structural_carrier(fields, "中心对称",goal=goal):
        return "中心对称"
    frame_carrier = structural_carrier(fields, "框中框",goal=goal)
    if frame_carrier and (family in ("waist", "threequarter", "envfull")
                          or family=="portrait" and frame_carrier in ("拱窗","拱形窗","拱形窗框","拱门","门洞")):
        return "框中框"
    if family in ("portrait", "envfull", "landmark", "environment", "center") and structural_carrier(fields, "引导线",goal=goal):
        return "引导线"
    return None


def method_for_frame(fields, *, goal=None):
    """Project the canonical method qualitatively and retain its visible proof.

    Catalogue defaults remain available to explicit method users. Automatic
    shot generation never claims an arbitrary coverage percentage or count
    for an unmeasured scene.
    """
    entry = fields.get("composition", {})
    name = entry.get("value") if entry.get("status") in ("specified", "inherited", "variable") else None
    layout = fields.get("layout", {})
    if not isinstance(name, str) or name not in METHODS or not str(layout.get("source", "")).startswith("shot:"):
        return None
    anchors = (layout.get("value") or {}).get("anchors", [])
    figure = next((a for a in anchors if a.get("id") == "figure"), None)
    if figure is None:
        return None
    box = figure.get("box")
    if not isinstance(box, (list, tuple)) or len(box) != 4 or not all(isinstance(n, (float, int)) for n in box):
        return None
    x, y, w, h = box
    cx = x+w/2
    carrier = structural_carrier(fields, name,goal=goal)
    mid = METHODS[name]
    targets = None
    body_axis = None
    if requires_carrier(name) and carrier is None:
        if name == "对角线构图":
            from .visual_director import diagonal_body_plan
            body_axis = diagonal_body_plan({"fields": fields, "goal": goal or ""})
        if body_axis is None:
            return None
    if name in ("三分构图", "三分法"):
        if min(abs(cx - 1/3), abs(cx - 2/3)) > .001:
            return None
        line = "左侧纵向三分线" if cx < .5 else "右侧纵向三分线"
        params = {"subject_line": line, "minor_clue": "已有的背景明暗层次"}
        instruction = f"人物沿{line}排列，较宽一侧保留干净的阅读空间。"
        checks = ["人物位于约定三分侧，另一侧保有连续、低干扰的空间。"]
    elif mid == "atl-04-7d2bebc94d76":
        if carrier and carrier == shadow_diagonal_carrier(fields,goal=goal):
            direction = "右下到左上" if cx < .5 else "左下到右上"
            params = {"diagonal_direction":direction, "diagonal_element":carrier,
                      "figure_relation":"面部避开斜线边缘"}
            instruction = (f"让{carrier}的斜边沿{direction}划分连续的明暗色块，"
                           "人物面部避开这条边界。")
            checks = ["对角线由实际受光面上的阴影斜边形成，面部没有被边界切过。"]
        elif body_axis:
            carrier = f"人物{body_axis['action']}的身体动线"
            params = {"diagonal_direction": "左下到右上" if cx <= .5 else "右下到左上",
                      "diagonal_element": carrier, "figure_relation": "沿斜向前进"}
            instruction = (f"让{carrier}呈{params['diagonal_direction']}的斜向走势，"
                           "肩胯与腿部的方向相互呼应，在继续行进的一侧留出空间，"
                           "双脚与躯干完整入画，重心仍由实际支撑脚承担。")
            checks = ["人物的迈步与肩胯形成可辨斜向动势，双脚及躯干完整，前方保有空间；不依赖额外虚构的环境斜边。"]
        else:
            params = {"diagonal_direction": "右下到左上" if cx < .5 else "左下到右上",
                      "diagonal_element": carrier, "figure_relation": "停在斜线的远端"}
            instruction = f"利用{carrier}已有的边缘形成从{params['diagonal_direction']}的连续斜线，让斜线引向人物，避开面部。"
            checks = [f"{carrier}的斜走向清楚，并把视线带向人物而非冲出画框；边缘不切脸。"]
    elif mid == "atl-04-f67358ac8452":
        params = {"frame_element": carrier, "separation": "内框较暗，内景较亮"}
        instruction = f"利用{carrier}可见的开口边缘围出内部画窗，主体与框顶及两侧保留空隙，内框较暗而内景较亮。"
        checks = [f"{carrier}开口边缘实际形成可辨框景；主体不贴边且未被遮住关键部位。",
                  "内外亮暗有层次，框边不抢主体。"]
        targets = [f"利用{carrier}可见的开口边缘围出内部画窗，主体与框顶及两侧保留空隙、关键部位完整。",
                   "内框较暗、内景较亮，框边的对比不超过主体。"]
    elif mid == "atl-04-82cdb3b49e65":
        if abs(cx-.5) > .001:
            return None
        params = {"axis":"垂直中轴", "anchor":"人物", "balance":"结构相当、材质细节允许有变化"}
        instruction = f"沿{carrier}的中央通道正面取景，让人物与纵向中轴重合，两侧已有结构在视觉重量上相互呼应。"
        checks = [f"{carrier}中央轴线清楚，人物位于轴线上，两侧结构平衡且非硬拼复制。"]
    elif mid == "pattern-radial":
        params = {"elements":carrier, "center_x":cx, "center_y":y+h/2, "direction":"inward"}
        instruction = f"利用{carrier}已有的连续轮廓从画面周边向人物所在区域汇合，不增加新的放射装饰，人物轮廓不被线条切断。"
        checks = [f"{carrier}实际形成多条趋向同一阅读点的线或边缘，汇合点与人物有关。"]
    else:
        attention = (layout.get("value") or {}).get("attention", [])
        destination = "人物"
        if attention and attention[0] == "landmark":
            destination = next((a["label"] for a in anchors if a.get("id")=="landmark"), "地标")
        # The centered subject does not establish two physical line
        # carriers. Design one entering edge unless the existing scene
        # independently declares bilateral structure.
        from .atlas_scene_plan import scene_carriers
        bilateral=bool(re.search(r"(?:左右两侧|两侧|两边)(?:的)?"+re.escape(carrier),
                                 scene_carriers(fields,goal=goal)))
        edge = "右下边缘" if cx < .5 else "左下边缘" if cx > .5 or not bilateral else "左右两侧边缘"
        params = {"line_feature":carrier, "edge_start":edge, "destination":destination,
                  "intensity":"边缘清楚但不比主体亮"}
        instruction = f"让{carrier}的连续边缘从{edge}伸入并引向{destination}，线条不穿过人物面部，不在无关处形成更抢眼的分岔。"
        checks = [f"可沿{carrier}实际连续的线条读到{destination}；不是只有摆放位置或随机线条。"]
    from .methods import render_method
    # Validate known catalogue inputs, but don't expose defaults that aren't
    # supported by a particular planned region.
    render_method(mid, params)
    return {"id":mid, "parameters":params, "instruction":instruction, "checks":checks,
            "carrier":carrier, "targets":targets or [instruction]*len(checks), "scope":"qualitative_design_not_pixels"}


# Each plan names where available light comes from, what it touches, and how
# the subject separates. It never invents a fixture or a specific time of day.
LIGHTS = {
    "side": "侧光沿面颊渐隐，靠光一侧明亮，另一侧保留柔和阴影。",
    "rim": "侧后方的光勾出发梢和肩线，轮廓衬在较暗的背景上。面部由环境反光轻轻提亮。",
    "depth": "斜侧光掠过地面，让近处阴影与远处亮面错开。人物落在明暗交界，轮廓清楚。",
    "figure": "侧光沿肩膀和衣料褶皱形成明暗起伏。人物受光的一侧衬在较暗的背景上。",
}


def light_choice(family, side):
    if family in ("waist", "face", "threequarter"):
        return "side" if side == "center" else "rim"
    if family in ("environment", "scale", "wide", "high"):
        return "depth"
    return "figure"


def lighting_evidence(fields, source):
    row = fields.get("light", {})
    if row.get("source") != source:
        return None
    return next((key for key, value in LIGHTS.items() if value == row.get("value")), None)


def light_detail(fields):
    entry = fields.get("light", {})
    value = entry.get("value")
    if not isinstance(value, str) or not re.fullmatch(r"(?:强烈的?|明显的?)?(?:左|右)?侧逆光", value):
        return None
    if not str(fields.get("layout", {}).get("source", "")).startswith("shot:"):
        return None
    if fields.get("layout", {}).get("source", "").startswith(("shot:wide-", "shot:scale-", "shot:environment-", "shot:high-")):
        return "用窄亮边勾出人物轮廓，衬在较暗的环境上。"
    return "让受光侧的发梢与肩线形成窄亮边，亮边衬在暗背景上，阴影侧保留细节。"
