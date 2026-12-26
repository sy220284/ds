"""Explicit one-frame depth focus and over-shoulder composition, without media IO."""
from __future__ import annotations
from copy import deepcopy
from math import isfinite
import re
from typing import Any
from .compiler import compile_scene
from .validation.scene_validation import validate_scene
from .render.render_service import prepare_render_prompt
from .workflow import WorkflowError, diff_scenes

_ACTIVE = {"specified", "inherited", "variable"}
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_ACTOR = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.[^.]+\Z")
_FOCUS, _OTS = "depth-focus", "over-shoulder"
_RECIPES = {
    _FOCUS: {"title":"前景道具／后景人物单帧焦点", "parameters":{
        "actor":"既有人物ID", "prop":"既有prop物件ID", "prop_anchor":"已绑定道具的foreground锚点ID",
        "actor_anchor":"已绑定人物的background锚点ID", "target":["prop","actor"],
        "focus_distance_m?":"作者显式填写的正数对焦距离（米）"},
        "replaceable":["focus.description","focus.controls.focal_plane","camera.focus_distance_m"],
        "checks":["指定目标清晰，另一深度目标柔化但仍可辨；物件人物位置与裁切不变。",
                  "身份、衣着、神情、视线、镜头与布光仍是原设定。",
                  "查看成图确认实际清晰度；二维前后层不证明真实距离或光学景深。"]},
    _OTS: {"title":"明确前肩归属的单幅过肩构图", "parameters":{
        "near":"前景肩背所属人物ID", "far":"可见面部所属另一人物ID", "shoulder_edge":["left","right"]},
        "requires":["两位既有人物与可读cast.label", "各自appearance、clothing、pose.position与互指gaze.target",
                    "各自clothing_detail对象：shoulders必填、collar可选，仅肩领局部衣料描述"],
        "replaceable":["composition","framing","layout","camera.angle","focus.description","focus.controls.focal_plane"],
        "checks":["仅前景人物的肩背入边，另一人的面部清晰可见；没有第三人或近侧多长出的正脸。",
                  "肩背衣料和远侧肩领来自各自clothing_detail，不能交换角色服装或将整身衣裙鞋送入局部画面。",
                  "人物原站位、衣着、身份、目光对象和道具归属保留；肩背不遮住主脸。",
                  "归一化框是作者的二维构图意图；实际空间和目光仍需成图复核。"]},
}

def list_frame_recipes() -> list[dict]:
    return [{"id":key,"title":row["title"],"scope":"single_frame"} for key,row in sorted(_RECIPES.items())]

def get_frame_recipe(identity: str) -> dict:
    if not isinstance(identity,str) or identity not in _RECIPES:
        _fail("unknown","从 frame-recipe list 选择手法。","recipe")
    return deepcopy({"id":identity,**_RECIPES[identity],"scope":"single_frame","actual_image":"not_inspected"})

def _fail(code: str, message: str, path: str) -> None:
    raise WorkflowError("frame_recipe_"+code,message,path)


def _text(value: Any) -> bool:
    return type(value) is str and bool(value.strip()) and len(value)<=600


def _value(scene: dict,path: str) -> Any:
    row=scene["fields"].get(path,{})
    return row.get("value") if row.get("status") in _ACTIVE else None


def _check(scene: Any, *, strict: bool=False) -> None:
    result=validate_scene(scene,strict=strict)
    if not result["ok"]:
        issues=[i for i in result["issues"] if i["severity"]=="error"]
        raise WorkflowError("frame_recipe_invalid_scene",issues[0]["message"],issues[0]["path"],details={"issues":issues})


