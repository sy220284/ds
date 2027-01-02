"""One authored visual graph shared by geometry, attention, colors and light.

All coordinates and intensities are design targets, not image measurements,
and all regions and sources are declared by the author. No subject presets.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import re
import math
from .decision_catalog import BY_ID
from .color_math import palette_metrics, color_target_active
from .composition_evidence import directed_path_witness
from .relation_scope import scope_slice, color_scope_regions
from .light_surface_mechanisms import (source_direction, angular_reach, point_factor, transport_details, rim_contribution,
                                       beam_details, relative_rgb_transfer, enrich_material_relations, shadow_gap)
from .relation_geometry import area_exceeds_capacity
from .design_geometry import issue, number, vector, box_violation, equal, light_vector, visual_weights, color_weights, preferred_anchor_fraction

from .focus_evidence import near_focus_pairs, layered_main, frame_focus_ids
from .visual_precision import (ROOT_EXTRA, REGION_EXTRA, SCHEMA, schema, inspect_precision, resolve_precision, effect_active, surface_supports, occlusion_active, space_evidence, equivalent_focal)

LAYERS = {'near':0,'mid':1,'far':2}
ROLES = {'primary','support','quiet'}
LANDMARKS = {'face','nose','eye','cheek','mouth'}
LINKS = {'balances', 'color-context', 'color-gradient', 'color-mix', 'color-overlap', 'connects', 'contacts', 'continues', 'directs', 'frames', 'leads-to', 'mirror', 'occludes', 'projection-edge', 'refracts', 'repeats', 'separates'}
SHAPES = {'straight','curve','s-curve','c-curve','radial','loop'}
LIGHT_ROLES = {'key','fill','rim','ambient','practical'}
QUALITIES = {'soft','medium','hard','diffuse'}
TEMPERATURES = {'warm','cool','neutral','mixed'}
RESPONSES = {'diffuse','specular','transmission','rim'}
REFLECTANCE = {'matte','glossy','mirror','mixed'}
TRANSMISSION = {'opaque','translucent','transparent'}
COLOR_ROLES = {'dominant','support','accent'}
ROOT_FIELDS={'regions','links','read_order','lights','shadows'}|ROOT_EXTRA
COLOR_FIELDS={'hex','role','area'}|set(SCHEMA['region.color'])
SHADOW_FIELDS={'light','blocker','receiver'}|set(SCHEMA['shadow'])
REGION_FIELDS={'id','role','layer','box','anchor','shape_ratio','weight','focus','protected','color','surface','parent','contour','landmark'}|REGION_EXTRA
LIGHT_FIELDS={'id','role','azimuth_deg','elevation_deg','quality','temperature','strength','emitter','effects','color_hex'}|set(SCHEMA['light'])
LINK_FIELDS={'from','to','kind','shape','points','technique','color_overlap'}|set(SCHEMA['link'])
SURFACE_FIELDS={'reflectance','transmission','texture','normal','roughness','transmission_factor'}|set(SCHEMA['region.surface'])
EFFECT_FIELDS={'region','kind','direct','coverage','strength'}|set(SCHEMA['light.effect'])
HEX = re.compile(r'^#[0-9a-fA-F]{6}$')



@dataclass
class SceneFacts:
    """Validated, detached author facts; this is the sole input to resolution."""
    constraints: dict = field(default_factory=dict)
    available: dict = field(default_factory=dict)
    issues: list = field(default_factory=list)
    regions: dict = field(default_factory=dict)
    links: list = field(default_factory=list)
    lights: dict = field(default_factory=dict)
    shadows: list = field(default_factory=list)
    read_order: list = field(default_factory=list)
    optics: dict = field(default_factory=dict)
    tone: dict = field(default_factory=dict)
    exposure: dict = field(default_factory=dict)
    attention_mix: dict = field(default_factory=dict)
    axis_distances: dict = field(default_factory=dict)
    focus_planes: dict = field(default_factory=dict)
    optical_distances: dict = field(default_factory=dict)
    light_vectors: dict = field(default_factory=dict)
    normals: dict = field(default_factory=dict)
    key_id: str | None = None
    equivalent_focal_mm: float | None = None
    aspect_ratio: str = '9:16'
    framing: str | None = None


def bind_scene(brief: dict) -> SceneFacts:
    """Bind validated top-level author parameters to one canonical scene.

    The public compiler checks scalar types first; this boundary owns relation
    structure and cross-source conflicts, independently from any technique.
    """
    facts=SceneFacts(constraints=deepcopy(brief.get('constraints',{})),
                     available=deepcopy(brief.get('available',{})),
                     aspect_ratio=brief.get('aspect_ratio','9:16'),
                     framing=brief.get('framing'))
    value=deepcopy(brief.get('relations',{}))
    _inspect(value,facts)
    if any(i['severity']=='error' for i in facts.issues):return facts
    c=facts.constraints
    if 'primary_box' in c:
        expected={'anchor':_center(c['primary_box']), 'visible_height':c['primary_box'][3]}
        for k,v in expected.items():
            if k in c and not _same(c[k],v):
                facts.issues.append(issue('GEOMETRY_CONFLICT','constraints.'+k,'明确主体框与作者锁定几何不一致。'))
            c.setdefault(k,v)
    if 'anchor' in c and 'visible_height' in c:
        y=c['anchor'][1];h=c['visible_height']
        if y-h/2 < -1e-9 or y+h/2 > 1+1e-9:
            facts.issues.append(issue('FRAME_OUT_OF_BOUNDS','constraints','明确可见范围超出画幅。'))
    return facts


def _same(a,b):
    return (len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))) if isinstance(a,list) and isinstance(b,list) else equal(a,b)


def _choice(v, choices):
    return isinstance(v,str) and v in choices


def _id(v):
    return isinstance(v,str) and bool(v.strip())


def _point(v):
    return vector(v,2) and all(0<=x<=1 for x in v)


def _unit(v):
    m=max(abs(x) for x in v)
    if m==0:return None
    scaled=[x/m for x in v];norm=math.sqrt(sum(x*x for x in scaled))
    return [x/norm for x in scaled]


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def _center(b):
    return [b[0]+b[2]/2,b[1]+b[3]/2]


def _overlaps(a,b):
    # Test interval overlap, not the product of tiny areas, which can
    # underflow even when both axes have a genuine positive intersection.
    return all(-b[i+2] < b[i]-a[i] < a[i+2] for i in (0,1))


def _contains(b,p):
    return b[0]-1e-9<=p[0]<=b[0]+b[2]+1e-9 and b[1]-1e-9<=p[1]<=b[1]+b[3]+1e-9


def _aspect(s):
    a,b=re.split(r'[:：/]',s)
    return float(a)/float(b)


def _inspect(value,facts):
    """Validate structure/ownership once and infer only directly witnessed carriers."""
    issues=facts.issues;derived={};constraints={};author_constraints=facts.constraints
    def add(code,path,msg,severity='error'):
        issues.append(issue(code,'relations.'+path,msg,severity))
    def fields(obj, allowed, path):
        if not isinstance(obj,dict):
            add('INVALID_RELATION',path,'视觉关系项须为对象。');return False
        for k in obj.keys()-allowed:
            add('UNKNOWN_RELATION_FIELD',path+'.'+str(k),'该字段不属于审美关系。')
        return True
    if not fields(value,ROOT_FIELDS,''):
        return None
    def rows(key):
        val=value.get(key,[])
        if not isinstance(val,list):
            add('INVALID_RELATION',key,'须为列表。');return []
        return val
    regions={};lights={};primary=[];color_areas={}
    for i,r in enumerate(rows('regions')):
        p=f'regions.{i}'
        if not fields(r,REGION_FIELDS,p):continue
        rid=r.get('id')
        if not _id(rid) or rid in regions:
            add('INVALID_REGION_ID',p+'.id','视觉区域须有唯一非空 ID。');continue
        regions[rid]=r
        if not _choice(r.get('role'),ROLES):add('INVALID_REGION_ROLE',p+'.role','选择 primary、support 或 quiet。')
        elif r['role']=='primary':primary.append(r)
        if 'landmark' in r and not _choice(r['landmark'],LANDMARKS):add('INVALID_LANDMARK',p+'.landmark','选择已有明示面部结构 face、nose、eye、cheek 或 mouth。')
        if 'layer' in r and not _choice(r['layer'],LAYERS):add('INVALID_LAYER',p+'.layer','选择 near、mid 或 far。')
        if 'box' in r and box_violation(r['box']):add('FRAME_OUT_OF_BOUNDS',p+'.box','已声明框超出画幅，不裁切或拉伸。')
        if 'anchor' in r and not _point(r['anchor']):add('INVALID_ANCHOR',p+'.anchor','须为画内归一化坐标。')
        if 'contour' in r:
            contour=r['contour']
            if (not isinstance(contour,list) or len(contour)<2 or not all(_point(x) for x in contour)
                    or all(x==contour[0] for x in contour[1:])):
                add('INVALID_REGION_CONTOUR',p+'.contour','轮廓须为至少两个不同的已知画内有序点；闭合以首尾同点表示。')
            else:
                known_box=r.get('box',author_constraints.get('primary_box') if r.get('role')=='primary' else None)
                if known_box is not None and not box_violation(known_box) and any(not _contains(known_box,x) for x in contour):
                    add('CONTOUR_BOX_CONFLICT',p+'.contour','明确轮廓与同区已有可见框矛盾。')
        if 'box' in r and 'anchor' in r and not box_violation(r['box']) and _point(r['anchor']) and r['anchor']!=_center(r['box']):
            if not all(equal(a,b) for a,b in zip(r['anchor'],_center(r['box']))):
                add('GEOMETRY_CONFLICT',p+'.anchor','区域锚点与已有框中心不一致。')
        for k in ('shape_ratio','weight'):
            if k in r and (not number(r[k]) or r[k]<=0):add('INVALID_RELATION_NUMBER',p+'.'+k,'须为有限正数。')
        if 'protected' in r and type(r['protected']) is not bool:add('INVALID_RELATION',p+'.protected','保护区域须为布尔值。')
        if 'focus' in r and not _choice(r['focus'],{'sharp','soft'}):add('INVALID_RELATION',p+'.focus','选择 sharp 或 soft。')
        if 'color' in r and fields(r['color'],COLOR_FIELDS,p+'.color'):
            c=r['color']
            if 'hex' in c and (not isinstance(c['hex'],str) or not HEX.fullmatch(c['hex'])):add('INVALID_TARGET_COLOR',p+'.color.hex','须为 #RRGGBB 设计色。')
            if 'role' in c and not _choice(c['role'],COLOR_ROLES):add('INVALID_COLOR_ROLE',p+'.color.role','请选择 dominant、support、accent。')
            if 'area' in c:
                if not number(c['area']) or not 0<=c['area']<=1:add('INVALID_COLOR_AREA',p+'.color.area','目标色块面积须在0至1。')
                elif r.get('parent') is None or _id(r.get('parent')):
                    color_areas.setdefault(r.get('parent'),[]).append(c['area'])
        if 'surface' in r and fields(r['surface'],SURFACE_FIELDS,p+'.surface'):
            surf=r['surface']
            if 'reflectance' in surf and not _choice(surf['reflectance'],REFLECTANCE):add('INVALID_SURFACE',p+'.surface.reflectance','请选择表面反射性质。')
            if 'transmission' in surf and not _choice(surf['transmission'],TRANSMISSION):add('INVALID_SURFACE',p+'.surface.transmission','请选择透光性质。')
            if 'texture' in surf and type(surf['texture']) is not bool:add('INVALID_SURFACE',p+'.surface.texture','纹理存在性须为布尔值。')
            if 'normal' in surf and (not vector(surf['normal'],3) or not any(surf['normal'])):
                add('INVALID_SURFACE_NORMAL',p+'.surface.normal','受光面法线须为有限非零三维向量。')
            for k in ('roughness','transmission_factor'):
                if k in surf and (not number(surf[k]) or not 0<=surf[k]<=1):
                    add('INVALID_SURFACE',p+'.surface.'+k,'须为零至一的明确材质设计值。')
            if surf.get('transmission')=='opaque' and number(surf.get('transmission_factor')) and surf['transmission_factor']>0:
                add('OPAQUE_TRANSMISSION_CONFLICT',p+'.surface','明确不透光与非零透射系数矛盾。')
    if regions and len(primary)!=1:add('PRIMARY_REGION_CONFLICT','regions','存在视觉区域时，明确一个首读锚点；其他焦点使用辅助区域。')
    if any(sum(v)>1+1e-9 for v in color_areas.values()):add('COLOR_AREA_CONFLICT','regions','同一画面或父区域的互斥目标色块面积合计超过可用范围。')
    def ref(v,path):
        if not _id(v) or v not in regions:
            add('UNKNOWN_REGION',path,'须引用已声明视觉区域。');return False
        return True
    for rid,r in regions.items():
        if 'parent' in r:ref(r['parent'],f'regions.{rid}.parent')
    # Each ownership chain is visited once, including malformed cycles.
    settled=set()
    for rid in regions:
        path=set();node=rid
        while _id(node) and node in regions and node not in settled:
            if node in path:
                add('REGION_PARENT_CYCLE',f'regions.{node}.parent','区域归属不能自循环。');break
            path.add(node);node=regions[node].get('parent')
        settled.update(path)
    links=rows('links')
    for i,l in enumerate(links):
        p=f'links.{i}'
        if not fields(l,LINK_FIELDS,p):continue
        f,t=l.get('from'),l.get('to')
        a=ref(f,p+'.from');b=ref(t,p+'.to')
        if a and b and f==t:add('SELF_RELATION',p,'关系两端须为不同视觉区域。')
        if not _choice(l.get('kind'),LINKS):add('INVALID_RELATION_KIND',p+'.kind','请选择已登记关系。')
        if 'technique' in l and (not _id(l['technique']) or l['technique'] not in BY_ID or BY_ID[l['technique']].axis!='composition'):
            add('UNKNOWN_RELATION_TECHNIQUE',p+'.technique','关系可指向一个明确构图技法 ID。')
        if l.get('kind')=='color-overlap':
            overlap=l.get('color_overlap')
            if ref(overlap,p+'.color_overlap') and overlap in (f,t):
                add('COLOR_OVERLAP_REGION_CONFLICT',p+'.color_overlap','透叠色块须独立于两个未交叠色域。')
        elif 'color_overlap' in l:
            add('COLOR_OVERLAP_RELATION_CONFLICT',p+'.color_overlap','交叠色块只用于 color-overlap 关系。')
        if 'shape' in l and not _choice(l['shape'],SHAPES):add('INVALID_PATH_SHAPE',p+'.shape','请选择视觉动线形态。')
        if 'points' in l:
            pts=l['points']
            if not isinstance(pts,list) or len(pts)<2 or not all(_point(x) for x in pts):
                add('INVALID_PATH_POINTS',p+'.points','至少两个真实画内坐标。')
            elif l.get('kind')=='leads-to' and all(x==pts[0] for x in pts[1:]):
                if l.get('shape')=='loop' and len(pts)==2:
                    add('PATH_GEOMETRY_UNSPECIFIED',p+'.points','闭环起终点可以重合；缺少中间路点，不能推导实测式路径长度。','warning')
                else:
                    add('DEGENERATE_PATH',p+'.points','明确动线的全部路点重合，不能作为已有引导线。')
    order=rows('read_order')
    for i,rid in enumerate(order):ref(rid,f'read_order.{i}')
    if all(_id(x) for x in order) and len(set(order))!=len(order):add('DUPLICATE_READ_REGION','read_order','阅读顺序不要重复登记同一区域，用回环连线表达回读。')
    light_rows=rows('lights')
    for i,l in enumerate(light_rows):
        p=f'lights.{i}'
        if not fields(l,LIGHT_FIELDS,p):continue
        lid=l.get('id')
        if not _id(lid) or lid in lights:add('INVALID_LIGHT_ID',p+'.id','光源须有唯一非空 ID。');continue
        lights[lid]=l
        if not _choice(l.get('role'),LIGHT_ROLES):add('INVALID_LIGHT_ROLE',p+'.role','请选择主光、补光、轮廓、环境或实景光角色。')
        for k in ('azimuth_deg','elevation_deg','strength'):
            if k in l and (not number(l[k]) or (k=='strength' and l[k]<0)):add('INVALID_LIGHT_PARAMETER',p+'.'+k,'须为有限角度或非负相对强度。')
        if 'quality' in l and not _choice(l['quality'],QUALITIES):add('INVALID_LIGHT_PARAMETER',p+'.quality','请选择光质。')
        if 'temperature' in l and not _choice(l['temperature'],TEMPERATURES):add('INVALID_LIGHT_PARAMETER',p+'.temperature','请选择光源冷暖。')
        if 'color_hex' in l and (not isinstance(l['color_hex'],str) or not HEX.fullmatch(l['color_hex'])):
            add('INVALID_LIGHT_COLOR',p+'.color_hex','光源目标色须为 #RRGGBB。')
        if 'emitter' in l:ref(l['emitter'],p+'.emitter')
        ef=l.get('effects',[])
        if not isinstance(ef,list):add('INVALID_LIGHT_EFFECT',p+'.effects','受光关系须为列表。');continue
        for j,e in enumerate(ef):
            q=f'{p}.effects.{j}'
            if not fields(e,EFFECT_FIELDS,q):continue
            ref(e.get('region'),q+'.region')
            if not _choice(e.get('kind'),RESPONSES):add('INVALID_LIGHT_EFFECT',q+'.kind','请选择漫反射、镜面高光、透光或轮廓受光。')
            if 'direct' in e and type(e['direct']) is not bool:add('INVALID_LIGHT_EFFECT',q+'.direct','直接或间接受光须明确为布尔值。')
            if 'coverage' in e and (not number(e['coverage']) or not 0<=e['coverage']<=1):
                add('INVALID_LIGHT_EFFECT',q+'.coverage','目标受光范围须在零至一。')
            if 'strength' in e and (not number(e['strength']) or e['strength']<0):
                add('INVALID_LIGHT_EFFECT',q+'.strength','局部相对作用强度须为有限非负数。')

    # A source without an active key is valid; no second emitter is inferred.
    shadows=rows('shadows')
    for i,s in enumerate(shadows):
        p=f'shadows.{i}'
        if not fields(s,SHADOW_FIELDS,p):continue
        if not _id(s.get('light')) or s['light'] not in lights:add('UNKNOWN_LIGHT',p+'.light','投影须关联已有光源。')
        a=ref(s.get('blocker'),p+'.blocker');b=ref(s.get('receiver'),p+'.receiver')
        if a and b and s['blocker']==s['receiver']:add('SELF_RELATION',p,'遮挡物与投影接收区须分别指定。')
    if any(x['severity']=='error' for x in issues):return None
    facts.regions=regions;facts.lights=lights;facts.links=links;facts.shadows=shadows;facts.read_order=order
    for k in ROOT_EXTRA:setattr(facts,k,value.get(k,{}))
    issues.extend(inspect_precision(facts))
    if any(x['severity']=='error' for x in issues):return None
    # Only direct visual facts; no inference from ID names or missing data.
    if primary:
        r=primary[0]
        if 'box' in r:constraints['primary_box']=r['box']
        if 'anchor' in r:constraints['anchor']=r['anchor']
    active_keys=[l for l in lights.values() if l['role']=='key' and l.get('strength')!=0]
    if len(active_keys)==1:
        l=active_keys[0];facts.key_id=l['id']
        for k in ('azimuth_deg','elevation_deg','quality'):
            if k in l:constraints[('key_'+k) if k.endswith('_deg') else k]=l[k]
    elif len(active_keys)>1:
        receivers=set();overlap=False
        for l in active_keys:
            targets={e['region'] for e in l.get('effects',[]) if effect_active(l,e,regions)}
            overlap=overlap or bool(receivers & targets)
            receivers.update(targets)
        if overlap:add('MULTIPLE_KEY_LIGHTS','lights','多个主光作用域相交；保留各自方向，核对局部主光关系。','warning')
        if any(k in author_constraints for k in ('key_azimuth_deg','key_elevation_deg','quality')):
            add('AMBIGUOUS_KEY_LIGHT','lights','有多个独立主光；全局方向或光质暂不指定具体光源。','conditional')
    if (len({r['layer'] for r in regions.values() if 'layer' in r})>1 or
        len({d for d in facts.axis_distances.values() if d is not None})>1):derived['depth_layers']=True
    if sum('box' in r or 'anchor' in r or (r['role']=='primary' and ('anchor' in author_constraints or 'primary_box' in author_constraints))
           for r in regions.values())>1:derived['multiple_anchors']=True
    if any(r['role']=='support' for r in regions.values()):derived['secondary_region']=True
    if any(r.get('landmark')=='face' for r in regions.values()):derived['face_receiver']=True
    for l in links:
        if l.get('coverage')==0:continue
        k=l['kind']
        if k=='leads-to':
            derived['leading_line']=True
            if l.get('shape') in {'curve','s-curve','c-curve','loop'}:derived['curved_path']=True
        if k=='frames':derived['frame_structure']=True
        if occlusion_active(l):derived['overlap']=True
        if k=='repeats':derived['repetition']=True
        if k=='mirror':derived['reflective_surface']=True
    materials=set()
    for r in regions.values():
        surf=r.get('surface',{})
        for carrier in ('reflective_surface','diffuse_surface','translucent_surface','texture_surface'):
            if surface_supports(surf,carrier):derived[carrier]=True
        if 'reflectance' in surf or 'transmission' in surf:materials.add((surf.get('reflectance'),surf.get('transmission')))
    if any(x[0] is not None and y[0] is not None and x[0]!=y[0] or
           x[1] is not None and y[1] is not None and x[1]!=y[1] for x in materials for y in materials):
        derived['multiple_materials']=True
    if any(any(point!=path[0] for point in path[1:]) for path in [
            *(r.get('motion',{}).get('path',[]) for r in regions.values()),value.get('exposure',{}).get('camera_path',[])] if path):
        derived['motion']=True
    if 'focus_plane_normal' in value.get('optics',{}):derived['visual_plane']=True
    if any(lights[s['light']].get('strength')!=0 and s.get('coverage')!=0 for s in shadows):derived['shadow_carrier']=True
    for k,v in derived.items():
        if facts.available.get(k) is False:add('RELATION_EVIDENCE_CONFLICT','available.'+k,'明确否认载体与已声明事实冲突。')
        facts.available[k]=v
    # Directions are one actual vector rather than independently compared angles.
    angles=('key_azimuth_deg','key_elevation_deg')
    if all(k in constraints and k in author_constraints for k in angles):
        if not _same(light_vector(*(constraints[k] for k in angles)),light_vector(*(author_constraints[k] for k in angles))):
            add('RELATION_CONSTRAINT_CONFLICT','lights','明确主光方向冲突。')
        comparable=set(angles)
    else:comparable=set()
    for k,v in constraints.items():
        if k in author_constraints and k not in comparable:
            old=author_constraints[k]
            same=(equal(math.remainder(v%360-old%360,360),0) if k in angles else _same(v,old))
            if not same:add('RELATION_CONSTRAINT_CONFLICT',k,'两处作者明确参数冲突。')
        author_constraints.setdefault(k,v)
    # Normalization is detached from author data and reused throughout the graph.
    facts.light_vectors={lid:light_vector(l['azimuth_deg'],l['elevation_deg']) if 'azimuth_deg' in l and 'elevation_deg' in l else None
                         for lid,l in lights.items()}
    facts.normals={rid:_unit(r['surface']['normal']) if 'normal' in r.get('surface',{}) else None for rid,r in regions.items()}
    facts.equivalent_focal_mm=equivalent_focal(facts.optics)
    return None


def _normalized_weights(rows):
    if not rows or not all('weight' in r for r in rows):return {}
    m=max(r['weight'] for r in rows);total=sum(r['weight']/m for r in rows)
    return {r['id']:round((r['weight']/m)/total,10) for r in rows}


def _role_distributions(facts,peers,weights,areas,priority,relationship):
    """Project the already-resolved sibling weights and palette area targets."""
    if any('weight' in r for r in peers):
        roles={}
        if weights:
            for r in peers:
                roles[r['role']]=round(roles.get(r['role'],0)+weights[r['id']],10)
        hierarchy={'weight_targets':roles,'weight_scope':'author_sibling_group_not_measured_saliency'}
    elif facts.attention_mix and any('attention' in r for r in peers):
        hierarchy={'weight_targets':{},'weight_scope':'author_attention_channels_not_role_distribution'}
    else:
        hierarchy={'weight_targets':visual_weights(priority) if priority is not None else {},
                   'weight_scope':('design_priority_without_fixed_distribution' if priority in {'polycentric','distributed'} else
                                   'design_priority_not_measured_saliency' if priority is not None else 'unbound')}
    nominal_color_weights=color_weights(relationship) if relationship is not None else {}
    color=({'weight_targets':areas,'weight_scope':'author_frame_area_targets_not_measured'}
           if areas or any(r.get('parent') is None and 'area' in r.get('color',{}) for r in facts.regions.values())
           else {'weight_targets':nominal_color_weights,
                          'weight_scope':'design_distribution_not_measured_area' if nominal_color_weights else 'unbound'})
    return hierarchy,color


def _ancestor_chain(regions,rid):
    chain=[];parent=regions[rid].get('parent')
    while parent is not None:
        chain.append(parent);parent=regions[parent].get('parent')
    return chain





def _independent_depth(child,parent,facts):
    cd,pd=(facts.axis_distances[r['id']] for r in (child,parent))
    return cd is not None and (pd is None or not math.isclose(cd,pd,rel_tol=1e-8))


def _region_index(regions):
    """Parent-first traversal and subtree intervals for a validated forest."""
    children={}
    for rid,r in regions.items():children.setdefault(r.get('parent'),[]).append(rid)
    order=[];start={};end={}
    stack=[(rid,False) for rid in reversed(children.get(None,[]))]
    while stack:
        rid,leaving=stack.pop()
        if leaving:end[rid]=len(order);continue
        start[rid]=len(order);order.append(rid)
        stack.append((rid,True))
        stack.extend((child,False) for child in reversed(children.get(rid,[])))
    return order,start,end


def _contains_descendant(start,end,ancestor,descendant):
    return start[ancestor]<start[descendant]<end[ancestor]


def _distinct_focus_depth(child,parent,coords,regions,facts):
    """Explicitly independent layer/optical data takes precedence over ownership."""
    c,p=regions[child],regions[parent]
    cd,pd=facts.optical_distances[child],facts.optical_distances[parent]
    ci=c.get('focus_detail',{}).get('plane_index',facts.focus_planes[child])
    pi=p.get('focus_detail',{}).get('plane_index',facts.focus_planes[parent])
    return (coords[child]['layer']!=coords[parent]['layer'] or _independent_depth(c,p,facts)
            or ci is not None and ci!=pi
            or cd is not None and (pd is None or not math.isclose(cd,pd,rel_tol=1e-8)))


def _focus_intent(focus_decision,rid):
    local=next((row['targets']['focus'] for row in focus_decision.get('local_targets',[])
                if 'focus' in row['targets'] and rid in row['scope']['ids']),None)
    return local if local is not None else focus_decision.get('focus'),local


def _focus_planning_context(facts,coords,focus_decision):
    frame_ids=frame_focus_ids(facts,focus_decision)
    near=set();far=set();layered=set()
    scopes=[(focus_decision.get('focus'),frame_ids,True)]
    scopes.extend((row['targets']['focus'],set(row['scope']['ids']),False)
                  for row in focus_decision.get('local_targets',[]) if 'focus' in row['targets'])
    for mode,ids,frame in scopes:
        if mode=='near':
            pairs=near_focus_pairs(facts,coords,ids,frame)
            near.update(a for a,b in pairs)
            if frame:far.update(b for a,b in pairs)
        if mode=='layered':
            main=layered_main(facts,ids)
            if main is not None:layered.add(main)
    return near,far,layered


def _sharp_focus_intent(focus,local_focus,layer,relative_near=False,layered_main=False):
    return (focus=='deep' or local_focus in {'selective','macro'} or
            focus=='near' and (layer=='near' or relative_near) or focus=='layered' and layered_main)


def _local_focus_targets(facts,coords,order,focus_decision,context):
    """Resolve local intent parent-first; no distance is fabricated."""
    regions=facts.regions
    near,far,layered=context
    targets={}
    for rid in order:
        r=regions[rid];parent=r.get('parent');layer=coords[rid]['layer']
        detail=r.get('focus_detail',{})
        focus,local_focus=_focus_intent(focus_decision,rid)
        if 'focus' in r:target={'value':r['focus'],'source':'author'}
        elif 'sharpness' in detail:
            target={'value':'sharp' if detail['sharpness']>=.8 else 'unspecified','source':'author_detail'}
        elif _sharp_focus_intent(focus,local_focus,layer,rid in near,rid in layered):
            target={'value':'sharp','source':'technique'}
        elif focus=='split':
            target={'value':'sharp','source':'technique'} if facts.focus_planes[rid] is not None else {'value':'unspecified','source':'unbound'}
        elif local_focus is None and r['role']!='primary' and parent is not None and not _distinct_focus_depth(rid,parent,coords,regions,facts):
            target={'value':targets[parent]['value'],'source':'parent'}
        elif r['role']!='primary' and parent is not None and ('optical_distance_m' in detail or 'plane_index' in detail or 'space' in r) and focus not in {'deep','near'}:
            # The detail has independent optics; a support role cannot turn a
            # measured/declared focal plane into a forced soft-focus decision.
            target={'value':'unspecified','source':'unbound'}
        elif focus in {'selective','layered','edge','macro'} and r['role']=='primary':
            target={'value':'sharp','source':'technique'}
        elif focus=='layered':target={'value':'layered','source':'technique'}
        elif focus in {'selective','macro'} or (focus=='near' and (layer is not None or rid in far)):target={'value':'soft','source':'technique'}
        else:target={'value':'unspecified','source':'unbound'}
        targets[rid]=target
    return {rid:targets[rid] for rid in regions}


def side_light_azimuth(facts,source,default,frame):
    """Choose a mirror of the selected side-light, never a new light or angle."""
    light=facts.lights.get(source,{})
    key=frame or source is not None and source==facts.key_id
    azimuth=light.get('azimuth_deg',facts.constraints.get('key_azimuth_deg') if key else None)
    if azimuth is not None:
        # Both mirrors describe side-light. Other author angles keep their
        # existing expression advisory; author locks are never rewritten.
        return -default if equal(math.remainder((azimuth%360)+default,360),0) else default
    elevation=light.get('elevation_deg',facts.constraints.get('key_elevation_deg') if key else None)
    if elevation is None:return default
    normals=[facts.normals[e['region']] for e in light.get('effects',())
             if e.get('direct') is True and e['kind']=='diffuse' and not e.get('path') and effect_active(light,e,facts.regions)]
    if not normals or any(n is None for n in normals):return default
    def faces_all(angle):
        direction=light_vector(angle,elevation)
        return all(_dot(n,direction)>1e-8 for n in normals)
    return -default if not faces_all(default) and faces_all(-default) else default


def _bound_path_ends(facts,selections,primary):
    """Actual path endpoints directed at this primary, in the selected scope."""
    ends={}
    for row in selections:
        identity=row['id']
        if identity not in {'leading-lines','s-curve','c-curve'}:continue
        _,indexed,_=scope_slice(facts,row)
        for i,link in indexed:
            points=link.get('points')
            if (link['kind']=='leads-to' and link['to']==primary and points and points[0]!=points[-1]
                    and link.get('coverage',1)>0 and directed_path_witness(identity,points,_aspect(facts.aspect_ratio))):
                ends[i]=points[-1]
    return sorted(ends.items())


def _bind_separation_cues(links,regions,palette,focus_targets,illumination):
    """Bind local design cues to an authored pair, never assume pixel adjacency."""
    rim_sources={rid:{e['source'] for e in effects if rim_contribution(e)}
                 for rid,effects in illumination.items()}
    for link in links:
        if link['kind']!='separates':continue
        a,b=link['from'],link['to'];channels=[]
        delta=None
        if a in palette and b in palette:
            ca,cb=palette[a],palette[b]
            delta=round(ca['target_relative_luminance']-cb['target_relative_luminance'],5)
            link['target_luminance_difference']=abs(delta)
            if color_target_active(palette,a) and color_target_active(palette,b):
                if delta:channels.append('value')
                if any(ca[k]!=cb[k] for k in ('target_hue_deg','target_saturation')):
                    channels.append('chromatic')
        if {focus_targets[a]['value'],focus_targets[b]['value']}=={'sharp','soft'}:
            channels.append('focus')
        local=[regions[rid].get('finish',{}).get('local_contrast') for rid in (a,b)]
        stronger=None if None in local or local[0]==local[1] else a if local[0]>local[1] else b
        if stronger is not None:channels.append('local_contrast')
        # A source ID labels a lamp, not the appearance of its rim. Only
        # one-sided rim targets establish a difference without photometry.
        rim={rid:sorted(rim_sources[rid]) for rid,peer in ((a,b),(b,a))
             if rim_sources[rid] and not rim_sources[peer]}
        if rim:channels.append('rim')
        link['separation_cues']={'from_minus_to_target_luminance':delta,'channels':channels,
                                 'stronger_local_contrast_region':stronger,'differential_rim_sources':rim,
                                 'scope':'design_targets_not_measured_boundary'}


def fit_primary(facts,comp,locked,selections,methods):
    """Adjust planned scale only, never modify an existing or author-locked box."""
    p=next((x for x in facts.regions.values() if x['role']=='primary'),{})
    if comp.get('primary_box') is not None:return None
    regions=facts.regions
    # Intersection of every known enclosing box and the canvas.
    left,top,right,bottom=0.,0.,1.,1.
    bounded=False
    for parent in _ancestor_chain(regions,p['id']) if p else ():
        r=regions[parent]
        if 'box' in r:
            l,t,w,h=r['box'];bounded=True
            left,top,right,bottom=max(left,l),max(top,t),min(right,l+w),min(bottom,t+h)
    sr=p.get('shape_ratio')
    lock_h='visible_height' in locked
    lock_a='anchor' in locked or 'anchor' in p
    lock_x=lock_a
    aspect=_aspect(comp['aspect_ratio']);x,y=comp.get('anchor') or (None,None);h=comp.get('visible_height')
    if 'centered' in methods and not lock_a and x is not None:x=.5
    # All declared descendants must fit. A point is a zero-extent bound;
    # absent width stays absent rather than becoming an invented box.
    children=[]
    if p:
        # A contour may be only a known boundary fragment. Its points are
        # actual occupied geometry, not a fabricated complete region box.
        children.extend([*point,0,0] for point in p.get('contour',[]))
        order,start,end=_region_index(regions)
        for rid in order[start[p['id']]+1:end[p['id']]]:
            r=regions[rid]
            if 'box' in r:children.append(r['box'])
            else:
                if 'anchor' in r:children.append([*r['anchor'],0,0])
                children.extend([*point,0,0] for point in r.get('contour',[]))
    bounds=None
    if children:
        bounds=[min(b[0] for b in children),min(b[1] for b in children),
                max(b[0]+b[2] for b in children),max(b[1]+b[3] for b in children)]
    def limits(domain):
        l,t,r,b=domain
        cap=b-t
        if sr is not None:
            cap=min(cap,(r-l)*aspect/sr)
            if lock_x:cap=min(cap,2*min(x-l,r-x)*aspect/sr)
        if lock_a:cap=min(cap,2*min(y-t,b-y))
        need=0
        if bounds:
            dl,dt,dr,db=bounds;need=db-dt
            if sr is not None:
                need=max(need,(dr-dl)*aspect/sr)
                if lock_x:need=max(need,2*max(abs(dl-x),abs(dr-x))*aspect/sr)
            if lock_a:need=max(need,2*max(abs(dt-y),abs(db-y)))
        return cap,need
    domain=(left,top,right,bottom)
    physical_cap,need=limits(domain)
    # A partially authored geometry still has a real feasibility envelope:
    # an explicit height may exceed enclosing bounds even without an anchor.
    # Only actual locks constrain this envelope; an aesthetic preference may move.
    def feasible(cap,required):
        return (required<=cap+1e-9 and (sr is None or cap>0)
                and (not lock_h or required-1e-9<=h<=cap+1e-9))
    if not feasible(physical_cap,need):
        return '已有范围、形状比例或作者锁定几何不能同时容纳。'
    # A declared frame link is a visual preference, not a new containment
    # assertion. Use its intersection only when unlocked and feasible;
    # indirect or incompatible frames leave the real domain untouched.
    frame_links={}
    if p:
        for row in selections:
            if row['id']!='frame-within':continue
            _,indexed,_=scope_slice(facts,row)
            for i,link in indexed:
                if (link['kind']=='frames' and link['to']==p['id'] and link.get('coverage',1)>0
                        and 'box' in regions[link['from']]):
                    frame_links[i]=link
    framed=False
    if frame_links:
        candidate=domain
        for link in frame_links.values():
            l,t,w,bh=regions[link['from']]['box']
            candidate=(max(candidate[0],l),max(candidate[1],t),
                       min(candidate[2],l+w),min(candidate[3],t+bh))
        cl,ct,cr,cb=candidate
        if cl<cr and ct<cb:
            cap,required=limits(candidate)
            frame_box=[cl,ct,cr-cl,cb-ct]
            if cap>0 and feasible(cap,required) and (bounds is None or
                    (_contains(frame_box,bounds[:2]) and _contains(frame_box,bounds[2:]))):
                left,top,right,bottom=candidate
                physical_cap,need=cap,required;bounded=True;framed=True
    # Only an explicit framing or selected spatial placement mechanism with
    # real geometric context may introduce a preference. No default scene,
    # arbitrary focal point, or unrelated framing is supplied.
    chosen=next((k for k in ('centered','thirds','golden-ratio','five-grid') if k in methods),None)
    side=comp.get('negative_space')
    context=(sr is not None or bounded or h is not None or facts.framing is not None or side is not None)
    directed=(chosen is not None and context) or framed or (side is not None and 'negative-space' in methods)
    explicit_frame=facts.framing is not None and (sr is not None or chosen is not None or bounded or lock_a)
    if x is None and (directed or explicit_frame):
        fraction=preferred_anchor_fraction(chosen) if chosen else .5
        if chosen!='centered':
            if side=='right':fraction=1-fraction if chosen else 1/3
            elif side=='left' and chosen is None:fraction=2/3
            elif side=='balanced' and chosen is None:fraction=.5
        x=.5 if chosen=='centered' else left+fraction*(right-left)
        y=(top+bottom)/2
        if side in {'top','bottom'} and chosen!='centered':
            y+=(bottom-top)*(.12 if side=='top' else -.12)
    if h is None and (explicit_frame or directed and (sr is not None or bounded)):
        # Framing preference is relative to the available context; when the
        # technique alone requests placement of a real shape/frame, retain
        # room around it without assigning a fictitious framing category.
        h={'close':.86,'medium':.84,'full':.84,'environment':.69,'wide':.52}.get(facts.framing,.84)
    if x is None or h is None:
        if x is not None and not lock_a:comp['anchor']=[min(max(x,left),right),min(max(y,top),bottom)]
        return None
    # Framing is a fraction of the available visual context, not a demand
    # to use the largest feasible extent. Prefer global anchors that fit.
    if bounded and not lock_a:
        if not lock_x and not left<=x<=right:x=left+x*(right-left)
        if not top<=y<=bottom:y=top+y*(bottom-top)
    def fit_side(x,y,h,need):
        """Apply the same feasible scale, margins and child bounds to either side."""
        preferred_h=h*(bottom-top) if bounded else h
        preferred_cap=.95*physical_cap
        if chosen is not None and sr is not None and not lock_a and not lock_h:
            # When both scale and anchor can move, first try the selected skeleton
            # with enough room for the declared descendants and a margin; move its
            # anchor only when this preference is geometrically infeasible.
            inner_left=max(left,.025);inner_right=min(right,.975)
            anchor_cap=2*min(x-inner_left,inner_right-x)*aspect/sr
            anchor_need=need
            if bounds:
                anchor_need=max(anchor_need,2*max(abs(bounds[0]-x),abs(bounds[2]-x))*aspect/sr)
            if anchor_cap>0 and anchor_need<=min(anchor_cap,physical_cap):
                preferred_cap=min(preferred_cap,anchor_cap);need=anchor_need
        if not lock_h and physical_cap>0:
            h=min(max(min(preferred_h,preferred_cap),need),physical_cap)
        w=h*sr/aspect if sr is not None else 0
        if not lock_a and 0<=w<=1+1e-9 and 0<h<=1+1e-9:
            mx=.025 if not lock_h and w<=.95+1e-9 else 0
            my=.025 if not lock_h and h<=.95+1e-9 else 0
            xlo,xhi=left+w/2,right-w/2;ylo,yhi=top+h/2,bottom-h/2
            if bounds:
                l,t,r,b=bounds
                if sr is not None:xlo=max(xlo,r-w/2);xhi=min(xhi,l+w/2)
                ylo=max(ylo,b-h/2);yhi=min(yhi,t+h/2)
            if max(xlo,w/2+mx)<=min(xhi,1-w/2-mx):xlo=max(xlo,w/2+mx);xhi=min(xhi,1-w/2-mx)
            if max(ylo,h/2+my)<=min(yhi,1-h/2-my):ylo=max(ylo,h/2+my);yhi=min(yhi,1-h/2-my)
            if not lock_x and xlo<=xhi+1e-9:x=min(max(x,xlo),xhi)
            if ylo<=yhi+1e-9:y=min(max(y,ylo),yhi)
        return x,y,h
    default=fit_side(x,y,h,need)
    if (p and not lock_a and side not in {'left','right','balanced'} and sr is not None
            and chosen in {'thirds','golden-ratio','five-grid'}):
        ends=_bound_path_ends(facts,selections,p['id'])
        if ends:
            mirror=fit_side(left+right-x,y,h,need)
            def receives(candidate):
                cx,cy,height=candidate;width=height*sr/aspect
                b=[cx-width/2,cy-height/2,width,height]
                return all(_contains(b,pt) for _,pt in ends)
            ordinary,mirrored=receives(default),receives(mirror)
            if ordinary!=mirrored:
                if mirrored:default=mirror
                comp['anchor_basis']={'kind':'authored_path_endpoints','links':[i for i,_ in ends]}
    x,y,h=default
    if h>0 and number(h):comp['visible_height']=h
    if not lock_a:comp['anchor']=[x,y]
    return None


def resolve_scene(facts,decisions,selections):
    """Coordinate an already inspected graph and compiled decisions once."""
    issues=[]
    def add(code,path,msg,severity='error'):issues.append(issue(code,'relations.'+path,msg,severity))
    regions=facts.regions;author_constraints=facts.constraints
    primary=next((x for x in regions.values() if x['role']=='primary'),None)
    comp=decisions['composition'];light=decisions['lighting'];color=decisions['color']
    a=_aspect(comp.get('aspect_ratio') or facts.aspect_ratio)
    comp['aspect_ratio']=comp.get('aspect_ratio') or facts.aspect_ratio
    methods={s['id'] for s in selections if s['scope']['kind']=='frame'}
    # A locked value always outranks planned geometry; an existing box has
    # exact dimensional authority, independently of technique targets.
    for k in ('anchor','visible_height','primary_box','negative_space'):
        if k in author_constraints:comp[k]=deepcopy(author_constraints[k])
        else:comp.setdefault(k,None)
    if facts.framing is not None:comp['framing']=facts.framing
    comp.setdefault('no_crop',True)
    box=comp['primary_box']
    if box is not None:
        if 'anchor' not in author_constraints:comp['anchor']=_center(box)
        if 'visible_height' not in author_constraints:comp['visible_height']=box[3]
    conflict=fit_primary(facts,comp,author_constraints,selections,methods)
    if conflict:add('SHAPE_OUT_OF_FRAME','geometry',conflict)
    h=comp['visible_height'];anchor=comp['anchor'];box=comp['primary_box']
    if anchor is not None and h is not None and (anchor[1]-h/2<-1e-9 or anchor[1]+h/2>1+1e-9):
        add('FRAME_OUT_OF_BOUNDS','geometry','可见几何超出画幅。')
    # Key direction is an authored or explicitly selected target; never
    # synthesize an actual emitter. A single selected angle is insufficient.
    for k in ('key_azimuth_deg','key_elevation_deg','quality','fill'):
        if k in author_constraints:light[k]=author_constraints[k]
    if light.get('key_azimuth_deg') is not None and light.get('key_elevation_deg') is not None:
        light['key_vector']=light_vector(light['key_azimuth_deg'],light['key_elevation_deg'])
    eq=facts.equivalent_focal_mm
    if eq is not None and eq>0 and decisions['camera'].get('projection') in (None,'perspective') and 'focal_mm' not in author_constraints:
        decisions['camera']['focal_mm']=eq
    scope='declared_box' if box is not None else 'unknown_width'
    if primary is not None:
        sr=primary.get('shape_ratio')
        if box is not None and sr is not None and not math.isclose(box[2]*a/box[3],sr,rel_tol=1e-8):
            add('SHAPE_RATIO_CONFLICT','geometry','已有框的画幅几何和声明的视觉形状比例不一致。')
        if box is None and sr is not None and h is not None and anchor is not None:
            w=h*sr/a
            if not number(w) or w<=0:
                add('SHAPE_OUT_OF_FRAME','geometry','既定形体不能容纳于当前画幅，不裁切或变形。')
            else:
                box=[max(0,anchor[0]-w/2),max(0,anchor[1]-h/2),w,h]
                if anchor[0]-w/2 < -1e-8 or anchor[1]-h/2 < -1e-8 or box_violation(box):
                    add('SHAPE_OUT_OF_FRAME','geometry','既定形体比例与明确锚点/占高不相容，不裁切或变形。')
                scope='planned_shape'
    margins=({'top':anchor[1]-h/2,'bottom':1-anchor[1]-h/2,'left':None,'right':None}
             if box is None and anchor is not None and h is not None else None)
    if box is not None and not box_violation(box):
        margins=dict(zip(('left','top','right','bottom'),(round(box[0],10),round(box[1],10),round(max(0,1-box[0]-box[2]),10),round(max(0,1-box[1]-box[3]),10))))

        if box[2]*box[3]>=1-1e-9 and methods & {'negative-space','count-white'}:
            add('NEGATIVE_SPACE_CONFLICT','geometry','主区矩形框填满画面；外部留白空间不足，内部负形仍可能存在。','warning')
        side=comp.get('negative_space')
        opposite={'left':'right','right':'left','top':'bottom','bottom':'top'}
        if side in opposite and margins[side]<margins[opposite[side]]-1e-8:
            add('NEGATIVE_SPACE_DIRECTION_NOTE','geometry','明确留白方向与主体框提供的空间不一致；可保留有意的不等量配重。','warning')
    comp['primary_box']=deepcopy(box)
    order,start,end=_region_index(regions)
    def ancestor(a,b):return _contains_descendant(start,end,a,b)
    effective_layers={}
    for rid in order:
        r=regions[rid];parent=r.get('parent')
        effective_layers[rid]=r.get('layer') if 'layer' in r else (
            effective_layers[parent] if parent is not None and not _independent_depth(r,regions[parent],facts) else None)
    coords={}
    for rid,r in regions.items():
        b=box if r is primary and box is not None else r.get('box')
        if r is not primary and b is not None and 'shape_ratio' in r and not math.isclose(b[2]*a/b[3],r['shape_ratio'],rel_tol=1e-8):
            add('SHAPE_RATIO_CONFLICT','geometry','辅助区域已有框与已声明形状比例不一致。')
        pt=anchor if r is primary else r.get('anchor',_center(b) if b is not None else None)
        surface=deepcopy(r.get('surface',{}))
        if facts.normals[rid] is not None:surface['normal']=facts.normals[rid]
        coords[rid]={'role':r['role'],'layer':effective_layers[rid],'box':deepcopy(b),'anchor':deepcopy(pt),
                     'surface':surface,'protected':r.get('protected',False),'parent':r.get('parent'),
                     'anchor_source':'author' if ('anchor' in r or 'box' in r or
                            (r is primary and ('anchor' in author_constraints or 'primary_box' in author_constraints)))
                            else 'planned' if pt is not None else 'unbound'}
        if 'contour' in r:coords[rid]['contour']=deepcopy(r['contour'])
        if 'landmark' in r:coords[rid]['landmark']=r['landmark']
    # Carry the tightest known bound on each edge, and its actual author
    # source, through unbounded intermediate regions. No quadratic ancestry
    # copies or invented width for an unknown-width primary.
    inherited={}
    for rid in order:
        r=regions[rid];parent=r.get('parent')
        bounds=list(inherited[parent]) if parent is not None else [(None,None)]*4
        if parent is not None:
            pb=coords[parent]['box']
            limits=([pb[0],pb[1],pb[0]+pb[2],pb[1]+pb[3]] if pb is not None else
                    [None,anchor[1]-h/2,None,anchor[1]+h/2] if regions[parent] is primary and anchor is not None and h is not None else [None]*4)
            for i,v in enumerate(limits):
                old,_=bounds[i]
                if v is not None and (old is None or (v>old if i<2 else v<old)):bounds[i]=(v,parent)
        inherited[rid]=bounds
        b=coords[rid]['box'];pt=coords[rid]['anchor']
        extent=([b[0],b[1],b[0]+b[2],b[1]+b[3]] if b is not None else
                [pt[0],pt[1]-h/2,pt[0],pt[1]+h/2] if r is primary and pt is not None and h is not None else
                [*pt,*pt] if pt is not None else None)
        if 'contour' in r:
            contour=r['contour']
            known=[min(p[0] for p in contour),min(p[1] for p in contour),
                   max(p[0] for p in contour),max(p[1] for p in contour)]
            extent=known if extent is None else [min(extent[0],known[0]),min(extent[1],known[1]),
                                                  max(extent[2],known[2]),max(extent[3],known[3])]
        if extent is not None:
            for i,(v,owner) in enumerate(bounds):
                if v is not None and (extent[i]<v-1e-9 if i<2 else extent[i]>v+1e-9):
                    add('SUBREGION_OUTSIDE_PARENT','regions',
                        f'明确细部区域 {rid} 超出已声明祖先区域 {owner} 的已知范围，不推测重新裁切。')
                    break
    explicit_occlusions={(l['from'],l['to']) for l in facts.links if occlusion_active(l)}
    if any(c['protected'] and c['box'] is not None for c in coords.values()):
        # Sweep authored/planned box x-intervals before testing depth and
        # ancestry. Use a difference, not x+width, to retain tiny intervals.
        active=[]
        for rid,c in sorted(((rid,c) for rid,c in coords.items() if c['box'] is not None),
                            key=lambda item:item[1]['box'][0]):
            b=c['box']
            active=[(other,o) for other,o in active if b[0]-o['box'][0]<o['box'][2]]
            for other,o in active:
                if not (c['protected'] or o['protected']):continue
                d,od=facts.axis_distances[rid],facts.axis_distances[other]
                layer,olayer=c['layer'],o['layer']
                if d is not None and od is not None:depth,other_depth=d,od
                elif layer is not None and olayer is not None:depth,other_depth=LAYERS[layer],LAYERS[olayer]
                else:continue
                if depth==other_depth:continue
                near,far=(other,rid) if other_depth<depth else (rid,other)
                if (not coords[far]['protected'] or (near,far) in explicit_occlusions or
                        ancestor(near,far) or ancestor(far,near)):continue
                if _overlaps(o['box'],b):
                    add('POTENTIAL_FOREGROUND_OCCLUSION','regions','靠前区域框与受保护区域框相交；仅提示潜在遮挡，不认定实际像素。','warning')
            active.append((rid,c))
    read_order=deepcopy(facts.read_order)
    if read_order and primary is not None and read_order[0]!=primary['id']:
        add('READ_ORDER_NOTE','read_order','明确阅读顺序与指定首读区域不同；保留作者自由设计。','warning')
    if not read_order and primary is not None:
        peer_parents=list(dict.fromkeys((primary.get('parent'),None)))
        read_order=[primary['id']]+[r['id'] for role in ('support','quiet') for parent in peer_parents
                                  for r in regions.values() if r['role']==role and r.get('parent')==parent]
    groups={}
    for r in regions.values():groups.setdefault(r.get('parent'),[]).append(r)
    weights=_normalized_weights(groups.get(None,[]))
    detail_weights={k:_normalized_weights(v) for k,v in groups.items() if k is not None}
    primary_weights=(weights if primary is None or primary.get('parent') is None else detail_weights[primary['parent']])
    if primary is not None and primary['id'] in primary_weights and any(w>primary_weights[primary['id']] for rid,w in primary_weights.items() if rid!=primary['id']):
        add('VISUAL_WEIGHT_COMPETITION','regions','辅助区域视觉权重超过主锚点；确认这是有意的审美安排。','warning')
    layers={k:[] for k in ('near','mid','far','unspecified')}
    focus_context=_focus_planning_context(facts,coords,decisions['focus'])
    focus_targets=_local_focus_targets(facts,coords,order,decisions['focus'],focus_context)
    for rid,r in regions.items():
        layers[coords[rid]['layer'] or 'unspecified'].append(rid)
        if r.get('focus')=='soft' and r.get('focus_detail',{}).get('sharpness',0)>=.8:
            add('FOCUS_DETAIL_NOTE','regions.'+rid+'.focus_detail','明示柔焦与高局部清晰目标并存；核对有意的光学柔化、局部锐度关系。','warning')
        if r['role']=='primary' and focus_targets[rid]['value']=='soft':
            add('PRIMARY_FOCUS_NOTE','regions','主锚点为柔焦；保留作者创作选择。','warning')
        explicit_focus,local_focus=_focus_intent(decisions['focus'],rid)
        if _sharp_focus_intent(explicit_focus,local_focus,coords[rid]['layer'],rid in focus_context[0],rid in focus_context[2]) and r.get('focus')=='soft':
            add('FOCUS_EXPRESSION_NOTE','regions.'+rid+'.focus','所选清晰目标与明确局部柔焦有所不同，保留作者的局部表达。','warning')
    areas={};palette={};detail_areas={}
    color_modes={}
    for local in color.get('local_targets',[]):
        if 'mode' not in local['targets']:continue
        for rid in color_scope_regions(facts,local['scope'],local['role']):
            color_modes.setdefault(rid,set()).add(local['targets']['mode'])
    for rid,r in regions.items():
        if 'color' not in r:continue
        c=r['color']
        if 'area' in c:
            parent=r.get('parent')
            if 'role' in c:
                target=areas if parent is None else detail_areas.setdefault(parent,{})
                target[c['role']]=round(target.get(c['role'],0)+c['area'],10)
            b=coords[rid]['box'];pb=coords[parent]['box'] if parent is not None else None
            if area_exceeds_capacity(c['area'],b,pb,local=parent is not None):
                add('REGION_COLOR_AREA_NOTE','regions','色块面积目标超过此区域框上限；核对面积口径，保留明确作者目标。','warning')
        # Palette metrics describe final targets, never intrinsic or illuminating color.
        if 'hex' not in c:continue
        palette[rid]={**deepcopy(c),**palette_metrics(c['hex']),
                      'area_scope':'within_parent' if r.get('parent') is not None else 'frame'}
        local_modes=color_modes.get(rid,())
        frame_mode='achromatic' if color.get('relationship')=='achromatic' or facts.constraints.get('saturation')==0 else color.get('mode')
        local_mode=('achromatic' if 'achromatic' in local_modes else 'color' if 'color' in local_modes else frame_mode)
        if local_mode=='achromatic' and color_target_active(palette,rid) and palette[rid]['target_hue_deg'] is not None:
            add('ACHROMATIC_TARGET_CONFLICT','regions','灰阶成像与明确有色的渲染目标互斥。')
    accent_scopes=[]
    if color.get('relationship')=='accent' or 'muted-accent' in methods:
        accent_scopes.append({None:areas,**detail_areas})
    for row in selections:
        if row['id']!='muted-accent' or row['scope']['kind']=='frame':continue
        selected_areas={}
        for rid in row['scope']['ids']:
            r=regions[rid];c=r.get('color',{})
            if 'area' in c and 'role' in c:
                group=selected_areas.setdefault(r.get('parent'),{})
                group[c['role']]=group.get(c['role'],0)+c['area']
        accent_scopes.append(selected_areas)
    noted=set()
    for accent_scope in accent_scopes:
        for parent,area in accent_scope.items():
            if parent not in noted and 'dominant' in area and area.get('accent',0)>area['dominant']:
                add('COLOR_ACCENT_WEIGHT_NOTE','regions' if parent is None else 'regions.'+parent,
                    '同一归属组内强调色面积超过主要色域；确认视觉权重安排。','warning')
                noted.add(parent)
    peers=groups.get(primary.get('parent'),[]) if primary is not None else []
    h_weights,c_weights=_role_distributions(facts,peers,primary_weights,areas,
                                           decisions['hierarchy'].get('priority'),color.get('relationship'))
    decisions['hierarchy'].update(h_weights);color.update(c_weights)
    links=[]
    selected={s['id'] for s in selections}
    for i,link in enumerate(facts.links):
        l=deepcopy(link);f,t=l['from'],l['to'];src,dst=regions[f],regions[t]
        bc,tc=coords[f]['box'],coords[t]['box'];k=l['kind']
        if 'technique' in l and l['technique'] not in selected:
            add('RELATION_TECHNIQUE_UNSELECTED','links','声明视觉联系可保留，但绑定技法没有在当前方案被明确选用。','warning')
        if occlusion_active(l):
            if coords[f]['layer'] is not None and coords[t]['layer'] is not None and LAYERS[coords[f]['layer']]>LAYERS[coords[t]['layer']]:
                if 'layer' in src and 'layer' in dst:
                    add('OCCLUSION_DEPTH_CONFLICT','links','明确远层不能遮住相机前的明确近层。')
                else:
                    add('OCCLUSION_DEPTH_NOTE','links','归属组默认层级与声明遮挡方向不同，核对独立局部深度。','warning')
            if bc is not None and tc is not None and not _overlaps(bc,tc):add('OCCLUSION_GEOMETRY_CONFLICT','links','已声明遮挡但两个可见框没有重叠。')
            if dst.get('protected') and (bc is None or tc is None or _overlaps(bc,tc)):
                add('PROTECTED_REGION_OCCLUDED','links','明示不得遮挡的区域与明确遮挡关系互斥。')
            elif dst['role']=='primary':add('PRIMARY_OCCLUSION_NOTE','links','主锚点存在明确遮挡，保持作者指定的可辨轮廓。','warning')
            for rid,r in regions.items():
                if ancestor(t,rid) and r.get('protected') and bc is not None and coords[rid]['box'] is not None and _overlaps(bc,coords[rid]['box']):
                    add('PROTECTED_SUBREGION_RISK','links','遮挡区边界与受保护细部框相交；仅为几何风险，不把框重合当成实际像素遮挡。','warning')
        elif k=='mirror' and l.get('coverage')!=0 and src.get('surface',{}).get('reflectance')=='matte':
            add('MIRROR_SURFACE_CONFLICT','links','明确哑光反射性质不能作为清晰镜像载体。')
        if 'points' in l and tc is not None and k=='leads-to' and not _contains(tc,l['points'][-1]):
            add('PATH_ENDPOINT_NOTE',f'links.{i}',f'动线 {f} → {t} 的终点未落到目标框；可保留间接阅读路径。','warning')
        l['anchor_route']=[coords[f]['anchor'],coords[t]['anchor']]
        links.append(l)
    silhouettes=[s['scope'] for s in selections if s['id']=='silhouette']
    def silhouette_receiver(rid):
        return any((q['kind']=='frame' and primary is not None and
                    (primary['id']==rid or ancestor(primary['id'],rid))) or
                   (q['kind'] in {'region','regions'} and any(t==rid or ancestor(t,rid) for t in q['ids']))
                   for q in silhouettes)
    lights=[];lightmap={};illumination={rid:[] for rid in regions}
    for src in facts.lights.values():
        l=deepcopy(src);l['active']=l.get('strength')!=0
        local_targets={}
        for local in light.get('local_targets',[]):
            if local['scope']['kind']=='light' and l['id'] in local['scope']['ids']:
                local_targets.update(local['targets'])
        authored_angles=set(k for k in ('azimuth_deg','elevation_deg') if k in src)
        for k,target in (('azimuth_deg','key_azimuth_deg'),('elevation_deg','key_elevation_deg'),('quality','quality')):
            if k in l:continue
            if l['id']==facts.key_id and target in author_constraints:
                l[k]=author_constraints[target];authored_angles.add(k)
            elif target in local_targets:l[k]=local_targets[target]
            elif l['id']==facts.key_id and light.get(target) is not None:l[k]=light[target]
        l['vector']=facts.light_vectors[src['id']]
        if l['vector'] is None and l.get('azimuth_deg') is not None and l.get('elevation_deg') is not None:
            l['vector']=light_vector(l['azimuth_deg'],l['elevation_deg'])
        l['vector_source']='unbound' if l['vector'] is None else 'author' if {'azimuth_deg','elevation_deg'}<=authored_angles else 'technique'
        for e in l.get('effects',[]):
            r=regions[e['region']];surface=r.get('surface',{});response=e['kind']
            normal=coords[r['id']]['surface'].get('normal')
            beam=beam_details(l,e,regions)
            active=effect_active(l,e,regions,beam=beam)
            incident=None;mirror_alignment=None;reachable=None
            effect_vector,effect_vector_source,point_distance=source_direction(l,r['id'],facts)
            incidence_severity='error' if effect_vector_source in ('author','geometry') else 'warning'
            if e.get('direct') is True and normal is not None and effect_vector is not None:
                incident=round(max(-1,min(1,_dot(normal,effect_vector))),10)
                reachable=angular_reach(incident,l)
                if response=='diffuse' and active:
                    if reachable < -1e-8:add('DIRECT_RECEIVER_BACKFACE','lights','明示定向光不能直接漫射照亮朝向相反的局部面；间接光与透射另行表达。',incidence_severity)
                    elif reachable<=1e-8:add('GRAZING_RECEIVER_NOTE','lights','主光与接收面近乎相切；直接漫射效果可能很弱。','warning')
                if response=='specular' and active and reachable<-1e-8:
                    add('DIRECT_RECEIVER_BACKFACE','lights','明确法线背向光源，直接镜面受光不成立。',incidence_severity)
                if response=='specular' and active and incident>1e-8:
                    reflected=[2*incident*n-v for n,v in zip(normal,effect_vector)]
                    ideal=_unit(reflected)
                    mirror_alignment=ideal[2] if ideal is not None else None
            transport=transport_details(e,facts) if active else []
            rgb_transfer=relative_rgb_transfer(e)
            illumination[r['id']].append({'source':l['id'],'role':l['role'],'kind':response,
                                         'temperature':l.get('temperature'),'color_hex':l.get('color_hex'),
                                         'strength':l.get('strength'),'effect_strength':e.get('strength'),
                                         'coverage':e.get('coverage'),'direct':e.get('direct'),
                                         'angular_size_deg':l.get('angular_size_deg'),'path':deepcopy(e.get('path',[])),
                                         'vector':deepcopy(effect_vector),'vector_source':effect_vector_source,'incidence_cosine':incident,
                                         **({'angular_reach_cosine':reachable} if reachable is not None and l.get('angular_size_deg') is not None else {}),
                                         **({'point_distance_m':point_distance,'cosine_inverse_square':point_factor(incident,point_distance)} if point_distance is not None and e.get('direct') is True else {}),
                                         **({'ray_points_m':deepcopy(e['ray_points_m'])} if 'ray_points_m' in e else {}),
                                         **({'transport':transport} if transport else {}),
                                         **({'relative_rgb_transfer':rgb_transfer} if rgb_transfer is not None else {}),
                                         **({'pattern_source':e['pattern_source']} if 'pattern_source' in e else {}),
                                         **beam,
                                         'ideal_mirror_camera_alignment':mirror_alignment,
                                         'active':active,'scope':'geometric_incidence_not_rendered_intensity'})
            if active and response=='transmission' and surface.get('transmission')=='opaque':
                add('OPAQUE_TRANSMISSION_CONFLICT','lights','不透光表面不能承担明确的透射受光。')
            if active and response=='specular' and surface.get('reflectance')=='matte':
                add('SPECULAR_SURFACE_NOTE','lights','哑光区域的镜面高光应克制，保留实际材质。','warning')
            in_primary=primary is not None and (r is primary or ancestor(primary['id'],r['id']))
            positive=active and e.get('strength',l.get('strength',0))>0
            if response=='diffuse' and positive and l['role'] in {'fill','ambient'}:
                if in_primary and l['role']=='fill' and author_constraints.get('fill')=='none':
                    if r is primary:
                        add('FILL_ROLE_CONFLICT','lights','明确无补光与主区正补光目标矛盾。')
                    else:
                        add('LOCAL_FILL_NOTE','lights','全局无补光与细部局部补光目标并存；保留明确局部意图，核对作用范围。','warning')
                elif silhouette_receiver(r['id']):
                    add('SILHOUETTE_LOCAL_FILL_NOTE','lights','剪影存在局部补光或环境亮度目标；核对暗形是否仍可辨。','warning')
        lights.append(l);lightmap[l['id']]=l
    _bind_separation_cues(links,regions,palette,focus_targets,illumination)
    shadows=[]
    for s in facts.shadows:
        l=lightmap[s['light']]
        normal=coords[s['receiver']]['surface'].get('normal')
        tangent=None
        shadow_vector,_,_=source_direction(l,s['blocker'],facts)
        if normal is not None and shadow_vector is not None and l.get('strength')!=0 and s.get('coverage')!=0:
            ray=[-x for x in shadow_vector];d=_dot(ray,normal)
            projected=[v-d*n for v,n in zip(ray,normal)]
            tangent=_unit(projected) if math.hypot(*projected)>1e-8 else None
        row={**deepcopy(s),'light_vector':deepcopy(shadow_vector),'plane_tangent_hint':tangent,'active':l.get('strength')!=0 and s.get('coverage')!=0,
             'edge_quality_target':l.get('quality'),'scope':'light_direction_not_projected_shadow_pixels'}
        if row['active']:row.update(shadow_gap(row,facts,{'regions':coords,'links':links}))
        shadows.append(row)
        if shadow_vector is None and l['role']!='ambient' and l.get('strength')!=0 and s.get('coverage')!=0:add('SHADOW_DIRECTION_NOTE','shadows','未声明定向光位，保留投影角色，不推测方向。','warning')
    precision=resolve_precision(facts,decisions,coords,palette,links,a,illumination)
    enrich_material_relations(facts,illumination,precision,{'regions':coords,'links':links})
    for i,row in enumerate(precision['composition']):
        if (row['kind']=='frames' and 'frame-within' in selected
                and row.get('geometry',{}).get('target_box_coverage')==0):
            add('FRAME_RELATION_GEOMETRY_NOTE',f'links.{i}',
                f"框景 {row['from']} → {row['to']} 的已知矩形范围没有交集；核对是否为预期的间接框景，保留作者意图。",'warning')
    pc=precision['camera'];eq=pc.get('diagonal_equivalent_mm');actual=pc.get('equivalent_view_angle_mm')
    if eq is not None and eq>0 and actual is not None and not math.isclose(eq,actual,rel_tol=.01):
        if 'focal_mm' in author_constraints:add('OPTICAL_VIEW_ANGLE_NOTE','optics','实际感光面和物理焦距推得的对角等效值与明示视角意图不同；保留作者约束。','warning')
        else:add('OPTICAL_VIEW_ANGLE_DRIFT','optics','未锁定视角应与明确物理光学数据协调。')
    sensor=pc.get('sensor_aspect')
    if sensor is not None and not math.isclose(sensor,a,rel_tol=1e-8):
        add('SENSOR_CANVAS_NOTE','optics','物理感光面比例与设计画幅不同；视场仍按声明感光面计算，原生画面适配方式未知，不裁切。','warning')
    # Compare only the author's common, complete attention mix; a child detail
    # never competes directly with its parent or a region in another group.
    # Avoid repeating the existing legacy-weight advisory for the same region.
    if primary is not None and decisions['hierarchy'].get('priority')=='dominant':
        pid=primary['id'];targets=precision['hierarchy'];main=targets[pid]['weighted_target']
        if main is not None:
            for rid,r in regions.items():
                peer=targets[rid]['weighted_target']
                if (rid!=pid and r.get('parent')==primary.get('parent') and peer is not None
                        and peer>main+1e-8 and not (pid in primary_weights and rid in primary_weights and primary_weights[rid]>primary_weights[pid])):
                    add('ATTENTION_MIX_COMPETITION','regions.'+rid+'.attention',
                        f'按明确注意力分量权重，{rid} ({peer:.3g}) 高于同组主锚点 {pid} ({main:.3g})；核对有意主次，非实际视觉显著性预测。','warning')
    for rid,f in precision['focus'].items():
        # Existing numeric sharpness target, or an explicitly authored sharp
        # region, can be inconsistent with the author's own circle threshold.
        sharp=focus_targets[rid]['value']=='sharp' or f.get('sharpness',0)>=.8 or f.get('edge_transition')==0
        if sharp and f['within_circle_target'] is False:
            field='focus_detail' if (f.get('sharpness',0)>=.8 or f.get('edge_transition')==0) and regions[rid].get('focus')!='sharp' else 'focus'
            add('FOCUS_TARGET_NOTE','regions.'+rid+'.'+field,'设计清晰目标与薄透镜近似弥散存在差异；核对局部焦面、景深或媒介表达。','warning')
        elif sharp and pc.get('diffraction_airy_diameter_mm') is not None and 'circle_mm' in facts.optics and 'view_id' not in regions[rid].get('space',{}) and pc['diffraction_airy_diameter_mm']>facts.optics['circle_mm']:
            add('DIFFRACTION_LIMIT_NOTE','regions.'+rid+'.focus','理想单色圆孔衍射直径超过作者弥散容许值；与几何失焦分开核对。','warning')
        elif sharp:
            # Even when a generic circle threshold passes, the author may ask
            # to preserve a finer texture. Compare only known image-plane
            # units at the same distance, and only explicit nonzero contrast.
            texture=precision['texture'][rid];period=texture['projected_period_mm'];blur=f['defocus_mm']
            if (period is not None and period>0 and blur is not None and blur>=period
                    and texture.get('texture_contrast',0)>0
                    and f['distance_m']==precision['space'][rid]['distance_m']):
                add('TEXTURE_FOCUS_NOTE','regions.'+rid+'.surface',
                    '明确微纹理的近似投影周期不大于弥散斑直径；可能削弱指定纹理反差，核对局部焦域或保留艺术表达。','warning')
    spatial=[]
    for selected_method in selections:
        identity=selected_method['id'];binding=selected_method['scope']
        ids,indexed,_=scope_slice(facts,selected_method,links)
        routes=[l for _,l in indexed]
        subset={rid:regions[rid] for rid in regions if rid in ids}
        row=space_evidence(identity,subset,coords,precision['space'],precision['texture'],routes,a)
        if row is not None:spatial.append({**row,'binding':binding})
    spatial_view=spatial[0] if len(spatial)==1 else spatial if spatial else None
    return {'scope':'authored_visual_design_not_image_measurement','space_evidence':spatial_view,
            'geometry':{'canvas_aspect':a,'primary_box':deepcopy(box),'scope':scope,
                        'anchor':deepcopy(anchor),'visible_height':h,'margins':margins,
                        'visible_shape_ratio':round(box[2]*a/box[3],10) if box is not None and not box_violation(box) and number(box[2]*a/box[3]) else None},
            'regions':coords,'layers':layers,'read_order':read_order,'attention_weights':weights,
            'focus_targets':focus_targets,'palette':palette,'color_areas':areas,'detail_color_areas':detail_areas,
            'detail_weights':detail_weights,'links':links,
            'lights':lights,'illumination':illumination,'shadows':shadows,
            'precision':precision},issues


def relation_catalog():
    """Discoverable machine-readable schema; no content or recommendations."""
    return {'kind':'visual_relation_catalog','root_fields':sorted(ROOT_FIELDS),'region_fields':sorted(REGION_FIELDS),
            'region_roles':sorted(ROLES),'region_landmarks':sorted(LANDMARKS),'layers':list(LAYERS),'link_fields':sorted(LINK_FIELDS),
            'link_kinds':sorted(LINKS),'path_shapes':sorted(SHAPES),'light_fields':sorted(LIGHT_FIELDS),
            'light_roles':sorted(LIGHT_ROLES),'light_qualities':sorted(QUALITIES),
            'light_temperatures':sorted(TEMPERATURES),'light_responses':sorted(RESPONSES),
            'color_roles':sorted(COLOR_ROLES),'color_fields':sorted(COLOR_FIELDS),'shadow_fields':sorted(SHADOW_FIELDS),'surface_reflectance':sorted(REFLECTANCE),
            'surface_transmission':sorted(TRANSMISSION),'surface_fields':sorted(SURFACE_FIELDS),'light_effect_fields':sorted(EFFECT_FIELDS),'focus_targets':['sharp','soft'],
            'precision_schema':schema(),
            'scope':'author_declared_visual_relations_not_image_measurements'}
