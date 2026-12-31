"""Explicit exploration of alternative solo portrait shots from one open brief."""
from copy import deepcopy
import re

from .directions import apply_direction, list_directions
from .draft import _build_draft_scene
from .composition_policy import classify_scene, propose_defaults, implicit_direction_defaults, unresolved_author_text, face_read_intent, SOURCE
from .frame_coordination import require_coordination
from .figure_scale import full_figure
from .global_scene_controls import effective_projection_model
from .layout import _ratio
from .scene_context import nonphotographic_medium
from .validation.scene_validation import _assess
from .series import audit_series
from .workflow import WorkflowError
from . import portrait_motion as motion
from .shot_semantics import (candidate_frame, is_environment_full, STAIR_PORTRAIT_PITCH,
                             STAIR_PORTRAIT_ANGLE, STAIR_PORTRAIT_PAIR_ANGLE, READABLE_FULL_FIGURE_HEIGHT)
from .shot_language import CENTER, METHODS, authored_side, allows_position, lighting_evidence, method_for_frame, automatic_method, requires_carrier, structural_carrier, shot_position

# Relative figure center and height; angles describe view, not actor movement.
_SHOTS = {
    "wide-left": (1/3, 2/3, .12, "环境大远景", "从远处略高的位置俯看", 35),
    "center-low": (.5, .53, .55, "全景", "低机位略向上仰拍", 28),
    "high-right": (2/3, .4, .28, "远景", "高机位斜俯视，展开地面层次", 50),
}
_CLOSED = "只呈现已声明的人物、物件与环境，不额外添加交通工具、装饰性前景或边角遮挡物。"
_AUTO = ("eastern-ink-space", "graphic-high-chroma", "noir-neon")


def _entry(value, source):
    return {"value": value, "status": "specified", "source": source}


def _expanded_shots(policy=None, *, landmark=None, context=None):
    """Vary scale and breathing room independently, in normalized frame space."""
    shots = dict(_SHOTS)
    role=(policy or {}).get("role")
    env_height=.18 if role=="environment_establishing" and (policy or {}).get("facts",{}).get("environment_first") else .38
    env_top=.58 if env_height<.25 else .35
    for side, x in (("left", 1/3), ("center", .5), ("right", 2/3)):
        for key, height, top, framing, lens in (
            ("portrait", .84, .06, "全身", 50),
            ("environment", env_height, env_top, "远景", 35),
            ("waist", .80, .08, "半身", 70),
            ("threequarter", .84, .06, "七分身", 60),
            ("face", .62, .12, "面部特写", 85),
        ):
            shots[f"{key}-{side}"] = (x, top + height/2, height, framing, "平视", lens)
        if role in ("ordinary_portrait","environment_full_figure") or ((landmark or context) and role in ("full_figure", "action")):
            shots[f"envfull-{side}"]=(x,.49,.64,"全身","平视",35)
        if landmark and role in ("ordinary_portrait","full_figure","environment_full_figure"):
            shots[f"landmark-{side}"]=(x,.65,.36,"全身","平视",35)
    return shots


