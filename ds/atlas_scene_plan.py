"""Bounded, reference-derived planning regions; never observations or pixels.

The location must explicitly name the landmark/structural carrier.  These
regions are prospective normalized boxes, not inferred measurements of a site.
"""
from __future__ import annotations

import re

from .core.literal_text import _unquoted_characters
from .workflow import WorkflowError

_LANDMARK = re.compile(r"灯塔|教堂|钟楼|塔楼|城堡|雪山|山峰")
# Direct facility heads denote the venue (e.g. 雪山+滑雪场), not a
# separate whole-object landmark. Do not infer this from arbitrary suffix
# characters: a locative/coordination relation (灯塔旁的观景台, 灯塔海边,
# 教堂和钟楼) must retain its independent physical carrier.
_VENUE_HEAD = re.compile(
    r"(?:滑雪场|滑冰场|游乐园|公园|广场|观景台|咖啡馆|咖啡厅|餐厅|酒店|民宿|客栈|博物馆|展览馆|商场|车站|剧院|市集|市场|度假村|度假区)"
    r"(?=$|[，,。；;！？!?\n\s]|(?:的|附近|旁|前|后|内|外|里|中|上|下|和|与|及))")
_KEEP_TARGET = r"(?:" + _LANDMARK.pattern + r"|人物|主体)"
_KEEP_LIST = _KEEP_TARGET + r"(?:(?:以及|和|与|及|、)" + _KEEP_TARGET + r")*"
_KEEP_CLAIM = re.compile(
    r"(?:请|确保|要求|需要|必须|务必)?(?:保留完整|完整保留|完整呈现|保持完整|完整|保留|不要遮挡|不能遮挡|不得遮挡|不遮挡|禁止遮挡)(?P<prefix>" + _KEEP_LIST + r")"
    r"(?:(?:的)?(?:完整)?(?:轮廓|全貌|入画|可辨|可见))?$|"
    r"(?P<suffix>" + _KEEP_LIST + r")(?:的轮廓)?(?:都|均|必须|应|须)?"
    r"(?:完整入画|完整保留|完整可辨|完整可见|完整呈现|保持完整|保留完整|不要遮挡|不能遮挡|不得遮挡|不被遮挡|不遮挡|禁止遮挡|轮廓不重叠|不重叠|清晰入画|保留)$")
# Both object classes need their own screen real estate.  The numbers below
# are a framing budget, not a real aspect ratio for a particular building.
_WIDE_LANDMARKS = {"城堡", "雪山", "山峰", "教堂"}
_UNCERTAIN = re.compile(r"不是|并非|不要|不在|没有|禁止|避免|不出现|不拍|不显示|不见|不含|不包括|排除|去掉|去除|避开|是否|或者|还是|[?？]|无(?:灯塔|教堂|钟楼|塔楼|城堡|雪山|山峰)|照片|画作|海报|屏幕|倒影|模型")
_ENVELOPES={"灯塔":.34, "钟楼":.36, "塔楼":.38, "教堂":.85,
            "城堡":1.15, "雪山":1.45, "山峰":.90}
_FULL = {"全身", "全景", "远景", "环境大远景"}
_CONTEXT_ROLES = {"ordinary_portrait", "full_figure", "environment_full_figure", "environment_establishing", "action"}


def scene_carriers(fields, *, goal=None):
    """Only affirmative, unquoted named place/structure from active scene."""
    item = fields.get("scene", {})
    if item.get("status") not in ("specified", "inherited", "variable"):
        return ""
    value = item.get("value")
    if not isinstance(value, str):
        # A typed description is still text; its unrelated controls are not.
        value = value.get("description") if isinstance(value, dict) else None
    if not isinstance(value, str):
        return ""
    visible_chars = dict(_unquoted_characters(value))
    visible = "".join(visible_chars.get(i, " ") for i in range(len(value)))
    from .author_facts import remove_excluded_carriers
    return "" if _UNCERTAIN.search(visible) else remove_excluded_carriers(visible, fields, goal)


