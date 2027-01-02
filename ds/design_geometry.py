"""Normalized design guides, not measured object or image geometry."""
from __future__ import annotations
import math
import re
from typing import Any


def _diagonal(anchor):
    x,y=anchor; slope=-1 if x>=.5 else 1
    lo,hi=max(-x,-y if slope==1 else y-1),min(1-x,1-y if slope==1 else y)
    return [[round(x+lo,10),round(y+slope*lo,10)], [round(x+hi,10),round(y+slope*hi,10)]]


# One ratio source for mathematical guides and unlocked anchor planning.
ANCHOR_GUIDES={
    'thirds':(1/3,2/3),
    'five-grid':(.2,.4,.6,.8),
    'centered':(.5,),
    'golden-ratio':((3-math.sqrt(5))/2,(math.sqrt(5)-1)/2),
}


def preferred_anchor_fraction(identity):
    return min(v for v in ANCHOR_GUIDES[identity] if v>=.5)


def _armature(identity,aspect):
    # Orthogonal projections of the remaining corners onto a physical
    # rectangular diagonal. Compute the reciprocal ratio before squaring
    # so a legitimate very wide/tall canvas does not overflow.
    inv=1/aspect if aspect>=1 else aspect
    small=inv*inv/(1+inv*inv)
    t=small if aspect>=1 else 1-small
    u=1-t
    main=[[0,0],[1,1]]
    reciprocal=[[[0,1],[t,t]],[[1,0],[u,u]]]
    if identity=='harmonious-triangle':return [main,*reciprocal]
    second=[[0,1],[1,0]]
    if t==u:return [main,second]
    return [main,second,*reciprocal,[[0,0],[t,u]],[[1,1],[u,t]]]


def guides(identities, anchor, aspect=1):
    """Explicit normalized guides only for mathematical skeletons. For a
    scene-dependent relation, give an abstract visual attachment route.
    """
    out=[]
    for identity in identities:
        vertical=[];horizontal=[];lines=[];role_path=[]
        if identity in ANCHOR_GUIDES:vertical=horizontal=ANCHOR_GUIDES[identity]
        elif identity=='diagonal':lines=[_diagonal(anchor)] if anchor is not None else []
        elif identity in ('dynamic-symmetry','harmonious-triangle'):lines=_armature(identity,aspect)
        elif identity=='grid':vertical=horizontal=[.25,.5,.75]
        elif identity=='triangular':role_path=['primary_apex','supporting_anchor','supporting_anchor']
        elif identity=='leading-lines':role_path=['existing_line','primary_anchor']
        elif identity=='radial':role_path=['existing_lines','shared_primary_anchor']
        elif identity in ('s-curve','c-curve','z-path','closed-loop','l-frame','t-junction','v-convergence'):role_path=['existing_entry','main_anchor','secondary_read']
        elif identity=='frame-within':role_path=['existing_frame_boundary','primary_anchor']
        elif identity in ('rhythm','break-rhythm'):role_path=['existing_repeat','visual_emphasis']
        elif identity in ('negative-space','asymmetric','corner-balance','open-close','count-white'):role_path=['primary_visual_mass','existing_or_empty_support_region']
        elif identity=='figure-ground':role_path=['primary_outline','existing_background_region']
        elif identity in ('axial-symmetry','rotational-symmetry'):role_path=['common_domain_center','corresponding_authored_anchors']
        elif identity=='concentric':role_path=['common_center','nested_existing_boundaries']
        elif identity=='spiral':role_path=['existing_turning_route','declared_center']
        elif identity=='cross-path':role_path=['existing_crossing_routes','intersection_read_region']
        elif identity=='outward-radial':role_path=['common_origin','separate_outgoing_routes']
        elif identity=='register-bands':role_path=['existing_bands','local_read_groups']
        elif identity=='tessellation':role_path=['declared_domain','existing_closed_tile_boundaries']
        elif identity=='recursive-similarity':role_path=['existing_parent_layout','similar_nested_layout']
        else:role_path=['primary_anchor','existing_visual_relation']
        out.append({'technique':identity,'scope':'design_guide_not_measured_scene','main_anchor':list(anchor) if anchor is not None else None,
                    'vertical_guides':list(vertical),'horizontal_guides':list(horizontal),'line_segments':lines,'role_path':role_path})
    return out


