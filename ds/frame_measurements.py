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


def figure_correction(results):
    """Targeted instructions for editing the observed frame, never a replacement spec."""
    groups = {}
    protected = {}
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
        if row["expected"]["metric"] == "center_y":
            _, top, _, height = row["expected"]["box"]
            instructions.append(f"调整后头顶距画面上边缘{top:.2%}，脚底距上边缘{top+height:.2%}。")
    if not groups:
        return {}
    parts = ["以本次观测的原图为底稿，保持画幅、构图环境、画风、人物外貌和动作。"]
    for anchor, instructions in groups.items():
        parts.append(f"只调整「{anchor}」对应人物及随身物件，等比调整，保持落脚接触。")
        parts.extend(instructions)
        if anchor in protected:
            parts.append("已达标，请保持不变。" + "，".join(protected[anchor]) + "。")
    parts.append("人物高度按头顶至脚底计算，不含道具。补齐移位后露出的背景，不增加人物。")
    return {"correction_prompt": "".join(parts)}


def compare_figures(previous, current):
    """Compare two validated reviews of the same plan. Never promote missing data."""
    def errors(review):
        return {row["id"]: row["measurement"] for row in review["results"]
                if row["state"] in ("pass", "fail") and "absolute_error" in row.get("measurement", {})}

    before, after = errors(previous), errors(current)
    common = sorted(before.keys() & after.keys())
    change = {key: round(100 * (after[key]["absolute_error"] - before[key]["absolute_error"]), 6)
              for key in common}
    regressed = [key for key, delta in change.items() if delta > 0 and not after[key]["within_tolerance"]]
    expected = {row["id"] for row in current["results"] if row["kind"] == "anchor_measurement"}
    missing = sorted(expected - set(common))
    return {"change_in_error_percentage_points": change, "regressed": regressed,
            "missing": missing, "pause_correction": bool(regressed or missing)}
