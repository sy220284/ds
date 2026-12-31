"""Final-frame guard for provable goal claims, not unrestricted prose semantics."""
from __future__ import annotations

import re
from typing import Any

from .goal_claims import control_value, equivalent, figure_height_claims, goal_claims, goal_pieces
from .shot_semantics import BODY_SHOT_LABELS as _SHOT_CLASS_WORD, TYPED_SHOTS, exact_frame_axes, frame_axes, is_environment_full, directional_frame

# Contradict only unambiguously exclusive known shot scopes. A wide or medium
# view may contain a whole subject; their wording alone cannot prove otherwise.
_SHOT_CONFLICTS = {frozenset(pair) for pair in (
    ("全身", "半身"), ("全身", "面部特写"), ("全身", "大特写"),
    ("七分身","全身"), ("七分身","半身"), ("七分身","面部特写"), ("七分身","大特写"),
    ("半身", "面部特写"), ("半身", "大特写"),
    ("全景", "面部特写"), ("全景", "大特写"),
    ("远景", "面部特写"), ("远景", "大特写"),
)}
_DIRECTIONS = {
    "左侧": (-1, 0), "左方": (-1, 0), "左边": (-1, 0),
    "右侧": (1, 0), "右方": (1, 0), "右边": (1, 0),
    "上方": (0, 1), "下方": (0, -1),
    "左上方": (-1, 1), "左下方": (-1, -1),
    "右上方": (1, 1), "右下方": (1, -1),
    # Exact registered offscreen target IDs, not arbitrary literal names.
    "offscreen:left": (-1, 0), "offscreen:right": (1, 0),
    "offscreen:up": (0, 1), "offscreen:down": (0, -1),
}
_FACE_PARTS = ("face", "eyes", "left_eye", "right_eye", "brows", "nose", "mouth")
_PARTS = {"正脸": "face", "面部": "face", "脸部": "face",
          "双眼": "eyes", "双目": "eyes", "双手": "hands", "双脚": "feet",
          "披肩散发": "hair", "头发": "hair", "发型": "hair",
          "服装": "clothing", "整件服装": "clothing", "全身": "all"}
_PART_TERM = r"(?:完整)?(?:" + "|".join(map(re.escape, _PARTS)) + r")"
_VISIBLE = re.compile(
    r"(?:(?:同一位|这位|一位)?(?:女性|女生|女子|男性|男生|男子|人物|主体)(?:的)?)?"
    r"(?P<parts>" + _PART_TERM + r"(?:(?:和|与|及|、)" + _PART_TERM + r")*)"
    r"(?:都|均)?(?:清楚可见|清晰可见|完整可见|完整出现|完整入画|可见|出现|入画|出镜)"
)
_TWO_VISIBLE = re.compile(r"(?:两个主体|两位人物|两名人物|两个人|双人)(?:同时|都|均)(?:出镜|入画|可见)")


def _shot(value: str) -> str:
    term = re.sub(r"^(?:单人|双人|人物|拍摄|取)", "", value)
    if term == "头肩近景":
        return term
    if term == "特写":
        return "面部特写"
    return _SHOT_CLASS_WORD.get(TYPED_SHOTS.get(term), term)


def _framing_value(entry: dict) -> str | None:
    if entry.get("status") in ("specified", "inherited", "variable"):
        axes = frame_axes(entry.get("value"))
        if axes and not axes.body_conflict and not axes.distance_conflict:
            if axes.body == "head_shoulders":
                return "头肩近景"
            if axes.body in _SHOT_CLASS_WORD:
                return _SHOT_CLASS_WORD[axes.body]
            if axes.distance:
                return axes.distance
    value = control_value("framing", entry)
    if value is not None:
        return _shot(value)
    raw = entry.get("value")
    if entry.get("status") not in ("specified", "inherited", "variable"):
        return None
    from .intent_planner import _SHOT_CLAUSE

    def declared_shot(text):
        if not isinstance(text, str):
            return None
        if text.strip() in TYPED_SHOTS:
            return _shot(text.strip())
        # An explicit opening shot label may be followed by descriptive
        # details, e.g. "竖幅单人半身，保留近侧眼". Do not scan later prose
        # for a shot term such as 半身裙 or text on a poster.
        match = re.match(r"(?:横幅|竖幅)?(?P<shot>" + _SHOT_CLAUSE + r")\s*(?=$|[，,；;。])", text.strip())
        return _shot(match["shot"]) if match else None

    if isinstance(raw, str):
        return declared_shot(raw)
    if not isinstance(raw, dict):
        return None
    exact = {shot for key in ("shot", "shot_size", "scale", "kind", "setting", "description")
             if (shot := declared_shot(raw.get(key))) is not None}
    controls = raw.get("controls")
    if isinstance(controls, dict):
        exact.update(shot for key in ("shot", "shot_size", "scale")
                     if isinstance(controls.get(key), str)
                     and controls[key] in TYPED_SHOTS
                     and (shot := declared_shot(controls[key])) is not None)
    return next(iter(exact)) if len(exact) == 1 else None


