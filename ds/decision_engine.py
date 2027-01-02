"""One deterministic authored compile/replay pipeline for DS v3."""
from __future__ import annotations

from copy import deepcopy
import math
from typing import Any

from .decision_catalog import AXES, BY_ID, FEATURES, uses_for
from .design_geometry import issue, number, vector, ratio, equal, box_violation, guides, physical_direction
from .visual_relations import bind_scene, resolve_scene, _contains, side_light_azimuth
from .composition_evidence import composition_evidence, directed_path_witness, path_points, frame_boundary_witness
from .advanced_perception import perceptual_mechanism, depth_order
from .advanced_layout import LAYOUT_MECHANISMS, layout_bound, layout_record, resolve_layout
from .relation_geometry import known_anchors
from .relation_scope import scope_slice, link_applies, color_scope_regions
from .color_math import active_color_has_hue
from .color_evidence import COLOR_EVIDENCE_IDS, CHROMATIC_ROLES, CHROMATIC_HUE_RELATIONS, hue_carrier_count as _color_carrier_count, color_evidence, color_reference_evidence, color_confirmed
from .advanced_optics import NEW_PROJECTIONS, NEW_WITNESSES, optical_witness, vertical_correction_witness, vanishing_witness, reflection_witness, isometric_witness, camera_goal_witness
from .focus_evidence import FOCUS_GOALS, focal_goal_witness
from .finish_motion import finish_evidence, motion_evidence, continuous_motion_witness
from .light_surface_mechanisms import advanced_witness, reachable_incidence, illumination_supported
from .lighting_evidence import lighting_witness
from .visual_precision import surface_supports, visible_texture, occlusion_active, exposure_tracks, track_moves, parallax_tracks
from .texture_evidence import texture_witness

SCHEMA_VERSION = 3
FRAMINGS = ('close','medium','full','environment','wide')
BRIEF_KEYS = {'objective','aspect_ratio','framing','constraints','techniques','available','relations'}
CHOICES = {
    'priority': {'dominant','balanced','environment','polycentric','distributed'},
    'negative_space': {'left','right','top','bottom','balanced'},
    'camera_height': {'eye-level','low','high','subject-mid','ground','overhead','custom'},
    'projection': {'perspective','orthographic','isometric','oblique','fisheye'}|NEW_PROJECTIONS,
    'focus': {'selective','deep','layered','tilted-plane','edge','macro','near','split'},
    'quality': {'soft','medium','hard','diffuse'}, 'fill': {'none','low','moderate','high'},
    'color_mode': {'color','achromatic'},
    'color_relationship': {'achromatic','analogous','complementary','split-complement','triadic','tetradic','tone-on-tone','accent','warm-cool','neutral','simultaneous','value-bands'},
    'temperature': {'cool','warm','neutral','mixed'},
    'medium': {'photography','graphic','painting','illustration','cg'},
    'tonal_curve': {'natural','cinematic','low-key','high-key','filmic','flat','ink','wash','painterly','graphic','print'},
    'grain': {'none','fine','moderate','coarse'}, 'halation': {'none','subtle','strong'},
    'detail': {'selective','fine','soft','clean'}, 'depth': {'layered','deep','flat'},
    'capture': {'static','freeze','directional-blur','panning','parallax','long-exposure'},
}
NUMERIC = {'visible_height','pitch_deg','yaw_deg','roll_deg','focal_mm','key_azimuth_deg','key_elevation_deg','contrast_ev','saturation'}
CONSTRAINTS = set(CHOICES)|NUMERIC|{'anchor','primary_box','front_detail_required'}


# Wire names differ from the author parameter names in only these cases.
_LOCKS = {
    'hierarchy': ('priority',),
    'composition': ('anchor','visible_height','primary_box','negative_space'),
    'space': ('depth',),
    'camera': ('camera_height','pitch_deg','yaw_deg','roll_deg','projection','focal_mm'),
    'focus': ('focus',),
    'lighting': ('key_azimuth_deg','key_elevation_deg','quality','fill','contrast_ev','front_detail_required'),
    'color': ('color_mode','color_relationship','temperature','saturation'),
    'texture': ('detail',),
    'finish': ('medium','tonal_curve','grain','halation'),
    'motion': ('capture',),
}
_WIRE = {'camera_height':'height','color_mode':'mode','color_relationship':'relationship'}
_ANGLES = {'key_azimuth_deg','key_elevation_deg','yaw_deg','roll_deg','pitch_deg'}
# A categorical physical or representational conflict, rather than an
# artistic parameter deviation from a technique's suggested expression.
_EXCLUSIVE_LOCKS = {'mode','projection','capture','focus'}


def input_contract():
    constraints={k:sorted(v) for k,v in CHOICES.items()}
    constraints['camera_height']={'one_of':constraints['camera_height']+['finite number']}
    constraints.update({k:'finite number' for k in NUMERIC})
    constraints.update(visible_height='0 < number <= 1',saturation='0 <= number <= 1',
                       focal_mm='positive equivalent focal length',contrast_ev='nonnegative number',
                       anchor='normalized [x,y]',primary_box='normalized [left,top,width,height], positive extent',
                       front_detail_required='boolean')
    return {'schema_version':SCHEMA_VERSION,'root_fields':sorted(BRIEF_KEYS),
            'selection':'明确选择技法、视觉约束、画幅或关系；objective 仅为元数据。',
            'techniques':{'entry':'catalog ID or object {id, scope}',
                          'scope':['frame',{'region':'region ID'},{'regions':['region IDs']},{'light':'light ID'},{'link':'zero-based index'}]},
            'objective':'nonblank UTF-8 text; author metadata only, never selects techniques','framing':list(FRAMINGS),'aspect_ratio':'positive number ratio',
            'aspect_ratio_default':'9:16','available':sorted(FEATURES),'constraints':constraints}


