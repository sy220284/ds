"""Catalog exemplars are suggestions, not facts about the user's scene.

Only reviewed portable descriptive slots are auto-filled. Other free-text
slots need a typed authored binding or the user's explicit text. Never parse
arbitrary scene prose to infer actors, objects or geometry.
"""
from __future__ import annotations

from dataclasses import dataclass

from .actor_applicability import ACTOR_CHOICES as ACTOR_CHOICES, method_requirements, scene_actor_ids

# Reviewed defaults that describe geometry/readability or chosen colour, not
# distinct actors, props, actions or places. Unreviewed free text is conditional.
_PORTABLE={
    'atl-01-39129af7e1ef':{'decisive_detail'},
    'atl-02-30a5ac89867c':{'anchor'},
    'atl-04-82cdb3b49e65':{'anchor'},
    'atl-04-7d2bebc94d76':{'diagonal_element'},
    'atl-06-13c4de06fe02':{'hue'},
    'atl-06-5f3b9a77454d':{'warm_hue','cool_hue'},
    'atl-06-8da9c16389c7':{'shared_patch','surround_a','surround_b'},
    'atl-06-ae49eeb600de':{'base_hues','accent_hue'},
    'atl-06-d3ccce0b5d3d':{'exception_hue'},
    'atl-07-414ec40d6fac':{'surface_tone'},
    'atl-07-6f80759c986f':{'fabric_color'},
    'atl-07-9d12a5440831':{'substrate'},
    'atl-08-accf11f5775d':{'air_tint'},
    'atl-12-c6524110a0f6':{'accent'},
    'ds-spatial-isometric-projection':{'center'},
    'ds-aesthetic-black-white-points':{'black','white'},
    'pattern-alternating':{'trait_a','trait_b'},
    'pattern-checkerboard':{'trait_a','trait_b'},
}

# Choice-specific exemplars needing explicit confirmation when not selected.
_ENUM_EXEMPLARS={
    # A regional effect needs the user's explicit placement; alternate enum
    # values do not constitute evidence that a specific edge has free space.
    'ds-post-film-edge-leak':{'region':{'画边可见空隙','画面左边缘','画面右边缘','画面上边缘','画面下边缘'}},
    'ds-post-local-colour-mist':{'region':{'背景空隙','画面左边缘','画面右边缘','前景非主体空隙'}},
    'atl-01-61d1e85d673f':{'overlap':{'远景贴在主体脚边的后方'}},
    'atl-05-4d25c7c404fb':{'falloff_profile':{'脚下最亮，亮度沿主体逐步衰减'}},
    'atl-05-6abebc6447ca':{'split_edge':{'鼻梁投影边界清楚'}},
    'atl-05-e7e9ee49d08d':{'key_outline':{'鼻尖、下巴与肩颈'}},
    'atl-07-6f80759c986f':{'fold_flow':{'从肩部顺重力下垂'}},
    'atl-07-7b1087dae1ae':{'knit_direction':{'袖口针目绕手腕横向排开'}},
    'atl-12-a13fcf090379':{'shadow':{'偏冷且保留面部起伏的暗部'}},
    'atl-13-bd4091831155':{'reveal':{'主体脚下'}},
    'atl-14-672c559e0646':{'element':{'小道具轮廓'}},
    'atl-13-0682a44c0bc4':{'anchor':{'中景门洞'}},
    'atl-13-e0ff6ac57af5':{'anchor':{'核心道具'}},
    'atl-24-8b0a5978b656':{'spread':{'在开阔处更多，建筑阴面较少'}},
}

# Explicit slot candidate roles. Suggestions identify existing typed entities;
# neither a label nor its presence proves that it is the correct narrative role.
FILTERED_PATCHES = 'ds-light-filtered-patches'
COUNTERWEIGHT = 'atl-23-725c9f8d4f6d'
RATIO_GRIDS = ('ratio-golden-grid', 'ratio-fifths')
RATIO_METHODS = (*RATIO_GRIDS, 'ratio-dynamic-symmetry', 'ratio-rabatment',
                 'ratio-harmonious-triangle', 'ratio-root-rectangle')

_OBJECT_SLOTS={
    FILTERED_PATCHES: {'source','filter','receiver'},
    COUNTERWEIGHT: {'mass','counter'},
    **{identity: {'primary','secondary'} for identity in RATIO_METHODS},
    'atl-01-3ebfb6c88887':{'background_clue'},
    'atl-01-0d5b8076f24c':{'near_element','far_element'},
    'atl-01-f2704a9ceb23':{'near_anchor'},
    'atl-04-75612c4f7aa2':{'vertex_subject','opposite_pair'},
    'atl-04-82cdb3b49e65':{'anchor'},
    'atl-04-05aa77ec19ba':{'line_feature','destination'},
    'atl-04-7d2bebc94d76':{'diagonal_element'},
    'atl-04-f67358ac8452':{'frame_element'},
    'atl-03-8690c920810d':{'container_cue'},
    'atl-11-2efd18f84e4f':{'object'},
    'atl-09-6af9411c6431':{'prop','detail'},
    'atl-10-9e6897e37d8e':{'anchor'},
    'atl-11-6477a78b0b25':{'prop'},
    'atl-22-d6089c1c02fe':{'object','detail'},
    'atl-24-6198e19ed75a':{'body','glaze'},
    'ds-spatial-parallel-projection':{'carrier'},
    'ds-spatial-oblique-projection':{'carrier'},
    'ds-spatial-isometric-projection':{'carrier'},
}

@dataclass(frozen=True)
class SlotSpec:
    """Role of a scene-grounded string slot, never an inferred object."""
    role: str = "entity"
    distinct_from: tuple[str, ...] = ()


TRIANGLE = "atl-04-75612c4f7aa2"

_SLOT_CONTRACTS = {
    FILTERED_PATCHES: {
        "source": SlotSpec("directional_light", ("filter","receiver")),
        "filter": SlotSpec("partial_occluder", ("source","receiver")),
        "receiver": SlotSpec("receiving_surface", ("source","filter")),
    },
    COUNTERWEIGHT: {
        "mass": SlotSpec("target", ("counter",)),
        "counter": SlotSpec("target", ("mass",)),
    },
    **{identity: {"primary": SlotSpec("focal_region", ("secondary",)),
                  "secondary": SlotSpec("entity", ("primary",))} for identity in RATIO_METHODS},
    TRIANGLE: {
        "vertex_subject": SlotSpec("entity", ("opposite_pair",)),
        "opposite_pair": SlotSpec("entity", ("vertex_subject",)),
    },
    "atl-04-05aa77ec19ba": {
        "line_feature": SlotSpec("line", ("destination",)),
        "destination": SlotSpec("target", ("line_feature",)),
    },
    "atl-04-7d2bebc94d76": {"diagonal_element": SlotSpec("line")},
    "atl-04-f67358ac8452": {"frame_element": SlotSpec("opening")},
    "atl-03-8690c920810d": {"container_cue": SlotSpec("opening")},
}
_LINE_ROLES = frozenset(("引导线", "主引导线", "边线", "透视线", "对角线", "斜边", "主斜线", "路径边线"))
_OPENING_ROLES = frozenset(("框景", "内框", "外框", "框中框", "开口", "门框", "窗框", "画窗", "遮挡框", "门洞"))


