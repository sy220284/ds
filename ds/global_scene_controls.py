"""Opt-in single-frame controls nested in the existing scene/focus/motion fields."""

from __future__ import annotations

from copy import deepcopy
import math
import re
from typing import Any

from .causal_coordination import (
    ACTIONS as _CAUSAL_ACTIONS, KINDS as _CAUSAL_KINDS,
    ACTION_KEYS as _CAUSAL_ACTION_KEYS, ACTION_OPTIONALS as _CAUSAL_ACTION_OPTIONALS,
    HANDS as _CAUSAL_HANDS, HEAD_DIRECTIONS as _CAUSAL_HEAD, MOUTHS as _CAUSAL_MOUTHS,
)

__all__ = [
    "split_scene_controls", "validate_global_scene", "format_global_scene",
    "global_scene_controls_schema", "effective_projection_model", "optical_estimate_blockers", "story_cue_anchor_ids",
]

_ACTIVE = {"specified", "inherited", "variable"}
_SUBJECT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
_SUBJECT_FIELD = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.[a-z][a-z_]*")
_CHAR_FIELD = re.compile(r"character\.[a-z][a-z_]*")
_MAX_ROWS = 32
_MAX_TEXT = 500

_GUIDES = {
    "leading_line": "引导线", "repetition": "重复边界", "convergence": "汇聚方向",
    "horizon": "水平分界", "frame_edge": "画内边框", "ground_contact": "接地点",
}
_MEDIA = {
    "mist": "薄雾", "fog": "雾带", "dry_haze": "干霭", "dust": "悬浮粉尘",
    "smoke": "烟尘", "spray": "悬浮水滴", "water": "水下介质",
}
_STORY_EFFECTS = {"confinement":"封闭与限制", "time_pressure":"时间压力",
                  "isolation":"孤独与隔离", "anticipation":"期待与临近", "confrontation":"对峙与冲突",
                  "nostalgia":"怀旧与回忆", "celebration":"欢庆与释放", "detachment":"疏离与退场",
                  "resilience":"坚韧与继续", "serenity":"安宁与停驻", "mystery":"神秘与未知", "tenderness":"亲近与照拂"}
_STORY_MECHANISMS = {"enclosing":"空间包围", "separating":"边界分隔", "narrowing":"空间收窄",
                     "deadline":"临近明确期限", "waiting":"等待中的压力", "depletion":"可见余量将尽",
                     "distance":"可见距离", "exclusion":"被排除在群组外", "approach":"目标逐渐接近", "readiness":"准备迎接",
                     "opposition":"相对方向或力量", "blocking":"路径或视线阻断", "trace":"旧物或使用痕迹", "keepsake":"保存的纪念物",
                     "gathering":"共同聚集", "release":"向外释放", "turning_away":"离开或转身", "silence":"停止回应",
                     "support":"稳定支点", "continuing":"在疲劳中继续", "openness":"开放空间", "stillness":"安静停驻",
                     "concealment":"部分隐藏", "reveal":"局部揭示", "contact":"轻柔接触", "sharing":"共享物件或光区"}
_STORY_ALLOWED = {"confinement":{"enclosing","separating","narrowing"},
                  "time_pressure":{"deadline","waiting","depletion"},
                  "isolation":{"distance","exclusion"}, "anticipation":{"waiting","approach","readiness"},
                  "confrontation":{"opposition","blocking"}, "nostalgia":{"trace","keepsake"},
                  "celebration":{"gathering","release"}, "detachment":{"distance","turning_away","silence"},
                  "resilience":{"support","continuing"}, "serenity":{"openness","stillness"},
                  "mystery":{"concealment","reveal"}, "tenderness":{"contact","sharing"}}
_LIGHT_EFFECTS = {"volumetric_shafts":"体积光束", "thermal_steam":"热气中的凝结水雾", "projected_caustic":"投射焦散"}
_LIGHT_MEDIA = {**_MEDIA, "condensed_droplets":"凝结小水滴", "glass":"透光玻璃"}
_LIGHT_RELATION = {"front":"顺光", "side":"侧光", "side_back":"侧逆光", "back":"逆光", "top":"顶光"}
# Overlapping bands allow adjacent qualitative descriptions; these are an
# authoring check on the source target axis, not calculated local light rays.
_LIGHT_AZIMUTH_BANDS = {"front":(0,80),"side":(40,140),"side_back":(100,170),"back":(135,180)}
_LIGHT_TOP_MIN_ELEVATION = 45
_DISSIPATION = {"dissipating":"渐稀消散", "steady":"密度基本连续", "collecting":"局部聚拢"}
_BACKGROUND_TONE = {"dark":"暗背景", "mid":"中明度背景", "light":"亮背景"}
_STRENGTH = {"subtle": "轻微", "moderate": "中等", "strong": "明显"}
_DENSITY = {"light": "稀薄", "moderate": "中等密度", "dense": "浓密"}
_EVENT_PHASES = {
    "before": "发生前", "onset": "刚开始", "in_progress": "进行中",
    "resolution": "收束点", "aftermath": "结束后",
}
_PROJECTIONS = {
    "rectilinear": "直线投影", "anamorphic": "变形宽银幕投影",
    "fisheye": "鱼眼投影", "orthographic": "正交投影", "oblique": "斜投影",
}
_DISTORTION = {"none": "不强化畸变", "barrel": "桶形畸变", "pincushion": "枕形畸变"}
_BOKEH = {"round": "圆形虚焦亮斑", "oval": "椭圆虚焦亮斑",
          "cat_eye": "靠画边呈猫眼形", "polygonal": "多边形虚焦亮斑", "smooth": "不强调亮斑轮廓"}
