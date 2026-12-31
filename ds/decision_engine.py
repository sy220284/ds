"""Deterministic, model-independent aesthetic decisions.

No natural-language parser, prompt renderer, content defaults, image IO, or
identity inference. Author/agent supplies visual intent and geometry expressly.
"""
from __future__ import annotations

import math
import re
from copy import deepcopy
from typing import Any
from .decision_catalog import AXES, BY_ID, FEATURES
from .design_geometry import guides, light_vector, visual_weights, color_weights

OBJECTIVES = ('balanced','subject-led','environment-led','intimate','dynamic','quiet','dramatic','graphic','monumental')
FRAMINGS = ('close','medium','full','environment','wide')
BRIEF_KEYS = {'objective','aspect_ratio','framing','constraints','techniques','available','count'}
CHOICES = {
    'priority': {'dominant','balanced','environment'},
    'negative_space': {'left','right','top','bottom','balanced'},
    'camera_height': {'eye-level','low','high','subject-mid','ground','overhead','custom'},
    'projection': {'perspective','orthographic','isometric','oblique','fisheye'},
    'focus': {'selective','deep','layered','tilted-plane','edge','macro','near','split'},
    'quality': {'soft','medium','hard','diffuse'}, 'fill': {'none','low','moderate','high'},
    'color_mode': {'color','achromatic'},
    'color_relationship': {'achromatic','analogous','complementary','split-complement','triadic','tone-on-tone','accent','warm-cool','neutral','simultaneous','value-bands'},
    'temperature': {'cool','warm','neutral','mixed'},
    'medium': {'photography','graphic','painting','illustration','cg'},
    'tonal_curve': {'natural','cinematic','low-key','high-key','filmic','flat','ink','wash','painterly','graphic','print'},
    'grain': {'none','fine','moderate','coarse'}, 'halation': {'none','subtle','strong'},
    'detail': {'selective','fine','soft','clean'}, 'depth': {'layered','deep','flat'},
    'capture': {'static','freeze','directional-blur','panning','parallax','long-exposure'},
}
NUMERIC = {'visible_height','pitch_deg','yaw_deg','roll_deg','focal_mm','key_azimuth_deg','key_elevation_deg','contrast_ev','saturation'}
CONSTRAINTS = set(CHOICES)|NUMERIC|{'anchor','primary_box','front_detail_required'}

# Three alternatives per goal, each a coherent visual treatment, not merely a
# left/right flip. Unavailable physical mechanisms fall back to generic options.
# Order: hierarchy, composition, space, camera, focus, lighting, color, texture, finish, motion.
PROFILES = {
'balanced': (
 ('ranked-focus','thirds','layered','normal-perspective','layered-focus','soft-frontal','analogous','selective-detail','restrained','static'),
 ('contrast-focus','asymmetric','layered','oblique','selective-focus','side-light','warm-cool','clean-edges','cinematic','static'),
 ('single-focus','centered','flat-space','eye-level','selective-focus','soft-ambient','tone-on-tone','selective-detail','restrained','static')),
'subject-led': (
 ('single-focus','thirds','layered','normal-perspective','selective-focus','side-light','muted-accent','selective-detail','restrained','static'),
 ('contrast-focus','centered','flat-space','telephoto','selective-focus','spot-shape','tone-on-tone','clean-edges','cinematic','static'),
 ('ranked-focus','asymmetric','layered','oblique','layered-focus','soft-frontal','analogous','selective-detail','restrained','static')),
'environment-led': (
 ('environment-focus','asymmetric','layered','wide-perspective','deep-focus','soft-ambient','analogous','selective-detail','restrained','static'),
 ('ranked-focus','thirds','scale-depth','one-point','deep-focus','side-light','muted-accent','clean-edges','cinematic','static'),
 ('environment-focus','centered','near-far','wide-perspective','layered-focus','soft-frontal','warm-cool','selective-detail','restrained','static')),
'intimate': (
 ('single-focus','thirds','layered','telephoto','selective-focus','soft-frontal','tone-on-tone','selective-detail','restrained','static'),
 ('contrast-focus','centered','flat-space','normal-perspective','selective-focus','soft-ambient','neutral','clean-edges','high-key','static'),
 ('single-focus','asymmetric','layered','oblique','edge-focus','side-light','muted-accent','selective-detail','film-grain','static')),
'dynamic': (
 ('contrast-focus','diagonal','layered','low-angle','layered-focus','side-light','complementary','selective-detail','cinematic','freeze'),
 ('ranked-focus','asymmetric','near-far','dutch','selective-focus','hard-shadow','warm-cool','clean-edges','restrained','directional-blur'),
 ('single-focus','dynamic-symmetry','layered','wide-perspective','deep-focus','rim-light','high-chroma','clean-edges','cinematic','panning')),
'quiet': (
 ('single-focus','thirds','layered','normal-perspective','layered-focus','soft-ambient','neutral','selective-detail','restrained','static'),
 ('ranked-focus','asymmetric','flat-space','eye-level','deep-focus','soft-frontal','analogous','clean-edges','high-key','static'),
 ('single-focus','golden-ratio','layered','telephoto','selective-focus','side-light','tone-on-tone','selective-detail','film-grain','static')),
'dramatic': (
 ('contrast-focus','diagonal','layered','low-angle','selective-focus','split-light','warm-cool','clean-edges','low-key','static'),
 ('single-focus','asymmetric','layered','oblique','layered-focus','rim-light','complementary','selective-detail','cinematic','static'),
 ('contrast-focus','centered','flat-space','normal-perspective','selective-focus','spot-shape','achromatic','clean-edges','low-key','static')),
'graphic': (
 ('ranked-focus','centered','flat-space','orthographic','edge-focus','soft-ambient','high-chroma','clean-edges','flat-graphic','static'),
 ('single-focus','dynamic-symmetry','flat-space','orthographic','deep-focus','side-light','complementary','clean-edges','flat-graphic','static'),
 ('contrast-focus','figure-ground','flat-space','isometric','edge-focus','hard-shadow','achromatic','clean-edges','linework','static')),
'monumental': (
 ('environment-focus','asymmetric','scale-depth','low-angle','deep-focus','rim-light','warm-cool','selective-detail','cinematic','static'),
 ('contrast-focus','centered','layered','low-angle','layered-focus','hard-shadow','achromatic','clean-edges','low-key','static'),
 ('ranked-focus','diagonal','near-far','wide-perspective','deep-focus','side-light','analogous','selective-detail','cinematic','static')),
}

