"""Editable scene-bound routes composed of registered methods, never new stories.

The catalog declares slots, relationships and existing method selections. An
explicit route request is an advisory author selection, not inferred content.
A ready result is a single canonical compose witness, not image assessment.
"""
from __future__ import annotations

from copy import deepcopy
from math import floor

from .actor_applicability import scene_actor_ids
from .adaptive_bindings import _binding_inventory
from .adaptive_context import context_summary, preview_changes
from .adaptive_recommendations import recommend_scheme
from .core.domain_errors import OperationError
from .frame_visibility import subject_part_visible
from .frame_coordination import controls_for, priority_anchor, require_coordination, coordination_status
from .global_layout_controls import _structure
from .composition_plan import _key_direction
from .method_application import compose_methods
from .methods import MethodError, method_schema, render_method, _validate_value
from .core.scene_contract import _ACTIVE
from .scene_context import nonphotographic_medium
from .compiler import compile_scene, validate_scene

__all__ = ["list_routes", "get_route", "recommend_route"]

PRODUCT = "single-product-readable-contact"
SPACE = "empty-space-reading-path"
PORTRAIT = "single-portrait-visible-action"
_CONTACT = "atl-08-c4b660dbe054"
_APERTURE = "atl-25-12643494021f"
_BALANCE = "atl-23-725c9f8d4f6d"
_FOCUS = "atl-24-0ecf5009b206"
_LINES = "atl-04-05aa77ec19ba"
_LAYERS = "atl-08-b9848fbb764d"
_THIRDS = "atl-04-cf9e3946d821"


def _visual(label, *, layer=None):
    return {"kind": "visible_binding", "label": label, **({"layer": layer} if layer else {})}


def _enum(label, method, param):
    return {"kind": "explicit_choice", "label": label, "method": method, "parameter": param}


def _step(method, *names):
    # Parameter names match the stable method schema. A route never renders
    # its own instruction or changes which fields an existing method writes.
    return {"id": method, "bindings": {name: name for name in names}, "append": True}


_ROUTES = {
    PRODUCT: {
        "title": "单物商品｜接触与关键细节",
        "profile": "product", "actors": 0,
        "aliases": ["商品接触", "商品细节", "单物商品", "产品摄影"],
        "purpose": "已有单件商品的完整轮廓、承载接触与关键细节优先；不新增商品或道具。",
        "branches": {
            "contact-focus": {
                "title": "接触阴影 + 多层清晰",
                "requirements": ["明确承载接触", "明确光来向", "适合普通摄影光圈的投影"],
                "bindings": {
                    "product": {"kind":"product_ref","label":"当前已明确的商品身份"},
                    "product_count": {"kind":"one_product","label":"作者明确确认一件主商品（1）"},
                    "contact_patch": _visual("真实承载接触部位"),
                    "key_side": _enum("确认光来向", _CONTACT, "key_side"),
                    "plane": _visual("主体重点清晰面"), "back": _visual("清晰带终点"),
                },
                "steps": [_step(_CONTACT,"contact_patch","key_side"), _step(_APERTURE,"plane","back")],
                "optical_aperture": True,
            },
            "balance-focus": {
                "title": "已有轮廓配重 + 主次清晰",
                "requirements": ["明确主重量", "原有有限的小配重", "明确主/次细节与应弱化内容"],
                "bindings": {
                    "product": {"kind":"product_ref","label":"当前已明确的商品身份"},
                    "product_count": {"kind":"one_product","label":"作者明确确认一件主商品（1）"},
                    "mass": _visual("主体主要形块"), "counter": _visual("已存在的小配重"),
                    "priority": _visual("最清晰细节"), "secondary": _visual("次读细节"),
                    "distractor": _visual("应减弱的现有竞争边缘"),
                },
                "steps": [_step(_BALANCE,"mass","counter"),_step(_FOCUS,"priority","secondary","distractor")],
                "distinct": [("mass","counter"),("priority","secondary")],
                "first_attention": "mass",
            },
        },
    },
    SPACE: {
        "title": "无人空间｜首读路径与层次",
        "profile":"scene", "actors":0,
        "aliases":["无人空间","空间纵深","阅读动线","前中后景"],
        "purpose":"以已有线条引向确定的首读点，再读前中后三层；不创建人物或遮挡物。",
        "branches":{
            "layered-path":{
                "title":"引导线 + 前中后景",
                "requirements":["已明确的前中后参照","已有线条和适当的首读点"],
                "bindings":{
                    "line_feature":_visual("已有路径线"),
                    "edge_start":_enum("确认引导线起点",_LINES,"edge_start"),
                    "destination":_visual("首读目的地"),
                    "near_anchor":_visual("前景参照",layer="foreground"),
                    "middle_anchor":_visual("中景参照",layer="midground"),
                    "far_anchor":_visual("后景参照",layer="background"),
                    "focus_layer":_enum("确认优先清晰层",_LAYERS,"focus_layer"),
                },
                "steps":[_step(_LINES,"line_feature","edge_start","destination"),
                         _step(_LAYERS,"near_anchor","middle_anchor","far_anchor","focus_layer")],
                "distinct":[("near_anchor","middle_anchor"),("near_anchor","far_anchor"),("middle_anchor","far_anchor")],
                "first_attention":"destination",
            },
        },
    },
    PORTRAIT:{
        "title":"既有人物｜眼手动作与首读",
        "profile":"portrait","actors":1,
        "aliases":["人像动作","眼手动作","单人首读","视线留白"],
        "purpose":"已有一位人物，先明确可见的眼手关系，再选三分空间和清晰度；不写身份或动作。",
        "branches":{
            "visible-action":{
                "title":"三分视线空间 + 主次清晰",
                "requirements":["明确一位已有主体","至少一眼和一手没有明确出画","已有动作或姿态"],
                "bindings":{
                    "actor":{"kind":"subject_ref","label":"已声明主体的稳定引用"},
                    "subject_line":_enum("确认人物所在侧",_THIRDS,"subject_line"),
                    "eye_anchor":{"kind":"visible_binding","label":"已存在的眼位/面部框（明确确认）","required_when":"typed_layout"},
                    "first_read":{"kind":"visible_binding","label":"若视觉首读不同于最清晰细节，明确已有首读点","optional":True},
                    "minor_clue":_visual("已有弱环境线索"),
                    "priority":_visual("首读眼或动作细节"),
                    "secondary":_visual("辅助眼手关系"),
                    "distractor":_visual("已有竞争性边缘"),
                },
                "steps":[_step(_THIRDS,"subject_line","minor_clue"),_step(_FOCUS,"priority","secondary","distractor")],
                "distinct":[("priority","secondary")],
                "first_attention":"priority",
            },
        },
    },
}