def _unicode_issue(value):
    # Isolated surrogates are not Unicode scalar values. Reject them before
    # values can reach an encoded message, user file, or an author receipt.
    pending=[value]
    while pending:
        item=pending.pop()
        if isinstance(item,str):
            try:item.encode('utf-8')
            except UnicodeError:return issue('INVALID_UNICODE','brief','JSON 包含非 Unicode 标量。')
        elif isinstance(item,list):pending.extend(item)
        elif isinstance(item,dict):pending.extend(item.keys());pending.extend(item.values())
    return None


def _scope(value):
    if value=='frame':return {'kind':'frame','ids':[]}
    if not isinstance(value,dict) or len(value)!=1:return None
    kind,ids=next(iter(value.items()))
    if kind in ('region','light') and isinstance(ids,str) and ids.strip():
        return {'kind':kind,'ids':[ids]}
    if kind=='regions' and isinstance(ids,list) and ids and all(isinstance(x,str) and x.strip() for x in ids) and len(set(ids))==len(ids):
        return {'kind':kind,'ids':sorted(ids)}
    if kind=='link' and type(ids) is int and ids>=0:return {'kind':kind,'ids':[ids]}
    return None

def brief_errors(brief: Any) -> list[dict]:
    if not isinstance(brief,dict):return [issue('INVALID_BRIEF','brief','输入须为设计约束对象。')]
    issues=[issue('UNKNOWN_BRIEF_FIELD',k,'此字段不属于审美决策输入。内容由创作者管理。') for k in sorted(brief.keys()-BRIEF_KEYS, key=str)]
    if 'objective' in brief and (not isinstance(brief['objective'],str) or not brief['objective'].strip()):
        issues.append(issue('INVALID_OBJECTIVE','objective','视觉目标应为非空文本，仅记录作者意图。'))
    if not ratio(brief.get('aspect_ratio','9:16')):issues.append(issue('INVALID_ASPECT_RATIO','aspect_ratio','画幅须为正数之比，例如 9:16。'))
    if 'framing' in brief and brief['framing'] not in FRAMINGS:issues.append(issue('INVALID_FRAMING','framing','请选择可辨视觉景别。'))
    c=brief.get('constraints',{})
    if not isinstance(c,dict):issues.append(issue('INVALID_CONSTRAINTS','constraints','视觉约束须为对象。'));c={}
    issues.extend(issue('UNKNOWN_CONSTRAINT','constraints.'+str(k),'该字段不是视觉设计参数。') for k in sorted(c.keys()-CONSTRAINTS,key=str))
    for k,v in c.items():
        p='constraints.'+str(k)
        if k in CHOICES:
            if k=='camera_height' and number(v):continue
            if not isinstance(v,str) or v not in CHOICES[k]:issues.append(issue('INVALID_CHOICE',p,'请选择结构化的视觉取值。'))
        elif k in NUMERIC:
            if not number(v):issues.append(issue('INVALID_NUMBER',p,'须为有限数值。'))
            elif (k=='visible_height' and not 0<v<=1) or (k=='saturation' and not 0<=v<=1) or (k=='focal_mm' and v<=0) or (k=='contrast_ev' and v<0):issues.append(issue('INVALID_RANGE',p,'数值与视觉参数定义不相容。'))
        elif k=='front_detail_required' and type(v) is not bool:issues.append(issue('INVALID_CONSTRAINT',p,'是否要求主体正面表层细节须明确为布尔值。'))
        elif k=='anchor' and (not vector(v,2) or not all(0<=x<=1 for x in v)):issues.append(issue('INVALID_ANCHOR',p,'画内锚点须为归一化坐标。'))
        elif k=='primary_box' and box_violation(v):issues.append(issue('FRAME_OUT_OF_BOUNDS',p,'已有可见框超出画幅；不裁切或拉伸。'))
    a=brief.get('available',{})
    if not isinstance(a,dict):issues.append(issue('INVALID_EVIDENCE','available','视觉载体证据须为对象。'))
    else:
        for k,v in a.items():
            if k not in FEATURES or type(v) is not bool:issues.append(issue('INVALID_EVIDENCE','available.'+str(k),'只登记已确认存在或不存在的视觉载体布尔值。'))

    techniques=brief.get('techniques',[])
    if not isinstance(techniques,list):return [*issues,issue('INVALID_TECHNIQUES','techniques','技法须为列表。')]
    for i,entry in enumerate(techniques):
        p=f'techniques.{i}'
        if isinstance(entry,str):identity=entry
        elif isinstance(entry,dict) and set(entry)=={'id','scope'} and isinstance(entry['id'],str):
            identity=entry['id']
            if _scope(entry['scope']) is None:issues.append(issue('INVALID_TECHNIQUE_SCOPE',p,'作用域须为 frame 或明确的区域、光源、连线引用。'))
        else:
            issues.append(issue('INVALID_TECHNIQUE',p,'技法须为目录 ID，或 ID 与作用域对象。'));continue
        if identity not in BY_ID:issues.append(issue('UNKNOWN_TECHNIQUE',p,f'未知审美技法：{identity}。'))
    return issues


def _status(issues):
    return ('invalid' if any(x['severity']=='error' for x in issues) else
            'conditional' if any(x['severity']=='conditional' for x in issues) else 'valid')


def _receipt(issues):
    return {'status':_status(issues),'issues':issues,'image_quality':'not_inspected'}


