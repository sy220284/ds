"""Source-qualified local light layers refine the existing primary light.

An explicit parameter is an authored choice, not independent evidence of its
physical operand. Extract exact registered suffixes before checking source
evidence so generated recipes never establish their own objects or roles.
"""
from copy import deepcopy
import re

from .core.domain_errors import OperationError

CATCHLIGHT="atl-24-41addcea8244"
FILL="atl-24-45661931616b"
REFLECT="atl-24-834333d32ac5"
SHADOW="atl-24-cd2c94e41883"
HOTSPOT="atl-23-805cfd83f42f"
LOCAL_LIGHT_RECIPES=frozenset((CATCHLIGHT,FILL,REFLECT,SHADOW,HOTSPOT))
_GENERATED=("default:","direction:","shot:","method:")
_ACTIVE={"specified","inherited","variable"}


def description(value):
    return value.get("description","") if isinstance(value,dict) else value if isinstance(value,str) else ""


def split_light(entry):
    """Peel independently re-renderable registered suffixes in actual order."""
    from .linked_method_contract import _matches
    value=entry.get("value")
    text=description(value)
    tokens=[t for t in str(entry.get("source") or "").split(" + ") if t]
    details=[]
    while tokens and tokens[-1].removeprefix("method:") in LOCAL_LIGHT_RECIPES and tokens[-1].startswith("method:"):
        identity=tokens.pop().removeprefix("method:")
        matches,complete=_matches(identity,text,parameters=True)
        tail=[m for m in matches if m[1]==len(text)]
        if (not complete or len(matches)!=1 or len(tail)!=1 or identity in {d[0] for d in details}
                or tail[0][0] and text[tail[0][0]-1]!="；"):
            raise OperationError("method_catchlight_recipe_review_required" if identity==CATCHLIGHT else "method_light_recipe_review_required",
                                 "局部光影配方不能从原布光准确分离；请明确修订原布光。",
                                 method_id=identity,path="fields.light")
        start,end,params=tail[0]
        details.append((identity,params,text[start:end]))
        text=text[:start-1] if start else ""
    if any(t.startswith("method:") and t.removeprefix("method:") in LOCAL_LIGHT_RECIPES for t in tokens):
        raise OperationError("method_light_recipe_review_required","局部光影来源与末尾配方顺序不一致；请明确修订。",
                             path="fields.light")
    if details and not tokens and (text or isinstance(value,dict) and value.get("lights")):
        raise OperationError("method_catchlight_recipe_review_required" if details[-1][0]==CATCHLIGHT else "method_light_recipe_review_required",
                             "局部配方不能自行证明未独立记录的主光；请明确原布光。",path="fields.light")
    if isinstance(value,dict):
        base=deepcopy(value)
        if text:base["description"]=text
        else:base.pop("description",None)
    else:base=text
    return base,tokens,list(reversed(details))


def refine_local_light(entry,result):
    if result["id"] not in LOCAL_LIGHT_RECIPES:
        return None
    base,tags,details=split_light(entry)
    if not tags and (description(base) or isinstance(base,dict) and base.get("lights")):
        tags=["author"]
    details=[d for d in details if d[0]!=result["id"]]
    details.append((result["id"],result["parameters"],result["instruction"]))
    text="；".join(t for t in (description(base),*(d[2] for d in details)) if t)
    value={**base,"description":text} if isinstance(base,dict) else text
    return value," + ".join([*tags,*("method:"+d[0] for d in details)])


def _authored_texts(scene,base,tags):
    from .author_facts import field_text
    fields=scene["fields"]
    texts=[scene.get("goal","")]
    for path in ("scene","material","texture","product"):
        if not str(fields.get(path,{}).get("source","")).startswith(_GENERATED):
            texts.append(field_text(fields,path))
    if not tags or all(not tag.startswith(_GENERATED) for tag in tags):
        texts.append(description(base))
    return texts


def _present(scene,texts,value):
    from .author_facts import scoped_matches,field_text,remove_excluded_carriers
    if not isinstance(value,str) or not value.strip():
        return False
    if remove_excluded_carriers(value,scene["fields"],scene.get("goal"))!=value:
        return False
    pattern=re.escape(value)
    if scoped_matches(field_text(scene["fields"],"negative"),pattern,physical_owner=True):
        return False
    hits=[h for text in texts for h in scoped_matches(text,pattern,physical_owner=True)]
    return any(h.state=="affirmed" for h in hits) and not any(h.state=="negated" for h in hits)


def _visible_subject(scene,value):
    from .adaptive_bindings import _binding_inventory,_matches,_identity
    from .visual_method_witness import lead_priority_anchor
    inventory=[r for r in _binding_inventory(scene) if not r["hidden"]]
    matches=[r for r in _matches(inventory,value) if r.get("subject") or
             r["kind"] in {"declared_subject","authored_product"} or
             (r.get("binding") or "").startswith("subject:")]
    if not matches:return False
    ids={_identity(r) for r in matches}
    if len(ids)!=1:return False
    if primary:=lead_priority_anchor(scene,inventory):
        return _identity(primary[0]) in ids or primary[0]["reference"] in ids
    return True