_LEVELS = {"none": "不出现", **_STRENGTH}
_PLANE_MODES = {
    "normal": "普通焦平面", "tilted": "倾斜焦平面",
    "split": "分区焦平面", "curved": "弯曲焦面", "stacked": "多焦面堆栈合成",
}
_DIRECTION = {
    "left_to_right": "由左向右", "right_to_left": "由右向左", "up": "向上", "down": "向下",
    "up_left": "向左上", "up_right": "向右上", "down_left": "向左下", "down_right": "向右下",
    "outward": "向外发散", "inward": "向内收拢", "clockwise": "顺时针", "counterclockwise": "逆时针",
}
_CAMERA_EFFECTS = {
    "locked": "镜头无可见运动痕迹", "pan": "跟拍式相对位移痕迹",
    "translation_trace": "画面平移痕迹", "rotation_trace": "画面转动痕迹",
    "shake_trace": "机身抖动痕迹", "radial_trace": "放射状镜头痕迹",
}
_LOCAL_EFFECTS = {
    "still": "静止外观", "freeze": "动作瞬间清晰定格", "trace": "保留运动痕迹", "blur": "方向性拖影",
}

# kind, requirements and enums are deliberately local to an opt-in envelope;
# existing value keys (including focus.primary) and their owners are untouched.
def _rule(kind: str, *, required: bool = False, enum: dict | None = None) -> dict:
    return {"type":kind,"required":required, **({"enum":list(enum),"labels":dict(enum)} if enum else {})}


def _motion(effects: dict, **extra: dict) -> dict:
    return {**extra, "effect":_rule("enum",required=True,enum=effects),
            "direction":_rule("enum",enum=_DIRECTION),"strength":_rule("enum",enum=_STRENGTH),
            "cue":_rule("string")}


def _shape(keys: dict, *, repeated: bool = False) -> dict:
    return {"type":"array" if repeated else "object", "keys":keys,
            **({"min_items":1,"max_items":_MAX_ROWS} if repeated else {})}


_ELEMENT_ROLES = {"primary":"主落点","support":"支持主意图","context":"环境交代","optional":"弱化的辅助元素"}

