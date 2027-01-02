"""Optional, authored fine controls on the same visual-relation graph.

Physical calculations are conditional on explicit compatible inputs. Targets
are not rendered measurements, and no score or subject matter is invented.
"""
from __future__ import annotations
from copy import deepcopy
from fractions import Fraction
import math
import re
from .design_geometry import number, vector, issue
from .color_math import rgb_distance as _delta, hue_delta as _hue_delta, oklab_distance
from .relation_geometry import measure_links, known_anchors
from .finish_motion import advanced_valid, check_finish_motion_references, tone_sample, motion_summary
from .advanced_optics import (OPTICAL_FIELDS, OPTICAL_UNITS, OPTICAL_SEMANTICS, special_valid,
                              inspect_views, resolve_camera_geometry, curved_distance,
                              camera_depth_quantities, focus_depth_quantities, focus_stack_plan)
from .perceptual_geometry import link_perception_geometry
from .light_surface_mechanisms import surface_measurements, rgb_transfer_active, beam_details

CHANNELS=('area','luminance','contrast','color','sharpness','motion')
UNIT='unit'; POS='positive'; FIN='finite'; HEX='hex'
# Descriptions are simultaneously input validation and public catalog units.
SCHEMA={
    'attention_mix':{k:'nonnegative' for k in CHANNELS},
    'region.attention':{k:UNIT for k in CHANNELS},
    'optics':{'sensor_mm':'positive_pair','focal_mm':POS,'distance_m':POS,
              'focus_m':POS,'f_number':POS,'circle_mm':POS,
              'focus_planes_m':'positive_list','focus_plane_normal':'normal',
              'shift_mm':'pair','horizon_line':'line',**OPTICAL_FIELDS},
    'region.space':{'distance_m':POS,'position_m':'position','extent_m':POS,'haze':UNIT,'contrast_retention':UNIT,
                    'saturation_retention':UNIT,'detail_retention':UNIT,'view_id':'identifier'},
    'region.focus_detail':{'sharpness':UNIT,'bokeh':('round','polygonal','elliptical','soft','structured'),
                           'edge_transition':UNIT,'plane_index':'index','optical_distance_m':POS,
                           'blur_axes_mm':'nonnegative_pair','blur_angle_deg':FIN,'blur_core_halo_mm':'positive_pair'},
    'region.color':{'intrinsic_hex':HEX,'illumination_hex':HEX},
    'region.surface':{'texture_period_mm':POS,'texture_angle_deg':FIN,'texture_contrast':UNIT,
                      'metallic':UNIT,'anisotropy':UNIT,'subsurface':UNIT,
                      'refractive_index':POS,'surrounding_refractive_index':POS,'fiber_sheen':UNIT,
                      'coat_strength':UNIT,'coat_roughness':UNIT,'angular_colors':'angular_colors',
                      'texture_bands':'texture_bands','absorption_per_mm':'nonnegative','optical_thickness_mm':POS,
                      'scattering_per_mm':'nonnegative','scattering_asymmetry':'signed_unit',
                      'relief_height_mm':'nonnegative','dispersion':'dispersion','texture_period_frame':POS},
    'tone':{'curve':'curve','highlight_rolloff':UNIT,'shadow_detail':UNIT,'local_contrast':UNIT,
            'grain':UNIT,'glow':UNIT,'curve_mode':('linear','step'),
            'falloff':'image_falloff','channel_offsets':'channel_offsets'},
    'region.finish':{'input_value':UNIT,'grain':UNIT,'glow':UNIT,'edge_softness':UNIT,'shadow_detail':UNIT,
                     'highlight_rolloff':UNIT,'local_contrast':UNIT,'stroke':('none','fine','visible','broad'),
                     'stroke_angle_deg':FIN,'line_weight':UNIT,'mark':'image_mark',
                     'curve':'curve','curve_mode':('linear','step'),'spread':'image_spread',
                     'channel_offsets':'channel_offsets','layer_stack':'image_layers'},
    'exposure':{'duration_s':POS,'camera_path':'signed_path','interval_s':POS,
                'sampling':'exposure_sampling','transform':'image_transform','scan':'row_scan'},
    'region.motion':{'path':'path','interval_s':POS,'blur':UNIT,'trail':('none','directional','multiple','continuous'),
                     'transform':'image_transform','glyphs':'motion_glyphs'},
    'link':{'coverage':UNIT,'negative_shape':('open','closed','wedge','band','irregular'),'weight':POS,'contact_point':'point','point_m':'position','incident_refractive_index':POS,
            'direction':'direction','crossing_point':'point','edge_relation':('complementary','reversible','merged')},
    'light':{'angular_size_deg':'angular_size','geometry':('isotropic-point','area','directional'),
             'angular_span_deg':'angular_span','beam_axis':'normal','beam_profile':'beam_profile'},
    'light.effect':{'path':'light_path','ray_points_m':'ray_points','pattern_source':'region_id'},
    'shadow':{'coverage':UNIT,'edge_softness':UNIT,'contact_point':'point'},
}
AXIS_CONTROLS={
    'hierarchy':('attention_mix','region.attention'),
    'composition':('link',),
    'space':('region.space','link','optics'),
    'camera':('optics','region.space','region.surface','link'),
    'focus':('optics','region.focus_detail','region.space'),
    'lighting':('light','light.effect','shadow','region.surface'),
    'color':('region.color','region.attention','region.finish','link'),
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
                     'finite':'finite signed number; angles in degrees','hex':'#RRGGBB','point':'frame-normalized [x,y]','line':'two distinct frame-normalized points',
                     'direction':'nonzero author-declared frame direction [dx,dy]',
                     'positive_pair':'two positive numbers','pair':'two signed finite numbers',
                     'positive_list':'nonempty positive numbers','normal':'nonzero 3-vector',
                     'index':'zero-based nonnegative integer','curve':'strictly increasing input in [0,1], output in [0,1]',
                     'path':'at least two frame-normalized points, sampled at equal time intervals for motion',
                     'image_mark':'{kind: dot|line|grid, period: positive frame widths, coverage: 0–1, angle_deg?: finite}',
                     'image_spread':'ordered source ({region} or {light}), origin (diffusion|film-base|lens-reflection|aperture|pigment-flow), weight?: 0–1, radius?: positive frame widths, offsets?: signed points, rays_deg?: angles',
                     'image_layers':'ordered {source: region ID, operation: over|transmit|deposit|remove|transfer, opacity: 0–1, coverage: 0–1, path?: frame points, relief_height_frame_widths?: nonnegative authored deposit height}',
                     'image_falloff':'{center: signed frame point, center_gain: nonnegative, edge_gain: nonnegative}',
                     'channel_offsets':'at least two of r/g/b with signed frame displacement vectors',
                     'exposure_sampling':'{continuous_weight?: 0–1 scalar or equally spaced samples, pulses?: [{time_s: nonnegative seconds, weight: 0–1, light?: light ID}]}',
                     'image_transform':'{center: signed frame point, scales?: positive time samples, angles_deg?: finite time samples}',
                     'row_scan':'{axis: x|y, span_s: nonnegative seconds, reverse?: bool}',
                     'motion_glyphs':'[{operation: stroke|stretch, path: frame points, width?: positive frame widths, scale?: positive [along, across]}]',
                     'signed_path':'at least two signed normalized offsets, sampled at equal time intervals',
                     'angular_size':'apparent full angular diameter in degrees, [0,360]',
                     'light_path':'ordered {region, interaction: reflection|transmission|scattering, factor?: 0–1, length_mm?: positive traversed length, transfer_rgb?: relative linear RGB transfer factors}',
                     'ray_points':'ordered distinct consecutive 3D points, meters, camera coordinates x right y up z away',
                     'angular_colors':'ordered {angle_deg: 0–90 from surface normal, hex: authored color target}',
                     'texture_bands':'nonempty distinct {period_mm: positive, contrast: 0–1} targets',
                     'angular_span':'[horizontal, vertical] full angular spans in degrees, each [0,360]',
                     'beam_profile':'ordered {angle_deg: 0–180 from beam axis, gain: 0–1}; linear interpolation between declared samples',
                     'signed_unit':'finite in [-1,1]',
                     'dispersion':'ordered {wavelength_nm: positive, refractive_index: positive absolute real index}',
                     'region_id':'existing author region ID',**OPTICAL_UNITS},
            'semantics':{'region.space.distance_m':'positive camera-axis distance, not inferred layer',
                         'optics.distance_m':'primary camera-axis distance (same coordinate system)',
                         'optics.focus_m':'physical distance along optical axis; focal_mm is actual, not equivalent',
                         'region.focus_detail.optical_distance_m':'explicit distance to use for local optical approximation',
                         'optics.focus_plane_normal':'camera-coordinate plane normal, [x right,y up,z away]; intersection with known region position only',
                         'region.color.hex':'final sRGB render target, independent from intrinsic/illumination color',
                         'link.color_overlap':'color-overlap only: existing intersection color region, distinct from from/to',
                         'link.kind.color-gradient':'directed continuous color transition between authored color samples',
                         'link.kind.color-context':'from target color patch to its stated neighboring/background color',
                         'link.kind.color-mix':'interleaved explicit image-plane mark groups in the same area domain',
                         'link.kind.color-overlap':'pictorial overlap of two colors with a declared intersection color, not physical transmission',
                         'region.motion.path':'authored projected positions before camera displacement; same interval as exposure.camera_path for subtraction',
                         'region.contour':'known ordered frame boundary points; open fragments or expressly closed start=end; not an inferred mask',
                         'region.landmark':'author-declared face, nose, eye, cheek or mouth; local anchors/contours and parent ownership, never ID inference',
                         'link.contact_point':'same visible normalized touch/support point on both explicitly related regions',
                         'link.point_m':'optional contact position in camera coordinates, checked against known support plane',
                         'shadow.contact_point':'declared projected shadow start on receiver; can correspond to an explicit contact',
                         'link.direction':'author-declared non-line directional cue; does not synthesize path pixels',
                         'link.crossing_point':'declared local projected crossing; actual alternate order uses occludes links',
                         'link.edge_relation':'explicit complementary, reversible or merged shared boundary intent',
                         'optics.horizon_line':'two known points on the authored ground horizon; applicable to nonphotographic projection too',
                         'region.surface.texture_period_frame':'positive authored apparent texture period in frame-width units, independent of physical millimeters',
                         'light.effect.path':'explicit ordered carriers, product of declared relative factors only',
                         'light.geometry':'isotropic-point is an explicit geometric inverse-square approximation; area/directional preserve declared optical direction',
                         'light.effect.ray_points_m':'explicit emission, per-carrier encounter, and reception points; not inferred from region centers',
                         'region.surface.refractive_index':'positive real absolute index at the declared interface, not spectral model',
                         'region.surface.surrounding_refractive_index':'explicit surrounding absolute index; never defaults to air',
                         'region.surface.absorption_per_mm':'nonnegative scalar attenuation coefficient per mm; not a color spectrum',
                         'region.surface.optical_thickness_mm':'explicit traversed material path length, not normal thickness inferred from geometry',
                         'region.surface.scattering_per_mm':'nonnegative scalar scattering coefficient per mm',
                         'region.surface.scattering_asymmetry':'Henyey–Greenstein g target; no finite density at delta endpoints ±1',
                         'light.beam_axis':'emission travel axis in position convention +z away from camera, independent from direction to light',
                         'light.effect.pattern_source':'explicit carrier of a projected pattern, not inferred from emitter names',
                         'tone.curve':'normalized authored input/output tone mapping; nonmonotonic artistic curves allowed',
                         'region.finish.curve':'explicit local curve overrides global; local mode may reuse global curve; step mode uses right-continuous knots',
                         'region.finish.layer_stack':'ordered image-plane source contributions; coverage is fraction of common receiving domain, not presumed intersection; remove coverage is fraction of named prior source; no material/scene opacity inferred',
                         'region.finish.mark':'image-plane periodic mark targets, not material texture or actual per-pixel distribution',
                         'exposure.sampling':'explicit continuous weight and instantaneous phase samples measured from exposure start; not measured flash duration',
                         'exposure.transform':'shared image-plane scale/angle tracks over exposure.interval_s, separate from authored projected center positions',
                         'region.motion.transform':'local image-plane scale/angle tracks over region.motion.interval_s, separate from authored projected center positions; known synchronized shared angles add',
                         'exposure.scan':'sample time across normalized scan axis over span_s within exposure.duration_s; no inferred sensor timing',
                         'region.motion.glyphs':'explicit drawn stroke or directional relative stretch, not physical displacement or permission to reshape protected geometry',**OPTICAL_SEMANTICS}}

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
    if s=='point':return vector(v,2) and all(0<=x<=1 for x in v)
    if s=='line':return isinstance(v,list) and len(v)==2 and all(_valid(p,'point') for p in v) and v[0]!=v[1]
    if s=='direction':return vector(v,2) and any(v)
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
    if s=='angular_colors':
        return (isinstance(v,list) and bool(v) and all(isinstance(x,dict) and set(x)=={'angle_deg','hex'}
                and number(x['angle_deg']) and 0<=x['angle_deg']<=90 and _valid(x['hex'],HEX) for x in v)
                and all(a['angle_deg']<b['angle_deg'] for a,b in zip(v,v[1:])))
    if s=='texture_bands':
        return (isinstance(v,list) and bool(v) and all(isinstance(x,dict) and set(x)=={'period_mm','contrast'}
                and _valid(x['period_mm'],POS) and _unit_num(x['contrast']) for x in v)
                and len({x['period_mm'] for x in v})==len(v))
    if s=='signed_unit':return number(v) and -1<=v<=1
    if s=='region_id':return isinstance(v,str) and bool(v.strip())
    if s=='angular_span':return vector(v,2) and all(0<=x<=360 for x in v)
    if s=='beam_profile':
        return (isinstance(v,list) and bool(v) and all(isinstance(x,dict) and set(x)=={'angle_deg','gain'}
                and number(x['angle_deg']) and 0<=x['angle_deg']<=180 and _unit_num(x['gain']) for x in v)
                and all(a['angle_deg']<b['angle_deg'] for a,b in zip(v,v[1:])))
    if s=='dispersion':
        return (isinstance(v,list) and bool(v) and all(isinstance(x,dict) and set(x)=={'wavelength_nm','refractive_index'}
                and _valid(x['wavelength_nm'],POS) and _valid(x['refractive_index'],POS) for x in v)
                and all(a['wavelength_nm']<b['wavelength_nm'] for a,b in zip(v,v[1:])))
    if s=='ray_points':return isinstance(v,list) and len(v)>=2 and all(vector(p,3) for p in v) and all(a!=b for a,b in zip(v,v[1:]))
    if s=='light_path':
        return isinstance(v,list) and bool(v) and all(
            isinstance(p,dict) and set(p)<= {'region','interaction','factor','length_mm','transfer_rgb'} and
            isinstance(p.get('region'),str) and bool(p['region'].strip()) and
            p.get('interaction') in ('reflection','transmission','scattering') and
            ('factor' not in p or _unit_num(p['factor'])) and ('length_mm' not in p or _valid(p['length_mm'],POS)) and
            ('transfer_rgb' not in p or vector(p['transfer_rgb'],3) and all(_unit_num(x) for x in p['transfer_rgb'])) for p in v)
    return advanced_valid(v,s) or special_valid(v,s,_valid)

