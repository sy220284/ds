"""Same-frame manual portrait criteria derived from admitted shot evidence.

No image decoding, no inferred landmark coordinates, and no hidden-body
requirements. The caller owns the review fingerprint and observation state.
"""
from __future__ import annotations

from .composition_policy import classify_scene, SOURCE, owned_default_value
from .core.scene_contract import BODY_MOTION_AXES, FACE_MOTION_AXES
from .figure_scale import full_figure
from .portrait_motion import anatomy_plan, motion_witnesses
from .scene_context import nonphotographic_medium

_ACTIVE = {"specified", "inherited", "variable"}
_MOTION_LABELS = {
    "action": "动作", "pose":"姿态", "expression":"神情", "gaze":"视线",
    **BODY_MOTION_AXES, **FACE_MOTION_AXES,
}
_FACE_AXES = {"expression","gaze","head_pose",*FACE_MOTION_AXES}
_BODY_AXES = {"pose","body_balance","body_orientation"}
_KINDS = {"portrait_motion","portrait_anatomy","portrait_appearance",
          "portrait_lighting","portrait_composition","portrait_visual_fact", "shot_method_evidence", "shot_light_evidence", "shot_landmark_evidence",
          # Manually observed layout/crop failures also need actionable
          # qualitative repair, even when no numeric bounds were measured.
          "anchor", "visible", "excluded", "subject_visibility", "must_show",
          "reserved", "safe_margin", "spatial_relation", "outline_clearance",
          "accepted_goal_visual", "blocking_support", "blocking_contact", "blocking_action_stage",
          "blocking_phase", "blocking_shared_hold", "blocking_gaze", "contact", "reference_edit",
          "attention_order", "aesthetic_attainment", "event_coherence", "gaze",
          "wardrobe_color", "look_visual", "look_palette", "look_accessory"}