def slot_spec(method_id, key):
    if key not in _OBJECT_SLOTS.get(method_id, ()):
        return None
    return _SLOT_CONTRACTS.get(method_id, {}).get(key, SlotSpec())


def _carrier_role(row):
    if row.get("subject") or row.get("kind") == "declared_subject":
        return "actor"
    binding = row.get("binding") or ""
    if binding.startswith(("subject:", "reflection:subject:")):
        return "actor"
    role = row.get("role")
    if row.get("kind") == "layout_anchor" and not binding.startswith("reflection:"):
        typed = {"定向光源":"directional_light", "疏孔遮光体":"partial_occluder", "承影面":"receiving_surface"}
        if role in typed:
            return typed[role]
    if role in _LINE_ROLES:
        return "line"
    if role in _OPENING_ROLES:
        return "opening"
    return "entity"


def _role_compatible(spec, row):
    role = _carrier_role(row)
    if spec.role in {"directional_light", "partial_occluder", "receiving_surface"}:
        return role == spec.role
    if spec.role == "line":
        return role == "line"
    if spec.role == "opening":
        return role == "opening"
    if spec.role == "target":
        return role not in ("line", "opening")
    return True


def _identity(row):
    return row.get("binding") or row["reference"]


def _matches(inventory, value):
    matches = [o for o in inventory if value in (o.get("id"), o.get("label"), o.get("value"),
                                                  o.get("reference"), o.get("binding"))]
    if isinstance(value, str) and value.startswith(("anchor:", "subject:", "object:", "reflection:")):
        matches = [o for o in matches if value in (o.get("reference"), o.get("binding"))]
    return matches


def _weight_anchors(scene, inventory, frame_box=None):
    """Real retained frame-local anchors, not new scene objects or pixels."""
    layout=scene.get("fields",{}).get("layout",{}).get("value")
    retained={a["id"] for a in layout.get("anchors",[]) if a.get("keep",True)} if isinstance(layout,dict) else set()
    x,y,w,h=frame_box or (0.,0.,1.,1.)
    anchors=[]
    for row in inventory:
        if (row.get("hidden") or row.get("kind")!="layout_anchor" or row["id"] not in retained
                or not _role_compatible(slot_spec(COUNTERWEIGHT,"mass"),row)):
            continue
        a,b,c,d=row["box"]
        if a>=x-1e-9 and b>=y-1e-9 and a+c<=x+w+1e-9 and b+d<=y+h+1e-9:
            anchors.append(row)
    return anchors


def _weight_pair_problem(mass, counter, frame_box=None):
    """The recipe promises a larger primary and a smaller opposite region."""
    if _identity(mass)==_identity(counter):
        return "ATLAS_BINDING_SELF_REFERENCE", "配重与主体必须是不同的可见实体。"
    a,b,w,h=mass["box"];c,d,v,k=counter["box"]
    if w*h<=v*k+1e-9:
        return "COUNTERWEIGHT_AREA_CONFLICT", "现有主体框面积并不大于配重框；不能按相反的主次面积编译。"
    x,y,fw,fh=frame_box or (0.,0.,1.,1.)
    opposite=((a+w/2-x-fw/2)*(c+v/2-x-fw/2)<-1e-9 or
              (b+h/2-y-fh/2)*(d+k/2-y-fh/2)<-1e-9)
    if not opposite:
        return "COUNTERWEIGHT_SIDE_CONFLICT", "两个既有锚点没有处于相对的画面区域；请明确调整构图，而不是移写锚点。"
    return None


def counterweight_width(box, frame_box=None):
    """Registered integer width of the actual design box, not pixel saliency."""
    return round(100*box[2]/(frame_box[2] if frame_box else 1.))


def _counterweight_bound(scene, params, inventory, frame_box=None):
    """One exact anchor per specified slot; no guessed role or label."""
    anchors=_weight_anchors(scene,inventory,frame_box)
    found={};reviews=[]
    for key in ("mass","counter"):
        if key not in params:
            continue
        matches=_matches(anchors,params[key])
        if len(matches)!=1:
            reviews.append(_reason("ATLAS_VISIBLE_BINDING_REQUIRED",key,
                "主重与配重需要各自唯一、可见、保留的实际布局锚点。",method_id=COUNTERWEIGHT))
        else:
            found[key]=matches[0]
    return found,reviews


def counterweight_evidence(scene, params, inventory=None, *, frame_box=None):
    """One shared geometry/priority contract for search, apply and delivery."""
    inventory=_binding_inventory(scene) if inventory is None else inventory
    found,reviews=_counterweight_bound(scene,params,inventory,frame_box)
    blockers=[]
    from .visual_method_witness import lead_priority_anchor
    primary=lead_priority_anchor(scene,[r for r in inventory if not r["hidden"]]) if frame_box is None else None
    if primary and "mass" in found and _identity(primary[0])!=_identity(found["mass"]):
        blockers.append(_reason("COUNTERWEIGHT_PRIORITY_CONFLICT","mass",
            "配重主次与现有第一阅读点矛盾；保留原焦点，或由作者同步修订阅读顺序。",method_id=COUNTERWEIGHT,
            required_anchor=primary[0]["id"]))
    if "mass" in found and "counter" in found:
        if problem:=_weight_pair_problem(found["mass"],found["counter"],frame_box):
            blockers.append(_reason(problem[0],"counter",problem[1],method_id=COUNTERWEIGHT))
    if "counter" in found and "size" in params:
        expected=counterweight_width(found["counter"]["box"],frame_box)
        if params["size"]!=expected:
            blockers.append(_reason("COUNTERWEIGHT_WIDTH_CONFLICT","size",
                "配重宽度必须与既有布局框的取整宽度一致；不能按示例百分比改变实际构图。",
                method_id=COUNTERWEIGHT,derived_width_pct=expected))
    return blockers,reviews


