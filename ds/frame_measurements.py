"""Opt-in numerical checks of explicitly supplied human observations.

No media access and no inference from a qualitative pass checkbox.
"""
from math import isfinite
from urllib.parse import quote
from .joint_geometry import (BOX_METRICS, complete_box, interval, margins_problem, overlap, physical_problem, spatial_problem, outline_gap, rounded_box_bounds, union_covers_box)

METRICS = {'height_fraction': ('高度占画高',lambda b:b[3]),
           'width_fraction': ('宽度占画宽',lambda b:b[2]),
           'center_x': ('中心距左边比例',lambda b:b[0]+b[2]/2),
           'center_y': ('中心距上边比例',lambda b:b[1]+b[3]/2),
           'area_fraction': ('外接框面积占画面',lambda b:b[2]*b[3])}


def _number(value):
    return type(value) in (int,float) and 0<=value<=1 and isfinite(value)


def _error(message,path):
    from .frame_review import FrameReviewError
    return FrameReviewError('FRAME_REVIEW_INVALID_MEASUREMENT',message,path)


def requirements(policy,anchors,*,scene=None):
    if policy is None:return []
    if policy == "figures":
        from .figure_scale import full_figure
        from .planned_visual_geometry import figure_metrics
        targets = {key: figure_metrics(row) for key,row in anchors.items() if full_figure(row)}
        if not targets:
            raise _error("需要可见且必保的全身锚点，明确填写 subject 和 role=人物全身。", "measurements")
        policy = {"anchors": targets}
    if type(policy) is not dict or set(policy)!={'anchors'} or type(policy['anchors']) is not dict or not 1<=len(policy['anchors'])<=64:
        raise _error('量化配置使用 {"anchors":{"锚点ID":{"height_fraction":0.02}}}；数值是绝对比例容差。','measurements')
    rows=[]
    for anchor_id,metrics in sorted(policy['anchors'].items(),key=lambda kv:str(kv[0])):
        path=f'measurements.anchors.{anchor_id}'
        if type(anchor_id) is not str or anchor_id not in anchors:
            raise _error('选择当前计划中可见且有 expected.box 的锚点。',path)
        if type(metrics) is not dict or not metrics or not set(metrics)<=set(METRICS):
            raise _error('为选中的 height_fraction、width_fraction、center_x、center_y 或 area_fraction 填写容差。',path)
        anchor=anchors[anchor_id];box=anchor['box']
        for metric,configured in sorted(metrics.items()):
            from .planned_visual_geometry import author_face_bounds, author_height_bounds
            bounds=(author_face_bounds(scene,anchor) or author_height_bounds(scene,anchor)) if metric=="height_fraction" else None
            tolerance=configured
            if type(configured) is dict:
                claimed=configured.get("hard_bounds")
                if (set(configured)!={"hard_bounds","tolerance"} or
                    type(claimed) is not list or len(claimed)!=2 or not all(_number(x) for x in claimed) or
                    bounds is None or claimed != bounds):
                    raise _error('hard_bounds 仅能与当前明确作者人物或面部占高原文区间一致，不可任意声明或放宽。',path+'.'+metric)
                tolerance=configured["tolerance"]
            if not _number(tolerance):raise _error('容差须为0至1的有限数值，例如0.02表示2个百分点。',path+'.'+metric)
            label,calculate=METRICS[metric];target=calculate(box)
            if bounds is not None and not bounds[0]-1e-12 <= target <= bounds[1]+1e-12:
                raise _error('人物或面部量化目标超出明确作者区间，先调整画面规格。',path+'.'+metric)
            rows.append({'id':f'layout.measure:{quote(anchor_id,safe="-_.")}:{metric}',
                         'kind':'anchor_measurement','label':f"{anchor['label']}·{label}",
                         'expected':{'anchor':anchor_id,'metric':metric,'target':target,'tolerance':tolerance,
                                     'unit':'fraction_of_frame','box':list(box),
                                     **({'hard_bounds':bounds} if bounds is not None else {})},
                         'source':'fields.layout.value.anchors','required':True})
    return rows


