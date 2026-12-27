"""Source-qualified single-frame technique compatibility, not prose guessing.

One primary viewpoint, crop and key-light scheme can coexist with multiple
complementary effects; distinct primary schemes cannot be appended into
one current exposure. Exact authored methods and actual kept actor boxes
are the only evidence used here.
"""
from __future__ import annotations

import re
from .core.numeric import finite_number
from .figure_scale import full_figure
from .actor_applicability import actor_owners

_ACTIVE={"specified","inherited","variable"}
_PRIMARY_GROUPS={
    "camera.angle": frozenset(("atl-03-0ed64c1f4d1f","atl-03-2797b6b61a18","atl-03-608b10a61e06",
        "atl-03-67d11c1aeedb","atl-03-8690c920810d","atl-03-948d90b1b3b0","atl-03-d32307c01fe0","atl-03-e12a8d997102")),
    "framing": frozenset(("atl-02-1da560802298","atl-02-30a5ac89867c","atl-02-3daa593fc128","atl-02-48403ac293d7",
        "atl-02-6c8fdaea6bfd","atl-02-9f5579e35c8b","atl-02-d75a4d2a92ee","atl-11-2509475749f0","atl-11-6477a78b0b25")),
    "light": frozenset(("atl-05-1d520a8d7878","atl-05-4d25c7c404fb","atl-05-64180b8145da","atl-05-6abebc6447ca",
        "atl-05-c808a8a8d8cf","atl-05-e7e9ee49d08d")),
    # Central symmetry's primary axis and a primary side-third eye position
    # cannot both be used by the same main reader. Leading lines, arcs and
    # other supporting composition roles are not made mutually exclusive.
    "composition": frozenset(("atl-04-82cdb3b49e65","atl-04-cf9e3946d821")),
}
_FULL_METHODS=frozenset(("atl-02-3daa593fc128","atl-02-6c8fdaea6bfd"))
_PARTIAL_METHODS=frozenset(("atl-02-30a5ac89867c","atl-02-48403ac293d7","atl-02-9f5579e35c8b",
                            "atl-02-d75a4d2a92ee","atl-11-2509475749f0","atl-11-6477a78b0b25"))
_PARTIAL_ROLES={"人物上半身","人物大腿以上","面部","头肩","人物头肩","人物局部"}


def _ids(row):
    source=row.get("source","") if isinstance(row,dict) else ""
    return tuple(m[1] for token in source.split(" + ") if (m:=re.fullmatch(r"method:([a-z0-9-]+)",token))) if isinstance(source,str) else ()


def selection_primary_conflicts(selections, scene=None):
    """A set of mutually exclusive whole-frame methods cannot be solved by binding."""
    multiple_actors = isinstance(scene,dict) and len(actor_owners(scene.get("fields"))) > 1
    ids={row.get("id") for row in selections if isinstance(row,dict) and isinstance(row.get("id"),str)}
    return [{"severity":"error","code":"FRAME_SHOT_SCALE_CONFLICT" if path=="framing" else "METHOD_SINGLE_FRAME_PRIMARY_CONFLICT","path":"fields."+path,
             "message":"同一画面的主要景别、视角、构图轴或主光方案不能叠加相互竞争的完整配方；选择替换或互补效果。","method_ids":sorted(ids&group)}
            for path,group in _PRIMARY_GROUPS.items() if len(ids&group)>1 and not (path=="framing" and multiple_actors)]


def single_frame_method_issues(scene):
    fields=scene.get("fields",{})
    if not isinstance(fields,dict):return []
    issues=[]
    for path,group in _PRIMARY_GROUPS.items():
        # Global framing labels do not resolve the crop of each actor.
        # A foreground close-up and background full figure can coexist.
        if path=="framing" and len(actor_owners(fields))>1:continue
        row=fields.get(path,{})
        if not isinstance(row,dict) or row.get("status") not in _ACTIVE:continue
        active=[identity for identity in _ids(row) if identity in group]
        if len(set(active))>1:
            issues.append({"severity":"error","code":"FRAME_SHOT_SCALE_CONFLICT" if path=="framing" else "METHOD_SINGLE_FRAME_PRIMARY_CONFLICT","path":"fields."+path,
                           "message":"同一画面的主要景别、视角、构图轴或主光方案不能叠加相互竞争的完整配方；选择替换或改用互补的辅助效果。","method_ids":list(dict.fromkeys(active))})
    layout=fields.get("layout",{}); framing=fields.get("framing",{})
    if not isinstance(layout,dict) or layout.get("status") not in _ACTIVE or not isinstance(layout.get("value"),dict):return issues
    if not isinstance(framing,dict) or framing.get("status") not in _ACTIVE:return issues
    rows=layout["value"].get("anchors",[])
    if not isinstance(rows,list):return issues
    actors=[a for a in rows if isinstance(a,dict) and a.get("subject") and a.get("keep",True)]
    if len(actors)!=1:return issues  # no inference from one of several regions
    actor=actors[0]; ids=set(_ids(framing)); full=full_figure(actor)
    wrong=bool(ids&_PARTIAL_METHODS and full or ids&_FULL_METHODS and actor.get("role") in _PARTIAL_ROLES)
    box=actor.get("box"); value=framing.get("value")
    if (full and "atl-02-6c8fdaea6bfd" in ids and isinstance(box,list) and len(box)==4 and all(finite_number(n) for n in box)
            and isinstance(value,str) and (match:=re.match(r"人物高度约占画幅 (\d{1,2})%",value))):
        wrong=wrong or abs(box[3]-int(match[1])/100)>.02+1e-9
    if wrong:
        issues.append({"severity":"error","code":"METHOD_FRAMING_LAYOUT_CONFLICT","path":"fields.framing",
                       "message":"已选景别手法与当前必须完整保留的人物框冲突。请一起重构 layout 或改选兼容景别。","related_path":"fields.layout"})
    return issues
