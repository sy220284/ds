"""Explicit applicability facts for the advisor, not a new scene-edit API."""
from __future__ import annotations

import math

from .global_scene_controls import effective_projection_model
from .spatial_perception import PROJECTIONS
from .actor_applicability import actor_path_parts, resolve_method_path
from .frame_visibility import field_frame_visible, project_frame
from .method_optics import _CAPTURES, _FOCAL_PLANES
from .production import capture_conflicts
from .typed_field_policy import lost_typed_keys

_ACTIVE = {'specified','inherited','variable'}


def _value(fields,path):
    row=fields.get(path,{})
    return row.get('value') if row.get('status') in _ACTIVE else None


def _issue(code,path,message,**details):
    return {'code':code,'path':path,'message':message,**details}


def capture_reference(scene,method_id):
    """Use only the shared typed capture contract, never motion prose."""
    if scene is None or method_id not in _CAPTURES:return None
    fields=scene['fields']
    motion=_value(fields,'motion')
    controls=motion.get('controls',{}) if isinstance(motion,dict) else {}
    value=controls.get('capture',{})
    production=scene.get('production',{}).get('capture',{})
    return _CAPTURES[method_id],{**production,**value}


def capture_hints(scene,method_id):
    ref=capture_reference(scene,method_id)
    if ref is None:return {}
    (key,reciprocal,_),value=ref
    if 'shutter_seconds' not in value:return {}
    seconds=value['shutter_seconds']
    preferred=1/seconds if reciprocal else seconds
    return {key:round(preferred) if reciprocal else preferred} if math.isfinite(preferred) else {}


def parameter_hints(scene,method,subject):
    """Prefer existing active typed linked values, never guess from prose."""
    hints=capture_hints(scene,method['id'])
    if scene is None:return hints
    from .methods import MethodError, _validate_value
    if method['id']=='atl-01-3ebfb6c88887':
        from .adaptive_bindings import binding_options
        backgrounds=[r for r in binding_options(scene,method,'background_clue') if r.get('layer')=='background' and not r.get('subject') and 'subject:' not in (r.get('binding') or '')]
        if len(backgrounds)==1:hints['background_clue']=backgrounds[0]['value']
    if method['id']=='atl-01-39129af7e1ef':
        value=_value(scene['fields'],'texture')
        if isinstance(value,str) and value.strip():hints['decisive_detail']=value
    for path,write in method.get('writes',{}).items():
        if not isinstance(write,dict) or 'param' not in write:continue
        key=write['param'];value=_value(scene['fields'],resolve_method_path(scene['fields'],path,subject))
        try:_validate_value(key,value,method['params'][key],method['id'])
        except MethodError:continue
        hints.setdefault(key,value)
    return hints


def capture_domain_conflict(scene,method,selected):
    ref=capture_reference(scene,method['id'])
    if ref is None:return []
    (key,reciprocal,intent),value=ref
    seconds=value.get('shutter_seconds')
    if seconds is None or key in selected:return []
    spec=method['params'][key]; lo,hi=spec['min'],spec['max']
    # Closest admissible value(s) to the declared time. capture_conflicts is
    # monotonic outside its tolerance, so if both adjacent integers/nearest
    # continuous value conflict, all remaining values conflict.
    target=1/seconds if reciprocal else seconds
    bounded=max(lo,min(hi,target))
    values={math.floor(bounded),math.ceil(bounded)} if spec['type']=='integer' else {bounded}
    if all(capture_conflicts(value,{'shutter_seconds':1/v if reciprocal else v,'motion_intent':intent}) for v in values):
        return [_issue('CAPTURE_METHOD_CONFLICT',f'params.{key}','方法允许的快门值域与明确成像参考没有交集。',related_path='production.capture.shutter_seconds' if 'shutter_seconds' in scene.get('production',{}).get('capture',{}) else 'fields.motion.value.controls.capture.shutter_seconds',registered_range={'min':lo,'max':hi},feasible=False)]
    return []


def context_summary(scene):
    from .actor_applicability import scene_actor_ids
    fields=scene['fields'];medium=[]
    for path in ('style','aesthetics','post'):
        value=_value(fields,path)
        if isinstance(value,dict) and value.get('scope')=='whole_frame' and value.get('render_medium'):
            medium.append(value['render_medium'])
    return {'profile':scene.get('profile'),'actor_count':len(scene_actor_ids(scene)),
            'whole_frame_medium':sorted(set(medium)), 'projection':effective_projection_model(fields),
            'series_context':bool(_value(fields,'continuity') is not None or scene.get('production',{}).get('timeline')),
            'scope':'single_frame; no cross_frame consistency claim'}