def validate_item(item,requirement,path):
    numerical=requirement['kind']=='anchor_measurement'
    if 'measured' in item:
        if not numerical:raise _error('measured 只适用于显式开启的量化检查项。',path+'.measured')
        if not _number(item['measured']):raise _error('实测比例须为0至1的有限数值；60%填写0.60，不读取图片。',path+'.measured')
    if 'resolution' in item:
        if not numerical or 'measured' not in item or not _number(item['resolution']) or not 0 < item['resolution'] <= .01:
            raise _error('resolution 只用于已填写的实测量，表示独立的舍入步长（大于0且不超过0.01）。',path+'.resolution')
    if numerical and item['state'] in ('pass','fail') and 'measured' not in item:
        raise _error('量化检查不能只勾选通过/失败；请填写 measured，未测量时填 state=unknown。',path+'.measured')


def acceptance_bounds(expected):
    """Hard author interval intersects the existing quantitative tolerance."""
    lower=max(0.,expected["target"]-expected["tolerance"])
    upper=min(1.,expected["target"]+expected["tolerance"])
    if "hard_bounds" in expected:
        a,b=expected["hard_bounds"]
        lower,upper=max(lower,a),min(upper,b)
    return lower,upper


def evaluate(item,requirement):
    if not item or requirement['kind']!='anchor_measurement':return None
    state=item['state']
    result={'state':state,'evidence':'manual_numeric_observation','media_read':False}
    if 'measured' not in item:return result
    expected=requirement['expected'];value=item['measured'];error=abs(value-expected['target'])
    lower,upper=acceptance_bounds(expected)
    within=lower-1e-12<=value<=upper+1e-12
    if "hard_bounds" in expected:
        result.update({"hard_bounds":expected["hard_bounds"],"acceptance_interval":[lower,upper]})
    # Explicit fail is never promoted; unknown remains unknown even with a number.
    # A declared rounding interval may straddle a boundary. Do not
    # silently widen aesthetic tolerance or classify that uncertainty as pass.
    resolution = item.get('resolution', 0.)
    if resolution:
        lo, hi = interval(value, resolution)
        inside = lo >= lower-_EPS and hi <= upper+_EPS
        outside = hi < lower-_EPS or lo > upper+_EPS
        within = inside
        result.update({'resolution':resolution,'measurement_interval':[lo,hi]})
        if state=='pass':
            state = 'pass' if inside else 'fail' if outside else 'unknown'
    elif state=='pass' and not within:
        state='fail'
    result.update({'state':state,'measured':value,'target':expected['target'],'tolerance':expected['tolerance'],
                   'absolute_error':error,'within_tolerance':within,'submitted_state':item['state']})
    if not within and state == "fail" and not resolution:
        metric = expected['metric']
        target = expected['target']
        result["delta_percentage_points"] = round(100 * (value-target), 6)
        if metric in ("center_x", "center_y"):
            unit, negative, positive = (("画宽", "左", "右") if metric == "center_x"
                                        else ("画高", "上", "下"))
            action = f"向{negative if value > target else positive}移{error:.2%}{unit}"
        else:
            action = f"{'缩小' if value > target else '增大'}至{target:.2%}"
            if value > 0 and metric in ("height_fraction", "width_fraction"):
                ratio = target/value
                if not isfinite(ratio*100):
                    result["correction_unavailable"] = "outside_numeric_range"
                    return result
                result["target_to_observed_ratio"] = ratio
                action += f"（按实测的{ratio:.1%}调整）"
        result["correction"] = f"{requirement['label']}：{action}。"
    return result


_EPS = 1e-12


def _physical_problem(metrics):
    # Keep the internal name for callers using exact proposed geometry.
    return physical_problem(metrics)


def impossible_figures(requirements, records):
    """Find impossible supplied geometry, never infer from images."""
    anchors, resolutions = {}, {}
    for requirement in requirements:
        if requirement["kind"] != "anchor_measurement":
            continue
        item = records.get(requirement["id"], {})
        if item.get("state") == "unknown" or "measured" not in item:
            continue
        expected = requirement["expected"]
        anchors.setdefault(expected["anchor"], {})[expected["metric"]] = item["measured"]
        resolutions.setdefault(expected["anchor"], {})[expected["metric"]] = item.get("resolution", 0.)
    return {anchor: reason for anchor, metrics in anchors.items()
            if (reason := physical_problem(metrics, resolutions[anchor]))}