_SHAPES = {
    "scene": {
        "story_relations": _shape({
            "effect":_rule("enum",required=True,enum=_STORY_EFFECTS),
            "subject":_rule("subject_id",required=True),
            "cue_anchor":_rule("subject_id",required=True),
            "mechanism":_rule("enum",required=True,enum=_STORY_MECHANISMS),
            "evidence":_rule("string",required=True),
            "reaction":_rule("string",required=True),
            "left_hand_contact":_rule("string"),
            "right_hand_contact":_rule("string"),
            "reaction_gaze_target":_rule("string"),
        }, repeated=True),
        "element_duties": _shape({
            "anchor":_rule("subject_id"),
            "object":_rule("subject_id"),
            "role":_rule("enum",required=True,enum=_ELEMENT_ROLES),
            "reason":_rule("string",required=True),
        }, repeated=True),
        "light_interactions": _shape({
            "effect":_rule("enum",required=True,enum=_LIGHT_EFFECTS),
            "source_light":_rule("subject_id",required=True),
            "medium":_rule("enum",required=True,enum=_LIGHT_MEDIA),
            "medium_region":_rule("string",required=True),
            "receiver":_rule("string",required=True),
            "visible_pattern":_rule("string",required=True),
            "light_relation":_rule("enum",required=True,enum=_LIGHT_RELATION),
            "density":_rule("enum",enum=_DENSITY),
            "emitter":_rule("string"),"direction":_rule("enum",enum=_DIRECTION),
            "density_falloff":_rule("enum",enum=_DISSIPATION),
            "background":_rule("enum",enum=_BACKGROUND_TONE),
        }, repeated=True),
        "spatial_guides": _shape({
            "kind":_rule("enum",required=True,enum=_GUIDES),
            "carrier":_rule("string",required=True),"cue":_rule("string",required=True),
        }, repeated=True),
        "atmospheric_media": _shape({
            "medium":_rule("enum",required=True,enum=_MEDIA),
            "region":_rule("string",required=True),"density":_rule("enum",enum=_DENSITY),"cue":_rule("string"),
        }, repeated=True),
        "event_beat": _shape({
            "event":_rule("string",required=True),
            "phase":_rule("enum",required=True,enum=_EVENT_PHASES),"evidence":_rule("string"),
            "id":_rule("subject_id"),"cue":_rule("string"),"affected":_rule("entity_refs"),
        }),
        "causal_actions": _shape({
            "id":_rule("subject_id",required=True),
            "subject":_rule("subject_id",required=True),
            "kind":_rule("enum",required=True,enum=_CAUSAL_KINDS),
            "event":_rule("subject_id"),
            "action":_rule("enum",required=True,enum=_CAUSAL_ACTIONS),
            "motivation":_rule("string",required=True),
            "hand":_rule("enum",enum=_CAUSAL_HANDS),"target":_rule("string"),
            "head_direction":_rule("enum",enum=_CAUSAL_HEAD),"mouth":_rule("enum",enum=_CAUSAL_MOUTHS),
            "hand_contact":_rule("enum",enum={"free":"明确空手"}),
            "gaze_scope":_rule("enum",enum={"visible":"画内目标","offscreen":"画外目标"}),
        }, repeated=True),
    },
    "focus": {
        "projection": _shape({"model":_rule("enum",required=True,enum=_PROJECTIONS),
                              "squeeze":{**_rule("number"),"min_exclusive":1,"max":4},
                              "views":{**_rule("projection_views"),"items":"{method,parameters}; ds method schema ID", "max_items":32}}),
        "lens_character": _shape({
            "distortion":_rule("enum",enum=_DISTORTION),"bokeh":_rule("enum",enum=_BOKEH),
            "vignetting":_rule("enum",enum=_LEVELS),"flare":_rule("enum",enum=_LEVELS),"cue":_rule("string"),
        }),
        "focal_plane": _shape({
            "mode":_rule("enum",required=True,enum=_PLANE_MODES),"orientation":_rule("string"),
            "zones":_rule("string_array"),"transition":_rule("string"),
        }),
    },
    "motion": {
        "capture": _shape({
            "shutter_seconds": {**_rule("number"), "min_exclusive": 0, "max": 3600},
            "motion_intent": _rule("enum",enum={"freeze":"定格主要动作","motion_blur":"保留有意的运动拖影","still":"静态成像"}),
        }),
        "camera_motion":_shape(_motion(_CAMERA_EFFECTS)),
        "subject_motion":_shape(_motion(_LOCAL_EFFECTS, subject=_rule("subject_id",required=True),
                                       region=_rule("string")),repeated=True),
        "environment_motion":_shape(_motion(_LOCAL_EFFECTS, element=_rule("string",required=True),
                                           region=_rule("string")),repeated=True),
    },
}


def global_scene_controls_schema() -> dict:
    return {
        "version":3,"scope":"visible_single_frame","defaults":None,
        "envelope":"fields.<scene|focus|motion>.value.controls",
        "paths":deepcopy(_SHAPES),
        "boundaries":{
            "scene":"空间线索只描述既有载体与可见作用，不重排锚点、关系或观画顺序；事件阶段只指这一帧。",
            "story_relations":"只表达这一帧的可见线索与人物反应；cue_anchor 绑定同帧锚点。left/right_hand_contact 为 free 或与 blocking 完全一致的接触目标；reaction_gaze_target 必须与已声明的同帧视线一致。",
            "causal_actions":"可选同帧因果声明；event_beat.id 与 cue 成对填写，cue 为 anchor:<id>/object:<id>/subject:<id> 等明确可见引用；affected 可枚举其他受影响可见实体。event_response 的 event 必须匹配 id，parallel_task 不绑定该事件；每项填写 subject/action/motivation 及该动作独有参数。shield_free_hand 需明确 hand_contact=free 或同手已有空手证据；hold/operate/carry 绑定实际物件接触；事件物理目标须绑定 cue/affected。turn_head 绑定方向；look 绑定视线，出画实体可声明 gaze_scope=offscreen；express 绑定唇部可见状态。只核对已有明确声明，未知不推断。",
            "element_duties":"每项引用一个已声明 anchor 或 blocking.objects 物件 ID（不必为简单持物强制新增 layout）；primary/support/context/optional。reason 记录为何保留，不自动增加物件；静态画面不必声明事件。",
            "light_interactions":"光源引用同帧 light.lights 的 ID；light_relation 使用该光源表相对同一受照目标的镜头坐标，不表示介质内另一个参考轴。介质、亮纹及接收面为显式意图，不计算光路。热气的可见部分为凝结水滴。",
            "light_relation_ranges":{"absolute_azimuth_deg":{key:list(band) for key,band in _LIGHT_AZIMUTH_BANDS.items()},
                                     "top_min_elevation_deg":_LIGHT_TOP_MIN_ELEVATION},
            "focus":"投影与镜头观感不替代焦距、感光面、光圈或对焦距离；焦面朝向不是机位朝向。",
            "motion":"分开相机、主体和环境在单帧中的表观痕迹。direction 指画面中的方向，不是机位或对象轨迹。",
            "optics":"明确的非理想投影不使用直线薄透镜估算；倾斜、分区、弯曲焦面或多焦面堆栈只停用普通景深估算。motion.capture 是已声明成像参考，须与 production.capture 一致。",
        },
    }