def counterweight_hints(scene,selected):
    """Only propose a unique compatible typed pair, preserving selected slots."""
    inventory=_binding_inventory(scene);anchors=_weight_anchors(scene,inventory)
    from .visual_method_witness import lead_priority_anchor
    primary=lead_priority_anchor(scene,[r for r in inventory if not r["hidden"]])
    found,_=_counterweight_bound(scene,selected,inventory)
    # A selected actual counter independently determines its own width, even
    # when the primary is not yet unambiguously chosen.
    fallback={"size":counterweight_width(found["counter"]["box"])} if "counter" in found else {}
    mass=found.get("mass") or (primary[0] if primary else None)
    if mass is None or not any(a["reference"]==mass["reference"] for a in anchors):
        return fallback
    if "mass" in selected and "mass" not in found:
        return fallback
    candidates=[a for a in anchors if _weight_pair_problem(mass,a) is None]
    if "counter" in selected:
        c=found.get("counter")
        candidates=[a for a in candidates if c and a["reference"]==c["reference"]]
    if len(candidates)!=1:
        return fallback
    counter=candidates[0]
    # Readable model-facing names must also be unambiguous.
    for a in (mass,counter):
        if len({_identity(o) for o in _matches([r for r in inventory if not r["hidden"]],a["label"])})!=1:
            return fallback
    return {"mass":mass["reference"],"counter":counter["reference"],"size":counterweight_width(counter["box"])}


def canonical_counterweight_parameters(scene,params):
    """Store exact resolved identities so a subsequent edit cannot rebind labels."""
    found,_=_counterweight_bound(scene,params,_binding_inventory(scene))
    return {**params,**{k:v["reference"] for k,v in found.items()}} if len(found)==2 else params


def _ratio_method_anchors(scene, inventory, method_id, key, frame_box=None):
    layout=scene.get("fields",{}).get("layout",{}).get("value")
    retained={a["id"] for a in layout.get("anchors",[]) if a.get("keep",True)} if isinstance(layout,dict) else set()
    fx,fy,fw,fh=frame_box or (0.,0.,1.,1.)
    def inside(anchor):
        x,y,w,h=anchor["box"]
        return x>=fx-1e-9 and y>=fy-1e-9 and x+w<=fx+fw+1e-9 and y+h<=fy+fh+1e-9
    return [a for a in inventory if a["kind"]=="layout_anchor" and not a["hidden"]
            and a["id"] in retained and _role_compatible(slot_spec(method_id,key),a) and inside(a)]


def _ratio_method_bound(scene, method_id, params, inventory, frame_box=None):
    found={}; reviews=[]
    for key in ("primary","secondary"):
        if key not in params:
            continue
        anchors=_ratio_method_anchors(scene,inventory,method_id,key,frame_box)
        matches=_matches(anchors,params[key])
        if len(matches)!=1:
            reviews.append(_reason("ATLAS_VISIBLE_BINDING_REQUIRED",key,
                "比例构图的主焦和辅助结构分别需要唯一的可见保留布局锚点。",method_id=method_id))
        else:
            found[key]=matches[0]
    return found,reviews


def ratio_method_evidence(scene, method_id, params, inventory=None, *, frame_box=None):
    """Geometry is declared design evidence, never an instruction to resize or crop."""
    from .layout_ratio_geometry import GRID_FOCUS_TOLERANCE, grid_ratios, focus_targets
    from .layout_geometry import _ratio
    from .visual_method_witness import lead_priority_anchor
    inventory=_binding_inventory(scene) if inventory is None else inventory
    found,reviews=_ratio_method_bound(scene,method_id,params,inventory,frame_box)
    blockers=[]
    primary=found.get("primary")
    expected=lead_priority_anchor(scene,[a for a in inventory if not a["hidden"]]) if frame_box is None else None
    if primary and expected and _identity(expected[0])!=_identity(primary):
        blockers.append(_reason("ATLAS_PRIORITY_TARGET_REVIEW","primary",
            "比例构图的主焦与现有首读点不同；保留原焦点或明确修订阅读顺序。",method_id=method_id,
            required_anchor=expected[0]["id"],author_primary=expected[1]))
    if primary and "secondary" in found and _identity(primary)==_identity(found["secondary"]):
        blockers.append(_reason("ATLAS_BINDING_SELF_REFERENCE","secondary",
            "比例构图主焦与辅助结构不能是同一实体。",method_id=method_id))
    if primary and "axis" in params and "slot" in params:
        kind="golden_grid" if method_id==RATIO_GRIDS[0] else "fifths"
        slots=("靠近起始侧的分割线","靠近末尾侧的分割线") if kind=="golden_grid" else (
            "靠起始侧的第一条分割线","第二条分割线","第三条分割线","靠末尾侧的第四条分割线")
        if params["slot"] in slots:
            target=grid_ratios(kind)[slots.index(params["slot"])]
            x,y,w,h=primary["box"]
            fx,fy,fw,fh=frame_box or (0.,0.,1.,1.)
            cx,cy=(x+w/2-fx)/fw,(y+h/2-fy)/fh
            axis=params["axis"]
            wrong=(axis in ("宽度方向","宽高两个方向") and abs(cx-target)>GRID_FOCUS_TOLERANCE
                   or axis in ("高度方向","宽高两个方向") and abs(cy-target)>GRID_FOCUS_TOLERANCE)
            if wrong:
                blockers.append(_reason("ATLAS_GEOMETRY_REFRAME_REQUIRED","slot",
                    "已保留主焦锚点中心不在选定比例线附近；请选择相容位置或由作者明确调整布局，不自动移动主体。",
                    method_id=method_id,reference=primary["reference"]))
    if primary and method_id not in RATIO_GRIDS:
        aspect=_ratio(scene["fields"])
        if aspect is None:
            reviews.append(_reason("ATLAS_GEOMETRY_ASPECT_REQUIRED","aspect_ratio",
                "比例构图须有明确画幅，不能猜测物理宽高关系。",method_id=method_id))
        elif method_id in ("ratio-dynamic-symmetry","ratio-rabatment"):
            fx,fy,fw,fh=frame_box or (0.,0.,1.,1.)
            x,y,w,h=primary["box"]
            cx,cy=(x+w/2-fx)/fw,(y+h/2-fy)/fh
            row=None
            if method_id=="ratio-dynamic-symmetry":
                diagonal={"左上至右下":"down","左下至右上":"up"}.get(params.get("lead"))
                if diagonal is not None:
                    row={"kind":"dynamic_symmetry","diagonal":diagonal}
            elif method_id=="ratio-rabatment":
                edge={"从左侧或上侧短边折入":"start","从右侧或下侧短边折入":"end",
                      "从长边两端各折入":"both"}.get(params.get("edge"))
                if edge is not None:
                    row={"kind":"rabatment","edge":edge}
            if row is not None:
                targets=focus_targets(row,fw*aspect,fh)
                if not any((tx is None or abs(cx-tx)<=GRID_FOCUS_TOLERANCE) and
                           (ty is None or abs(cy-ty)<=GRID_FOCUS_TOLERANCE) for tx,ty in targets):
                    message=("当前实际构图区没有内侧折入方界；请选择其他构图手法。"
                             if not targets else
                             "现有主焦不在选定内侧方界或主对角线与垂线的交会附近；请选择相容手法或明确修订布局。")
                    blockers.append(_reason("ATLAS_GEOMETRY_REFRAME_REQUIRED",
                        "lead" if method_id=="ratio-dynamic-symmetry" else "edge",message,
                        method_id=method_id,reference=primary["reference"]))
    # The remaining two methods specify a visual relationship, not a unique
    # geometric focal coordinate. Anchor/priority evidence is checked, but
    # no arbitrary triangle or interior point is manufactured as a constraint.
    return blockers,reviews