FALLBACK = {'hierarchy':'ranked-focus','composition':'asymmetric','space':'layered','camera':'normal-perspective','focus':'layered-focus','lighting':'side-light','color':'analogous','texture':'selective-detail','finish':'restrained','motion':'static'}
HEIGHTS = {'close':(.86,.82,.88),'medium':(.84,.80,.86),'full':(.84,.78,.87),'environment':(.69,.65,.73),'wide':(.52,.46,.56)}
DEFAULT_FRAME = {k:'full' for k in OBJECTIVES} | {'intimate':'close','environment-led':'environment','monumental':'environment'}
# Composition mechanisms can cooperate when they perform different jobs.
COMPOSITION_GROUP = {
    'centered':'anchor','thirds':'anchor','golden-ratio':'anchor','five-grid':'anchor',
    'asymmetric':'balance','corner-balance':'balance','negative-space':'space','count-white':'space','open-close':'space',
    'diagonal':'path','leading-lines':'path','radial':'path','s-curve':'path','c-curve':'path','z-path':'path','closed-loop':'path','l-frame':'path','t-junction':'path','v-convergence':'path',
    'triangular':'skeleton','grid':'skeleton','dynamic-symmetry':'skeleton','harmonious-triangle':'skeleton',
    'frame-within':'frame','figure-ground':'separation','rhythm':'rhythm','break-rhythm':'rhythm',
}


def technique_selection(values):
    result={}
    for i in values:
        if i in BY_ID and i not in result.setdefault(BY_ID[i].axis,[]):result[BY_ID[i].axis].append(i)
    return result


LABELS = {'dominant':'主视觉锚点优先，辅助区域降低竞争。','balanced':'主锚点与辅助空间形成有方向的主次。','environment':'空间总体关系优先，局部锚点保持可辨。'}
FOCUS = {'selective':'主焦域清楚，其余层适度退虚。','deep':'既有近中远关系同时可辨。','layered':'主层最清楚，辅助层适度退虚。','edge':'保留主轮廓的边缘清晰度。','macro':'已有微观细节优先。','near':'已声明近层清楚。','tilted-plane':'清晰带跟随已声明平面。','split':'两个已确认层保持清楚，中段过渡自然。'}
COLOR = {'achromatic':'亮暗层级承担全部色彩关系。','analogous':'相邻色相统一主次。','complementary':'互补区域按视觉权重分配。','split-complement':'分裂互补作为辅助对照。','triadic':'三色有明确主辅顺序。','tone-on-tone':'同色系由明度和彩度区分。','accent':'已有强调色承担阅读焦点。','warm-cool':'冷暖对照服从主次关系。','neutral':'近中性区域降低色相竞争。','simultaneous':'相邻区域反差承担辨识。','value-bands':'明中暗大区决定彩色视觉层次。'}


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
    return bool(m and all(math.isfinite(float(x)) and float(x)>0 for x in m.groups()))


def bearing(v: float) -> float:
    return (v+180)%360-180


def equal(a: Any,b: Any) -> bool:
    return abs(a-b)<1e-8 if number(a) and number(b) else a==b


def box_violation(b: Any) -> bool:
    return not vector(b,4) or b[2]<=0 or b[3]<=0 or b[0]<0 or b[1]<0 or b[0]+b[2]>1+1e-9 or b[1]+b[3]>1+1e-9