def _exact_boxes(requirements, records):
    """Use only complete exact observations; uncertain rounding is not exact."""
    axes, rounded = {}, set()
    for req in requirements:
        if req["kind"] != "anchor_measurement":
            continue
        item=records.get(req["id"], {})
        if item.get("state") not in ("pass","fail") or "measured" not in item:
            continue
        anchor, metric=req["expected"]["anchor"], req["expected"]["metric"]
        if item.get("resolution"):
            rounded.add(anchor)
        axes.setdefault(anchor,{})[metric]=item["measured"]
    return {a:box for a,values in axes.items() if a not in rounded and (box:=complete_box(values)) is not None}


def _required_occlusions(requirements):
    hard = {r["expected"]["anchor"] for r in requirements if r["kind"]=="anchor" and r["required"]}
    groups = {}
    for row in requirements:
        expected = row["expected"]
        if row["kind"]=="spatial_relation" and expected["kind"]=="occludes" and expected["b"] in hard:
            groups.setdefault(expected["b"], []).append(row)
    return groups


def _coverage_issues(requirements, occluder_boxes, target_boxes, *, corrected=None):
    """Only supplied complete rectangles can prove total occlusion."""
    issues = {}
    for target, rows in _required_occlusions(requirements).items():
        names = {row["expected"]["a"] for row in rows}
        if corrected is not None and not ({target} | names) & corrected:
            continue
        if target in target_boxes and union_covers_box(target_boxes[target],
                [occluder_boxes[a] for a in sorted(names) if a in occluder_boxes]):
            for row in rows:
                issues[row["id"]] = "已声明遮挡关系的实测外接框并集覆盖整个必保锚点；请复核并为它保留可见位置。"
    return issues


def _joint_issues(requirements, boxes, *, corrected=None):
    """Report a proven violation; corrections require complete affected boxes."""
    hard = {r["expected"]["anchor"] for r in requirements if r["kind"] == "anchor" and r["required"]}
    issues={}
    for r in requirements:
        expected=r["expected"]
        if r["kind"]=="spatial_relation" and expected["kind"] in ("left_of","no_overlap","touch","occludes"):
            names={expected["a"],expected["b"]}
            if corrected is not None and not names & corrected:
                continue
            if names <= boxes.keys():
                if spatial_problem(expected["kind"],boxes[expected["a"]],boxes[expected["b"]],expected.get("tolerance",0.)):
                    issues[r["id"]]="实测或拟调整的外接框与空间关系不相容。"
            elif corrected is not None:
                issues[r["id"]]="另一个关系锚点尚未完整实测，请先复核联合框位。"
        elif r["kind"]=="outline_clearance":
            names={expected["a"],expected["b"]}
            if corrected is not None and not names & corrected:
                continue
            if names <= boxes.keys():
                if outline_gap(boxes[expected["a"]],boxes[expected["b"]])+1e-9<expected["min_gap"]:
                    issues[r["id"]]="实测或拟调整的外接框不满足已声明的轮廓距离。"
            elif corrected is not None:
                issues[r["id"]]="轮廓间距涉及未完整测量的锚点；先复测。"
        elif r["kind"] in ("safe_margin","reserved"):
            names=hard if corrected is None else hard & corrected
            for name in sorted(names):
                if name not in boxes:
                    if corrected is not None:
                        issues[r["id"]]="必保锚点尚无完整实测外接框，请先测量联合留边。"
                    continue
                box=boxes[name]
                if r["kind"]=="safe_margin":
                    failed=margins_problem(box,{expected["side"]:expected["minimum_fraction"]})
                else:
                    failed=min(overlap(box,expected["box"]))>1e-9
                if failed:
                    issues[r["id"]]=f"必保锚点 {name} 的外接框侵入声明的留边或留空。"
    issues.update(_coverage_issues(requirements, boxes, boxes, corrected=corrected))
    return issues


