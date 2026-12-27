"""Finite visible hand-held group evidence for solo generated shots.

The planner knows a held action, not the object's extent, shape or scale in
pixels. Its framing prior only leaves room; a geometric repair needs actual
body and union-box observations instead of inventing a prop anchor.
"""
import re

from .author_facts import HELD_SMALL_RELATION
from .joint_geometry import EPS, interval, margins_problem, transformed_box

_ACTIVE = {"specified","inherited","variable"}
_UMBRELLA = re.compile(r"(?:撑着|撑)(?:一把)?(?:半透明|透明|黑色|白色|红色|蓝色|绿色|黄色|油纸|折叠|长柄|遮阳)*(?:雨)?伞")


def held_members(scene, owner):
    fields=scene.get("fields",{})
    # Structured references and blocking need their own explicitly bound
    # object anchors; do not guess a joint group or retarget hidden actors.
    if (scene.get("refs") or any(scene.get("production",{}).get(k) for k in
                                ("blocking","reference_edits","timeline","cast"))):
        return []
    prefix="character." if owner=="main" and any(p.startswith("character.") for p in fields) else f"subjects.{owner}."
    from .portrait_motion import _contact_hidden_parts
    if _contact_hidden_parts(scene,owner) & {"left_hand","right_hand"}:
        return []
    found=[]
    for axis in ("action","hand_gesture"):
        row=fields.get(prefix+axis,{})
        if row.get("status") not in _ACTIVE or str(row.get("source","")).startswith("default:"):
            continue
        text=row.get("value")
        # Local capture suitability does not establish a hold. Reading or
        # using a phone can happen with the object supported by a surface.
        if isinstance(text,str) and (_UMBRELLA.fullmatch(text) or HELD_SMALL_RELATION.fullmatch(text)) and text not in found:
            found.append(text)
    return found


def large_overhead(members):
    return any(_UMBRELLA.fullmatch(x) for x in members)


def planning_group(scene, anchor):
    from .figure_scale import full_figure
    if not full_figure(anchor) and anchor.get("role") not in ("人物上半身","人物大腿以上"):
        return None
    members=held_members(scene,anchor.get("subject"))
    if not members:
        return None
    from .goal_claims import figure_height_claims
    from .visual_locks import field_lock_owner
    hard=bool(field_lock_owner(scene,"layout")) or any(c.height is not None for c in figure_height_claims(scene))
    return {"status":"conditional","subject":anchor["subject"],"members":[anchor["id"],*members],
            "group_box":None,"reason":"held_object_extent_unknown",
            "body_box":list(anchor["box"]),"body_height_author_fixed":hard,
            "scope":"prospective_body_box_and_visible_group_unknown_extent",
            "guidance":"保留可见人物部位、持物手及物件整体，留出相连轮廓的空间；未声明物件尺寸，不推断联合框。"} 


def add_group_requirements(scene, anchors, numeric, add, identify):
    """Only opt-in measurement plans ask for an independent union witness."""
    from .figure_scale import full_figure
    if not str(scene.get("fields",{}).get("layout",{}).get("source","")).startswith("shot:"):
        return
    monitored={r["expected"]["anchor"] for r in numeric}
    layout=scene["fields"]["layout"]["value"]
    for key in sorted(monitored):
        anchor=anchors[key]
        # Initial equal-scale correction contract is whole-figure only.
        if not full_figure(anchor) or not (group:=planning_group(scene,anchor)):
            continue
        add(identify("layout.held_group",key),"held_group","人物与所持物的完整联合外接框",
            {"anchor":key,"members":group["members"],"safe":dict(layout.get("safe",{})),
             "reserved":[x["box"] for x in layout.get("reserved",[])],
             "author_height_fixed":group["body_height_author_fixed"],
             "scope":"manual_observed_union_not_planned_prop_dimensions"},
            "fields.layout.value.anchors",evidence_required=True)


def valid_group_box(box):
    from math import isfinite
    if not isinstance(box,list) or len(box)!=4 or any(type(v) not in (int,float) or not 0<=v<=1 or not isfinite(v) for v in box):
        return False
    x,y,w,h=box
    return w>0 and h>0 and x+w<=1+EPS and y+h<=1+EPS


def group_contains_measured_body(box, metrics, resolutions=None):
    """Check feasibility of containment in the observed group.

    Independent rounding intervals describe possible actual body axes, not
    exact boxes or aesthetic tolerances. For each axis the smallest admitted
    measured extent maximizes the set of centers that can fit in the union.
    Unknown widths/heights do not become planned or invented body sizes.
    """
    resolutions = resolutions or {}
    size_bounds=[]
    for axis, center, size in ((0,"center_x","width_fraction"),(1,"center_y","height_fraction")):
        c=metrics.get(center)
        low,high=(0.,1.) if c is None else interval(c,resolutions.get(center,0.))
        measured=metrics.get(size)
        minimum,maximum=(0.,1.) if measured is None else interval(measured,resolutions.get(size,0.))
        # Does any observed center and admissible extent fit simultaneously?
        # An empty intersection is a proven violation despite rounding.
        start,end=box[axis],box[axis]+box[axis+2]
        group_low=start+minimum/2
        group_high=end-minimum/2
        if max(low,group_low)>min(high,group_high)+EPS:
            return False
        # The attainable size is maximal when the feasible center is closest
        # to the union midpoint. This derives an upper bound, not a guessed
        # center or measured width/height.
        best=min(high,max(low,(start+end)/2))
        largest=max(0.,2*min(best-start,end-best))
        size_bounds.append((minimum,min(maximum,largest)))
    if (area:=metrics.get("area_fraction")) is not None:
        lo,hi=interval(area,resolutions.get("area_fraction",0.))
        width,height=size_bounds
        # Sizes vary independently in these two intervals; their product
        # gives the attainable area range within the actual observed union.
        if lo>width[1]*height[1]+EPS or hi<width[0]*height[0]-EPS:
            return False
    return True