def brief_errors(brief: Any) -> list[dict]:
    if not isinstance(brief,dict):return [issue('INVALID_BRIEF','brief','输入须为设计约束对象。')]
    issues=[issue('UNKNOWN_BRIEF_FIELD',k,'此字段不属于审美决策输入。内容由创作者管理。') for k in brief.keys()-BRIEF_KEYS]
    if brief.get('objective','balanced') not in OBJECTIVES:issues.append(issue('INVALID_OBJECTIVE','objective','请选择已登记的视觉目标。'))
    if not ratio(brief.get('aspect_ratio','9:16')):issues.append(issue('INVALID_ASPECT_RATIO','aspect_ratio','画幅须为正数之比，例如 9:16。'))
    if 'framing' in brief and brief['framing'] not in FRAMINGS:issues.append(issue('INVALID_FRAMING','framing','请选择可辨视觉景别。'))
    count=brief.get('count',3)
    if type(count) is not int or not 1<=count<=3:issues.append(issue('INVALID_COUNT','count','最多返回三个具有区别的决策方案。'))
    c=brief.get('constraints',{})
    if not isinstance(c,dict):issues.append(issue('INVALID_CONSTRAINTS','constraints','视觉约束须为对象。'));c={}
    issues.extend(issue('UNKNOWN_CONSTRAINT','constraints.'+k,'该字段不是视觉设计参数。') for k in c.keys()-CONSTRAINTS)
    for k,v in c.items():
        p='constraints.'+k
        if k in CHOICES:
            if k=='camera_height' and number(v):continue
            if not isinstance(v,str) or v not in CHOICES[k]:issues.append(issue('INVALID_CHOICE',p,'请选择结构化的视觉取值。'))
        elif k in NUMERIC:
            if not number(v):issues.append(issue('INVALID_NUMBER',p,'须为有限数值。'))
            elif (k=='visible_height' and not 0<v<=1) or (k=='saturation' and not 0<=v<=1) or (k=='focal_mm' and v<=0) or (k=='contrast_ev' and v<0):issues.append(issue('INVALID_RANGE',p,'数值与视觉参数定义不相容。'))
        elif k=='front_detail_required' and type(v) is not bool:issues.append(issue('INVALID_CONSTRAINT',p,'是否要求主体正面表层细节须明确为布尔值。'))
        elif k=='anchor' and (not vector(v,2) or not all(0<=x<=1 for x in v)):issues.append(issue('INVALID_ANCHOR',p,'画内锚点须为归一化坐标。'))
        elif k=='primary_box' and box_violation(v):issues.append(issue('FRAME_OUT_OF_BOUNDS',p,'已有可见框超出画幅；不裁切或拉伸。'))
    if vector(c.get('primary_box'),4) and not box_violation(c['primary_box']):
        x,y,w,h=c['primary_box']
        if number(c.get('visible_height')) and not equal(c['visible_height'],h):issues.append(issue('GEOMETRY_CONFLICT','constraints.visible_height','指定可见高度与已有主体框不一致。'))
        if vector(c.get('anchor'),2) and not all(equal(a,b) for a,b in zip(c['anchor'],[x+w/2,y+h/2])):issues.append(issue('GEOMETRY_CONFLICT','constraints.anchor','指定锚点与已有主体框不一致。'))
    a=brief.get('available',{})
    if not isinstance(a,dict):issues.append(issue('INVALID_EVIDENCE','available','视觉载体证据须为对象。'))
    else:
        for k,v in a.items():
            if k not in FEATURES or type(v) is not bool:issues.append(issue('INVALID_EVIDENCE','available.'+k,'只登记已确认存在或不存在的视觉载体布尔值。'))
    techniques=brief.get('techniques',[])
    if not isinstance(techniques,list) or not all(isinstance(i,str) for i in techniques):issues.append(issue('INVALID_TECHNIQUES','techniques','技法须为目录编号列表。'))
    else:
        for i in techniques:
            if i not in BY_ID:issues.append(issue('UNKNOWN_TECHNIQUE','techniques',f'未知审美技法：{i}。'))
        for axis,ids in technique_selection(techniques).items():
            if axis!='composition' and len(ids)>1:
                issues.append(issue('COMPETING_DECISIONS','techniques',f'同一维度存在竞争主决策：{"、".join(ids)}。'))
            if axis=='composition':
                groups={}
                for i in ids:
                    group=COMPOSITION_GROUP.get(i,i)
                    if group in groups:issues.append(issue('COMPETING_DECISIONS','techniques',f'同一构图职责存在冲突机制：{groups[group]}、{i}。'))
                    groups[group]=i
    return issues


def _with_effect(identity: str, **fields) -> dict:
    t=BY_ID[identity]
    return {'technique':identity,'label':t.label,'effect':t.effect,**deepcopy(t.defaults),**fields}