def _hair_conflict(a: str, b: str) -> bool:
    if (a == "光头") != (b == "光头"):
        return True
    short, long = {"寸头", "短发"}, {"长发", "披肩散发", "黑色长发", "金色长发"}
    arranged = {"高马尾", "低马尾", "马尾", "盘发", "发髻", "丸子头"}
    return ((a in short and b in long) or (b in short and a in long)
            or (a == "披肩散发" and b in arranged) or (b == "披肩散发" and a in arranged))


def _gaze_conflict(a: str, b: str) -> bool:
    if a == b:
        return False
    if a in _DIRECTIONS and b in _DIRECTIONS:
        return any(x * y < 0 for x, y in zip(_DIRECTIONS[a], _DIRECTIONS[b]))
    # Camera position relative to a left/right direction is not known.
    if a in _DIRECTIONS or b in _DIRECTIONS:
        return False
    # Explicit direct lens gaze vs another declared target are distinct.
    return a == "camera:lens" or b == "camera:lens"


def _conflicts(claim, entry: dict, orientation_pitch: float | int | None = None) -> bool:
    path, wanted = claim.path, claim.value
    if path == "camera.angle":
        from .optics import declared_pitch
        from .shot_semantics import camera_axes, camera_height, camera_height_entails
        if (axes := camera_axes(wanted)) is not None and axes.conflict:
            return True
        wanted_height, height = camera_height(wanted), camera_height(entry.get("value"))
        if wanted_height and not camera_height_entails(height, wanted_height):
            return True
        expected = declared_pitch({"status": "specified", "value": wanted})
        actual_pitch = declared_pitch(entry)
        if expected is None:
            return False
        if actual_pitch is None:
            # Height-only or indeterminate position text is not itself a
            # pitch. A declared numeric orientation can independently supply
            # that missing axis; it is checked against the goal below.
            return orientation_pitch is None
        direction, degrees, qualifier = expected
        actual_direction, actual_degrees, actual_qualifier = actual_pitch
        # Both maintained high-angle templates are oblique, not overhead.
        if degrees == 90 and entry.get("value") in ("从远处略高的位置俯看", "高机位斜俯视，展开地面层次"):
            return True
        if actual_degrees is not None:
            from .optics import explicit_pitch_conflict
            if explicit_pitch_conflict({"camera.angle":{"status":"specified","value":wanted}},
                                       actual_degrees if actual_direction == "up" else -actual_degrees):
                return True
        return (direction != actual_direction or
                (degrees is not None and actual_degrees is not None and degrees != actual_degrees) or
                (qualifier in ("轻微","斜") and actual_degrees is None and qualifier != actual_qualifier
                 and (orientation_pitch is None or actual_qualifier is not None)))
    actual = _framing_value(entry) if path == "framing" else control_value(path, entry)
    if claim.exact_source_binding:
        # Independently source-bound controls require the admitted target,
        # not merely a new, non-contradictory description or a missing field.
        return actual != wanted
    if path.endswith(".body_orientation"):
        # An absent field is not proof of this explicit actor control.
        return actual != wanted
    if actual is None:
        return False
    if path == "aspect_ratio":
        if not equivalent(path, wanted, actual):
            return True
        if not re.fullmatch(r"[1-9]\d{0,5}:[1-9]\d{0,5}", wanted):
            return False
        w, h = map(int, wanted.split(":"))
        from .typed_values import ratio_directions
        directions=ratio_directions(claim.token)
        return ("横幅" in directions and w <= h) or ("竖幅" in directions and w >= h)
    if path in ("camera.lens_mm", "camera.equivalent_focal_mm"):
        return wanted != actual
    if path == "framing":
        left, right = exact_frame_axes(wanted), frame_axes(entry.get("value"))
        if left and right and left.body and right.body and left.body != right.body:
            return True
        # Preserve independent explicit distance and visible body scopes
        # when either control actually states both. Maintain legacy
        # compatibility for standalone, ambiguous distance wording.
        if (left and right and (left.body or right.body) and left.distance
                and right.distance and left.distance != right.distance):
            return True
        return frozenset((_shot(wanted), _shot(actual))) in _SHOT_CONFLICTS
    if path.endswith(".hair"):
        return _hair_conflict(wanted, actual)
    if path.endswith(".gaze"):
        return _gaze_conflict(wanted, actual)
    return False