def canonical_ratio_method_parameters(scene,method_id,params):
    found,_=_ratio_method_bound(scene,method_id,params,_binding_inventory(scene))
    return {**params,**{key:row["reference"] for key,row in found.items()}} if len(found)==2 else params


def slot_evidence(scene, method_id, params, inventory=None, *, frame_box=None):
    """Return typed role conflicts and unresolved witnessed identities.

    Role comes from the declared anchor, not from a persuasive-looking label.
    Anonymous legacy strings remain proposals, never strict physical witnesses.
    """
    inventory = _binding_inventory(scene) if inventory is None else inventory
    if method_id==COUNTERWEIGHT:
        return counterweight_evidence(scene,params,inventory,frame_box=frame_box)
    if method_id in RATIO_METHODS:
        return ratio_method_evidence(scene,method_id,params,inventory,frame_box=frame_box)
    visible = [row for row in inventory if not row["hidden"]]
    blockers, reviews, resolved = [], [], {}
    for key in sorted(_OBJECT_SLOTS.get(method_id, ())):
        if key not in params:
            continue
        spec = slot_spec(method_id, key)
        matches = _matches(visible, params[key])
        identities = {_identity(o) for o in matches}
        if len(identities) != 1:
            reviews.append(_reason("ATLAS_VISIBLE_BINDING_REQUIRED", key,
                                   "该槽位尚未唯一绑定已声明可见实体；请确认真实引用。", method_id=method_id))
            continue
        identity = next(iter(identities))
        resolved[key] = identity
        if not any(_role_compatible(spec, row) for row in matches):
            roles={_carrier_role(row) for row in matches}
            wrong = ((spec.role in ("line","opening") and roles=={"actor"})
                     or (spec.role=="target" and roles <= {"line","opening"}))
            target = blockers if wrong else reviews
            target.append(_reason("ATLAS_BINDING_ROLE_CONFLICT" if wrong else "ATLAS_BINDING_ROLE_REQUIRED", key,
                                  "已绑定的实体尚不具有此槽位所需的已证结构职责；请确认载体或目标。", method_id=method_id,
                                  required_role=spec.role, reference=identity))
    checked = set()
    for key, identity in resolved.items():
        for other in slot_spec(method_id, key).distinct_from:
            pair = frozenset((key, other))
            if other in resolved and resolved[other] == identity and pair not in checked:
                checked.add(pair)
                blockers.append(_reason("ATLAS_BINDING_SELF_REFERENCE", key, "载体与目标不能是同一实体。",
                                        method_id=method_id, related_path="params."+other, reference=identity))
    if method_id=="atl-04-05aa77ec19ba" and "line_feature" in resolved:
        # A registered line occupying only one half cannot start from the
        # opposite visible frame edge. Test only the explicit, resolved
        # region; an unbound text description is not a geometric witness.
        edge=params.get("edge_start")
        boxes=[o["box"] for o in visible if o["kind"]=="layout_anchor"
               and _identity(o)==resolved["line_feature"] and _carrier_role(o)=="line"]
        midpoint=.5 if frame_box is None else frame_box[0]+frame_box[2]/2
        opposite=bool(boxes and (
            (edge=="左下边缘" and all(box[0]>=midpoint for box in boxes)) or
            (edge=="右下边缘" and all(box[0]+box[2]<=midpoint for box in boxes))))
        if opposite:
            blockers.append(_reason("ATLAS_LEADING_EDGE_CONFLICT","edge_start",
                "已绑定引导线完全位于相反半幅；不能从指定边缘进入。请选择相容边缘或明确重构布局。",
                method_id=method_id,reference=resolved["line_feature"],requested=edge))
    if method_id=="atl-04-05aa77ec19ba" and "destination" in resolved:
        from .visual_method_witness import lead_priority_review
        if conflict := lead_priority_review(scene,resolved["destination"],visible):
            reviews.append(_reason("ATLAS_PRIORITY_TARGET_REVIEW","destination",
                                   "引导线终点不同于已有第一阅读点；保留原焦点，或由作者同步修订阅读顺序。",
                                   method_id=method_id, **conflict))
    return blockers, reviews


def _filtered_patch_negative_conflicts(scene, params, inventory):
    """Recognize only explicit, complete bans of these exact carrier labels/effect."""
    from .coherence import _clauses, _descriptions
    fields = scene.get("fields", {})
    banned = set()
    for path in ("negative", "framing", "goal"):
        entry = fields.get(path, {})
        value = scene.get("goal") if path == "goal" else (
            entry.get("value") if entry.get("status") in {"specified", "inherited", "variable"} else None)
        for text in _descriptions(value):
            banned.update(_clauses(text))
    def excluded(label):
        return any(prefix + label in banned for prefix in
                   ("不出现", "不要出现", "禁止出现", "不得出现", "不展示", "不要", "禁止")) or any(
                       label + suffix in banned for suffix in ("不入画", "不得入画"))
    issues = []
    for key in sorted(_OBJECT_SLOTS[FILTERED_PATCHES] & params.keys()):
        matches = _matches(inventory, params[key])
        for label in sorted({row["label"] for row in matches}):
            if excluded(label):
                issues.append(_reason("LIGHT_CARRIER_EXPLICIT_EXCLUSION", key,
                    "作者明确禁止显示此光路载体；不能同时要求其在画。", label=label))
    if any(excluded(effect) for effect in ("斑驳投光", "局部亮斑", "局部亮斑与相连的暗块")):
        issues.append(_reason("LIGHT_CARRIER_EXPLICIT_EXCLUSION", "light",
            "作者明确禁止该斑驳受光效果；不能同时选择此方法。"))
    return issues


def eye_room_blocker(scene, line):
    from .visual_method_witness import eye_room_conflict
    if conflict := eye_room_conflict(scene, line):
        return _reason("ATLAS_GAZE_ROOM_CONFLICT", "subject_line",
                       "主体眼位须落在视线反侧三分线，才能让明确视线向较宽的一侧延续；保留原视线或联合修订布局。",
                       **conflict)
    return None