def _automatic(axis, identity, constraints, available):
    """Respect structured author choices, never derive content from words."""
    c=constraints
    if axis=='hierarchy' and 'priority' in c:return {'dominant':'single-focus','balanced':'ranked-focus','environment':'environment-focus'}[c['priority']]
    if axis=='composition' and identity=='centered':
        loc=c.get('anchor')
        if c.get('primary_box'):
            x,y,w,h=c['primary_box'];loc=[x+w/2,y+h/2]
        if (loc and not equal(loc[0],.5)) or c.get('negative_space') in ('left','right'):return 'thirds'
    if axis=='space' and 'depth' in c:return {'layered':'layered','deep':'scale-depth' if available.get('multiple_anchors') else 'layered','flat':'flat-space'}[c['depth']]
    if axis=='camera':
        if 'projection' in c:
            by={'orthographic':'orthographic','isometric':'isometric','perspective':'normal-perspective','oblique':'oblique-projection','fisheye':'fisheye'}
            identity=by.get(c['projection'],'normal-perspective')
        if any(k in c for k in ('pitch_deg','yaw_deg','roll_deg','camera_height','focal_mm')) and c.get('projection','perspective')=='perspective':
            return 'normal-perspective'
    if axis=='focus' and 'focus' in c:return {x.defaults.get('focus'):x.id for x in BY_ID.values() if x.axis=='focus'}[c['focus']]
    if axis=='lighting' and 'key_azimuth_deg' in c:
        a=abs(bearing(c['key_azimuth_deg']))
        return 'soft-frontal' if a<25 else 'side-light' if a<=110 else 'rim-light'
    if axis=='color':
        if c.get('color_mode')=='achromatic' or c.get('color_relationship')=='achromatic':return 'achromatic'
        if 'color_relationship' in c:
            for x in BY_ID.values():
                if x.axis=='color' and x.defaults.get('relationship')==c['color_relationship']:return x.id
        if c.get('color_mode')=='color' and identity=='achromatic':return 'analogous'
    if axis=='texture' and 'detail' in c:
        return {'selective':'selective-detail','fine':'micro-relief' if available.get('texture_surface') else 'selective-detail','soft':'selective-detail','clean':'clean-edges'}[c['detail']]
    if axis=='finish' and 'medium' in c:
        if c['medium']!=BY_ID[identity].defaults.get('medium'):
            return {'photography':'restrained','graphic':'flat-graphic','painting':'ink-wash','illustration':'linework','cg':'cg-render'}[c['medium']]
    if axis=='motion' and 'capture' in c:
        return next(x.id for x in BY_ID.values() if x.axis=='motion' and x.defaults['capture']==c['capture'])
    return identity


# Evidence changes which techniques are applicable. No word matching or
# guessed scene contents. The table only uses abstract visual evidence.
CONTEXT_CHOICES = {
    ('environment-led','composition',0):('leading-lines','s-curve'),
    ('environment-led','space',1):('air-perspective','scale-depth'),
    ('dynamic','composition',0):('s-curve','leading-lines'),
    ('dynamic','composition',1):('z-path','near-far'),
    ('intimate','composition',2):('frame-within',),
    ('intimate','lighting',2):('rembrandt',),
    ('quiet','composition',1):('c-curve',),
    ('graphic','composition',0):('rhythm',),
    ('graphic','composition',1):('break-rhythm',),
    ('dramatic','lighting',1):('volume-light','gobo'),
    ('monumental','lighting',0):('volume-light',),
}


def contextual_choice(obj,axis,variant,default,available):
    possibilities=CONTEXT_CHOICES.get((obj,axis,variant),())
    if axis=='texture' and variant==1:possibilities=('material-contrast','micro-relief')
    for identity in possibilities:
        if BY_ID[identity].axis==axis and BY_ID[identity].requires and all(available.get(k) is True for k in BY_ID[identity].requires):return identity
    return default