def literal_proportion_scope_hidden(scene: dict, actor: str, scope: str) -> bool:
    """Only explicit incompatible frame scope can disprove a visible ratio.

    Whole-person scale needs the full silhouette endpoints, not visible hands
    or every feature. A head extent and a face extent are distinct: excluding
    a single facial feature does not hide either silhouette.
    """
    from .frame_visibility import _lists, _owners, _scopes, _token, subject_part_visible

    spec = _scopes(scene).get(actor, {})
    mode = spec.get("mode")
    if mode == "offscreen":
        return True
    entry = scene.get("fields", {}).get("framing", {})
    raw = entry.get("value") if entry.get("status") in ("specified","inherited","variable") else None
    framing = raw if isinstance(raw,dict) else {}
    excluded = {part for token in _lists(framing,"excluded")
                if (decoded := _token(token,_owners(scene))) and decoded[0]==actor
                and (part := decoded[1]) is not None}
    if scope == "whole":
        return mode=="partial" or bool(excluded & {
            "head","torso","feet","left_foot","right_foot","legs","left_leg","right_leg"})
    if scope == "face":
        return bool(excluded & {"head","face"}) or (mode=="partial" and
                not subject_part_visible(scene,actor,"face"))
    if scope == "head":
        return "head" in excluded or (mode=="partial" and not any(
            subject_part_visible(scene,actor,part) for part in ("head","hair",*_FACE_PARTS)))
    return False


