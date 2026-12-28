"""Model legible photographic geometry from existing normalized box plans.

One policy predeclares measurement tolerance; rendering only projects its
bounded target region with a few visual cues. It does not infer pixels,
promise backend placement, or replace exact author values.
"""
from math import ceil,floor

from .figure_scale import full_figure

_PARTIAL_ROLES={"人物上半身","人物大腿以上","人物头肩"}


def is_auto_photo(scene):
    from .scene_context import nonphotographic_medium
    fields=scene.get("fields",{})
    layout=fields.get("layout",{})
    source=str(layout.get("source",""))
    return (source.startswith("shot:") and source.endswith(":auto")
            and not layout.get("locked") and "layout" not in scene.get("coherence",{}).get("fixed",{})
            and not nonphotographic_medium(fields))


def figure_metrics(anchor):
    """Historical default for full-figure measurements, including poses."""
    from .portrait_motion import LABELS
    _,_,w,h=anchor["box"]
    values={"height_fraction":min(.02,h*.15),"center_x":.03,"center_y":.03}
    if anchor.get("label") in LABELS.values():
        values["width_fraction"]=min(.02,w*.15)
    return values


def author_face_bounds(scene, anchor):
    """Only a definite literal face range on this sole visible actor.

    No parent/head/full-body percentage is assigned to this face interval.
    """
    if not scene or anchor.get("role")!="面部" or scene.get("profile")!="portrait":
        return None
    from .scene_context import nonphotographic_medium
    from .frame_visibility import _owners
    if nonphotographic_medium(scene.get("fields",{})) or set(_owners(scene))!={anchor.get("subject")}:
        return None
    from .portrait_motion import face_claims
    limits=[(lo,hi) for _,text,lo,hi in face_claims(scene) if
            not text.startswith("头部") and 0<lo<hi<=1]
    if not limits:
        return None
    return [max(lo for lo,_ in limits),min(hi for _,hi in limits)]


def author_height_bounds(scene,anchor):
    """Current connected component of an authored full-figure scale domain.

    Recompute from immutable source claims and the admitted body frame, not
    a receipt or manually widened review interval. Open endpoints are moved
    inward only by arithmetic epsilon for the closed measurement contract.
    """
    if not scene or not full_figure(anchor) or scene.get("profile")!="portrait":
        return None
    from .frame_visibility import _owners
    from .goal_claims import figure_height_claims
    from .joint_geometry import ranged_height, approximate_height, height_domains, height_in_domain, EPS
    if set(_owners(scene))!={anchor.get("subject")}:
        return None
    constraints=[c.constraint for c in figure_height_claims(scene) if not approximate_height(c.constraint)]
    if not any(ranged_height(c) for c in constraints):
        return None
    domain=height_domains(constraints)
    if not domain:
        return None
    h=anchor["box"][3]
    for band in domain:
        if height_in_domain(h,[band]):
            lo,hi,left,right=band
            return [lo if left else lo+2*EPS,hi if right else hi-2*EPS]
    return None


def anchor_metrics(anchor, scene=None):
    """Predeclared targets shared by visual projection and candidate review."""
    if not anchor.get("keep",True):
        return None
    if full_figure(anchor):
        values=figure_metrics(anchor)
        if (bounds:=author_height_bounds(scene,anchor)) is not None:
            values["height_fraction"]={"tolerance":values["height_fraction"],"hard_bounds":bounds}
        return values
    role=anchor.get("role")
    if role=="地标完整可辨":
        return {"height_fraction":.04,"center_x":.04,"center_y":.04}
    if not anchor.get("subject"):
        return None
    if role=="面部":
        bounds=author_face_bounds(scene,anchor)
        tolerance=.05 if bounds is None else {"tolerance":.05,"hard_bounds":bounds}
        return {"height_fraction":tolerance,"center_x":.03,"center_y":.03}
    if role in _PARTIAL_ROLES:
        return {"height_fraction":.03,"center_x":.03,"center_y":.03}
    return None


def photo_measurements(scene,anchors):
    """Recompute from current geometry; never a second editable spec."""
    return {"anchors":{a["id"]:metrics for a in anchors if (metrics:=anchor_metrics(a,scene))}}