def split_scene_controls(path: str, value: Any) -> tuple[Any, Any]:
    """Keep the legacy part, separating only the supported controls envelope."""
    if path not in _SHAPES or type(value) is not dict or "controls" not in value:
        return value,None
    base = {key:item for key,item in value.items() if key != "controls"}
    return base or None,value["controls"]


def _text(value: Any) -> bool:
    if type(value) is not str or not value.strip() or len(value) > _MAX_TEXT:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _issue(code: str, path: str, message: str, **details: Any) -> dict:
    return {"severity":"error","code":code,"path":path,"message":message,**details}


def _field_value(fields: dict, path: str) -> Any:
    entry = fields.get(path)
    if type(entry) is dict and type(entry.get("status")) is str and entry["status"] in _ACTIVE:
        return entry.get("value")
    return None


def _valid(rule: dict, value: Any) -> bool:
    match rule["type"]:
        case "string":
            return _text(value)
        case "subject_id":
            return type(value) is str and bool(_SUBJECT_ID.fullmatch(value))
        case "enum":
            return type(value) is str and value in rule["enum"]
        case "number":
            return (type(value) in (int,float) and rule["min_exclusive"] < value <= rule["max"]
                    and (type(value) is int or math.isfinite(value)))
        case "string_array":
            return (type(value) is list and 2 <= len(value) <= 8 and all(_text(item) for item in value)
                    and len({item.strip() for item in value})==len(value))
        case "entity_refs":
            return (type(value) is list and 1 <= len(value) <= 8 and all(_text(item) for item in value)
                    and len(set(value)) == len(value))
        case "projection_views":
            # The complete nested shape, method parameters and cross-record
            # constraints are validated together by resolved_projection_views.
            return True
    raise AssertionError("unsupported scene-control data type")


def _record_issues(name: str, row: Any, definition: dict, path: str) -> list[dict]:
    if type(row) is not dict or not row:
        return [_issue("SCENE_CONTROL_INVALID_RECORD",path,"请填写非空对象。")]
    keys = definition["keys"]
    issues = [
        _issue("SCENE_CONTROL_UNKNOWN_PROPERTY",f"{path}.{key if type(key) is str else '<无效键>'}",
               "此选项没有声明这个属性。")
        for key in sorted(row.keys() - keys.keys(),key=repr)
    ]
    for key, rule in keys.items():
        if key not in row:
            if rule["required"]:
                issues.append(_issue("SCENE_CONTROL_REQUIRED_PROPERTY",f"{path}.{key}","请明确填写此属性。"))
        elif not _valid(rule,row[key]):
            choice = "；请选择 "+"、".join(rule["enum"]) if rule["type"]=="enum" else ""
            issues.append(_issue("SCENE_CONTROL_INVALID_PROPERTY",f"{path}.{key}","属性值不符合已声明选项"+choice+"。"))
    if issues:
        return issues
    if name == "event_beat" and (("id" in row) != ("cue" in row) or ("affected" in row and "id" not in row)):
        issues.append(_issue("SCENE_CONTROL_EVENT_BINDING",path,"结构化因果事件的 id 与可见线索 cue 须同时声明。"))
    if name == "causal_actions":
        keys = {"id","subject","kind","action","motivation"} | _CAUSAL_ACTION_KEYS[row["action"]]
        if row["kind"] == "event_response":
            keys.add("event")
        if not keys <= row.keys() or row.keys() - keys - _CAUSAL_ACTION_OPTIONALS.get(row["action"],set()):
            issues.append(_issue("SCENE_CONTROL_CAUSAL_ACTION",path,"填写当前动作所需的精确参数；事件反应须绑定 event，独立任务不绑定事件。"))
    if name == "element_duties" and ("anchor" in row) == ("object" in row):
        issues.append(_issue("SCENE_CONTROL_ELEMENT_TARGET",path,"职责须且仅须引用一个 anchor 或一个已声明 object。"))
    if name == "story_relations" and row["mechanism"] not in _STORY_ALLOWED[row["effect"]]:
        issues.append(_issue("SCENE_CONTROL_STORY_MECHANISM",path+".mechanism","叙事手法与线索作用不匹配。"))
    if name == "light_interactions":
        effect = row["effect"]
        if effect == "volumetric_shafts" and row["medium"] not in _MEDIA:
            issues.append(_issue("SCENE_CONTROL_MEDIUM_SCOPE",path+".medium","体积光束需选择有散射作用的已声明介质。"))
        if effect == "thermal_steam":
            if row["medium"] != "condensed_droplets":
                issues.append(_issue("SCENE_CONTROL_MEDIUM_SCOPE",path+".medium","可见热气使用凝结小水滴。"))
            for key in ("emitter","direction","density_falloff","background"):
                if key not in row:
                    issues.append(_issue("SCENE_CONTROL_REQUIRED_PROPERTY",path+"."+key,"热气须明确来源、表观方向、消散和衬底。"))
        elif any(key in row for key in ("emitter","density_falloff")):
            issues.append(_issue("SCENE_CONTROL_EFFECT_SCOPE",path,"热源与消散项仅用于热气。"))
        if effect == "projected_caustic":
            if row["medium"] not in {"glass","water"}:
                issues.append(_issue("SCENE_CONTROL_MEDIUM_SCOPE",path+".medium","投射焦散需选择玻璃或水作为透光介质。"))
            if "density" in row:
                issues.append(_issue("SCENE_CONTROL_EFFECT_SCOPE",path+".density","此处的焦散不用空气粒子密度表示。"))
            if row["receiver"].strip() == row["medium_region"].strip():
                issues.append(_issue("SCENE_CONTROL_RECEIVER_SCOPE",path+".receiver","投射焦散须明确区别透光介质与接收亮纹的表面。"))
    if name == "projection" and "squeeze" in row and row["model"] != "anamorphic":
        issues.append(_issue("SCENE_CONTROL_SQUEEZE_SCOPE",path+".squeeze","只有变形宽银幕投影可声明压缩倍率。"))
    if name == "projection" and "views" in row:
        from .methods import MethodError
        from .spatial_perception import resolved_projection_views
        try:
            resolved_projection_views(row)
        except MethodError as exc:
            issues.append(_issue(exc.code,"fields.focus.value."+exc.parameter.removeprefix("focus."),str(exc)))
    if name == "focal_plane":
        if "zones" in row and row["mode"] != "split":
            issues.append(_issue("SCENE_CONTROL_FOCAL_ZONES_SCOPE",path+".zones","多区焦面只用于明确选择的分区焦面。"))
    if name.endswith("_motion") and row["effect"] in {"locked","still"}:
        for key in ("direction","strength"):
            if key in row:
                issues.append(_issue("SCENE_CONTROL_STILL_MOTION_DETAIL",path+"."+key,
                                     "无运动痕迹的状态没有拖影方向或强度。"))
    return issues