def add_portrait_checks(scene, anchors, add, identify, gaze_field_sources=(), covered_contact_sources=()):
    """Extend generated solo photo checklists with observable current facts."""
    fields = scene["fields"]
    if not str(fields.get("layout",{}).get("source","")).startswith("shot:") or nonphotographic_medium(fields):
        return
    visible = [a for a in anchors.values() if a.get("subject") and a.get("keep",True)]
    if len(visible) != 1:
        return
    anchor=visible[0]
    actor=anchor["subject"]
    prefix="character." if actor=="main" and any(p.startswith("character.") for p in fields) else "subjects."+actor+"."
    if not any(p.startswith(prefix) for p in fields):
        return
    policy=classify_scene(scene)
    if policy["prefix"] != prefix or policy["role"] in ("detail_insert","interaction","unresolved","nonphoto"):
        # Unsupported or indirect scopes retain the base review contract.
        return
    full=full_figure(anchor)
    face=anchor.get("role") == "面部"
    h=anchor["box"][3]
    far=full and h<.25 and anchor.get("label") not in ("卧姿全身",)
    face_hidden=policy["facts"]["back"] or policy["facts"]["mask"]
    def visible_axis(axis):
        if axis=="footwork":return full and not far
        if axis in _BODY_AXES or axis=="hand_gesture":return not face and not far
        if axis in _FACE_AXES:
            return not far and not face_hidden
        return not far or axis=="action"
    seen_sources=set()
    for witness in motion_witnesses(scene):
        if witness["actor"] != actor or "fields." + witness["source"] in covered_contact_sources:
            continue
        for axis, cue in witness["axes"].items():
            if not visible_axis(axis):
                continue
            expected={"actor":actor,"phase":witness["phase"],"axis":axis,"declared":cue}
            add(identify("portrait.motion",actor,witness["phase"],axis,witness["source"]),
                "portrait_motion",f"{_MOTION_LABELS.get(axis,axis)}在当前帧符合动作相位；指出可见依据",
                expected,"fields."+witness["source"],evidence_required=True)
            seen_sources.add(witness["source"])
    # Typed/explicit facts can exist even when their precedence prevents any
    # proposed cue. Never make their coverage depend on a generated witness.
    for axis,label in _MOTION_LABELS.items():
        path=prefix+axis
        row=fields.get(path,{})
        val=row.get("value")
        default = str(row.get("source","")).startswith("default:")
        visible_default = row.get("source")==SOURCE and axis in ("gaze","expression","pose") and owned_default_value(path,val)
        if (path in seen_sources or "fields." + path in covered_contact_sources
                or axis == "gaze" and "fields." + path in gaze_field_sources or row.get("status") not in _ACTIVE or
                default and not visible_default or not visible_axis(axis) or val in (None,"",{},[])):
            continue
        add(identify("portrait.motion",actor,"default" if default else "author",axis),"portrait_motion",
            f"可见{label}符合当前选定的默认设定；指出可见依据，不能辨别时填待确认" if default else f"可见{label}符合明确事实；不能辨别时填待确认",
            {"actor":actor,"axis":axis,"declared":val},"fields."+path,evidence_required=True)
    if full and (reference:=anatomy_plan(scene,h)):
        add(identify("portrait.anatomy",actor),"portrait_anatomy",
            "可见人体各段、关节及透视关系自然；不以姿态外接框高度推断实际身高",
            {"actor":actor,"reference":reference},"fields.layout.value.anchors",evidence_required=True)

    # Visible neutral skin/wardrobe details are assessed, not invisible pores.
    for axis,label in (("skin_finish","可辨皮肤的总体肤色和自然质感"),
                       ("ornament","可见配饰和随身物"),
                       ("hand_gesture","入画的手和所持物")):
        path=prefix+axis
        row=fields.get(path,{})
        if (row.get("status") not in _ACTIVE or not row.get("value") or far
                or axis=="skin_finish" and face_hidden or axis in ("ornament","hand_gesture") and face
                or axis=="hand_gesture" and not str(row.get("source","")).startswith("default:")):
            continue
        required=not(axis=="hand_gesture" and not full)
        add(identify("portrait.appearance",actor,axis),"portrait_appearance",
            f"{label}与声明一致；无清晰依据时填待确认",
            {"actor":actor,"axis":axis,"declared":row["value"]},"fields."+path,
            required=required,evidence_required=True)


    # A near portrait's applied hair movement is a visible delivery proposal,
    # not an inferred measurement. Do not demand unseen tips in a face crop.
    path=prefix+"hair_style"
    hairstyle=fields.get(path,{})
    if (not far and not face and not face_hidden and hairstyle.get("status") in _ACTIVE
            and hairstyle.get("value") and (not str(hairstyle.get("source", "")).startswith("default:")
                 or hairstyle.get("source")==SOURCE and owned_default_value(path,hairstyle["value"]))):
        add(identify("portrait.appearance",actor,"hair_style"),"portrait_appearance",
            "可见发丝及发型动态符合当前设定；指出实际可见依据，不清楚填待确认",
            {"actor":actor,"axis":"hair_style","declared":hairstyle["value"]},"fields."+path,evidence_required=True)


    # Plain, unlocked declarations also describe visible parts of the image.
    # Appearance is an observed resemblance to the requested look, never a
    # deduction of an exact person's age or a biometric identity check.
    for axis,label in (("appearance","人物可见外貌与声明相符（不从图像推断精确年龄或身高）"),
                       ("hair","发型与可见头发相符"),("clothing","入画服装与声明相符")):
        row=fields.get(prefix+axis,{})
        if row.get("status") not in _ACTIVE or not row.get("value") or far or (axis=="clothing" and face):
            continue
        if axis=="appearance" and face_hidden:
            continue
        add(identify("portrait.appearance",actor,axis),"portrait_appearance",
            label+"；指出实际可见依据，不清楚填待确认",
            {"actor":actor,"axis":axis,"declared":row["value"]}, "fields."+prefix+axis,
            evidence_required=True)

    landmarks = [a for a in anchors.values() if a.get("role")=="地标完整可辨"]
    for landmark in landmarks if full else ():
        from .atlas_scene_plan import visual_height_cue
        from .goal_claims import figure_height_claims
        figure_cue = (f"占画高{h*100:.4g}%" if any(c.height is not None for c in figure_height_claims(scene)) else visual_height_cue(h))
        landmark_cue=visual_height_cue(landmark["box"][3])
        from .planned_visual_geometry import is_auto_photo, anchor_metrics, numeric_height_band
        if is_auto_photo(scene):
            if not any(c.height is not None for c in figure_height_claims(scene)):
                if (metrics:=anchor_metrics(anchor,scene)) and (band:=numeric_height_band(anchor,metrics)):
                    figure_cue="占画高"+band
            if (metrics:=anchor_metrics(landmark,scene)) and (band:=numeric_height_band(landmark,metrics)):
                landmark_cue="占画高"+band
        declared = f"完整人物{figure_cue}；{landmark['label']}完整轮廓{landmark_cue}，地标不缩成远处小点。"
        add(identify("shot.landmark",landmark["id"]),"shot_landmark_evidence",
            "人物与地标的相对画面高度符合规划，各自可辨且完整；指出实测或可见尺度依据。",
            {"landmark":landmark["label"],"figure_box":anchor["box"],"landmark_box":landmark["box"],"declared":declared},
            "fields.layout.value.anchors",evidence_required=True)
    light=fields.get("light",{})
    value=light.get("value")
    if light.get("status") in _ACTIVE and value:
        from .scene_visual_effects import light_observations
        reviews = light_observations(scene)
        if reviews:
            for key,label,target in reviews:
                add(identify("shot.light",key), "shot_light_evidence",label,
                    {"declared":target}, "fields.light", evidence_required=True)
        else:
            add("portrait.lighting","portrait_lighting",
                "受光与阴影方向、主体轮廓和背景层次符合光线设计，指出实际亮暗区域",
                {"declared":value},"fields.light",evidence_required=True)
    comp=fields.get("composition",{})
    value=comp.get("value")
    if comp.get("status") in _ACTIVE and value:
        from .shot_language import method_for_frame
        method = method_for_frame(fields,goal=scene.get("goal"))
        if method:
            for index,check in enumerate(method["checks"]):
                add(identify("shot.method",method["id"],str(index)), "shot_method_evidence",check,
                    {"method":method["id"],"carrier":method["carrier"],"declared":method["targets"][index]},
                    "fields.composition", evidence_required=True)
        else:
            add("portrait.composition","portrait_composition",
                "指定构图手法可辨，主体位置、留白、轮廓与环境结构相互协调",
                {"declared":value},"fields.composition",evidence_required=True)