def _actors(scene: dict, expected: list[str]) -> dict[str,str]:
    subjects={m[1] for path in scene["fields"] if (m:=_ACTOR.fullmatch(path))}
    if any(path.startswith("character.") for path in scene["fields"]):
        _fail("binding","配方用显式 subjects ID；请先将旧 character 别名迁入 subjects。","fields")
    if len(set(expected))!=len(expected) or subjects!=set(expected):
        _fail("actor_count","必须明确绑定配方要求的全部既有人物，不能新增、删减或重复绑定。","params")
    cast=scene.get("production",{}).get("cast",{})
    names={}
    for actor in expected:
        label=cast.get(actor,{}).get("label")
        if not _text(label) or label.startswith(("subject:","object:")):
            _fail("binding","请在既有人物档案填写可读且不同的 label。",f"production.cast.{actor}.label")
        for axis in ("appearance","clothing"):
            if _value(scene,f"subjects.{actor}.{axis}") is None:
                _fail("binding","先填写既有人物的外貌与衣着；配方不发明身份。",f"subjects.{actor}.{axis}")
        names[actor]=label.strip()
    if len(set(names.values()))!=len(names):
        _fail("binding","人物称呼必须不同，才能明确肩背和面部归属。","production.cast")
    delivery=scene.get("production",{}).get("delivery")
    if delivery is not None and (delivery.get("count")!=1 or delivery.get("independent") is not True):
        _fail("delivery","底稿交付须为一张独立画面。","production.delivery")
    return names


def _merge_focus(old: Any, new: dict, path: str, allowed: set, used: set) -> Any:
    if old==new:
        return deepcopy(old)
    if old is None:
        return deepcopy(new)
    if path in allowed:
        used.add(path)
        return deepcopy(new)
    if isinstance(old,dict) and isinstance(new,dict):
        out=deepcopy(old)
        for key,value in new.items():
            out[key]=_merge_focus(old.get(key),value,path+"."+key,allowed,used)
        return out
    _fail("conflict","该已填写项目与配方冲突；复核后用精确 --replace 路径授权替换。",path)


def _apply(base: dict, updates: dict, replace: set, used: set) -> dict:
    result=deepcopy(base)
    fixed=base.get("coherence",{}).get("fixed",{})
    for path,new in updates.items():
        record=base["fields"].get(path)
        if record and record["status"]=="not_applicable":
            _fail("not_applicable","该字段已明确不适用；先复核适用性。",path)
        old=record.get("value") if record and record["status"] in _ACTIVE else None
        if old==new:
            continue
        if (record and record.get("locked")) or path in fixed:
            _fail("locked","配方不解锁字段；请另起允许此变化的底稿。",path)
        if path=="focus":
            if isinstance(old,dict) and set(old)-{"description","controls"}:
                _fail("focus_scope","旧focus含未归类的主辅焦点键；先整理为description或已定义controls后再应用。",path)
            old={"description":old} if isinstance(old,str) else old
            value=_merge_focus(old,new,path,replace,used)
        elif old is not None:
            if path not in replace:
                _fail("conflict","该字段已有作者内容；复核后使用 --replace 精确字段名。",path)
            used.add(path);value=deepcopy(new)
        else:
            value=deepcopy(new)
        result["fields"][path]={**(deepcopy(record) if record else {}),"status":"specified","value":value}
        result["fields"][path].pop("source",None)
    return result


def _params(identity: str, params: Any) -> dict:
    required={"actor","prop","prop_anchor","actor_anchor","target"} if identity==_FOCUS else {"near","far","shoulder_edge"}
    optional={"focus_distance_m"} if identity==_FOCUS else set()
    if type(params) is not dict or required-params.keys() or params.keys()-required-optional:
        _fail("parameters","按 frame-recipe show 填写必选参数，不加入未登记项。","params")
    for key in required:
        value=params[key]
        choices={"target":{"prop","actor"},"shoulder_edge":{"left","right"}}
        valid=(isinstance(value,str) and value in choices[key]) if key in choices else (isinstance(value,str) and _ID.fullmatch(value))
        if not valid:_fail("parameters","ID或选项无效。","params."+key)
    if "focus_distance_m" in params:
        value=params["focus_distance_m"]
        if type(value) not in (int,float) or not isfinite(value) or value<=0:
            _fail("parameters","对焦距离须是作者填写的正数米值。","params.focus_distance_m")
    return deepcopy(params)