def observed_joint_issues(requirements, records, invalid_figures):
    """Qualitative pass cannot override proven measured contradictions."""
    boxes=_exact_boxes(requirements,records)
    issues=_joint_issues(requirements,{a:b for a,b in boxes.items() if a not in invalid_figures})
    from .held_geometry import actual_group_problem
    all_axes, resolutions = {}, {}
    for r in requirements:
        item=records.get(r["id"],{})
        if r["kind"]=="anchor_measurement" and item.get("state") in ("pass","fail") and "measured" in item:
            exp=r["expected"];anchor,metric=exp["anchor"],exp["metric"]
            all_axes.setdefault(anchor,{})[metric]=item["measured"]
            resolutions.setdefault(anchor,{})[metric]=item.get("resolution",0.)
    if any(any(values.values()) for values in resolutions.values()):
        outer,inner={},{}
        for anchor,metrics in all_axes.items():
            if anchor in invalid_figures:
                continue
            out,inside=rounded_box_bounds(metrics,resolutions[anchor])
            if out is not None:outer[anchor]=out
            if inside is not None:inner[anchor]=inside
        # Inner boxes are contained in *every* possible actual rectangle.
        # Their positive overlap, intrusion, reversed order or too-small
        # clearance proves a violation despite uncertain edge rounding.
        monotone=[r for r in requirements if r["kind"]!="spatial_relation" or
                  r["expected"]["kind"] in ("left_of","no_overlap")]
        issues.update(_joint_issues(monotone,inner))
        # Guaranteed inner occluders cover every possible target only when
        # their union covers its outer envelope.
        issues.update(_coverage_issues(requirements,inner,outer))
        for r in requirements:
            exp=r["expected"]
            if r["kind"]!="spatial_relation" or exp["kind"] not in ("touch","occludes") or not {exp["a"],exp["b"]}<=outer.keys():
                continue
            a,b=exp["a"],exp["b"];tol=exp.get("tolerance",0.)+1e-9
            lap=overlap(outer[a],outer[b])
            if exp["kind"]=="occludes" and min(lap)<=tol:
                issues[r["id"]]="即使考虑舍入区间，外接框也没有足够的重叠区域。"
            elif exp["kind"]=="touch" and (outline_gap(outer[a],outer[b])>tol or
                    a in inner and b in inner and min(overlap(inner[a],inner[b]))>tol):
                issues[r["id"]]="考虑舍入仍不能满足接触框关系。"
    for r in requirements:
        item=records.get(r["id"],{})
        exp=r["expected"]
        if r["kind"]=="held_group" and item.get("state") in ("pass","fail") and item.get("group_box"):
            anchor=exp["anchor"]
            if reason:=actual_group_problem(exp,item["group_box"],all_axes.get(anchor,{}),resolutions.get(anchor,{})):
                issues[r["id"]]=reason
    return issues


def observed_occlusion_uncertainties(requirements, records, invalid_figures):
    """Rounded observations may permit both full and partial coverage.

    Outer occluders and inner target are conservative envelopes; if they
    cannot rule out coverage, do not turn an ambiguous number into a pass.
    Absent geometry still belongs to the existing manual review workflow.
    """
    axes, resolutions = {}, {}
    for row in requirements:
        item=records.get(row["id"],{})
        if row["kind"]!="anchor_measurement" or item.get("state") not in ("pass","fail") or "measured" not in item:
            continue
        anchor,metric=row["expected"]["anchor"],row["expected"]["metric"]
        if anchor not in invalid_figures:
            axes.setdefault(anchor,{})[metric]=item["measured"]
            resolutions.setdefault(anchor,{})[metric]=item.get("resolution",0.)
    issues={}
    for target, rows in _required_occlusions(requirements).items():
        # A complete measured subset may already cover the required target;
        # unrelated missing/partial measurements must not erase its evidence.
        names={row["expected"]["a"] for row in rows}
        if target not in axes or complete_box(axes[target]) is None:
            continue
        names={a for a in names if a in axes and complete_box(axes[a]) is not None}
        if not names:
            continue
        bounds={a:rounded_box_bounds(axes[a],resolutions[a]) for a in names|{target}}
        target_outer,target_inner=bounds[target]
        if target_outer is None:
            continue
        # Ignore disjoint measured occluders and resolutions of non-box axes.
        # Only rounding on an actual potential coverage witness is pertinent.
        names={a for a in names if bounds[a][0] is not None
               and min(overlap(target_outer,bounds[a][0]))>0}
        if not names or not any(any(resolutions[a].get(key,0.) for key in BOX_METRICS)
                                for a in names|{target}):
            continue
        if target_inner is None or union_covers_box(target_inner,
                [bounds[a][0] for a in sorted(names)]):
            for row in rows:
                if row["expected"]["a"] in names:
                    issues[row["id"]]="舍入区间不能排除整个必保锚点被遮挡；请复测，不按名义值判定可见。"
    return issues