def _option(brief:dict,variant:int) -> dict:
    obj=brief.get('objective','balanced');c=brief.get('constraints',{});a=brief.get('available',{})
    selected=technique_selection(brief.get('techniques',[]));ids={}
    frame=brief.get('framing',DEFAULT_FRAME[obj])
    if 'framing' not in brief:
        if c.get('priority')=='dominant' and obj in ('environment-led','monumental'):frame='full'
        elif c.get('priority')=='environment':frame='environment'
    for axis,identity in zip(AXES,PROFILES[obj][variant]):
        if axis in selected:ids[axis]=selected[axis][0];continue
        identity=contextual_choice(obj,axis,variant,identity,a)
        identity=_automatic(axis,identity,c,a)
        if axis=='camera' and frame=='close' and not any(k in c for k in ('focal_mm','projection')) and BY_ID[identity].defaults.get('focal_mm',50)<40:
            identity='normal-perspective'
        if axis=='lighting' and c.get('front_detail_required') and identity=='silhouette':identity='side-light'
        # Implicit proposals must not presume existing physical carriers.
        if any(a.get(k) is not True for k in BY_ID[identity].requires):
            # An explicit typed property is an author choice, not a default.
            if (axis=='focus' and 'focus' in c) or (axis=='motion' and 'capture' in c):pass
            else:identity=FALLBACK[axis]
        ids[axis]=identity
    aspect=brief.get('aspect_ratio','9:16')
    support_ids=selected.get('composition',[])[1:]
    comp_ids=[ids['composition'],*support_ids]
    # Planned visible extent, independent of image cropping. A provided box
    # wins over any default; no body ratio is fabricated for an unknown shape.
    h=c.get('visible_height',HEIGHTS[frame][variant]);box=c.get('primary_box')
    if box:
        x,y,w,h=box;anchor=[round(x+w/2,10),round(y+h/2,10)]
    elif 'anchor' in c:anchor=deepcopy(c['anchor'])
    else:
        side=c.get('negative_space');comp=next((x for x in comp_ids if COMPOSITION_GROUP.get(x)=='anchor'),ids['composition'])
        x=.5 if comp=='centered' else ((2/3 if variant!=1 else 1/3) if comp not in {'golden-ratio','five-grid'} else .618 if comp=='golden-ratio' else .6)
        if side=='left':x=2/3
        elif side=='right':x=1/3
        elif side=='balanced':x=.5
        # A fully kept form gets balanced vertical margin. Explicit top/bottom
        # space moves the planned center, never trims a visible box.
        y=.5
        if side=='top':y=.5+(1-h)*.25
        elif side=='bottom':y=.5-(1-h)*.25
        anchor=[round(x,10),round(y,10)]
    neg=c.get('negative_space', 'left' if anchor[0]>.55 else 'right' if anchor[0]<.45 else 'balanced')
    hierarchy=_with_effect(ids['hierarchy']);priority=c.get('priority',hierarchy['priority']);hierarchy.update(priority=priority,relation=LABELS[priority],weight_targets=visual_weights(priority),weight_scope='design_priority_not_measured_saliency')
    composition=_with_effect(ids['composition'],aspect_ratio=aspect,framing=frame,anchor=anchor,visible_height=h,
                             primary_box=deepcopy(box),negative_space=neg,no_crop=True,
                             supports=[_with_effect(i) for i in support_ids], geometry=guides(comp_ids,anchor))
    space=_with_effect(ids['space']);space.update(depth=c.get('depth',space['depth']),separation='主要阅读区域可辨；前后层关系沿已声明结构组织。')
    camera=_with_effect(ids['camera']);camera.setdefault('height','eye-level');camera.setdefault('pitch_deg',0);camera.setdefault('yaw_deg',0);camera.setdefault('roll_deg',0);camera.setdefault('projection','perspective')
    if 'camera_height' in c:camera['height']=c['camera_height']
    for k in ('pitch_deg','yaw_deg','roll_deg','projection','focal_mm'):
        if k in c:camera[k]=c[k]
    if camera['projection'] in ('perspective','fisheye'):
        camera.setdefault('focal_mm',50);camera['focal_scope']='equivalent_view_angle_design'
    elif 'focal_mm' not in c:camera.pop('focal_mm',None)
    camera['perspective_note']='位置、高度、俯仰、偏航、滚转分别控制；形体自然比例优先。'
    focus=_with_effect(ids['focus']);focus['focus']=c.get('focus',focus['focus']);focus['relation']=FOCUS[focus['focus']]
    light=_with_effect(ids['lighting']);light['receiver']='现有主体可见受光面';light['front_detail_required']=c.get('front_detail_required',False);light['shadow_relation']='阴影方向及软硬与主光、实际结构和相对位置一致。'
    for k in ('key_azimuth_deg','key_elevation_deg','quality','fill','contrast_ev'):
        if k in c:light[k]=c[k]
    light['key_vector']=light_vector(light['key_azimuth_deg'],light['key_elevation_deg'])
    color=_with_effect(ids['color']);color['mode']=c.get('color_mode',color['mode']);color['relationship']=c.get('color_relationship',color['relationship'])
    for k in ('temperature','saturation'):
        if k in c:color[k]=c[k]
    if color['mode']=='achromatic' and 'saturation' not in c:color['saturation']=0
    color['relation']=COLOR[color['relationship']];color['weight_targets']=color_weights(color['relationship']);color['weight_scope']='design_distribution_not_measured_area';color['accent_scope']='仅分配已声明色彩的视觉权重，不改变实体固有色设定。'
    texture=_with_effect(ids['texture']);texture['detail']=c.get('detail',texture['detail']);texture['relation']='随已有材质和距离分配可辨细节，保护关键轮廓。'
    finish=_with_effect(ids['finish'])
    for k in ('medium','tonal_curve','grain','halation'):
        if k in c:finish[k]=c[k]
    if finish['medium'] in {'graphic','illustration','painting'} and 'grain' not in c and 'halation' not in c and ids['finish']=='restrained':finish.update(grain='none',halation='none')
    motion=_with_effect(ids['motion']);motion['capture']=c.get('capture',motion['capture'])
    result={'kind':'aesthetic_decision','schema_version':1,'id':f'decision-{variant+1}','objective':obj,
            'available':deepcopy(a),'decisions':{'hierarchy':hierarchy,'composition':composition,'space':space,'camera':camera,'focus':focus,'lighting':light,'color':color,'texture':texture,'finish':finish,'motion':motion},
            'author_constraints':deepcopy(c),'author_techniques':deepcopy(selected),
            'author_frame':{k:brief[k] for k in ('aspect_ratio','framing','objective') if k in brief}}
    result['validation']=validate(result);return result


FIELDS = {
 'hierarchy': {'priority','relation','weight_targets','weight_scope'}, 'composition':{'aspect_ratio','framing','anchor','anchor_x','visible_height','primary_box','negative_space','no_crop','supports','geometry'},
 'space':{'depth','separation'}, 'camera':{'height','pitch_deg','yaw_deg','roll_deg','projection','focal_mm','focal_scope','perspective_note'},
 'focus':{'focus','relation'},'lighting':{'key_azimuth_deg','key_elevation_deg','quality','fill','contrast_ev','receiver','shadow_relation','front_detail_required','key_vector'},
 'color':{'mode','relationship','saturation','temperature','relation','accent_scope','weight_targets','weight_scope'},'texture':{'detail','relation'},
 'finish':{'medium','tonal_curve','grain','halation'},'motion':{'capture'},
}
META={'technique','label','effect'}
REQUIRED={k: v-({'focal_mm','focal_scope'} if k=='camera' else {'anchor_x'} if k=='composition' else set()) for k,v in FIELDS.items()}


