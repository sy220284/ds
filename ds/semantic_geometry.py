"""Evidence-bound photographic wording; exact normalized planning stays authoritative.

The bands below are editorial language conventions, not photographic laws,
measurement guarantees or claims about delivered image pixels.
"""
from __future__ import annotations

from .layout_ratio_geometry import GRID_FOCUS_TOLERANCE

from collections import Counter
from copy import deepcopy
from decimal import Decimal
from .core.numeric import finite_number
from typing import Any, TypeGuard

from .figure_scale import full_figure, _framing_crop
from .frame_visibility import project_frame, _owners
from .global_layout_controls import layout_for_global_prompt
from .goal_claims import figure_height_claims, goal_claims
from .goal_semantics import literal_proportion_scope_hidden
from .held_geometry import planning_group
from .layout_geometry import guides
from .optics import camera_report, format_camera_field
from .planned_visual_geometry import anchor_metrics, hold_cue, is_auto_photo, visible_box_margin_cue
from .portrait_motion import face_claims
from .render.model_visual_language import model_actor_names
from .shot_semantics import frame_axes
from .spatial import format_spatial_relations, spatial_anchor_ids
from .visual_locks import field_lock_owner

_ACTIVE = {"specified", "inherited", "variable"}
_BASE = "fields.layout.value"
_LAYERS = {"foreground": "前景", "midground": "中景", "background": "后景"}
_SIDES = {"left": "左", "right": "右", "top": "上", "bottom": "下"}


def _entry(fields: dict, name: str) -> dict:
    row = fields.get(name, {})
    return row if isinstance(row, dict) and row.get("status") in _ACTIVE else {}


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _number(value: Any) -> TypeGuard[int | float]:
    return finite_number(value)


def _box(value: Any) -> bool:
    return (isinstance(value, list) and len(value) == 4 and all(_number(n) for n in value)
            and min(value) >= 0 and min(value[2:]) > 0
            and value[0]+value[2] <= 1+1e-9 and value[1]+value[3] <= 1+1e-9)


def _record(trace: list[dict], path: str, value: Any, cue: str, *, source: Any,
            precision: str = "semantic", reason: str = "planned_not_measured", **extra: Any) -> None:
    trace.append(dict(path=path, value=deepcopy(value), cue=cue, source=source,
                      precision=precision, reason=reason, **extra))


def _hard(scene: dict, name: str, row: dict) -> bool:
    source = str(row.get("source", ""))
    # Only explicitly recognized system-generated values qualify as soft.
    # Unknown provenance, bare author labels and older method recipes are
    # not proof that the number is merely a recommendation.
    generated = (source.startswith("shot:") and source.endswith(":auto")
                 or source == "default:atlas-quality-v1")
    return bool(field_lock_owner(scene, name) or not generated)


def _position(box: list, *, focal: bool = False) -> str:
    x,y,w,h = box
    cx,cy = x+w/2,y+h/2
    # A box centre is a positional proxy, not the position of its eyes.
    if focal and abs(cx-1/3)<=.025:
        horizontal = "轮廓中心靠左侧三分线"
    elif focal and abs(cx-2/3)<=.025:
        horizontal = "轮廓中心靠右侧三分线"
    elif .46<=cx<=.54:
        horizontal = "轮廓中心靠画面中轴"
    elif cx<.46:
        horizontal = "画面偏左"
    else:
        horizontal = "画面偏右"
    vertical = "，纵向中心偏上" if cy<.44 else "，纵向中心偏下" if cy>.56 else ""
    return horizontal+vertical


def _size(height: float) -> str:
    if height <= .12:
        return "极小尺度"
    if height < .25:
        return "小尺度"
    if height < .45:
        return "偏小尺度"
    if height < .70:
        return "中等至较大尺度" if height >= .55 else "中等尺度"
    return "占据画面大部分高度"


