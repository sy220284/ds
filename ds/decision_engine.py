"""Deterministic, model-independent aesthetic decisions.

No natural-language parser, prompt renderer, content defaults, image IO, or
identity inference. Author/agent supplies visual intent and geometry expressly.
"""
from __future__ import annotations

from copy import deepcopy
import math
from typing import Any
from .decision_catalog import AXES, BY_ID, FEATURES, COMPOSITION_GROUP, LIGHTING_SUPPORT
from .aesthetic_templates import templates
from .design_geometry import (guides, light_vector,
                              issue, number, vector, ratio, horizontal_bearing, equal, box_violation)
from .visual_relations import inspect, fit_primary, resolve, role_distributions
from .visual_precision import equivalent_focal
from .composition_evidence import evidence_issues

SCHEMA_VERSION = 2
OBJECTIVES = ('balanced','subject-led','environment-led','intimate','dynamic','quiet','dramatic','graphic','monumental')
FRAMINGS = ('close','medium','full','environment','wide')
BRIEF_KEYS = {'objective','aspect_ratio','framing','constraints','techniques','available','template','relations'}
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

# Fixed neutral completion for explicitly authored partial decisions only.
# No objective-specific profiles, context scoring or candidate synthesis.
MANUAL_BASE = ('ranked-focus','thirds','layered','normal-perspective','layered-focus',
               'side-light','analogous','selective-detail','restrained','static')
HEIGHTS = {'close':.86,'medium':.84,'full':.84,'environment':.69,'wide':.52}


def input_contract():
    constraints={k:sorted(v) for k,v in CHOICES.items()}
    constraints['camera_height']={'one_of':constraints['camera_height']+['finite number']}
    constraints.update({k:'finite number' for k in NUMERIC})
    constraints.update(visible_height='0 < number <= 1',saturation='0 <= number <= 1',
                       focal_mm='positive equivalent focal length',contrast_ev='nonnegative number',
                       anchor='normalized [x,y]',primary_box='normalized [left,top,width,height], positive extent',
                       front_detail_required='boolean')
    return {'schema_version':SCHEMA_VERSION,'root_fields':sorted(BRIEF_KEYS),
            'selection':'template or explicit techniques/constraints/frame/relations; objective alone is metadata',
            'objectives':list(OBJECTIVES),'framing':list(FRAMINGS),'aspect_ratio':'positive number ratio',
            'available':sorted(FEATURES),'constraints':constraints}


def technique_selection(values):
    result={}
    for i in values:
        axis=BY_ID[i].axis
        if i not in result.setdefault(axis,[]):result[axis].append(i)
    return result


LABELS = {'dominant':'主视觉锚点优先，辅助区域降低竞争。','balanced':'主锚点与辅助空间形成有方向的主次。','environment':'空间总体关系优先，局部锚点保持可辨。'}
FOCUS = {'selective':'主焦域清楚，其余层适度退虚。','deep':'既有近中远关系同时可辨。','layered':'主层最清楚，辅助层适度退虚。','edge':'保留主轮廓的边缘清晰度。','macro':'已有微观细节优先。','near':'已声明近层清楚。','tilted-plane':'清晰带跟随已声明平面。','split':'两个已确认层保持清楚，中段过渡自然。'}
COLOR = {'achromatic':'亮暗层级承担全部色彩关系。','analogous':'相邻色相统一主次。','complementary':'互补区域按视觉权重分配。','split-complement':'分裂互补作为辅助对照。','triadic':'三色有明确主辅顺序。','tone-on-tone':'同色系由明度和彩度区分。','accent':'已有强调色承担阅读焦点。','warm-cool':'冷暖对照服从主次关系。','neutral':'近中性区域降低色相竞争。','simultaneous':'相邻区域反差承担辨识。','value-bands':'明中暗大区决定彩色视觉层次。'}