def joint_correction_problem(results, geometry, corrected):
    """Never publish a per-axis repair that breaks another protected box."""
    if not corrected:
        return None
    # Unknown/rounded inputs cannot establish exact multi-box correction.
    rounded={r["expected"]["anchor"] for r in results if r["kind"]=="anchor_measurement" and
             r.get("measurement",{}).get("resolution")}
    if corrected & rounded:
        return {"measurement_review":{a:"已通过的尺度或位置含舍入区间；精确纠偏须复测，不用名义值保证边缘安全。"
                                      for a in sorted(corrected & rounded)}}
    boxes={a:box for a,values in geometry.items() if a not in rounded and (box:=complete_box(values)) is not None}
    # All relation endpoints, including failed qualitative checks, are
    # authored constraints. No permission to move a previously passed axis.
    issues=_joint_issues(results,boxes,corrected=corrected)
    if issues:
        return {"measurement_review":issues}
    from .held_geometry import correction_group_problem
    return correction_group_problem(results,geometry,corrected)


def joint_soft_replan(scene, results, joint_issues):
    """Proposal only: move one automatic figure within its predeclared bands.

    This bounded solver does not move architecture, resize a figure, alter
    the plan, or relax a lock. The caller must accept and remeasure.
    """
    from .visual_locks import field_lock_owner
    from .joint_geometry import disjoint_translations
    layout_row=scene.get("fields",{}).get("layout",{})
    composition=scene.get("fields",{}).get("composition",{})
    if (not str(layout_row.get("source","")).startswith("shot:") or
            not str(composition.get("source","")).startswith("shot:") or
            field_lock_owner(scene,"layout") or field_lock_owner(scene,"composition") or
            scene.get("refs") or scene.get("production",{}).get("blocking") or
            layout_row.get("value",{}).get("controls")):
        return None
    if len(joint_issues)!=1:
        return None
    relation=next((r for r in results if r["id"] in joint_issues and r["kind"]=="spatial_relation"
                   and r["expected"]["kind"]=="no_overlap"),None)
    if relation is None or any(r["state"]!="pass" and r["id"]!=relation["id"] for r in results if r["required"]):
        return None
    measured={}
    for row in results:
        if row["kind"]!="anchor_measurement" or row.get("state")!="pass":
            continue
        obs=row.get("measurement",{})
        if obs.get("resolution") or "measured" not in obs:
            continue
        expected=row["expected"]
        measured.setdefault(expected["anchor"],{})[expected["metric"]]=(obs["measured"],expected["target"],expected["tolerance"])
    boxes={k:b for k,metrics in measured.items() if
           (b:=complete_box({m:v[0] for m,v in metrics.items()})) is not None}
    actors={r["expected"]["anchor"] for r in results if r["kind"]=="anchor" and r["expected"].get("subject")}
    grouped={r["expected"]["anchor"] for r in results if r["kind"]=="held_group"}
    a,b=(relation["expected"][key] for key in ("a","b"))
    if not {a,b} <= boxes.keys():
        return None
    aspect=scene["fields"].get("aspect_ratio",{}).get("value","1:1")
    from .layout import _ratio
    try:
        ratio=float(_ratio(aspect,"aspect_ratio"))
    except ValueError:
        return None
    candidates=[]
    for actor,other in ((a,b),(b,a)):
        if actor not in actors or actor in grouped:
            continue
        for dx,dy in disjoint_translations(boxes[actor],boxes[other],relation["expected"].get("tolerance",0.)):
            if not all(abs(measured[actor][metric][0]+delta-measured[actor][metric][1]) <= measured[actor][metric][2]+_EPS
                       for metric,delta in (("center_x",dx),("center_y",dy))):
                continue
            x,y,bw,bh=boxes[actor]
            new=(x+dx,y+dy,bw,bh)
            if margins_problem(new,{}):
                continue
            candidate_boxes={**boxes,actor:new}
            if _joint_issues(results,candidate_boxes,corrected={actor}):
                continue
            candidates.append((abs(dx)*ratio+abs(dy),actor,dx,dy,new))
    if not candidates:
        return None
    _,identity,dx,dy,new=min(candidates)
    return {"status":"proposal_requires_acceptance_and_remeasurement","anchor":identity,
            "delta":[dx,dy],"observed_box":list(boxes[identity]),"candidate_box":list(new),
            "protected_anchors":sorted(set(boxes)-{identity}),
            "scope":"manual_exact_boxes_within_existing_tolerances_not_applied"}