def actual_slot_blockers(scene, method_id, params, inventory=None):
    """Exact shared admission facts; never infer people/objects from free prose.

    Unmatched legacy explicit text is an editable proposal. Registered human
    exemplars, in contrast, assert a known visible actor requirement. A
    resolved identity cannot be hidden, ambiguous or used in conflicting roles.
    """
    from .visual_method_witness import EYE_THIRDS
    if method_id == EYE_THIRDS:
        issue = eye_room_blocker(scene, params.get("subject_line"))
        return [issue] if issue else []
    from .catchlight_contract import FRONT_SOFT, front_reflection_issue
    if method_id==FRONT_SOFT:
        issue=front_reflection_issue(scene,params)
        return [issue] if issue else []
    if method_id == FILTERED_PATCHES:
        inventory = _binding_inventory(scene) if inventory is None else inventory
        issues = []
        # Exact anchor references, not label lookups or untyped scene nouns.
        layout = scene.get("fields",{}).get("layout",{}).get("value")
        anchors = {a["id"]:a for a in layout.get("anchors",[])} if isinstance(layout,dict) else {}
        for key in sorted(_OBJECT_SLOTS[method_id] & params.keys()):
            ref = params[key]
            if not isinstance(ref,str) or not ref.startswith("anchor:"):
                issues.append(_reason("ATLAS_VISIBLE_BINDING_REQUIRED",key,
                    "需要实际可见锚点的明确 anchor:ID 引用，不能用示例或自由文本确认光路。"))
            elif anchors.get(ref[7:],{}).get("keep",True) is False:
                issues.append(_reason("ATLAS_VISIBLE_BINDING_REQUIRED",key, "非保留锚点不能证明承光关系。"))
        hard, pending = slot_evidence(scene,method_id,params,inventory)
        issues.extend(hard)
        issues.extend(pending)
        issues.extend(hidden_binding_conflicts(scene,{"id":method_id},params))
        issues.extend(_filtered_patch_negative_conflicts(scene, params, inventory))
        active = scene.get("fields",{}).get("light",{})
        if active.get("status") in {"specified","inherited","variable"} and active.get("source") != "method:"+method_id:
            issues.append(_reason("LIGHT_CARRIER_AUTHOR_LIGHT","light",
                "先由作者确认并修订已有光线；此载体手法不会替换已有作者光线。"))
        return issues
    if method_id in RATIO_METHODS:
        blockers,reviews=ratio_method_evidence(scene,method_id,params,inventory)
        return blockers+reviews+hidden_binding_conflicts(scene,{"id":method_id},params)
    if method_id==COUNTERWEIGHT:
        inventory=_binding_inventory(scene) if inventory is None else inventory
        blockers,reviews=counterweight_evidence(scene,params,inventory)
        # A scene without a designed layout can still hold explicitly authored
        # draft prose. Once a layout exists, a recipe cannot invent new weights.
        if any(r["kind"]=="layout_anchor" for r in inventory) or any(
                isinstance(params.get(k),str) and params[k].startswith(("anchor:","subject:","object:","reflection:")) for k in ("mass","counter")):
            blockers.extend(reviews)
        return blockers+hidden_binding_conflicts(scene,{"id":method_id},params)
    if method_id not in (TRIANGLE, "atl-04-05aa77ec19ba"):
        return []
    from .frame_visibility import subject_part_visible
    from .visual_method_witness import visible_actors
    inventory = _binding_inventory(scene) if inventory is None else inventory
    blockers = []
    if method_id == TRIANGLE:
        visible = visible_actors(scene) & {o["id"] for o in inventory if o["kind"] == "declared_subject" and not o["hidden"]}
        if params.get("vertex_subject") == "两人共同关注的物件" and len(visible) < 2:
            blockers.append(_reason("ATLAS_VISIBLE_ACTOR_REQUIRED", "vertex_subject",
                                    "此示例须有两位实际在画人物；否则明确选择非人物焦点。", method_id=method_id,
                                    visible_actors=len(visible), required_actors=2))
        if params.get("opposite_pair") == "两个人物的脸部":
            faces = {a for a in visible if subject_part_visible(scene, a, "face")}
            if len(faces) < 2:
                blockers.append(_reason("ATLAS_VISIBLE_FACE_REQUIRED", "opposite_pair",
                                        "此示例须有两位实际可见的脸部；否则明确选择另两个焦点。", method_id=method_id,
                                        visible_actors=len(faces), required_actors=2))
    blockers.extend(hidden_binding_conflicts(scene, {"id": method_id}, params))
    hard, _ = slot_evidence(scene, method_id, params, inventory)
    blockers.extend(hard)
    for key in sorted(_OBJECT_SLOTS.get(method_id, ()) & params.keys()):
        matches = _matches([o for o in inventory if not o["hidden"]], params[key])
        if len({_identity(o) for o in matches}) > 1:
            blockers.append(_reason("ATLAS_VISIBLE_BINDING_REQUIRED", key,
                                    "多个不同在画实体匹配同一称呼；请明确唯一引用。", method_id=method_id,
                                    references=sorted({_identity(o) for o in matches})))
    return blockers


def project_bound_method(scene, result):
    """Render a *known exact* ID as its actual visual label, preserving the
    original selection in the recommendation receipt. Free-text recipes and
    unresolved explicit namespaced references cannot leak as prose.
    """
    keys = _OBJECT_SLOTS.get(result.get("id"), set())
    if not keys:
        return result
    params = result["parameters"]
    pending = {key: params[key] for key in keys & params.keys()
               if isinstance(params[key], str) and params[key].startswith(("anchor:", "subject:", "object:", "reflection:"))}
    if not pending:
        return result
    inventory = [row for row in _binding_inventory(scene) if not row["hidden"]]
    readable = dict(params)
    for key, ref in pending.items():
        matches = _matches(inventory, ref)
        if len({_identity(o) for o in matches}) != 1:
            from .core.domain_errors import OperationError
            raise OperationError("ATLAS_VISIBLE_BINDING_REQUIRED", "明确的实体引用尚未唯一绑定在画实体。",
                                 path="params."+key, reference=ref)
        exact = next((o for o in matches if o["reference"] == ref and o["label"] != ref), None)
        # Bare subject reference may share an identity with a role-qualified
        # layout anchor. Use an explicit cast label first, then that anchor.
        candidates = list(dict.fromkeys(o["label"] for o in matches if o["label"] != ref
                                        and not o["label"].startswith(("anchor:", "subject:", "object:", "reflection:"))))
        if exact and exact["label"] in candidates:
            readable[key] = exact["label"]
        elif len(candidates) == 1:
            readable[key] = candidates[0]
        elif ref.startswith("subject:") and len(scene_actor_ids(scene)) == 1:
            readable[key] = "人物"
        else:
            from .core.domain_errors import OperationError
            raise OperationError("ATLAS_BINDING_LABEL_REQUIRED", "明确引用缺少唯一可读称呼；请先声明标签。",
                                 path="params."+key, reference=ref)
        # Unique ref does not imply unique model-facing label. Two distinct
        # anchors called 石栏 cannot be distinguished once IDs are removed.
        aliases={_identity(o) for o in _matches(inventory,readable[key])}
        if len(aliases)>1:
            from .core.domain_errors import OperationError
            raise OperationError("ATLAS_BINDING_LABEL_REQUIRED", "多个不同实体共用称呼；请明确区分可读标签。",
                                 path="params."+key, reference=ref, label=readable[key])
    if readable == params:
        return result
    from .methods import render_method
    return render_method(result["id"], readable)