# Explicit permission for a carrier to serve as context is not an
# instruction to erase the physical place. A type is only downgraded when
# grounded in the current scene (or its uniquely matching mountain alias).
_CONTEXT_CLAIM = re.compile(r"(?P<target>"+_LANDMARK.pattern+r")"
    r"(?:只是|仅是|只作为|仅作为|作为)(?:环境提示|背景线索|环境陪衬|背景)(?:，|,)?"
    r"(?:不必|无需|可以不)(?:完整入画|完整可见|完整呈现|保留全貌)")


# A distant named object allowed to be mildly soft is a real background
# carrier, not a protected independent subject. It remains present, and
# explicit whole-contour/first-read requirements still take precedence.
_BACKGROUND_SOFT = re.compile(r"(?P<place>(?:远处|远景(?:中的)?|背景(?:中的)?)(?P<target>"+_LANDMARK.pattern+r"))"
    r"(?:可以|允许)(?:稍虚|略虚|稍微虚化|略微虚化|轻微虚化|稍稍虚化)")

def landmark_background_blur_claim(text):
    return _BACKGROUND_SOFT.fullmatch(text) if isinstance(text,str) else None


def landmark_context_claim(text):
    return _CONTEXT_CLAIM.fullmatch(text) if isinstance(text,str) else None


def _context_target(types, text):
    match=landmark_context_claim(text)
    if not match:
        return None
    target=match["target"]
    if target in types:
        return target
    # Snow mountain and peak refer to the same physical family only when
    # there is exactly one named mountain carrier in the actual scene.
    together=types & {"雪山","山峰"}
    return next(iter(together)) if target in {"雪山","山峰"} and len(together)==1 else None


def landmark_context_target(fields, text, *, goal=None):
    return _context_target(set(_LANDMARK.findall(scene_carriers(fields,goal=goal))),text)


def landmark_roles_for(fields, *, goal=None):
    """Roles of known scene carriers, in source order.

    A venue modifier is context, a separately named landmark is an
    independent object, and an exact authored keep/first-read upgrades
    either to protected. The upgrade cannot introduce a landmark without
    affirmative scene evidence. Repeated independent use wins over a
    venue-only mention of the same type.
    """
    from .author_facts import field_text, goal_primary_targets, scoped_clauses
    roles = {}
    text = scene_carriers(fields, goal=goal)
    for hit in _LANDMARK.finditer(text):
        role = "context" if _VENUE_HEAD.match(text, hit.end()) else "independent"
        if hit.group() not in roles or role == "independent":
            roles[hit.group()] = role
    if not roles:
        return roles
    protected = set(goal_primary_targets(goal))
    for source in (goal,field_text(fields,"depth"),field_text(fields,"focus")):
        for _,clause,uncertain in scoped_clauses(source):
            if not uncertain:
                if soft:=landmark_background_blur_claim(clause.strip()):
                    if soft["target"] in roles and soft["place"] in text:
                        roles[soft["target"]]="context"
                elif target:=_context_target(set(roles),clause.strip()):
                    roles[target]="context"
    for source in (goal, field_text(fields, "scene")):
        for _, clause, uncertain in scoped_clauses(source):
            if not uncertain and (match := _KEEP_CLAIM.fullmatch(clause.strip())):
                protected.update(_LANDMARK.findall(match["prefix"] or match["suffix"]))
    for landmark in roles.keys() & protected:
        roles[landmark] = "protected"
    return roles


def landmarks_for(fields, *, goal=None):
    """Independently visible or explicitly protected landmark types."""
    return tuple(key for key, role in landmark_roles_for(fields, goal=goal).items() if role != "context")


def landmark_for(fields, *, goal=None):
    matches = landmarks_for(fields,goal=goal)
    return matches[0] if len(matches)==1 else None


def eligible_landmarks(scene, policy):
    if (policy["role"] not in _CONTEXT_ROLES or policy["blocked"] or
            scene.get("refs") or scene.get("production", {}).get("cast") or
            scene.get("production", {}).get("reference_edits") or
            scene.get("fields", {}).get("visual_priority", {}).get("status") in ("specified","inherited","variable")):
        return ()
    return landmarks_for(scene.get("fields", {}),goal=scene.get("goal"))