def actual_group_problem(expected, box, metrics, resolutions=None):
    from .joint_geometry import overlap
    if not group_contains_measured_body(box,metrics,resolutions):
        return "联合外接框未包含已测到的人物部位，请复核人物与所持物是否完整。"
    if margins_problem(box,expected["safe"]) or any(min(overlap(box,r))>1e-9 for r in expected["reserved"]):
        return "人物和所持物的联合外接框侵入作者安全留边或留空。"
    return None


def correction_group_problem(results, geometry, corrected):
    """A proposed body transform must also keep its observed connected group."""
    from .joint_geometry import overlap
    for row in results:
        if row["kind"]!="held_group" or row["expected"]["anchor"] not in corrected:
            continue
        expected=row["expected"];anchor=expected["anchor"]
        box=row.get("group_box")
        if row["state"]!="pass" or not box:
            return {"measurement_review":{anchor:"先实测人物、手及所持物联合外接框；只测身体不能证明等比调整后仍完整入画。"}}
        source={}
        for r in results:
            if r["kind"]!="anchor_measurement" or r["expected"]["anchor"]!=anchor:
                continue
            measurement=r.get("measurement",{})
            if measurement.get("resolution") or r.get("state") not in ("pass","fail") or "measured" not in measurement:
                continue
            source[r["expected"]["metric"]]=measurement["measured"]
        if not {"center_x","center_y","height_fraction"} <= source.keys():
            return {"measurement_review":{anchor:"联合纠偏需要实际人体中心与高度，缺失或舍入不确定时先复测。"}}
        proposed=geometry[anchor]
        scale=proposed.get("height_fraction",source["height_fraction"])/source["height_fraction"]
        from math import isfinite
        if not isfinite(scale):
            return {"measurement_review":{anchor:"联合缩放超出可计算数值范围；请复测。"}}
        if "width_fraction" in source and "width_fraction" in proposed and abs(proposed["width_fraction"]/source["width_fraction"]-scale)>EPS:
            return {"measurement_review":{anchor:"人物与持物联合组不能采用不等比缩放。"}}
        pivot=(source["center_x"],source["center_y"])
        center=tuple(proposed.get(k,source[k]) for k in ("center_x","center_y"))
        union=transformed_box(box,pivot=pivot,center=center,scale=scale)
        if not all(isfinite(v) for v in union) or margins_problem(union,expected["safe"]) or any(min(overlap(union,zone))>1e-9 for zone in expected["reserved"]):
            result={"measurement_review":{anchor:"按人体目标移动或等比调整将使联合持物框越界或侵入保留区；先重新规划取景，不执行裁切或拉伸。"}}
            # Prospective bound only, based on observed union and target center.
            # A fixed author body height must not be silently relaxed.
            if not expected["reserved"]:
                from .joint_geometry import fit_group_at_scale, max_group_scale
                _SCALE_POWERS={"height_fraction":1,"width_fraction":1,"area_fraction":2}
                bands={k:(source[k],source[k]) for k in ("center_x","center_y")}
                low,high=0.,float("inf")
                for r in results:
                    if r["kind"]!="anchor_measurement" or r["expected"]["anchor"]!=anchor:
                        continue
                    metric=r["expected"]["metric"];measurement=r.get("measurement",{})
                    if metric not in source or measurement.get("measured") is None:
                        continue
                    target,tol=r["expected"]["target"],r["expected"]["tolerance"]
                    if metric in bands and r["state"]=="fail" and "correction" in measurement:
                        bands[metric]=(max(0.,target-tol),min(1.,target+tol))
                    elif metric in _SCALE_POWERS:
                        power=_SCALE_POWERS[metric]
                        if r["state"]=="pass":
                            low,high=max(low,1.),min(high,1.)
                        elif metric=="height_fraction" and expected["author_height_fixed"]:
                            low,high=max(low,scale),min(high,scale)
                        elif metric=="height_fraction" and "hard_bounds" in r["expected"]:
                            # Reuse the current chosen component of the real
                            # author domain. The prospective union may change
                            # the soft target, never leave that hard range.
                            a,b=r["expected"]["hard_bounds"]
                            low=max(low,a/source[metric])
                            high=min(high,b/source[metric])
                        elif metric!="height_fraction":
                            low=max(low,(max(0.,target-tol)/source[metric])**(1/power))
                            high=min(high,((target+tol)/source[metric])**(1/power))
                fit=fit_group_at_scale(box,pivot,center,tuple(bands[k] for k in ("center_x","center_y")),
                                       expected["safe"],scale,(low,high))
                if fit and all(isfinite(fit[key]) for key in ("scale","max_scale")):
                    bound=max_group_scale(box,pivot,center,expected["safe"])
                    if not isfinite(bound):
                        return result
                    result["group_replan"]={"anchor":anchor,"max_height_at_proposed_center":bound*source["height_fraction"],
                                            "max_height_within_center_bands":fit["max_scale"]*source["height_fraction"],
                                            "candidate_height":fit["scale"]*source["height_fraction"],
                                            "candidate_center":fit["center"],"candidate_group_box":fit["union_box"],
                                            "status":"proposal_requires_acceptance_and_remeasurement",
                                            "note":"这是已测联合框的可行边界，若接触画边或指定留边边界须另行留裕并复测，不是直接出图保证。",
                                            "scope":"proposed_bound_from_manual_union_not_applied"}
            return result
    return None