def _portrait_clearance(item: dict, scene: dict, *, hard_layout: bool, secondary: bool = False) -> str:
    """Render the visible narrow space of this plan, not a measured pixel claim."""
    box = item["box"]
    result = visible_box_margin_cue(item, omit_redundant_order=secondary and not hard_layout)
    role = item.get("role")
    owner = item.get("subject")
    if hard_layout or not is_auto_photo(scene) or not owner or not item.get("keep", True) or box[3] < .60 or role not in (
            "人物全身", "人物上半身", "人物大腿以上", "人物头肩", "头肩"):
        return result
    from .frame_visibility import motion_part_visible
    from .default_visual_vetoes import frame_clearance_vetoes
    vetoes = frame_clearance_vetoes(scene)
    if "frame_head_background" in vetoes:
        return result
    if "frame_top_space" not in vetoes and .05 <= box[1] < .12 and motion_part_visible(scene, owner, "head"):
        result = result.replace("上方短留边", "头顶上方留出一条清楚的背景窄带")
    if not motion_part_visible(scene, owner, "shoulders"):
        return result
    x, _, w, _ = box
    left, right = x, max(0., 1-x-w)
    left_allowed = "frame_left_space" not in vetoes
    right_allowed = "frame_right_space" not in vetoes
    if left_allowed and right_allowed and .035 <= left < .12 and .035 <= right < .12:
        result += "，两侧肩臂与画边之间均留出可辨的窄带背景"
    elif right_allowed and .035 <= right < .12 and (left-right >= .035 or not left_allowed):
        result += "，右侧肩臂与画边之间留出可辨的窄带背景"
    elif left_allowed and .035 <= left < .12 and (right-left >= .035 or not right_allowed):
        result += "，左侧肩臂与画边之间留出可辨的窄带背景"
    elif right_allowed and 0 < right < .035 and left-right >= .035:
        result += "，右侧肩臂与画边之间仅留极窄空隙"
    elif left_allowed and 0 < left < .035 and right-left >= .035:
        result += "，左侧肩臂与画边之间仅留极窄空隙"
    return result


def _percent(value: int | float) -> str:
    """Render the exact JSON numeric value as a frame percentage, without rounding."""
    text = format(Decimal(str(value)) * 100, "f")
    return (text.rstrip("0").rstrip(".") if "." in text else text) + "%"


def _box_literal(label: str, box: list) -> str:
    x, y, w, h = map(_percent, box)
    return (f"{label}的外接范围：距左画边为画宽的{x}，距上画边为画高的{y}，"
            f"占画宽{w}、画高{h}")


def _anchor_name(label: str, owner_name: str) -> str:
    # Ownership is explicitly bound by the anchor. Keep the complete authored
    # label intact and add the owner qualifier outside a possessive label.
    if label.startswith(owner_name):
        return label
    for part in ("的脸", "的面部", "的头部", "的左手", "的右手", "的手"):
        if label.endswith(part) and label.count("的") == 1:
            return label + f"（{owner_name}）"
    return f"{owner_name}的{label}"


def _region_size(w: float, h: float) -> str:
    # Describe occupied space, not an unidentified region's physical scale.
    if max(w,h) < .25:
        return "集中于小片画面"
    return f"横向{_size(w).replace('高度', '宽度')}、纵向{_size(h)}"