def add_shot_visual_facts(scene, add, identify, already_covered):
    """Observable global declarations for automatic/manual shot candidates."""
    fields=scene["fields"]
    if not str(fields.get("layout",{}).get("source","")).startswith("shot:"):
        return
    labels={
        "scene":"背景场所及明确环境元素与声明一致",
        "aspect_ratio":"根据实际文件宽高核对画幅比例",
        "framing":"景别及可见裁切范围与声明一致",
        "style":"媒介和可见风格表现与声明一致",
        "palette":"主色、辅色及冷暖关系相符",
        "depth":"前后景与空间遮挡关系相符",
        "camera.angle":"可观察视角与俯仰关系相符；不从图像认定精确机位参数",
        "aesthetics":"按实际画面证据评价指定审美读感，而非客观模型评分",
        "material":"入画材料可见表现相符",
        "texture":"可辨纹理表现相符",
        "light":"可见受光与明暗设计相符",
        "composition":"构图关系和阅读顺序相符",
        "negative":"逐项核查可观察的排除要求",
    }
    from .visual_locks import field_lock_owner
    from .shot_semantics import STAIR_PORTRAIT_PITCH, STAIR_PORTRAIT_LEGACY_PITCH
    orientation=fields.get("camera.orientation",{})
    if (orientation.get("source")=="shot:high-right:auto" and orientation.get("value") in ({"pitch_deg":STAIR_PORTRAIT_PITCH},{"pitch_deg":STAIR_PORTRAIT_LEGACY_PITCH})
            and not field_lock_owner(scene,"camera.orientation")):
        # This is a soft proposed viewpoint. A human can check whether the
        # downward view is evident, not recover exact pitch from a picture.
        labels["camera.orientation"]="明显斜俯方向及可见的头顶、肩部顶面、鞋面和踏面相符；只核对画面俯视效果，不验证精确角度"
    for path,label in labels.items():
        source="fields."+path
        row=fields.get(path,{})
        if row.get("status") not in _ACTIVE or not row.get("value"):
            continue
        if any(p==source or p.startswith(source+".") for p in already_covered):
            continue
        add(identify("portrait.visual",path),"portrait_visual_fact",
            label+"；无实际依据时填待确认",{"declared":row["value"]},source,evidence_required=True)