def registered_binding_matches(path, text, source):
    """Recover only source-qualified canonical recipes containing raw refs."""
    if not isinstance(text,str) or not isinstance(source,str) or not any(
            marker in text for marker in ("anchor:", "subject:", "object:", "reflection:")):
        return []
    from .linked_method_contract import _matches
    from .methods import _get
    candidates=[]
    for tok in source.split(" + "):
        if not tok.startswith("method:"):
            continue
        identity=tok.removeprefix("method:")
        if identity not in _OBJECT_SLOTS or _get(identity)["target"] != path:
            continue
        matches, complete = _matches(identity,text,parameters=True)
        if complete:
            for start,stop,params in matches:
                if any(isinstance(params.get(k),str) and params[k].startswith(
                        ("anchor:","subject:","object:","reflection:")) for k in _OBJECT_SLOTS[identity]):
                    row=(start,stop,identity,params)
                    if row not in candidates:candidates.append(row)
    candidates.sort(key=lambda row:row[0])
    if any(a[1]>b[0] for a,b in zip(candidates,candidates[1:])):
        return []
    return candidates


def validate_filtered_patch_value(scene, value, source):
    """A carrier-bound light recipe exclusively owns its complete text.

    It cannot safely combine with another light recipe: the three anchors are
    the sole declared transport path, and the template excludes extra sources.
    Legacy user prose is not interpreted. A registered raw-ID recipe is not
    ordinary user prose even if its source marker has been lost.
    """
    from .linked_method_contract import _matches
    from .core.domain_errors import OperationError
    token = "method:" + FILTERED_PATCHES
    owned = isinstance(source, str) and token in {part.strip() for part in source.split(" + ")}
    text = value.get("description") if isinstance(value, dict) else value
    if not owned:
        if not isinstance(text, str) or "anchor:" not in text:
            return
        matches, _ = _matches(FILTERED_PATCHES, text, parameters=True)
        if not any(any(isinstance(v, str) and v.startswith("anchor:") for v in params.values())
                   for _, _, params in matches):
            return
    if source != token or not isinstance(value, str):
        raise OperationError("ATLAS_VISIBLE_BINDING_REQUIRED",
            "载体光路方法须独占完整光线文字及对应来源；不能以结构对象、混合来源或无来源文字代替。",
            path="light")
    matches, complete = _matches(FILTERED_PATCHES, value, parameters=True)
    if not complete or len(matches) != 1 or matches[0][:2] != (0, len(value)):
        raise OperationError("ATLAS_VISIBLE_BINDING_REQUIRED",
            "光路方法缺少唯一完整的绑定参数，或混入了其他光线文字。", path="light")
    params = matches[0][2]
    if issues := actual_slot_blockers(scene, FILTERED_PATCHES, params):
        issue = issues[0]
        raise OperationError(issue["code"], issue["message"], path=issue["path"])


def project_registered_binding_text(scene, path, text, source):
    """Presentation-only round-trip of old raw binding text. The source
    SceneSpec and fingerprint retain the exact original instruction.
    """
    from .methods import render_method
    if path == "light":
        validate_filtered_patch_value(scene, text, source)
    markers=("anchor:","subject:","object:","reflection:")
    has_raw=path=="composition" and isinstance(text,str) and any(m in text for m in markers)
    owned=has_raw and isinstance(source,str) and "method:"+COUNTERWEIGHT in source.split(" + ")
    ratio_owned=has_raw and isinstance(source,str) and any("method:"+identity in source.split(" + ") for identity in RATIO_METHODS)
    if has_raw:
        from .linked_method_contract import _matches
        from .core.domain_errors import OperationError
        for identity in RATIO_METHODS:
            matches,_=_matches(identity,text,parameters=True)
            if (not isinstance(source,str) or "method:"+identity not in source.split(" + ")) and any(
                    any(isinstance(p.get(k),str) and p[k].startswith(markers) for k in ("primary","secondary"))
                    for _,_,p in matches):
                raise OperationError("ATLAS_VISIBLE_BINDING_REQUIRED","比例构图锚点引用须保留登记手法来源。",path=path)
    if has_raw and not owned:
        from .linked_method_contract import _matches
        matches,_=_matches(COUNTERWEIGHT,text,parameters=True)
        if any(any(isinstance(p.get(k),str) and p[k].startswith(markers) for k in ("mass","counter"))
               for _,_,p in matches):
            from .core.domain_errors import OperationError
            raise OperationError("COUNTERWEIGHT_REFERENCE_SOURCE_REQUIRED","配重锚点引用需保留登记手法来源，不能以无来源文字替代。",path=path)
    for start,stop,identity,params in reversed(registered_binding_matches(path,text,source)):
        result=project_bound_method(scene,render_method(identity,params))
        instruction=result["instruction"]
        if identity==COUNTERWEIGHT:
            blockers,reviews=counterweight_evidence(scene,params)
            if not blockers and not reviews:
                instruction=instruction.replace(f"小砝码宽度约占画面 {params['size']}%，","配重保持既有较小轮廓与占比，")
        text=text[:start]+instruction+text[stop:]
    if ratio_owned and any(marker in text for marker in markers):
        from .core.domain_errors import OperationError
        raise OperationError("ATLAS_VISIBLE_BINDING_REQUIRED","比例构图引用缺少完整登记见证。",path=path)
    if owned and any(marker in text for marker in markers):
        from .core.domain_errors import OperationError
        raise OperationError("COUNTERWEIGHT_REFERENCE_SOURCE_REQUIRED","配重引用缺少完整登记见证；请重选相容手法。",path=path)
    return text


# The historical standard-lens recipe has unconditional human body wording.
# It is renderable on an actorless scene but is not a scene-confirmed product
# recommendation. Do not alter its legacy render text here.
_FIXED_HUMAN_WORDING={'atl-01-3ebfb6c88887','atl-09-6af9411c6431','ds-singleframe-narrow-light-band'}