def _scope(name: str, row: dict) -> tuple[str, ...] | None:
    match name:
        case "story_relations":
            return row["effect"], row["subject"], row["cue_anchor"]
        case "causal_actions":
            return (row["id"],)
        case "element_duties":
            return ("anchor",row["anchor"]) if "anchor" in row else ("object",row["object"])
        case "light_interactions":
            return row["effect"], row["source_light"], row["medium_region"].strip(), row["receiver"].strip()
        case "atmospheric_media":
            return row["medium"],row["region"].strip()
        case "subject_motion":
            return row["subject"],row.get("region","").strip()
        case "environment_motion":
            return row["element"].strip(),row.get("region","").strip()
    return None


def _option_issues(name: str, value: Any, definition: dict, path: str,
                   subject_ids: set[str] | None = None) -> list[dict]:
    if definition["type"]=="object":
        return _record_issues(name,value,definition,path)
    if type(value) is not list or not 1 <= len(value) <= _MAX_ROWS:
        return [_issue("SCENE_CONTROL_INVALID_LIST",path,f"需要 1 至 {_MAX_ROWS} 项。")]
    issues = []
    scopes: set[tuple[str, ...]] = set()
    for index,row in enumerate(value):
        entry = f"{path}.{index}"
        malformed = _record_issues(name,row,definition,entry)
        if malformed:
            issues.extend(malformed)
            continue
        if scope := _scope(name,row):
            if scope in scopes:
                issues.append(_issue("SCENE_CONTROL_DUPLICATE_SCOPE",entry,"同一区域的同一控制只填写一次。"))
            scopes.add(scope)
        if name in {"subject_motion","story_relations","causal_actions"} and subject_ids is not None and row["subject"] not in subject_ids:
            issues.append(_issue("SCENE_CONTROL_UNKNOWN_SUBJECT",entry+".subject",
                                 "此控制须绑定已声明的人物。",subject=row["subject"]))
    return issues


def _control_issues(path: str, controls: Any, subject_ids: set[str] | None = None) -> list[dict]:
    root = f"fields.{path}.value.controls"
    if type(controls) is not dict or not controls:
        return [_issue("SCENE_CONTROL_INVALID",root,"controls 须为非空对象。")]
    rules = _SHAPES[path]
    issues = [
        _issue("SCENE_CONTROL_UNKNOWN",f"{root}.{key if type(key) is str else '<无效键>'}","此字段没有声明这个控制。")
        for key in sorted(controls.keys() - rules.keys(),key=repr)
    ]
    for key,definition in rules.items():
        if key in controls:
            issues.extend(_option_issues(key,controls[key],definition,f"{root}.{key}",subject_ids))
    return issues


def _declared(fields: dict) -> set[str]:
    ids = {m[1] for key in fields if type(key) is str and (m := _SUBJECT_FIELD.fullmatch(key))}
    if any(type(key) is str and _CHAR_FIELD.fullmatch(key) for key in fields):
        ids.add("main")
    return ids


