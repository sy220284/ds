"""Visible cues for the single-person shot planner, derived from the chosen frame."""
from __future__ import annotations

import re

METHODS = {
    "三分构图": "atl-04-cf9e3946d821",
    "三分法": "atl-04-cf9e3946d821",
    "对角线构图": "atl-04-7d2bebc94d76",
    "框中框": "atl-04-f67358ac8452",
    "框中框构图": "atl-04-f67358ac8452",
}
CENTER = ("人物居中", "主体居中", "中心构图")


def gaze_column(gaze):
    if isinstance(gaze, dict):
        gaze = gaze.get("target")
    if isinstance(gaze, str):
        if re.fullmatch(r"(?:看向|看着|注视)?左(?:边|侧|方)|offscreen:left", gaze):
            return 2/3
        if re.fullmatch(r"(?:看向|看着|注视)?右(?:边|侧|方)|offscreen:right", gaze):
            return 1/3
    return .5


def allows_position(value, x, gaze):
    if value in CENTER:
        return x == .5
    if value in ("三分构图", "三分法"):
        target = gaze_column(gaze)
        return x != .5 and target in (.5, x)
    return True


def method_for_frame(fields):
    """Resolve a named method without overwriting its author or binding new props."""
    name = fields.get("composition", {}).get("value")
    layout = fields.get("layout", {})
    if not isinstance(name, str) or name not in METHODS or not str(layout.get("source", "")).startswith("shot:"):
        return None
    anchors = (layout.get("value") or {}).get("anchors", [])
    if len(anchors) != 1 or anchors[0].get("id") != "figure":
        return None
    from .methods import render_method
    box = anchors[0].get("box")
    if not isinstance(box, (list, tuple)) or len(box) != 4 or not all(isinstance(n, (float, int)) for n in box):
        return None
    x, y, w, _ = box
    cx = x+w/2
    if name in ("三分构图", "三分法"):
        if min(abs(cx - 1/3), abs(cx - 2/3)) > .001:
            return None
        line = "左侧纵向三分线" if cx < .5 else "右侧纵向三分线"
        params = {"subject_line": line, "minor_clue": "已有的背景明暗层次"}
    elif name == "对角线构图":
        params = {"diagonal_direction": "右下到左上" if cx < .5 else "左下到右上",
                  "diagonal_element": "场景已有的斜边或明暗交界线"}
    else:
        params = {"frame_element": "场景两侧已有的前景边缘或暗部",
                  "head_gap_pct": max(3, min(9, round(y * 60))),
                  "separation": "内框虚化，内景清晰"}
    method = render_method(METHODS[name], params)
    instruction = method["instruction"]
    parameters = method["parameters"]
    # The catalogue assumes gaze and motion. Do not prescribe either for a
    # static portrait, closed eyes or an explicitly directed action.
    if name in ("三分构图", "三分法"):
        instruction = f"人物沿{line}排列，较宽一侧留出约画宽 {method['parameters']['gaze_room_pct']}% 的干净空间。"
    elif name == "对角线构图":
        parameters = params  # omit the catalogue’s automatic walking action
        instruction = (f"用{params['diagonal_element']}形成从{params['diagonal_direction']}的斜线，"
                       "让斜线引向人物，避开面部。")
    return {"id": method["id"], "parameters": parameters, "instruction": instruction}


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