def _same(a,b,field):
    if field in _ANGLES and number(a) and number(b):
        return abs(math.remainder((a%360)-(b%360),360))<1e-8
    return equal(a,b)


def _compatible_region(region, requirements, evidence):
    surface=region.get('surface',{})
    if 'texture_surface' in requirements or evidence in ('raking','texture_surface','micro_relief','texture_direction'):
        return surface_supports(surface,'texture_surface')
    if 'reflective_surface' in requirements or evidence in ('reflection','specular'):
        return surface_supports(surface,'reflective_surface')
    if 'translucent_surface' in requirements or evidence=='transmission':
        return surface_supports(surface,'translucent_surface')
    if 'diffuse_surface' in requirements or evidence=='diffuse':
        return surface_supports(surface,'diffuse_surface')
    if evidence=='motion':return bool(region.get('motion'))
    return True


def _infer_scope(identity, uses, facts):
    kinds=set(k for use in uses for k in use.scope_kinds)
    if 'frame' in kinds:return {'kind':'frame','ids':[]}
    possible=[]
    required=set(r for use in uses for r in use.requires)
    evidences={use.evidence for use in uses}
    evidence=next(iter(evidences)) if len(evidences)==1 else None
    if 'link' in kinds:
        # A technique-specific authored link is stronger than a generic carrier.
        candidates=[i for i,row in enumerate(facts.links) if row.get('technique')==identity]
        if not candidates:
            link_kind={'reflection':'mirror','overlap':'occludes','frame_boundary':'frames','repetition':'repeats',
                       'lead_path':'leads-to','s_curve':'leads-to','c_curve':'leads-to','z_path':'leads-to',
                       'l_path':'leads-to','t_path':'leads-to','v_path':'leads-to'}.get(evidence)
            candidates=[i for i,row in enumerate(facts.links) if link_applies(identity,row) and row['kind']==link_kind] if link_kind else []
        possible.extend({'kind':'link','ids':[i]} for i in candidates)
    if 'region' in kinds:
        candidates=[rid for rid,r in facts.regions.items() if _compatible_region(r,required,evidence)]
        possible.extend({'kind':'region','ids':[rid]} for rid in candidates)
    if 'light' in kinds:
        # Only explicit light data, and no implicit assignment of a supporting
        # source to be the key. Candidate filtering uses actual declared roles.
        light_roles={'raking':{'key','fill','rim','practical'},'shadow':{'key','fill','rim','practical'},
                     'scattering':{'key','fill','rim','practical'},
                     'specular':{'key','fill','rim','practical'}}
        roles=light_roles.get(evidence)
        possible.extend({'kind':'light','ids':[rid]} for rid,r in facts.lights.items()
                        if r.get('strength')!=0 and (roles is None or r.get('role') in roles))
    if 'regions' in kinds:
        ids=sorted(rid for rid,r in facts.regions.items() if _compatible_region(r,required,evidence))
        # A group requiring multiple carriers is inferable only if exactly the
        # minimum number is present. Larger collections need author selection.
        needed=3 if evidence=='triangle' else 2
        if len(ids)==needed:possible.append({'kind':'regions','ids':ids})
    if len(possible)==1:return possible[0]
    return {'kind':sorted(kinds)[0],'ids':[]}


def _selection_key(row):
    scope=row['scope']
    return (row['id'],scope['kind'],tuple(scope['ids']))


def _selections(brief,facts):
    selected={}
    problems={}
    for entry in brief.get('techniques',[]):
        identity=entry if isinstance(entry,str) else entry['id']
        uses=uses_for(identity)
        scope=_infer_scope(identity,uses,facts) if isinstance(entry,str) else _scope(entry['scope'])
        kind,ids=scope['kind'],scope['ids']
        applicable=[u for u in uses if kind in u.scope_kinds]
        row={'id':identity,'scope':scope,'roles':sorted({u.role for u in applicable})}
        key=_selection_key(row)
        if key in selected:continue
        selected[key]=row
        path='techniques.'+identity
        issues=[]
        if not applicable:
            issues.append(issue('TECHNIQUE_SCOPE_CONFLICT',path,'技法不支持该明确作用域。'))
        elif kind!='frame' and not ids:
            issues.append(issue('TECHNIQUE_SCOPE_UNCONFIRMED',path,'需要唯一相容载体或明确作用域。','conditional'))
        elif (kind in ('region','regions') and any(x not in facts.regions for x in ids) or
              kind=='light' and any(x not in facts.lights for x in ids) or
              kind=='link' and any(x>=len(facts.links) for x in ids)):
            issues.append(issue('UNKNOWN_TECHNIQUE_SCOPE',path,'作用域引用未声明的视觉载体。'))
        problems[key]=issues
    return [selected[k] for k in sorted(selected)],problems


def _scoped(row,facts,graph):
    """Slice evidence to addressed carriers, never use unrelated scene flags."""
    region_ids,indexed,light_ids=scope_slice(facts,row,graph['links'],neighbors=('mirror',))
    links=[l for _,l in indexed]
    coords={rid:r for rid,r in graph.get('regions',{}).items() if rid in region_ids}
    regions={rid:r for rid,r in facts.regions.items() if rid in region_ids}
    surfaces={rid:r.get('surface',{}) for rid,r in regions.items()}
    illumination={rid:[e for e in effects if e['source'] in light_ids] for rid,effects in graph.get('illumination',{}).items() if rid in region_ids}
    return regions,coords,links,surfaces,illumination,light_ids


