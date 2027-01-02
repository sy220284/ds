"""Optional, authored fine controls on the same visual-relation graph.

Physical calculations are conditional on explicit compatible inputs. Targets
are not rendered measurements, and no score or subject matter is invented.
"""
from __future__ import annotations
from copy import deepcopy
import math
import colorsys
import re
from .design_geometry import number, vector, issue
from .relation_geometry import measure_links, known_anchors

CHANNELS=('area','luminance','contrast','color','sharpness','motion')
UNIT='unit'; POS='positive'; FIN='finite'; HEX='hex'
# Descriptions are simultaneously input validation and public catalog units.
SCHEMA={
    'attention_mix':{k:'nonnegative' for k in CHANNELS},
    'region.attention':{k:UNIT for k in CHANNELS},
    'optics':{'sensor_mm':'positive_pair','focal_mm':POS,'distance_m':POS,
              'focus_m':POS,'f_number':POS,'circle_mm':POS,
              'focus_planes_m':'positive_list','focus_plane_normal':'normal',
              'shift_mm':'pair'},
    'region.space':{'distance_m':POS,'position_m':'position','extent_m':POS,'haze':UNIT,'contrast_retention':UNIT,
                    'saturation_retention':UNIT,'detail_retention':UNIT},
    'region.focus_detail':{'sharpness':UNIT,'bokeh':('round','polygonal','elliptical','soft','structured'),
                           'edge_transition':UNIT,'plane_index':'index','optical_distance_m':POS},
    'region.color':{'intrinsic_hex':HEX,'illumination_hex':HEX},
    'region.surface':{'texture_period_mm':POS,'texture_angle_deg':FIN,'texture_contrast':UNIT,
                      'metallic':UNIT,'anisotropy':UNIT,'subsurface':UNIT},
    'tone':{'curve':'curve','highlight_rolloff':UNIT,'shadow_detail':UNIT,'local_contrast':UNIT,
            'grain':UNIT,'glow':UNIT},
    'region.finish':{'input_value':UNIT,'grain':UNIT,'glow':UNIT,'edge_softness':UNIT,'shadow_detail':UNIT,
                     'highlight_rolloff':UNIT,'local_contrast':UNIT,'stroke':('none','fine','visible','broad'),
                     'stroke_angle_deg':FIN,'line_weight':UNIT},
    'exposure':{'duration_s':POS,'camera_path':'signed_path','interval_s':POS},
    'region.motion':{'path':'path','interval_s':POS,'blur':UNIT,'trail':('none','directional','multiple','continuous')},
    'link':{'coverage':UNIT,'negative_shape':('open','closed','wedge','band','irregular'),'weight':POS},
    'light':{'angular_size_deg':'angular_size'},
    'light.effect':{'path':'light_path'},
    'shadow':{'coverage':UNIT,'edge_softness':UNIT},
}
AXIS_CONTROLS={
    'hierarchy':('attention_mix','region.attention'),
    'composition':('link',),
    'space':('region.space','link'),
    'camera':('optics',),
    'focus':('optics','region.focus_detail','region.space'),
    'lighting':('light','light.effect','shadow','region.surface'),
    'color':('region.color','region.attention'),
    'texture':('region.surface','region.space'),
    'finish':('tone','region.finish'),
    'motion':('exposure','region.motion'),
}
ROOT_EXTRA={'attention_mix','optics','tone','exposure'}
REGION_EXTRA={'attention','space','focus_detail','finish','motion'}

