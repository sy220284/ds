"""Opt-in numerical checks of explicitly supplied human observations.

No media access and no inference from a qualitative pass checkbox.
"""
from math import isfinite
from urllib.parse import quote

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


def requirements(policy,anchors):
    if policy is None:return []
    if policy == "figures":
        from .figure_scale import full_figure
        targets = {key: {"height_fraction": min(.02, row["box"][3] * .15),
                         "center_x": .03, "center_y": .03}
                   for key, row in anchors.items() if full_figure(row)}
        from .portrait_motion import LABELS
        for key in targets:
            if anchors[key].get("label") in LABELS.values():
                targets[key]["width_fraction"] = min(.02, anchors[key]["box"][2] * .15)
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
        for metric,tolerance in sorted(metrics.items()):
            if not _number(tolerance):raise _error('容差须为0至1的有限数值，例如0.02表示2个百分点。',path+'.'+metric)
            label,calculate=METRICS[metric]
            rows.append({'id':f'layout.measure:{quote(anchor_id,safe="-_.")}:{metric}',
                         'kind':'anchor_measurement','label':f"{anchor['label']}·{label}",
                         'expected':{'anchor':anchor_id,'metric':metric,'target':calculate(box),'tolerance':tolerance,
                                     'unit':'fraction_of_frame','box':list(box)},
                         'source':'fields.layout.value.anchors','required':True})
    return rows


def validate_item(item,requirement,path):
    numerical=requirement['kind']=='anchor_measurement'
    if 'measured' in item:
        if not numerical:raise _error('measured 只适用于显式开启的量化检查项。',path+'.measured')
        if not _number(item['measured']):raise _error('实测比例须为0至1的有限数值；60%填写0.60，不读取图片。',path+'.measured')
    if numerical and item['state'] in ('pass','fail') and 'measured' not in item:
        raise _error('量化检查不能只勾选通过/失败；请填写 measured，未测量时填 state=unknown。',path+'.measured')


def evaluate(item,requirement):
    if not item or requirement['kind']!='anchor_measurement':return None
    state=item['state']
    result={'state':state,'evidence':'manual_numeric_observation','media_read':False}
    if 'measured' not in item:return result
    expected=requirement['expected'];value=item['measured'];error=abs(value-expected['target'])
    within=error<=expected['tolerance']+1e-12
    # Explicit fail is never promoted; unknown remains unknown even with a number.
    if state=='pass' and not within:state='fail'
    result.update({'state':state,'measured':value,'target':expected['target'],'tolerance':expected['tolerance'],
                   'absolute_error':error,'within_tolerance':within,'submitted_state':item['state']})
    if not within and state == "fail":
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
                result["target_to_observed_ratio"] = target/value
                action += f"（按实测的{target/value:.1%}调整）"
        result["correction"] = f"{requirement['label']}：{action}。"
    return result


def impossible_figures(requirements, records):
    """Find impossible supplied full-figure geometry, never infer from images."""
    anchors = {}
    for requirement in requirements:
        if requirement["kind"] != "anchor_measurement":
            continue
        item = records.get(requirement["id"], {})
        if item.get("state") == "unknown" or "measured" not in item:
            continue
        expected = requirement["expected"]
        anchors.setdefault(expected["anchor"], {})[expected["metric"]] = item["measured"]
    invalid = {}
    for anchor, metrics in anchors.items():
        for size_key, center_key in (("height_fraction", "center_y"), ("width_fraction", "center_x")):
            size, position = metrics.get(size_key), metrics.get(center_key)
            if size is not None and size == 0:
                invalid[anchor] = "可见外接框尺寸为零，无法确认完整锚点或计算比例修正。"
            elif size is not None and position is not None and (
                    position - size/2 < -1e-12 or position + size/2 > 1 + 1e-12):
                invalid[anchor] = "尺寸和中心位置不能同时成立于完整可见的画框内，请复核实测数值。"
        if metrics.get("area_fraction") == 0:
            invalid[anchor] = "可见外接框面积为零，请复核实测数值。"
        if {"height_fraction", "width_fraction", "area_fraction"} <= metrics.keys() and abs(
                metrics["height_fraction"] * metrics["width_fraction"] - metrics["area_fraction"]) > .01:
            invalid[anchor] = "外接框的宽、高与面积不一致，请复核实测数值。"
    return invalid