def _geometry_constraint_errors(c):
    issues=[]
    if vector(c.get('primary_box'),4) and not box_violation(c['primary_box']):
        x,y,w,h=c['primary_box']
        if number(c.get('visible_height')) and not equal(c['visible_height'],h):issues.append(issue('GEOMETRY_CONFLICT','constraints.visible_height','指定可见高度与已有主体框不一致。'))
        if vector(c.get('anchor'),2) and not all(equal(a,b) for a,b in zip(c['anchor'],[x+w/2,y+h/2])):issues.append(issue('GEOMETRY_CONFLICT','constraints.anchor','指定锚点与已有主体框不一致。'))
    return issues


def brief_errors(brief: Any) -> list[dict]:
    if not isinstance(brief,dict):return [issue('INVALID_BRIEF','brief','输入须为设计约束对象。')]
    issues=[issue('UNKNOWN_BRIEF_FIELD',k,'此字段不属于审美决策输入。内容由创作者管理。') for k in brief.keys()-BRIEF_KEYS]
    if brief.get('objective','balanced') not in OBJECTIVES:issues.append(issue('INVALID_OBJECTIVE','objective','请选择已登记的视觉目标。'))
    if not ratio(brief.get('aspect_ratio','9:16')):issues.append(issue('INVALID_ASPECT_RATIO','aspect_ratio','画幅须为正数之比，例如 9:16。'))
    if 'framing' in brief and brief['framing'] not in FRAMINGS:issues.append(issue('INVALID_FRAMING','framing','请选择可辨视觉景别。'))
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
    issues.extend(_geometry_constraint_errors(c))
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
        for axis,ids in technique_selection([i for i in techniques if i in BY_ID]).items():
            if axis!='composition' and len([i for i in ids if not (axis=='lighting' and i in LIGHTING_SUPPORT)])>1:
                issues.append(issue('COMPETING_DECISIONS','techniques',f'同一维度存在竞争主决策：{"、".join(ids)}。'))
            if axis=='composition':
                groups={}
                for i in ids:
                    group=COMPOSITION_GROUP.get(i,i)
                    if group=='anchor' and group in groups:issues.append(issue('COMPETING_DECISIONS','techniques',f'两个主锚点定位机制竞争：{groups[group]}、{i}。'))
                    groups[group]=i
    return issues


def _with_effect(identity: str, **fields) -> dict:
    t=BY_ID[identity]
    return {'technique':identity,'label':t.label,'effect':t.effect,**deepcopy(t.defaults),**fields}


def _automatic(axis, identity, constraints, available):
    """Respect structured author choices, never derive content from words."""
    c=constraints
    if axis=='hierarchy' and 'priority' in c:return {'dominant':'single-focus','balanced':'ranked-focus','environment':'environment-focus'}[c['priority']]
    if axis=='space' and 'depth' in c:return {'layered':'layered','deep':'scale-depth','flat':'flat-space'}[c['depth']]
    if axis=='camera':
        if 'projection' in c:
            by={'orthographic':'orthographic','isometric':'isometric','perspective':'normal-perspective','oblique':'oblique-projection','fisheye':'fisheye'}
            identity=by[c['projection']]
        if any(k in c for k in ('pitch_deg','yaw_deg','roll_deg','camera_height','focal_mm')) and c.get('projection','perspective')=='perspective':
            return 'normal-perspective'
    if axis=='focus' and 'focus' in c:return {x.defaults.get('focus'):x.id for x in BY_ID.values() if x.axis=='focus'}[c['focus']]
    if axis=='lighting' and 'key_azimuth_deg' in c:
        a=horizontal_bearing(light_vector(c['key_azimuth_deg'],c.get('key_elevation_deg',0)))
        if a is None:return identity
        return 'soft-frontal' if a<25 else 'side-light' if a<=110 else 'rim-light'
    if axis=='color':
        if c.get('color_mode')=='achromatic' or c.get('color_relationship')=='achromatic':return 'achromatic'
        if 'color_relationship' in c:
            return next(x.id for x in BY_ID.values() if x.axis=='color' and x.defaults['relationship']==c['color_relationship'])
        if c.get('color_mode')=='color' and identity=='achromatic':return 'analogous'
    if axis=='texture' and 'detail' in c:
        return {'selective':'selective-detail','fine':'micro-relief' if available.get('texture_surface') else 'selective-detail','soft':'selective-detail','clean':'clean-edges'}[c['detail']]
    if axis=='finish' and 'medium' in c:
        if c['medium']!=BY_ID[identity].defaults.get('medium'):
            return {'photography':'restrained','graphic':'flat-graphic','painting':'ink-wash','illustration':'linework','cg':'cg-render'}[c['medium']]
    if axis=='motion' and 'capture' in c:
        return next(x.id for x in BY_ID.values() if x.axis=='motion' and x.defaults['capture']==c['capture'])
    return identity