def _depth_focus(scene: dict,p: dict,names: dict) -> tuple[dict,dict]:
    _check(scene,strict=True)
    layout=_value(scene,"layout")
    if not isinstance(layout,dict):
        _fail("depth","先声明前景道具与后景人物布局，手法不会移动人物物件。","layout")
    framing=_value(scene,"framing")
    framing=framing if isinstance(framing,dict) else {}
    visibility=framing.get("subject_visibility",{})
    if isinstance(visibility,dict) and isinstance(visibility.get(p["actor"]),dict) and visibility[p["actor"]].get("mode")=="offscreen":
        _fail("visibility","后景人物已出画，不能同时作为可见焦点。","framing.subject_visibility")
    excluded=set(framing.get("excluded",[]))
    if excluded & {"subject:"+p["actor"],"object:"+p["prop"],"anchor:"+p["actor_anchor"],"anchor:"+p["prop_anchor"],p["actor_anchor"],p["prop_anchor"]}:
        _fail("visibility","目标已明确不入画。","framing.excluded")
    anchors={row["id"]:row for row in layout.get("anchors",[])}
    bindings={key:"subject:"+row["subject"] for key,row in anchors.items() if "subject" in row}
    bindings.update(layout.get("controls",{}).get("bindings",{}))
    for key,binding,layer in (("prop_anchor","object:"+p["prop"],"foreground"),("actor_anchor","subject:"+p["actor"],"background")):
        anchor=anchors.get(p[key])
        if not anchor or bindings.get(p[key])!=binding or anchor.get("layer")!=layer:
            _fail("depth","分别绑定现有前景道具和后景人物，明确处于不同层。","params."+key)
    objects=scene.get("production",{}).get("blocking",{}).get("objects",{})
    prop=objects.get(p["prop"],{})
    if prop.get("kind")!="prop" or not _text(prop.get("label")):
        _fail("binding","先在 production.blocking.objects 声明有名称的prop物件。","params.prop")
    if _value(scene,"camera.focus_distance_m") is not None and "focus_distance_m" not in p:
        _fail("distance","底稿已有实际对焦距离；请为选择的目标明确填写，不把旧值自动移给新目标。","params.focus_distance_m")
    near,far=prop["label"],names[p["actor"]]
    sharp,soft=(near,far) if p["target"]=="prop" else (far,near)
    update={"focus":{"description":f"{sharp}清晰，{soft}柔化但仍可辨；保留既有机位、人物与道具位置。",
                     "controls":{"focal_plane":{"mode":"normal"}}}}
    if "focus_distance_m" in p:update["camera.focus_distance_m"]=p["focus_distance_m"]
    target={"binding":"object:"+p["prop"] if p["target"]=="prop" else "subject:"+p["actor"],
            "label":sharp,"depth":"foreground" if p["target"]=="prop" else "background"}
    return update,{"focus_target":target}