def _correction_geometry(results):
    """Proposed exact correction, preserving passed values, without guessing missing metrics."""
    geometry, corrected = {}, set()
    for row in results:
        if row["kind"] != "anchor_measurement":
            continue
        expected, measured = row["expected"], row.get("measurement", {})
        anchor, metric = expected["anchor"], expected["metric"]
        if row.get("state") in ("pass","fail") and measured.get("within_tolerance"):
            # Manual failure within numerical tolerance still supplies a
            # measured geometric constraint; it is never promoted to pass.
            geometry.setdefault(anchor,{})[metric] = measured["measured"]
        elif "correction" in measured:
            geometry.setdefault(anchor,{})[metric] = expected["target"]
            corrected.add(anchor)
    return geometry, corrected


def _review_problem(anchor):
    return {"measurement_review": {anchor: "目标与须保持的实测外接框约束不能同时满足或完整入画；请复核尺寸、姿态和中心位置后再调整。"}}


def visible_full_figure_ids(scene):
    """Classify the same projected anchors used by the review plan, not IDs or labels alone."""
    from .frame_visibility import project_frame
    from .global_layout_controls import layout_for_global_prompt
    from .figure_scale import full_figure
    projected, _ = project_frame(scene)
    return {anchor["id"] for anchor in layout_for_global_prompt(projected).get("anchors", [])
            if full_figure(anchor)}


_SCALE_POWERS = {"height_fraction": 1, "width_fraction": 1, "area_fraction": 2}