def _anchor_cue(item: dict, shot: Any, *, crop: str | None, focal: bool, linked: bool = False, tight_face: bool = False) -> str:
    box = item["box"]
    _,_,w,h = box
    role = item.get("role")
    distance = shot.distance if shot and not shot.distance_conflict else None
    flags = [_position(box, focal=focal)]
    if full_figure(item):
        if h<.25:
            flags.append(f"完整人物为{_size(h)}落点")
        elif h<.45:
            flags.append("完整人物偏小，周围保留空间")
        elif h<.70:
            flags.append("完整人物与周围空间同时可见")
        else:
            flags.append("完整人物轮廓占据画面大部分高度")
        flags.append("从头到脚入画，不拉伸人体或放大裁切")
        if distance in ("远景","全景"):
            flags.append(f"保持{distance}，不为脸部细节拉近裁切")
    elif role == "人物上半身":
        flags.extend(("半身可见轮廓"+_size(h),"保留头顶与上半身，腰部以下不入画，不拉伸人体"))
    elif role == "人物大腿以上":
        flags.extend(("七分身可见轮廓"+_size(h),"取景至大腿中下部，裁边避开膝关节，不显示脚部"))
    elif role in ("人物头肩", "头肩"):
        flags.extend(("头肩可见轮廓"+_size(h),"保留头顶、双肩及上胸，裁边自然"))
    elif role == "面部":
        flags.append("面部轮廓"+_size(h)+"（从发际线到下颌，不含头部外侧发丝）")
        if crop=="face" and h>=.45:
            flags.append("紧取面部特写，肩部至多在下边缘少量入画" if tight_face
                         else "以面部为近距离清晰重点，保留明确指定的裁切范围")
        # A tiny face inside a remote figure is not a headshot.
    elif role == "地标完整可辨":
        flags.append("地标完整轮廓"+_size(h)+"，保持可辨")
    elif role == "动作焦点":
        flags.append("交互动作集中于小片画面" if max(w,h) < .25 else _region_size(w,h))
    elif role == "人物" and item.get("subject") and str(item.get("label", "")).endswith(("的脸", "的面部")):
        # Authored facial subregion; not proven hairline-to-chin measurement or closeup.
        flags.append("脸部作为人物局部入画，不改变原定景别")
    else:
        flags.append(_region_size(w,h))
    if item.get("keep", True) and not full_figure(item) and role not in ("地标完整可辨", "人物上半身", "人物大腿以上", "人物头肩", "头肩"):
        flags.append("保留该轮廓")
    elif not item.get("keep", True):
        flags.append("关系锚点，取景保留" if linked else "可裁切")
    if layer := _LAYERS.get(str(item.get("layer"))):
        flags.append(f"位于{layer}")
    return "，".join(flags)


def _hard_literal(result: dict, path: str, value: Any, phrase: str, source: Any,
                  *, controlled: bool, reason: str = "author_exact_constraint", **extra: Any) -> None:
    if not controlled and phrase not in result["required_literals"]:
        result["required_literals"].append(phrase)
    _record(result["trace"], path, value, phrase, source=source,
            precision="exact_internal" if controlled else "literal_required",
            reason=reason, **extra)


def _relation_tolerance(relation: dict) -> str:
    amount = _percent(relation["tolerance"])
    # Match the code's separate normalized axes; do not use real-world lengths.
    return {
        "left_of": f"左右顺序允许的边缘交叠不超过画宽的{amount}",
        "no_overlap": f"允许的最窄轮廓交叠不超过对应画宽或画高的{amount}",
        "occludes": f"相交范围横向与纵向分别须大于画宽、画高的{amount}",
        "touch": f"边缘接触允许的最短间隙或最小交叠不超过{amount}（横向按画宽、纵向按画高归一后计算）",
    }[relation["kind"]]