def geometry_duplicate_ids(results):
    """Anchor geometry duplicate only; semantic/visibility failures remain distinct."""
    correcting = {r["expected"]["anchor"] for r in results if r["kind"]=="anchor_measurement"
                  and "correction" in r.get("measurement",{})}
    return {r["id"] for r in results if r["kind"]=="anchor" and
            r.get("state")=="fail" and r.get("failure_scope")=="geometry" and r["expected"]["anchor"] in correcting}


def rounded_geometry_goals(scene, results):
    """Use disjoint rounded intervals as qualitative evidence, not a transform.

    A coupled scene may need joint recomposition rather than an independent
    resize or move. Never relax authored targets or claim pixel measurements.
    """
    from .frame_measurements import acceptance_bounds
    from .visual_locks import field_lock_owner
    if (any(field_lock_owner(scene, path) for path in ("layout", "composition", "framing", "camera.angle"))
            or scene.get("refs") or scene.get("production", {}).get("blocking", {}).get("actors")):
        return {}
    blocked = {r["expected"]["anchor"] for r in results if
               r["kind"] == "held_group" or
               r["kind"] == "anchor" and r["state"] == "fail" and
               r.get("failure_scope") in ("visibility", "unknown")}
    # Unresolved appearance/pose/contact failures may change silhouette
    # geometry. Handle those locally before issuing directional goals.
    if any(r["state"] == "fail" and r["kind"] not in ("anchor_measurement", "anchor")
           for r in results):
        return {}
    directions = {
        "height_fraction": ("增大画面相对占高", "缩小画面相对占高", "画高"),
        "width_fraction": ("增大画面相对占宽", "缩小画面相对占宽", "画宽"),
        "area_fraction": ("增大外接框相对占比", "缩小外接框相对占比", "画面"),
        "center_x": ("横向中心向右靠近目标", "横向中心向左靠近目标", "画宽"),
        "center_y": ("纵向中心向下靠近目标", "纵向中心向上靠近目标", "画高"),
    }
    controls = scene.get("fields", {}).get("layout", {}).get("value", {}).get("controls")
    goals = {}
    for row in results:
        m = row.get("measurement", {})
        e = row["expected"]
        if (row["kind"] != "anchor_measurement" or row["state"] != "fail"
                or not m.get("resolution") or m.get("invalid_observation")
                or e["anchor"] in blocked or "measurement_interval" not in m):
            continue
        lo, hi = m["measurement_interval"]
        lower, upper = acceptance_bounds(e)
        below, above = hi < lower - 1e-12, lo > upper + 1e-12
        if not (below or above):
            continue
        metric, anchor = e["metric"], e["anchor"]
        coupled = bool(controls) or any(r["kind"] in ("spatial_relation", "outline_clearance") and
                      anchor in (r["expected"].get("a"), r["expected"].get("b")) or
                      r["kind"] in ("safe_margin", "reserved") for r in results)
        # Any verified size/area on the same anchor prevents an independent
        # proportional scale suggestion when another dimension is wrong.
        if metric in ("height_fraction", "width_fraction", "area_fraction"):
            coupled |= any(r["kind"] == "anchor_measurement" and r["expected"]["anchor"] == anchor and
                           r["expected"]["metric"] in ("height_fraction", "width_fraction", "area_fraction") and
                           r["expected"]["metric"] != metric for r in results)
        unit = directions[metric][2]
        target = (f"作者约束区间{e['hard_bounds'][0]:.2%}–{e['hard_bounds'][1]:.2%}{unit}"
                  if "hard_bounds" in e else f"计划目标{e['target']*100:.12g}%{unit}")
        if coupled:
            deviation = "低于" if below else "高于"
            goal = (f"人工舍入区间整体{deviation}允许区间；{target}。"
                    "先复核联合框位、接触与留空约束，按原目标重建构图，不独立缩放或移动锚点")
        else:
            goal = f"人工舍入区间明确越界；{directions[metric][0 if below else 1]}，{target}"
        goals[row["id"]] = goal
    return goals