def string_slots(method):
    roles=set(method_requirements(method).get('actor_parameters',[]))
    return {k for k,p in method['params'].items() if p['type']=='string'
            and k not in roles and k not in _PORTABLE.get(method['id'],set())}


def catalog_coverage(methods):
    return {'catalog_methods':len(methods),'methods_with_unresolved_text_slots':sum(bool(string_slots(m)) for m in methods.values()),
            'reviewed_portable_text_methods':len(_PORTABLE),'methods_with_explicit_actor_enum_requirements':len(ACTOR_CHOICES),
            'methods_with_object_suggestions':len(_OBJECT_SLOTS),'scope':'catalog slot policies, not pixel or semantic coverage'}


def _reason(code,key,message,**details):
    return {'code':code,'path':'params.'+key if key else 'method','message':message,**details}


def pending_bindings(scene,method,selected,hints):
    if scene is None:return []
    slots=string_slots(method)
    if method['id']=='atl-24-c3831e358467' and selected.get('pattern',method['params']['pattern']['default'])=='无':
        slots=slots-{'placement'}
    rows=[_reason('CATALOG_BINDING_REQUIRED',key,'该作者示例文本不代表当前场景中已经存在此实体/动作；请明确绑定。')
          for key in sorted(slots-selected.keys()-hints.keys())]
    if method['id'] in _FIXED_HUMAN_WORDING and not scene_actor_ids(scene):
        rows.append(_reason('CATALOG_TEMPLATE_REVIEW_REQUIRED',None,'旧配方固定包含人体比例措辞；无人题材需先核对或另选适合的手法。'))
    if 'camera_look' in method:
        roles=set(method_requirements(method).get('actor_parameters',[]))
        rows.extend(_reason('CATALOG_BINDING_REQUIRED',key,'局部肤质区域须明确指定，不自动使用默认部位。')
                    for key in method['camera_look']['required_explicit_parameters'] if key not in selected and key not in roles)
    return rows


def _subject_hint(fields: dict, identity: str) -> str | None:
    """人类语指代：外观描述的第一个片段，避免机器 ref（subject:x）进提示词。"""
    entry = fields.get(f"subjects.{identity}.appearance")
    if isinstance(entry, dict) and isinstance(entry.get("value"), str):
        hint = entry["value"].split("，")[0].split(",")[0].strip()
        if hint:
            return hint[:24]
    return None


def enum_pending(scene,method,values,selected):
    if scene is None:return []
    return [_reason('CATALOG_BINDING_REQUIRED',k,'该枚举指定了具体场景示例，请明确确认。') for k,options in _ENUM_EXEMPLARS.get(method['id'],{}).items()
            if k not in selected and values.get(k) in options
            and not (values.get(k)=='核心道具' and scene.get('fields',{}).get('product',{}).get('status') in {'specified','inherited','variable'})]


def _binding_inventory(scene):
    """Exact declared entities/anchors and frame-local exclusion, not prose matching."""
    from .frame_visibility import excluded_anchor_ids, _scopes
    from .global_layout_controls import _bindings, _declared_entity_tokens, _structure
    fields,layout,anchors,blocking,subjects,controls=_structure(scene)
    excluded=excluded_anchor_ids(scene)
    excluded_refs=_declared_entity_tokens(fields,'excluded')
    hidden={actor for actor,scope in _scopes(scene).items() if scope.get('mode')=='offscreen'}
    bindings=_bindings(anchors,controls);options=[]
    for i,row in enumerate(layout.get('anchors',[])):
        identity=row['id'];ref='anchor:'+identity;bound=bindings.get(identity)
        # Exact direct-object and reflection bindings are different frame carriers.
        invisible=identity in excluded or bound in excluded_refs or bound in {'subject:'+a for a in hidden}
        options.append({'kind':'layout_anchor','id':identity,'label':row['label'],'value':row['label'],
                        'source':f'fields.layout.value.anchors.{i}.label','layer':row.get('layer'),
                        'subject':row.get('subject'),'binding':bound,'reference':ref,'hidden':invisible,
                        'role':row.get('role'),'box':row.get('box')})
    for identity,row in sorted(blocking.get('objects',{}).items()):
        ref='object:'+identity
        options.append({'kind':'declared_object','id':identity,'label':row['label'],'value':row['label'],
                        'source':f'production.blocking.objects.{identity}.label','reference':ref,'hidden':ref in excluded_refs})
    for identity in sorted(subjects):
        ref='subject:'+identity;cast=scene.get('production',{}).get('cast',{}).get(identity,{})
        label=cast.get('label') or _subject_hint(fields, identity) or ref
        options.append({'kind':'declared_subject','id':identity,'label':label,'value':label,
                        'source':f'production.cast.{identity}.label' if cast.get('label') else 'fields',
                        'reference':ref,'hidden':identity in hidden or ref in excluded_refs})
    product=fields.get('product',{})
    if product.get('status') in {'specified','inherited','variable'} and isinstance(product.get('value'),str):
        options.append({'kind':'authored_product','id':'product','label':product['value'],'value':product['value'],
                        'source':'fields.product.value','reference':'product','hidden':False})
    return options


def binding_options(scene,method,key):
    spec = slot_spec(method["id"], key)
    if scene is None or spec is None:return []
    # Keep the documented inventory shape for existing untyped slots; typed
    # slots expose the role evidence used by Atlas, not interchangeable nouns.
    inventory = _binding_inventory(scene)
    visible = [option for option in inventory if not option["hidden"]]
    options = [option for option in visible if _role_compatible(spec, option)]
    if method["id"] == COUNTERWEIGHT:
        from .visual_method_witness import lead_priority_anchor
        primary=lead_priority_anchor(scene,[r for r in inventory if not r["hidden"]])
        options=[]
        for a in _weight_anchors(scene,inventory):
            row={**a,"value":a["reference"],"status":"candidate"}
            if ((key=="mass" and primary and _identity(a)!=_identity(primary[0]))
                    or (key=="counter" and primary and _weight_pair_problem(primary[0],a))):
                row.update(status="conditional",reason="与既有首读或主次几何不相容；须先明确修订布局。")
            elif len({_identity(o) for o in _matches(visible,a["label"])})!=1:
                row.update(status="conditional",reason="多个不同实体共用可读标签；先明确区分标签。")
            options.append(row)
    elif method["id"] in RATIO_METHODS:
        options=[{**a,"value":a["reference"],"status":"candidate"} for a in
                 _ratio_method_anchors(scene,inventory,method["id"],key)
                 if len({_identity(r) for r in _matches(visible,a["label"])})==1]
    elif method["id"] == FILTERED_PATCHES:
        # This new method deliberately accepts exact anchor references only.
        # The selector value must therefore be the reference, not the label.
        # Filter independently unusable candidates with the same admission and
        # model-facing label constraints used by actual method application.
        options = [
            {**option, "value": option["reference"]}
            for option in options
            if option["kind"] == "layout_anchor"
            and not actual_slot_blockers(scene, FILTERED_PATCHES, {key: option["reference"]}, inventory)
            and not option["label"].startswith(("anchor:", "subject:", "object:", "reflection:"))
            and len({_identity(row) for row in _matches(visible, option["label"])}) == 1
        ]
    elif spec.role in ("line","opening","target"):
        # These are typed choices, not generic noun hints. Offer the exact
        # input token and annotate any known remaining review. An option
        # marked candidate is only locally usable, not whole-method ready.
        primary=None
        if method["id"]=="atl-04-05aa77ec19ba" and key=="destination":
            from .visual_method_witness import lead_priority_anchor
            primary=lead_priority_anchor(scene,visible)
        typed=[]
        for option in options:
            reference=option["reference"]
            value=reference if reference.startswith(("anchor:","subject:","object:","reflection:")) else option["label"]
            row={**option,"value":value,"status":"candidate"}
            if len({_identity(o) for o in _matches(visible,option["label"])})>1:
                row.update(status="conditional",reason="多个不同实体共用可读标签；先明确区分标签。")
            elif primary and _identity(option)!=_identity(primary[0]):
                row.update(status="conditional",reason="终点不是现有首读点；先确认或明确修订阅读顺序。")
            typed.append(row)
        options=typed
    return [{k:v for k,v in option.items() if k!='hidden' and (spec.role!='entity' or k not in ('role','box'))}
            for option in options][:24]