def eligible_landmark(scene, policy):
    matches=eligible_landmarks(scene,policy)
    return matches[0] if len(matches)==1 else None


def landmark_figure_height(family, ratio, landmark):
    """Shared proposed full-figure scale budget for one landmark class."""
    fit = min(1.0, max(0.0, (ratio - .5)/1.3))
    if landmark in _WIDE_LANDMARKS:
        fit *= .7
    if family == "portrait":
        return .80 + .06*fit
    if family == "envfull":
        return .60 + .09*fit
    if family == "landmark":
        return .30 + .12*fit
    return None


def geometry_parameters(params, family, ratio, landmark, exact):
    """Distinct full-figure scale targets under the same layout contract."""
    x, y, h, scale, angle, lens = params
    if not landmark or exact is not None or scale not in _FULL:
        return params
    target=landmark_figure_height(family,ratio,landmark)
    if target is None:
        return params
    # Preserve original unrounded vertical placement for the normalized box.
    return x, .92 - target/2, round(target,4), scale, angle, lens


def landmark_figure_width_budget(center_x, landmarks, ratio):
    """Maximum centered figure width compatible with the same landmark margins.

    The .22 minimum landmark height and normalized gaps match the downstream
    disjoint layout witness. Try both actual sides, never assume an unknown
    real landmark dimension.
    """
    left,right=center_x-.035-.045,.955-center_x-.035
    needs=[.22*_ENVELOPES[name]/ratio for name in landmarks]
    if len(needs)==1:
        return 2*max(left-needs[0],right-needs[0])
    if len(needs)==2:
        return 2*max(min(left-needs[0],right-needs[1]),min(left-needs[1],right-needs[0]))
    return 0.


def landmark_layout(anchor, landmark, ratio, family, *, environment_first=False, open_space=False):
    """Reserve a second disjoint area using the actual proposed figure box.

    When neither side fits, don't draw a miniature/distorted landmark or
    modify an authored height. Let the candidate planner exclude this shot.
    """
    x, y, w, h = anchor["box"]
    gap = .035
    left, right = x-gap-.045, .955-(x+w)-gap
    available = max(left, right)
    # Allocate a region using an approximate physical screen aspect budget.
    # Narrower canvases reduce the proposed landmark height when necessary;
    # never squeeze its horizontal geometry to fit. The budget is not an
    # actual measured width/height of a specific tower or mountain.
    envelope = _ENVELOPES[landmark]
    height = .30 if open_space else {"landmark":.70, "envfull":.58}.get(family,.48)
    if landmark in _WIDE_LANDMARKS:
        height *= .80
    height = min(height, available * ratio / envelope)
    if height < .22:
        raise WorkflowError("shot_landmark_space", "当前人物尺度与画幅无法同时保留可辨地标，请放宽人物占比或调整画幅。", "layout")
    width = height * envelope / ratio
    left_side = left >= right
    bx = .045 + (available-width)/2 if left_side else x+w+gap+(available-width)/2
    by = .08 if family == "landmark" else .16
    other = {"id":"landmark", "label":landmark, "role":"地标完整可辨",
             "box":[bx, by, width, height], "layer":"background", "keep":True}
    anchor = {**anchor, "layer":"midground"}
    primary = "landmark" if environment_first or family in ("landmark","environment","wide","high") or h<=.25 else "figure"
    return {"anchors":[anchor, other],
            "attention":[primary, "figure" if primary == "landmark" else "landmark"],
            "relations":[{"kind":"no_overlap","a":"figure","b":"landmark"}]}


