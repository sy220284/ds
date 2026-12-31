"""Normalized design guides, not measured object or image geometry."""
from __future__ import annotations
import math


def _diagonal(anchor):
    x,y=anchor; slope=-1 if x>=.5 else 1
    lo,hi=max(-x,-y if slope==1 else y-1),min(1-x,1-y if slope==1 else y)
    return [[round(x+lo,10),round(y+slope*lo,10)], [round(x+hi,10),round(y+slope*hi,10)]]


def guides(identities, anchor):
    """Explicit normalized guides only for mathematical skeletons. For a
    scene-dependent relation, give an abstract visual attachment route.
    """
    out=[]
    for identity in identities:
        vertical=[];horizontal=[];lines=[];role_path=[]
        if identity=='thirds':vertical=horizontal=[1/3,2/3]
        elif identity=='five-grid':vertical=horizontal=[.2,.4,.6,.8]
        elif identity=='centered':vertical=[.5];horizontal=[.5]
        elif identity=='golden-ratio':vertical=horizontal=[(3-math.sqrt(5))/2,(math.sqrt(5)-1)/2]
        elif identity=='diagonal':lines=[_diagonal(anchor)]
        elif identity=='dynamic-symmetry':lines=[[[0,0],[1,1]],[[0,1],[1,0]]]
        elif identity=='harmonious-triangle':lines=[[[0,0],[1,1]],[[0,1],[.5,.5]],[[1,0],[.5,.5]]]
        elif identity=='grid':vertical=horizontal=[.25,.5,.75]
        elif identity=='triangular':role_path=['primary_apex','supporting_anchor','supporting_anchor']
        elif identity=='leading-lines':role_path=['existing_line','primary_anchor']
        elif identity=='radial':role_path=['existing_lines','shared_primary_anchor']
        elif identity in ('s-curve','c-curve','z-path','closed-loop','l-frame','t-junction','v-convergence'):role_path=['existing_entry','main_anchor','secondary_read']
        elif identity=='frame-within':role_path=['existing_frame_boundary','primary_anchor']
        elif identity in ('rhythm','break-rhythm'):role_path=['existing_repeat','visual_emphasis']
        elif identity in ('negative-space','asymmetric','corner-balance','open-close','count-white'):role_path=['primary_visual_mass','existing_or_empty_support_region']
        elif identity=='figure-ground':role_path=['primary_outline','existing_background_region']
        else:role_path=['primary_anchor','existing_visual_relation']
        out.append({'technique':identity,'scope':'design_guide_not_measured_scene','main_anchor':list(anchor),
                    'vertical_guides':list(vertical),'horizontal_guides':list(horizontal),'line_segments':lines,'role_path':role_path})
    return out


def light_vector(azimuth:float,elevation:float) -> list[float]:
    """Camera-relative +x right, +y up, +z toward camera; direction to light."""
    a=math.radians(azimuth%360);e=math.radians(elevation%360)
    return [round(math.sin(a)*math.cos(e),10),round(math.sin(e),10),round(math.cos(a)*math.cos(e),10)]


def visual_weights(priority):
    """Relative visual weighting targets, not pixel areas or predicted saliency."""
    return dict(zip(('primary','support','quiet'),{'dominant':(.68,.22,.10),'balanced':(.58,.30,.12),'environment':(.52,.32,.16)}[priority]))


def color_weights(relationship):
    """Area intent for primary/support/accent; no new colors or color measurement."""
    weights={'achromatic':(.65,.30,.05),'analogous':(.60,.30,.10),'complementary':(.65,.25,.10),
             'split-complement':(.62,.27,.11),'triadic':(.58,.30,.12),'tone-on-tone':(.70,.24,.06),
             'accent':(.70,.23,.07),'warm-cool':(.62,.28,.10),'neutral':(.72,.23,.05),'simultaneous':(.64,.28,.08),'value-bands':(.62,.28,.10)}
    return dict(zip(('dominant','support','accent'),weights[relationship]))