def schema():
    return {'axis_controls':{k:list(v) for k,v in AXIS_CONTROLS.items()},'fields':{k:{name:list(v) if isinstance(v,tuple) else v for name,v in fields.items()}
                      for k,fields in SCHEMA.items()},
            'units':{'unit':'0–1 authored target, not measurement','positive':'finite > 0',
                     'nonnegative':'finite >= 0, at least one positive mix weight','position':'[x right, y up, z away] meters in camera coordinates, z > 0',
                     'finite':'finite signed number; angles in degrees','hex':'#RRGGBB',
                     'positive_pair':'two positive numbers','pair':'two signed finite numbers',
                     'positive_list':'nonempty positive numbers','normal':'nonzero 3-vector',
                     'index':'zero-based nonnegative integer','curve':'strictly increasing input in [0,1], output in [0,1]',
                     'path':'at least two frame-normalized points, sampled at equal time intervals for motion',
                     'signed_path':'at least two signed normalized offsets, sampled at equal time intervals',
                     'angular_size':'apparent full angular diameter in degrees, [0,360]',
                     'light_path':'ordered {region, interaction: reflection|transmission|scattering, factor?: 0–1}'},
            'semantics':{'region.space.distance_m':'positive camera-axis distance, not inferred layer',
                         'optics.distance_m':'primary camera-axis distance (same coordinate system)',
                         'optics.focus_m':'physical distance along optical axis; focal_mm is actual, not equivalent',
                         'region.focus_detail.optical_distance_m':'explicit distance to use for local optical approximation',
                         'optics.focus_plane_normal':'camera-coordinate plane normal, [x right,y up,z away]; intersection with known region position only',
                         'region.color.hex':'final render target, independent from intrinsic/illumination color',
                         'region.motion.path':'authored projected positions before camera displacement; same interval as exposure.camera_path for subtraction',
                         'light.effect.path':'explicit ordered carriers, product of declared relative factors only',
                         'tone.curve':'normalized authored input/output tone mapping; nonmonotonic artistic curves allowed'}}

def _unit_num(v):
    return number(v) and 0<=v<=1

def _path(v, signed=False):
    return isinstance(v,list) and len(v)>=2 and all(vector(p,2) and (signed or all(0<=t<=1 for t in p)) for p in v)