def _fail(code, message, path, **details):
    raise OperationError(code, message, path=path, **details)


def _why(code, path, message, **details):
    return {"code":code,"path":path,"message":message,**details}


def _route(identity):
    if not isinstance(identity,str) or identity not in _ROUTES:
        _fail("ROUTE_UNKNOWN_ID","请选择已登记的既有场景路线。","route",available=list(_ROUTES))
    return _ROUTES[identity]


def list_routes(*, profile=None, query=None):
    """A separate opt-in route catalog; existing discovery remains unchanged."""
    if profile not in (None,"portrait","product","scene"):
        _fail("ROUTE_INVALID_PROFILE","使用 portrait/product/scene。","profile")
    if query is not None and (not isinstance(query,str) or not query.strip()):
        _fail("ROUTE_INVALID_QUERY","查询须为非空文本。","query")
    from .intent_search import normalize, registered_phrases
    q=normalize(query) if query is not None else None
    found=[]
    for identity,route in _ROUTES.items():
        if profile is not None and profile!=route["profile"]:continue
        if q and q!=identity and not registered_phrases(q,[route["title"],*route["aliases"]]):continue
        found.append({"id":identity,"title":route["title"],"profile":route["profile"],"actors":route["actors"],
                      "branches":list(route["branches"]),"purpose":route["purpose"],
                      "next_command":["ds","route","show",identity,"--json"]})
    return {"schema_version":1,"scope":"authored_specification_only","actual_image":"not_inspected",
            "applied":False,"status":"matches" if found else "no_match","routes":found,
            "available_ids":list(_ROUTES)}


def get_route(identity):
    """Expose exact slot shape and method contracts, without exemplar entities."""
    route=deepcopy(_route(identity))
    for branch in route["branches"].values():
        for slot in branch["bindings"].values():
            if slot["kind"]=="explicit_choice":
                slot["choices"]=method_schema(slot["method"])["params"][slot["parameter"]]["choices"]
        for step in branch["steps"]:
            spec=method_schema(step["id"])
            step["target"]=spec["target"]
            step["writes"]=[spec["target"],*spec.get("writes",{})]
            step["optional_params"]={k:v for k,v in spec["params"].items() if k not in step["bindings"] and v["type"]!="string"}
            step["schema_command"]=["ds","method","schema",step["id"],"--json"]
    return {"id":identity,**route,"schema_version":1,"scope":"authored_specification_only",
            "actual_image":"not_inspected","applied":False,
            "request":{"branch":"分支 ID；仅单分支路线可省略",
                       "bindings":"可见物件/锚点使用 {ref:稳定引用}；原场景作者明确确认的文字使用 {text:已有内容,confirmed:true}；选择枚举直接给值。未确认不自动套用。",
                       "params":"按方法 ID 提供可选数值/枚举，不能绕过必选绑定；用户选择原样保留。"},
            "recommend_command":["ds","route","recommend","SCENE","--route",identity,"--bindings","JSON","--json"]}


def _value(scene,path):
    row=scene["fields"].get(path,{})
    return row.get("value") if row.get("status") in _ACTIVE else None


def _confirmed_text(value):
    if not isinstance(value,str) or not value.strip() or value!=value.strip() or len(value)>400:return False
    try:value.encode("utf-8")
    except UnicodeEncodeError:return False
    return True


def _source_row(row):
    # Do not leak ID tokens into the rendered recipe; keep reference evidence
    # separately from the human label passed into the registered method.
    return {k:deepcopy(v) for k,v in row.items() if k not in {"hidden","value"}}