def goal_literal_issues(scene: dict) -> list[dict[str, Any]]:
    """Check only complete recognized goal controls against validated facts.

    Call after structure and visibility checks, for a final strict/delivery
    frame. An intermediate method selection may temporarily differ from an
    explicit new purpose before the rest of a composition is applied.
    """
    from .intent_planner import _owners, _label
    from .frame_visibility import _scopes, subject_part_visible
    fields = scene["fields"]
    from .portrait_motion import local_capture_protection_issues
    issues = local_capture_protection_issues(scene)
    from .fact_closure import bounded_fact_conflicts
    prefixes = ["character." if owner == "character." else f"subjects.{owner}." for owner in _owners(scene)]
    for conflict in bounded_fact_conflicts(fields,scene.get("goal",""),prefixes):
        issues.append({"severity":"error","code":"GOAL_LITERAL_CONFLICT","path":"fields."+conflict["path"],
                       "related_path":"goal","message":conflict["message"],"values":conflict["values"]})
    pieces = goal_pieces(scene)
    if not pieces:
        return issues
    seen = set()
    claims = goal_claims(scene, pieces=pieces)
    from .figure_scale import full_figure
    from .global_layout_controls import layout_for_global_prompt

    def add(code, path, text, start, end, detail):
        key = (code, path, start, end)
        if key in seen:
            return
        seen.add(key)
        issues.append({"severity": "error", "code": code, "path": "goal", "related_path": path,
                       "source_span": [start, end], "source_text": text, "message": detail})

    # Exact placement requires the actual visible actor region, not prose.
    from .goal_claims import local_question
    from .shot_language import (authored_side, authored_pillar_between, allows_position,
                                authored_face_clearance, authored_gaze_room, FACE_SIDE_MARGIN, GAZE_ROOM_MARGIN)
    from .joint_geometry import spatial_problem
    from .portrait_cues import FACE_SHARP_CLAIM, face_receiver_state
    owners=_owners(scene)
    visible=[a for a in layout_for_global_prompt(scene).get("anchors",[]) if a.get("keep",True)]
    witness=None
    if len(owners)==1:
        owner="main" if owners[0]=="character." else owners[0]
        actors=[a for a in visible if a.get("subject")==owner]
        figures=[a for a in actors if full_figure(a)]
        witness=figures[0] if len(figures)==1 else actors[0] if len(actors)==1 else None
    def position_request(value):
        return authored_side(value) or authored_pillar_between(value)
    def position_matches(value):
        if witness is None:return False
        if authored_side(value):
            x,_,w,_=witness["box"]
            return allows_position(value,x+w/2,None)
        labels=authored_pillar_between(value)
        if not labels:return False
        endpoints=[[a for a in visible if not a.get("subject") and a.get("label")==label] for label in labels]
        if any(len(items)!=1 for items in endpoints):return False
        left,right=sorted((items[0] for items in endpoints),key=lambda a:a["box"][0])
        return not (spatial_problem("left_of",left["box"],witness["box"],1e-9)
                    or spatial_problem("left_of",witness["box"],right["box"],1e-9))
    def position_message(value):
        if labels:=authored_pillar_between(value):
            return f"作者明确人物在{labels[0]}与{labels[1]}之间；请声明这两个可辨立柱锚点与人物框，人物框应位于二者的实际横向间隙。"
        return "作者明确人物偏左或偏右；请用对应的可见主体框证明实际位置，不改变作者原文。"
    literal_positions=set()
    for start,text in pieces:
        label=_label(text)
        value=label[1] if label and label[0]=="composition" else text
        if not position_request(value) or local_question(scene["goal"],start,text):continue
        literal_positions.add(value)
        if not position_matches(value):
            add("GOAL_LITERAL_CONFLICT","layout",text,start,start+len(text),position_message(value))
    for start, text in pieces:
        if local_question(scene["goal"],start,text) or len(owners)!=1:
            continue
        if room:=authored_gaze_room(text):
            if witness is None or (witness["box"][0] if room=="左" else 1-witness["box"][0]-witness["box"][2]) < GAZE_ROOM_MARGIN-1e-8:
                add("GOAL_LITERAL_CONFLICT","layout",text,start,start+len(text),
                    "作者要求保留视线方向的画面空间；实际人物框需留出对应一侧余量。")
        if FACE_SHARP_CLAIM.fullmatch(text) and witness is not None:
            if face_receiver_state(scene,owner)!="visible":
                add("GOAL_LITERAL_CONFLICT","focus",text,start,start+len(text),
                    "指定面部为最清晰区域时，实际人物范围必须包含可见面部。")
        if authored_face_clearance(text):
            faces=[a for a in visible if a.get("subject")==owner and a.get("role")=="面部"]
            box=faces[0]["box"] if len(faces)==1 else witness["box"] if witness is not None else None
            # A protected actor envelope within both margins is sufficient
            # for its contained face; no facial coordinates are manufactured.
            if (box is None or face_receiver_state(scene,owner)!="visible"
                    or min(box[0],1-box[0]-box[2]) < FACE_SIDE_MARGIN-1e-8):
                add("GOAL_LITERAL_CONFLICT","layout",text,start,start+len(text),
                    "作者要求脸部远离画面边缘；请提供合适的可见人物框或面部锚点。")
    composition=fields.get("composition",{})
    value=composition.get("value") if composition.get("status") in ("specified","inherited","variable") else None
    if position_request(value) and value not in literal_positions and not position_matches(value):
        issues.append({"severity":"error","code":"LAYOUT_POSITION_REQUIRED","path":"fields.layout","message":position_message(value)})

    # A global shot can be authored as one compound token or as adjacent
    # independent, affirmative controls. Compare their joint axes against
    # the current declaration; don't silently discard distance at _shot().
    frame_claims = [(claim, axis) for claim in claims if claim.path == "framing"
                    and (axis := exact_frame_axes(claim.value)) is not None]
    ratio = fields.get("aspect_ratio", {}).get("value")
    matched_ratio = re.fullmatch(r"([1-9]\d{0,5}):([1-9]\d{0,5})", str(ratio))
    from .typed_values import RATIO_DIRECTION, ratio_directions
    from .author_facts import clause_modality
    from .goal_claims import local_question
    for start, text in pieces:
        if (re.fullmatch(RATIO_DIRECTION,text) and not clause_modality(text)
                and not local_question(scene.get("goal",""),start,text)):
            direction = ratio_directions(text)
            if (not matched_ratio or ("横幅" in direction and int(matched_ratio[1]) <= int(matched_ratio[2]))
                    or ("竖幅" in direction and int(matched_ratio[1]) >= int(matched_ratio[2]))):
                add("GOAL_LITERAL_CONFLICT","aspect_ratio",text,start,start+len(text),
                    "作者明确画幅方向，与当前宽高比不一致；请统一取景与交付尺寸。")
    directed_claims = [(claim, directional_frame(claim.token)) for claim, _ in frame_claims]
    directions = {match[1] for _, match in directed_claims if match}
    for claim, matching in directed_claims:
        if matching and (len(directions) > 1 or not matched_ratio or
                ("横幅" in directions and int(matched_ratio[1]) <= int(matched_ratio[2])) or
                ("竖幅" in directions and int(matched_ratio[1]) >= int(matched_ratio[2]))):
            add("GOAL_LITERAL_CONFLICT", "aspect_ratio", claim.token, claim.start, claim.end,
                "目标明确横幅或竖幅景别，与当前画幅方向不一致；请统一取景与宽高比。")
    bodies = {axis.body for _,axis in frame_claims if axis.body}
    distances = {axis.distance for _,axis in frame_claims if axis.distance}
    if bodies and distances:
        record=fields.get("framing",{})
        current = frame_axes(record.get("value")) if record.get("status") in ("specified","inherited","variable") else None
        body = current.body if current else None
        # A real visible, protected full-figure anchor can witness the body
        # axis even when the explicit framing gives only a distance class.
        # A box's height alone cannot witness a distance class.
        if body is None and current and not current.body_conflict and len(_owners(scene)) == 1:
            owner=_owners(scene)[0]
            actor="main" if owner=="character." else owner
            anchors=layout_for_global_prompt(scene).get("anchors",[])
            if (any(full_figure(a) and a.get("subject")==actor for a in anchors)
                    and all(subject_part_visible(scene,actor,p) for p in ("head","torso","left_foot","right_foot"))):
                body="full"
        for claim, axis in frame_claims:
            bad_body=bool(axis.body and (len(bodies)>1 or not current or current.body_conflict or body != axis.body))
            bad_distance=bool(axis.distance and (len(distances)>1 or not current or current.distance_conflict or current.distance != axis.distance))
            if bad_body or bad_distance:
                add("GOAL_LITERAL_CONFLICT","framing",claim.token,claim.start,claim.end,
                    "目标中的明确人物可见范围或镜头景别与当前规格冲突或缺少对应证明；请明示保留的两个独立轴。")

    # The newly admitted standalone near and middle distance must not be
    # lost at delivery even if the body crop itself is still compatible.
    for claim, axis in frame_claims:
        if axis.body or axis.distance not in ("近景", "中景"):
            continue
        record = fields.get("framing", {})
        current = frame_axes(record.get("value")) if record.get("status") in ("specified","inherited","variable") else None
        if not current or current.distance != axis.distance or current.distance_conflict:
            add("GOAL_LITERAL_CONFLICT","framing",claim.token,claim.start,claim.end,
                "目标明确镜头景别；当前规格缺少相应的近景或中景声明。")
    # A literal environment-wide view is not satisfied by a dominant
    # full figure (or a close crop). Do not infer an author percentage;
    # flag only clear subject-dominant contradiction, preserving exact
    # authored scale controls and the existing candidate's stronger prior.
    for claim, axis in frame_claims:
        if not is_environment_full(claim.value):
            continue
        record = fields.get("framing", {})
        current = frame_axes(record.get("value")) if record.get("status") in ("specified","inherited","variable") else None
        anchors = layout_for_global_prompt(scene).get("anchors", [])
        if (not current or current.distance != axis.distance or current.distance_conflict or current.body_conflict
                or current.body in ("half", "three_quarter", "head", "head_shoulders")
                or any(full_figure(a) and a["box"][3] > .5 for a in anchors)
                or (len(_owners(scene)) == 1 and
                    len(actor_anchors := [a for a in anchors if a.get("subject") and a.get("keep", True)]) == 1
                    and (actor_anchors[0].get("role") in ("人物上半身", "人物大腿以上", "面部", "人物头肩")
                         or actor_anchors[0]["box"][3] > .5))):
            add("GOAL_LITERAL_CONFLICT", "framing", claim.token, claim.start, claim.end,
                "目标明确要求环境全景；当前景别或人物占据画面大部分高度的布局与环境取景冲突。")
    # Compare standalone, unquoted instructions to the final geometry.
    # A multi-person frame does not establish which figure a bare claim names.

    from .joint_geometry import design_height_claim, height_domains, height_in_domain
    all_heights=figure_height_claims(scene,pieces=pieces)
    heights=all_heights if len(_owners(scene))==1 else []
    if len(_owners(scene))!=1:
        for evidence in all_heights:
            if design_height_claim(evidence.constraint):
                add("GOAL_LITERAL_SCALE_CHOICE_REQUIRED","layout",evidence.text,evidence.start,evidence.end,
                    "完整人物画高范围必须绑定唯一可见人物；多人或无人画面不能自动推定该范围的主体。")
    for evidence in heights:
        if evidence.height is None and evidence.excluded_height is None and not design_height_claim(evidence.constraint):
            add("GOAL_LITERAL_SCALE_CHOICE_REQUIRED","layout",evidence.text,evidence.start,evidence.end,
                "人物画高仍是问题或多项候选；请明确选择一个比例后再校验，不把首项当作已确定值。")
        elif evidence.height is not None and not 0 < evidence.height <= 1:
            add("GOAL_LITERAL_SCALE_RANGE","layout",evidence.text,evidence.start,evidence.end,
                "完整人物画高须大于0且不超过100%；建议留边，但允许明确的边缘入画构图。")
    definite_heights={row.start:row.height for row in heights if row.height is not None}
    if heights and len(_owners(scene)) == 1:
        declared = fields.get("layout", {})
        owner = _owners(scene)[0]
        actor = "main" if owner == "character." else owner
        active = declared.get("status") in ("specified", "inherited", "variable") and isinstance(declared.get("value"), dict)
        anchors = ([a for a in layout_for_global_prompt(scene).get("anchors", [])
                    if a.get("subject") == actor and a.get("keep", True) and full_figure(a)
                     and a.get("role") not in ("面部","人物头肩","头肩","人物上半身","人物大腿以上")]
                   if active else [])
        range_claim=next((c for c in heights if design_height_claim(c.constraint)),None)
        if range_claim is not None:
            # One complete intersection, including any exact or excluded
            # point, prevents separate historical point tolerances from
            # falsely admitting a mathematically contradictory joint brief.
            bands=height_domains([c.constraint for c in heights],allow_nominal=True)
            if bands is not None and (len(anchors)!=1 or not bands or not height_in_domain(anchors[0]["box"][3],bands)):
                add("GOAL_LITERAL_CONFLICT","layout",range_claim.text,range_claim.start,range_claim.end,
                    "当前唯一必保全身人物框必须共同满足全部作者画高约束；局部裁切、缺失框、空交集或边界冲突都不能证明该要求。")
        for evidence in heights:
            if evidence.height is not None and len(anchors) != 1:
                add("GOAL_LITERAL_CONFLICT", "layout", evidence.text, evidence.start, evidence.end,
                    "明确人物画高必须有当前唯一必保全身人物框，缺失、未知或不适用的布局不能证明该比例。")
            if (evidence.excluded_height is not None and len(anchors) == 1
                    and abs(anchors[0]["box"][3] - evidence.excluded_height) <= .0050001):
                add("GOAL_LITERAL_CONFLICT", "layout", evidence.text, evidence.start, evidence.end,
                    "人物当前画高等于明确排除的数值，请调整人物框。")

    from .portrait_motion import check_chin_rest_contact, check_motion_endpoints
    check_chin_rest_contact(scene, add)
    check_motion_endpoints(scene, add)

    if len(_owners(scene)) == 1 and "layout" in fields:
        framing = _framing_value(fields.get("framing", {}))
        from .portrait_motion import check_geometry
        actual_anchors = layout_for_global_prompt(scene).get("anchors", [])
        # A distance-only author declaration is not a body declaration.
        # But an actual protected sole actor crop can prove which action
        # endpoints are outside the chosen layout for the visibility guard.
        if framing in ("近景", "中景"):
            actor_anchors = [a for a in actual_anchors if a.get("subject") and a.get("keep", True)]
            if len(actor_anchors) == 1:
                framing = {"人物上半身":"半身", "人物大腿以上":"七分身", "面部":"面部特写", "人物头肩":"头肩近景"}.get(
                    actor_anchors[0].get("role"), framing)
        protected = [a for a in actual_anchors if a.get("subject") and a.get("keep", True)]
        if len(protected) == 1:
            crop = {"人物上半身":"half", "人物大腿以上":"three_quarter", "面部":"head","人物头肩":"head_shoulders"}.get(protected[0].get("role"))
            if full_figure(protected[0]):
                crop = "full"
            for claim, axis in frame_claims:
                if crop and axis.body and (axis.body in ("full","half","three_quarter","head_shoulders","head") and crop != axis.body):
                    add("GOAL_LITERAL_CONFLICT", "layout", claim.token, claim.start, claim.end,
                        "目标明确人物裁切范围，而唯一必保人物锚点使用另一裁切；请重新声明相符的人物范围及锚点。")
        check_geometry(scene, framing, actual_anchors, pieces, add)
        if framing in ("七分身", "半身", "面部特写", "头肩近景"):
            for start, text in pieces:
                if (start in definite_heights
                        or (framing == "半身" and re.fullmatch(r"(?:只拍|仅拍|只要)?(?:面部特写|脸部特写|大特写)", text))
                        or (framing == "面部特写" and re.fullmatch(r"(?:只拍|仅拍|只要)?半身(?:人像)?", text))
                        or re.fullmatch(r"(?:只拍|仅拍|只要)?全身(?:人像)?", text)
                        or re.fullmatch(r"(?:人物|主体)?(?:从头到脚|头脚)(?:完整)?(?:入画|可见|出现)",text)):
                    add("GOAL_LITERAL_CONFLICT", "framing", text, start, start+len(text),
                        f"目标「{text}」与当前裁切「{framing}」冲突。")
        anchors = [a for a in layout_for_global_prompt(scene).get("anchors", []) if full_figure(a)]
        if len(anchors) == 1:
            x, _, width, height = anchors[0]["box"]
            center = x + width / 2
            for start, text in pieces:
                ratio = definite_heights.get(start)
                if (re.fullmatch(r"(?:只拍|仅拍|只要)?(?:面部特写|脸部特写|大特写|半身|半身人像|七分身|膝上景)|(?:不要|禁止|不拍)全身", text)
                        or (text in ("人物居中", "主体居中", "人物位于中轴") and abs(center-.5) > .03)
                        or (ratio is not None and abs(ratio-height) > .0050001)):
                    add("GOAL_LITERAL_CONFLICT", "layout", text, start, start+len(text),
                        f"目标「{text}」与全身框冲突，当前中心距左边{center:.1%}，人物占画高{height:.1%}。")

    # A visible horizontal frame is a roll requirement, independently of
    # physical height or optical pitch. Quoted/conditional text is no claim.
    from .shot_semantics import FRAME_LEVEL_ROLL
    from .author_facts import scoped_clauses, field_text
    from .semantic_domains import background_population
    for start,word,uncertain in scoped_clauses(scene.get("goal","")):
        if not uncertain and word==scene["goal"][start:start+len(word)] and background_population(word):
            from .semantic_domains import pieces as field_pieces
            actual={v for path in ("scene","depth") for v,_,_ in field_pieces(field_text(fields,path))}
            if word not in actual:
                add("GOAL_LITERAL_CONFLICT","depth",word,start,start+len(word),
                    "明确指定远处背景行人；当前场景和空间字段没有该要求，请同步保留原文关系。")
    for start,word,uncertain in scoped_clauses(scene.get("goal","")):
        if not uncertain and word==scene["goal"][start:start+len(word)]:
            from .camera_intent import camera_control, camera_control_matches
            raw=word.strip()
            if control:=camera_control(raw):
                offset=start+len(word)-len(word.lstrip())
                row=fields.get(control.path,{})
                value=row.get("value") if row.get("status") in ("specified","inherited","variable") else None
                bound=True
                if control.reference:
                    from .intent_planner import _clause_sources, _unique_actor_scope, _BOUND_PRONOUN
                    sources=_clause_sources(scene["goal"])
                    current=next((part for part in sources if part.text==raw and part.offsets[0]==offset),None)
                    bound=bool(current and _unique_actor_scope(sources,current,_owners(scene),_BOUND_PRONOUN.fullmatch(control.reference)))
                if not bound or not camera_control_matches(control,value):
                    add("GOAL_LITERAL_CONFLICT",control.path,raw,offset,offset+len(raw),
                        "明确的机位位置、相机距离、焦平面或旋转轴与现字段或实际参照不一致；请同时核实原文与字段。")
        if not uncertain and word==scene["goal"][start:start+len(word)] and FRAME_LEVEL_ROLL.fullmatch(word):
            row=fields.get("camera.orientation",{})
            value=row.get("value") if row.get("status") in ("specified","inherited","variable") else None
            if not isinstance(value,dict) or type(value.get("roll_deg")) not in (int,float) or value["roll_deg"]!=0:
                add("GOAL_LITERAL_CONFLICT","camera.orientation",word,start,start+len(word),
                    "明确要求画框水平，当前横滚角没有零度证明；请同步修订原文或机位横滚。")
    orientation = fields.get("camera.orientation", {})
    from .core.numeric import finite_number
    orientation_pitch = (orientation["value"].get("pitch_deg") if
        orientation.get("status") in ("specified","inherited","variable") and
        isinstance(orientation.get("value"),dict) else None)
    orientation_pitch = orientation_pitch if finite_number(orientation_pitch) else None
    for claim in claims:
        entry = fields.get(claim.path, {})
        if _conflicts(claim, entry, orientation_pitch):
            add("GOAL_LITERAL_CONFLICT", claim.path, claim.token, claim.start, claim.end,
                f"goal 中的明确控制「{claim.phrase}」与 {claim.path} 当前值冲突；请一次明确修订目标或字段，不会自动改锁。")
        if claim.path == "camera.angle":
            from .shot_semantics import placed_camera_reference
            if reference:=placed_camera_reference(claim.value):
                from .intent_planner import _clause_sources, _unique_actor_scope, _BOUND_PRONOUN
                sources=_clause_sources(scene.get("goal",""))
                current=next((part for part in sources if part.offsets[0]<=claim.start
                              and claim.end<=part.offsets[-1]+1),None)
                if not current or not _unique_actor_scope(sources,current,_owners(scene),_BOUND_PRONOUN.fullmatch(reference)):
                    add("GOAL_LITERAL_CONFLICT",claim.path,claim.token,claim.start,claim.end,
                        "人体相对机位高度的参照尚未绑定唯一实际人物；请同步核实参照主体与原文。")
            # An explicitly authored angle cannot be bypassed by storing a
            # vague camera.angle description alongside a contradictory pitch.
            from .optics import declared_pitch
            expected = declared_pitch({"status":"specified","value":claim.value})
            actual_pitch = declared_pitch(entry)
            if (expected and expected[1] is not None and
                    (not actual_pitch or actual_pitch[1] is None) and orientation_pitch is None):
                add("GOAL_LITERAL_CONFLICT", "camera.orientation.pitch_deg", claim.token, claim.start, claim.end,
                    "目标明确镜头俯仰角度；当前机位文字及数值俯仰都缺少该角度的证明。")
            if orientation_pitch is not None:
                from .optics import explicit_pitch_conflict
                literal_angle = {"camera.angle": {"status": "specified", "value": claim.value}}
                if explicit_pitch_conflict(literal_angle, orientation_pitch):
                    add("GOAL_LITERAL_CONFLICT", "camera.orientation.pitch_deg", claim.token, claim.start, claim.end,
                        f"goal 中的明确机位「{claim.phrase}」与当前俯仰冲突；请明确修订目标或俯仰，不会自动改锁。")

    scopes = _scopes(scene)
    owners = _owners(scene)
    actors = ["main" if owner == "character." else owner for owner in owners]

    def visible_parts(actor, parts):
        expanded = {item for part in parts for item in
                    (("face", "torso", "feet") if part == "all" else (part,))}
        framing = _framing_value(fields.get("framing", {}))
        if framing in ("七分身", "半身", "面部特写", "大特写", "头肩近景") and expanded & {"feet", "left_foot", "right_foot"}:
            return False
        return all(subject_part_visible(scene, actor, part) for part in expanded)

    def scope_issue(text, start, end):
        add("GOAL_LITERAL_SCOPE_CONFLICT", "framing", text, start, end,
            f"goal 明确要求「{text}」，但本镜主体或部位已声明在画外；请修订目标或可见范围。")

    if len(actors) == 1:
        # A definite eye closure or held object is compatible with many other
        # actions, but cannot coexist with visible target-directed eyes or an
        # explicit all-hands-empty instruction. Do not resolve author locks
        # silently. Use the same finite owner-scoped source evidence as atlas.
        from .composition_policy import affirmative_actor_goal, explicit_all_hands_empty
        actor=actors[0]
        owner_prefix="character." if actor=="main" and owners[0]=="character." else f"subjects.{actor}."
        from .author_facts import field_text, held_object_conflicts
        for positive,negative in held_object_conflicts(fields,scene.get("goal",""),owner_prefix):
            fact=next((f for f in (positive,negative) if f.source=="goal"),None)
            message="同一主体同一物件同时声明持有和不持有，请先修订明确的接触或排除项。"
            if fact:
                add("GOAL_LITERAL_CONFLICT",owner_prefix+"hand_gesture",fact.text,fact.start,fact.end,message)
            else:
                issues.append({"severity":"error","code":"GOAL_LITERAL_CONFLICT","path":"fields."+owner_prefix+"hand_gesture",
                               "related_path":"negative","message":message})
        from .person_defaults import identity_conflicts
        appearance_path=owner_prefix+"appearance"
        for axis, span in identity_conflicts(scene.get("goal",""),field_text(fields,appearance_path)):
            label="年龄" if axis=="age" else "性别"
            add("GOAL_LITERAL_CONFLICT",appearance_path,span.text,span.start,span.end,
                f"目标中的明确{label}与现有主体外貌字段冲突；请同时修订 goal 和 {appearance_path}，保留原锁。")
        gaze_path=owner_prefix+"gaze";gaze=control_value(gaze_path,fields.get(gaze_path,{}))
        if isinstance(gaze,str) and gaze and any(subject_part_visible(scene,actor,part) for part in ("eyes","left_eye","right_eye")):
            for row in affirmative_actor_goal(scene,"eyes"):
                add("GOAL_LITERAL_CONFLICT",gaze_path,row["text"],row["start"],row["end"],
                    "同一可见主体已明确闭眼，但仍声明看向目标；请确认眼睑或视线，保留原锁。")
            for row in affirmative_actor_goal(scene,"gaze"):
                target=row["target"]
                if (_gaze_conflict(target,gaze) or (target=="camera:lens" and gaze.startswith("offscreen:"))
                        or (gaze=="camera:lens" and target.startswith("offscreen:"))):
                    add("GOAL_LITERAL_CONFLICT",gaze_path,row["text"],row["start"],row["end"],
                        "同一可见主体的明确视线目标与现有字段冲突；请确认目标或视线，不自动改锁。")
        hand_path=owner_prefix+"hand_gesture";hand=fields.get(hand_path,{})
        if hand.get("status") in ("specified","variable","inherited") and explicit_all_hands_empty(hand.get("value")):
            for row in affirmative_actor_goal(scene,"hands"):
                parts=("hands","left_hand","right_hand") if row["hand"]=="hands" else (row["hand"],)
                if any(subject_part_visible(scene,actor,part) for part in parts):
                    add("GOAL_LITERAL_CONFLICT",hand_path,row["text"],row["start"],row["end"],
                        "同一主体已要求可见手部持物，但手势明确所有入画手为空；请确认接触或手势，保留原锁。")

    if len(actors) == 1:
        actor = actors[0]
        # Positive, standalone ratios carry the same visibility requirement as
        # an explicit "visible" clause, even without a protected layout anchor.
        # A multi-actor bare ratio does not identify which actor was intended.
        from .portrait_motion import face_claims
        for evidence in heights:
            if ((evidence.height is not None and 0 < evidence.height <= 1
                    or design_height_claim(evidence.constraint))
                    and literal_proportion_scope_hidden(scene,actor,"whole")):
                scope_issue(evidence.text,evidence.start,evidence.end)
        for start, text, lo, hi in face_claims(scene):
            if (0 < lo <= hi <= 1 and
                    literal_proportion_scope_hidden(scene,actor,"head" if text.startswith("头部") else "face")):
                scope_issue(text,start,start+len(text))
        from .figure_scale import FOOTWEAR_FRAME_REQUIREMENT
        for start, piece in pieces:
            if FOOTWEAR_FRAME_REQUIREMENT.fullmatch(piece) and not visible_parts(actor,["feet"]):
                scope_issue(piece,start,start+len(piece))
            if match := _VISIBLE.fullmatch(piece):
                part_words = re.split(r"和|与|及|、", match["parts"])
                parts = [_PARTS[word.removeprefix("完整")] for word in part_words]
                if not visible_parts(actor, parts):
                    scope_issue(piece, start, start + len(piece))
        for claim in claims:
            if claim.path != "framing":
                continue
            shot = _shot(claim.value)
            if shot == "全身" and not visible_parts(actor, ["all"]):
                scope_issue(claim.phrase, claim.start, claim.end)
            elif shot == "面部特写" and not any(subject_part_visible(scene, actor, part) for part in _FACE_PARTS):
                # A detail crop may include just eyes or one facial feature.
                # Only a completely absent face region proves a contradiction.
                scope_issue(claim.phrase, claim.start, claim.end)
    elif scene.get("profile") == "portrait" and len(actors) == 2:
        if any(scopes.get(actor, {}).get("mode") == "offscreen" for actor in actors):
            for start, piece in pieces:
                if _TWO_VISIBLE.fullmatch(piece):
                    scope_issue(piece, start, start + len(piece))
            for claim in claims:
                if claim.path == "framing" and claim.value.startswith("双人"):
                    scope_issue(claim.phrase, claim.start, claim.end)
    return issues