def _option(brief:dict, author:dict) -> dict:
    obj=brief.get('objective','balanced');c=brief.get('constraints',{});a=brief.get('available',{})
    selected=technique_selection(brief.get('techniques',[]));ids={}
    frame=brief.get('framing','full')
    for axis,identity in zip(AXES,MANUAL_BASE):
        if axis in selected:
            ids[axis]=next((i for i in selected[axis] if axis!='lighting' or i not in LIGHTING_SUPPORT),selected[axis][0])
        else:ids[axis]=_automatic(axis,identity,c,a)
    aspect=brief.get('aspect_ratio','9:16')
    support_ids=selected.get('composition',[])[1:]
    comp_ids=[ids['composition'],*support_ids]
    # Planned visible extent, independent of image cropping. A provided box
    # wins over any default; no body ratio is fabricated for an unknown shape.
    h=c.get('visible_height',HEIGHTS[frame]);box=c.get('primary_box')
    if box:
        x,y,w,h=box;anchor=[round(x+w/2,10),round(y+h/2,10)]
    elif 'anchor' in c:anchor=deepcopy(c['anchor'])
    else:
        side=c.get('negative_space');comp=next((x for x in comp_ids if COMPOSITION_GROUP.get(x)=='anchor'),ids['composition'])
        x=.5 if comp=='centered' else (2/3 if comp not in {'golden-ratio','five-grid'} else .618 if comp=='golden-ratio' else .6)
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
    hierarchy=_with_effect(ids['hierarchy']);priority=c.get('priority',hierarchy['priority']);hierarchy.update(priority=priority,relation=LABELS[priority])
    composition=_with_effect(ids['composition'],aspect_ratio=aspect,framing=frame,anchor=anchor,visible_height=h,
                             primary_box=deepcopy(box),negative_space=neg,no_crop=True,
                             supports=[_with_effect(i) for i in support_ids], geometry=guides(comp_ids,anchor))
    fit_primary(author.get('relations',{}),composition,author.get('constraints',{}))
    anchor=composition['anchor']
    if 'negative_space' not in c:
        composition['negative_space']='left' if anchor[0]>.55 else 'right' if anchor[0]<.45 else 'balanced'
    composition['geometry']=guides(comp_ids,anchor)
    space=_with_effect(ids['space']);space.update(depth=c.get('depth',space['depth']),separation='主要阅读区域可辨；前后层关系沿已声明结构组织。')
    camera=_with_effect(ids['camera']);camera.setdefault('height','eye-level');camera.setdefault('pitch_deg',0);camera.setdefault('yaw_deg',0);camera.setdefault('roll_deg',0);camera.setdefault('projection','perspective')
    if 'camera_height' in c:camera['height']=c['camera_height']
    for k in ('pitch_deg','yaw_deg','roll_deg','projection','focal_mm'):
        if k in c:camera[k]=c[k]
    if camera['projection'] in ('perspective','fisheye'):
        camera.setdefault('focal_mm',50);camera['focal_scope']='equivalent_view_angle_design'
        if camera['projection']=='perspective' and 'focal_mm' not in author.get('constraints',{}):
            eq=equivalent_focal(author.get('relations',{}).get('optics',{}))
            if eq is not None and eq>0:camera['focal_mm']=eq
    elif 'focal_mm' not in c:camera.pop('focal_mm',None)
    camera['perspective_note']='位置、高度、俯仰、偏航、滚转分别控制；形体自然比例优先。'
    focus=_with_effect(ids['focus']);focus['focus']=c.get('focus',focus['focus']);focus['relation']=FOCUS[focus['focus']]
    light=_with_effect(ids['lighting']);light['receiver']='现有主体可见受光面';light['front_detail_required']=c.get('front_detail_required',False);light['shadow_relation']='阴影方向及软硬与主光、实际结构和相对位置一致。'
    for k in ('key_azimuth_deg','key_elevation_deg','quality','fill','contrast_ev'):
        if k in c:light[k]=c[k]
    light_supports=[BY_ID[i] for i in selected.get('lighting',[]) if i!=ids['lighting'] and i in LIGHTING_SUPPORT]
    if light_supports:
        light['supports']=[{'technique':t.id,'label':t.label,'effect':t.effect,'responsibility':LIGHTING_SUPPORT[t.id]} for t in light_supports]
        # A supporting effect does not overwrite the key pattern or infer
        # global fill from a local reflector/flag without an author constraint.
    light['key_vector']=light_vector(light['key_azimuth_deg'],light['key_elevation_deg'])
    color=_with_effect(ids['color']);color['mode']=c.get('color_mode',color['mode']);color['relationship']=c.get('color_relationship',color['relationship'])
    for k in ('temperature','saturation'):
        if k in c:color[k]=c[k]
    if color['mode']=='achromatic' and 'saturation' not in c:color['saturation']=0
    color['relation']=COLOR[color['relationship']];color['accent_scope']='仅分配已声明色彩的视觉权重，不改变实体固有色设定。'
    h_weights,c_weights=role_distributions(author.get('relations',{}),priority,color['relationship'])
    hierarchy.update(h_weights);color.update(c_weights)
    texture=_with_effect(ids['texture']);texture['detail']=c.get('detail',texture['detail']);texture['relation']='随已有材质和距离分配可辨细节，保护关键轮廓。'
    finish=_with_effect(ids['finish'])
    for k in ('medium','tonal_curve','grain','halation'):
        if k in c:finish[k]=c[k]
    motion=_with_effect(ids['motion']);motion['capture']=c.get('capture',motion['capture'])
    result={'kind':'aesthetic_decision','schema_version':SCHEMA_VERSION,'id':'decision-1','objective':obj,
            'available':deepcopy(a),'decisions':{'hierarchy':hierarchy,'composition':composition,'space':space,'camera':camera,'focus':focus,'lighting':light,'color':color,'texture':texture,'finish':finish,'motion':motion},
            'author_constraints':deepcopy(author.get('constraints',{})),'author_techniques':deepcopy(selected),
            'author_frame':{k:author[k] for k in ('aspect_ratio','framing','objective','template') if k in author}}
    if 'relations' in author:
        result['author_relations']=deepcopy(author['relations'])
    return result