def figure_correction(results):
    """Targeted instructions for editing the observed frame, never a replacement spec."""
    from .portrait_motion import LABELS
    posed = {r["expected"]["anchor"] for r in results if r["kind"] == "anchor_measurement"
             and r["label"].split("·")[0] in LABELS.values()}
    groups = {}
    protected = {}
    geometry = {}
    corrected = set()
    for row in results:
        if row["kind"] != "anchor_measurement":
            continue
        expected = row["expected"]
        measurement = row.get("measurement", {})
        anchor, metric = expected["anchor"], expected["metric"]
        if metric not in ("height_fraction", "center_y"):
            continue
        # Passing measurements are protected at their observed value, not
        # forcibly snapped to the ideal target when correcting another axis.
        if row.get("state") == "pass" and measurement.get("within_tolerance"):
            geometry.setdefault(anchor,{})[metric] = measurement["measured"]
        elif "correction" in measurement:
            geometry.setdefault(anchor,{})[metric] = expected["target"]
            corrected.add(anchor)
    for anchor in sorted(corrected):
        height = geometry[anchor].get("height_fraction")
        center = geometry[anchor].get("center_y")
        # A legal target box can still be incompatible with one passing
        # measurement within tolerance. Do not generate a clipping correction
        # while also claiming the passing geometry will be preserved.
        if height is not None and center is not None and (
                center-height/2 < -1e-12 or center+height/2 > 1+1e-12):
            return {"measurement_review": {anchor: "目标与须保持的实测中心或高度不能同时完整入画，请复核中心和高度后再调整。"}}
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
    parts.append("补齐移位后露出的背景，不增加人物。")
    return {"correction_prompt": "".join(parts)}


def custom_correction(results):
    """Give scoped corrections without assuming every anchor is a standing person."""
    by_anchor, protected, geometry = {}, {}, {}
    for row in results:
        if row["kind"] != "anchor_measurement":
            continue
        measurement = row.get("measurement", {})
        expected = row["expected"]
        anchor, metric = expected["anchor"], expected["metric"]
        if "correction" in measurement:
            by_anchor.setdefault(anchor, []).append(measurement["correction"])
            geometry.setdefault(anchor, {})[metric] = expected["target"]
        elif row.get("state") == "pass" and measurement.get("within_tolerance"):
            protected.setdefault(anchor, []).append(f"{METRICS[metric][0]}保持在{measurement['measured']:.2%}")
            geometry.setdefault(anchor, {})[metric] = measurement["measured"]
    if not by_anchor:
        return {}
    for anchor in by_anchor:
        for size_key, center_key in (("height_fraction","center_y"),("width_fraction","center_x")):
            size, center = geometry[anchor].get(size_key), geometry[anchor].get(center_key)
            if size is not None and center is not None and (center-size/2 < -1e-12 or center+size/2 > 1+1e-12):
                return {"measurement_review":{anchor:"目标与已达标的中心或尺寸无法同时完整入画，请复核。"}}
    lines = ["以本次观测原图为底稿，保持画幅与其余内容。仅调整以下外接框。"]
    for anchor, corrections in by_anchor.items():
        lines.extend(corrections)
        if anchor in protected:
            lines.append("已达标，保持不变：" + "，".join(protected[anchor]) + "。")
    return {"correction_prompt": " ".join(lines)}


def compare_figures(previous, current):
    """Compare two validated reviews of the same plan. Never promote missing data."""
    def errors(review):
        return {row["id"]: row["measurement"] for row in review["results"]
                if row["state"] in ("pass", "fail") and "absolute_error" in row.get("measurement", {})
                and "invalid_observation" not in row["measurement"]}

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