def _face_visible(scene):
    from .visual_method_witness import visible_actors,_anchors
    from .portrait_cues import face_receiver_state
    from .figure_scale import is_eye_region_anchor,eye_region_visible
    from .shot_semantics import frame_axes
    actors=visible_actors(scene)
    if len(actors)!=1:return False
    actor=next(iter(actors))
    axes=frame_axes(scene["fields"].get("framing",{}).get("value"))
    anchor=any(a.get("subject")==actor and is_eye_region_anchor(a) and eye_region_visible(scene,actor,a) for a in _anchors(scene))
    return (face_receiver_state(scene,actor)=="visible" and (anchor or
            axes is not None and not axes.body_conflict and not axes.distance_conflict
            and axes.body in {"half","head","head_shoulders"} and axes.distance not in {"远景","全景"}))


def _typed_fill_support(base,selection,scene):
    from .catchlight_contract import _targets_actor,_key_lights
    from .visual_method_witness import visible_actors
    actors=visible_actors(scene)
    if not isinstance(base,dict) or "lights" not in base or len(actors)!=1:return False
    actor=next(iter(actors))
    if len(_key_lights(base,actor))!=1:return False
    for light in base["lights"]:
        if light.get("role")!="fill" or not _targets_actor(light,actor) or light.get("modifier") not in {"bounce","diffusion"}:
            continue
        az,el=light.get("azimuth_deg"),light.get("elevation_deg")
        if not isinstance(az,(int,float)) or not isinstance(el,(int,float)):continue
        if selection=="镜头轴附近的低位柔反射" and abs(az)<=15 and el<0:return True
        if selection=="镜头左侧的宽面柔反射" and az<0:return True
        if selection=="镜头右侧的宽面柔反射" and az>0:return True
        if selection=="地面浅色介质的漫反射" and el<0 and "地面" in light.get("label",""):return True
    return False


def local_light_check(scene,identity,params):
    if identity==CATCHLIGHT:
        from .catchlight_contract import check_catchlight
        check_catchlight(scene,params);return
    if identity not in LOCAL_LIGHT_RECIPES:return
    base,tags,_=split_light(scene["fields"].get("light",{}))
    texts=_authored_texts(scene,base,tags)
    def present(value):return _present(scene,texts,value)
    def required(key,note):
        raise OperationError("method_light_binding_required",note,method_id=identity,path="params."+key)
    if identity==SHADOW:
        if not present(params["caster"]):
            required("caster","先声明真实投影物与受影面的完整关系；例图中的纸板、墙面不能凭参数产生。")
        if not (present(params["spread_direction"]) and present("投影物离受影面越来越远")):
            required("spread_direction","先明确真实影边逐渐变软所对应的物面间距变化及方向。")
    elif identity==REFLECT:
        if not present(params["surface"]):
            required("surface","先声明实际反光介质及反射光；不要仅凭配方增加台面、墙或白布。")
        if not present(params["hit_zone"]):
            required("hit_zone","先确定反光实际到达的区域，不能凭模板创造接触关系。")
        if not present(params["protect"]):
            required("protect","先明确原本色需要保留的参照区。")
        if any(p in params["hit_zone"]+params["protect"] for p in ("面部","下颌","眼白","额头","面颊")) and not _face_visible(scene):
            required("hit_zone","当前未确认可读的面部受光与参照区；不改变取景或补画人物。")
    elif identity==FILL:
        if not (present(params["region"]) or params["region"]=="人物两侧面颊" and _face_visible(scene)):
            required("region","先绑定实际主补光对照受光面。")
        if params["region"]=="人物两侧面颊" and not _face_visible(scene):
            required("region","当前镜头不能支持可辨两侧面颊的细节比较。")
        if not (_typed_fill_support(base,params["fill_from"],scene) or
                present(params["fill_from"]) and any(present(v) for v in ("主光","窗光","自然光","阳光"))):
            required("fill_from","先确认实际主光、补光来源、方向及真实反射介质。")
        if not present(params["shadow_detail"]):
            required("shadow_detail","先声明存在且应保留的暗部细节。")
    elif identity==HOTSPOT:
        if not _visible_subject(scene,params["subject"]):
            required("subject","需绑定实际可见首读主体；不能把人像替换为示例器物。")
        if not present(params["hotspot"]):
            required("hotspot","需确认实际背景亮点与反光来源，不能新增示例玻璃反射。")
        if not (present(params["approach"]) or params["approach"]=="用挡板仅削减背景回光" and present("挡板")):
            required("approach","先确认可执行的局部压亮方式或现有挡板；不为模板新增设施。")