def _status(issues):
    return 'invalid' if any(x['severity']=='error' for x in issues) else 'conditional' if any(x['severity']=='conditional' for x in issues) else 'valid'


def _receipt(issues):
    return {'status':_status(issues),'issues':issues,'image_quality':'not_inspected'}


def _semantic_issues(plan):
    """One semantic gate for a compiled plan. Input types have been checked."""
    issues=[]
    def add(code,path,msg,severity='error'):issues.append(issue(code,path,msg,severity))
    d=plan['decisions'];avail=plan['available'];c=plan['author_constraints'];selected=plan['author_techniques']
    comp=d['composition'];camera=d['camera'];light=d['lighting'];color=d['color'];h=comp['visible_height'];anchor=comp['anchor'];b=comp['primary_box']
    for axis,row in d.items():
        technique=BY_ID[row['technique']]
        for f in technique.requires:
            if avail.get(f) is False:add('MISSING_VISUAL_CARRIER',axis,f'作者明确无此视觉载体：{f}。')
            elif f not in avail:add('VISUAL_CARRIER_UNCONFIRMED',axis,f'需确认原场景已有视觉载体：{f}；不新增内容。','conditional')
        concept_keys={'hierarchy':('priority',),'space':('depth',),'camera':('projection',),
                      'focus':('focus',),'color':('mode','relationship'),'motion':('capture',)}.get(axis,())
        for prop in concept_keys:
            if prop in technique.defaults and row[prop]!=technique.defaults[prop] and axis in selected:
                add('TECHNIQUE_CONFLICT',axis+'.'+prop,'明确技法的视觉机制与明确参数互斥。')
    for support in light.get('supports',[]):
        for carrier in BY_ID[support['technique']].requires:
            if avail.get(carrier) is False:add('MISSING_VISUAL_CARRIER','lighting.supports',f'作者明确无此视觉载体：{carrier}。')
            elif carrier not in avail:add('VISUAL_CARRIER_UNCONFIRMED','lighting.supports',f'需确认已有视觉载体：{carrier}。','conditional')
    # Mixed additive/subtractive fills require local interpretation, not a
    # fabricated global source or rejection of independent light scopes.
    fills={light['technique'],*(x['technique'] for x in light.get('supports',[]))}
    if {'bounce','negative-fill'}<=fills:
        add('LOCAL_FILL_ROLE_NOTE','lighting','反射补光与负补光可作用于不同局部；保留主光并核对各自作用区域。','warning')
    composition_ids=[comp['technique'],*[r['technique'] for r in comp['supports']]]
    groups={};bound={l['technique'] for l in plan.get('author_relations',{}).get('links',[]) if 'technique' in l}
    for i,identity in enumerate(composition_ids):
        if i:
            for f in BY_ID[identity].requires:
                if avail.get(f) is False:add('MISSING_VISUAL_CARRIER','composition.supports',f'作者明确无此视觉载体：{f}。')
                elif f not in avail:add('VISUAL_CARRIER_UNCONFIRMED','composition.supports',f'需确认既有视觉载体：{f}。','conditional')
        group=COMPOSITION_GROUP[identity]
        if group in groups and not {groups[group],identity}<=bound:
            add('COMPOSITION_ROLE_NOTE','composition','同一构图职责可共同作用；明确各自视觉载体以减少重复。','warning')
        groups[group]=identity
    if not 0<h<=1 or not all(0<=v<=1 for v in anchor) or anchor[1]-h/2 < -1e-9 or anchor[1]+h/2 >1+1e-9:
        add('FRAME_OUT_OF_BOUNDS','composition','拟定可见范围超出画幅；不裁切或拉伸。')
    if b is not None and b[2]*b[3]>=1-1e-9 and any(i in composition_ids for i in ('negative-space','count-white')):
        add('NEGATIVE_SPACE_CONFLICT','composition.primary_box','明确主区矩形框填满画面；外部留白空间不足，内部负形仍可能存在。','warning')
    if 'centered' in composition_ids and not equal(anchor[0],.5):
        add('COMPOSITION_ANCHOR_CONFLICT','composition.anchor','中心构图需要主锚点居中；保留作者锚点须改选相容构图。')
    if 'thirds' in composition_ids and min(abs(anchor[0]-1/3),abs(anchor[0]-2/3))>.07:
        add('THIRDS_ALIGNMENT_NOTE','composition.anchor','主锚点未接近理论三分线；可保留明确自由偏位。','warning')
    if camera['projection'] not in ('perspective','fisheye') and 'focal_mm' in camera:
        add('PROJECTION_FOCAL_CONFLICT','camera','非透视投影不输出虚构光学焦距。')
    if light['technique']=='silhouette' and light['front_detail_required']:
        add('SILHOUETTE_DETAIL_CONFLICT','lighting','明确要求正面表层细节与压暗正面的剪影互斥。')
    ab=horizontal_bearing(light['key_vector'])
    if light['technique']=='silhouette' and (light['key_vector'][2]>=-1e-8 or light['fill'] in ('moderate','high')):
        add('SILHOUETTE_LIGHT_CONFLICT','lighting','剪影要求背景方向主光和低正面补光；当前明确决策互斥。')
    if ab is not None:
        if light['technique']=='rim-light' and ab<45:
            add('LIGHT_DIRECTION_CONFLICT','lighting','后向轮廓关系与明确正面主光方向不相容。')
        if light['technique'] in ('side-light','split-light') and ab<15:
            add('LIGHT_DIRECTION_CONFLICT','lighting','侧向受光关系与明确正面主光方向不相容。')
        if light['technique']=='rembrandt' and ab<15 and abs(light['key_vector'][1])<math.sin(math.radians(15)):
            add('LIGHT_PATTERN_UNRESOLVED','lighting','当前相机相对主光方向不足以确认伦勃朗三角亮面；需结合已知受光面，不直接判为非法。','warning')
        if light['technique'] in ('soft-frontal','butterfly') and ab>90:
            add('LIGHT_DIRECTION_CONFLICT','lighting','正面主光关系与明确后向主光方向不相容。')
    elif light['technique'] in ('rim-light','side-light','split-light','rembrandt','butterfly'):
        add('LIGHT_DIRECTION_UNRESOLVED','lighting','主光近乎垂直，无法据方位确认所选侧向或后向光型。','warning')
    if light['technique']=='hard-shadow' and light['quality'] in ('soft','diffuse'):
        add('LIGHT_QUALITY_NOTE','lighting','硬光几何与明确柔和光质未必产生清楚影缘；保留作者选择并复核受光效果。','warning')
    if (color['mode']=='achromatic')!=(color['relationship']=='achromatic') or ((color['mode']=='achromatic' or color['technique']=='achromatic') and color['saturation']>0):
        add('ACHROMATIC_COLOR_CONFLICT','color','无色相灰阶与彩色关系或非零彩度互斥。')
    if camera['technique']=='overhead' and not math.isclose(math.remainder(camera['pitch_deg']+90,360),0,abs_tol=1e-8):
        add('TECHNIQUE_EXPRESSION_NOTE','camera.pitch_deg','垂直俯视技法与作者独立俯仰角不同；保留明确角度，核对有意混合。','warning')
    finish=d['finish']
    if finish['medium']!=BY_ID[finish['technique']].defaults['medium']:
        add('TECHNIQUE_EXPRESSION_NOTE','finish.medium','选定成像技法与作者媒介不同；保留明确媒介，核对有意混合。','warning')
    actual={'priority':d['hierarchy']['priority'],'negative_space':comp['negative_space'],'anchor':anchor,'visible_height':h,'primary_box':b,
            'camera_height':camera['height'],'pitch_deg':camera['pitch_deg'],'yaw_deg':camera['yaw_deg'],'roll_deg':camera['roll_deg'],'projection':camera['projection'],'focal_mm':camera.get('focal_mm'),
            'focus':d['focus']['focus'],'key_azimuth_deg':light['key_azimuth_deg'],'key_elevation_deg':light['key_elevation_deg'],'quality':light['quality'],'fill':light['fill'],'contrast_ev':light['contrast_ev'],'front_detail_required':light['front_detail_required'],
            'color_mode':color['mode'],'color_relationship':color['relationship'],'saturation':color['saturation'],'temperature':color['temperature'],'medium':finish['medium'],'tonal_curve':finish['tonal_curve'],'grain':finish['grain'],'halation':finish['halation'],'detail':d['texture']['detail'],'depth':d['space']['depth'],'capture':d['motion']['capture']}
    for k,v in c.items():
        if not equal(v,actual[k]):add('AUTHOR_CONSTRAINT_CHANGED',k,'明确作者视觉约束不得被默认或替代方案覆盖。')
    return issues