def _light_relation_conflicts(relation: Any, source: dict) -> bool:
    if type(relation) is not str or relation not in _LIGHT_RELATION:
        return False
    azimuth, elevation = source.get("azimuth_deg"), source.get("elevation_deg")
    if (type(azimuth) not in (int,float) or type(elevation) not in (int,float)
            or not -180 <= azimuth <= 180 or not -90 <= elevation <= 90):
        return False  # Angle syntax and angle-less practical lights belong to light validation.
    if relation == "top":
        return elevation < _LIGHT_TOP_MIN_ELEVATION
    if abs(elevation) == 90:
        return True  # At the poles azimuth does not define a horizontal light relation.
    low, high = _LIGHT_AZIMUTH_BANDS[relation]
    return not low <= abs(azimuth) <= high


def story_cue_anchor_ids(fields: Any, *, objects: Any = None) -> set[str]:
    """Active story / causal evidence; whole-scene callers pass declared objects."""
    value = _field_value(fields,"scene") if type(fields) is dict else None
    controls = value.get("controls") if type(value) is dict else None
    if type(controls) is not dict:
        return set()
    rows = controls.get("story_relations")
    shape = _SHAPES["scene"]["story_relations"]
    protected = {row["cue_anchor"] for row in rows if not _record_issues("story_relations",row,shape,"")} if (
        type(rows) is list and 1 <= len(rows) <= _MAX_ROWS) else set()
    refs = []
    event = controls.get("event_beat")
    if type(event) is dict and not _record_issues("event_beat",event,_SHAPES["scene"]["event_beat"],"") and "cue" in event:
        refs.extend([event["cue"], *event.get("affected",[])])
    actions = controls.get("causal_actions")
    if type(actions) is list and 1 <= len(actions) <= _MAX_ROWS:
        from .causal_coordination import HAND_ACTIONS
        refs.extend(row["target"] for row in actions
                    if not _record_issues("causal_actions",row,_SHAPES["scene"]["causal_actions"],"")
                    and row["action"] in HAND_ACTIONS)
    if not refs:
        return protected
    layout = _field_value(fields,"layout")
    anchor_rows = layout.get("anchors") if type(layout) is dict else None
    anchors = {row["id"]:row for row in anchor_rows if type(row) is dict
               and type(row.get("id")) is str and type(row.get("label")) is str} if type(anchor_rows) is list else {}
    raw = layout.get("controls") if type(layout) is dict else None
    from .global_layout_controls import _bindings
    from .causal_coordination import _entity_anchors
    bindings = _bindings(anchors,raw if type(raw) is dict else {})
    for ref in refs:
        # Use the same resolver as causal coordination: explicit binding,
        # exact unbound ID or unique declared object label, never prose.
        protected.update(_entity_anchors(ref,anchors,bindings,objects if isinstance(objects,dict) else {}))
    return protected


def still_motion_conflicts(fields: dict, *, production_still: bool = False) -> list[dict]:
    """One explicit still/trace contract across both capture entry points."""
    motion = _field_value(fields, "motion")
    controls = motion.get("controls") if type(motion) is dict else None
    if type(controls) is not dict:
        return []
    capture = controls.get("capture")
    local_still = type(capture) is dict and capture.get("motion_intent") == "still"
    # The local validator owns this diagnosis when both scopes say still.
    if production_still and local_still or not production_still and not local_still:
        return []
    rows = []
    for key in ("camera_motion", "subject_motion", "environment_motion"):
        value = controls.get(key)
        rows.extend([value] if type(value) is dict else value if type(value) is list else [])
    trace_effects = (set(_CAMERA_EFFECTS) - {"locked"}) | (set(_LOCAL_EFFECTS) - {"still", "freeze"})
    if any(type(row) is dict and isinstance(row.get("effect"), str) and row["effect"] in trace_effects for row in rows):
        path = "production.capture.motion_intent" if production_still else "fields.motion.value.controls.capture.motion_intent"
        return [_issue("SCENE_CONTROL_MOTION_CONFLICT", path,
                       "静态成像与同帧明确要求的运动痕迹冲突；请选择定格主体或有意拖影。")]
    return []