def _candidate(prepared, owner, shot, ratio, closed, params, *, expand=False, atlas_implicit_direction=False, defer_focal=False, atlas_unresolved_text=False, atlas_capture_blocked=False, _prepared_policy=None, _design=None, _draft_intent_preview=False):
    brief = deepcopy(prepared)
    fields = brief.setdefault("fields", {})
    fixed = brief.get("coherence", {}).get("fixed", {})
    source = "shot:" + shot
    from .atlas_scene_plan import eligible_landmarks, geometry_parameters, joint_landmark_layout, _ENVELOPES
    policy = (_prepared_policy if _prepared_policy is not None else classify_scene(brief)) if expand else None
    landmarks = eligible_landmarks(brief, policy) if expand and defer_focal else ()
    landmark = max(landmarks,key=_ENVELOPES.__getitem__) if landmarks else None
    family = shot.split("-")[0]
    range_domain = policy.get("height_domain") if expand and policy["exact_scale"] is None else None
    if landmark and not range_domain:
        params = geometry_parameters(params, family, ratio, landmark, policy["exact_scale"])
    x, y, h, scale, angle, lens = params
    body_axis = None
    if (expand and fields.get("composition", {}).get("value") == "对角线构图"
            and not structural_carrier(fields, "对角线构图", goal=brief.get("goal"))):
        from .visual_director import diagonal_body_plan, BODY_DIAGONAL_SOURCE
        body_axis = diagonal_body_plan(brief, propose=True) if not atlas_unresolved_text else None
        if body_axis and scale == "全身" and body_axis["path"] not in fields:
            fields[body_axis["path"]] = _entry(body_axis["action"], BODY_DIAGONAL_SOURCE)
    # A visible opened umbrella needs space above the body. This is a
    # framing prior for automatic near/full choices, not a guessed prop box.
    from .held_geometry import held_members, large_overhead
    held = held_members(brief, owner) if expand and defer_focal else []
    if large_overhead(held) and policy["exact_scale"] is None and scale == "全身" and h > .76:
        h, y = .76, .56
    optical={"status":"author_preserved","candidate_equivalent_focal_mm":None,"actual_exif":"not_inspected"}
    crop = scale in ("七分身", "半身", "面部特写", "头肩近景")
    role = {"七分身": "人物大腿以上", "半身": "人物上半身", "面部特写": "面部", "头肩近景": "人物头肩"}.get(scale, "人物全身")
    width = h * {"七分身": .52, "半身": .64, "面部特写": .72, "头肩近景": .95}.get(scale, .42) / ratio
    pose = motion.pose_kind(fields) if expand else None
    if range_domain:
        from .joint_geometry import fit_group_at_scale, choose_height
        from .shot_semantics import READABLE_FULL_FIGURE_HEIGHT
        from .atlas_scene_plan import landmark_figure_width_budget
        # The established pose envelope at unit body height determines
        # width per height; don't stretch the silhouette to fit a range.
        _,unit_width,_=motion.geometry(pose,shot,ratio,x,y,1.,scale,True)
        safe={"left":.06,"right":.06,"top":.01,"bottom":.01}
        space=fields.get("composition",{}).get("value")
        if space in ("左侧留白","右侧留白","左侧大面积留白","右侧大面积留白"):
            safe["left" if space.startswith("左") else "right"]=1/3 if "大面积" in space else .25
        base_box=(-unit_width/2,-.5,unit_width,1.)
        fit=fit_group_at_scale(base_box,(0.,0.),(x,y),((x,x),(.01,.99)),safe,1.,(.01,.98))
        if fit is None:
            raise WorkflowError("shot_width","当前机位与姿态没有完整人物可行画框。","layout")
        upper=fit["max_scale"]
        if landmark and not policy["facts"]["back"] and not fields.get("visual_priority"):
            upper=min(upper,landmark_figure_width_budget(x,landmarks,ratio)/unit_width)
        if is_environment_full(fields.get("framing",{}).get("value")):
            upper=min(upper,.5)
        if isinstance(space,str) and re.fullmatch(r"大面积(?:海天|天空|环境|背景)?留白",space):
            upper=min(upper,.25)
        # Only an explicit small upper bound, environmental framing or a
        # naturally compressed pose may supersede the portrait readability
        # floor. A low lower bound or forbidden point alone never makes a
        # tiny upright subject desirable.
        small_author=choose_height(range_domain,.84,1.,READABLE_FULL_FIGURE_HEIGHT) is None
        ordinary=policy["role"]!="environment_establishing" and not small_author and pose not in motion.LABELS
        minimum=READABLE_FULL_FIGURE_HEIGHT if ordinary else 0.
        chosen=choose_height(range_domain,h,upper,minimum)
        if chosen is None:
            # Preserve explicitly requested margins but relax suggestions to
            # real frame bounds if the author requires another feasible scale.
            safe={side:0. for side in safe}
            if space in ("左侧留白","右侧留白","左侧大面积留白","右侧大面积留白"):
                safe["left" if space.startswith("左") else "right"]=1/3 if "大面积" in space else .25
            fit=fit_group_at_scale(base_box,(0.,0.),(x,y),((x,x),(.0,1.)),safe,1.,(0.,1.))
            if fit is not None:
                upper=fit["max_scale"]
                if landmark and not policy["facts"]["back"] and not fields.get("visual_priority"):
                    upper=min(upper,landmark_figure_width_budget(x,landmarks,ratio)/unit_width)
                chosen=choose_height(range_domain,h,upper,0.)
        if chosen is None:
            raise WorkflowError("shot_height_domain",("近似人物画高的名义值与当前画幅、姿态或安全留边没有共同可行解；请调整目标，不自行假定容差。" if policy.get("nominal_height") is not None else "作者人物画高范围与当前画幅、位置、姿态或安全留边没有共同可行解。"),"layout",
                                details={"maximum_height":upper,"minimum_height":minimum,"height_domain":range_domain})
        placement=fit_group_at_scale(base_box,(0.,0.),(x,y),((x,x),(.01,.99)),safe,chosen,(chosen,chosen))
        if placement is None:
            raise WorkflowError("shot_height_domain","可行尺度缺少完整人物框位置见证。","layout")
        x,y=placement["center"]
        h=chosen
    if expand:
        faces = [item for item in motion.face_claims(brief) if not item[1].startswith("头部")]
        face_height = min(faces[0][3], max(h, faces[0][2])) if faces else None
        if scale == "面部特写" and face_height is not None and not 0 < face_height <= 1:
            raise WorkflowError("PORTRAIT_FACE_SIZE", "面部画高必须大于零且不超过画面。", "layout")
        if pose == "lying" and shot.startswith("scale-") and h * 2.4 > ratio:
            raise WorkflowError("PORTRAIT_POSE", "横卧姿态在此画幅放不下指定画高，请放宽占比或改用横幅。", "layout")
        y, width, h = motion.geometry(pose, shot, ratio, x, y, h, scale,
                                      shot.startswith("scale-"), face_height)
    # The nominal thirds centre must not put a large, complete silhouette
    # against the nearer frame edge. Move the centre inward first; preserve
    # the selected crop and height. Only a narrow centre candidate may need
    # a small aspect-ratio fit. Explicit geometry and deliberate wide/face
    # framings stay governed by their own contracts.
    author_composition = fields.get("composition", {}).get("value")
    stride_full = pose in ("stride", "backstep") and family in ("portrait", "envfull")
    real_partial = bool(expand and scale in ("半身","七分身") and not nonphotographic_medium(fields))
    # A single independent landmark shares the same silhouette clearance
    # budget when the photographer is free to place a person-led column.
    # Do not alter an authored column, far/environment-first view, or the
    # minimum readable region of the actual landmark.
    float_landmark = bool(landmark and len(landmarks)==1 and scale=="全身"
                          and family in ("portrait","envfull") and author_composition is None
                          and policy["role"]!="environment_establishing" and not policy["facts"]["back"]
                          and not fields.get("visual_priority"))
    if float_landmark:
        from .default_visual_vetoes import frame_clearance_vetoes
        float_landmark = not ({"frame_left_space","frame_right_space"} & frame_clearance_vetoes(prepared).keys())
    if (expand and defer_focal and not real_partial and (not landmark or float_landmark) and policy["exact_scale"] is None
            and not nonphotographic_medium(fields) and (pose not in motion.LABELS or stride_full)
            and family in ("portrait", "envfull", "waist", "threequarter", "headshoulders")
            and (body_axis or author_composition not in (*METHODS, "左侧留白", "右侧留白", "左侧大面积留白", "右侧大面积留白"))):
        side_min = .06
        authored = authored_side(author_composition)
        stride_side = stride_full and abs(x-.5) >= 1e-8
        if not landmark and (abs(x-.5) < 1e-8 or authored or stride_side):
            # A very narrow canvas can require a modestly more distant
            # viewpoint for a complete walking silhouette. Preserve the
            # pose and crop, not merely a nominal thirds centre.
            available = 1 - 2*side_min - (.10 if authored or stride_side else 0)
            if width > available and h*available/width >= .65:
                h, width = h*available/width, available
        if width <= 1-2*side_min+1e-8:
            low = side_min+width/2
            high = 1-low
            fitted = max(low, min(high, x))
            if x != .5 and abs(fitted-.5) < .045:
                raise WorkflowError("shot_width", "当前画幅的偏侧人物轮廓缺少有效留边，请选中轴或更宽画幅。", "aspect_ratio")
            x = fitted
        elif x != .5:
            raise WorkflowError("shot_width", "当前画幅的偏侧人物轮廓缺少有效留边，请选中轴或更宽画幅。", "aspect_ratio")
    partial_fit = None
    if real_partial:
        from .joint_geometry import fit_group_at_scale
        from .shot_semantics import READABLE_TORSO_CROP_HEIGHT
        # The visible torso/thigh region normally continues through the
        # lower image edge. A foreground gap cannot hide a real lower body;
        # this auto planner has no measured occluder or side-profile width.
        # Keep the selected visible size and body envelope; translating the
        # bottom to the frame edge must not enlarge the body. The old upper
        # clearance and lower clearance cannot both survive that translation.
        unit_width=width/h
        preferred=h
        clearance={"left":.06,"right":.06,"top":.01,"bottom":0.}
        if author_composition in ("左侧留白","右侧留白","左侧大面积留白","右侧大面积留白"):
            clearance["left" if author_composition.startswith("左") else "right"]=1/3 if "大面积" in author_composition else .25
        fixed_column = (x==.5 or author_composition in tuple(METHODS) or author_composition in CENTER
                        or bool(author_composition and not authored_side(author_composition)
                                and author_composition not in ("左侧留白","右侧留白","左侧大面积留白","右侧大面积留白")))
        # A loose/automatic side may move inward, but cannot quietly become
        # centered or cross the subject's gaze side. Exact thirds stays fixed.
        center_band=(x,x) if fixed_column else (x,.455) if x<.5 else (.545,x)
        center_bands=(center_band,(1.,1.))
        # Treat pivot as the bottom-middle of the visible crop; scaling it
        # moves the head edge, while the body continues beyond the frame.
        base_box=(-unit_width/2,-1.,unit_width,1.)
        fit=fit_group_at_scale(base_box,(0.,0.),(x,1.),center_bands,clearance,preferred,(.01,.98))
        face_floor=max((lo for _,_,lo,_ in motion.face_claims(brief)),default=0.)
        if face_floor>preferred+1e-9:
            raise WorkflowError("PORTRAIT_PROPORTION",
                "指定的脸或头部画高超出所选半身/七分身可见框；请调整比例或景别，不能靠自动放大人物框满足该值。",
                "layout",details={"parent_visible_height":preferred,"child_minimum_height":face_floor})
        minimum=face_floor
        if fit is None or fit["scale"] < minimum-1e-9:
            maximum=fit["max_scale"] if fit else 0.
            raise WorkflowError("shot_partial_boundary",
                "当前画幅与构图列无法容纳明确指定的人脸尺度及落底人物框；请调整画幅、构图或已指定比例。",
                "layout",details={"condition":"author_choice_required",
                                  "visible_crop":scale,"maximum_visible_height":maximum,
                                  "minimum_visible_height":minimum,
                                  "recommended_readable_visible_height":READABLE_TORSO_CROP_HEIGHT,
                                  "minimum_scope":"explicit_face_height_constraint",
                                  "required_lower_boundary":1.,
                                  "center_band":list(center_band),
                                  "alternatives":["保留三分构图，改用更宽画幅（例如4:5）",
                                                  "保留竖幅和景别，明确改为偏侧而不是固定三分线",
                                                  "若有实际遮挡或真实侧向外接框，提供对应画面几何，不猜测"]})
        x=fit["center"][0]
        h=fit["scale"]
        width=unit_width*h
        y=1-h/2
        partial_fit={"requested_framing":scale,"planned_center_x":x,
                     "preferred_visible_box":[unit_width*preferred,preferred],
                     "fitted_visible_box":[width,h],"fit_scale":h/preferred,
                     "lower_body_boundary":1.,
                     "maximum_visible_height":fit["max_scale"],
                     "minimum_visible_height":minimum,
                                  "recommended_readable_visible_height":READABLE_TORSO_CROP_HEIGHT,
                     "scope":"joint_visible_crop_not_full_body_height_or_measured_pixels"}
    elif (expand and scale=="头肩近景"
            and not nonphotographic_medium(fields)
            and author_composition in (*METHODS,"左侧留白","右侧留白","左侧大面积留白","右侧大面积留白")):
        # Head-and-shoulders is a separate tighter visibility class; retain
        # the existing side envelope fit without treating it as waist crop.
        from .joint_geometry import fit_group_at_scale
        from .shot_semantics import READABLE_PARTIAL_HEIGHT
        clearance={"left":.06,"right":.06,"top":.01,"bottom":.01}
        if author_composition in ("左侧留白","右侧留白","左侧大面积留白","右侧大面积留白"):
            clearance["left" if author_composition.startswith("左") else "right"]=1/3 if "大面积" in author_composition else .25
        face_floor=max((lo for _,_,lo,_ in motion.face_claims(brief)),default=0.)
        minimum=max(min(h,READABLE_PARTIAL_HEIGHT),face_floor)
        base_box=(-width/2,-h/2,width,h)
        fit=fit_group_at_scale(base_box,(0.,0.),(x,y),((x,x),(.01,.99)),clearance,1.,(minimum/h,1.))
        if fit is None:
            raise WorkflowError("shot_width","指定景别、构图位置和可见人物比例在当前画幅无法共同成立；请调整明确的限制。","layout",
                                details={"visible_crop":scale,"center_x":x,"minimum_visible_height":minimum})
        factor=fit["scale"]
        if factor < 1-1e-9:
            partial_fit={"requested_framing":scale,"planned_center_x":x,
                         "preferred_visible_box":[width,h],
                         "fitted_visible_box":[width*factor,h*factor],
                         "fit_scale":factor,"scope":"joint_visible_crop_not_full_body_height_or_measured_pixels"}
        x,y=fit["center"]
        width,h=width*factor,h*factor
    if width / 2 > min(x, 1-x) + 1e-9 or h / 2 > min(y, 1-y) + 1e-8:
        raise WorkflowError("shot_width", "当前画幅放不下该人物框。", "aspect_ratio")
    anchor = {"id": "figure", "subject": owner, "label": role if crop else motion.LABELS.get(pose, role), "role": role,
              "box": [x-width/2, y-h/2, width, h], "keep": True}
    layout = {"anchors": [anchor]}
    from .scene_visual_effects import paired_rail_evidence
    # A two-rail diagram is a soft composition target, never a claim that
    # the generated image or an actual staircase was surveyed. Admit only
    # when the author named both rails and the person fits between guides.
    paired_curve = bool(expand and defer_focal and shot=="high-right" and scale=="全身" and h>=.5
        and not landmark and paired_rail_evidence(prepared) and anchor["box"][0]>=.48 and anchor["box"][1]>.36)
    where = shot_position(shot, x, paired_curve=paired_curve)
    if paired_curve:
        layout["controls"]={"geometry":[{"id":"stair-rail-pair","kind":"open_curve_pair","box":[0,0,1,1],"subject_side":"right"}]}
    if landmark and not crop and not policy["facts"]["back"] and not fields.get("visual_priority"):
        layout = joint_landmark_layout(anchor, landmarks, ratio, family, environment_first=policy["role"]=="environment_establishing",
                                 open_space=bool(re.fullmatch(r"大面积(?:海天|天空|环境|背景)?留白", str(fields.get("composition",{}).get("value","")))))
    # A named empty side is a constraint on the final protected boxes,
    # including a background landmark, not just on the figure centre.
    space = fields.get("composition", {}).get("value")
    if expand and space in ("左侧留白", "右侧留白", "左侧大面积留白", "右侧大面积留白"):
        minimum = 1/3 if "大面积" in space else .25
        for item in layout["anchors"]:
            left, _, width, _ = item["box"]
            margin = left if space.startswith("左") else 1 - left - width
            if margin < minimum - 1e-8:
                raise WorkflowError("shot_space", "受保护的轮廓挤占指定留白，请调整画幅或景别。", "layout")
    unbound_primary = []
    if expand and defer_focal:
        from .frame_coordination import goal_primary_resolution
        claims,unbound_primary = goal_primary_resolution(brief.get("goal"),{a["id"]:a for a in layout["anchors"]})
        if unbound_primary and layout.get("attention"):
            # The author's primary is explicit but its geometry is unknown.
            # Preserve fit/keep/relative constraints; don't create a second
            # automatic first reader or a new object.
            layout["attention"] = []
        elif len(claims)==1 and not unbound_primary:
            primary = claims[0]
            layout["attention"] = [primary, *(k for k in layout.get("attention", []) if k != primary)]
        elif (not claims and not unbound_primary and not atlas_unresolved_text and len(layout["anchors"]) == 1
                and not layout.get("attention") and policy["role"] in ("ordinary_portrait","action","full_figure","environment_full_figure","back_view","emotion_close")
                and not any(fields.get(path) for path in ("visual_priority","focus")) and not brief.get("refs")
                and not any(brief.get("production",{}).get(key) for key in ("cast","blocking","reference_edits"))):
            layout["attention"]=[anchor["id"]]
    from .default_visual_vetoes import exact_default_vetoes, frame_clearance_vetoes
    vetoes = frame_clearance_vetoes(prepared)
    separate = "，轮廓与背景分离" if "frame_head_background" not in vetoes else ""
    writes = {"layout": layout, "composition": f"人物位于{where}"+separate,
              "framing": f"{scale}，从头到脚完整入画，为随身物件留足边距"}
    if pose is not None or not any(p.endswith((".hand_gesture", ".action", ".pose")) for p in fields):
        writes["framing"] = f"{scale}，从头到脚完整入画"
    if large_overhead(held) and not crop:
        writes["framing"] += "；伞面上方及两侧保留空间，人物和整把伞均完整入画"
    capture = None
    from .optics import is_overhead
    overhead = is_overhead(fields)
    if crop:
        prepared_policy=policy
        eye_hidden=prepared_policy and (prepared_policy["facts"]["eyes"] or prepared_policy["role"]=="back_view"
                                        or "剪影" in str(fields.get("light", {}).get("value", "")))
        capture=motion.local_object_capture(prepared,owner) if expand and not atlas_capture_blocked and scale in ("半身","七分身") else None
        if "frame_head_background" not in vetoes:
            writes["composition"] += "，人物附近保留干净空间" if eye_hidden or capture or overhead or (expand and not policy["facts"]["gaze"]) else "，视线附近保留干净空间"
        writes["framing"] = {"七分身":"七分身，从头顶取至大腿中下部，裁边避开膝关节",
                             "半身":"半身，腰部附近自然裁切，保留头顶",
                             "面部特写":"面部特写，完整保留发际与下颌",
                             "头肩近景":"头肩近景，完整保留头顶、双肩及上胸"}[scale]
        # A chin-rest is an explicitly local hand/face contact; preserve
        # both endpoints in a compatible half-body crop, not an invented
        # elbow prop, visible chair seat, or feet.
        if scale == "半身" and (gesture:=motion.chin_rest_gesture(prepared,owner)):
            if motion.chin_rest_crop_conflict(prepared,owner,gesture):
                raise WorkflowError("shot_action","明确托腮接触点与作者出画要求冲突，请先修订取景或手势。","framing")
            writes["composition"] += f"，保留{gesture}时手与面颊的接触处入画"
        # A visible crop must never be used as a full-body measurement.
        if protection := motion.local_capture_protections(capture):
            # Reading/use does not assert attachment to a hand. A separate
            # explicit hold may prove that additional visible requirement.
            writes["composition"] += "，"+"；".join(protection)+"，裁边留出余量"
        from .frame_visibility import explicit_partial_view
        if not explicit_partial_view(brief) and any(p.endswith((".hand_gesture", ".action", ".pose")) and r.get("value")
               and not (expand and motion.crop_compatible(r["value"], scale, local_object=bool(capture)))
               for p, r in fields.items()):
            raise WorkflowError("shot_action", "已写动作需要完整入画，暂不自动裁切。", "framing")
    if fields.get("style", {}).get("source") == "direction:natural-snapshot":
        if crop:
            if "frame_head_background" not in vetoes and "spots" not in exact_default_vetoes(prepared):
                writes["composition"] += "。背景亮斑避开人物轮廓" if overhead or (expand and prepared_policy["role"]=="back_view") else "。背景亮斑避开脸部边缘"
            if expand and not overhead and scale=="半身" and prepared_policy["role"]=="ordinary_portrait" and not prepared_policy["facts"]["mask"] and not ({"frame_head_background","frame_top_space"} & vetoes.keys()):
                writes["composition"] += ("；头顶留少量空间，面部大小随半身取景自然变化" if defer_focal else "；头顶留白目标约4–8%画高，面部大小随半身取景自然变化")
        elif pose in motion.LABELS:
            writes["composition"] += "。按姿态轮廓留边，避免切断关节"
        elif h <= .4:
            from .shot_language import environment_line_detail
            writes["composition"] += environment_line_detail(layout,unbound_primary=unbound_primary)
        else:
            writes["composition"] += "。画面边缘避开关节"
    if not crop and pose in motion.LABELS:
        writes["framing"] = f"{scale}，保留完整姿态及支撑关系" if pose != "jump" else f"{scale}，为起落方向保留空间"
    if (expand and defer_focal and not overhead and len(landmarks)<2 and not capture and not unbound_primary
            and "composition" not in fields and not nonphotographic_medium(fields)):
        # Grounded proposal only; unresolved author text still requires
        # admission. Keep multi-landmark layouts and safe local capture.
        if picked := automatic_method(fields, family, x,goal=brief.get("goal")):
            if "frame_head_background" not in vetoes or picked == "中心对称":
                writes["composition"] = picked
    for path in ("framing", "composition"):
        if path in fields:
            writes.pop(path)
    if "camera.angle" not in fields:
        from .optics import numeric_pitch, pitch_view_label
        authored_pitch = numeric_pitch(fields)
        # The rotation was supplied independently of camera height. Do not
        # fill a competing eye-level angle or a guessed elevated stair position.
        writes["camera.angle"] = (pitch_view_label(authored_pitch) if authored_pitch is not None
                                  else STAIR_PORTRAIT_PAIR_ANGLE if paired_curve and angle==STAIR_PORTRAIT_ANGLE else angle)
        if (shot=="high-right" and scale=="全身" and angle==STAIR_PORTRAIT_ANGLE and "camera.orientation" not in fields
                and "camera.orientation" not in fixed and "camera.orientation" not in brief.get("prepare",[])):
            writes["camera.orientation"]={"pitch_deg":STAIR_PORTRAIT_PITCH}
    equivalent = fields.get("camera.equivalent_focal_mm", {})
    if equivalent.get("status") in ("specified", "inherited", "variable"):
        optical.update(status="author_equivalent_view", equivalent_focal_mm=equivalent.get("value"),
                       reason="declared_equivalent_intent_does_not_authorize_actual_focal_length")
    elif "camera.equivalent_focal_mm" in fields or "camera.equivalent_focal_mm" in fixed or "camera.equivalent_focal_mm" in brief.get("prepare", []):
        optical["status"]="author_equivalent_prepared_or_not_applicable"
    elif "camera.lens_mm" not in fields:
        if "camera.lens_mm" in fixed or "camera.lens_mm" in brief.get("prepare", []):
            raise WorkflowError("shot_protected", "保留焦距待定或固定状态。", "camera.lens_mm")
        if nonphotographic_medium(fields) or effective_projection_model(fields) in ("orthographic", "oblique"):
            fields["camera.lens_mm"] = {"status": "not_applicable", "value": None, "source": source}
            optical["status"]="not_applicable"
        elif defer_focal:
            # Autonomous create has no evidence about equipment/focal length.
            # Keep the candidate's optical suggestion outside SceneSpec and
            # therefore outside prompts. Explicit shot-options selection can
            # commit an equivalent view intention, not an equipment fact.
            optical.update(status="suggested_not_applied",candidate_equivalent_focal_mm=lens,reason="author_focal_unspecified")
        else:
            writes["camera.equivalent_focal_mm"] = lens
            optical.update(status="explicit_shot_selection",candidate_equivalent_focal_mm=lens)
    else:
        row=fields["camera.lens_mm"]
        if row.get("status") in ("unknown","not_applicable"):
            optical["status"]="author_prepared_or_not_applicable"
    if closed:
        negative = fields.get("negative")
        if negative is not None and (negative.get("locked") or not isinstance(negative.get("value"), str)):
            raise WorkflowError("shot_protected", "现有排除项不可追加，请明确修订。", "negative")
        writes["negative"] = (negative["value"].rstrip("。") + "。" if negative else "") + _CLOSED
    for path, value in writes.items():
        if path in fixed or path in brief.get("prepare", []):
            raise WorkflowError("shot_protected", "不能替换已固定或待定的字段。", path)
        if path == "negative" and path in fields:
            fields[path] = {**fields[path], "value": value, "source": fields[path].get("source", "brief") + " + closed-set"}
        else:
            fields[path] = _entry(value, source + ":auto" if path in ("layout","camera.orientation") and defer_focal else source)
    scene = _build_draft_scene(brief).scene
    if expand and requires_carrier(fields.get("composition", {}).get("value")) and method_for_frame(scene["fields"],goal=scene.get("goal")) is None:
        raise WorkflowError("shot_structure_required", "当前候选的实际结构与构图位置不能共同成立。", "composition")
    checked = require_coordination(_assess(scene, True, True, _draft_intent_preview=_draft_intent_preview)[0])
    if not checked["ok"]:
        raise WorkflowError("shot_incomplete", "候选未通过交付检查。", "fields",
                            details={"issues": [i for i in checked["issues"] if i["severity"] == "error"][:6]})
    receipt=None
    if expand:
        # Only the implicit create route can reclassify the system's own
        # direction rows; explicit --direction still keeps its authored fixed
        # design. Check the candidate first so a quality suggestion cannot mask
        # invalid original geometry or author intent.
        scene_policy = classify_scene(scene) if atlas_implicit_direction else None
        if atlas_implicit_direction and scene_policy["role"] in ("ordinary_portrait", "action", "emotion_close", "full_figure", "environment_full_figure", "environment_establishing"):
            candidate=deepcopy(scene)
            updates=implicit_direction_defaults(candidate, candidate_family=shot.split("-")[0],
                                                candidate_side=shot.split("-")[-1], unresolved=atlas_unresolved_text, _policy=scene_policy)
            if updates:
                candidate["fields"].update(updates)
                fixed=candidate.get("coherence",{}).get("fixed",{})
                for path in updates:fixed.pop(path,None)
                if require_coordination(_assess(candidate, True, True, _draft_intent_preview=_draft_intent_preview)[0])["ok"]:
                    scene=candidate
                    scene_policy = None
        effect_receipt = None
        if atlas_implicit_direction or (defer_focal and not nonphotographic_medium(scene["fields"])):
            from .scene_visual_effects import propose_scene_effects
            if scene_policy is None:
                scene_policy = classify_scene(scene)
            effects, effect_receipt = propose_scene_effects(scene, shot.split("-")[0], scene_policy, _prepared_context=_design["physical"] if _design else None)
            # The effect proposer itself checks exact baseline ownership and
            # locks. In particular the generic natural-snapshot light is
            # replaceable whether this direction was implicit or selected.
            if effects:
                candidate = deepcopy(scene)
                candidate["fields"].update(effects)
                if require_coordination(_assess(candidate, True, True, _draft_intent_preview=_draft_intent_preview)[0])["ok"]:
                    scene = candidate
                    scene_policy = None
                else:
                    effect_receipt["skipped"].extend(effect_receipt["applied"])
                    effect_receipt["applied"] = []
        additions,delivery,receipt=propose_defaults(scene,candidate_family=shot.split("-")[0],candidate_shot=shot,unresolved_text=atlas_unresolved_text, _policy=scene_policy)
        if effect_receipt is not None:
            receipt["scene_effects"] = effect_receipt
        candidate=deepcopy(scene)
        candidate["fields"].update(additions)
        if delivery:candidate.setdefault("production",{})["delivery"]=delivery
        if require_coordination(_assess(candidate, True, True, _draft_intent_preview=_draft_intent_preview)[0])["ok"]:
            scene=candidate
        else:
            # Only discard our fresh soft proposals; keep the admitted base.
            receipt["applied"]=[]
            for path,row in additions.items():
                candidate=deepcopy(scene);candidate["fields"][path]=row
                report=require_coordination(_assess(candidate, True, True, _draft_intent_preview=_draft_intent_preview)[0])
                if report["ok"]:
                    scene=candidate;receipt["applied"].append(path)
                else:
                    receipt["skipped"].append({"path":path,"reason":"proposal_failed_joint_admission","issues":[i["code"] for i in report["issues"] if i["severity"]=="error"]})
            if delivery:
                candidate=deepcopy(scene);candidate.setdefault("production",{})["delivery"]=delivery
                report=require_coordination(_assess(candidate, True, True, _draft_intent_preview=_draft_intent_preview)[0])
                if report["ok"]:
                    scene=candidate;receipt["applied"].append("production.delivery")
                else:receipt["skipped"].append({"path":"production.delivery","reason":"proposal_failed_joint_admission"})
            receipt["status"]="applied" if receipt["applied"] else "skipped"
        receipt["owned"]=[path for path,row in scene["fields"].items() if row.get("source")==SOURCE]
        receipt["defaults"]={path:deepcopy(scene["fields"][path]) for path in receipt["owned"]}
        if scene.get("production",{}).get("delivery",{}).get("source")==SOURCE:
            receipt["owned"].append("production.delivery")
            receipt["defaults"]["production.delivery"]=deepcopy(scene["production"]["delivery"])
        receipt["optical_choice"]=optical
        receipt["portrait_warnings"] = motion.review_notes(scene, h, crop)
        if not crop and (anatomy := motion.anatomy_plan(scene, h)):
            receipt["anatomy_plan"] = anatomy
        if witnesses := motion.motion_witnesses(scene):
            receipt["motion_plan"] = witnesses
        receipt["lighting_plan"] = lighting_evidence(scene["fields"], SOURCE)
        if receipt.get("scene_effects") and "light" in receipt["scene_effects"]["applied"]:
            context = receipt["scene_effects"]["context"]["kind"]
            crop = "near" if shot.split("-")[0] in ("face", "waist", "threequarter") else "wide"
            receipt["lighting_plan"] = f"scene:{context}:" + receipt["scene_effects"]["context"].get("lighting_variant", crop)
        receipt["composition_method"] = method_for_frame(scene["fields"],goal=scene.get("goal"))
        # Resolve the authored first-read on the *actual* admitted candidate,
        # not a direction name or planned box size. This witness is useful
        # even for ordinary single-anchor portraits (no landmark_plan).
        if defer_focal:
            from .frame_coordination import goal_primary_resolution, priority_claims
            actual_anchors = {a["id"]: a for a in scene["fields"]["layout"]["value"]["anchors"]}
            claims, unbound = goal_primary_resolution(scene.get("goal"), actual_anchors)
            source_path = "goal"
            unresolved = bool(unbound) or len(claims) > 1
            if not claims and not unbound:
                value = scene["fields"].get("visual_priority", {})
                if value.get("status") in ("specified", "inherited", "variable"):
                    claims, unresolved = priority_claims(value.get("value"), actual_anchors)
                    source_path = "visual_priority"
            if claims or unbound or unresolved:
                primary = actual_anchors.get(claims[0]) if claims and not unresolved else None
                receipt["author_primary"] = {
                    "source_path": source_path,
                    "status": "resolved" if primary else "conditional_unbound_author_target",
                    "unbound": unbound,
                }
                if primary:
                    receipt["author_primary"].update(anchor=primary["id"],
                        kind=("face" if primary.get("role") == "面部" else
                              "subject" if primary.get("subject") else "environment"))
        anchor = scene["fields"]["layout"]["value"]["anchors"][0]
        receipt["planned_geometry"]={"candidate":shot,"box":deepcopy(anchor["box"]),"scope":"normalized_visible_box_not_measured_pixels"}
        if partial_fit:
            receipt["partial_frame_fit"]=partial_fit

        if policy.get("height_domain") is not None:
            from .goal_claims import figure_height_claims
            from .joint_geometry import height_in_domain
            receipt["height_constraint_solution"]={
                "source":("shot:nominal_approximation_design" if policy.get("nominal_height") is not None
                          else "shot:joint_height_constraint_design" if policy["exact_scale"] is None else "author:exact_scale_and_range"),
                "planned_height":anchor["box"][3],
                **({"nominal_target":policy["nominal_height"],"design_domain":deepcopy(policy["height_domain"]),
                    **({"author_domain":deepcopy(policy["actual_author_domain"])} if policy.get("actual_author_domain") is not None else {})}
                    if policy.get("nominal_height") is not None else {"author_domain":deepcopy(policy["height_domain"])}),
                "author_text":[c.text for c in figure_height_claims(scene)],
                "satisfied":height_in_domain(anchor["box"][3],policy["height_domain"]),
                "scope":"full_figure_normalized_planned_box_not_image_measurement",
            }

        actual_layout=scene["fields"]["layout"]["value"]
        primary=next((a for a in actual_layout["anchors"] if actual_layout.get("attention",[])[:1]==[a["id"]]),None)
        if primary:
            receipt["planned_geometry"]["primary_read"]="face" if primary.get("role")=="面部" else "subject" if primary.get("subject") else "environment"
            if (expand and defer_focal and primary.get("subject") and primary.get("role") != "面部"
                    and "author_primary" not in receipt and not fields.get("focus") and not fields.get("visual_priority")
                    and face_read_intent(brief, policy)):
                from .frame_visibility import subject_part_visible
                if subject_part_visible(scene, owner, "face"):
                    receipt["planned_geometry"]["primary_read"]="face"
                    receipt["planned_geometry"]["primary_read_scope"]="visible_face_within_subject_anchor"
        from .held_geometry import planning_group
        if group := planning_group(scene, anchor):
            receipt["joint_geometry"] = group
        if any(a.get("role") == "地标完整可辨" for a in scene["fields"]["layout"]["value"]["anchors"]):
            current_layout = scene["fields"]["layout"]["value"]
            receipt["landmark_plan"] = {"primary":next(iter(current_layout.get("attention",[])),None),
                **({"primary_status":"conditional_unbound_author_target","unbound":unbound_primary} if unbound_primary else {}),
                "anchors":deepcopy(current_layout["anchors"]), "relations":deepcopy(current_layout["relations"]),
                "scope":"planned_regions_not_measured_pixels"}
        # The existing frame-review --measure contract can consume this
        # configuration. Never infer or fill measured image values.
        from .planned_visual_geometry import is_auto_photo, photo_measurements
        if is_auto_photo(scene):
            measurement_policy=photo_measurements(scene,scene["fields"]["layout"]["value"]["anchors"])
            if measurement_policy["anchors"]:
                receipt["review_measurements"] = measurement_policy
        elif full_figure(anchor) or (anchor["role"] == "面部" and anchor.get("keep", True)
                                  and shot.startswith("face-")):
            tolerance = min(.02, anchor["box"][3] * .15) if full_figure(anchor) else .05
            receipt["review_measurements"] = {"anchors": {anchor["id"]: {
                "height_fraction": tolerance, "center_x": .03, "center_y": .03}}}
            if pose == "lying" and full_figure(anchor):
                receipt["review_measurements"]["anchors"][anchor["id"]]["width_fraction"] = .03
            if "landmark_plan" in receipt:
                for item in receipt["landmark_plan"]["anchors"]:
                    if item.get("role")=="地标完整可辨":
                        receipt["review_measurements"]["anchors"][item["id"]] = {
                            "height_fraction":.04,"center_x":.04,"center_y":.04}
    return scene,receipt


