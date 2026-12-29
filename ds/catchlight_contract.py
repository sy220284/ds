"""A corneal catchlight is a local reflection of a real existing key light.

The finite catalogue shape is a proposed visible effect, not proof of a new
window, lamp, a person, or pixel-level iris readability. One common contract
serves apply, recommendation and source-qualified persisted validation.
"""
from copy import deepcopy
import re

from .core.domain_errors import OperationError

CATCHLIGHT = "atl-24-41addcea8244"
_ACTIVE = {"specified", "inherited", "variable"}
_SHAPES = {
    "竖向窄窗": r"竖向窄窗|竖直窄窗|纵向窄窗",
    "横向窗缝": r"横向窗缝|水平窗缝|横向狭窗",
    "圆形柔光源": r"圆形柔光源|圆形柔光箱|圆形扩散面|圆形柔光灯",
    "偏方形漫射面": r"偏方形漫射面|方形漫射面|方形柔光箱|方形扩散面",
}
# Only a light-bearing clause or exact typed emitter label can prove a source.
# The scene's mere window/fixture noun is not evidence of its illumination.
_LIGHT_RELATION = re.compile(r"主光|光线|光源|窗光|自然光|天光|照亮|照向|照在|透进|透入|射入|光从|光经|柔光|漫射")
_NONKEY = re.compile(r"补光|轮廓光|背景光|次光源")
_GENERATED = ("default:", "direction:", "shot:", "method:")


def _description(value):
    if isinstance(value, dict):
        return value.get("description", "")
    return value if isinstance(value, str) else ""


def _base(entry):
    """Return the independent existing light and exact prior detail, if any."""
    from .linked_method_contract import _matches

    value = entry.get("value")
    text = _description(value)
    tokens = [t for t in str(entry.get("source") or "").split(" + ") if t]
    token = "method:" + CATCHLIGHT
    if token not in tokens:
        return value, tokens, None
    matches, complete = _matches(CATCHLIGHT, text, parameters=True)
    if not complete or len(matches) != 1 or matches[0][1] != len(text) or tokens.count(token) != 1 or tokens[-1] != token:
        raise OperationError("method_catchlight_recipe_review_required",
                             "既有眼中光斑配方不能精确重放；请先修订原布光或重新选择光斑。",
                             path="fields.light", method_id=CATCHLIGHT)
    start, _, params = matches[0]
    if start and text[start-1] != "；":
        raise OperationError("method_catchlight_recipe_review_required", "光斑与原布光边界不明确，请先明确修订。", path="fields.light")
    base_text = text[:start-1] if start else ""
    if (base_text or isinstance(value,dict) and value.get("lights")) and len(tokens)==1:
        raise OperationError("method_catchlight_recipe_review_required",
                             "光斑配方不能自行提供未经独立记录的主光；请明确原布光。",
                             path="fields.light",method_id=CATCHLIGHT)
    if isinstance(value, dict):
        base = deepcopy(value)
        if base_text:
            base["description"] = base_text
        else:
            base.pop("description", None)
    else:
        base = base_text
    return base, tokens[:-1], params


def refine_catchlight(entry, result):
    """Replace only this detail suffix, retaining every primary light control."""
    if result["id"] != CATCHLIGHT:
        return None
    base, tokens, _ = _base(entry)
    text = _description(base)
    detail = result["instruction"]
    if isinstance(base, dict):
        value = {**deepcopy(base), "description": text + "；" + detail if text else detail}
    else:
        value = text + "；" + detail if text else detail
    # An existing user-authored field can have no explicit source tag. The
    # actual pre-application value remains independent of this new recipe.
    if not tokens and (text or isinstance(base, dict) and base.get("lights")):
        tokens = ["author"]
    return value, " + ".join([*tokens, "method:" + CATCHLIGHT])


