"""Opt-in single-frame space/perception method guards.

Checks apply to declared construction targets only, never generated pixels.
The ordinary scene path and existing methods remain unchanged.
"""
from copy import deepcopy
import re

PREFIX = 'ds-spatial-'
PROJECTIONS = {
    PREFIX+'parallel-projection':'orthographic',
    PREFIX+'isometric-projection':'orthographic',
    PREFIX+'oblique-projection':'oblique',
}
_ACTIVE = {'specified','inherited','variable'}
_SOURCE = re.compile(r'(?:^| \+ )method:(ds-spatial-[a-z-]+)(?=$| \+ )')


def validate_parameters(identity, values):
    """Supplement the method engine's scalar and pairwise checks."""
    from .methods import MethodError
    def reject(parameter, message):
        raise MethodError('CONSTRAINT_FAILED',message,parameter,identity)
    if identity == PREFIX+'value-masses':
        if abs(sum(values[k] for k in ('dark_pct','mid_pct','light_pct'))-100)>1e-7:
            reject('dark_pct','暗、灰、亮面积须合计100%；这是画面目标，不是灯光能量。')
    elif identity == PREFIX+'parallel-projection':
        if values['scale']+2*values['margin']>1+1e-9:
            reject('scale','主体画高占比加上下留量超过画幅；减少主体占比或留边。')
    elif identity == PREFIX+'crystalline-balance':
        if not values['min_weight'] <= 1 <= values['max_weight']:
            reject('min_weight','重量范围须包含均值1，否则各区无法同时满足该范围。')
    elif identity == PREFIX+'layered-foreground':
        if values['opening']+(values['layers']-1)*values['offset']>1+1e-9:
            reject('opening','共同通道与逐层横向错位超出画宽；缩小错位或减少层数。')


def projection_value(result, current, *, append=False):
    """Merge an explicitly selected projection into focus without losing its owner.

    A pre-existing projection mismatch is an error, not permission to replace it.
    The caller still enforces field locks, N/A and the rest of SceneSpec.
    """
    from .methods import MethodError
    identity=result.get('id')
    model=PROJECTIONS.get(identity)
    if model is None:
        return result['instruction']
    value=deepcopy(current) if type(current) is dict else {}
    controls=value.setdefault('controls',{})
    existing=controls.get('projection')
    if existing is not None and existing.get('model') != model:
        raise MethodError('SPATIAL_PROJECTION_CONFLICT',
            'focus.controls.projection.model 与选用手法冲突；先明确修改投影模型，再应用手法。',
            'focus.controls.projection.model',identity)
    controls['projection']={'model':model}
    previous=value.get('description') if type(current) is dict else current
    # Focus text is about focus, and remains meaningful under a new projection.
    # Preserve it even without --append instead of deleting an authored target.
    value['description']=(previous+'；' if isinstance(previous,str) and previous else '')+result['instruction']
    return value


def construction_plan(identity, values):
    """Small explicit plans for machine consumers; no image observations."""
    from math import sin, cos, radians
    if identity not in PROJECTIONS and identity != PREFIX+'value-masses':
        return None
    plan={'evidence':'authored_intent','kind':identity.removeprefix(PREFIX)}
    if identity == PREFIX+'isometric-projection':
        plan.update(coordinate_space='short_edge_units; right/down positive',
                    origin_description=values['center'],
                    axis_vectors=[[round(values['axis_length']*cos(radians(a+values['rotation_deg'])),12),
                                   round(values['axis_length']*sin(radians(a+values['rotation_deg'])),12)]
                                  for a in (90,210,330)])
    elif identity == PREFIX+'oblique-projection':
        angle=radians(values['recede_angle']);scale=values['depth_scale']
        plan.update(coordinate_space='unit length in image plane; right/down positive',
                    front_axes=[[1,0],[0,1]],
                    receding_axis=[round(scale*cos(angle),12),round(-scale*sin(angle),12)])
    elif identity == PREFIX+'parallel-projection':
        plan.update(model='orthographic',view=values['view'],
                    subject_height_fraction=values['scale'],minimum_edge_margin=values['margin'])
    else:
        plan.update(relative_value_range=[0,100],
                    boundaries=[values['dark_ceiling'],values['light_floor']],
                    area_targets={k:values[k+'_pct']/100 for k in ('dark','mid','light')},
                    focal_region=values['focal'],max_light_islands=values['light_islands'])
    return plan


def _value(fields,key):
    f=fields.get(key)
    return f.get('value') if type(f) is dict and f.get('status') in _ACTIVE else None


def validate_selected_methods(fields):
    """Detect hard declared incompatibilities after apply/revise/compose/compile."""
    if type(fields) is not dict:
        return []
    selected={}
    for path,field in fields.items():
        if type(field) is not dict or field.get('status') not in _ACTIVE or field.get('value') is None:
            continue
        source=field.get('source','')
        if isinstance(source,str):
            for hit in _SOURCE.finditer(source):
                selected[hit[1]]=path
    if not selected:
        return []
    issues=[]
    def issue(code,path,msg):
        issues.append({'severity':'error','code':code,'path':'fields.'+path,'message':msg})
    projection_keys=set(selected)&PROJECTIONS.keys()
    focus=_value(fields,'focus')
    controls=focus.get('controls',{}) if type(focus) is dict else {}
    p=controls.get('projection',{}) if type(controls) is dict else {}
    model=p.get('model') if type(p) is dict else None
    for key in sorted(projection_keys):
        if model!=PROJECTIONS[key]:
            issue('SPATIAL_PROJECTION_CONFLICT','focus',
                  '所选平行/斜投影手法与 focus.controls.projection.model 不一致；请明确保留哪种投影。')
    # Whole-frame photography is a deliberately explicit structured claim.
    # Local photography, quoted text, or ambiguous natural-language style is not inferred.
    if projection_keys:
        for path in ('style','aesthetics','post'):
            value=_value(fields,path)
            if (type(value) is dict and value.get('scope')=='whole_frame'
                    and value.get('render_medium')=='photography'):
                issue('SPATIAL_PROJECTION_MEDIUM_CONFLICT',path,
                      '严格正交/斜投影不能作为普通相机实拍；选择插画/三维渲染，或撤掉严格投影而只保留近似构图。')
    if PREFIX+'deep-space' in selected and model in ('orthographic','oblique'):
        issue('SPATIAL_DEPTH_PROJECTION_CONFLICT','depth_organization',
              '深空间配方要求同尺寸参照近大远小，与已声明的平行投影等尺度冲突；改用透视投影或取消尺度递减要求。')
    if PREFIX+'flat-space' in selected and PREFIX+'deep-space' in selected:
        issue('SPATIAL_DEPTH_CONFLICT','depth_organization',
              '同一区域不能同时应用全幅平面压缩与深空间尺度递进；只保留一种或分别手写明确局部范围。')
    return issues