def _same_shot(prior, scene):
    # A missing pose prevents a series-level identity judgment. The shot
    # itself can still repeat exactly, even in a minimal core portrait.
    axes = ("aspect_ratio", "layout", "framing", "composition", "camera.angle")
    # Missing optics are not evidence of a different shot. Explicit distinct
    # focal values can still distinguish historical shot-options scenes.
    focal_paths=("camera.lens_mm","camera.equivalent_focal_mm")
    optics_changed=any(
        a is not None and b is not None and a!=b
        for path in focal_paths
        for a,b in [(prior["fields"].get(path,{}).get("value"),scene["fields"].get(path,{}).get("value"))])
    if all(prior["fields"].get(k, {}).get("value") == scene["fields"].get(k,{}).get("value") for k in axes) and not optics_changed:
        return True
    return audit_series([prior, scene])["pairs"][0]["kind"] in ("near", "exact")


def shot_options(brief, *, avoid=(), select=None, closed=False, explore=(), expand=False, atlas_implicit_direction=False, defer_focal=False, atlas_unresolved_text=None, atlas_capture_blocked=None, _retain_scenes=False, _design=None, _draft_intent_preview=False):
    """Offer alternatives only on explicit request, never replace authored framing."""
    if select is not None and (not isinstance(select, str) or not select.strip()):
        raise WorkflowError("shot_id", "候选 ID 不能为空。", "select")
    if not isinstance(brief, dict):
        raise WorkflowError("shot_brief", "使用 JSON 简报对象。", "brief")
    if not isinstance(brief.get("fields", {}), dict):
        raise WorkflowError("shot_fields", "fields 必须为路径到记录的对象。", "fields")
    # Explicit unknowns remain reserved. Only planner-scaffolded slots are open.
    from .flow_contract import intent_review, preview_scene, valid_intent_review
    from .scene_context import provenance_issues
    if issues := provenance_issues(brief):
        raise WorkflowError("shot_intent_review", "场景来源回执无效或目标尚待修订。", "provenance",
                            details={"issues":issues})
    source_provenance = deepcopy(brief.get("provenance"))
    review = intent_review(brief)
    if review is not None and not valid_intent_review(review):
        raise WorkflowError("shot_intent_review", "意图确认回执格式无效；请修订场景。", "provenance")
    pending_intent = bool(review and (review["state"] != "accepted" or review["goal"] != brief["goal"]))
    brief, _review = preview_scene(brief)
    if pending_intent and atlas_unresolved_text is None:
        atlas_unresolved_text = True
    for path in ("composition", "framing", "style"):
        if brief.get("fields", {}).get(path) == {"status": "unknown", "value": None, "source": "plan:open"}:
            del brief["fields"][path]
    original = apply_direction(brief)
    base = _build_draft_scene(original).scene
    fields = original.get("fields", {})
    owners = {p.split(".")[1] for p in base["fields"] if p.startswith("subjects.")}
    if any(p.startswith("character.") for p in base["fields"]):
        owners.add("main")
    if base["profile"] != "portrait" or len(owners) != 1:
        raise WorkflowError("shot_subject", "需要单人肖像简报。", "subjects")
    pinned = {}
    for path in ("layout", "framing", "composition"):
        if path in fields:
            value = fields[path].get("value")
            if expand and isinstance(value, str) and (
                    (path == "framing" and candidate_frame(value) is not None)
                    or (path == "composition" and (value in CENTER or value in METHODS or authored_side(value) or value in ("左侧留白", "右侧留白", "左侧大面积留白", "右侧大面积留白")))):
                pinned[path] = candidate_frame(value) if path == "framing" else value
                continue
            if expand and path == "composition" and value in ("环境人像", "广角环境人像"):
                pinned["environment_portrait"] = value
                continue
            # A finite, non-positional background-space request does not
            # claim a particular subject position or anchor. Keep the exact
            # author prose; admit only small full-figure geometry below.
            if (expand and path == "composition" and isinstance(value, str)
                    and re.fullmatch(r"大面积(?:海天|天空|环境|背景)?留白", value)):
                pinned["open_space"] = value
                continue
            raise WorkflowError("shot_protected", "当前自动候选无法验证这一作者字段；请保留原值，并补足可核对的布局或范围。", path)
    if expand and authored_side(pinned.get("composition")) and atlas_unresolved_text:
        raise WorkflowError("shot_protected", "人物偏左/右已明确，但原文仍有待核实的条件；先明确取景和布局，再自动规划。", "composition")
    if expand and requires_carrier(pinned.get("composition")) and not structural_carrier(fields, pinned["composition"],goal=base.get("goal")):
        from .visual_director import diagonal_body_plan
        if not diagonal_body_plan(base, propose=True) or atlas_unresolved_text:
            raise WorkflowError("shot_structure_required", "该构图需要明确可见的实际结构（如拱门、窗框、楼梯或连续边线）或相容的全身对角线动作，请补充载体或改选手法。", "composition",
                                details={"status":"conditional", "method":pinned["composition"]})
    if not fields.get("aspect_ratio", {}).get("value"):
        raise WorkflowError("shot_ratio", "明确画幅后再计算人物框。", "fields.aspect_ratio")
    ratio = float(_ratio(fields.get("aspect_ratio", {}).get("value"), "fields.aspect_ratio"))
    for index, prior in enumerate(avoid):
        if not _assess(prior, True)[0]["ok"]:
            raise WorkflowError("shot_history", "历史场景需要通过严格检查。", f"avoid.{index}")
    options, excluded = [], []
    retained_scenes = {} if _retain_scenes else None
    styled = "direction" in brief or "style" in fields
    if explore and (styled or len(explore) > 8 or len(set(explore)) != len(explore)
                    or set(explore) - {row["id"] for row in list_directions()}):
        raise WorkflowError("shot_directions", "在未指定风格的简报上选择一至八个不重复的内置方向。", "explore")
    directions = (brief.get("direction"),) if styled else (explore or _AUTO)
    policy=classify_scene(base) if expand else None
    if expand and atlas_unresolved_text is None:
        atlas_unresolved_text=unresolved_author_text(base)
    if atlas_capture_blocked is None:
        # An explicit unreviewed SceneSpec remains conservative. For a saved
        # literal plan, independently regenerate its questions and require
        # exact receipt parity before granting the same disjoint-axis preview
        # as create. The original pending review is restored on selection.
        atlas_capture_blocked=bool(atlas_unresolved_text)
        if expand and atlas_capture_blocked and review and review["goal"] == base["goal"]:
            from .intent_planner import plan_intent
            from .author_facts import residual_blocks_local_capture
            try:
                fresh=plan_intent({"text":base["goal"],"subjects":list(owners)},_include_choices=False)
            except ValueError:
                pass
            else:
                questions=fresh["questions"]
                if (not fresh["conflicts"] and fresh["candidates"] and questions
                        and review["questions"] == list(dict.fromkeys(q["message"] for q in questions))):
                    atlas_capture_blocked=residual_blocks_local_capture(questions)
    from .atlas_scene_plan import eligible_landmarks
    landmark = eligible_landmarks(base, policy) if expand and defer_focal else ()
    from .visual_director import prepare_visual_design
    from .scene_visual_effects import scene_context_for
    if expand and defer_focal and _design is None:
        _design = prepare_visual_design(base, policy=policy, unresolved=bool(atlas_unresolved_text))
    context = scene_context_for(base, _design["physical"] if _design else None)[0] if expand and defer_focal and not nonphotographic_medium(base["fields"]) else None
    shots = _expanded_shots(policy, landmark=landmark, context=context) if expand else _SHOTS
    # A missing shot-size declaration is not permission to crop a person.
    # A partial view must be an explicitly chosen framing or shot; interest
    # in a face, gaze, or particular direction alone remains a full figure.
    if expand:
        partial_frames = ("半身", "七分身", "面部特写", "头肩近景")
        explicit_partial = (pinned.get("framing") in partial_frames
                            or policy["facts"]["face_crop"]
                            or (select is not None and select.rsplit("/", 1)[-1].split("-", 1)[0]
                                in ("waist", "threequarter", "face", "headshoulders")))
        if not explicit_partial:
            shots = {name: params for name, params in shots.items() if params[3] not in partial_frames}
    if expand and pinned.get("framing") == "头肩近景":
        from .shot_semantics import READABLE_PARTIAL_HEIGHT
        # Keep both shoulders and the upper chest in a real partial
        # silhouette. A narrow aspect needs less image height to fit the
        # wider shoulder span; never substitute a face-only region.
        for side, x in (("left",1/3),("center",.5),("right",2/3)):
            h = min(.78, (2*min(x,1-x)-.08)*ratio/.95)
            if h >= min(.52, .8 * ratio/.95) or (pinned.get("composition") and h >= READABLE_PARTIAL_HEIGHT):
                shots["headshoulders-"+side] = (x,.5,h,"头肩近景","平视",85)
    height_constrained = bool(expand and (policy["exact_scale"] is not None or policy.get("height_domain")))
    if expand and height_constrained and pinned.get("framing") in ("半身", "七分身", "面部特写", "头肩近景"):
        raise WorkflowError("shot_crop_scale", "指定完整人物画高需要从头到脚完整入画，当前人物裁切与该尺度冲突；请改选全身景别或明确局部尺寸。", "layout")
    if expand and is_environment_full(fields.get("framing",{}).get("value")):
        if policy["exact_scale"] is not None and policy["exact_scale"] > .5:
            raise WorkflowError("shot_environment_scale", "环境全景与人物占据画面大部分高度的指定尺度冲突；请明确保留环境全景还是人物主导的画面。", "layout")
        for shot, params in list(shots.items()):
            if shot.startswith("environment-"):
                shots[shot] = (*params[:3], "全景", *params[4:])
    # Environmental portrait and establishing shot are different intents.
    # Diversity must never quietly turn a person into a scale marker. Keep
    # explicit wide shots, exact author heights, non-photographic views and
    # only known eligible first-read targets outside this automatic prior.
    # Unresolved first-read requests do not automatically justify a tiny figure.
    from .author_facts import goal_primary_targets
    primary_targets = list(_design["primary_targets"]) if _design and _design["physical"]["key"][0] == base.get("goal") else goal_primary_targets(base.get("goal"))
    named_environment_primary = bool(len(primary_targets)==1 and primary_targets[0] in landmark)
    portrait_context = bool(expand and defer_focal and not nonphotographic_medium(base["fields"]) and
        policy["role"] in ("ordinary_portrait", "action", "full_figure", "environment_full_figure", "back_view")
        and not height_constrained and "open_space" not in pinned
        and pinned.get("composition") not in ("左侧大面积留白", "右侧大面积留白")
        and pinned.get("framing") not in ("远景", "全景")
        and not named_environment_primary)
    from .stair_carrier import STAIR_SUPPORT_PATTERN, affirmative_stair
    stair_near = portrait_context and context and not policy["facts"]["back"] and motion.pose_kind(fields) not in motion.LABELS and any(
        part.get("kind") == "stairs" for part in context.get("components", [context])) and bool(
        affirmative_stair(fields.get("scene", {}).get("value", ""), STAIR_SUPPORT_PATTERN))
    # A neighbouring higher stair tread provides a feasible oblique high
    # viewpoint without needing an architecture-scale distance. The authored
    # camera remains authoritative. The fit and actual crop still get checked.
    from .stair_carrier import near_stair_camera_compatible
    distant_directions = ("epic-widescreen", "eastern-ink-space", "isometric-diorama",
                          "pixel-narrative", "low-poly-cinematic", "vaporwave-dream", "dream-mist-layers")
    if (stair_near and not landmark and not any(d in distant_directions for d in directions)
            and near_stair_camera_compatible(fields, allow_automatic=True)):
        from .scene_visual_effects import paired_rail_evidence
        x=2/3
        if paired_rail_evidence(base) and pinned.get("composition") not in ("三分构图","三分法",*CENTER,"中心对称","对称构图"):
            x=max(2/3,min(.72,.96-.55*.42/(2*ratio)))
        shots["high-right"] = (x, .65, .55, "全身", STAIR_PORTRAIT_ANGLE, 35)
    facts = motion.actor_facts(fields) if expand else set()
    # A generic near view may include a hand at the face. Do not erase an
    # explicit gesture by selecting the isolated facial crop.
    if (expand and fields.get("framing", {}).get("value") == "近景"
            and ("upper" in facts or (not atlas_capture_blocked and motion.local_object_capture(base, next(iter(owners)))))):
        pinned["framing"] = "半身"
    leg_action = expand and any(
        r["fact"] == "action" and r["state"] == "affirmed"
        and r["token"] in ("奔跑","跑步","跑动","跳跃","迈步","提裙")
        for r in policy["evidence"])
    if expand:
        if policy["blocked"]:
            raise WorkflowError("shot_policy_blocked", "先解决作者事实或补充明确场景。", "fields",details={"policy":policy})
        if policy["role"] == "detail_insert" or policy["facts"]["offscreen"]:
            raise WorkflowError("shot_policy_scope", "现有候选不支持仅局部身体入画或主体出画；需手动声明可见性。", "framing",details={"policy":policy})
        if (h := policy["exact_scale"]) is not None:
            for side, x in (("left", 1/3), ("center", .5), ("right", 2/3)):
                shots["scale-"+side] = (x, min(.95-h/2, 2/3) if h < .5 else .5, h,
                                       pinned.get("framing", "远景" if h < .4 else "全身"), "平视", 35 if h < .4 else 50)
        elif domain:=policy.get("height_domain"):
            from .joint_geometry import choose_height
            preferred=.20 if policy["role"]=="environment_establishing" else .64 if landmark or policy["role"]=="environment_full_figure" else .84
            maximum=.25 if "open_space" in pinned else .5 if is_environment_full(fields.get("framing",{}).get("value")) else 1.
            h=choose_height(domain,preferred,maximum)
            if h is None:
                raise WorkflowError("shot_height_domain",("近似画高名义值与景别或留白要求不相容，请明确调整，不自行假定容差。" if policy.get("nominal_height") is not None else "作者的尺度范围与景别或留白要求不相容。"),"layout")
            for side,x in (("left",1/3),("center",.5),("right",2/3)):
                frame=pinned.get("framing","远景" if h<.4 and motion.pose_kind(fields) not in motion.LABELS else "全身")
                shots["scale-"+side]=(x,min(.95-h/2,2/3) if h<.5 else .5,h,frame,"平视",35 if frame=="远景" else 50)
    for direction in directions:
        prepared = original if styled else None
        prepared_policy = None
        for shot, params in shots.items():
            name = f"{direction or 'custom'}/{shot}"
            if select and name != select:
                continue
            try:
                if ("framing" in pinned and pinned["framing"] != params[3]
                        or "composition" in pinned and not allows_position(
                            pinned["composition"], params[0], fields.get((policy["prefix"] or "")+"gaze", {}).get("value"))):
                    raise WorkflowError("shot_pinned", "与指定景别或构图不符。", "fields")
                if portrait_context and direction not in distant_directions and params[3] in ("全身", "远景", "全景", "环境大远景") and params[2] < READABLE_FULL_FIGURE_HEIGHT:
                    raise WorkflowError("shot_person_first_scale" if primary_targets in (["人物"],["主体"]) else "shot_portrait_readability", "默认人物构图需保留可辨人物尺度；需要小尺度人物时请明确指定远景、留白或环境优先。", "framing")
                if "environment_portrait" in pinned and params[3] == "面部特写":
                    raise WorkflowError("shot_pinned", "环境人像需保留地点可辨空间。", "composition")
                if "open_space" in pinned and (params[3] in ("七分身", "半身", "面部特写", "头肩近景") or params[2] > .25):
                    raise WorkflowError("shot_pinned", "大面积环境留白需要小尺度完整人物框。", "composition")
                if expand and policy["role"]=="environment_establishing" and policy["facts"]["environment_first"] and not height_constrained and params[2]>.25:
                    raise WorkflowError("shot_policy_role", "环境首读要求保留环境尺度。", "framing")
                if expand and height_constrained and not shot.startswith("scale-"):
                    raise WorkflowError("shot_exact_scale", "保留作者指定的完整人物画高。", "layout")
                if expand and policy["role"]=="full_figure" and params[3] in ("七分身","半身","面部特写"):
                    raise WorkflowError("shot_policy_role", "作者全身意图与裁切不相容。", "framing")
                if expand and policy["role"]=="back_view" and params[3]=="面部特写":
                    raise WorkflowError("shot_policy_role", "背影不采用面部特写。", "framing")
                if expand and not (pinned.get("framing") in ("半身","七分身","面部特写","头肩近景")) and params[3] in ("七分身","半身","面部特写") and (
                        leg_action or policy["facts"]["hands"] and not (params[3] in ("七分身", "半身") and
                        ("upper" in facts or (not atlas_capture_blocked and motion.local_object_capture(base,next(iter(owners))))))):
                    raise WorkflowError("shot_action", "明确手部接触或完整动作需要可见性见证，暂不自动裁切。", "framing")
                if expand and policy["role"]=="emotion_close" and params[3]!="面部特写":
                    raise WorkflowError("shot_policy_role", "作者明确面部特写。", "framing")
                effective_direction = direction or str(original.get("fields",{}).get("style",{}).get("source","")).removeprefix("direction:")
                if effective_direction == "symmetrical-pastel" and abs(params[0]-.5) > .001:
                    raise WorkflowError("shot_symmetry", "此单人对称方向要求主体位于中轴。", "composition")
                if direction == "isometric-diorama" and shot != "high-right":
                    raise WorkflowError("shot_projection", "等距微缩场景仅推荐高位斜俯视。", "camera.angle")
                if prepared is None:
                    prepared = apply_direction({**brief, "direction": direction})
                if expand and prepared_policy is None:
                    prepared_policy = classify_scene(prepared)
                scene, receipt = _candidate(prepared, next(iter(owners)), shot, ratio, closed, params, expand=expand, atlas_implicit_direction=atlas_implicit_direction, defer_focal=defer_focal, atlas_unresolved_text=bool(atlas_unresolved_text), atlas_capture_blocked=atlas_capture_blocked,
                                            _prepared_policy=prepared_policy, _design=_design,
                                            _draft_intent_preview=bool(pending_intent or _draft_intent_preview))
                # The nominal family height can change during real landmark
                # fitting. Check the final figure for ordinary upright views.
                # A compressed seated/lying silhouette retains its own fit.
                if (portrait_context or named_environment_primary) and direction not in distant_directions and motion.pose_kind(fields) not in motion.LABELS:
                    actual_layout=scene["fields"]["layout"]["value"]
                    anchors=actual_layout["anchors"]
                    if named_environment_primary and any(a.get("label")==primary_targets[0] and not a.get("subject") and actual_layout.get("attention",[])[:1]==[a["id"]] for a in anchors):
                        anchors=[]  # actual named environment first-reader, not a ranking hint
                    if any(a.get("subject") and full_figure(a) and a["box"][3] < READABLE_FULL_FIGURE_HEIGHT for a in anchors):
                        raise WorkflowError("shot_person_first_scale" if primary_targets in (["人物"],["主体"]) else "shot_portrait_readability", "默认人物构图需保留可辨人物尺度；需要小尺度人物时请明确指定远景或留白。", "framing")
            except ValueError as exc:
                code=getattr(exc,"code","invalid_shot")
                details=getattr(exc,"details",None)
                conditional=code=="shot_partial_boundary" or code in ("shot_action","shot_incomplete") and (code=="shot_action" or any(i.get("code") in ("MISSING_REQUIRED","COORDINATION_REVIEW_REQUIRED") for i in (details or {}).get("issues",[])))
                excluded.append({"id": name, "reason":code,"message":str(exc),"details":details,
                                 **({"status":"conditional" if conditional else "disabled"} if expand else {})})
                continue
            matches = [i for i, prior in enumerate(avoid)
                       if _same_shot(prior, scene)]
            if matches:
                excluded.append({"id": name, "reason": "similar_shot", "history_indices": matches, **({"status":"disabled"} if expand else {})})
                continue
            if select or retained_scenes is not None:
                if review:
                    scene["provenance"] = deepcopy(source_provenance)
                if select:
                    return scene
                retained_scenes[name] = scene
            values = scene["fields"]
            options.append({"id": name, "box": values["layout"]["value"]["anchors"][0]["box"],
                            **{p: values.get(p,{}).get("value") for p in ("framing", "composition", "camera.angle", "camera.lens_mm", "camera.equivalent_focal_mm")},
                            **({"policy":receipt} if expand else {})})
    if not options:
        partial_failure=next((row for row in excluded if row["reason"]=="shot_partial_boundary"),None)
        if partial_failure:
            raise WorkflowError("shot_unavailable","当前位置与景别不能同时获得有足够可读尺度的自然落底半身/七分身；需选择画幅或构图调整，详见候选条件。","select",details={"excluded":excluded})
        for row in excluded:
            if row["reason"].startswith("PORTRAIT_"):
                raise WorkflowError(row["reason"], row["message"].removeprefix("layout: "), "layout", details={"excluded":excluded})
            for issue in (row.get("details") or {}).get("issues", []):
                if issue["code"].startswith("PORTRAIT_"):
                    raise WorkflowError(issue["code"], issue["message"], "layout", details={"excluded":excluded})
        if expand and pinned.get("framing") in ("半身","七分身") and any(
                row["reason"] == "shot_action" for row in excluded):
            # Do not invent a locally held object or hand contact to satisfy
            # a crop. Tell the author what evidence could make it eligible.
            reading = any(r["state"] == "affirmed" and r["token"] in ("阅读", "看书") for r in policy["evidence"])
            remedy = ("若为阅读，请明确书本及其与人物的关系（不一定手持），并保留必要可见范围。"
                      if reading else "请明确动作及接触部位的必要可见范围，或改选完整人物景别。")
            raise WorkflowError("shot_unavailable", "当前裁切缺少明确动作可见性证明。"+remedy,
                                "framing", details={"excluded":excluded})
        raise WorkflowError("shot_unavailable", "没有符合条件的候选，请检查所选 ID、简报和历史。",
                            "select", details={"excluded": excluded})
    return {"options": options, "excluded": excluded, "actual_image": "not_inspected", **({"_candidate_scenes": retained_scenes} if retained_scenes is not None else {}), **({"delivery_status":"needs_confirmation"} if pending_intent else {}), **({"policy":policy} if expand else {})}