def _separation_witnessed(row,facts,graph,role):
    """Use the selected figure and its declared neighbors, not an unrelated lamp."""
    ids,indexed,_=scope_slice(facts,row,graph['links'],neighbors=('separates',))
    if row['scope']['kind']=='frame' and role!='separation':
        ids={rid for rid,r in graph['regions'].items() if r['role']=='primary'}
    for _,l in indexed:
        if l['kind']!='separates' or l.get('coverage')==0:continue
        a,b=l['from'],l['to'];pair={a,b}
        if not pair&ids:continue
        cue=l['separation_cues'];delta=cue['from_minus_to_target_luminance']
        if role=='separation' and cue['channels']:return True
        for rid in pair&ids:
            if role=='silhouette' and 'value' in cue['channels'] and (delta if rid==a else -delta)<0:return True
    return False


def _mechanism(evidence,row,facts,graph,selections=()):
    if evidence in NEW_WITNESSES:return optical_witness(evidence,row,facts,graph)
    if evidence.startswith('finish:'):return finish_evidence(evidence[7:],facts,graph,row)
    if evidence.startswith('motion:'):return motion_evidence(evidence[7:],facts,graph,row,selections)
    perceptual=perceptual_mechanism(evidence,row,facts,graph)
    if perceptual is not None:return perceptual
    if row['id'] in LAYOUT_MECHANISMS:return layout_bound(row,graph)
    if evidence=='silhouette':return _separation_witnessed(row,facts,graph,'silhouette')
    regions,coords,links,surfaces,illumination,light_ids=_scoped(row,facts,graph)
    texture=texture_witness(evidence,row,facts,graph,regions,surfaces,illumination)
    if texture is not None:return texture
    lighting=lighting_witness(evidence,row,facts,graph,regions,illumination,light_ids)
    if lighting is not None:return lighting
    advanced=advanced_witness(evidence,row,facts,graph,regions,illumination,light_ids)
    if advanced is not None:return advanced
    specific=composition_evidence(row['id'],row['scope']['kind'],coords,links,facts,graph['geometry']['canvas_aspect'])
    if specific is not None:return specific
    paths=[l for l in links if l['kind']=='leads-to' and l.get('coverage')!=0]
    anchors=known_anchors(coords)
    points=[path_points(l,anchors) for l in paths]
    precision=graph.get('precision',{})
    space={rid:v for rid,v in precision.get('space',{}).items() if rid in regions}
    distances={v.get('distance_m') for v in space.values()}-{None}
    layers={r.get('layer') for r in coords.values()}-{None}
    if evidence=='v_path':
        # V requires two angled arms at a shared endpoint.
        aspect=graph['geometry']['canvas_aspect']
        segments=[(a,b,physical_direction(a,b,aspect)) for p in points for a,b in zip(p,p[1:]) if a!=b]
        for a,b,u in segments:
            for c,d,v in segments:
                if a==c or a==d or b==c or b==d:
                    if abs(u[0]*v[1]-u[1]*v[0])>1e-8 and all((*u,*v)):return True
        return False
    if evidence in {'c_curve','l_path','lead_path'}:
        for link,p in zip(paths,points):
            if evidence=='lead_path' and directed_path_witness('leading-lines',p):
                target=coords.get(link['to'],{})
                box=target.get('box');anchor=target.get('anchor')
                if box is not None and not _contains(box,p[-1]):continue
                if box is None and target.get('anchor_source')=='author' and anchor is not None and math.dist(anchor,p[-1])>1e-8:continue
                return True
            if evidence=='c_curve' and directed_path_witness('c-curve',p):return True
            segments=[physical_direction(a,b,graph['geometry']['canvas_aspect']) for a,b in zip(p,p[1:]) if a!=b]
            if evidence=='l_path' and any(abs(a[0]*b[0]+a[1]*b[1])<=.25 for a,b in zip(segments,segments[1:])):return True
        return False
    if evidence=='frame_boundary':
        return frame_boundary_witness(facts,coords,links,precision.get('composition',[]))

    if evidence=='overlap':return any(occlusion_active(l) for l in links)
    if evidence=='depth_layers':return len(distances)>=2 or len(layers)>=2
    def ordered_depth(a,b):return depth_order(a,b,facts,graph)==-1
    def pairs():
        return ((a,b) for a in space for b in space if a!=b and ordered_depth(a,b))
    if evidence=='air_perspective':
        decreases=False
        for a,b in pairs():
            for k,sign in (('contrast_retention',1),('saturation_retention',1),('detail_retention',1),('haze',-1)):
                if k not in space[a] or k not in space[b]:continue
                change=sign*(space[a][k]-space[b][k])
                if change<0:return False
                decreases |= change>0
        return decreases
    if evidence=='view_angle':
        camera=precision['camera']
        actual=camera.get('diagonal_equivalent_mm')
        focal=actual if actual is not None else camera.get('equivalent_view_angle_mm')
        if focal is None:return False
        # Compare the catalog's own reference view angles, not an absolute
        # lens limit that would forbid deliberate artistic choices.
        wide,normal,tele=(next(u.targets['focal_mm'] for u in uses_for(i) if u.role=='view_angle')
                          for i in ('wide-perspective','normal-perspective','telephoto'))
        return {'wide-perspective':focal<normal,'normal-perspective':wide<focal<tele,
                'telephoto':focal>normal}[row['id']]
    if evidence=='telephoto_distance':return any(r['compression_in_base'] for r in precision['camera'].get('view_comparisons',[]))
    if evidence=='vertical_correction':return vertical_correction_witness(facts,graph)
    if evidence in {'one_point','two_point','three_point'}:
        known=vanishing_witness(evidence,facts,graph,links)
        if known is not None:return known
        # A declared converging set of straight routes to distinct anchors
        # provides a design structure, not a measured vanishing-point fit.
        converging={}
        for l,p in zip(paths,points):
            if len(p)!=2 or p[0]==p[1] or l.get('shape','straight')!='straight':continue
            u=physical_direction(p[1],p[0],graph['geometry']['canvas_aspect'])
            converging.setdefault(tuple(p[1]),[]).append(u)
        count=sum(any(abs(u[0]*v[1]-u[1]*v[0])>1e-8 for i,u in enumerate(us) for v in us[i+1:]) for us in converging.values())
        return count=={'one_point':1,'two_point':2,'three_point':3}[evidence]


    if evidence=='texture_depth':
        texture=precision.get('texture',{})
        decreasing=False
        for near,far in pairs():
            if any(texture[rid].get('texture_contrast')==0 or not visible_texture(texture[rid]) for rid in (near,far)):continue
            # Explicit apparent frame periods have authority when both are
            # supplied; physical and image-space units are never mixed.
            a,b=(texture[rid].get('texture_period_frame') for rid in (near,far))
            if a is None and b is None:
                a,b=(texture[rid].get('projected_period_mm') for rid in (near,far))
            if a is None or b is None:continue
            if b>a:return False
            decreasing |= a>b
        return decreasing
    if evidence in {'scattering','reflection','specular','diffuse','spot_shape'}:
        effects=[e for values in illumination.values() for e in values if illumination_supported(e)]
        if evidence=='reflection':return reflection_witness(row,facts,graph)
        if evidence=='scattering':
            return facts.available.get('scattering_medium') is True and any(e.get('vector') is not None and any(p['interaction']=='scattering' and p.get('factor',1)>0 for p in e.get('path',[])) for e in effects)
        if evidence=='spot_shape':
            return any(e.get('coverage') is not None and 0<e['coverage']<1 and reachable_incidence(e) is not None and reachable_incidence(e)>0 for e in effects)
        if evidence in {'specular','diffuse'}:
            carrier={'specular':'reflective_surface','diffuse':'diffuse_surface'}[evidence]
            return any(surface_supports(surfaces[rid],carrier) and illumination_supported(e) and e['kind']==evidence and
                       reachable_incidence(e) is not None and reachable_incidence(e)>0
                       for rid,es in illumination.items() for e in es)
    if evidence=='texture_surface':return any(surface_supports(s,'texture_surface') for s in surfaces.values())
    if evidence=='motion_parallax':
        return any(parallax_tracks(regions[a].get('motion',{}),regions[b].get('motion',{}),facts.exposure) for a,b in pairs())

    return False