def validate_global_scene(fields: dict, subject_ids: set[str] | None = None) -> list[dict]:
    """Validate active opt-in envelopes only; honor the compiler's declared subject set."""
    if type(fields) is not dict:
        return []
    ids = _declared(fields) if subject_ids is None else set(subject_ids)
    issues = [issue for path in _SHAPES
              if type(value := _field_value(fields,path)) is dict and "controls" in value
              for issue in _control_issues(path,value["controls"],ids)]
    issues.extend(still_motion_conflicts(fields))
    scene = _field_value(fields,"scene")
    controls = scene.get("controls") if type(scene) is dict else None
    rows = controls.get("light_interactions") if type(controls) is dict else None
    light = _field_value(fields,"light")
    lights = light.get("lights") if type(light) is dict else None
    sources = {row["id"]:row for row in lights if type(row) is dict and type(row.get("id")) is str} if type(lights) is list else {}
    if type(rows) is list:
        for index,row in enumerate(rows):
            if type(row) is not dict or type(row.get("source_light")) is not str:
                continue
            at = f"fields.scene.value.controls.light_interactions.{index}"
            source = sources.get(row["source_light"])
            if source is None:
                issues.append(_issue("SCENE_CONTROL_UNKNOWN_LIGHT",at+".source_light","光路须引用同帧已声明的光源 ID。"))
            elif _light_relation_conflicts(row.get("light_relation"),source):
                issues.append(_issue("SCENE_CONTROL_LIGHT_RELATION_CONFLICT",at+".light_relation",
                                     "光路方向与同一光源相对其受照目标的已声明角度冲突。",source_light=row["source_light"]))
    stories = controls.get("story_relations") if type(controls) is dict else None
    layout = _field_value(fields,"layout")
    anchor_rows = layout.get("anchors") if type(layout) is dict else None
    if type(stories) is list:
        # The scene and layout validators share exact binding semantics, including
        # the distinction between a direct object and its reflection.
        from .global_layout_controls import _bindings, _framing_anchors

        anchors = {row["id"]:row for row in anchor_rows if type(row) is dict and type(row.get("id")) is str} if type(anchor_rows) is list else {}
        layout_controls = layout.get("controls") if type(layout) is dict else None
        bindings = _bindings(anchors,layout_controls if type(layout_controls) is dict else {})
        _, excluded = _framing_anchors(fields,anchors,bindings)
        for index,row in enumerate(stories):
            if type(row) is not dict or type(row.get("cue_anchor")) is not str:
                continue
            at = f"fields.scene.value.controls.story_relations.{index}.cue_anchor"
            if row["cue_anchor"] not in anchors:
                issues.append(_issue("SCENE_CONTROL_UNKNOWN_STORY_ANCHOR",at,"叙事线索须绑定同帧已声明的布局锚点。"))
            if row["cue_anchor"] in excluded:
                issues.append(_issue("SCENE_CONTROL_HIDDEN_STORY_CUE",at,"叙事线索不能同时要求排除在画外。"))
    return issues


def _scene_lines(controls: dict, fields: dict | None = None, object_labels: dict | None = None) -> list[str]:
    lines = []
    from .lighting import light_source_labels
    rig = _field_value(fields, "light") if isinstance(fields, dict) else None
    names = light_source_labels(rig)
    for row in controls.get("light_interactions",[]):
        source = names.get(row["source_light"], row["source_light"])
        parts = [f"{_LIGHT_EFFECTS[row['effect']]}：光源 {source}（{_LIGHT_RELATION[row['light_relation']]}）",
                 f"穿过{row['medium_region']}的{_LIGHT_MEDIA[row['medium']]}",
                 f"接收区域：{row['receiver']}",f"可见形态：{row['visible_pattern']}"]
        for key,label,choices in (("density","介质密度",_DENSITY),("direction","画面方向",_DIRECTION),
                                  ("density_falloff","密度变化",_DISSIPATION),("background","衬底",_BACKGROUND_TONE)):
            if key in row:
                parts.append(label+"："+choices[row[key]])
        if "emitter" in row:
            parts.append("热气来源："+row["emitter"])
        lines.append("；".join(parts))
    layout = _field_value(fields,"layout") if type(fields) is dict else None
    anchor_rows = layout.get("anchors") if type(layout) is dict else None
    labels = {row["id"]:row["label"] for row in anchor_rows
              if type(row) is dict and _text(row.get("id")) and _text(row.get("label"))} if type(anchor_rows) is list else {}
    for row in controls.get("story_relations",[]):
        cue = labels.get(row["cue_anchor"],row["cue_anchor"])
        lines.append(f"单帧叙事（{_STORY_EFFECTS[row['effect']]}｜{_STORY_MECHANISMS[row['mechanism']]}）："
                     f"线索 {cue}呈现{row['evidence']}；主体 {row['subject']} 的可见反应：{row['reaction']}" +
                     "".join(f"；{label}手未持物" for side,label in (("left","左"),("right","右"))
                             if row.get(side+"_hand_contact") == "free"))
    for row in controls.get("element_duties", []):
        # The reason explains the editorial choice in the source, not a new
        # object for the renderer to invent.
        if "anchor" in row:
            label = labels.get(row["anchor"], row["anchor"])
        else:
            label = (object_labels or {}).get(row["object"])
            if not label:
                continue  # The standalone fields-only formatter has no blocking inventory.
        direction = {"primary":"保持第一视觉落点","support":"清晰承接主落点，不抢主角",
                     "context":"只交代环境，不制造竞争焦点","optional":"弱化，不另设视觉中心"}[row["role"]]
        lines.append(f"{label}：{direction}")
    for row in controls.get("spatial_guides",[]):
        lines.append(f"空间导向（{_GUIDES[row['kind']]}｜{row['carrier']}）：{row['cue']}")
    for row in controls.get("atmospheric_media",[]):
        fragments = [f"空气介质（{row['region']}）：{_MEDIA[row['medium']]}"]
        if "density" in row:
            fragments.append(_DENSITY[row["density"]])
        if "cue" in row:
            fragments.append(row["cue"])
        lines.append("，".join(fragments))
    row = controls.get("event_beat")
    if row:
        evidence = f"；可见线索：{row['evidence']}" if "evidence" in row else ""
        lines.append(f"本帧事件：{row['event']}（{_EVENT_PHASES[row['phase']]}）{evidence}")
    from .causal_coordination import format_causal_actions
    from .global_layout_controls import _bindings
    layout_controls = layout.get("controls") if isinstance(layout,dict) else None
    anchors = {row["id"]:row for row in anchor_rows if isinstance(row,dict) and isinstance(row.get("id"),str) and row["id"] in labels} if isinstance(anchor_rows,list) else {}
    entity_labels = {ref:labels[key] for key,ref in _bindings(anchors, layout_controls if isinstance(layout_controls,dict) else {}).items()}
    lines.extend(format_causal_actions(controls, labels, object_labels or {}, entity_labels))
    return lines