def _eligible_receiver(scene):
    from .visual_method_witness import visible_actors, _anchors
    from .figure_scale import is_eye_region_anchor, eye_region_visible
    from .portrait_cues import face_receiver_state
    from .frame_visibility import motion_part_visible
    from .method_observable_parts import _closed
    from .shot_semantics import frame_axes

    actors = sorted(visible_actors(scene))
    if len(actors) != 1:
        raise OperationError("method_catchlight_owner_required",
                             "此全局光斑配方需要唯一可见人物的双眼；多位人物需独立确认各自受光关系。",
                             scene_invariant=True, method_id=CATCHLIGHT, path="fields.framing.value")
    actor = actors[0]
    if (face_receiver_state(scene, actor) != "visible"
            or _closed(scene, actor)
            or not all(motion_part_visible(scene, actor, p) for p in ("left_eye", "right_eye"))):
        raise OperationError("method_catchlight_receiver_review", "需确认该人物双眼可见且睁开；不为闭眼、背影或单眼取景补画光斑。",
                             scene_invariant=True, method_id=CATCHLIGHT, path="fields.framing.value")
    axes = frame_axes(scene["fields"].get("framing", {}).get("value"))
    eye_anchor=any(a.get("subject")==actor and is_eye_region_anchor(a) and eye_region_visible(scene,actor,a)
                   for a in _anchors(scene))
    if (axes is None or axes.body_conflict or axes.distance_conflict
            or axes.body not in {"half","head","head_shoulders"} or axes.distance in {"远景","全景"}) and not eye_anchor:
        raise OperationError("method_catchlight_receiver_review",
                             "当前取景未提供适合虹膜级细节的近景或已声明眼部锚点；保留原有全身取景，不自动拉近裁切。",
                             scene_invariant=True, method_id=CATCHLIGHT, path="fields.framing.value")
    return actor


def _shape_hits(text):
    from .author_facts import scoped_matches
    return [(name,hit) for name,pattern in _SHAPES.items()
            for hit in scoped_matches(text,pattern,physical_owner=True)]


def _plain_source_shapes(scene, base, tags):
    from .author_facts import scoped_clauses, field_text
    fields = scene["fields"]
    # Do not reuse a generated method/default's source words as evidence.
    texts = [scene.get("goal", ""), field_text(fields, "scene")]
    if not tags or all(not t.startswith(_GENERATED) for t in tags):
        texts.append(_description(base))
    neg = field_text(fields, "negative")
    excluded={name for name,_ in _shape_hits(neg)}
    key, other = {}, {}
    for whole in texts:
        excluded.update(name for name,hit in _shape_hits(whole) if hit.state=="negated")
        for _,clause,uncertain in scoped_clauses(whole):
            if uncertain or not _LIGHT_RELATION.search(clause):
                continue
            is_key = "主光" in clause
            if not is_key and _NONKEY.search(clause):
                continue
            target = key if is_key else other
            for name,hit in _shape_hits(clause):
                if hit.state!="affirmed":
                    continue
                # A side next to the emitter is camera-relative source
                # evidence; a side after 照亮 is its receiver, not direction.
                prefix=clause[max(0,hit.start-12):hit.start]
                side="left" if re.search(r"(?:画面)?左(?:侧|上方|前方|方)(?:的)?$",prefix) else (
                     "right" if re.search(r"(?:画面)?右(?:侧|上方|前方|方)(?:的)?$",prefix) else None)
                target.setdefault(name,set()).update([side] if side else [])
    selected=key or other
    return {name:sides for name,sides in selected.items() if name not in excluded}


def _targets_actor(light,actor):
    target=light.get("target",{})
    return (target.get("kind")=="scene" or
            target.get("kind")=="subject" and target.get("id")==actor or
            target.get("kind")=="subjects" and actor in target.get("ids",[]))


def _key_lights(base,actor):
    return [light for light in base.get("lights",[]) if light.get("role")=="key" and _targets_actor(light,actor)]


def _rig_source_shapes(scene, base, actor):
    from .author_facts import field_text
    keys=_key_lights(base,actor)
    if len(keys)!=1:
        return {}
    source=keys[0]
    hits={name for name,hit in _shape_hits(source.get("label","")) if hit.state=="affirmed"}
    exclusion={name for name,_ in _shape_hits(field_text(scene["fields"],"negative"))}
    exclusion.update(name for name,hit in _shape_hits(scene.get("goal","")) if hit.state=="negated")
    az=source.get("azimuth_deg")
    el=source.get("elevation_deg")
    if isinstance(az,(int,float)) and abs(az)>90 or isinstance(el,(int,float)) and el<0:
        # The registered set is confined to visible upper/side reflections.
        # Do not force it onto an explicit back/low key without a new design.
        return {}
    side=("left" if az<0 else "right" if az>0 else "top" if el and el>0 else None) if isinstance(az,(int,float)) else None
    return {name:{side} if side else set() for name in hits-exclusion}