def _lock_decisions(brief,facts):
    decisions={axis:{'techniques':[],'local_targets':[]} for axis in AXES}
    locks={}
    for axis,fields in _LOCKS.items():
        for k in fields:
            if k in facts.constraints:
                field=_WIRE.get(k,k);value=deepcopy(facts.constraints[k])
                decisions[axis][field]=value
                locks[axis,field]=value
    comp=decisions['composition']
    comp.update(aspect_ratio=brief.get('aspect_ratio','9:16'),
                aspect_ratio_source='author' if 'aspect_ratio' in brief else 'product_default',
                no_crop=True)
    if 'framing' in brief:comp['framing']=brief['framing']
    return decisions,locks


def _color_carriers(facts,selections,palette):
    # Zero area and explicit local gray do not carry chromatic intent.
    # Known neutral rendered colors can support tonal variation, but not
    # multiple distinct hues. Unknown color/area remains possible.
    active={rid for rid,r in facts.regions.items() if r.get('color',{}).get('area')!=0}
    gray={rid for row in selections if row['id']=='achromatic' and row['scope']['kind']!='frame'
          for rid in row['scope']['ids']} & active
    # Explicit gray is still a true tonal carrier, not a chromatic one.
    hue=active-gray-{rid for rid,c in palette.items() if c['target_hue_deg'] is None}
    return (active,hue),gray


def _chromatic_target(use):
    return (use.role in CHROMATIC_ROLES or use.targets.get('relationship') in CHROMATIC_HUE_RELATIONS
            or use.targets.get('saturation',0)>BY_ID['neutral'].uses[0].targets['saturation'])