def project_geometry(scene: dict, *, visible_scene: dict | None = None,
                     exact_layout_control: bool = False) -> dict:
    """Project only sanctioned visible geometry; preserve original indexed evidence."""
    result: dict = dict(priority=[], details=[], trace=[], required_literals=[])
    view = visible_scene if visible_scene is not None else project_frame(scene)[0]
    source_fields = _dict(scene.get("fields"))
    fields = _dict(view.get("fields"))
    row = _entry(fields,"layout")
    source_row = _entry(source_fields,"layout")
    raw_layout, authored = _dict(row.get("value")), _dict(source_row.get("value"))
    # The original frame projection handles subject visibility; global
    # layout additionally handles explicit object/reflection exclusions,
    # reference removals, and opt-in kept anchors. Do not resurrect those.
    layout = layout_for_global_prompt(view) if raw_layout else {}
    if "controls" in raw_layout:
        layout = {**layout, "controls": raw_layout["controls"]}
    source = source_row.get("source")
    anchors = [a for a in layout.get("anchors",[]) if isinstance(a,dict) and _box(a.get("box"))]
    source_anchors = {a.get("id"):(i,a) for i,a in enumerate(authored.get("anchors",[])) if isinstance(a,dict)}
    by_id = {a.get("id"):a for a in anchors}
    actor_names=model_actor_names(view)
    multiple=len({a.get("subject") for a in anchors if a.get("subject")})>1
    names: dict = {}
    for identity, a in by_id.items():
        label=a.get("label") or a.get("role") or "可见元素"
        if multiple and a.get("subject") in actor_names:
            owner_name = actor_names[a["subject"]]
            label=_anchor_name(label, owner_name)
        names[identity]=label
    count = Counter(names.values())
    names = {i: f"{name}（{i}）" if count[name]>1 else name for i,name in names.items()}
    attention = [i for i in layout.get("attention",[]) if i in by_id]
    if attention:
        result["priority"].append("观画顺序："+ " → ".join(names[i] for i in attention))
    actors = [a for a in anchors if a.get("subject")]
    primary = attention[0] if attention else actors[0].get("id") if len(actors)==1 else anchors[0].get("id") if len(anchors)==1 else None
    framing = _entry(fields,"framing").get("value")
    shot=frame_axes(framing)
    crop=_framing_crop(framing)
    tight_face = isinstance(framing, str) and framing.strip() in ("面部特写", "脸部特写",
                 "面部特写，完整保留发际与下颌", "face_close_up")
    hard_layout = _hard(scene,"layout",source_row) and bool(source_row)
    linked = spatial_anchor_ids(layout)
    anchor_details: dict[str, str] = {}
    for item in anchors:
        identity = item.get("id")
        if identity not in source_anchors:
            continue
        index, original = source_anchors[identity]
        path = f"{_BASE}.anchors.{index}.box"
        prose = _anchor_cue(item,shot,crop=crop,focal=identity==primary,linked=identity in linked,tight_face=tight_face)
        if (item.get("keep",True) or identity in linked) and anchor_metrics(item,view):
            prose += "，"+_portrait_clearance(item, view, hard_layout=hard_layout, secondary=identity in attention[1:])
        group = planning_group(view,item)
        if group:
            prose += "；"+hold_cue(group)
        anchor_details[identity] = f"{names[identity]}：{prose}"
        _record(result["trace"],path,original.get("box"),prose,source=source,
                reason="anchor_role_and_box_semantic_band", metrics=anchor_metrics(item,view))
        if group:
            _record(result["trace"],path,group,hold_cue(group),source="visible_hold",
                    precision="conditional",reason="unknown_joint_extent")
        if hard_layout and _box(original.get("box")):
            _hard_literal(result,path,original["box"],_box_literal(names[identity],original["box"]),source,
                          controlled=exact_layout_control)
    # Soft layout text follows its *already decided* visual hierarchy. Keep
    # original source-indexed traces, hard layout order and all anchors;
    # don't reinterpret storage order as a new first-read priority.
    order = list(dict.fromkeys([*attention, *anchor_details])) if not hard_layout else list(anchor_details)
    result["details"].extend(anchor_details[identity] for identity in order if identity in anchor_details)
    if layout.get("safe") and isinstance(layout["safe"],dict):
        safe=layout["safe"]
        sides="、".join(v for k,v in _SIDES.items() if _number(safe.get(k)) and safe[k]>0)
        if sides:
            cue=f"{sides}方留边，必保元素不得侵入"
            result["details"].append(cue)
            _record(result["trace"],f"{_BASE}.safe",authored.get("safe",safe),cue,source=source)
        if hard_layout:
            raw_safe = authored.get("safe", safe)
            terms = [f"{_SIDES[k]}边至少留出画{'宽' if k in ('left','right') else '高'}的{_percent(raw_safe[k])}"
                     for k in _SIDES if _number(raw_safe.get(k))]
            if terms:
                _hard_literal(result,f"{_BASE}.safe",raw_safe,"安全留边："+"，".join(terms),source,controlled=exact_layout_control)
    source_reserves={a.get("id"):(i,a) for i,a in enumerate(authored.get("reserved",[])) if isinstance(a,dict)}
    for region in layout.get("reserved",[]):
        if not isinstance(region,dict) or not _box(region.get("box")) or region.get("id") not in source_reserves:
            continue
        index, original=source_reserves[region["id"]]
        path=f"{_BASE}.reserved.{index}.box"
        cue=f"{region.get('label','预留区')}（{_position(region['box'])}保持留空，必保元素不得侵入）"
        result["details"].append(cue)
        _record(result["trace"],path,original["box"],cue,source=source)
        if hard_layout:
            _hard_literal(result,path,original["box"],_box_literal(region.get("label","预留区"),original["box"]),source,controlled=exact_layout_control)
    # Existing typed relation renderer preserves ownership and no-overlap semantics.
    relation_text=format_spatial_relations({**layout,"anchors":[{**a,"label":names[a["id"]]} for a in anchors],"attention":[]})
    if relation_text:
        result["details"].append(relation_text)
        for index, rel in enumerate(authored.get("relations",[])):
            if rel in layout.get("relations",[]):
                _record(result["trace"],f"{_BASE}.relations.{index}",rel,relation_text,source=source)
                if hard_layout and "tolerance" in rel:
                    _hard_literal(result,f"{_BASE}.relations.{index}.tolerance",rel["tolerance"],
                                  f"{names.get(rel.get('a'),'元素')}与{names.get(rel.get('b'),'元素')}的{_relation_tolerance(rel)}",source,
                                  controlled=exact_layout_control)
    # Typed guides are planning evidence, not proof of rendered architecture.
    # Their method-specific parameter wording is the separate method projection.
    controls = _dict(layout.get("controls"))
    built = guides(controls, fields)
    if built:
        from .layout_geometry import NAMES
        source_guides = _dict(authored.get("controls")).get("geometry",[])
        for guide in controls["geometry"]:
            guide_index=next((i for i,g in enumerate(source_guides) if g.get("id")==guide.get("id")),None)
            if guide_index is None:
                continue
            cue=f"采用{NAMES[guide['kind']]}作为规划构图骨架"
            # The actual emitted guide coordinates (including local guide
            # boxes) must witness alignment: a .618 anchor height is irrelevant.
            if guide["kind"]=="golden_grid" and primary in by_id:
                bx,by,bw,bh=by_id[primary]["box"]
                cx,cy=bx+bw/2,by+bh/2
                plan=next(g for g in built if g["id"]==guide["id"])
                for line in plan["paths"]:
                    (x1,y1),(x2,y2)=line
                    if (abs(x1-x2)<1e-9 and abs(cx-x1)<=GRID_FOCUS_TOLERANCE and min(y1,y2)<=cy<=max(y1,y2)):
                        side="左" if x1<.5 else "右"
                        aligned=f"{names[primary]}轮廓中心靠声明的{side}侧黄金分割线"
                        result["details"].append(aligned)
                        cue += "；"+aligned
                        break
                    if (abs(y1-y2)<1e-9 and abs(cy-y1)<=GRID_FOCUS_TOLERANCE and min(x1,x2)<=cx<=max(x1,x2)):
                        aligned=f"{names[primary]}轮廓中心靠声明的横向黄金分割线"
                        result["details"].append(aligned)
                        cue += "；"+aligned
                        break
            _record(result["trace"],f"{_BASE}.controls.geometry.{guide_index}",source_guides[guide_index],cue,
                    source=source,reason="authored_construction_only",precision="conditional")
    # Literal claims are separate from soft auto-generated anchors; never
    # derive a claimed percentage from a merely qualitative box.
    # Original ownership, not a possibly thinned-out visible projection:
    # one remaining visible actor in a multi-person scene is not proof of
    # which actor a bare author proportion named. Keep each raw constraint
    # even if strict admission blocks it or geometry cannot enforce it.
    owners=_owners(scene)
    owner=next(iter(owners)) if len(owners)==1 else None
    from .joint_geometry import ranged_height
    for claim in figure_height_claims(scene):
        if ranged_height(claim.constraint):
            # An admitted design point is not the author's exact number.
            # Keep the original inequality/range under the hard literal row.
            _hard_literal(result,"goal",{"operator":claim.constraint.operator,
                          "lower":float(claim.constraint.lower) if claim.constraint.lower is not None else None,
                          "upper":float(claim.constraint.upper) if claim.constraint.upper is not None else None},
                          claim.text,"goal",controlled=False,reason="author_height_domain",span=[claim.start,claim.end],scope="whole")
        if claim.height is not None:
            conflict=bool(owner and literal_proportion_scope_hidden(scene,owner,"whole"))
            targets=[a for a in actors if a.get("subject")==owner and full_figure(a)]
            covered=(exact_layout_control and owner is not None and not conflict and len(targets)==1
                     and abs(targets[0]["box"][3]-claim.height)<=1e-9)
            _hard_literal(result,"goal",claim.height,claim.text,"goal",
                          controlled=covered,span=[claim.start,claim.end],scope="whole",
                          scope_conflict=conflict)
    for start, phrase, lo, hi in face_claims(scene):
        # A face anchor describes only hairline-to-chin. A head includes a
        # different outer silhouette; a face region cannot enforce head size.
        role="头部" if phrase.startswith("头部") else "面部"
        conflict=bool(owner and literal_proportion_scope_hidden(scene,owner,"head" if role=="头部" else "face"))
        targets=[a for a in actors if a.get("subject")==owner and a.get("role")==role and a.get("keep", True)]
        covered=(exact_layout_control and owner is not None and not conflict and len(targets)==1
                 and lo-1e-9<=targets[0]["box"][3]<=hi+1e-9)
        _hard_literal(result,"goal",[lo,hi],phrase,"goal",controlled=covered,
                      span=[start,start+len(phrase)],scope=role,scope_conflict=conflict)
    return result