def _focus_lines(controls: dict) -> list[str]:
    lines = []
    row = controls.get("projection")
    if row:
        squeeze = f"，压缩倍率 {row['squeeze']:g}×" if "squeeze" in row else ""
        lines.append(f"投影：{_PROJECTIONS[row['model']]}{squeeze}")
        if "views" in row:
            from .spatial_perception import resolved_projection_views
            lines.extend(item['instruction'] for item in resolved_projection_views(row))
    row = controls.get("lens_character")
    if row:
        pieces = []
        for key,label,choices in (("distortion","畸变",_DISTORTION),("bokeh","虚焦亮斑",_BOKEH),
                                  ("vignetting","暗角",_LEVELS),("flare","眩光",_LEVELS)):
            if key in row:
                pieces.append(f"{label}：{choices[row[key]]}")
        if "cue" in row:
            pieces.append(row["cue"])
        lines.append("镜头观感："+"；".join(pieces))
    row = controls.get("focal_plane")
    if row:
        pieces = [_PLANE_MODES[row["mode"]]]
        if "orientation" in row:
            pieces.append(f"焦面走向：{row['orientation']}")
        if "zones" in row:
            pieces.append("各区："+ "、".join(row["zones"]))
        if "transition" in row:
            pieces.append(f"过渡：{row['transition']}")
        lines.append("焦平面：" + "；".join(pieces))
    return lines


def _motion_text(row: dict, effects: dict) -> str:
    parts = [effects[row["effect"]]]
    if "region" in row:
        parts.append(f"区域：{row['region']}")
    if "direction" in row:
        parts.append(f"画面痕迹方向：{_DIRECTION[row['direction']]}")
    if "strength" in row:
        parts.append(f"强度：{_STRENGTH[row['strength']]}")
    if "cue" in row:
        parts.append(row["cue"])
    return "；".join(parts)


def _motion_lines(controls: dict) -> list[str]:
    lines = []
    row = controls.get("capture")
    if row:
        from .production import describe_capture_values
        lines.append("成像参考：" + "；".join(describe_capture_values(row)))
    row = controls.get("camera_motion")
    if row:
        lines.append("镜头动感："+_motion_text(row,_CAMERA_EFFECTS))
    for row in controls.get("subject_motion",[]):
        lines.append(f"主体 {row['subject']} 的运动痕迹："+_motion_text(row,_LOCAL_EFFECTS))
    for row in controls.get("environment_motion",[]):
        lines.append(f"环境运动（{row['element']}）："+_motion_text(row,_LOCAL_EFFECTS))
    return lines


def format_global_scene(path: str, original_value: Any, fields: dict | None = None, *, object_labels: dict | None = None) -> list[str]:
    """Render only the opt-in lines; callers render the separated legacy part."""
    _,controls = split_scene_controls(path,original_value)
    if controls is None or _control_issues(path,controls):
        return []
    if path == "scene":
        return _scene_lines(controls,fields,object_labels)
    return {"focus":_focus_lines,"motion":_motion_lines}[path](controls)


def effective_projection_model(fields: dict) -> str | None:
    """The active validated frame projection, not provenance or prose."""
    value = _field_value(fields, "focus") if type(fields) is dict else None
    _, controls = split_scene_controls("focus", value)
    if isinstance(controls, dict) and "projection" in controls:
        projection = controls["projection"]
        spec = _SHAPES["focus"]["projection"]
        return projection["model"] if not _record_issues("projection", projection, spec, "projection") else None
    from .composition_plan import validated_plan_projection_model
    return validated_plan_projection_model(fields)


def optical_estimate_blockers(fields: dict) -> dict[str, str]:
    """Return only estimates unsupported by the author's explicit optical model."""
    value = _field_value(fields,"focus") if type(fields) is dict else None
    _,controls = split_scene_controls("focus",value)
    if type(controls) is not dict:
        controls = {}
    result = {}
    model = effective_projection_model(fields)
    if model and model != "rectilinear":
        reason = f"明确使用{_PROJECTIONS[model]}，不套用理想直线投影薄透镜估算。"
        result.update(field_of_view=reason,depth_of_field=reason)
    plane = controls.get("focal_plane")
    spec = _SHAPES["focus"]["focal_plane"]
    if plane and not _record_issues("focal_plane",plane,spec,"focal_plane") and plane["mode"]!="normal":
        result.setdefault("depth_of_field",f"明确使用{_PLANE_MODES[plane['mode']]}，不套用普通焦平面的景深范围。")
    return result