def joint_landmark_layout(anchor, landmarks, ratio, family, *, environment_first=False, open_space=False):
    """Bounded two-carrier screen budget, preserving disjoint readable boxes.

    Unknown real physical proportions are not measured. The conservative
    screen envelopes are the existing planning estimates, never observations.
    """
    if len(landmarks)==1:
        return landmark_layout(anchor,landmarks[0],ratio,family,
                               environment_first=environment_first,open_space=open_space)
    if len(landmarks)!=2:
        raise WorkflowError("shot_landmark_space","现有自动布局仅能同时明确两类地标；三类及以上需作者提供布局。","layout")
    x,y,w,h=anchor["box"]
    gap,margin=.035,.045
    available=(x-gap-margin,1-margin-(x+w)-gap)
    height_budget=.30 if open_space else {"landmark":.70,"envfull":.58}.get(family,.48)
    choices=[]
    # Keep source order as deterministic tie breaker. Both left/right orders
    # are checked so a broader carrier can occupy the broader available side.
    for order in ((0,1),(1,0)):
        placement=[]
        for side,i in enumerate(order):
            name=landmarks[i];envelope=_ENVELOPES[name]
            height=min(height_budget*(.8 if name in _WIDE_LANDMARKS else 1.),available[side]*ratio/envelope)
            if height<.22:
                break
            width=height*envelope/ratio
            left=margin if side==0 else x+w+gap
            box=[left+(available[side]-width)/2,.08 if family=="landmark" else .16,width,height]
            placement.append((i,{"id":"landmark" if i==0 else f"landmark-{i+1}",
                                 "label":name,"role":"地标完整可辨","box":box,"layer":"background","keep":True}))
        if len(placement)==2:
            score=min(a["box"][3] for _,a in placement)
            choices.append((score,placement))
    if not choices:
        raise WorkflowError("shot_landmark_space","当前人物与两类地标在该画幅无共同可辨空间，请放宽人物占比、调整画幅或明确布局。","layout")
    _,best=max(choices,key=lambda c:c[0])
    other=[a for _,a in sorted(best)]
    planned=[{**anchor,"layer":"midground"},*other]
    ids=[a["id"] for a in planned]
    first_landmark=environment_first or family in ("landmark","environment","wide","high") or h<=.25
    return {"anchors":planned,"safe":{"left":margin,"right":margin},
            "attention":[*ids[1:],ids[0]] if first_landmark else ids,
            "relations":[{"kind":"no_overlap","a":a,"b":b} for i,a in enumerate(ids) for b in ids[i+1:]]}



