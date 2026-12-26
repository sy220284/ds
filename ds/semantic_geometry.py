"""Evidence-bound photographic wording; exact normalized planning stays authoritative.

The bands below are editorial language conventions, not photographic laws,
measurement guarantees or claims about delivered image pixels.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from math import isfinite
from typing import Any, TypeGuard

from .figure_scale import full_figure, _framing_crop
from .frame_visibility import project_frame
from .goal_claims import figure_height_claims, goal_claims
from .held_geometry import planning_group
from .layout_geometry import guides
from .optics import camera_report, format_camera_field
from .planned_visual_geometry import anchor_metrics, hold_cue, margin_cue
from .portrait_motion import face_claims
from .person_labels import actor_display_names
from .shot_semantics import frame_axes
from .spatial import format_spatial_relations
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
    return type(value) in (int,float) and isfinite(value)


def _box(value: Any) -> bool:
    return (isinstance(value, list) and len(value) == 4 and all(_number(n) for n in value)
            and min(value) >= 0 and min(value[2:]) > 0
            and value[0]+value[2] <= 1+1e-9 and value[1]+value[3] <= 1+1e-9)


def _record(trace: list[dict], path: str, value: Any, cue: str, *, source: Any,
            precision: str = "semantic", reason: str = "planned_not_measured", **extra: Any) -> None:
    trace.append(dict(path=path, value=deepcopy(value), cue=cue, source=source,
                      precision=precision, reason=reason, **extra))


def _hard(scene: dict, name: str, row: dict) -> bool:
    source = row.get("source")
    return bool(field_lock_owner(scene, name) or
                not source or str(source).startswith(("intent:", "user:", "author:", "manual:")))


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


def _anchor_cue(item: dict, shot: Any, *, crop: str | None, focal: bool) -> str:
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
        flags.extend(("半身可见轮廓"+_size(h),"保留头顶与上半身"))
    elif role == "人物大腿以上":
        flags.extend(("七分身可见轮廓"+_size(h),"取景至大腿中下部，裁边避开膝关节，不显示脚部"))
    elif role == "面部":
        flags.append("面部轮廓"+_size(h)+"（不含头部外侧发丝）")
        if crop=="face" and h>=.45:
            flags.append("紧取面部特写，肩部至多在下边缘少量入画")
        elif crop=="head" and h>=.45:
            flags.append("头肩近景，保留已有头肩裁切范围")
        # A tiny face inside a remote figure is not a headshot.
    elif role == "地标完整可辨":
        flags.append("地标完整轮廓"+_size(h)+"，保持可辨")
    else:
        flags.append(f"横向{_size(w)}、纵向{_size(h)}")
    if item.get("keep", True) and not full_figure(item) and role not in ("地标完整可辨",):
        flags.append("保留该轮廓")
    elif not item.get("keep", True):
        flags.append("允许按当前取景裁切")
    if layer := _LAYERS.get(str(item.get("layer"))):
        flags.append(f"位于{layer}")
    return "，".join(flags)


def _hard_literal(result: dict, path: str, value: Any, phrase: str, source: Any,
                  *, controlled: bool, **extra: Any) -> None:
    if not controlled and phrase not in result["required_literals"]:
        result["required_literals"].append(phrase)
    _record(result["trace"], path, value, phrase, source=source,
            precision="exact_internal" if controlled else "literal_required",
            reason="author_exact_constraint", **extra)


def project_geometry(scene: dict, *, visible_scene: dict | None = None,
                     exact_layout_control: bool = False) -> dict:
    """Project only sanctioned visible geometry; preserve original indexed evidence."""
    result: dict = dict(priority=[], details=[], trace=[], required_literals=[])
    view = visible_scene if visible_scene is not None else project_frame(scene)[0]
    source_fields = _dict(scene.get("fields"))
    fields = _dict(view.get("fields"))
    row = _entry(fields,"layout")
    source_row = _entry(source_fields,"layout")
    layout, authored = _dict(row.get("value")), _dict(source_row.get("value"))
    source = source_row.get("source")
    anchors = [a for a in layout.get("anchors",[]) if isinstance(a,dict) and _box(a.get("box"))]
    source_anchors = {a.get("id"):(i,a) for i,a in enumerate(authored.get("anchors",[])) if isinstance(a,dict)}
    by_id = {a.get("id"):a for a in anchors}
    actor_names=actor_display_names(view, fallback="人物")
    multiple=len({a.get("subject") for a in anchors if a.get("subject")})>1
    names: dict = {}
    for identity, a in by_id.items():
        label=a.get("label") or a.get("role") or "可见元素"
        if multiple and a.get("subject") in actor_names:
            label=f"{actor_names[a['subject']]}的{label}"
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
    hard_layout = _hard(scene,"layout",source_row) and bool(source_row)
    for item in anchors:
        identity = item.get("id")
        if identity not in source_anchors:
            continue
        index, original = source_anchors[identity]
        path = f"{_BASE}.anchors.{index}.box"
        prose = _anchor_cue(item,shot,crop=crop,focal=identity==primary)
        if item.get("keep",True) and anchor_metrics(item,view):
            prose += "，"+margin_cue(item["box"])
        group = planning_group(view,item)
        if group:
            prose += "；"+hold_cue(group)
        result["details"].append(f"{names[identity]}：{prose}")
        _record(result["trace"],path,original.get("box"),prose,source=source,
                reason="anchor_role_and_box_semantic_band", metrics=anchor_metrics(item,view))
        if group:
            _record(result["trace"],path,group,hold_cue(group),source="visible_hold",
                    precision="conditional",reason="unknown_joint_extent")
        if hard_layout and _box(original.get("box")):
            _hard_literal(result,path,original["box"],f"{names[identity]}的归一化框位为{original['box']}",source,
                          controlled=exact_layout_control)
    if layout.get("safe") and isinstance(layout["safe"],dict):
        safe=layout["safe"]
        sides="、".join(v for k,v in _SIDES.items() if _number(safe.get(k)) and safe[k]>0)
        if sides:
            cue=f"{sides}方留边，必保元素不得侵入"
            result["details"].append(cue)
            _record(result["trace"],f"{_BASE}.safe",authored.get("safe",safe),cue,source=source)
            if hard_layout:
                _hard_literal(result,f"{_BASE}.safe",authored.get("safe",safe),f"精确安全边距：{authored.get('safe',safe)}",source,controlled=exact_layout_control)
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
            _hard_literal(result,path,original["box"],f"{region.get('label','预留区')}的精确框位为{original['box']}",source,controlled=exact_layout_control)
    # Existing typed relation renderer preserves ownership and no-overlap semantics.
    relation_text=format_spatial_relations({**layout,"anchors":[{**a,"label":names[a["id"]]} for a in anchors],"attention":[]})
    if relation_text:
        result["details"].append(relation_text)
        for index, rel in enumerate(authored.get("relations",[])):
            if rel in layout.get("relations",[]):
                _record(result["trace"],f"{_BASE}.relations.{index}",rel,relation_text,source=source)
                if hard_layout and "tolerance" in rel:
                    _hard_literal(result,f"{_BASE}.relations.{index}.tolerance",rel["tolerance"],
                                  f"{names.get(rel.get('a'),'元素')}与{names.get(rel.get('b'),'元素')}的关系容差为{rel['tolerance']}",source,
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
                    if (abs(x1-x2)<1e-9 and abs(cx-x1)<=.025 and min(y1,y2)<=cy<=max(y1,y2)):
                        side="左" if x1<.5 else "右"
                        aligned=f"{names[primary]}轮廓中心靠声明的{side}侧黄金分割线"
                        result["details"].append(aligned)
                        cue += "；"+aligned
                        break
                    if (abs(y1-y2)<1e-9 and abs(cy-y1)<=.025 and min(x1,x2)<=cx<=max(x1,x2)):
                        aligned=f"{names[primary]}轮廓中心靠声明的横向黄金分割线"
                        result["details"].append(aligned)
                        cue += "；"+aligned
                        break
            _record(result["trace"],f"{_BASE}.controls.geometry.{guide_index}",source_guides[guide_index],cue,
                    source=source,reason="authored_construction_only",precision="conditional")
    # Literal claims are separate from soft auto-generated anchors; never
    # derive a claimed percentage from a merely qualitative box.
    if any(full_figure(a) for a in anchors):
        for claim in figure_height_claims(scene):
            if claim.height is not None:
                _hard_literal(result,"goal",claim.height,claim.text,"goal",
                              controlled=exact_layout_control,span=[claim.start,claim.end])
    if actors or not authored.get("anchors"):
        for start, phrase, lo, hi in face_claims(scene):
            # A face anchor describes only hairline-to-chin. A head includes
            # a different outer silhouette; even a structured face region
            # cannot satisfy a head-size claim without its own head geometry.
            role="头部" if phrase.startswith("头部") else "面部"
            targets=[a for a in actors if a.get("role")==role and a.get("keep", True)]
            covered=(exact_layout_control and len(targets)==1
                     and lo-1e-9<=targets[0]["box"][3]<=hi+1e-9)
            _hard_literal(result,"goal",[lo,hi],phrase,"goal",controlled=covered,
                          span=[start,start+len(phrase)], scope=role)
    return result


def _lens_class(mm: float) -> str:
    if mm <= 20:
        return "超广角"
    if mm < 40:
        return "广角"
    if mm <= 60:
        return "标准视角"
    if mm <= 135:
        return "中长焦"
    return "长焦"


def project_optics(scene: dict, *, visible_scene: dict | None = None,
                   exact_camera_control: bool = False) -> dict:
    """Project only optics supported by active physical parameters."""
    result: dict = dict(rows=[],trace=[],required_literals=[])
    view = visible_scene if visible_scene is not None else project_frame(scene)[0]
    fields = _dict(view.get("fields"))
    auth = _dict(scene.get("fields"))
    report = camera_report(fields)
    dof = report["depth_of_field"]
    equivalent=report["focal_length_35mm_eq"]
    claims=goal_claims(scene)
    # Deduplicate only equivalent, same-path focal values. Keep every source
    # witness in trace, not every spelling in the model prompt. A disagreement
    # is a conflict for upstream validation, never silently coalesced.
    lens_phrases: dict[str | float, str] = {}
    for claim in claims:
        if claim.path=="camera.lens_mm":
            phrase=claim.phrase
            if phrase.strip().replace(".", "", 1).isdigit():
                phrase=f"镜头实际焦距{claim.value:g}毫米" if isinstance(claim.value,float) else phrase
            lens_phrases.setdefault(claim.value,phrase)
    for path in ("camera.sensor","camera.lens_mm","camera.aperture","camera.orientation",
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
        elif path=="camera.lens_mm" and _number(exact) and exact>0:
            if equivalent is not None:
                cue=_lens_class(equivalent)+"镜头视角（按有效感光范围）"
            literal=lens_phrases.get(exact, f"镜头实际焦距{exact}毫米")
        elif path=="camera.aperture" and _number(exact) and exact>0:
            cue=("大光圈" if exact<=2.8 else "中等光圈" if exact<=8 else "小光圈")
            literal=f"光圈f/{exact}"
        elif path=="camera.orientation" and report["orientation"]:
            axis=report["orientation"]
            words=[]
            if "pitch_deg" in axis:
                pitch=axis["pitch_deg"]
                words.append("镜头仰拍" if pitch>0 else "镜头俯拍" if pitch<0 else "镜头保持水平")
            if "yaw_deg" in axis:
                yaw=axis["yaw_deg"]
                words.append("镜头朝右转" if yaw>0 else "镜头朝左转" if yaw<0 else "镜头朝正前方")
            if "roll_deg" in axis:
                roll=axis["roll_deg"]
                words.append("画框顺时针倾斜" if roll>0 else "画框逆时针倾斜" if roll<0 else "画框无横滚")
            cue="，".join(words)
            literal=format_camera_field(path,exact)
        elif path=="camera.focus_distance_m" and _number(exact) and exact>0:
            literal=f"对焦距离{exact}米"
        elif path=="camera.circle_of_confusion_mm" and _number(exact) and exact>0:
            literal=f"弥散圈标准{exact}毫米"
        if cue:
            result["rows"].append(dict(path=path,cue=cue))
        _record(result["trace"],"fields."+path+".value",exact,cue,source=source,
                precision="semantic" if cue else "exact_internal",
                reason="known_optical_parameters" if cue else "no_supported_visual_category")
        if path=="camera.sensor" and report["sensor"] and _hard(scene,path,original):
            literal="有效感光范围："+format_camera_field(path,exact)
        hard = _hard(scene,path,original)
        if literal and (hard or (path=="camera.lens_mm" and equivalent is None)):
            _hard_literal(result,"fields."+path+".value",exact,literal,source,controlled=exact_camera_control)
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
        if claim.path=="camera.lens_mm" or (claim.path=="camera.angle" and any(ch.isdigit() for ch in claim.phrase)):
            phrase=lens_phrases[claim.value] if claim.path=="camera.lens_mm" else claim.phrase
            _hard_literal(result,"goal",claim.value,phrase,"goal",controlled=exact_camera_control,
                          span=[claim.start,claim.end], author_phrase=claim.phrase, scope=claim.path)
    return result