def _resolve_visual(inventory, name, raw, *, layer=None, ref_kind=None, layout_present=False):
    """Resolve only explicit exact references or explicitly attested text."""
    path=f"bindings.{name}"
    if not isinstance(raw,dict) or set(raw) not in ({"ref"},{"text","confirmed"}):
        _fail("ROUTE_INVALID_BINDING","填 {ref:已声明引用} 或 {text:已有内容,confirmed:true}。",path)
    if ref_kind and set(raw)!={"ref"}:
        _fail("ROUTE_INVALID_BINDING","此槽必须使用已声明的稳定引用。",path)
    if "ref" in raw:
        token=raw["ref"]
        if not _confirmed_text(token):_fail("ROUTE_INVALID_BINDING","引用须为非空稳定字符串。",path)
        if ref_kind=="product_ref" and token!="product":
            _fail("ROUTE_INVALID_BINDING","商品槽须绑定已有 product 字段。",path)
        if ref_kind=="subject_ref" and not token.startswith("subject:"):
            _fail("ROUTE_INVALID_BINDING","人物槽须用 subject:<id>。",path)
        if ref_kind=="reserved_ref" and not token.startswith("reserved:"):
            _fail("ROUTE_INVALID_BINDING","留空区域须明确绑定已有 reserved:<id>。",path)
        if ref_kind=="light_ref" and not token.startswith("light:"):
            _fail("ROUTE_INVALID_BINDING","光源须明确绑定已有 light:<id>。",path)
        direct=[r for r in inventory if r["reference"]==token]
        matches=direct or [r for r in inventory if r.get("binding")==token]
        if not matches:
            return None,_why("ROUTE_UNKNOWN_BINDING",path,"此引用未在本镜明确声明。",reference=token)
    else:
        value=raw["text"]
        if not _confirmed_text(value) or type(raw["confirmed"]) is not bool:
            _fail("ROUTE_INVALID_BINDING","文字须为 1–400 字符，confirmed 为布尔值。",path)
        if not raw["confirmed"]:
            return None,_why("ROUTE_BINDING_CONFIRMATION_REQUIRED",path,"请确认槽位描述的是已有画面内容。")
        if value.startswith(("anchor:","subject:","object:","reflection:")):
            _fail("ROUTE_INVALID_BINDING","稳定引用请使用 ref，不作为普通文字写入指令。",path)
        matches=[r for r in inventory if value in (r["label"],r["id"])]
        if not matches:
            return {"label":value,"source":path+".text","kind":"author_confirmed_text","reference":None},None
    visible=[r for r in matches if not r["hidden"]]
    if not visible:
        return None,_why("ROUTE_BINDING_OUTSIDE_FRAME",path,"所选引用或精确名称在本镜明确出画。")
    identities={r.get("binding") or r["reference"] for r in matches}
    # Exact anchor IDs distinguish even two regions of one subject. A broad
    # entity alias is geometry only when its visible anchor is unique.
    if len(identities)>1 or len({r["label"] for r in visible})>1 or len([r for r in visible if r["kind"]=="layout_anchor"])>1:
        return None,_why("ROUTE_BINDING_CONFIRMATION_REQUIRED",path,"存在多个同名或不同区域，请改选确切锚点引用。")
    row=visible[0]
    original=row
    if not ref_kind and row["kind"] in {"declared_object","declared_subject"}:
        associated=[r for r in inventory if r.get("binding")==row["reference"] and r["kind"]=="layout_anchor"]
        available=[r for r in associated if not r["hidden"]]
        if len(available)>1 or (layout_present and not available):
            return None,_why("ROUTE_BINDING_CONFIRMATION_REQUIRED",path,"已声明实体没有唯一可见区域；请明确选择对应锚点。",reference=row["reference"])
        if available:row=available[0]
    if layer and row.get("layer") and row["layer"]!=layer:
        return None,_why("ROUTE_LAYER_CONFLICT",path,"锚点已有明确的不同前后层；不能悄悄改层。",
                         declared=row["layer"],requested=layer)
    if layer and layout_present and not row.get("layer"):
        return None,_why("ROUTE_BINDING_CONFIRMATION_REQUIRED",path,"当前结构化布局没有明确该锚点的前后层；请确认已有分层。")
    result=_source_row(row)
    if row["kind"]=="layout_anchor":
        result["anchor_reference"]=row["reference"]
        result["anchor_source"]=row["source"]
    if original is not row:
        result["reference"]=original["reference"]
        result["entity_source"]=original["source"]
    elif "ref" in raw and raw["ref"]!=row["reference"]:
        result["reference"]=raw["ref"]
    if "ref" not in raw:
        result["confirmed_by_author"]=True
    return result,None


def _resolve_group(inventory,name,raw,count,layout_present):
    """Resolve each explicit stable member using the ordinary visible-slot resolver."""
    path=f"bindings.{name}"
    if not isinstance(raw,dict) or set(raw)!={"refs"} or type(raw["refs"]) is not list or len(raw["refs"])!=count:
        _fail("ROUTE_INVALID_BINDING",f"此组须明确选择 {count} 个稳定引用。",path)
    members=[]
    for index,token in enumerate(raw["refs"]):
        row,problem=_resolve_visual(inventory,f"{name}.{index}",{"ref":token},layout_present=layout_present)
        if problem:return None,problem
        if any(_same_slot(row,other) for other in members):
            return None,_why("ROUTE_BINDING_CONFLICT",path,"构图成员不能重复指向同一可见区域。")
        members.append(row)
    return {"label":"、".join(row["label"] for row in members),"reference":None,"source":path,
            "kind":"visible_group","members":members},None


def _branch_paths(branch):
    result=[]
    for step in branch["steps"]:
        spec=method_schema(step["id"])
        result.extend([spec["target"],*spec.get("writes",{})])
    return result