def validate_atlas_scene_plan(scene):
    """Catch stale generated scene carriers at the strict delivery boundary."""
    from .scene_visual_effects import stale_author_fact_effects, paired_rail_evidence, _near_curve_view
    issues = stale_author_fact_effects(scene)
    fields = scene.get("fields", {})
    layout = fields.get("layout", {})
    from .shot_semantics import STAIR_PORTRAIT_PAIR_ANGLE
    angle = fields.get("camera.angle", {})
    if (angle.get("source")=="shot:high-right" and angle.get("value")==STAIR_PORTRAIT_PAIR_ANGLE
            and not paired_rail_evidence(scene)):
        issues.append({"severity":"error","code":"SHOT_CURVE_CAMERA_CARRIER_CHANGED","path":"fields.camera.angle",
                       "message":"当前机位从双扶手内侧向外侧取景，但已缺少双扶手载体；请重新取景或明确修订机位。"})
    from .visual_director import diagonal_body_plan, BODY_DIAGONAL_SOURCE
    from .shot_language import requires_carrier, structural_carrier, method_for_frame
    composition = fields.get("composition", {})
    name = composition.get("value") if composition.get("status") in ("specified", "inherited", "variable") else None
    carrier = structural_carrier(fields, name, goal=scene.get("goal")) if requires_carrier(name) else None
    body_axis = diagonal_body_plan(scene) if name == "对角线构图" and not carrier else None
    generated = [path for path, row in fields.items() if row.get("source") == BODY_DIAGONAL_SOURCE]
    if generated and (not body_axis or not body_axis["generated"] or generated != [body_axis["path"]]):
        issues.append({"severity":"error","code":"SHOT_BODY_DIAGONAL_STALE","path":"fields.composition",
                       "message":"自动迈步方案不再受到当前对角线、动作和完整人物布局的支持，请重新选取构图或确认动作。"})
    if not str(layout.get("source","")).startswith("shot:"):
        return issues
    value = layout.get("value")
    if not isinstance(value, dict):
        return issues
    from .author_facts import excluded_carriers, scoped_matches, field_text
    from .figure_scale import full_figure
    if ("楼梯" in excluded_carriers(fields,scene.get("goal")) and any(full_figure(a) for a in value.get("anchors",[]) if isinstance(a,dict))
            and any(h.state=="affirmed" for h in scoped_matches(field_text(fields,"scene"),r"(?:螺旋楼梯|旋梯|楼梯|台阶)(?:上|的梯段)",physical_owner=True))):
        issues.append({"severity":"error","code":"SHOT_SUPPORT_EXCLUDED","path":"fields.negative",
                       "message":"全身人物站在明确阶面，但同时排除了可见承重楼梯；请选择可隐藏足部的相容景别或修订排除。"})
    controls=value.get("controls",{})
    if isinstance(controls,dict) and isinstance(geometry:=controls.get("geometry"),list) and any(
            isinstance(row,dict) and row.get("kind")=="open_curve_pair" for row in geometry):
        from .layout_geometry import guides
        figure=next((a.get("box") for a in value.get("anchors",[]) if isinstance(a,dict) and a.get("id")=="figure"),None)
        paths=[path for guide in guides(controls,fields) if guide.get("kind")=="open_curve_pair" for path in guide["paths"]]
        blocked=not paired_rail_evidence(scene) or not _near_curve_view(scene) or not isinstance(figure,list) or len(figure)!=4
        if not blocked:
            x,y,w,h=figure
            blocked=any(x<=px<=x+w and y<=py<=y+h for path in paths for px,py in path)
        if blocked:
            issues.append({"severity":"error","code":"SHOT_CURVE_PAIR_CARRIER_CHANGED","path":"fields.layout.value.controls.geometry",
                           "message":"自动双弧构图缺少当前双扶手、斜俯机位或可辨人物的分离空间，请重新取景。"})
    if requires_carrier(name) and (not (carrier or body_axis) or method_for_frame(fields,goal=scene.get("goal")) is None):
        issues.append({"severity":"error","code":"SHOT_STRUCTURE_REQUIRED","path":"fields.composition",
                       "message":"当前镜头的实际场景载体或位置不再满足所选构图。请明确可见结构并重新取景。"})
    planned = [anchor.get("label") for anchor in value.get("anchors",[]) if anchor.get("role")=="地标完整可辨"]
    roles = landmark_roles_for(fields, goal=scene.get("goal"))
    required = {name for name, role in roles.items() if role != "context"}
    # A later explicit keep/first-read request on an existing venue must
    # not silently reuse the old single-figure complete-body shot. Keep the
    # same strict carrier boundary for previously generated landmark boxes.
    changed = bool(planned and set(planned) != required)
    if (not planned and required and str(layout.get("source", "")).endswith(":auto")
            and any(full_figure(a) for a in value.get("anchors", []) if isinstance(a, dict))):
        changed = any(role == "protected" for role in roles.values())
        if not changed:
            # Only missing independent geometry needs a fresh policy check.
            # Reuse the planning eligibility, including authored priority,
            # back view and reference boundaries; do not rescan every ordinary
            # candidate or change explicit legacy shot-options transactions.
            from .composition_policy import classify_scene
            policy = classify_scene(scene)
            changed = not policy["facts"]["back"] and bool(eligible_landmarks(scene, policy))
    if changed:
        issues.append({"severity":"error","code":"SHOT_LANDMARK_CARRIER_CHANGED","path":"fields.layout.value.anchors",
                       "message":"当前场景的必保地标与自动规划的地标区域不一致，请重新规划或明确更改布局。"})
    return issues



def visual_height_cue(height):
    """Human-readable relative scale, not a made-up exact measurement."""
    if height < .12:
        return "是大面积环境中的极小落点"
    if height < .22:
        return "约占画高六分之一"
    if height < .29:
        return "约占画高四分之一"
    if height < .38:
        return "约占画高三分之一"
    if height < .46:
        return "约占画高五分之二"
    if height < .54:
        return "约占半幅画高"
    if height < .60:
        return "略高于半幅画高"
    if height < .71:
        return "约占画高三分之二"
    if height < .80:
        return "约占画高四分之三"
    if height < .89:
        return "约占画高五分之四"
    return "接近整幅画高，仍保留边距"