def _apply_targets(selections,problems,decisions,locks,facts):
    claimed={}
    ambiguous=set()
    gray_frame=any(r['id']=='achromatic' and r['scope']['kind']=='frame' for r in selections)
    gray_lock=(locks.get(('color','mode'))=='achromatic' or locks.get(('color','relationship'))=='achromatic'
               or locks.get(('color','saturation'))==0)
    active_chromatic={rid for rid,r in facts.regions.items() if active_color_has_hue(r.get('color',{}))} if gray_frame or gray_lock else set()
    local_gray={rid for row in selections if row['id']=='achromatic' and row['scope']['kind']=='region' for rid in row['scope']['ids']}
    for row in selections:
        identity=row['id'];axis=BY_ID[identity].axis;scope=row['scope'];kind=scope['kind']
        decision=decisions[axis];key=_selection_key(row);path='techniques.'+identity
        if identity not in decision['techniques']:decision['techniques'].append(identity)
        if problems[key]:continue
        for use in uses_for(identity):
            if kind not in use.scope_kinds:continue
            target=deepcopy(use.targets)
            if identity=='side-light' and 'key_azimuth_deg' in target:
                source=scope['ids'][0] if kind=='light' else facts.key_id
                target['key_azimuth_deg']=side_light_azimuth(facts,source,target['key_azimuth_deg'],kind=='frame')
            # Low saturation is a preference that includes gray. When the
            # selected scope is already gray, retain zero instead of making
            # the preference an incompatible nonzero chromatic requirement.
            if identity=='neutral':
                gray=(gray_frame or gray_lock) if kind=='frame' else (bool(local_gray & set(scope['ids'])) or
                      (gray_frame or gray_lock) and not active_chromatic.intersection(scope['ids']))
                if gray:target['saturation']=0
            if axis=='color' and kind!='frame' and identity!='achromatic' and (gray_frame or gray_lock):
                # Some local color responsibilities support either gray or
                # colored targets. Only explicit active final color facts in
                # their own scope justify a colored exception in that case.
                chromatic=_chromatic_target(use) or bool(active_chromatic & color_scope_regions(facts,scope,use.role))
                if chromatic:
                    if gray_lock:
                        problems[key].append(issue('ACHROMATIC_COLOR_CONFLICT',path,'明确全画幅无彩色作者约束与局部彩色目标互斥。'))
                    else:
                        target['mode']='color'
            carrier_ids=scope['ids'] if kind!='frame' else [None]
            carrier_kind='region' if kind=='regions' else kind
            if kind=='regions' and use.role in {'hue_relationship','temperature_contrast','priority'}:
                # A relation belongs to the entire unordered group, rather
                # than to every endpoint independently.
                carrier_kind='regions'
                carrier_ids=[tuple(scope['ids'])]
            for field,value in target.items():
                for carrier in carrier_ids:
                    slot=(axis,carrier_kind,carrier,use.role,field)
                    if slot in claimed and not _same(value,claimed[slot],field):
                        problems[key].append(issue('COMPETING_DECISIONS',path+'.'+field,'同一作用域与语义职责中存在不相容的明确技法目标。'))
                    else:claimed[slot]=value
                if kind!='frame':continue
                if (axis,field) in locks:
                    if not _same(value,locks[axis,field],field):
                        sev='error' if field in _EXCLUSIVE_LOCKS else 'warning'
                        problems[key].append(issue('TECHNIQUE_CONFLICT' if sev=='error' else 'TECHNIQUE_EXPRESSION_NOTE',
                            axis+'.'+field,'保留明确作者参数；选定技法的目标表达有所不同。',sev))
                elif (axis,field) in ambiguous:pass
                elif field not in decision:decision[field]=value
                elif not _same(value,decision[field],field):
                    # Different semantic roles can each contribute. If their
                    # wire field overlaps, neither is a global authority.
                    # Preserve both role-scoped intents instead of first-win.
                    decision.pop(field,None)
                    ambiguous.add((axis,field))
                    problems[key].append(issue('TARGET_SCOPE_UNCONFIRMED',path+'.'+field,'不同职责共用该全局字段；请声明独立作用域。','conditional'))
            if kind!='frame':
                decision['local_targets'].append({'role':use.role,'scope':deepcopy(scope),'targets':target})
    # Read-only primary projection only when unambiguous. Never promote a
    # local/support effect to global key by sort or selection order.
    for axis,d in decisions.items():
        if len(d['techniques'])==1:
            identity=d['techniques'][0]
            relevant=[r for r in selections if r['id']==identity]
            if all(r['scope']['kind']=='frame' and not problems[_selection_key(r)] for r in relevant):
                d['technique']=identity
    return decisions


def _semantic_issues(decisions,selections,facts,graph,chromatic,gray_local):
    issues=[]
    camera=decisions['camera'];color=decisions['color'];light=decisions['lighting']
    ids={r['id'] for r in selections if r['scope']['kind']=='frame'}
    for row in selections:
        identity=row['id']
        if identity not in {'centered','thirds','golden-ratio','five-grid'}:continue
        measurement=layout_record(row,graph)
        if measurement and measurement.get('anchor_basis')=='author' and 'aligned_axes' not in measurement:
            kind=row['scope']['kind']
            path='composition.anchor' if kind=='frame' else 'relations.regions.'+row['scope']['ids'][0]+'.anchor'
            code='COMPOSITION_ANCHOR_NOTE' if identity=='centered' else 'THIRDS_ALIGNMENT_NOTE' if identity=='thirds' else 'COMPOSITION_GUIDE_NOTE'
            issues.append(issue(code,path,'明确锚点偏离选定数学引导线；保留作者有意偏位，不替换坐标。','warning'))
    if (camera.get('projection') in {'orthographic','oblique','isometric'} and camera.get('focal_mm') is not None):
        issues.append(issue('PROJECTION_FOCAL_CONFLICT','camera','非透视投影与等效视角焦距目标不相容。'))
    gray=color.get('mode')=='achromatic' or color.get('relationship')=='achromatic' or facts.constraints.get('saturation')==0
    hue_relation=color.get('relationship') in CHROMATIC_HUE_RELATIONS
    chromatic_frame=any(BY_ID[identity].axis=='color' and any(_chromatic_target(use) for use in uses_for(identity)) for identity in ids)
    if (gray and (hue_relation or chromatic_frame or color.get('saturation',0)>0) or
        color.get('mode')=='color' and color.get('relationship')=='achromatic'):
        issues.append(issue('ACHROMATIC_COLOR_CONFLICT','color','无色相灰阶与明确彩色关系或非零彩度互斥。'))
    primary=next((rid for rid,r in facts.regions.items() if r['role']=='primary'),None)
    primary_silhouette='silhouette' in ids or any(r['id']=='silhouette' and primary in r['scope']['ids'] for r in selections)
    if primary_silhouette:
        if light.get('front_detail_required') is True:
            issues.append(issue('SILHOUETTE_DETAIL_CONFLICT','lighting','全局剪影与明确正面表层细节要求互斥。'))
        if light.get('fill') in {'moderate','high'}:
            issues.append(issue('SILHOUETTE_LIGHT_CONFLICT','lighting','全局剪影与明确较强正面补光目标不相容。'))
    # Authored processing curves and actual path/exposure estimates are not
    # pixels; a disagreement with an artistic target is advisory, never an
    # invented edit to the known motion or curve.
    precision=graph.get('precision',{})
    for row in selections:
        kind=row['scope']['kind'];ids=set(row['scope']['ids']);identity=row['id']
        if kind=='frame':ids=set(facts.regions)
        if identity=='freeze':
            for rid,m in precision.get('motion',{}).items():
                if rid not in ids:continue
                if 'sampling' in facts.exposure:moving=continuous_motion_witness(facts,rid)
                else:
                    tracks=exposure_tracks(m,facts.exposure,known_part=True)
                    moving=tracks is not None and track_moves(tracks[2])
                if moving or m.get('blur',0)>0:
                    issues.append(issue('FREEZE_MOTION_NOTE','relations.regions.'+rid+'.motion','凝固目标与明确时间积分位移或模糊目标并存；保留有意的动感表达。','warning'))
        if identity in {'low-key','high-key'}:
            direction=1 if identity=='low-key' else -1
            if kind=='frame' and any(direction*(y-x)>0 for x,y in facts.tone.get('curve',[]) if 0<x<1):
                issues.append(issue('TONE_EXPRESSION_NOTE','relations.tone.curve','选定影调与明确中间调曲线方向可能不同；保留作者曲线。','warning'))
            for rid,r in precision.get('finish',{}).get('regions',{}).items():
                if rid in ids and r.get('tone_curve_sample') is not None and r.get('input_value') is not None and direction*(r['tone_curve_sample']-r['input_value'])>0:
                    issues.append(issue('TONE_EXPRESSION_NOTE','relations.regions.'+rid+'.finish','局部明暗映射与选定影调可能不同；保留明确作者曲线。','warning'))
    # Scope-specific chromatic intent may use the other members of a group;
    # neutral members are not required to become chromatic themselves.
    for row in selections:
        if not any(u.role in {'hue_relationship','temperature_contrast'} and _chromatic_target(u) for u in uses_for(row['id'])):continue
        scope=row['scope'];members=set(scope['ids'])
        if (scope['kind']=='regions' and members&gray_local
                and len(members&chromatic)<_color_carrier_count(row['id'])):
            issues.append(issue('ACHROMATIC_COLOR_CONFLICT','color','同一作用域的灰阶与明确色相关系互斥。'))
    return issues