def _anchor_ref(row):
    return row.get("anchor_reference") or (row.get("reference") if (row.get("reference") or "").startswith("anchor:") else None)


def _same_slot(left,right):
    a,b=_anchor_ref(left),_anchor_ref(right)
    if a and b:return a==b
    x,y=left.get("reference"),right.get("reference")
    if x and y:return x==y
    return not x and not y and left["label"]==right["label"]


def _matches_owner(row,owner):
    if owner.startswith("anchor:"):
        return _anchor_ref(row)==owner
    return owner in (row.get("reference"),row.get("binding"))


def _exact_focus_owner(scene,inventory):
    focus=_value(scene,"focus")
    primary=focus.get("primary") if isinstance(focus,dict) else None
    if not isinstance(primary,str):return None
    hits=[r for r in inventory if not r["hidden"] and primary in (r["reference"],r["label"])]
    anchors=[r for r in hits if r["kind"]=="layout_anchor"]
    if len(anchors)==1:return anchors[0]["reference"]
    if len(hits)==1:return hits[0]["reference"]
    # Existing iris controls use a specific field path and stable iris IDs.
    if primary.endswith(".iris_color"):
        actor="main" if primary=="character.iris_color" else primary.removeprefix("subjects.").split(".")[0]
        matches=[r for r in inventory if not r["hidden"] and r.get("binding")=="subject:"+actor and r["id"] in {"iris",actor+"-iris"}]
        if len(matches)==1:return matches[0]["reference"]
    return None


def _focal_problem(scene,branch,resolved,inventory):
    _,layout,anchors,_,_,_=_structure(scene)
    owners=[]
    if layout.get("attention"):owners.append(("anchor:"+layout["attention"][0],"fields.layout.value.attention.0"))
    visual_priority=_value(scene,"visual_priority")
    if owner:=priority_anchor(visual_priority,anchors):
        if owner in anchors:owners.append(("anchor:"+owner,"fields.visual_priority"))
    if not owners or not any(source=="fields.visual_priority" for _,source in owners):
        object_labels={r["reference"]:{"label":r["label"]} for r in inventory if r["kind"]=="declared_object" and not r["hidden"]}
        if (owner:=priority_anchor(visual_priority,object_labels)) in object_labels:
            owners.append((owner,"fields.visual_priority"))
    for row in controls_for(scene).get("element_duties",[]):
        if row["role"]=="primary":
            ref="anchor:"+row["anchor"] if "anchor" in row else "object:"+row["object"]
            owners.append((ref,"fields.scene.value.controls.element_duties"))
    slot="first_read" if "first_read" in resolved else branch.get("first_attention")
    if slot:
        for owner,source in owners:
            selected=resolved[slot]
            if not _matches_owner(selected,owner):
                exact=selected.get("reference") is not None
                code="ROUTE_FOCAL_CONFLICT" if exact else "ROUTE_FOCAL_BINDING_REQUIRED"
                return _why(code,"bindings."+slot,"所选首读点须与已有明确视觉首读一致。",authored_owner=owner,source=source)
    focus_owner=_exact_focus_owner(scene,inventory)
    focus_value=_value(scene,"focus")
    if isinstance(focus_value,dict) and focus_value.get("primary") and not focus_owner:
        return _why("ROUTE_FOCAL_BINDING_REQUIRED","fields.focus.value.primary","已有结构化对焦目标无法唯一对应可见槽位；先核对确切绑定。")
    if "focus_layer" in resolved:
        layer=resolved["focus_layer"]["label"]
        chosen={"前景锚点":"near_anchor","中景主体":"middle_anchor","后景锚点":"far_anchor"}[layer]
        if focus_owner:
            if not _matches_owner(resolved[chosen],focus_owner):
                code="ROUTE_FOCAL_CONFLICT" if resolved[chosen].get("reference") else "ROUTE_FOCAL_BINDING_REQUIRED"
                return _why(code,"bindings.focus_layer","优先清晰层须与已有明确对焦点一致。",authored_owner=focus_owner)
        else:
            for name in ("near_anchor","middle_anchor","far_anchor"):
                if name!=chosen and _same_slot(resolved["destination"],resolved[name]):
                    return _why("ROUTE_FOCAL_CONFLICT","bindings.focus_layer","首读目的地与指定最清晰层绑定到不同的既有锚点；若两者明确不同，请用现有 focus.primary 声明对焦点。")
    elif focus_owner and "priority" in resolved and not _matches_owner(resolved["priority"],focus_owner):
        code="ROUTE_FOCAL_CONFLICT" if resolved["priority"].get("reference") else "ROUTE_FOCAL_BINDING_REQUIRED"
        return _why(code,"bindings.priority","最清晰细节须与已有明确对焦点一致。",authored_owner=focus_owner)
    elif focus_owner and "plane" in resolved and not any(_matches_owner(resolved[k],focus_owner) for k in ("plane","back")):
        return _why("ROUTE_FOCAL_BINDING_REQUIRED","bindings.plane","明确清晰带与已有对焦点的联系。",authored_owner=focus_owner)
    for a,b in branch.get("distinct",[]):
        if _same_slot(resolved[a],resolved[b]):
            return _why("ROUTE_BINDING_CONFLICT",f"bindings.{b}","此路线要求两个不同的明确视觉槽。",other=f"bindings.{a}")
    return None