def leading_line_hints(scene, selected):
    """Propose exact existing carriers only with a declared primary reading.

    A scene noun, a lone human label or the existence of some edge is not an
    authored line→target relationship. Require a unique visible typed line,
    a resolved first-reading anchor and a compatible lower-edge region. The
    edge is a geometric design preference, not a measurement of an image.
    """
    from .visual_method_witness import lead_priority_anchor
    inventory = [row for row in _binding_inventory(scene) if not row["hidden"]]
    primary = lead_priority_anchor(scene,inventory)
    if primary is None:
        return {}
    target,_ = primary
    layout=scene["fields"].get("layout",{}).get("value")
    if not isinstance(layout,dict):
        return {}
    retained = {row["id"] for row in layout.get("anchors",[]) if row.get("keep",True)}
    lines=[row for row in inventory if row["kind"]=="layout_anchor"
           and row["id"] in retained and _carrier_role(row)=="line"]
    if len(lines)!=1 or target["id"] not in retained or not _role_compatible(
            slot_spec("atl-04-05aa77ec19ba","destination"),target):
        return {}
    line=lines[0]
    if _identity(line)==_identity(target):
        return {}
    for key,row in (("line_feature",line),("destination",target)):
        # Exact selected values stay the authority, including a different
        # destination. In that case the advisor must not supply an unrelated
        # carrier/edge preference as if the relationship were confirmed.
        if key in selected and {_identity(o) for o in _matches(inventory,selected[key])}!={_identity(row)}:
            return {}
        if len({_identity(o) for o in _matches(inventory,row["label"])})!=1:
            return {}
    x,y,w,h=line["box"]
    if y+h<2/3:
        return {}
    left=x<=.05+1e-9
    right=x+w>=.95-1e-9
    edge=("左右两侧边缘" if left and right else "左下边缘" if left
          else "右下边缘" if right else None)
    if edge is None:
        return {}
    return {"line_feature":line["reference"], "destination":target["reference"],
            "edge_start":edge}


def hidden_binding_conflicts(scene,method,selected):
    """Block only an exact, uniquely resolved hidden entity in a focal slot."""
    keys=_OBJECT_SLOTS.get(method['id'],set()) & selected.keys()
    if not keys:return []
    inventory=_binding_inventory(scene)
    issues=[]
    for key in sorted(keys):
        value=selected[key]
        if not isinstance(value,str):continue
        matches=[o for o in inventory if value in (o['label'],o['id'],o['reference'],o.get('binding'))]
        # An explicit namespaced ID resolves independently of a same-label
        # reflection. A direct binding and its own layout anchor share identity.
        if value.startswith(('anchor:','subject:','object:','reflection:')):
            matches=[o for o in matches if value in (o['reference'],o.get('binding'))]
        identities={o.get('binding') or o['reference'] for o in matches}
        if len(identities)==1 and matches and all(o['hidden'] for o in matches):
            issues.append(_reason('ADAPTIVE_BINDING_OUTSIDE_FRAME',key,'此焦点槽精确绑定了当前镜头明确出画的实体。',related_path='fields.framing.value',references=sorted(identities),binding_sources=sorted({o['source'] for o in matches})))
    return issues


def visible_choice_restrictions(scene,method,*,append=False):
    """Only registered visual requirements, never all interaction roles."""
    if scene is None:return {}
    from .visual_method_witness import EYE_THIRDS, EYE_LINES
    if method['id']==EYE_THIRDS:
        return {"subject_line": {line: issue for line in EYE_LINES
                                 if (issue := eye_room_blocker(scene, line))}}
    if "key_side" in method["params"]:
        from .portrait_cues import is_registered_portrait_light_method, required_primary_key_side
        if is_registered_portrait_light_method(method["id"]) and (side:=required_primary_key_side(scene,method["id"],append=append)):
            return {"key_side":{option:_reason("REGISTERED_KEY_POSITION_CONFLICT","key_side",
                "当前明确主光来向与该选择冲突；请选择与现有主光相容的方向，或明确修改创作意图。",
                required_side=side,related_path="fields.light")
                for option in method["params"]["key_side"].get("choices",[]) if option!=side}}
    if method['id']!='atl-02-1da560802298':return {}
    from .frame_visibility import _scopes, subject_part_visible
    scopes=_scopes(scene)
    visible={a for a in scene_actor_ids(scene) if scopes.get(a,{}).get('mode')!='offscreen'}
    facial=('face','eyes','left_eye','right_eye','brows','mouth')
    face_visible=any(any(subject_part_visible(scene,a,p) for p in facial) for a in visible)
    invalid={}
    if len(visible)<2 or not face_visible:
        invalid['只保留另一位主体可辨的表情']=_reason('ADAPTIVE_VISIBLE_FACE_REQUIRED','remaining_face','另一个可辨表情必须属于本镜实际可见的人物；画外角色不能满足。',related_path='fields.framing.value',visible_actors=len(visible))
    if not visible:
        invalid['所有脸部都不入画']=_reason('ADAPTIVE_VISIBLE_ACTOR_REQUIRED','remaining_face','匿名裁切仍需至少一个人物的局部实际入画。',related_path='fields.framing.value',visible_actors=0)
    return {'remaining_face':invalid}