def _secondary_capacity(base,actor):
    """Count only independently declared weaker frontal secondary lights.

    The relative EV values are planned reference levels, not measured corneal
    intensity. No unlisted fill/light is inferred from the requested count.
    """
    if not isinstance(base,dict) or "lights" not in base:
        return 0
    keys=_key_lights(base,actor)
    if len(keys)!=1:
        return 0
    key_ev=keys[0].get("relative_ev")
    if not isinstance(key_ev,(int,float)):
        return 0
    return sum(light.get("role") in {"fill","practical"}
               and _targets_actor(light,actor)
               and isinstance(light.get("relative_ev"),(int,float))
               and light["relative_ev"]<key_ev
               and isinstance(light.get("azimuth_deg"),(int,float))
               and abs(light["azimuth_deg"])<=90
               for light in base.get("lights",[]))


def _face_key_withheld(scene,base,tags):
    from .author_facts import scoped_clauses
    from .portrait_cues import _face_key_exclusions, named_light_tokens, local_light_relation
    # A silhouette method explicitly makes the frontal detail unreadable.
    # An authored receiver exclusion is equally independent of catchlight.
    if "method:atl-05-e7e9ee49d08d" in tags:
        return True
    words=[clause for text in (scene.get("goal",""),_description(base))
           for _,clause,uncertain in scoped_clauses(text) if not uncertain]
    if any(mode in {"剪影","侧脸剪影","人物剪影"} for word in words for mode in named_light_tokens(word)):
        return True
    if any(_face_key_exclusions(words)):
        return True
    for word in words:
        relation=local_light_relation(word)
        if relation and relation.get("kind")=="source_receiver" and relation.get("source_id")=="key_light":
            if relation.get("negative") and relation.get("receiver_key") in {"face","cheeks","left_cheek","right_cheek","shadow_face","eyes"}:
                return True
    return False


def check_catchlight(scene, params):
    actor = _eligible_receiver(scene)
    base,tags,_ = _base(scene["fields"].get("light",{}))
    if _face_key_withheld(scene,base,tags):
        raise OperationError("method_catchlight_receiver_review","当前主光明确排除脸部或是完整剪影，不能同时为双眼增加主光斑。",
                             method_id=CATCHLIGHT,path="fields.light",scene_invariant=True)
    shape = params.get("shape")
    if isinstance(base,dict) and "lights" in base:
        sources=_rig_source_shapes(scene,base,actor)
    else:
        sources=_plain_source_shapes(scene,base,tags)
    if len(sources)!=1 or shape not in sources:
        raise OperationError("method_catchlight_source_required",
                             "眼中光斑须对应唯一已经声明且照到该人物的实际主光形状；请补明确光源或选相容形状，不按示例新增窗户、灯具或主光。",
                             method_id=CATCHLIGHT,path="fields.light",scene_invariant=len(sources)!=1,
                             available_shapes=sorted(sources))
    sides=sources[shape]
    positions={"left":"虹膜左上方","right":"虹膜右上方","top":"虹膜正上方"}
    if len(sides)==1 and params.get("position")!=positions[next(iter(sides))]:
        raise OperationError("method_catchlight_direction_conflict",
                             "该光斑象限与已声明主光方位不同；请选择相容方向，保留同一真实光源。",
                             method_id=CATCHLIGHT,path="fields.light")
    requested=params.get("secondary",0)
    if requested>_secondary_capacity(base,actor):
        raise OperationError("method_catchlight_secondary_required",
                             "额外次光斑需要已声明的较弱补光及受照目标和相对亮度；可保留单一主光斑，或先声明实际弱补光方案。",
                             method_id=CATCHLIGHT,path="fields.light")