def light_vector(azimuth:float,elevation:float) -> list[float]:
    """Camera-relative +x right, +y up, +z toward camera; direction to light."""
    a=math.radians(azimuth%360);e=math.radians(elevation%360)
    return [0. if abs(v)<1e-15 else v for v in (math.sin(a)*math.cos(e),math.sin(e),math.cos(a)*math.cos(e))]


def visual_weights(priority):
    """Relative visual weighting targets, not pixel areas or predicted saliency."""
    if priority in {'polycentric','distributed'}:return {}
    return dict(zip(('primary','support','quiet'),{'dominant':(.68,.22,.10),'balanced':(.58,.30,.12),'environment':(.52,.32,.16)}[priority]))


def color_weights(relationship):
    """Area intent for primary/support/accent; no new colors or color measurement."""
    # A four-role hue geometry does not prescribe area distribution.
    if relationship=='tetradic':return {}
    weights={'achromatic':(.65,.30,.05),'analogous':(.60,.30,.10),'complementary':(.65,.25,.10),
             'split-complement':(.62,.27,.11),'triadic':(.58,.30,.12),'tone-on-tone':(.70,.24,.06),
             'accent':(.70,.23,.07),'warm-cool':(.62,.28,.10),'neutral':(.72,.23,.05),'simultaneous':(.64,.28,.08),'value-bands':(.62,.28,.10)}
    return dict(zip(('dominant','support','accent'),weights[relationship]))


def issue(code: str, path: str, message: str, severity: str='error') -> dict:
    return {'code':code,'path':path,'severity':severity,'message':message}


def number(v: Any) -> bool:
    if type(v) not in (int,float):return False
    try:return math.isfinite(v)
    except OverflowError:return False


def vector(v: Any, size: int) -> bool:
    return isinstance(v,list) and len(v)==size and all(number(x) for x in v)


def ratio(v: Any) -> bool:
    if not isinstance(v,str):return False
    m=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*[:：/]\s*(\d+(?:\.\d+)?)\s*',v)
    return bool(m and all(math.isfinite(float(x)) and float(x)>0 for x in m.groups())
                and math.isfinite(float(m.group(1))/float(m.group(2))) and float(m.group(1))/float(m.group(2))>0)


def physical_direction(a,b,aspect):
    """Unit direction in canvas physical proportions, for distinct points."""
    dx,dy=b[0]-a[0],b[1]-a[1]
    scale=max(abs(dx),abs(dy))
    x,y=dx/scale,dy/scale
    if aspect<1:x*=aspect
    else:y/=aspect
    norm=math.hypot(x,y)
    return x/norm,y/norm


def interior_point(a,b,p):
    """Interior segment witness with a scale-relative collinearity test."""
    u=[b[0]-a[0],b[1]-a[1]]
    i=0 if abs(u[0])>=abs(u[1]) else 1
    if not min(a[i],b[i])<p[i]<max(a[i],b[i]):return False
    t=(p[i]-a[i])/u[i]
    j=1-i
    return abs((p[j]-a[j])/abs(u[i])-t*(u[j]/abs(u[i])))<=1e-8


def equal(a: Any,b: Any) -> bool:
    return abs(a-b)<1e-8 if number(a) and number(b) else a==b


def box_violation(b: Any) -> bool:
    return not vector(b,4) or b[2]<=0 or b[3]<=0 or b[0]<0 or b[1]<0 or b[0]+b[2]>1+1e-9 or b[1]+b[3]>1+1e-9