def _geometry_problem(scene,resolved):
    _,layout,anchors,_,_,_=_structure(scene)
    if "key_side" in resolved:
        light=_value(scene,"light")
        if isinstance(light,dict) and "lights" in light:
            direction=_key_direction(scene)
            keys=[r for r in light["lights"] if r.get("role")=="key"]
            if len(keys)!=1 or keys[0]["target"]["kind"]!="scene":
                return _why("ROUTE_KEY_DIRECTION_UNRESOLVED","bindings.key_side","没有唯一全场主光；不能假定局部光源照向所选接触部位。",source="fields.light.value.lights")
            if keys[0].get("elevation_deg",1)<=0:
                return _why("ROUTE_KEY_DIRECTION_CONFLICT","bindings.key_side","已有明确主光不在上方，不能套用仅有上方方向的接触阴影。",source="fields.light.value.lights")
            if direction is None:
                return _why("ROUTE_KEY_DIRECTION_UNRESOLVED","bindings.key_side","已有结构化光源但不能唯一核对来向。",source="fields.light.value.lights")
            if direction!=resolved["key_side"]["label"]:
                return _why("ROUTE_KEY_DIRECTION_CONFLICT","bindings.key_side","接触阴影方向与已有明确主光不符。",authored_direction=direction)
    if "subject_line" in resolved and layout:
        eye=resolved.get("eye_anchor",{})
        ref=_anchor_ref(eye)
        from .figure_scale import is_eye_region_anchor, eye_region_visible
        if (not ref or eye.get("binding")!=resolved["actor"]["reference"]
                or not is_eye_region_anchor(anchors.get(ref.removeprefix("anchor:"), {}))
                or not eye_region_visible(scene, resolved["actor"]["reference"].removeprefix("subject:"),
                                          anchors.get(ref.removeprefix("anchor:"), {}))):
            return _why("ROUTE_EYE_BINDING_REQUIRED","bindings.eye_anchor","请明确已有且属于该主体的可见眼位/面部锚点；不从文字猜测。")
        box=anchors[ref.removeprefix("anchor:")]["box"]
        left=resolved["subject_line"]["label"]=="左侧纵向三分线"
        if (left and box[0]>.5) or (not left and box[0]+box[2]<.5):
            return _why("ROUTE_THIRDS_CONFLICT","bindings.subject_line","已声明的眼位区域在另一侧；路线不会移动原框。",box=box)
        line=1/3 if left else 2/3
        if not box[0]<=line<=box[0]+box[2]:
            return _why("ROUTE_EYE_BINDING_REQUIRED","bindings.subject_line","既有眼位框未覆盖选定三分线；不能确认该意图，不修改原框。",box=box)
    return None


def _preserves_value(path, before, after, primary):
    if before is None:return True
    if path not in primary:return before==after
    if isinstance(before,str):
        description=after.get("description") if isinstance(after,dict) else after
        return isinstance(description,str) and before in description
    if isinstance(before,dict) and isinstance(after,dict):
        return all((isinstance(after.get(k),str) and v in after[k]) if k=="description" and isinstance(v,str)
                   else k in after and after[k]==v for k,v in before.items())
    return before==after


def recommend_route(scene, identity, request=None):
    """Dry-run one explicit route. No inferred subject, objects, or field edits."""
    return recommend_bound_route(scene, identity, _route(identity), request)