def validate(plan: Any) -> dict:
    """Recompute from decisions and available evidence, never trust a receipt."""
    issues=[]
    def add(code,path,msg,severity='error'):issues.append(issue(code,path,msg,severity))
    if not isinstance(plan,dict) or not isinstance(plan.get('decisions'),dict):
        return {'status':'invalid','issues':[issue('INVALID_DECISION','decisions','需要完整的审美决策对象。')], 'image_quality':'not_inspected'}
    for k in plan.keys()-{'kind','schema_version','id','objective','available','decisions','author_constraints','author_techniques','author_frame','validation'}:
        add('UNKNOWN_DECISION_FIELD',k,'不属于审美决策。')
    d=plan['decisions'];avail=plan.get('available',{});c=plan.get('author_constraints',{});selected=plan.get('author_techniques',{});author_frame=plan.get('author_frame',{})
    if not isinstance(avail,dict) or any(k not in FEATURES or type(v) is not bool for k,v in avail.items()):
        add('INVALID_EVIDENCE','available','载体证据须为已声明的布尔值。');avail={}
    if not isinstance(c,dict):add('INVALID_CONSTRAINTS','author_constraints','作者约束格式不符。');c={}
    if not isinstance(selected,dict) or any(k not in AXES or not isinstance(v,list) or not v or any(not isinstance(i,str) or i not in BY_ID or BY_ID[i].axis!=k for i in v) for k,v in selected.items()):
        add('INVALID_TECHNIQUES','author_techniques','作者技法选择格式不符。');selected={}
    if not isinstance(author_frame,dict) or any(k not in {'aspect_ratio','framing','objective'} for k in author_frame):
        add('INVALID_CONSTRAINTS','author_frame','作者画幅、景别与视觉目标格式不符。');author_frame={}
    for k in d.keys()-set(AXES):add('UNKNOWN_DECISION_AXIS',k,'不属于审美决策。')
    for k in AXES:
        row=d.get(k)
        if not isinstance(row,dict):add('MISSING_DECISION',k,'缺少审美决策维度。');continue
        for field in row.keys()-(META|FIELDS[k]):add('UNKNOWN_DECISION_FIELD',k+'.'+field,'不属于此审美维度。')
        for field in (META|REQUIRED[k])-row.keys():add('MISSING_DECISION_FIELD',k+'.'+field,'缺少必要设计字段。')
        tid=row.get('technique');t=BY_ID.get(tid) if isinstance(tid,str) else None
        if t is None or t.axis!=k:add('UNKNOWN_TECHNIQUE',k+'.technique','技法与审美维度不相容。');continue
        if row.get('label')!=t.label or row.get('effect')!=t.effect:add('TECHNIQUE_METADATA_DRIFT',k,'视觉机制描述与目录不一致。')
        if k in selected and tid!=selected[k][0]:add('AUTHOR_TECHNIQUE_CHANGED',k+'.technique','不得覆盖明确选择的主技法。')
        for f in t.requires:
            if avail.get(f) is False:add('MISSING_VISUAL_CARRIER',k,f'作者明确无此视觉载体：{f}。')
            elif f not in avail:add('VISUAL_CARRIER_UNCONFIRMED',k,f'需确认原场景已有视觉载体：{f}；不新增内容。','conditional')
        # Fixed aesthetic mechanism semantics cannot be relabelled by an
        # incompatible explicit value. Camera pitch is deliberately independent.
        concept_keys={'hierarchy':('priority',),'space':('depth',),'camera':('projection',),
                      'focus':('focus',),'color':('mode','relationship'),'motion':('capture',)}.get(k,())
        for prop in concept_keys:
            if prop in t.defaults and row.get(prop)!=t.defaults[prop] and k in selected:
                add('TECHNIQUE_CONFLICT',k+'.'+prop,'明确技法的视觉机制与明确参数互斥。')
    comp_row=d.get('composition',{})
    support_list=comp_row.get('supports',[]) if isinstance(comp_row,dict) else []
    composition_ids=[comp_row.get('technique')] if isinstance(comp_row,dict) else []
    if not isinstance(support_list,list):add('INVALID_SUPPORTS','composition.supports','辅助构图技法须为列表。')
    else:
        for support in support_list:
            identity=support.get('technique') if isinstance(support,dict) else None
            t=BY_ID.get(identity) if isinstance(identity,str) else None
            if not t or t.axis!='composition' or support!=_with_effect(identity):
                add('INVALID_SUPPORTS','composition.supports','辅助构图技法必须与目录中的审美机制一致。');continue
            composition_ids.append(identity)
            for f in t.requires:
                if avail.get(f) is False:add('MISSING_VISUAL_CARRIER','composition.supports',f'作者明确无此视觉载体：{f}。')
                elif f not in avail:add('VISUAL_CARRIER_UNCONFIRMED','composition.supports',f'需确认既有视觉载体：{f}。','conditional')
    groups=set()
    for identity in composition_ids:
        if not isinstance(identity,str):continue
        group=COMPOSITION_GROUP.get(identity,identity)
        if group in groups:add('COMPETING_DECISIONS','composition','同一构图职责不可相互竞争。')
        groups.add(group)
    if 'composition' in selected and composition_ids!=selected['composition']:
        add('AUTHOR_TECHNIQUE_CHANGED','composition.supports','不得遗漏或覆盖作者指定的辅助构图技法。')
    if any(x['severity']=='error' for x in issues):return {'status':'invalid','issues':issues,'image_quality':'not_inspected'}
    comp=d['composition'];camera=d['camera'];light=d['lighting'];color=d['color'];h=comp['visible_height'];anchor=comp['anchor'];b=comp['primary_box']
    if not ratio(comp['aspect_ratio']) or comp['framing'] not in FRAMINGS: add('INVALID_FRAME','composition','画幅或景别不合法。')
    if not number(h) or not 0<h<=1 or not vector(anchor,2) or not all(0<=v<=1 for v in anchor):add('INVALID_GEOMETRY','composition','可见高度或归一化锚点无效。')
    elif anchor[1]-h/2 < -1e-9 or anchor[1]+h/2 >1+1e-9:add('FRAME_OUT_OF_BOUNDS','composition','拟定可见范围超出画幅；不裁切或拉伸。')
    if b is not None:
        if box_violation(b):add('FRAME_OUT_OF_BOUNDS','composition.primary_box','已有可见框超出画幅。')
        elif not number(h) or not vector(anchor,2) or not equal(b[3],h) or not all(equal(v,w) for v,w in zip(anchor,[b[0]+b[2]/2,b[1]+b[3]/2])):add('GEOMETRY_CONFLICT','composition.primary_box','可见高度、锚点与已有框不一致。')
    if vector(anchor,2) and comp['geometry']!=guides(composition_ids,anchor):add('GEOMETRY_GUIDE_DRIFT','composition.geometry','归一化设计引导与实际选择或锚点不一致。')
    if b is not None and vector(b,4) and b[2]*b[3]>=1-1e-9 and any(i in composition_ids for i in ('negative-space','count-white')):add('NEGATIVE_SPACE_CONFLICT','composition.primary_box','明确保留框已占满画面，不存在所选负形留白区域。')
    if comp['no_crop'] is not True:add('CROP_NOT_ALLOWED','composition.no_crop','设计规划不得裁切或拉伸已提供的画面。')
    if 'centered' in composition_ids and vector(anchor,2) and not equal(anchor[0],.5):add('COMPOSITION_ANCHOR_CONFLICT','composition.anchor','中心构图需要主锚点居中；保留作者锚点须改选相容构图。')
    if 'thirds' in composition_ids and vector(anchor,2) and min(abs(anchor[0]-1/3),abs(anchor[0]-2/3))>.07:add('THIRDS_ALIGNMENT_NOTE','composition.anchor','主锚点未接近理论三分线；可保留明确自由偏位。','warning')
    # All numeric camera axes independent; no arbitrary angle caps.
    for k in ('pitch_deg','yaw_deg','roll_deg'):
        if not number(camera[k]):add('INVALID_CAMERA_AXIS','camera.'+k,'相机轴须为有限角度。')
    if camera['projection'] in ('perspective','fisheye'):
        if not number(camera.get('focal_mm')) or camera['focal_mm']<=0:add('INVALID_FOCAL_LENGTH','camera.focal_mm','等效光学焦距须为正数。')
    elif 'focal_mm' in camera or 'focal_scope' in camera:add('PROJECTION_FOCAL_CONFLICT','camera','非透视投影不输出虚构光学焦距。')
    for k in ('key_azimuth_deg','key_elevation_deg','contrast_ev'):
        if not number(light[k]):add('INVALID_LIGHT_PARAMETER','lighting.'+k,'光照参数须为有限数值。')
    if number(light['contrast_ev']) and light['contrast_ev']<0:add('INVALID_LIGHT_CONTRAST','lighting.contrast_ev','主暗部差值必须非负。')
    if number(light['key_azimuth_deg']) and number(light['key_elevation_deg']) and light['key_vector']!=light_vector(light['key_azimuth_deg'],light['key_elevation_deg']):add('LIGHT_VECTOR_DRIFT','lighting.key_vector','主光方向向量与角度不一致。')
    if type(light['front_detail_required']) is not bool:add('INVALID_CONSTRAINT','lighting.front_detail_required','正面细节要求须为布尔值。')
    elif light['technique']=='silhouette' and light['front_detail_required']:add('SILHOUETTE_DETAIL_CONFLICT','lighting','明确要求正面表层细节与压暗正面的剪影互斥。')
    if number(light['key_azimuth_deg']):
        ab=abs(bearing(light['key_azimuth_deg']))
        if light['technique']=='silhouette' and (ab<=90 or light['fill'] in ('moderate','high')):add('SILHOUETTE_LIGHT_CONFLICT','lighting','剪影要求背景方向主光和低正面补光；当前明确决策互斥。')
        if light['technique'] in ('rim-light','volume-light') and ab<45:add('LIGHT_DIRECTION_CONFLICT','lighting','后向轮廓关系与明确正面主光方向不相容。')
        if light['technique'] in ('side-light','split-light') and ab<15:add('LIGHT_DIRECTION_CONFLICT','lighting','侧向受光关系与明确正面主光方向不相容。')
        if light['technique'] in ('soft-frontal','butterfly') and ab>90:add('LIGHT_DIRECTION_CONFLICT','lighting','正面主光关系与明确后向主光方向不相容。')
    if not number(color['saturation']) or not 0<=color['saturation']<=1:add('INVALID_SATURATION','color.saturation','彩度须在0至1之间。')
    elif (color['mode']=='achromatic' or color['relationship']=='achromatic' or color['technique']=='achromatic') and color['saturation']>0:add('ACHROMATIC_COLOR_CONFLICT','color','无色相灰阶和非零彩度互斥。')
    if isinstance(d['hierarchy']['priority'],str) and d['hierarchy']['priority'] in CHOICES['priority'] and (d['hierarchy']['weight_targets']!=visual_weights(d['hierarchy']['priority']) or d['hierarchy']['weight_scope']!='design_priority_not_measured_saliency'):add('HIERARCHY_WEIGHT_DRIFT','hierarchy.weight_targets','视觉权重必须与设计主次一致，且不是图像测量。')
    if isinstance(color['relationship'],str) and color['relationship'] in CHOICES['color_relationship'] and (color['weight_targets']!=color_weights(color['relationship']) or color['weight_scope']!='design_distribution_not_measured_area'):add('COLOR_WEIGHT_DRIFT','color.weight_targets','色彩设计权重与配色关系不一致。')
    # Validate choice fields and author locks that survive export.
    actual={'priority':d['hierarchy']['priority'],'negative_space':comp['negative_space'],'anchor':anchor,'visible_height':h,'primary_box':b,
            'camera_height':camera['height'],'pitch_deg':camera['pitch_deg'],'yaw_deg':camera['yaw_deg'],'roll_deg':camera['roll_deg'],'projection':camera['projection'],'focal_mm':camera.get('focal_mm'),
            'focus':d['focus']['focus'],'key_azimuth_deg':light['key_azimuth_deg'],'key_elevation_deg':light['key_elevation_deg'],'quality':light['quality'],'fill':light['fill'],'contrast_ev':light['contrast_ev'],'front_detail_required':light['front_detail_required'],
            'color_mode':color['mode'],'color_relationship':color['relationship'],'saturation':color['saturation'],'temperature':color['temperature'],'medium':d['finish']['medium'],'tonal_curve':d['finish']['tonal_curve'],'grain':d['finish']['grain'],'halation':d['finish']['halation'],'detail':d['texture']['detail'],'depth':d['space']['depth'],'capture':d['motion']['capture']}
    for k,allowed in CHOICES.items():
        v=actual[k]
        if k=='camera_height' and number(v):continue
        if not isinstance(v,str) or v not in allowed:add('INVALID_CHOICE',k,'实际决策超出合法取值。')
    frame_actual={'aspect_ratio':comp['aspect_ratio'],'framing':comp['framing'],'objective':plan.get('objective')}
    for k,v in author_frame.items():
        if not equal(v,frame_actual.get(k)):add('AUTHOR_CONSTRAINT_CHANGED',k,'明确作者画幅、景别或视觉目标不可被替换。')
    for k,v in c.items():
        if k not in actual or not equal(v,actual[k]):add('AUTHOR_CONSTRAINT_CHANGED',k,'明确作者视觉约束不得被默认或替代方案覆盖。')
    status='invalid' if any(x['severity']=='error' for x in issues) else 'conditional' if any(x['severity']=='conditional' for x in issues) else 'valid'
    return {'status':status,'issues':issues,'image_quality':'not_inspected'}


