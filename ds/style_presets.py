"""Curated style strategies, delegated to the shared scene-bound route engine.

No image generation, direction mutation, independent parameter optimizer, or
inference of new entities/lighting/identity. A ready witness is a specification.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
import json
import re
from math import floor

from .adaptive_policy import validate_domain_policy
from .art_routes import get_route, recommend_bound_route, _anchor_ref, _value, _why
from .directions import list_directions
from .core.domain_errors import OperationError
from .global_layout_controls import _structure
from .frame_visibility import subject_part_visible, excluded_anchor_ids
from .layout_geometry import _ratio as _frame_ratio
from .layout import _bounds, _overlap
from .methods import method_schema, MethodError
from .optics import explicit_pitch_conflict
from .scene_context import nonphotographic_medium, _PHOTO, _NONPHOTO

_FAMILIES={"composition","visual_direction"}
_PROFILES={"portrait","product","scene"}
_GUARDS={"tone","window-light","full-body","sculptural-light","copyspace","direct-flash",
         "overhead-grid","architecture","tele-photo","practical-reflection","monochrome","ink-negative"}
_SLOTS={"visible_binding","subject_ref","product_ref","one_product","explicit_choice","confirmation","reserved_ref","group_ref","light_ref"}
_ALLOWED_WRITES={"composition","focus","depth","depth_organization","framing","grading","material","texture","palette","style",
                 "camera.angle","camera.distance","camera.aperture","camera.lens_mm","camera.equivalent_focal_mm"}
_ID=re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
_TONAL="ds-aesthetic-tonal-scale"
_FULL="atl-02-3daa593fc128"
_OPEN="east-opening-and-closing"
_TOP="atl-03-948d90b1b3b0"
_GRID="pattern-grid"
_ARCH="atl-23-f01769fca063"
_TELE="atl-01-61d1e85d673f"
_NEGATIVE="atl-04-25b87dc425d3"


def _digest(value):
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")).hexdigest()


def _invalid(message, path, **details):
    raise OperationError("STYLE_PRESET_CATALOG_INVALID",message,path=path,**details)


def _branch(row):
    data=deepcopy(row["branch"])
    ref=data.pop("route_ref",None)
    extra_bindings=data.pop("extra_bindings",{})
    extra_steps=data.pop("extra_steps",[])
    if ref is not None:
        try:
            route=get_route(ref["id"])
            branch=deepcopy(route["branches"][ref["branch"]])
        except (OperationError,KeyError,TypeError) as exc:
            _invalid("预设引用了不存在的路线分支。",row["id"],detail=str(exc))
        if route["profile"]!=row["profile"] or route["actors"]!=row["actors"]:
            _invalid("预设与原路线的题材/演员契约不同。",row["id"])
        if (extra_bindings.keys() & branch["bindings"].keys() or
                set(data)-{"domain_policy","guards","first_attention","distinct","required_params"} or
                "first_attention" in data and branch.get("first_attention") not in (None,data["first_attention"]) or
                row.get("actor_mode")):
            _invalid("不能覆盖被引用路线的槽、演员、首读或写入步骤。",row["id"])
        branch["bindings"].update(extra_bindings)
        branch["steps"]=[{k:s[k] for k in ("id","bindings","append")} for s in branch["steps"]]+extra_steps
        if "distinct" in data:
            branch["distinct"]=[*branch.get("distinct",[]),*data.pop("distinct")]
        branch.update(data)
        branch_id=ref["branch"]
    else:
        if extra_bindings or extra_steps:
            _invalid("独立分支直接声明 bindings/steps。",row["id"])
        branch=data
        branch_id="main"
    return branch_id,branch


@lru_cache(maxsize=1)
def _catalog():
    data=json.loads(files("ds.style_preset_data").joinpath("v1.json").read_text(encoding="utf-8"))
    if type(data) is not dict or data.get("schema_version")!=1 or type(data.get("presets")) is not list:
        _invalid("预设目录版本或列表无效。","style_preset_data")
    directions={row["id"] for row in list_directions()}
    index={}
    for row in data["presets"]:
        identity=row["id"]
        if not _ID.fullmatch(identity) or identity in index or row["family"] not in _FAMILIES or row["profile"] not in _PROFILES:
            _invalid("预设 ID、分类或题材无效。",identity)
        if type(row["actors"]) is not int or row["actors"] not in {0,1} or row["media"] not in {"photography","illustration"}:
            _invalid("仅登记已经核验的演员数及媒介。",identity)
        if not row["direction_refs"] or set(row["direction_refs"])-directions:
            _invalid("方向引用未登记。",identity)
        branch_id,branch=_branch(row)
        bindings,steps=branch["bindings"],branch["steps"]
        if not 2<=len(steps)<=12 or len({step["id"] for step in steps})!=len(steps):
            _invalid("需有不同的 2–12 个登记手法。",identity)
        if set(branch.get("guards",[]))-_GUARDS:
            _invalid("未登记的场景守卫。",identity)
        contracts={}
        written=set()
        for step in steps:
            try:spec=method_schema(step["id"])
            except MethodError as exc:_invalid("手法引用未登记。",identity,detail=str(exc))
            contracts[step["id"]]=spec
            paths={spec["target"],*spec.get("writes",{})}
            if paths-_ALLOWED_WRITES or written&paths-{spec["target"]} or (spec["target"] in written and not step.get("append")):
                _invalid("风格分支不得修改身份、故事或发生重复覆盖写入。",identity,method=step["id"])
            written.update(paths)
            if type(step.get("append")) is not bool or not step["append"]:
                _invalid("预设仅允许保留性追加手法。",identity)
            mapped=step["bindings"]
            if mapped.keys()-spec["params"].keys() or set(mapped.values())-bindings.keys():
                _invalid("槽位与已登记手法参数不匹配。",identity,method=step["id"])
            if any(k not in mapped for k,p in spec["params"].items() if p["type"]=="string"):
                _invalid("风格方法的所有自由文字都须明确绑定。",identity,method=step["id"])
        if "composition" not in written:
            _invalid("构图风格必须真正包含构图手法。",identity)
        for name,slot in bindings.items():
            kind=slot["kind"]
            if kind not in _SLOTS:_invalid("未登记绑定槽类型。",identity,slot=name)
            if kind=="group_ref" and (type(slot.get("count")) is not int or not 2<=slot["count"]<=8):
                _invalid("实际可见元素组须有确定小数量。",identity,slot=name)
            if kind=="explicit_choice":
                method=contracts.get(slot["method"])
                if not method or method["params"].get(slot["parameter"],{}).get("type")!="enum":
                    _invalid("枚举槽须对应本分支的真实登记枚举。",identity,slot=name)
        for mid,keys in branch.get("required_params",{}).items():
            if mid not in contracts or not isinstance(keys,list) or not keys or set(keys)-contracts[mid]["params"].keys() or any(contracts[mid]["params"][k]["type"] not in {"number","integer"} for k in keys):
                _invalid("需显式填写的物理参数必须属于登记数值域。",identity,method=mid)
        policies=branch.get("domain_policy",{})
        if policies.keys()-contracts.keys():
            _invalid("参数策略引用不存在的分支方法。",identity)
        for mid,policy in policies.items():
            validate_domain_policy(contracts[mid],policy)
        index[identity]=(row,branch_id,branch,contracts)
    return index


def _entry(identity):
    if not isinstance(identity,str) or identity not in _catalog():
        raise OperationError("STYLE_PRESET_UNKNOWN","请选择登记的可用预设 ID。",path="preset",available=list(_catalog()))
    return _catalog()[identity]


def list_style_presets(*, family=None, profile=None, query=None):
    from .intent_search import normalize, registered_phrases
    if family not in _FAMILIES|{None} or profile not in _PROFILES|{None}:
        raise OperationError("STYLE_PRESET_INVALID_FILTER","使用已登记 family / profile。",path="filters")
    if query is not None and (not isinstance(query,str) or not query.strip()):
        raise OperationError("STYLE_PRESET_INVALID_FILTER","查询须为非空字符串。",path="query")
    q=normalize(query) if query else None
    result=[]
    for identity,(row,bid,branch,contracts) in _catalog().items():
        if family and family!=row["family"] or profile and profile!=row["profile"]:continue
        if q and q!=identity and not registered_phrases(q,[row["name"],*row["aliases"]]):continue
        result.append({k:deepcopy(row[k]) for k in ("id","name","family","profile","actors","media","purpose","direction_refs")}|
                      {"branch":bid,"methods":[s["id"] for s in branch["steps"]],"review_scope":"canonical_specification_witness",
                       "next_command":["ds","style-preset","show",identity,"--json"]})
    return {"schema_version":1,"scope":"authored_specification_only","actual_image":"not_inspected","applied":False,
            "status":"matches" if result else "no_match","presets":result,
            "filters":{"family":family,"profile":profile,"query":query},
            "reason":"同一登记目录筛选；未自动放宽条件。" if not result else None,
            "direction_catalog_command":["ds","directions","--json"]}


def get_style_preset(identity):
    row,bid,branch,contracts=_entry(identity)
    visible=deepcopy(branch["bindings"])
    for slot in visible.values():
        if slot["kind"]=="explicit_choice":
            slot["choices"]=deepcopy(contracts[slot["method"]]["params"][slot["parameter"]]["choices"])
    methods=[]
    for step in branch["steps"]:
        spec=contracts[step["id"]]
        methods.append({"id":step["id"],"name":spec.get("name"),"target":spec["target"],"writes":[spec["target"],*spec.get("writes",{})],
                        "bindings":deepcopy(step["bindings"]),"registered_params":deepcopy(spec["params"]),
                        "constraints":deepcopy(spec.get("constraints",[])),
                        "domain_policy":deepcopy(branch.get("domain_policy",{}).get(step["id"],{})),
                        "schema_command":["ds","method","schema",step["id"],"--json"]})
    return {k:deepcopy(v) for k,v in row.items() if k!="branch"}|{
        "schema_version":1,"scope":"authored_specification_only","actual_image":"not_inspected","applied":False,
        "branch":bid,"route_ref":deepcopy(row["branch"].get("route_ref")),"bindings":visible,"methods":methods,
        "guards":deepcopy(branch.get("guards",[])),"required_params":deepcopy(branch.get("required_params",{})),"direction_applied":False,
        "request":{"branch":"选定的分支 ID（本条仅一分支可省略）","bindings":"明确 ref / author-confirmed text / 实际枚举 / true 确认",
                   "params":"按方法 ID 提供已选参数，不覆盖槽绑定或原值。固定域和允许范围为硬约束，prefer 仅为软偏好。"},
        "recommend_command":["ds","style-preset","recommend","SCENE","--preset",identity,"--bindings","REQUEST.json","--json"],
        "note":"参数是创作规格，不是生成器控制、实际物理测量或成图审美。方向只作关联参考，不隐式应用。"}


def _problem(code,path,message,*,conditional=False,**details):
    return ("conditional" if conditional else "disabled",_why(code,path,message,**details))


def _context_guard(row,scene,branch,context):
    style=_value(scene,"style")
    typed=set(context["whole_frame_medium"])
    modes={v.get("color_mode") for path in ("style","palette") if isinstance(v:=_value(scene,path),dict) and v.get("scope")=="whole_frame"}
    if modes&{"grayscale","black_and_white"} and row["id"] in {"window-intimate","blue-hour-reflection"}:
        return _problem("STYLE_COLOUR_MODE_CONFLICT","fields.style","当前明确全幅灰阶/黑白与此带色调/暖晕策略不相容，不改变原色彩模式。")
    if row["media"]=="photography":
        if typed-{"photography"} or nonphotographic_medium(scene["fields"]) or context["projection"] not in {None,"rectilinear"}:
            return _problem("STYLE_MEDIA_CONFLICT","fields.style","此摄影风格不适用于已声明的非摄影媒介或特殊投影。",projection=context["projection"])
        if not typed and not (isinstance(style,str) and _PHOTO.search(style) and not _NONPHOTO.search(style)):
            return _problem("STYLE_MEDIA_CONFIRMATION_REQUIRED","fields.style","请明确已有整体摄影媒介，不自动更改表现方式。",conditional=True)
    else:
        if typed and typed!={"illustration"}:
            return _problem("STYLE_MEDIA_CONFLICT","fields.style","此插画风格不适用于已声明的摄影或其他媒介。")
        if not typed and isinstance(style,str) and _PHOTO.search(style) and not _NONPHOTO.search(style):
            return _problem("STYLE_MEDIA_CONFLICT","fields.style","明确摄影目标不是本限色插画风格。")
        if not typed and not nonphotographic_medium(scene["fields"]):
            return _problem("STYLE_MEDIA_CONFIRMATION_REQUIRED","fields.style","请先明确已有插画媒介。",conditional=True)
    return None


def _unique_key(scene,resolved):
    light=_value(scene,"light")
    if not isinstance(light,dict) or "lights" not in light:
        return None,False
    keys=[r for r in light["lights"] if r.get("role")=="key"]
    if len(keys)!=1:return None,True
    key=keys[0];target=key["target"]
    actor=resolved.get("actor",{}).get("reference","").removeprefix("subject:")
    if target["kind"] not in {"scene","subject"} or target["kind"]=="subject" and target.get("id")!=actor:
        return None,True
    return key,True


def _box_intersects(a,b):
    return all(_overlap(_bounds(a,axis),_bounds(b,axis),1e-8) for axis in (0,1))


def _binding_guard(scene,branch,resolved,params):
    guards=set(branch.get("guards",[]))
    _,layout,anchors,_,_,_=_structure(scene)
    derived={}
    def fixed(method,key,value,source,kind="typed_geometry"):
        derived.setdefault(method,{})[key]={"value":value,"source":source,"kind":kind}
    def stop(code,path,message,*,conditional=False,**kw):
        return _problem(code,path,message,conditional=conditional,**kw),{}
    if "tone" in guards:
        grading=_value(scene,"grading")
        scale=grading.get("tonal_scale") if isinstance(grading,dict) else None
        if isinstance(grading,str):
            match=re.match(r"^[高中低][长中短]调(?=$|[：:，。； ])",grading)
            if match:scale=match[0]
        if scale in method_schema(_TONAL)["params"]["scale"]["choices"]:
            fixed(_TONAL,"scale",scale,"fields.grading.value","scene_authored")
    if guards&{"window-light","sculptural-light","direct-flash"}:
        key,typed=_unique_key(scene,resolved)
        if typed and not key:
            return stop("STYLE_KEY_UNRESOLVED","fields.light.value.lights","没有唯一与主体相关的主光，先核对实际光源。",conditional=True)
        if "direct-flash" in guards:
            if not key:
                return stop("STYLE_FLASH_RIG_REQUIRED","fields.light.value.lights","近轴直闪须有明确方向、裸光源及硬光结构；不从正文猜测闪光。",conditional=True)
            az,el=key.get("azimuth_deg"),key.get("elevation_deg")
            quality,modifier=key.get("quality"),key.get("modifier")
            if (isinstance(az,(float,int)) and abs(az)>12 or isinstance(el,(float,int)) and not 0<=el<=12
                    or quality and quality not in {"hard","defined"} or modifier and modifier!="bare"):
                return stop("STYLE_FLASH_RIG_CONFLICT","fields.light.value.lights","当前明确主光不符合近轴裸直闪。")
            if None in (az,el,quality,modifier):
                return stop("STYLE_FLASH_RIG_REQUIRED","fields.light.value.lights","需完整明确近轴方向、裸光源与硬影性质。",conditional=True)
        if "window-light" in guards and key and key.get("quality") not in {"soft","diffuse"}:
            return stop("STYLE_WINDOW_LIGHT_CONFLICT" if key.get("quality") else "STYLE_WINDOW_LIGHT_UNRESOLVED","fields.light.value.lights",
                        "窗光近人像选择已声明柔和主光，不自动替换当前光型。",conditional=not key.get("quality"))
        if "sculptural-light" in guards and key:
            az,el=key.get("azimuth_deg"),key.get("elevation_deg")
            if (key.get("quality") and key["quality"] not in {"hard","defined"}
                    or az is not None and not 20<=abs(az)<=85 or el is not None and el<=0):
                return stop("STYLE_SCULPTURAL_LIGHT_CONFLICT","fields.light.value.lights","原主光并非相容的明确侧上方方向性光，不改光。")
            if not key.get("quality") or az is None or el is None:
                return stop("STYLE_KEY_UNRESOLVED","fields.light.value.lights","侧向造型光方向和光质须明确。",conditional=True)
    if "full-body" in guards:
        actor=resolved["actor"]["reference"].removeprefix("subject:")
        if not all(subject_part_visible(scene,actor,part) for part in ("face","hair","left_foot","right_foot","clothing")):
            return stop("STYLE_FULL_BODY_OUTSIDE_FRAME","fields.framing.value","已有可见范围裁出整身所需部位，不改变原裁切。")
        if layout:
            ref=_anchor_ref(resolved.get("body_anchor",{}))
            if not ref or resolved["body_anchor"].get("binding")!="subject:"+actor:
                return stop("STYLE_FULL_BODY_BINDING_REQUIRED","bindings.body_anchor","请明确绑定所属人物的全身可见框。",conditional=True)
            box=anchors[ref.removeprefix("anchor:")]["box"]
            if not .72-1e-8<=box[3]<=.86+1e-8:
                return stop("STYLE_FULL_BODY_BOX_CONFLICT","bindings.body_anchor","已有全身框不在本风格的相对高度范围；不移动人物。",box=box)
            source=resolved["body_anchor"]["source"].rsplit(".",1)[0]+".box"
            fixed(_FULL,"headroom_pct",round(box[1]*100),source)
            fixed(_FULL,"ground_margin_pct",round((1-box[1]-box[3])*100),source)
    if "copyspace" in guards:
        reserve=next(r for r in layout["reserved"] if "reserved:"+r["id"]==resolved["reserve"]["reference"])
        box=reserve["box"];area=round(box[2]*box[3]*100,6)
        main=_anchor_ref(resolved["return_to"])
        if not main:
            return stop("STYLE_COPYSPACE_ANCHOR_REQUIRED","bindings.return_to","请用精确已有商品首读框核对留空。",conditional=True)
        target=anchors[main.removeprefix("anchor:")]["box"]
        left=box[0]+box[2]/2<.5; target_left=target[0]+target[2]/2<.5
        if not 32<=area<=45 or box[3]<.65 or left==target_left:
            return stop("STYLE_COPYSPACE_GEOMETRY_CONFLICT","bindings.reserve","连续留空面积或主商品侧与此风格不符，不移动原框。",reserve_box=box,subject_box=target)
        hidden=excluded_anchor_ids(scene)
        for key,anchor in anchors.items():
            if key not in hidden and _box_intersects(box,anchor["box"]):
                keep=anchor.get("keep",True)
                return stop("STYLE_COPYSPACE_GEOMETRY_CONFLICT" if keep else "STYLE_COPYSPACE_VISIBILITY_REVIEW",
                            "bindings.reserve","现有可见或可能可见锚点与留空重叠，不能假定该物件消失。",conditional=not keep,anchor=key)
        fixed(_OPEN,"open_share",area,resolved["reserve"]["source"].rsplit(".",1)[0]+".box")
    if "overhead-grid" in guards:
        orientation=_value(scene,"camera.orientation")
        if not isinstance(orientation,dict) or "pitch_deg" not in orientation:
            return stop("STYLE_TOP_VIEW_REQUIRED","fields.camera.orientation","请明确实际垂直顶拍俯仰角及光轴转角。",conditional=True)
        if orientation["pitch_deg"]!=-90:
            return stop("STYLE_TOP_VIEW_CONFLICT","fields.camera.orientation.pitch_deg","当前明确机位不是垂直顶拍，预设不移动相机。")
        if explicit_pitch_conflict(scene["fields"], -90):
            return stop("STYLE_TOP_VIEW_CONFLICT","fields.camera.angle","已有明确机位文字与垂直顶拍俯仰冲突；请先核对机位，不改原值。",
                        authored_angle=_value(scene,"camera.angle"),required_pitch_deg=-90,related_path="fields.camera.orientation.pitch_deg")
        if "roll_deg" not in orientation:
            return stop("STYLE_TOP_VIEW_REQUIRED","fields.camera.orientation.roll_deg","需明确现有光轴转角。",conditional=True)
        fixed(_TOP,"roll_deg",orientation["roll_deg"],"fields.camera.orientation.value.roll_deg","scene_authored")
        members=resolved["elements"]["members"];objects=scene.get("production",{}).get("blocking",{}).get("objects",{})
        refs=[_anchor_ref(m) for m in members];bound=[m.get("binding") or "" for m in members]
        if not all(refs) or not all(b.startswith("object:") for b in bound) or len(set(bound))!=4 or any(objects.get(b.removeprefix("object:"),{}).get("kind")!="prop" for b in bound):
            return stop("STYLE_GRID_BINDING_REQUIRED","bindings.elements","四件物件须各自绑定唯一已声明 prop 锚点，不复制元素。",conditional=True)
        boxes=[anchors[r.removeprefix("anchor:")]["box"] for r in refs]
        centers=sorted(((b[0]+b[2]/2,b[1]+b[3]/2,b) for b in boxes),key=lambda r:r[1])
        rows=[sorted(centers[:2]),sorted(centers[2:])]
        if (any(abs(r[0][1]-r[1][1])>.04 for r in rows)
                or any(abs(rows[0][i][0]-rows[1][i][0])>.04 for i in (0,1))):
            return stop("STYLE_GRID_GEOMETRY_CONFLICT","bindings.elements","既有四件物件不能核对为两个近似等距行列；不移动原框。")
        h_gaps=[r[1][2][0]-(r[0][2][0]+r[0][2][2]) for r in rows]
        v_gaps=[rows[1][i][2][1]-(rows[0][i][2][1]+rows[0][i][2][3]) for i in (0,1)]
        ratio=_frame_ratio(scene["fields"])
        if ratio is None:
            return stop("STYLE_GRID_ASPECT_REQUIRED","fields.aspect_ratio","需要原有画幅才能把纵向间距按画宽表达。",conditional=True)
        # Horizontal and vertical normalized coordinates have different units:
        # the registered top-view spacing is in percent of frame *width*.
        gap=min(*h_gaps,*(v/ratio for v in v_gaps))
        if gap<.03-1e-8:
            return stop("STYLE_GRID_GEOMETRY_CONFLICT","bindings.elements","既有四件物件框间距不足本顶拍配方的最小可读间隙。")
        left=min(b[0] for b in boxes);right=max(b[0]+b[2] for b in boxes)
        top=min(b[1] for b in boxes);bottom=max(b[1]+b[3] for b in boxes)
        for key,v in {"center_x":(left+right)/2,"center_y":(top+bottom)/2,"width":right-left,"height":bottom-top,"rows":2,"columns":2}.items():
            fixed(_GRID,key,v if type(v) is int else round(v,6),"fields.layout.value.anchors")
        fixed(_TOP,"subject_spacing_pct",min(8,floor(gap*100+1e-8)),"fields.layout.value.anchors")
    if "architecture" in guards:
        orientation=_value(scene,"camera.orientation")
        if isinstance(orientation,dict) and any(k in orientation and orientation[k]!=0 for k in ("pitch_deg","roll_deg")):
            return stop("STYLE_ARCHITECTURE_ORIENTATION_CONFLICT","fields.camera.orientation","已有俯仰或滚转与端正轴线意图冲突，不改机位。")
        if explicit_pitch_conflict(scene["fields"], 0):
            return stop("STYLE_ARCHITECTURE_ORIENTATION_CONFLICT","fields.camera.angle","已有明确机位文字与水平正对建筑的意图冲突；请先核对机位，不改原值。",
                        authored_angle=_value(scene,"camera.angle"),required_pitch_deg=0)
        far=_anchor_ref(resolved["far_anchor"])
        if layout and not far:
            return stop("STYLE_ARCHITECTURE_ANCHOR_REQUIRED","bindings.far_anchor","明确绑定已有建筑远端锚点。",conditional=True)
        if far:
            box=anchors[far.removeprefix("anchor:")]["box"]
            point=params[_ARCH]["vp_x"]/100
            if not box[0]<=point<=box[0]+box[2]:
                return stop("STYLE_ARCHITECTURE_VP_CONFLICT",f"params.{_ARCH}.vp_x","明确灭点位置超出所选端面框；不改变已有布局。",box=box)
    if "tele-photo" in guards:
        from .optics import camera_report
        report=camera_report(scene["fields"])
        actual_equivalent=report["focal_length_35mm_eq"]
        # This visual preset specifies a narrow equivalent view domain. It
        # no longer requires a fabricated full-frame sensor or replaces the
        # existing physical focal length. When actual optics are known, the
        # domain must support those exact facts (with integer rounding).
        if actual_equivalent is not None and not 134.5<=actual_equivalent<=200.5:
            return stop("STYLE_EQUIVALENT_RANGE_CONFLICT","fields.camera.lens_mm",
                        "已声明实际焦距与有效感光区给出的等效焦段超出本预设范围；保留实际焦距，请另选或明确修订。",
                        actual_equivalent_mm=actual_equivalent)
    if "practical-reflection" in guards:
        # The confirmed relationship is not permission to replace an active
        # author-declared time. Only exact, unambiguous time labels count.
        time=_value(scene,"time_of_day")
        token=time.strip() if isinstance(time,str) else None
        if token in {"正午","中午","上午","午后","下午","白天","日间"}:
            return stop("STYLE_DUSK_TIME_CONFLICT","fields.time_of_day","明确白昼时段与本夜/暮环境策略冲突；确认倒影不等于改写时段。",
                        authored_time_of_day=time)
        if token in {"清晨","早晨","黎明"}:
            return stop("STYLE_DUSK_TIME_REVIEW_REQUIRED","fields.time_of_day","已有明确晨间时段，尚非本夜/暮策略所需依据；请确认适用方向，不改原时段。",
                        conditional=True,authored_time_of_day=time)
        dest=resolved["destination"].get("binding") or resolved["destination"].get("reference") or ""
        reflection=resolved["reflection"].get("binding") or ""
        if not dest.startswith("object:") or reflection!="reflection:"+dest:
            return stop("STYLE_REFLECTION_BINDING_CONFLICT","bindings.reflection","选择与已声明实景灯物件同一身份的实际倒影锚点，不能把普通物件当倒影。")
        light=next(row for row in _value(scene,"light")["lights"] if "light:"+row["id"]==resolved["practical"]["reference"])
        obj=scene.get("production",{}).get("blocking",{}).get("objects",{}).get(dest.removeprefix("object:"),{})
        if light["role"]!="practical":
            return stop("STYLE_PRACTICAL_REQUIRED","bindings.practical","所选光源必须是实际登记画内实景灯。")
        if not obj or not light.get("label") or light["label"]!=obj.get("label"):
            return stop("STYLE_REFLECTION_SOURCE_REQUIRED","bindings.practical","需明确同一已声明灯物件与光源的可读标签，不能猜对应关系。",conditional=True)
        if light.get("kelvin") is None:
            return stop("STYLE_REFLECTION_SOURCE_REQUIRED","bindings.practical","请明确已有暖实景灯的色温参考。",conditional=True)
        if not 2500<=light["kelvin"]<=4000:
            return stop("STYLE_REFLECTION_SOURCE_CONFLICT","bindings.practical","现有灯光色温参考不符合此暖岛风格，不改原灯。")
    if "monochrome" in guards:
        modes={v.get("color_mode") for p in ("style","palette") if isinstance(v:=_value(scene,p),dict) and v.get("scope")=="whole_frame"}
        modes.discard(None)
        if modes!={"grayscale"} and modes!={"black_and_white"} and modes!={"grayscale","black_and_white"}:
            return stop("STYLE_MONOCHROME_REQUIRED","fields.style","需已明确全幅灰阶或黑白输出；不自动转换原有色彩。",conditional=not modes)
    if "ink-negative" in guards:
        members=resolved["edges"]["members"]
        refs=[_anchor_ref(m) for m in members]
        if layout and not all(refs):
            return stop("STYLE_INK_ANCHORS_REQUIRED","bindings.edges","用既有轮廓锚点核对实际可见空隙。",conditional=True)
        if all(refs):
            left,right=sorted((anchors[r.removeprefix("anchor:")]["box"] for r in refs),key=lambda b:b[0])
            gap=right[0]-left[0]-left[2]
            y0=max(left[1],right[1]);y1=min(left[1]+left[3],right[1]+right[3])
            if not .03-1e-8<=gap<=.24+1e-8 or y1<=y0:
                return stop("STYLE_INK_GAP_CONFLICT","bindings.edges","现有两框不构成本配方明确的水平可见开口。")
            hidden=excluded_anchor_ids(scene)
            corridor=[left[0]+left[2],y0,gap,y1-y0]
            for key,anchor in anchors.items():
                if "anchor:"+key in refs or key in hidden:continue
                if _box_intersects(corridor,anchor["box"]):
                    keep=anchor.get("keep",True)
                    return stop("STYLE_INK_GAP_CONFLICT" if keep else "STYLE_INK_GAP_VISIBILITY_REVIEW",
                                "bindings.edges","另一可见或可能可见锚点占用空隙，不假定其被移除。",conditional=not keep,anchor=key)
            fixed(_NEGATIVE,"narrowest_gap_pct",round(gap*100),"fields.layout.value.anchors")
    return None,derived


def recommend_style_preset(scene,identity,request=None):
    row,bid,branch,contracts=_entry(identity)
    route={k:deepcopy(row[k]) for k in ("profile","actors")}
    if "actor_mode" in row:route["actor_mode"]=row["actor_mode"]
    route["branches"]={bid:branch}
    result=recommend_bound_route(scene,identity,route,request,
                                 context_guard=lambda s,b,c:_context_guard(row,s,b,c),
                                 binding_guard=_binding_guard,expose_domains=True)
    result.pop("route",None)
    if "overhead-grid" in branch.get("guards", []) and any(
            r.get("code") == "OPTICS_ANGLE_INTENT_CONFLICT" for r in result.get("reasons", [])):
        result["reasons"].append({"code":"STYLE_TOP_VIEW_CONFLICT","path":"fields.camera.angle",
                                  "message":"当前明确机位与俯仰冲突；垂直顶拍预设不能覆盖该设定。"})
    result.update(preset=identity,name=row["name"],direction_refs=deepcopy(row["direction_refs"]),direction_applied=False,
                  source_sha256=_digest(scene),catalog_sha256=_digest({"preset":row,"branch":branch,"methods":contracts,
                    "directions":[d for d in list_directions() if d["id"] in row["direction_refs"]]}),
                  interpretation="共同规格见证，不是成图或生成器参数控制；现有方向只作参考。")
    return result

def apply_style_preset(scene, identity, request=None):
    """Apply only the ready common witness; never guess missing bindings."""
    from .workflow import WorkflowError
    from .method_application import compose_methods
    from .methods import render_method
    from .compiler import compile_scene
    from .frame_coordination import require_coordination
    from .render.render_service import prepare_render_prompt
    report = recommend_style_preset(scene,identity,request)
    if report["status"] != "ready":
        raise WorkflowError("style_preset_not_ready","预设没有可交付的共同见证；请补齐明确槽位。","preset",
                            details={"status":report["status"],"reasons":report.get("reasons",[])})
    after = compose_methods(scene,report["recommended"]["selection"],render_method)
    check = require_coordination(compile_scene(after,delivery=True))
    if not check["ok"]:
        raise WorkflowError("style_preset_not_ready","应用结果未通过交付校验。","preset",
                            details={"issues":check["issues"]})
    rendered = prepare_render_prompt(check,"compact",None)
    return {"status":"applied_spec","preset":identity,"scene":after,"prompt":rendered["prompt"],
            "witness":report["recommended"]["selection"],"source_sha256":report["source_sha256"],
            "actual_image":"not_inspected"}