def _difference(observed,expected,path=''):
    """First mismatched JSON path. Numbers may be reserialized as int/float;
    booleans are not numbers in the protocol."""
    if isinstance(expected,dict):
        if not isinstance(observed,dict):return path
        missing=expected.keys()-observed.keys();extra=observed.keys()-expected.keys()
        if missing or extra:return path+'.'+str(sorted(missing|extra)[0])
        for k,value in expected.items():
            diff=_difference(observed[k],value,path+'.'+k)
            if diff is not None:return diff
    elif isinstance(expected,list):
        if not isinstance(observed,list) or len(observed)!=len(expected):return path
        for i,value in enumerate(expected):
            diff=_difference(observed[i],value,path+'.'+str(i))
            if diff is not None:return diff
    elif type(expected) is bool or type(observed) is bool:
        if type(expected) is not type(observed) or expected!=observed:return path
    elif observed!=expected:return path
    return None


def _replay(plan):
    """Rebuild one decision from its author record, then compare the export."""
    def reject(code,path,msg):return None,_receipt([issue(code,path,msg)])
    required={'kind','schema_version','id','objective','available','author_constraints','author_techniques','author_frame','decisions'}
    if not isinstance(plan,dict) or not required<=plan.keys():
        return reject('INVALID_DECISION','decision','缺少审美决策及必需作者来源。')
    if plan['kind']!='aesthetic_decision' or type(plan['schema_version']) is not int or plan['schema_version']!=SCHEMA_VERSION:
        return reject('INVALID_DECISION_SCHEMA','schema_version','请用当前协议从原简报重新生成决策。')
    frame=plan['author_frame'];selected=plan['author_techniques']
    if not isinstance(frame,dict) or frame.keys()-{'aspect_ratio','framing','objective','template'}:
        return reject('INVALID_AUTHOR_FRAME','author_frame','作者视觉来源不符合当前协议。')
    if not isinstance(selected,dict) or selected.keys()-set(AXES) or any(not isinstance(v,list) for v in selected.values()):
        return reject('INVALID_TECHNIQUES','author_techniques','作者技法须按已知轴登记。')
    source={**frame,'constraints':plan['author_constraints'],'available':plan['available']}
    if 'template' not in frame:
        source['techniques']=[i for axis in AXES for i in selected.get(axis,[])]
    if 'author_relations' in plan:source['relations']=plan['author_relations']
    canonical=design(source)
    if canonical['status']=='invalid':return canonical,_receipt(canonical['issues'])
    expected=canonical['options'][0]
    diff=_difference({k:v for k,v in plan.items() if k!='validation'},{k:v for k,v in expected.items() if k!='validation'})
    if diff is None:return canonical,expected['validation']
    path=diff.lstrip('.')
    code='UNKNOWN_DECISION_FIELD' if path in plan.keys()-expected.keys() else 'RELATION_RESULT_DRIFT' if path.startswith('relations') else 'GEOMETRY_GUIDE_DRIFT' if path.startswith('decisions.composition.geometry') else 'AUTHOR_CONSTRAINT_CHANGED' if path in ('objective','decisions.composition.aspect_ratio','decisions.composition.framing') else 'DECISION_RESULT_DRIFT'
    return canonical,_receipt([*expected['validation']['issues'],issue(code,path,'导出结果与作者来源重新计算的决策不一致。')])