def _figure_scale(results, geometry, corrected, figure_anchors=None):
    """Coordinate equal scale across the full-figure anchors' measured geometry.

    Passing dimensions/area require factor=1. Size is linear in the common
    scale; area is quadratic. Known bounds limit that scale, without adding
    an inferred measurement to the receipt. Generic boxes do not need equal
    width and height factors.
    """
    if any(row.get("measurement",{}).get("correction_unavailable") for row in results):
        anchor = next(row["expected"]["anchor"] for row in results if row.get("measurement",{}).get("correction_unavailable"))
        return _review_problem(anchor)
    by_anchor = {}
    for row in results:
        if row["kind"] != "anchor_measurement":
            continue
        expected, measurement = row["expected"], row.get("measurement", {})
        anchor = expected["anchor"]
        if figure_anchors is not None and anchor not in figure_anchors:
            continue
        if expected["metric"] in _SCALE_POWERS and (
                "correction" in measurement or row.get("state") in ("pass","fail") and measurement.get("within_tolerance")):
            by_anchor.setdefault(anchor,{})[expected["metric"]] = row
    changes = []
    for anchor in sorted(corrected):
        axes = by_anchor.get(anchor,{})
        if not axes or not any("correction" in row["measurement"] for row in axes.values()):
            continue
        # Preserve exact single-dimension and center-only correction behavior.
        # A single area measurement gives a scale factor but not a width/height.
        if len(axes)==1 and "area_fraction" not in axes:
            continue
        low, high = 0., float("inf")
        ideal = None
        maximums = {}
        for metric, center_key in (("height_fraction","center_y"),("width_fraction","center_x")):
            center = geometry[anchor].get(center_key)
            maximums[metric] = 1 if center is None else 2*min(center,1-center)
        maximums["area_fraction"] = maximums["height_fraction"]*maximums["width_fraction"]
        observed = {metric: row["measurement"]["measured"] for metric,row in axes.items()}
        for metric, row in axes.items():
            expected, measurement = row["expected"], row["measurement"]
            actual, power = observed[metric], _SCALE_POWERS[metric]
            if row.get("state")=="pass" and measurement.get("within_tolerance"):
                low, high = max(low,1.), min(high,1.)
            else:
                target = expected["target"]
                lower,upper=acceptance_bounds(expected)
                low = max(low, (lower/actual)**(1/power))
                high = min(high, (upper/actual)**(1/power))
                if "correction" in measurement and (ideal is None or metric=="height_fraction" or (
                        metric=="width_fraction" and "height_fraction" not in axes)):
                    ideal = (target/actual)**(1/power)
            high = min(high,(maximums[metric]/actual)**(1/power))
        # Area with one observed dimension proves an internal bound on the
        # other dimension. Do not publish it as a measured or target value.
        if "area_fraction" in observed:
            for known, other in (("height_fraction","width_fraction"),("width_fraction","height_fraction")):
                if known in observed and other not in observed:
                    high = min(high, maximums[other]/(observed["area_fraction"]/observed[known]))
        if high<=0 or low>high+_EPS:
            return _review_problem(anchor)
        scale = min(high,max(low,ideal))
        if not isfinite(scale*100):
            return _review_problem(anchor)
        for metric, row in axes.items():
            measurement = row["measurement"]
            # Multiply in stages so the representable final area need not
            # require a separately representable squared scale.
            size = measurement["measured"] * scale
            if _SCALE_POWERS[metric] == 2:
                size *= scale
            if not isfinite(size):
                return _review_problem(anchor)
            geometry[anchor][metric] = size
            if "correction" in measurement:
                changes.append((row, size, scale))
    # Reject before publishing any joint instruction if another constraint
    # cannot be satisfied. Preserve old individual target/error diagnostics.
    for anchor in sorted(corrected):
        if _physical_problem(geometry[anchor]):
            return _review_problem(anchor)
    for row, size, scale in changes:
        measurement = row["measurement"]
        verb = "缩小" if scale<1 else "增大"
        measurement["correction_scale"] = scale
        measurement["correction_target"] = size
        scale_text = (f"长宽按实测的{scale:.1%}等比调整" if row["expected"]["metric"]=="area_fraction"
                      else f"按实测的{scale:.1%}调整")
        measurement["correction"] = f"{row['label']}：{verb}至{size:.2%}（{scale_text}）。"
    return None