_DEFAULT=object()

def design(brief: Any=_DEFAULT) -> dict:
    brief={} if brief is _DEFAULT else deepcopy(brief)
    issues=brief_errors(brief)
    if issues:return {'kind':'aesthetic_decisions','status':'invalid','issues':issues,'options':[],'image_quality':'not_inspected'}
    options=[];rejected=[];seen=set()
    for i in range(3):
        option=_option(brief,i)
        if option['validation']['status']=='invalid':rejected.extend(option['validation']['issues']);continue
        import json
        sig=json.dumps(option['decisions'],sort_keys=True,ensure_ascii=False)
        if sig not in seen:options.append(option);seen.add(sig)
        if len(options)>=brief.get('count',3):break
    if not options:
        unique=[]
        for row in rejected:
            if row not in unique:unique.append(row)
        return {'kind':'aesthetic_decisions','status':'invalid','options':[],'issues':unique,'image_quality':'not_inspected'}
    ready=[o for o in options if o['validation']['status']=='valid']
    recommendation=(ready or options)[0]['id']
    return {'kind':'aesthetic_decisions','schema_version':1,'status':'valid' if ready else 'conditional',
            'recommended_option':recommendation,'recommendation_basis':'优先完全满足作者视觉约束与已确认载体的方案；同等条件按视觉目标顺序，不声称图像质量评分。',
            'objective':brief.get('objective','balanced'),'options':options,'image_quality':'not_inspected',
            'scope':'审美决策提案；不生成图片，不编写提示词，不设定具体人物、场景、动作或道具。'}