def recommend_bound_route(scene, identity, route, request=None, *, context_guard=None, binding_guard=None, expose_domains=False):
    """Shared canonical route executor for the existing routes and curated style branches."""
    if request is None:request={}
    if not isinstance(request,dict) or set(request)-{"branch","bindings","params"}:
        _fail("ROUTE_INVALID_REQUEST","使用 branch/bindings/params 三类显式请求项目。","request")
    for name in ("bindings","params"):
        if name in request and type(request[name]) is not dict:
            _fail("ROUTE_INVALID_REQUEST",f"{name} 必须为对象。",name)
    base={"schema_version":1,"scope":"authored_specification_only","actual_image":"not_inspected",
          "applied":False,"route":identity,"branch":request.get("branch"),"selected":deepcopy(request),
          "recommended":None,"resolved_bindings":{},"binding_options":{},"binding_option_counts":{},"parameter_sources":{},
          "binding_evidence":"typed_visible_reference_or_author_confirmed_text; actual_image_not_inspected"}
    def finish(status,reasons,**extra):
        return {**base,**extra,"status":status,"reasons":reasons}
    checked=validate_scene(scene,strict=False)
    if not checked["ok"]:
        return finish("disabled",[i for i in checked["issues"] if i["severity"]=="error"])
    authors=scene_actor_ids(scene)
    context=context_summary(scene)
    base["context"]=context
    if scene["profile"]!=route["profile"]:
        return finish("disabled",[_why("ROUTE_PROFILE_MISMATCH","profile","路线适用于明确登记的另一题材。",required=route["profile"])])
    if len(authors)!=route["actors"]:
        return finish("disabled",[_why("ROUTE_ACTOR_COUNT","fields","路线要求实际名册人数，不能自动加人或删人。",required=route["actors"],actual=len(authors))])
    if route["actors"]:
        actor=next(iter(authors))
        eyes=any(subject_part_visible(scene,actor,x) for x in ("left_eye","right_eye"))
        hands=any(subject_part_visible(scene,actor,x) for x in ("left_hand","right_hand"))
        visible_face=route.get("actor_mode")=="visible-face"
        if not (eyes and (visible_face or hands)):
            message="路线要求至少一只眼未被明确裁出。" if visible_face else "路线要求至少一只眼和一只手未被明确裁出。"
            return finish("disabled",[_why("ROUTE_REQUIRED_VISIBLE_PART","fields.framing.value",message,actor=actor)])
        prefix="character." if actor=="main" and not any(x.startswith("subjects.main.") for x in scene["fields"]) else f"subjects.{actor}."
        if not any(_value(scene,prefix+k) is not None for k in ("pose","action","interaction")):
            return finish("conditional",[_why("ROUTE_ACTION_REQUIRED",prefix+"pose","请先明确已有姿态或动作；路线不生成动作。")])
    branch_id=request.get("branch")
    if branch_id is None:
        if len(route["branches"])>1:
            return finish("conditional",[_why("ROUTE_BRANCH_REQUIRED","branch","请明确选择一个路线分支。",available=list(route["branches"]))])
        branch_id=next(iter(route["branches"]))
    if not isinstance(branch_id,str) or branch_id not in route["branches"]:
        _fail("ROUTE_UNKNOWN_BRANCH","分支未登记。","branch",available=list(route["branches"]))
    branch=route["branches"][branch_id];base["branch"]=branch_id
    if branch.get("optical_aperture") and (context["projection"] in {"orthographic","oblique"} or
            any(m!="photography" for m in context["whole_frame_medium"]) or nonphotographic_medium(scene["fields"])):
        return finish("disabled",[_why("ROUTE_MEDIA_UNSUITABLE","fields.focus","此分支使用普通摄影光圈；请明确选择不用光圈的分支。")])
    if context_guard and (problem:=context_guard(scene,branch,context)):
        return finish(problem[0],[problem[1]])
    bindings=request.get("bindings",{});params=request.get("params",{})
    if extra:=bindings.keys()-branch["bindings"].keys():
        _fail("ROUTE_UNKNOWN_BINDING_SLOT","存在未登记的绑定槽。","bindings",unknown=sorted(extra))
    steps={row["id"]:row for row in branch["steps"]}
    if extra:=params.keys()-steps.keys():
        _fail("ROUTE_UNKNOWN_METHOD_PARAM","参数不属于此分支已有手法。","params",unknown=sorted(extra))
    records={mid:method_schema(mid) for mid in steps}
    for mid,overrides in params.items():
        if type(overrides) is not dict:_fail("ROUTE_INVALID_REQUEST","手法参数须为对象。",f"params.{mid}")
        available={k for k,v in records[mid]["params"].items() if k not in steps[mid]["bindings"] and v["type"]!="string"}
        if extra:=overrides.keys()-available:
            _fail("ROUTE_PARAM_SLOT_CONFLICT","必选绑定槽必须走 bindings，不能用参数覆盖。",f"params.{mid}",unknown=sorted(extra))
        if expose_domains:
            # Style-specific fact checks may read explicit numeric picks; use
            # the registered method validator before any geometry arithmetic.
            for key,value in overrides.items():
                _validate_value(key,value,records[mid]["params"][key],mid)
    for mid,keys in branch.get("required_params",{}).items():
        if missing:=set(keys)-params.get(mid,{}).keys():
            return finish("conditional",[_why("STYLE_PARAMETER_REQUIRED",f"params.{mid}","此风格需作者明确已有实际参数，不能自动猜测。",required=sorted(missing))])
    for path in _branch_paths(branch):
        record=scene["fields"].get(path,{})
        if record.get("locked") or path in scene.get("coherence",{}).get("fixed",{}):
            return finish("disabled",[_why("locked_field",path,"路线不修改锁定或固定字段。")])
        if record.get("status")=="not_applicable":
            return finish("disabled",[_why("not_applicable",path,"字段明确不适用；不强填。")])
    inventory=_binding_inventory(scene)
    from .figure_scale import is_eye_region_anchor
    _, layout, anchors, _, _, _ = _structure(scene)
    layout_present=bool(layout)
    if any(slot["kind"]=="reserved_ref" for slot in branch["bindings"].values()):
        for i,row in enumerate(_structure(scene)[1].get("reserved",[])):
            inventory.append({"kind":"layout_reserved","id":row["id"],"reference":"reserved:"+row["id"],
                              "label":row["label"],"source":f"fields.layout.value.reserved.{i}.label","hidden":False})
    if any(slot["kind"]=="light_ref" for slot in branch["bindings"].values()):
        light=_value(scene,"light")
        for i,row in enumerate(light.get("lights",[]) if isinstance(light,dict) else []):
            inventory.append({"kind":"light_source","id":row["id"],"reference":"light:"+row["id"],
                              "label":row.get("label",row["id"]),"source":f"fields.light.value.lights.{i}","hidden":False})
    # Structured product values still need a real product field; no identity
    # description is copied into instructions or inferred from geometry.
    if _value(scene,"product") is not None and not any(r["reference"]=="product" for r in inventory):
        inventory.append({"reference":"product","id":"product","kind":"authored_product",
                          "label":"已声明商品","source":"fields.product.value","hidden":False})
    problems=[];hard={"ROUTE_UNKNOWN_BINDING","ROUTE_BINDING_OUTSIDE_FRAME","ROUTE_LAYER_CONFLICT","ROUTE_BINDING_CONFLICT"}
    def scope_inventory(kind):
        reserved=kind=="reserved_ref";light=kind=="light_ref"
        return [r for r in inventory if reserved==(r["kind"]=="layout_reserved") and light==(r["kind"]=="light_source")]
    resolved=base["resolved_bindings"]
    for name,slot in branch["bindings"].items():
        path=f"bindings.{name}";kind=slot["kind"]
        if kind in ("visible_binding","subject_ref","product_ref","reserved_ref","group_ref","light_ref"):
            options=[_source_row(r) for r in scope_inventory(kind) if not r["hidden"]
                     and (kind!="subject_ref" or r["kind"]=="declared_subject")
                     and (kind!="product_ref" or r["reference"]=="product")
                     and (name!="eye_anchor" or (r["kind"]=="layout_anchor" and r.get("binding")=="subject:"+actor
                                                 and is_eye_region_anchor(anchors.get(r["id"], {}))))
                     and (not slot.get("layer") or r.get("layer") in (None,slot["layer"]))]
            base["binding_options"][name]=options[:24]
            base["binding_option_counts"][name]={"total":len(options),"shown":min(24,len(options)),"truncated":len(options)>24}
        elif kind=="explicit_choice":
            base["binding_options"][name]=records[slot["method"]]["params"][slot["parameter"]]["choices"]
        else:base["binding_options"][name]=[True] if kind=="confirmation" else [1]
        if name not in bindings:
            if slot.get("optional") or (slot.get("required_when")=="typed_layout" and not layout_present):continue
            if name=="eye_anchor":
                problems.append(_why("ROUTE_EYE_BINDING_REQUIRED",path,"请明确已有眼位或面部框。"));continue
            problems.append(_why("ROUTE_BINDING_REQUIRED",path,"此槽必须明确选择，不自动填作者示例。"));continue
        raw=bindings[name]
        if kind=="confirmation":
            if raw is not True:
                problems.append(_why("STYLE_CONFIRMATION_REQUIRED",path,"请明确确认此现有事实，而非给场景新增内容。"))
            else:resolved[name]={"label":True,"source":path,"kind":"author_confirmation"}
        elif kind=="one_product":
            if type(raw) is not int or raw!=1:
                problems.append(_why("ROUTE_PRODUCT_COUNT",path,"须明确确认一件主商品；路线不推断数量。"))
            else:resolved[name]={"label":raw,"source":path,"kind":"author_confirmation"}
        elif kind=="explicit_choice":
            if raw not in base["binding_options"][name]:
                problems.append(_why("ROUTE_INVALID_CHOICE",path,"未选择登记的枚举值。"))
            else:resolved[name]={"label":raw,"source":path,"kind":"author_selection"}
        else:
            scoped_inventory=scope_inventory(kind)
            if kind=="group_ref":
                value,problem=_resolve_group(scoped_inventory,name,raw,slot["count"],layout_present)
            else:
                value,problem=_resolve_visual(scoped_inventory,name,raw,layer=slot.get("layer"),
                                              ref_kind=kind if kind!="visible_binding" else None,layout_present=layout_present)
            if problem:problems.append(problem)
            else:resolved[name]=value
    if problems:
        return finish("disabled" if any(r["code"] in hard|{"ROUTE_PRODUCT_COUNT","ROUTE_INVALID_CHOICE"} for r in problems) else "conditional",problems)
    if problem:=(_geometry_problem(scene,resolved) or _focal_problem(scene,branch,resolved,inventory)):
        return finish("conditional" if problem["code"] in {"ROUTE_KEY_DIRECTION_UNRESOLVED","ROUTE_EYE_BINDING_REQUIRED","ROUTE_FOCAL_BINDING_REQUIRED"} else "disabled",[problem])
    derived={}
    if binding_guard:
        problem,derived=binding_guard(scene,branch,resolved,params)
        if problem:return finish(problem[0],[problem[1]])
    policies=deepcopy(branch.get("domain_policy")) if branch.get("domain_policy") is not None else None
    selections=[];primary={spec["target"] for spec in records.values()}
    for mid,step in steps.items():
        spec=records[mid]
        bound={p:resolved[name]["label"] for p,name in step["bindings"].items()}
        sources={p:{"source":resolved[name]["source"],"kind":resolved[name]["kind"]} for p,name in step["bindings"].items()}
        for key,value in params.get(mid,{}).items():
            bound[key]=value;sources[key]={"source":f"params.{mid}.{key}","kind":"author_selection"}
        for key,entry in derived.get(mid,{}).items():
            value=entry["value"]
            if key in bound and bound[key]!=value:
                return finish("disabled",[_why("STYLE_GEOMETRY_CONFLICT",f"params.{mid}.{key}","已选值与明确现有几何不一致；不会移动或改写原框。",authored_value=value)])
            bound[key]=value;sources[key]={"source":entry["source"],"kind":entry.get("kind","typed_geometry")}
        # Preserve every already-authored linked physical value, including
        # inherited values; a route never offers an override authority.
        for path,write in spec.get("writes",{}).items():
            old=_value(scene,path)
            if old is not None:
                key=write.get("param") if isinstance(write,dict) else None
                if key is None or (key in bound and bound[key]!=old):
                    return finish("disabled",[_why("ROUTE_PRESERVE_FIELD_REQUIRED",path,"路线不能替换已有明确参数值。",authored_value=old)])
                try:_validate_value(key,old,spec["params"][key],mid)
                except MethodError:
                    return finish("conditional",[_why("ROUTE_PRESERVE_FIELD_REQUIRED",path,"现有参数不在此方法范围；请选无需改动该值的分支。",authored_value=old)])
                bound[key]=old
                sources[key]={"source":f"fields.{path}.value","kind":"scene_authored"}
        if mid==_BALANCE and _anchor_ref(resolved["counter"]):
            row=next(a for a in _value(scene,"layout")["anchors"] if "anchor:"+a["id"]==_anchor_ref(resolved["counter"]))
            from .adaptive_bindings import counterweight_width
            width=counterweight_width(row["box"])
            path=resolved["counter"]["source"].rsplit(".",1)[0]+".box"
            try:_validate_value("size",width,spec["params"]["size"],mid)
            except MethodError:
                return finish("conditional",[_why("ROUTE_GEOMETRY_RANGE",path,"现有配重锚点宽度超出此手法范围，不改变原框。",derived_width_pct=width)])
            if "size" in bound and bound["size"]!=width:
                return finish("conditional",[_why("ROUTE_PRESERVE_FIELD_REQUIRED",path,"已选配重宽度与现有锚点的取整宽度不同。请明确复核配重，不修改原框。",derived_width_pct=width)])
            bound["size"]=width;sources["size"]={"source":path,"kind":"scene_layout_width_percent","rounded":True}
        if mid==_LAYERS and _anchor_ref(resolved["near_anchor"]):
            row=next(a for a in _value(scene,"layout")["anchors"] if "anchor:"+a["id"]==_anchor_ref(resolved["near_anchor"]))
            # A declared 2D bounding box limits the intended occupied area;
            # it is only an upper bound, never the measured silhouette area.
            upper=floor(row["box"][2]*row["box"][3]*100+1e-8)
            rule=spec["params"]["near_area_pct"]
            path=resolved["near_anchor"]["source"].rsplit(".",1)[0]+".box"
            if upper<rule["min"]:
                return finish("conditional",[_why("ROUTE_GEOMETRY_RANGE",path,"前景已有框过小，无法为此配方选择相容的覆盖参考。",box_area_upper_pct=upper)])
            if "near_area_pct" in bound:
                value=bound["near_area_pct"]
                if type(value) is int and value>upper:
                    return finish("disabled",[_why("ROUTE_PRESERVE_FIELD_REQUIRED",path,"已选前景面积超过明确框的面积上界。",box_area_upper_pct=upper)])
            else:
                if expose_domains:
                    if policies is None:policies={}
                    area=policies.setdefault(mid,{}).setdefault("near_area_pct",{})
                    area["max"]=min(area.get("max",rule["max"]),upper)
                    if area.get("min",rule["min"])>area["max"] or area.get("fixed",0)>area["max"]:
                        return finish("disabled",[_why("STYLE_GEOMETRY_CONFLICT",path,"既有框面积上界与风格硬域不相容。",box_area_upper_pct=upper)])
                else:
                    bound["near_area_pct"]=min(rule["default"],upper)
                sources["near_area_pct"]={"source":path,"kind":"scene_layout_box_area_upper_bound","box_area_upper_pct":upper}
        base["parameter_sources"][mid]=sources
        selections.append({"id":mid,"params":bound,"append":True})
    scheme=(recommend_scheme(scene,{"selections":selections},domain_policies=policies)
            if policies is not None else recommend_scheme(scene,{"selections":selections}))
    if expose_domains:
        base["parameter_domains"]={row["method_id"]:{k:row["report"][k] for k in ("parameters","status","search","reasons")}
                                   for row in scheme["steps"]}
    if scheme["status"]!="ready":
        return finish(scheme["status"],scheme["reasons"],search=scheme.get("search"))
    witness=scheme["recommended"]["selection"]
    after=compose_methods(scene,witness,render_method)
    preview=preview_changes(scene,after)
    for change in preview["changes"]:
        path=change["path"]
        if not _preserves_value(path,_value(scene,path),_value(after,path),primary):
            return finish("disabled",[_why("ROUTE_PRESERVE_FIELD_REQUIRED",path,"乾跑显示会改写已有作者内容；请使用明确的字段编辑。")])
    # Ready means the complete proposed specification is deliverable, not
    # merely that the individual rules happened to render on a draft.
    delivery=compile_scene(after,delivery=True)
    admitted=require_coordination(delivery)
    ready=admitted["ok"] and delivery["coordination_status"]=="ready"
    if not ready:
        issues=[i for i in admitted["issues"] if i["severity"]=="error"
                or coordination_status([i])=="needs_review"]
        return finish("conditional",issues,validation={"strict_delivery":delivery["ok"],"coordination":False})
    by_method={row["method_id"]:row["report"]["recommended"]["sources"] for row in scheme["steps"]}
    for item in witness["selections"]:
        mid=item["id"]
        for key in item["params"]:
            base["parameter_sources"][mid].setdefault(key,{"kind":by_method[mid][key],"source":f"method:{mid}.params.{key}"})
    return finish("ready",[],search=scheme.get("search"),
                  validation={"strict_delivery":True,"coordination":True,"actual_image":"not_inspected"},
                  recommended={"selection":witness,"preview":preview,"evidence":"canonical_method_compose"},
                  next_command=["ds","method","compose","SCENE","--selections","WITNESS","--json"])