def validate(plan: Any) -> dict:
    return _replay(plan)[1]


def validate_report(report: Any) -> dict:
    if not isinstance(report,dict) or not isinstance(report.get('options'),list) or len(report['options'])!=1:
        return _receipt([issue('INVALID_REPORT','options','审美报告须包含恰好一个可复验的决策。')])
    canonical,result=_replay(report['options'][0])
    if result['status']=='invalid':return result
    # Status/receipt is deliberately recomputed, never trusted.
    observed={k:v for k,v in report.items() if k not in {'options','status'}}
    expected={k:v for k,v in canonical.items() if k not in {'options','status'}}
    diff=_difference(observed,expected)
    if diff is not None:
        return _receipt([issue('REPORT_RESULT_DRIFT',diff.lstrip('.'),'报告来源、版本或其他导出元数据与重放结果不一致。')])
    return {'status':result['status'],'options':[result],'image_quality':'not_inspected'}


_DEFAULT=object()

def design(brief: Any=_DEFAULT) -> dict:
    """Replay one explicitly selected combination; never recommend or score."""
    brief={} if brief is _DEFAULT else brief
    issues=brief_errors(brief)
    def rejected(rows):return {'kind':'aesthetic_decisions','schema_version':SCHEMA_VERSION,'status':'invalid','issues':rows,'options':[],'image_quality':'not_inspected'}
    if issues:return rejected(issues)
    relation_facts=inspect(brief['relations'],brief.get('constraints',{})) if 'relations' in brief else None
    if relation_facts and any(x['severity']=='error' for x in relation_facts[2]):return rejected(relation_facts[2])
    template=brief.get('template')
    if 'template' in brief:
        if not isinstance(template,str) or not templates(template):
            return rejected([issue('UNKNOWN_TEMPLATE','template','请从 ds catalog --templates 选择模板。')])
        if 'techniques' in brief:
            return rejected([issue('MIXED_TEMPLATE_SELECTION','techniques','请明确选择模板或手动技法，不叠加两个来源。')])
        item=templates(template)[0]
        defaults=deepcopy(item['constraints'])
        c=brief.get('constraints',{})
        if 'primary_box' in c:
            defaults.pop('anchor',None);defaults.pop('visible_height',None)
        effective={k:item[k] for k in ('objective','framing','aspect_ratio','techniques')}
        effective.update({k:v for k,v in brief.items() if k not in ('template','constraints')})
        effective['constraints']={**defaults,**c}
        modified=any(k in brief and not equal(brief[k],item[k]) for k in ('objective','framing','aspect_ratio')) or any(k not in item['constraints'] or not equal(v,item['constraints'][k]) for k,v in c.items())
    else:
        if not any(brief.get(k) for k in ('techniques','constraints','framing','aspect_ratio','relations')):
            return rejected([issue('EXPLICIT_SELECTION_REQUIRED','template','用 ds catalog --templates 查看实图排序模板，再明确选择；也可提供手动视觉技法。')])
        effective={**brief,'constraints':dict(brief.get('constraints',{}))};modified=False
    if 'relations' in brief:
        ev,values,rel_issues=relation_facts
        authored=brief.get('constraints',{})
        available=brief.get('available',{})
        for k,v in values.items():
            if k in authored and not equal(v,authored[k]):
                rel_issues.append(issue('RELATION_CONSTRAINT_CONFLICT','constraints.'+k,'同一作者关系与视觉参数明确冲突。'))
        for k in ev:
            if available.get(k) is False:
                rel_issues.append(issue('RELATION_EVIDENCE_CONFLICT','available.'+k,'明确否定载体与已声明视觉关系冲突。'))
        if any(x['severity']=='error' for x in rel_issues):return rejected(rel_issues)
        c=effective.get('constraints',{})
        # A real region box overrides template planning defaults but never an
        # explicitly authored anchor or height. The common geometry checker
        # verifies any surviving explicit parameters against that actual box.
        if 'primary_box' in values:
            for k in ('anchor','visible_height'):
                if k not in authored:c.pop(k,None)
        c.update(values);effective['constraints']=c
        effective['available']={**available,**ev}
        if template is not None and brief['relations']:modified=True
    if template is not None or relation_facts is not None:
        issues=_geometry_constraint_errors(effective.get('constraints',{}))
        if issues:return rejected(issues)
    opt=_option(effective,brief)
    issues=_semantic_issues(opt)
    if _status(issues)=='invalid':return rejected(issues)
    if relation_facts is not None:
        # Graph was checked at the public boundary. The compiled plan is
        # coordinated once; external validation replays this same path.
        opt['relations'],resolved_issues=resolve(brief['relations'],opt['decisions'],brief.get('constraints',{}))
        issues.extend(relation_facts[2]);issues.extend(resolved_issues)
    issues.extend(evidence_issues(opt))
    opt['validation']=_receipt(issues)
    status=opt['validation']['status']
    if status=='invalid':return rejected(issues)
    return {'kind':'aesthetic_decisions','schema_version':SCHEMA_VERSION,'status':status,
            'template':template,'template_modified':modified,
            'objective':effective.get('objective','balanced'),'options':[opt],'image_quality':'not_inspected',
            'scope':'明确选定的一份审美决策；未评价当前成图，不生成内容或提示词。'}