def _lens_class(mm: float) -> str:
    if mm <= 20:
        return "超广角"
    if mm < 40:
        return "广角"
    if mm <= 60:
        return "标准"
    if mm <= 135:
        return "中长焦"
    return "长焦"


def _visible_linked_equivalent(fields: dict, value) -> bool:
    """A validated current method already emits the exact equivalent number.

    Avoid requiring a duplicate literal only when the projected primary
    field still contains a complete source-qualified recipe and no semantic
    template can replace its numeric phrase. Keep all source witnesses.
    """
    from .linked_method_contract import _matches
    from .semantic_parameters import _RECIPES
    from .methods import load_methods
    methods=load_methods()
    for path in ("camera.distance","depth"):
        row=_entry(fields,path)
        if not row or not isinstance(row.get("source"),str):continue
        text=row.get("value")
        if isinstance(text,dict):text=text.get("description")
        if not isinstance(text,str):continue
        for token in row["source"].split(" + "):
            if not token.startswith("method:"):continue
            identity=token.removeprefix("method:")
            method=methods.get(identity,{})
            if identity in _RECIPES or "camera.equivalent_focal_mm" not in method.get("writes",{}):continue
            matches,complete=_matches(identity,text)
            if complete and any(writes.get("camera.equivalent_focal_mm")==value for _,_,writes in matches):
                return True
    return False