def _intent_witnessed(use,row,facts,graph,color_carriers):
    role=use.role
    if row['id']=='isometric' and role=='projection':return isometric_witness(facts,graph)
    if use.targets:return True
    if role=='separation':
        return _separation_witnessed(row,facts,graph,role)
    return False


def _technique_receipts(selections,problems,facts,graph,color_carriers,decisions):
    receipts=[]
    for row in selections:
        key=_selection_key(row);identity=row['id'];kind=row['scope']['kind'];path='techniques.'+identity
        own=problems[key]
        denied=sorted({r for u in uses_for(identity) for r in u.requires if facts.available.get(r) is False})
        if denied:
            own.append(issue('MISSING_VISUAL_CARRIER',path,'作者明确无此技法所需载体：'+'、'.join(denied)+'。'))
        if kind=='light' and row['scope']['ids']:
            source=facts.lights.get(row['scope']['ids'][0],{})
            for use in uses_for(identity):
                for target,source_field in (('key_azimuth_deg','azimuth_deg'),('key_elevation_deg','elevation_deg'),('quality','quality')):
                    if kind not in use.scope_kinds or target not in use.targets or source_field not in source:continue
                    expected=use.targets[target]
                    if identity=='side-light' and target=='key_azimuth_deg':
                        expected=side_light_azimuth(facts,source['id'],expected,False)
                    if not _same(expected,source[source_field],target):
                        own.append(issue('TECHNIQUE_EXPRESSION_NOTE',path+'.'+source_field,'局部光源的明确作者参数优先于技法目标。','warning'))
        if not any(i['severity']=='error' for i in own) and (kind=='frame' or row['scope']['ids']):
            for use in uses_for(identity):
                if kind not in use.scope_kinds:continue
                if kind=='light' and facts.lights[row['scope']['ids'][0]].get('strength')==0:
                    confirmed=False
                elif identity in COLOR_EVIDENCE_IDS:
                    confirmed=color_confirmed(row,graph)
                elif use.evidence in FOCUS_GOALS:
                    confirmed=focal_goal_witness(use.evidence,row,facts,graph,decisions['focus'])
                else:
                    camera_goal=camera_goal_witness(identity,use.role,decisions['camera'],facts.optics)
                    confirmed=camera_goal if camera_goal is not None else (_mechanism(use.evidence,row,facts,graph,selections) if use.evidence else _intent_witnessed(use,row,facts,graph,color_carriers))
                missing=[r for r in use.requires if r not in facts.available]
                # Specific mechanism evidence must be scoped. Generic flags
                # alone cannot prove a geometry/path/light structure.
                if not confirmed:
                    own.append(issue('TECHNIQUE_EVIDENCE_UNCONFIRMED',path,
                                     f'尚未确认作用域内的具体机制：{use.evidence or use.role}。','conditional'))
                if missing and not (confirmed and use.evidence):
                    own.append(issue('VISUAL_CARRIER_UNCONFIRMED',path,
                                     '需确认已有相容载体：'+ '、'.join(missing)+'。','conditional'))
        status=_status(own)
        receipts.append({**deepcopy(row),'entry_kind':BY_ID[identity].entry_kind,
                         'status':'bound' if status=='valid' else status,
                         'reason':[deepcopy(i) for i in own]})
    return receipts