def correction_for(results, *, ignore_failures=(), defer_failures=(), rounded_goals=None):
    """Repair only observed portrait failures, with all verified passes protected."""
    rounded_goals = rounded_goals or {}
    relevant=[r for r in results if r["kind"] in _KINDS or r["id"] in rounded_goals]
    failed=[r for r in relevant if r["state"]=="fail" and (r.get("note") or r["id"] in rounded_goals) and r["id"] not in ignore_failures]
    reported = failed
    failed = [r for r in reported if r["id"] not in defer_failures]
    if not failed:
        return {}
    preserve=[r for r in results if r["state"]=="pass"]
    def brief(row):
        return {"id":row["id"],"label":row["label"],**({"note":row["note"]} if row.get("note") else {})}
    lines=["只修正以下已观察到的失败项，其他未检查的事实不推断为失败。保持原计划的作者约束和锁定事实；修正偏差不是放宽要求。"]
    from .render.scene_render import _format_visual_value
    def target(row):
        expected = row["expected"]
        value = expected.get("declared", expected.get("reference", {}).get("prose"))
        if rounded_goals and row["kind"] == "anchor_measurement" and row["state"] == "pass":
            from .frame_measurements import acceptance_bounds
            lo, hi = acceptance_bounds(expected)
            return f"{row['label']}已达标，继续保持在原允许区间{lo:.2%}–{hi:.2%}"
        if row["kind"] == "attention_order" and expected.get("labels"):
            value = "第一阅读点为" + expected["labels"][0]
            if len(expected["labels"]) > 1:
                value += "，其后依次为" + "、".join(expected["labels"][1:])
        elif row["kind"] == "aesthetic_attainment" and value is None:
            authored = expected.get("aesthetics")
            if isinstance(authored, str) and authored:
                value = authored + "；" + row["label"].split("；", 1)[0]
        if value is None:
            # Structured geometric or reference labels describe the visible
            # relation. Avoid injecting reviewer instructions or raw IDs.
            value = row["label"].split("；", 1)[0]
            if row["kind"] == "wardrobe_color" and expected.get("color"):
                value += "：" + expected["color"]
        return _format_visual_value(value, path=row["source"].removeprefix("fields.")).rstrip("；。 ，")
    lines.extend(f"实际偏差：{r['note'].rstrip('；。 ，')}；修正目标：{target(r)}。" for r in failed
                 if r["id"] not in rounded_goals)
    for r in failed:
        if r["id"] in rounded_goals:
            lines.append(f"{r['label']}：{rounded_goals[r['id']]}。")
    if rounded_goals:
        lines.append("以上仅为人工舍入观察支持的偏差与原计划目标，不是精确变换；复测完整外接框及相关关系后再执行调整，不改变原画幅或整体环境。")
    if preserve:
        lines.append("保持以下已经符合画面的设定，不为修正其他维度而改变：")
        lines.extend(dict.fromkeys(target(r) for r in preserve))
    return {"portrait_correction":{"failed":[{**brief(r), **({"deferred": True} if r["id"] in defer_failures else {})} for r in reported],
            "preserve":[brief(r) for r in preserve],
            "unknown":[brief(r) for r in relevant if r["state"]=="unknown" or r["state"]=="fail" and not r.get("note")],
            "prompt":"\n".join(lines),**({"geometry_recheck_required": True} if rounded_goals else {}),"scope":"manual_observed_failures_only","actual_image":"not_inspected"}}