def numeric_height_band(anchor,metrics):
    """Print inward-rounded bounds, entirely inside declared acceptance.

    Avoid gratuitous decimals; tenths are reserved for exceptionally tiny
    soft regions. Narrow author range claims remain literal, not invented.
    """
    h=anchor["box"][3]
    configured=metrics["height_fraction"]
    tol=configured["tolerance"] if isinstance(configured,dict) else configured
    lo=max(0.,h-tol);hi=min(1.,h+tol)
    if isinstance(configured,dict) and "hard_bounds" in configured:
        a,b=configured["hard_bounds"]
        lo=max(lo,a);hi=min(hi,b)
    for scale in (100,1000):
        start=ceil(lo*scale-1e-9)
        end=floor(hi*scale+1e-9)
        if 0<start<end:
            return f"{start*100/scale:g}%–{end*100/scale:g}%"
    return None  # very small/degenerate bands need explicit author text


def position_cue(box):
    """Use a meaningful column and relative vertical breathing room.

    A coarse label is not a coordinate guarantee. Heights alone cannot
    convey whether the subject sits low, high, or in the middle.
    """
    x,y,w,h=box
    cx=x+w/2;cy=y+h/2
    if cx<.16: horizontal="画面更靠左"
    elif cx<.27: horizontal="画面偏左，轮廓中心靠左侧四分之一附近"
    elif cx<.40: horizontal="画面偏左，轮廓中心靠左侧三分线附近"
    elif cx<.46: horizontal="画面略偏左"
    elif cx<=.54: horizontal="画面中轴附近"
    elif cx<=.60: horizontal="画面略偏右"
    elif cx<=.73: horizontal="画面偏右，轮廓中心靠右侧三分线附近"
    elif cx<=.84: horizontal="画面偏右，轮廓中心靠右侧四分之一附近"
    else: horizontal="画面更靠右"
    if cy<.44: horizontal+="，纵向中心偏上"
    elif cy>.56: horizontal+="，纵向中心偏下"
    return horizontal


def margin_cue(box, *, omit_redundant_order=False):
    top=box[1];bottom=max(0.,1-box[1]-box[3])
    def band(gap):
        if gap<=1e-9:return "贴近画边但不截断"
        if gap<.03:return "极短留边"
        if gap<.12:return "短留边"
        if gap<.25:return "少量空间"
        if gap<.40:return "较宽空间"
        return "大面积留空"
    upper,lower=band(top),band(bottom)
    relation=("上方留边少于下方" if bottom-top>=.035 else
              "上方留边多于下方" if top-bottom>=.035 else "上下留边接近")
    cue = f"上方{upper}、下方{lower}"
    # Distinct ordered margin bands already state the larger side. Preserve
    # equality/near-equality (including boundary cases) or differences within
    # one band; those convey information the two band labels do not.
    if omit_redundant_order and upper != lower and relation != "上下留边接近":
        return cue
    return cue + "，" + relation


def visible_box_margin_cue(anchor, *, omit_redundant_order=False):
    """Do not describe an authored partial-body boundary as a full-body margin."""
    box=anchor["box"]
    cue=margin_cue(box, omit_redundant_order=omit_redundant_order)
    if anchor.get("role") in ("人物上半身","人物大腿以上") and abs(box[1]+box[3]-1.)<=1e-8:
        upper=cue.split("、下方",1)[0]
        boundary="腰部附近" if anchor["role"]=="人物上半身" else "大腿中下部"
        return upper+"，画面下边缘在"+boundary+"取景，身躯自然连续延出下边缘"
    return cue


def full_height_cue(anchor,metrics):
    from .portrait_motion import LABELS
    band=numeric_height_band(anchor,metrics)
    if not band:
        return None
    label="完整姿态轮廓" if anchor.get("label") in LABELS.values() else "人物从头到脚"
    return f"{label}占画高{band}"


def hold_cue(group):
    """State visible completeness first; a prospective box is conditional."""
    from .held_geometry import large_overhead
    if large_overhead(group["members"][1:]):
        text="完整保留持物手和整把伞，伞面上方与两侧留空间"
    else:
        text="完整保留持物手与所持物，物件与人物轮廓共同留边"
    if group["body_height_author_fixed"]:
        return text+"；同时满足人物指定占高，重取景而非裁切道具或拉伸人体"
    return text+"；若不能兼顾人物占幅与联合轮廓，重取景而非拉伸人体"