def _compile(brief):
    malformed=_unicode_issue(brief)
    issues=[malformed] if malformed else brief_errors(brief)
    if issues:return None,issues
    if not any(brief.get(k) for k in ('techniques','constraints','framing','aspect_ratio','relations')):
        return None,[issue('EXPLICIT_SELECTION_REQUIRED','techniques','请明确选择目录技法或提供视觉约束/画幅/关系。')]
    facts=bind_scene(brief)
    issues=list(facts.issues)
    if _status(issues)=='invalid':return None,issues
    selections,problems=_selections(brief,facts)
    decisions,locks=_lock_decisions(brief,facts)
    _apply_targets(selections,problems,decisions,locks,facts)
    early=[i for rows in problems.values() for i in rows if i['severity']=='error']
    if early:return None,[*issues,*early]
    graph,scene_issues=resolve_scene(facts,decisions,selections)
    issues.extend(scene_issues)
    layout=resolve_layout(facts,graph,selections,decisions)
    if layout:graph['precision']['layout']=layout
    color_carriers,gray_local=_color_carriers(facts,selections,graph['palette'])
    graph['color_evidence']=color_evidence(facts,graph,selections,color_carriers,decisions['color'])
    graph['color_reference_evidence']=color_reference_evidence(graph)
    issues.extend(_semantic_issues(decisions,selections,facts,graph,color_carriers[0]-gray_local,gray_local))
    for (axis,field),value in locks.items():
        if not _same(value,decisions[axis].get(field),field):
            issues.append(issue('AUTHOR_CONSTRAINT_CHANGED',axis+'.'+field,'明确作者视觉约束不得被推导或目标覆盖。'))
    comp=decisions['composition'];anchor=comp.get('anchor')
    if anchor is not None:
        frame_methods=[r['id'] for r in selections if r['scope']['kind']=='frame' and BY_ID[r['id']].axis=='composition']
        if frame_methods:comp['geometry']=guides(frame_methods,anchor,graph['geometry']['canvas_aspect'])
    for axis,d in decisions.items():
        d['state']='selected' if d['techniques'] else 'authored' if any((axis,field) in locks for field in d) else 'unselected'
        if axis=='composition' and ('aspect_ratio' in brief or 'framing' in brief) and d['state']=='unselected':d['state']='authored'
    receipts=_technique_receipts(selections,problems,facts,graph,color_carriers,decisions)
    issues.extend(i for rows in problems.values() for i in rows)
    if _status(issues)=='invalid':return None,issues
    plan={'kind':'aesthetic_decision','schema_version':SCHEMA_VERSION,'id':'decision-1',
          'author_brief':deepcopy(brief),'decisions':decisions,'relations':graph,'technique_receipts':receipts,
          'validation':_receipt(issues),'image_quality':'not_inspected'}
    return plan,issues


_DEFAULT=object()

def design(brief: Any=_DEFAULT) -> dict:
    """Compile one explicit selection. No inference of content or ranking."""
    plan,issues=_compile({} if brief is _DEFAULT else brief)
    report={'kind':'aesthetic_decisions','schema_version':SCHEMA_VERSION,'status':_status(issues),
            'options':[plan] if plan is not None else [],'image_quality':'not_inspected'}
    if plan is None:report['issues']=issues
    return report


def _difference(observed,expected,path=''):
    if isinstance(expected,dict):
        if not isinstance(observed,dict):return path
        missing=expected.keys()-observed.keys();extra=observed.keys()-expected.keys()
        if missing or extra:return path+'.'+str(sorted(missing|extra,key=str)[0])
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
    def reject(code,path,msg):return None,_receipt([issue(code,path,msg)])
    if not isinstance(plan,dict) or type(plan.get('schema_version')) is not int or plan['schema_version']!=SCHEMA_VERSION:
        return reject('INVALID_DECISION_SCHEMA','schema_version','请用当前协议从原简报重新生成决策。')
    if plan.get('kind')!='aesthetic_decision' or 'author_brief' not in plan:
        return reject('INVALID_DECISION','author_brief','缺少当前决策的唯一作者来源。')
    invalid_unicode=_unicode_issue(plan)
    if invalid_unicode:return None,_receipt([invalid_unicode])
    canonical=design(plan['author_brief'])
    if canonical['status']=='invalid':return canonical,_receipt(canonical['issues'])
    expected=canonical['options'][0]
    diff=_difference({k:v for k,v in plan.items() if k!='validation'},{k:v for k,v in expected.items() if k!='validation'})
    if diff is None:return canonical,expected['validation']
    path=diff.lstrip('.')
    code='RELATION_RESULT_DRIFT' if path.startswith('relations') else 'DECISION_RESULT_DRIFT'
    return canonical,_receipt([*expected['validation']['issues'],issue(code,path,'导出结果与唯一作者来源重新计算的决策不一致。')])


def validate(plan: Any) -> dict:
    return _replay(plan)[1]


def validate_report(report: Any) -> dict:
    if not isinstance(report,dict) or not isinstance(report.get('options'),list) or len(report['options'])!=1:
        return _receipt([issue('INVALID_REPORT','options','审美报告须包含恰好一个可复验的决策。')])
    canonical,result=_replay(report['options'][0])
    if result['status']=='invalid':return result
    observed={k:v for k,v in report.items() if k not in {'options','status'}}
    expected={k:v for k,v in canonical.items() if k not in {'options','status'}}
    diff=_difference(observed,expected)
    if diff is not None:return _receipt([issue('REPORT_RESULT_DRIFT',diff.lstrip('.'),'报告版本或导出元数据与重放结果不一致。')])
    return {'status':result['status'],'options':[result],'image_quality':'not_inspected'}