def surface_supports(surface,carrier):
    """Same compatible material facts for carrier inference and scoped evidence."""
    if carrier=='texture_surface':
        return surface.get('texture') is True or any(k in surface for k in ('texture_period_mm','texture_angle_deg','texture_bands','texture_period_frame')) or surface.get('relief_height_mm',0)>0
    field,choices={
        'reflective_surface':('reflectance',{'mirror','glossy','mixed'}),
        'diffuse_surface':('reflectance',{'matte','mixed'}),
        'translucent_surface':('transmission',{'translucent','transparent'}),
    }[carrier]
    return surface.get(field) in choices


def visible_texture(surface):
    """A declared texture with a possible nonzero visible contrast."""
    contrast=[surface['texture_contrast']] if 'texture_contrast' in surface else []
    contrast.extend(b['contrast'] for b in surface.get('texture_bands',[]))
    return surface_supports(surface,'texture_surface') and (not contrast or any(v>0 for v in contrast))


def effect_active(light,effect,regions,*,beam=None):
    """Explicit zero contribution is inactive, including a material's transfer coefficient."""
    if light.get('strength')==0 or effect.get('strength')==0 or effect.get('coverage')==0:
        return False
    if 'beam_profile' in light:
        beam=beam_details(light,effect,regions) if beam is None else beam
        if beam.get('beam_gain_target')==0:return False
    carriers=[hop['region'] for hop in effect.get('path',[]) if hop['interaction']=='transmission']
    if effect['kind']=='transmission':carriers.append(effect['region'])
    return (all(hop.get('factor')!=0 and (hop['interaction']!='scattering' or
                 regions[hop['region']].get('surface',{}).get('scattering_per_mm')!=0)
                 for hop in effect.get('path',[])) and rgb_transfer_active(effect.get('path',[])) and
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
            if valid and 'pattern_source' in e and e['pattern_source'] not in regions:
                add('UNKNOWN_PATTERN_SOURCE',path+'.pattern_source','图样投光须引用已有区域。')
            if valid and 'ray_points_m' in e and len(e['ray_points_m'])!=len(e.get('path',[]))+2:
                add('RAY_PATH_LENGTH_CONFLICT',path+'.ray_points_m','明确光路点须对应发射、每个已有载体、接收。')
            if valid and 'path' in e:
                missing=[k for k,hop in enumerate(e['path']) if hop['region'] not in regions]
                for k in missing:add('UNKNOWN_LIGHT_PATH_REGION',path+f'.path.{k}','传递路径必须引用已有区域。')
                if e.get('direct') is True:add('INDIRECT_PATH_CONFLICT',path,'经反射/透射/散射的路径不是未经介质的直接光。')
    for i,s in enumerate(facts.shadows):check(s,'shadow',f'shadows.{i}',embedded=True)
    if any(x['severity']=='error' for x in issues):return issues
    issues.extend(check_finish_motion_references(facts))
    if issues:return issues
    for i,l in enumerate(facts.lights.values()):
        for j,e in enumerate(l.get('effects',[])):
            if effect_active(l,e,regions):
                for k,hop in enumerate(e.get('path',[])):
                    if hop['interaction']=='transmission' and regions[hop['region']].get('surface',{}).get('transmission')=='opaque':
                        add('OPAQUE_TRANSMISSION_CONFLICT',f'lights.{i}.effects.{j}.path.{k}','明示不透光载体不能承担透射路径。')
    mix=facts.attention_mix
    if mix and not any(mix.values()):add('EMPTY_ATTENTION_MIX','attention_mix','至少一个视觉分量的权重须为正数。')
    issues.extend(inspect_views(facts))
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

def _finite_calc(fn, *, rounded=True):
    try:
        v=fn()
        return ((round(v,10) or v) if rounded else v) if number(v) else None
    except (OverflowError,ZeroDivisionError,ValueError):
        return None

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

def synchronized_offsets(paths,end,*,complete=True):
    """One piecewise-linear time base, including all authored sample knots.

    Numeric representation follows the supplied coordinates/time, so exact
    decimal design geometry can reuse the same sampling rule as optical paths.
    """
    def offsets(points,t):
        n=len(points)-1;x=t*n;j=min(int(x),n-1);a=x-j
        return [(1-a)*(points[j][i]-points[0][i])+a*(points[j+1][i]-points[0][i]) for i in range(2)]
    times={end-end,end}
    if complete:
        for points in paths:
            for i in range(1,len(points)-1):
                t=Fraction(i,len(points)-1) if isinstance(end,Fraction) else i/(len(points)-1)
                if t<end:times.add(t)
    times=sorted(times)
    return [[offsets(path,t) for t in times] for path in paths]


def _paired_tracks(path,other,end,*,complete=True):
    """Sample both piecewise-linear displacement curves at all known knots."""
    first,second=synchronized_offsets((path,other),end,complete=complete)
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


def _blur(tracks):
    return [(round(x,10) or x) for x in tracks[2][-1]] if tracks is not None else None


def _parent_motion(motion,parent,exposure,aspect):
    path=motion.get('path');other=parent.get('path')
    interval=motion.get('interval_s');duration=exposure.get('duration_s')
    if not path or not other or interval is None or interval!=parent.get('interval_s') or duration is None or duration>interval:
        return {}
    tracks=_paired_tracks(path,other,duration/interval)
    if tracks is None:return {}
    return {'parent_relative_displacement':tracks[2][-1],
            'parent_relative_path_length_frame_widths':track_length(tracks[2],aspect)}

# Each space method refers to its own visible mechanism, rather than treating
# "deep" as sufficient evidence of seven different spatial decisions.
SPACE_CONTROLS={
    'layered':('distance_m','anchor','box','detail_retention'),
    'flat-space':('distance_m','extent_m','projected_extent_mm','contrast_retention','anchor','box'),
    'scale-depth':('distance_m','extent_m','projected_extent_mm'),
    'air-perspective':('distance_m','haze','contrast_retention','saturation_retention','detail_retention'),
    'texture-depth':('distance_m','texture_period_mm','projected_period_mm','texture_period_frame','texture_contrast'),
    'high-distance':('anchor','position_m','distance_m'),
    'deep-distance':('anchor','distance_m','box'),
    'level-distance':('anchor','position_m','contrast_retention'),
    'near-far':('anchor','distance_m','box','extent_m','projected_extent_mm'),
    'horizon-distance':('anchor','distance_m','box'),
    'shadow-grounding':('box','anchor'),
    'contact-support':('box','anchor'),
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
        if technique in {'horizon-distance','shadow-grounding','contact-support'} and link['kind']=='contacts':
            routes.append({k:deepcopy(link[k]) for k in ('from','to','kind','contact_point','point_m','coverage') if k in link})
            continue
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
    result={'technique':technique,'observations':observations,'relations':routes,
            'direction_target':{'high-distance':'vertical','level-distance':'horizontal'}.get(technique),
            'scope':'declared_spatial_targets_and_geometry_not_rendered_depth'}
    if technique in {'near-far','scale-depth'}:
        compensation=[]
        for a in regions:
            for b in regions:
                near,far=space[a],space[b]
                na,fb=near.get('projected_extent_mm'),far.get('projected_extent_mm')
                ne,fe=near.get('extent_m'),far.get('extent_m')
                nd,fd=near.get('distance_m'),far.get('distance_m')
                if None in (na,fb,ne,fe,nd,fd) or not (nd<fd and ne<fe and na>0 and fb>0):continue
                physical=_finite_calc(lambda:fe/ne)
                apparent=_finite_calc(lambda:max(na,fb)/min(na,fb))
                if physical is not None and apparent is not None and apparent<physical:
                    compensation.append({'near':a,'far':b,'physical_extent_ratio':physical,
                                         'apparent_extent_ratio':apparent})
        if compensation:result['scale_compensation']=compensation
    return result


def resolve_precision(facts, decisions, coords, palette, links, aspect, illumination):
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
    camera.update(resolve_camera_geometry(facts,decisions,coords,links,aspect))
    camera.update(camera_depth_quantities(opt,physical))
    hierarchy={};space={};focus={};color={};texture={};finish={};motion={}
    focusplanes=opt.get('focus_planes_m',[])
    for rid,r in regions.items():
        box=coords[rid]['box'];a=r.get('attention',{});s=r.get('space',{});local=r.get('focus_detail',{})
        region_physical=physical and 'view_id' not in s
        d=facts.axis_distances[rid]
        weighted=None
        active={k:w for k,w in mix.items() if w>0}
        if active and all(k in a for k in active):
            m=max(active.values());weighted=_finite_calc(lambda:sum(a[k]*(w/m) for k,w in active.items())/sum(w/m for w in active.values()))
        hierarchy[rid]={'channels':deepcopy(a),'weighted_target':weighted,
                        'box_area_upper_bound':round(box[2]*box[3],10) if box else None,
                        'scope':'authored_attention_not_saliency_prediction'}
        magnification=_finite_calc(lambda:(focal/1000)/(d-focal/1000),rounded=False) if region_physical and d is not None and d>focal/1000 else None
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
            candidate=(_finite_calc(lambda:fd-(normal[0]/normal[2])*position[0]-(normal[1]/normal[2])*position[1],rounded=False)
                       if normal and position and fd is not None and normal[2]!=0 else None)
            fd=candidate if candidate is not None and candidate>0 else None
        curvature=opt.get('focus_curvature_per_m');sag=None
        if 'view_id' in s:fd=None
        elif curvature is not None and any(curvature):fd,sag=curved_distance(fd,position,curvature)
        blur=None
        if region_physical and od is not None and fd is not None and 'f_number' in opt:
            # |c| = f²/N * |D-S| / (D*(S-f)); all distances in mm.
            if od>focal/1000 and fd>focal/1000:
                blur=_finite_calc(lambda:(focal/opt['f_number'])*((focal/1000)/(fd-focal/1000))*abs(1-fd/od),rounded=False)
        focus[rid]={**deepcopy(local),'plane_index':local.get('plane_index',idx),'distance_m':od,'focus_distance_m':fd,'defocus_mm':blur,
                    'within_circle_target':blur<=opt['circle_mm'] if blur is not None and 'circle_mm' in opt else None,
                    'scope':'thin_lens_approximation_not_pixel_blur'}
        if curvature is not None:focus[rid]['curvature_offset_m']=sag
        if region_physical:focus[rid].update(focus_depth_quantities(opt,camera,fd,od))
        if 'blur_core_halo_mm' in local:
            core,halo=local['blur_core_halo_mm']
            focus[rid].update(distinct_halo=halo>core,core_within_circle_target=core<=opt['circle_mm'] if 'circle_mm' in opt and 'view_id' not in s else None)
        c=r.get('color',{});p=palette.get(rid,{})
        if c:
            color[rid]={**deepcopy(c),'intrinsic_target_delta':_delta(c.get('intrinsic_hex'),c.get('hex')),
                        'illumination_target_delta':_delta(c.get('illumination_hex'),c.get('hex')),
                        'intrinsic_target_oklab_distance':oklab_distance(c.get('intrinsic_hex'),c.get('hex')),
                        'illumination_target_oklab_distance':oklab_distance(c.get('illumination_hex'),c.get('hex')),
                        'intrinsic_target_hue_delta_deg':_hue_delta(c.get('intrinsic_hex'),c.get('hex')),
                        'illumination_target_hue_delta_deg':_hue_delta(c.get('illumination_hex'),c.get('hex')),
                        'target_relative_luminance':p.get('target_relative_luminance'),
                        'target_hue_deg':p.get('target_hue_deg'),'target_saturation':p.get('target_saturation'),'target_value':p.get('target_value'),
                        'target_oklab_chroma':p.get('target_oklab_chroma'),
                        'scope':'authored_srgb_reference_distances_not_measured_perception'}
        surf=coords[rid]['surface'];period=surf.get('texture_period_mm')
        projected=_finite_calc(lambda:period*magnification,rounded=False) if period is not None and magnification is not None else None
        texture[rid]={**deepcopy(surf),'projected_period_mm':projected,
                      **surface_measurements(surf,s.get('position_m'),projection,magnification),
                      'scope':'frontoparallel_period_approximation_not_render_detail'}
        finish[rid]=deepcopy(r.get('finish',{}))
        if 'input_value' in finish[rid] and ('curve' in tone or 'curve' in finish[rid]):
            finish[rid]['tone_curve_sample']=tone_sample(finish[rid],tone)
        mot=r.get('motion',{});path=mot.get('path')
        tracks=exposure_tracks(mot,exp)
        motion[rid]={**deepcopy(mot),'displacement':_displacement(path) if path else None,
                     **_path_metrics(path,aspect),
                     'relative_blur_vector':_blur(tracks),
                     **motion_summary(facts,rid,aspect,tracks,illumination),
                     **(_parent_motion(mot,regions[r['parent']].get('motion',{}),exp,aspect) if 'parent' in r else {}),
                     'scope':'projected_path_approximation_not_rendered_motion'}
    if (stack:=focus_stack_plan(facts,focus)) is not None:camera['focus_stack_plan']=stack
    composition=[]
    geometry=measure_links(regions,coords,links,aspect)
    for i,l in enumerate(links):
        f,t=l['from'],l['to']
        composition.append({'from':f,'to':t,'kind':l['kind'],'shape':l.get('shape'),
                            'coverage':l.get('coverage'),'negative_shape':l.get('negative_shape'),'weight':l.get('weight'),
                            **_path_metrics(None if l.get('shape')=='loop' and len(l.get('points',[]))==2 and l['points'][0]==l['points'][1] else l.get('points'),aspect),
                            'target_rgb_difference':_delta(palette.get(f,{}).get('hex'),palette.get(t,{}).get('hex')) if l['kind']=='separates' else None,
                            'target_hue_separation_deg':_hue_delta(palette.get(f,{}).get('hex'),palette.get(t,{}).get('hex')) if l['kind']=='separates' else None})
        measured={**geometry[i],**link_perception_geometry(l,facts,coords,aspect,palette)}
        if measured:composition[-1]['geometry']=measured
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