def figure_correction(results):
    """Targeted instructions for editing the observed frame, never a replacement spec."""
    from .portrait_motion import LABELS
    posed = {r["expected"]["anchor"] for r in results if r["kind"] == "anchor_measurement"
             and r["label"].split("·")[0] in LABELS.values()}
    groups = {}
    protected = {}
    geometry, corrected = _correction_geometry(results)
    if problem := _figure_scale(results, geometry, corrected):
        return problem
    if problem := joint_correction_problem(results, geometry, corrected):
        return problem
    for row in results:
        measurement = row.get("measurement", {})
        if row.get("state") == "pass" and measurement.get("within_tolerance"):
            expected = row["expected"]
            protected.setdefault(expected["anchor"], []).append(
                f"{METRICS[expected['metric']][0]}保持在{measurement['measured']:.2%}")
        if "correction" not in measurement:
            continue
        anchor = row["expected"]["anchor"]
        instructions = groups.setdefault(anchor, [])
        instructions.append(measurement["correction"])
        if row["expected"]["metric"] == "center_y" and "height_fraction" in geometry.get(anchor, {}):
            center, height = row["expected"]["target"], geometry[anchor]["height_fraction"]
            top, bottom = center-height/2, center+height/2
            if anchor in posed:
                instructions.append(f"调整后姿态框上下缘距画面上边缘{top:.2%}、{bottom:.2%}。")
                continue
            instructions.append(f"调整后头顶距画面上边缘{top:.2%}，脚底距上边缘{bottom:.2%}。")
    if not groups:
        return {}
    parts = ["以本次观测的原图为底稿，保持画幅、构图环境、画风、人物外貌和动作。"]
    for anchor, instructions in groups.items():
        contact = "保持原姿态与接触关系" if anchor in posed else "保持落脚接触"
        parts.append(f"只调整「{anchor}」对应人物及随身物件，等比调整，{contact}。")
        parts.extend(instructions)
        if anchor in protected:
            parts.append("已达标，请保持不变。" + "，".join(protected[anchor]) + "。")
    parts.append("按完整姿态外接框测量，不含道具。" if posed else "人物高度按头顶至脚底计算，不含道具。")
    parts.append("未测的尺度或中心位置须复测，确认人物完整入画后再执行调整。")
    parts.append("补齐移位后露出的背景，不增加人物。")
    return {"correction_prompt": "".join(parts)}


def custom_correction(results, *, figure_anchors=()):
    """Give scoped corrections; only proven full-figure anchors use equal scale."""
    geometry, corrected = _correction_geometry(results)
    if problem := _figure_scale(results, geometry, corrected, figure_anchors):
        return problem
    if problem := joint_correction_problem(results, geometry, corrected):
        return problem
    by_anchor, protected = {}, {}
    for row in results:
        if row["kind"] != "anchor_measurement":
            continue
        measurement = row.get("measurement", {})
        expected = row["expected"]
        anchor, metric = expected["anchor"], expected["metric"]
        if "correction" in measurement:
            by_anchor.setdefault(anchor, []).append(measurement["correction"])
        elif row.get("state") == "pass" and measurement.get("within_tolerance"):
            protected.setdefault(anchor, []).append(f"{METRICS[metric][0]}保持在{measurement['measured']:.2%}")
    if not by_anchor:
        return {}
    lines = ["以本次观测原图为底稿，保持画幅与其余内容。仅调整以下外接框。"]
    for anchor, corrections in by_anchor.items():
        if anchor in figure_anchors:
            lines.append(f"只调整「{anchor}」对应完整人物及随身物件，等比调整，保持原姿态。")
        lines.extend(corrections)
        if anchor in protected:
            lines.append("已达标，保持不变：" + "，".join(protected[anchor]) + "。")
        if anchor in figure_anchors:
            lines.append("未测的尺度或中心位置须复测，确认人物完整入画后再执行调整。")
    return {"correction_prompt": " ".join(lines)}


def compare_figures(previous, current):
    """Compare two validated reviews of the same plan. Never promote missing data."""
    def errors(review):
        return {row["id"]: row["measurement"] for row in review["results"]
                if row["state"] in ("pass", "fail") and "absolute_error" in row.get("measurement", {})
                and "invalid_observation" not in row["measurement"] and not row["measurement"].get("resolution")}

    before, after = errors(previous), errors(current)
    common = sorted(before.keys() & after.keys())
    change = {key: round(100 * (after[key]["absolute_error"] - before[key]["absolute_error"]), 6)
              for key in common}
    regressed = [key for key, delta in change.items() if delta > 0 and not after[key]["within_tolerance"]]
    expected = {row["id"] for row in current["results"] if row["kind"] == "anchor_measurement"}
    missing = sorted(expected - set(common))
    reviews = {name: review["measurement_review"] for name, review in (("previous",previous),("current",current))
               if review.get("measurement_review")}
    return {"change_in_error_percentage_points": change, "regressed": regressed,
            "missing": missing, "pause_correction": bool(regressed or missing or reviews),
            **({"measurement_review": reviews} if reviews else {})}