def context_conflicts(scene,method,selected,subject):
    """Proofs that do not depend on sampling unspecified parameters.

    Projection and visibility policies here concern suitability of the proposed
    frame, while dry-run still delegates all actual edits to canonical apply.
    """
    fields=scene['fields']; identity=method['id']
    model=effective_projection_model(fields)
    paths=[resolve_method_path(fields,p,subject) for p in (method['target'],*method.get('writes',{}))]
    if identity in PROJECTIONS:
        if model is not None and model != PROJECTIONS[identity]:
            return [_issue('SPATIAL_PROJECTION_CONFLICT','fields.focus.value.controls.projection.model','所选投影与已声明全幅投影冲突。')]
        for path in ('style','aesthetics','post'):
            value=_value(fields,path)
            if isinstance(value,dict) and value.get('scope')=='whole_frame' and value.get('render_medium')=='photography':
                return [_issue('SPATIAL_PROJECTION_MEDIUM_CONFLICT','fields.'+path,'全幅实拍与严格正交/斜投影冲突。')]
    if model in {'orthographic','oblique'} and set(paths)&{'camera.lens_mm','camera.focus_distance_m','camera.aperture','camera.circle_of_confusion_mm','camera.sensor'}:
        return [_issue('ADAPTIVE_PROJECTION_LENS_UNSUITABLE','fields.focus.value.controls.projection.model','已声明全幅正交/斜投影，不推荐普通摄影镜头参数。',related_paths=sorted(set(paths)&{'camera.lens_mm','camera.focus_distance_m','camera.aperture','camera.circle_of_confusion_mm','camera.sensor'}))]
    for path in paths:
        if not field_frame_visible(scene,path):
            return [_issue('ADAPTIVE_OUTSIDE_FRAME_SCOPE','fields.'+path,'该人物属性明确不在本镜可见范围内。',related_path='fields.framing.value')]
    # A plain-text primary always has the same shape regardless of parameter
    # choices. Reuse the actual typed owner protection for immutable shape loss.
    primary=paths[0]
    from .camera_look import camera_look_context_conflicts, independent_grain_method
    if proven := camera_look_context_conflicts(scene,method,selected):
        return proven
    grading_merge = primary == 'grading' and ('camera_look' in method or independent_grain_method(identity))
    if primary not in {'focus','motion','framing','continuity','interaction'} and actor_path_parts(primary) is None and not grading_merge:
        if lost:=lost_typed_keys(primary,_value(fields,primary),''):
            code={'light':'method_structured_light','palette':'method_structured_palette'}.get(primary,'method_structured_controls')
            return [_issue(code,primary,'文字配方不能替换已声明的结构化控制。',protected_keys=lost)]
    focus=_value(fields,'focus')
    if identity in _FOCAL_PLANES and isinstance(focus,dict):
        plane=focus.get('controls',{}).get('focal_plane',{})
        if plane and plane.get('mode')!=_FOCAL_PLANES[identity]:
            return [_issue('METHOD_FOCAL_PLANE_CONFLICT','fields.focus.value.controls.focal_plane','所选焦面与已声明焦面不同。')]
    if impossible:=capture_domain_conflict(scene,method,selected):
        return impossible
    ref=capture_reference(scene,identity)
    if ref is not None:
        (key,reciprocal,intent),value=ref
        incoming={'motion_intent':intent}
        if key in selected and type(selected[key]) in (int,float) and selected[key]>0:
            incoming['shutter_seconds']=1/selected[key] if reciprocal else selected[key]
        if conflict:=capture_conflicts(value,incoming):
            return [_issue('CAPTURE_METHOD_CONFLICT','fields.motion.value.controls.capture','已选手法/快门与现有成像参考冲突。',conflicting_keys=conflict)]
    return []


def preview_changes(before,after):
    """Report consequences, not a replacement scene; never mutate either."""
    from copy import deepcopy
    old,new=before['fields'],after['fields']
    changed=sorted(p for p in old.keys()|new.keys() if old.get(p)!=new.get(p))
    replaced=sorted(p for p in changed if _value(old,p) is not None and _value(old,p)!=_value(new,p))
    _,trace=project_frame(after)
    omitted={i['path'] for i in (trace or {}).get('omitted',[])}
    hidden=[p for p in changed if 'fields.'+p in omitted or not field_frame_visible(after,p)]
    return {'validation':'canonical_apply','changed_fields':changed,'replaced_active_fields':replaced,
            'new_fields':sorted(set(new)-set(old)),'omitted_changed_fields':hidden,
            'source_preserved':True,'changes':[{'path':p,'before':deepcopy(old.get(p)), 'after':deepcopy(new.get(p))} for p in changed]}