def project_optics(scene: dict, *, visible_scene: dict | None = None,
                   exact_camera_control: bool = False) -> dict:
    """Project authored view intention separately from proven physical optics."""
    result: dict = dict(rows=[],trace=[],required_literals=[])
    view = visible_scene if visible_scene is not None else project_frame(scene)[0]
    fields = _dict(view.get("fields"))
    auth = _dict(scene.get("fields"))
    report = camera_report(fields)
    dof = report["depth_of_field"]
    equivalent=report["focal_length_35mm_eq"]
    view_intent=report["equivalent_focal_intent_mm"]
    linked_equivalent=(view_intent is not None and _visible_linked_equivalent(fields,view_intent))
    claims=goal_claims(scene)
    # Deduplicate only equivalent, same-path focal values. Keep every source
    # witness in trace, not every spelling in the model prompt. A disagreement
    # is a conflict for upstream validation, never silently coalesced.
    lens_phrases: dict[str | float, str] = {}
    equivalent_phrases: dict[str | float, str] = {}
    for claim in claims:
        if claim.path=="camera.lens_mm":
            phrase=claim.phrase
            if phrase.strip().replace(".", "", 1).isdigit():
                phrase=f"镜头实际焦距{claim.value:g}毫米" if isinstance(claim.value,float) else phrase
            elif not any(term in phrase for term in ("焦距","镜头","焦段")):
                phrase="镜头实际焦距"+phrase
            lens_phrases.setdefault(claim.value,phrase)
        elif claim.path=="camera.equivalent_focal_mm":
            phrase=claim.phrase
            if "等效" not in phrase:
                phrase="全画幅等效焦距"+phrase
                if isinstance(claim.value,float) and not any(unit in phrase.lower() for unit in ("mm","毫米")):
                    phrase+="毫米"
            equivalent_phrases.setdefault(claim.value,phrase)
    for path in ("camera.sensor","camera.lens_mm","camera.equivalent_focal_mm","camera.aperture","camera.orientation",
                 "camera.focus_distance_m","camera.circle_of_confusion_mm"):
        row = _entry(fields,path)
        if not row:
            continue
        exact = row.get("value")
        original = _entry(auth,path)
        source = original.get("source")
        cue = literal = ""
        if path=="camera.sensor" and report["sensor"]:
            sensor=report["sensor"]
            if abs(sensor["width_mm"]-36)<1e-6 and abs(sensor["height_mm"]-24)<1e-6:
                cue="全画幅有效感光范围"
            else:
                cue=sensor.get("name","已指定有效感光范围")
                if "name" not in sensor:
                    literal="有效感光范围："+format_camera_field(path,exact)
        elif path=="camera.sensor" and not any(issue["path"].startswith("camera.sensor") for issue in report["issues"]):
            # The authored dimensions may be representable even when their
            # diagonal is not. Preserve the exact literal, not a fabricated view.
            literal="有效感光范围："+format_camera_field(path,exact)
        elif path=="camera.lens_mm" and _number(exact) and exact>0:
            if equivalent is not None and report["equivalent_focal_intent_mm"] is None:
                cue=_lens_class(equivalent)+"镜头视角（按有效感光范围）"
            literal=lens_phrases.get(exact, f"镜头实际焦距{exact}毫米")
        elif path=="camera.equivalent_focal_mm" and _number(exact) and exact>0:
            cue=_lens_class(exact)+"镜头视角（全画幅等效）"
            literal=equivalent_phrases.get(exact,f"全画幅等效焦距{exact:g}毫米")
        elif path=="camera.aperture" and _number(exact) and exact>0:
            cue=("大光圈" if exact<=2.8 else "中等光圈" if exact<=8 else "小光圈")
            literal=f"光圈f/{exact}"
        elif path=="camera.orientation" and report["orientation"]:
            axis=report["orientation"]
            words=[]
            if "pitch_deg" in axis:
                pitch=axis["pitch_deg"]
                from .shot_semantics import STAIR_PORTRAIT_PITCH, STAIR_PORTRAIT_LEGACY_PITCH
                if source=="shot:high-right:auto" and pitch==STAIR_PORTRAIT_PITCH:
                    words.append("较陡的斜俯视角，头顶、肩部顶面与鞋面可见，人体保持自然俯视透视而非正面平拍")
                elif source=="shot:high-right:auto" and pitch==STAIR_PORTRAIT_LEGACY_PITCH:
                    # The magnitude is a planned creative orientation, not
                    # EXIF or a measured property of the reference image.
                    words.append("约四十度明显俯角，人物头顶与肩部上方轮廓可见")
                else:
                    words.append("镜头仰拍" if pitch>0 else "镜头俯拍" if pitch<0 else "镜头保持水平")
            # A source-owned numeric direction is already legible in
            # the exact optical row. Keep soft cues for automatic designs
            # or nonliteral settings, not a second copy of an author axis.
            exact_orientation = source=="intent:literal" and _hard(scene,path,original) and not exact_camera_control
            if "yaw_deg" in axis and not exact_orientation:
                yaw=axis["yaw_deg"]
                words.append("镜头朝右转" if yaw>0 else "镜头朝左转" if yaw<0 else "镜头朝正前方")
            if "roll_deg" in axis:
                roll=axis["roll_deg"]
                if ((roll!=0 and not exact_orientation)
                        or (roll==0 and (source!="intent:literal" or not _hard(scene,path,original)))):
                    words.append("画框顺时针倾斜" if roll>0 else "画框逆时针倾斜" if roll<0 else "画框无横滚")
            cue="，".join(words)
            literal=format_camera_field(path,exact)
        elif path=="camera.focus_distance_m" and _number(exact) and exact>0:
            literal=f"对焦距离{exact}米"
        elif path=="camera.circle_of_confusion_mm" and _number(exact) and exact>0:
            # The CoC threshold is an optical calculation convention, not a
            # visible shape, subject proportion or real pixel measurement.
            literal=""
        if cue:
            result["rows"].append(dict(path=path,cue=cue))
        _record(result["trace"],"fields."+path+".value",exact,cue,source=source,
                precision="semantic" if cue else "exact_internal",
                reason=("declared_equivalent_view_intention" if path=="camera.equivalent_focal_mm" else
                        "known_optical_parameters") if cue else "no_supported_visual_category")
        if (path=="camera.sensor" and report["sensor"] and _hard(scene,path,original)
                and cue != "全画幅有效感光范围"):
            literal="有效感光范围："+format_camera_field(path,exact)
        hard = _hard(scene,path,original)
        if literal and (hard or (path=="camera.lens_mm" and equivalent is None)):
            _hard_literal(result,"fields."+path+".value",exact,literal,source,
                          controlled=exact_camera_control or (path=="camera.equivalent_focal_mm" and linked_equivalent))
    focus=report["focus_distance_m"]
    cue=""
    if report["ok"] and dof["status"]=="finite" and focus and (dof["far_m"]-dof["near_m"])/focus<=.1:
        cue="浅景深，对焦平面附近清晰范围很窄"
    elif report["ok"] and dof["status"]=="infinite_far":
        cue="景深延伸至远处"
    if cue:
        result["rows"].append(dict(path="camera.depth_of_field",cue=cue))
        _record(result["trace"],"camera_report.depth_of_field",dof,cue,
                source="camera_report",reason="thin_lens_estimate_not_pixel_evidence",precision="conditional")
    elif dof["status"]!="unavailable" or report["aperture_f_number"]:
        _record(result["trace"],"camera_report.depth_of_field",dof,"",source="camera_report",
                reason="no_supported_qualitative_dof",precision="exact_internal")
    # The authored exact focal value, if expressed in original goal, remains
    # literal even when the field source is later inherited or refined.
    for claim in claims:
        if claim.path in ("camera.lens_mm","camera.equivalent_focal_mm") or (claim.path=="camera.angle" and any(ch.isdigit() for ch in claim.phrase)):
            phrase=(lens_phrases[claim.value] if claim.path=="camera.lens_mm" else
                    equivalent_phrases[claim.value] if claim.path=="camera.equivalent_focal_mm" else claim.phrase)
            _hard_literal(result,"goal",claim.value,phrase,"goal",
                          controlled=exact_camera_control or (claim.path=="camera.equivalent_focal_mm" and linked_equivalent and claim.value==view_intent),
                          span=[claim.start,claim.end], author_phrase=claim.phrase, scope=claim.path)
    return result