def _valid(v,s):
    if isinstance(s,tuple):return isinstance(v,str) and v in s
    if s==UNIT:return _unit_num(v)
    if s==POS:return number(v) and v>0
    if s=='nonnegative':return number(v) and v>=0
    if s=='position':return vector(v,3) and v[2]>0
    if s==FIN:return number(v)
    if s==HEX:return isinstance(v,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',v) is not None
    if s=='positive_pair':return vector(v,2) and all(x>0 for x in v)
    if s=='pair':return vector(v,2)
    if s=='positive_list':return isinstance(v,list) and bool(v) and all(number(x) and x>0 for x in v)
    if s=='normal':return vector(v,3) and any(v)
    if s=='index':return type(v) is int and v>=0
    if s=='curve':return _path(v) and all(a[0]<b[0] for a,b in zip(v,v[1:]))
    if s in ('path','signed_path'):return _path(v,s=='signed_path')
    if s=='angular_size':return number(v) and 0<=v<=360
    if s=='light_path':
        return isinstance(v,list) and bool(v) and all(
            isinstance(p,dict) and set(p)<= {'region','interaction','factor'} and
            isinstance(p.get('region'),str) and bool(p['region'].strip()) and
            p.get('interaction') in ('reflection','transmission','scattering') and
            ('factor' not in p or _unit_num(p['factor'])) for p in v)
    return False

def surface_supports(surface,carrier):
    """Same compatible material facts for carrier inference and scoped evidence."""
    if carrier=='texture_surface':
        return surface.get('texture') is True or 'texture_period_mm' in surface or 'texture_angle_deg' in surface
    field,choices={
        'reflective_surface':('reflectance',{'mirror','glossy','mixed'}),
        'diffuse_surface':('reflectance',{'matte','mixed'}),
        'translucent_surface':('transmission',{'translucent','transparent'}),
    }[carrier]
    return surface.get(field) in choices


def effect_active(light,effect,regions):
    """Explicit zero contribution is inactive, including a material's transfer coefficient."""
    if light.get('strength')==0 or effect.get('strength')==0 or effect.get('coverage')==0:
        return False
    carriers=[hop['region'] for hop in effect.get('path',[]) if hop['interaction']=='transmission']
    if effect['kind']=='transmission':carriers.append(effect['region'])
    return (all(hop.get('factor')!=0 for hop in effect.get('path',[])) and
            all(regions[rid].get('surface',{}).get('transmission_factor')!=0 for rid in carriers))


def occlusion_active(link):
    return link['kind']=='occludes' and link.get('coverage')!=0


def inspect_precision(facts):
    regions=facts.regions
    """Run after core references and object shapes have been checked."""
    issues=[]
    def add(code,path,msg,severity='error'):
        issues.append(issue(code,'relations.'+path,msg,severity))
    def check(value,kind,path,*,embedded=False):
        # Embedded core objects have already passed inspect().
        if not embedded and not isinstance(value,dict):
            add('INVALID_PRECISION',path,'精细视觉参数须为对象。');return False
        fields=SCHEMA[kind];valid=True
        if not embedded:
            for k in value.keys()-fields.keys():
                add('UNKNOWN_PRECISION_FIELD',path+'.'+k,'未登记的精细审美字段。');valid=False
        for k in value.keys() & fields.keys():
            if not _valid(value[k],fields[k]):
                add('INVALID_PRECISION',path+'.'+k,'不符合字段类型或单位：'+str(fields[k]));valid=False
        return valid
    for k in ROOT_EXTRA:check(getattr(facts,k),k,k)
    for rid,r in regions.items():
        for k in (REGION_EXTRA-{'attention'}) & r.keys():check(r[k],'region.'+k,'regions.'+rid+'.'+k)
        if 'attention' in r:check(r['attention'],'region.attention','regions.'+rid+'.attention')
        for k in ('color','surface'):
            if k in r:check(r[k],'region.'+k,'regions.'+rid+'.'+k,embedded=True)
    for i,l in enumerate(facts.links):check(l,'link',f'links.{i}',embedded=True)
    for i,l in enumerate(facts.lights.values()):
        check(l,'light',f'lights.{i}',embedded=True)
        for j,e in enumerate(l.get('effects',[])):
            path=f'lights.{i}.effects.{j}'
            valid=check(e,'light.effect',path,embedded=True)
            if valid and 'path' in e:
                missing=[k for k,hop in enumerate(e['path']) if hop['region'] not in regions]
                for k in missing:add('UNKNOWN_LIGHT_PATH_REGION',path+f'.path.{k}','传递路径必须引用已有区域。')
                if not missing and effect_active(l,e,regions):
                    for k,hop in enumerate(e['path']):
                        if (hop['interaction']=='transmission' and
                            regions[hop['region']].get('surface',{}).get('transmission')=='opaque'):
                            add('OPAQUE_TRANSMISSION_CONFLICT',path+f'.path.{k}','明示不透光载体不能承担透射路径。')
                if e.get('direct') is True:add('INDIRECT_PATH_CONFLICT',path,'经反射/透射/散射的路径不是未经介质的直接光。')
    for i,s in enumerate(facts.shadows):check(s,'shadow',f'shadows.{i}',embedded=True)
    if any(x['severity']=='error' for x in issues):return issues
    mix=facts.attention_mix
    if mix and not any(mix.values()):add('EMPTY_ATTENTION_MIX','attention_mix','至少一个视觉分量的权重须为正数。')
    opt=facts.optics
    for rid,r in regions.items():
        surf=r.get('surface',{})
        if surf.get('texture') is False and surface_supports(surf,'texture_surface'):
            add('TEXTURE_FACT_CONFLICT','regions.'+rid+'.surface','明确否定纹理与已声明的纹理周期或方向互斥。')
        sp=r.get('space',{})
        if 'position_m' in sp and 'distance_m' in sp and not math.isclose(sp['distance_m'],sp['position_m'][2],rel_tol=1e-8):
            add('POSITION_DISTANCE_CONFLICT','regions.'+rid+'.space','轴向距离和明确三维位置的 z 坐标冲突。')
        f=r.get('focus_detail',{})
        if 'plane_index' in f and 'focus_planes_m' in opt and f['plane_index']>=len(opt['focus_planes_m']):
            add('UNKNOWN_FOCUS_PLANE','regions.'+rid+'.focus_detail.plane_index','所选焦面超出已声明焦面列表。')
    if 'focal_mm' in opt:
        for d in [opt.get('focus_m'),*opt.get('focus_planes_m',[])]:
            if d is not None and d<=opt['focal_mm']/1000:
                add('FOCUS_DISTANCE_CONFLICT','optics','薄透镜实物对焦距离不得小于或等于实际焦距。')
    primary=next((r for r in regions.values() if r['role']=='primary'),{})
    p=_distance(primary.get('space',{}))
    if p is not None and 'distance_m' in opt and not math.isclose(p,opt['distance_m'],rel_tol=1e-8):
        add('CAMERA_DISTANCE_CONFLICT','optics.distance_m','相机轴向主体距离与区域已声明距离不同。')
    facts.axis_distances={rid:_distance(r.get('space',{}),opt.get('distance_m') if r['role']=='primary' else None) for rid,r in regions.items()}
    facts.optical_distances={rid:r.get('focus_detail',{}).get('optical_distance_m',facts.axis_distances[rid]) for rid,r in regions.items()}
    planes=opt.get('focus_planes_m',[])
    for rid,r in regions.items():
        idx=r.get('focus_detail',{}).get('plane_index')
        od=facts.optical_distances[rid]
        if idx is None and od is not None:
            matches=[i for i,p in enumerate(planes) if math.isclose(p,od,rel_tol=1e-8)]
            if len(matches)==1:idx=matches[0]
        facts.focus_planes[rid]=idx if idx is not None and idx<len(planes) else None
    by_layer={k:[] for k in ('near','mid','far')}
    for rid,r in regions.items():
        d=facts.axis_distances[rid]
        if 'layer' in r and d is not None:by_layer[r['layer']].append((d,rid))
    known=[rows for rows in by_layer.values() if rows]
    for front,back in zip(known,known[1:]):
        a,ra=max(front);b,rb=min(back)
        if a>b:add('LAYER_DISTANCE_CONFLICT','regions.'+ra+'.space',
                   f'已声明前层 {ra} 的轴向距离远于后层 {rb}。')
    for i,l in enumerate(facts.links):
        if not occlusion_active(l):continue
        a,b=(facts.axis_distances[q] for q in (l['from'],l['to']))
        if a is not None and b is not None and a>b:
            add('OCCLUSION_DISTANCE_CONFLICT',f'links.{i}','明确远于接收区的轴向位置不能遮挡近层。')
    return issues

def equivalent_focal(opt):
    if 'sensor_mm' not in opt or 'focal_mm' not in opt:return None
    return _finite_calc(lambda:(opt['focal_mm']/math.hypot(*opt['sensor_mm']))*math.hypot(36,24))

def _distance(s,fallback=None):
    return s.get('distance_m',s.get('position_m',[None,None,fallback])[2])

def _finite_calc(fn):
    try:
        v=fn()
        return (round(v,10) or v) if number(v) else None
    except (OverflowError,ZeroDivisionError,ValueError):
        return None

def _rgb(h):
    return tuple(int(h[i:i+2],16)/255 for i in (1,3,5))

def _delta(a,b):
    if a is None or b is None:return None
    return round(math.dist(_rgb(a),_rgb(b))/math.sqrt(3),6)

def _hue_delta(a,b):
    if a is None or b is None:return None
    h,s,_=colorsys.rgb_to_hsv(*_rgb(a));j,t,_=colorsys.rgb_to_hsv(*_rgb(b))
    return round(abs(math.remainder((h-j)*360,360)),6) if s>0 and t>0 else None

def _path_metrics(points,aspect):
    # frame-width units: equal physical distances get equal lengths at any aspect.
    if not points:return {'length_frame_widths':None,'turn_deg':None,'segment_count':0}
    try:
        seg=[(b[0]-a[0],(b[1]-a[1])/aspect) for a,b in zip(points,points[1:])]
        if not all(number(x) and number(y) for x,y in seg):raise ValueError()
        length=_finite_calc(lambda:sum(math.hypot(x,y) for x,y in seg))
        bearings=[math.atan2(y,x) for x,y in seg if x or y]
        turn=_finite_calc(lambda:sum(abs(math.degrees(math.remainder(b-a,2*math.pi))) for a,b in zip(bearings,bearings[1:])))
        return {'length_frame_widths':length,'turn_deg':turn,'segment_count':len(seg)}
    except (OverflowError,ValueError):return {'length_frame_widths':None,'turn_deg':None,'segment_count':len(points)-1}

def _displacement(path):
    return [path[-1][i]-path[0][i] for i in range(2)]

def _paired_tracks(path,other,end,*,complete=True):
    """Sample both piecewise-linear displacement curves at all known knots."""
    def offsets(points,t):
        n=len(points)-1;x=t*n;j=min(int(x),n-1);a=x-j
        return [(1-a)*(points[j][i]-points[0][i])+a*(points[j+1][i]-points[0][i]) for i in range(2)]
    times={0.,end}
    if complete:
        for points in (path,other):
            times.update(i/(len(points)-1) for i in range(1,len(points)-1) if i/(len(points)-1)<end)
    times=sorted(times)
    first=[offsets(path,t) for t in times];second=[offsets(other,t) for t in times]
    if not all(vector(p,2) for track in (first,second) for p in track):return None
    # Scale-relative cancellation of corresponding offsets, never an absolute
    # movement threshold. A nonzero authored offset against zero remains real.
    relative=[[0. if math.isclose(a,b,rel_tol=1e-15) else a-b for a,b in zip(p,q)]
              for p,q in zip(first,second)]
    return (first,second,relative) if all(vector(p,2) for p in relative) else None


def exposure_tracks(motion,exposure,*,known_part=False,complete=True):
    path=motion.get('path');interval=motion.get('interval_s');duration=exposure.get('duration_s')
    camera=exposure.get('camera_path')
    if not path or interval is None or duration is None:return None
    if camera and exposure.get('interval_s')!=interval:return None
    if duration>interval and not known_part:return None
    return _paired_tracks(path,camera or [[0,0],[0,0]],min(duration,interval)/interval,complete=complete)


def track_length(track,aspect):
    length=sum(math.hypot(b[0]-a[0],(b[1]-a[1])/aspect) for a,b in zip(track,track[1:]))
    return length if number(length) else None


def track_moves(track):
    return any(p!=track[0] for p in track[1:])


def parallax_tracks(first,second,exposure):
    """Compare two synchronized authored depth paths as the observer moves."""
    interval=exposure.get('interval_s');camera=exposure.get('camera_path')
    if not camera or interval is None or first.get('interval_s')!=interval or second.get('interval_s')!=interval:
        return False
    if not first.get('path') or not second.get('path'):return False
    duration=exposure.get('duration_s',interval)
    if duration>interval:return False
    end=duration/interval
    observer=_paired_tracks(camera,[[0,0],[0,0]],end)
    pair=_paired_tracks(first['path'],second['path'],end)
    return observer is not None and pair is not None and track_moves(observer[0]) and track_moves(pair[2])


def _blur(motion,exposure):
    tracks=exposure_tracks(motion,exposure,complete=False)
    return [(round(x,10) or x) for x in tracks[2][-1]] if tracks is not None else None

# Each space method refers to its own visible mechanism, rather than treating
# "deep" as sufficient evidence of seven different spatial decisions.
SPACE_CONTROLS={
    'scale-depth':('distance_m','extent_m','projected_extent_mm'),
    'air-perspective':('distance_m','haze','contrast_retention','saturation_retention','detail_retention'),
    'texture-depth':('distance_m','texture_period_mm','projected_period_mm','texture_contrast'),
    'high-distance':('anchor','position_m','distance_m'),
    'deep-distance':('anchor','distance_m','box'),
    'level-distance':('anchor','position_m','contrast_retention'),
    'near-far':('anchor','distance_m','box'),
}


def space_evidence(technique,regions,coords,space,texture,links,aspect):
    controls=SPACE_CONTROLS.get(technique)
    if controls is None:return None
    anchors=known_anchors(coords)
    observations={}
    for rid in regions:
        data={**space[rid],**texture[rid],'anchor':anchors[rid],'box':coords[rid]['box']}
        row={k:deepcopy(data[k]) for k in controls if data.get(k) is not None}
        if coords[rid]['layer'] is not None:row['layer']=coords[rid]['layer']
        if row:observations[rid]=row
    routes=[]
    for link in links:
        a,b=link['from'],link['to'];la,lb=coords[a]['layer'],coords[b]['layer']
        da,db=space[a]['distance_m'],space[b]['distance_m']
        if not ((la is not None and lb is not None and la!=lb) or
                (da is not None and db is not None and da!=db)):continue
        row={'from':a,'to':b,'kind':link['kind']}
        if link['kind']=='leads-to':
            points=link.get('points')
            start,end=(points[0],points[-1]) if points else (anchors[a],anchors[b])
            if start is not None and end is not None:
                dx=end[0]-start[0];dy=_finite_calc(lambda:(end[1]-start[1])/aspect)
                if dy is not None:row['displacement_frame_widths']=[dx,dy]
        if da is not None and db is not None:row['distance_ratio']=_finite_calc(lambda:db/da)
        routes.append(row)
    return {'technique':technique,'observations':observations,'relations':routes,
            'direction_target':{'high-distance':'vertical','level-distance':'horizontal'}.get(technique),
            'scope':'declared_spatial_targets_and_geometry_not_rendered_depth'}


def resolve_precision(facts, decisions, coords, palette, links, aspect):
    """Derive geometry/optics and preserve local target parameters separately."""
    regions=facts.regions
    opt=facts.optics;tone=facts.tone;exp=facts.exposure
    mix=facts.attention_mix
    primary=next((r for r in regions.values() if r['role']=='primary'),{})
    dist=facts.axis_distances.get(primary.get('id'),opt.get('distance_m'))
    focal=opt.get('focal_mm');sensor=opt.get('sensor_mm');projection=decisions['camera'].get('projection')
    physical=projection in (None,'perspective') and focal is not None
    camera={**deepcopy(opt),'horizontal_fov_deg':None,'vertical_fov_deg':None,'primary_distance_m':dist,
            'model':'rectilinear_thin_lens_approximation' if physical else 'unbound_or_nonrectilinear',
            'exposure':deepcopy(exp),'equivalent_view_angle_mm':decisions['camera'].get('focal_mm')}
    if physical and sensor:
        camera.update(horizontal_fov_deg=_finite_calc(lambda:math.degrees(2*math.atan((sensor[0]/2)/focal))),
                      vertical_fov_deg=_finite_calc(lambda:math.degrees(2*math.atan((sensor[1]/2)/focal))),
                      diagonal_equivalent_mm=facts.equivalent_focal_mm,
                      sensor_aspect=_finite_calc(lambda:sensor[0]/sensor[1]))
    hierarchy={};space={};focus={};color={};texture={};finish={};motion={}
    focusplanes=opt.get('focus_planes_m',[])
    for rid,r in regions.items():
        box=coords[rid]['box'];a=r.get('attention',{});s=r.get('space',{});local=r.get('focus_detail',{})
        d=facts.axis_distances[rid]
        weighted=None
        active={k:w for k,w in mix.items() if w>0}
        if active and all(k in a for k in active):
            m=max(active.values());weighted=_finite_calc(lambda:sum(a[k]*(w/m) for k,w in active.items())/sum(w/m for w in active.values()))
        hierarchy[rid]={'channels':deepcopy(a),'weighted_target':weighted,
                        'box_area_upper_bound':round(box[2]*box[3],10) if box else None,
                        'scope':'authored_attention_not_saliency_prediction'}
        magnification=_finite_calc(lambda:(focal/1000)/(d-focal/1000)) if physical and d is not None and d>focal/1000 else None
        projected_extent=_finite_calc(lambda:s['extent_m']*1000*magnification) if magnification is not None and 'extent_m' in s else None
        space[rid]={**deepcopy(s),'distance_m':d,'distance_relative_to_primary':_finite_calc(lambda:d/dist) if d is not None and dist is not None else None,
                    'projected_extent_mm':projected_extent,'projection_scope':'frontoparallel_thin_lens_approximation'}
        idx=facts.focus_planes[rid];od=facts.optical_distances[rid]
        fd=focusplanes[idx] if idx is not None else opt.get('focus_m') if not focusplanes else focusplanes[0] if len(focusplanes)==1 else None
        # A tilted plane changes the local intersection; never use global
        # distance as if a tilted plane were an ordinary frontoparallel focus.
        normal=opt.get('focus_plane_normal');position=s.get('position_m')
        tilted=(bool(normal and any(normal[:2])) or
                normal is None and decisions['focus'].get('focus')=='tilted-plane')
        if tilted:
            # N·(position - plane point [0,0,fd]) = 0. A vertical plane
            # or missing spatial position has no known local axial intersection.
            candidate=(_finite_calc(lambda:fd-(normal[0]/normal[2])*position[0]-(normal[1]/normal[2])*position[1])
                       if normal and position and fd is not None and normal[2]!=0 else None)
            fd=candidate if candidate is not None and candidate>0 else None
        blur=None
        if physical and od is not None and fd is not None and 'f_number' in opt:
            # |c| = f²/N * |D-S| / (D*(S-f)); all distances in mm.
            if od>focal/1000 and fd>focal/1000:
                blur=_finite_calc(lambda:(focal/opt['f_number'])*((focal/1000)/(fd-focal/1000))*abs(1-fd/od))
        focus[rid]={**deepcopy(local),'plane_index':local.get('plane_index',idx),'distance_m':od,'focus_distance_m':fd,'defocus_mm':blur,
                    'within_circle_target':blur<=opt['circle_mm'] if blur is not None and 'circle_mm' in opt else None,
                    'scope':'thin_lens_approximation_not_pixel_blur'}
        c=r.get('color',{});p=palette.get(rid,{})
        if c:
            color[rid]={**deepcopy(c),'intrinsic_target_delta':_delta(c.get('intrinsic_hex'),c.get('hex')),
                        'illumination_target_delta':_delta(c.get('illumination_hex'),c.get('hex')),
                        'target_relative_luminance':p.get('target_relative_luminance'),
                        'target_hue_deg':p.get('target_hue_deg'),'target_saturation':p.get('target_saturation'),'target_value':p.get('target_value'),
                        'scope':'normalized_rgb_distance_not_perceptual_delta_e'}
        surf=coords[rid]['surface'];period=surf.get('texture_period_mm')
        projected=_finite_calc(lambda:period*((focal/1000)/(d-focal/1000))) if physical and period is not None and d is not None and d>focal/1000 else None
        texture[rid]={**deepcopy(surf),'projected_period_mm':projected,'scope':'frontoparallel_period_approximation_not_render_detail'}
        finish[rid]=deepcopy(r.get('finish',{}))
        if 'input_value' in finish[rid] and 'curve' in tone:
            lv=finish[rid]['input_value'];curve=tone['curve'];mapped=None
            for (i,o),(j,pv) in zip(curve,curve[1:]):
                if i<=lv<=j:mapped=round(o+(pv-o)*((lv-i)/(j-i)),10);break
            finish[rid]['tone_curve_sample']=mapped
        mot=r.get('motion',{});path=mot.get('path')
        motion[rid]={**deepcopy(mot),'displacement':_displacement(path) if path else None,
                     **_path_metrics(path,aspect),
                     'relative_blur_vector':_blur(mot,exp),
                     'scope':'projected_path_approximation_not_rendered_motion'}
    composition=[]
    geometry=measure_links(regions,coords,links,aspect)
    for i,l in enumerate(links):
        f,t=l['from'],l['to']
        composition.append({'from':f,'to':t,'kind':l['kind'],'shape':l.get('shape'),
                            'coverage':l.get('coverage'),'negative_shape':l.get('negative_shape'),'weight':l.get('weight'),
                            **_path_metrics(None if l.get('shape')=='loop' and len(l.get('points',[]))==2 and l['points'][0]==l['points'][1] else l.get('points'),aspect),
                            'target_rgb_difference':_delta(palette.get(f,{}).get('hex'),palette.get(t,{}).get('hex')) if l['kind']=='separates' else None,
                            'target_hue_separation_deg':_hue_delta(palette.get(f,{}).get('hex'),palette.get(t,{}).get('hex')) if l['kind']=='separates' else None})
        if geometry[i]:composition[-1]['geometry']=geometry[i]
    lighting={}
    for l in facts.lights.values():
        rows=[]
        for e in l.get('effects',[]):
            path=e.get('path',[]);factor=math.prod(p['factor'] for p in path) if path and all('factor' in p for p in path) else None
            rows.append({'region':e['region'],'kind':e['kind'],'angular_size_deg':l.get('angular_size_deg'),
                         'path':deepcopy(path),'path_factor':factor,'scope':'declared_relative_transfer_not_radiance'})
        lighting[l['id']]=rows
    return {'hierarchy':hierarchy,'composition':composition,'space':space,'camera':camera,
            'focus':focus,'lighting':lighting,'color':color,'texture':texture,
            'finish':{'global':deepcopy(tone),'regions':finish},
            'motion':motion}