def _over_shoulder(scene: dict,p: dict,names: dict) -> tuple[dict,dict]:
    actors=[p["near"],p["far"]]
    positions={}
    for index,actor in enumerate(actors):
        pose=_value(scene,f"subjects.{actor}.pose")
        if not isinstance(pose,dict) or not _text(pose.get("position")):
            _fail("position","先将人物现有站位写入 pose.position；手法不移动人物。",f"subjects.{actor}.pose.position")
        positions[actor]=pose["position"]
        gaze=_value(scene,f"subjects.{actor}.gaze")
        if not isinstance(gaze,dict) or gaze.get("target") not in (actors[1-index],"subject:"+actors[1-index]):
            _fail("gaze","请先确认两人视线互指；手法不替换现有注视目标。",f"subjects.{actor}.gaze")
        if set(gaze)&{"direction","eye_direction","head_direction"}:
            _fail("gaze","换机位前先复核单机位头眼方向。",f"subjects.{actor}.gaze")
        local=_value(scene,f"subjects.{actor}.clothing_detail")
        if (not isinstance(local,dict) or set(local)-{"shoulders","collar"} or
            not _text(local.get("shoulders")) or any(not _text(value) for value in local.values())):
            _fail("wardrobe_scope","先补该人物的clothing_detail对象：shoulders必填、collar可选；只写既有肩领衣料，不放鞋裙或整身服设。",f"subjects.{actor}.clothing_detail")
        blocking=scene.get("production",{}).get("blocking",{}).get("actors",{}).get(actor,{})
        if set(blocking.get("gaze",{}))&{"eye_direction","head_direction"}:
            _fail("gaze","先复核动作调度中的单机位头眼方向。",f"production.blocking.actors.{actor}.gaze")
    for key in ("camera.orientation","camera.distance","camera.focus_distance_m"):
        if _value(scene,key) is not None:_fail("camera","精确机位或距离需先复核，不能自动移给新视点。",key)
    if any(row.get("role") in {"camera","composition"} for row in scene.get("refs",[])):
        _fail("reference","固定摄影或构图参考需要先独立复核。","refs")
    if any(set(row.get("parts",[]))&{"camera","framing","composition"} for row in scene.get("production",{}).get("reference_bindings",[])):
        _fail("reference","先复核绑定的固定机位或构图参考。","production.reference_bindings")
    near,far=p["near"],p["far"]
    left=p["shoulder_edge"]=="left"
    shoulder=[.02 if left else .68,.52,.30,.45]
    face=[.53 if left else .15,.18,.32,.45]
    edge="左" if left else "右"
    return {
        "composition":{"description":f"{names[near]}保持在{positions[near]}，{names[far]}保持在{positions[far]}。{names[near]}的肩背从画面{edge}缘进入，{names[far]}面部位于对侧；人物原站位、衣着、目光对象及道具归属保留。"},
        "framing":{"description":f"单幅过肩近景，仅{names[near]}肩背入前景，{names[far]}面部与肩领可见。",
                   "visible":["anchor:frame-near-shoulder","anchor:frame-far-face"],
                   "subject_visibility":{near:{"mode":"partial","parts":["shoulders"],"include_fields":["clothing_detail"]},
                                         far:{"mode":"partial","parts":["face","shoulders","hair"],"include_fields":["appearance","clothing_detail"]}}},
        "camera.angle":{"description":f"从{names[near]}肩背后方朝{names[far]}取景。"},
        "focus":{"description":f"{names[far]}的可见面部清晰，{names[near]}的前景肩背轻度柔化。","controls":{"focal_plane":{"mode":"normal"}}},
        "layout":{"anchors":[
            {"id":"frame-near-shoulder","label":names[near]+"的肩背","role":"肩背前景","subject":near,"box":shoulder,"layer":"foreground","keep":True},
            {"id":"frame-far-face","label":names[far]+"的可见面部","role":"面部焦点","subject":far,"box":face,"layer":"midground","keep":True}],
            "attention":["frame-far-face","frame-near-shoulder"],"controls":{
                "bindings":{"frame-near-shoulder":"subject:"+near,"frame-far-face":"subject:"+far},
                "outline_clearance":[{"a":"frame-near-shoulder","b":"frame-far-face","min_gap":.03}]}}},{}


def plan_frame_recipe(scene: Any, identity: str, supplied: Any, replace: tuple|list=()) -> dict:
    recipe=get_frame_recipe(identity)
    params=_params(identity,supplied)
    if (type(replace) not in (tuple,list) or any(type(x) is not str or x not in recipe["replaceable"] for x in replace) or len(set(replace))!=len(replace)):
        _fail("replace","只使用show中的精确替换路径，且不重复。","replace")
    _check(scene)
    names=_actors(scene,[params["actor"]] if identity==_FOCUS else [params["near"],params["far"]])
    updates,metadata=(_depth_focus if identity==_FOCUS else _over_shoulder)(scene,params,names)
    used=set()
    result=_apply(scene,updates,set(replace),used)
    if unused:=set(replace)-used:_fail("replace","路径没有发生覆盖，请移除无效授权。",sorted(unused)[0])
    _check(result,strict=True)
    from .scene_context import GOAL_LITERAL_REVIEW_MESSAGE, goal_literal_review
    if review := goal_literal_review(scene, result):
        raise WorkflowError("goal_context_review_required", GOAL_LITERAL_REVIEW_MESSAGE, "goal", details=review)
    compiled=compile_scene(result)
    if not compiled["ok"]:_fail("compile","当前场景未编译通过。","scene")
    rendered=prepare_render_prompt(compiled,"unified",None)
    return {"recipe":identity,"scope":"single_frame","parameters":params,"scene":result,
            "prompt":rendered["prompt"],"prompt_style":rendered["prompt_style"],"changes":diff_scenes(scene,result),
            "checks":recipe["checks"],"actual_image":"not_inspected",**metadata}
