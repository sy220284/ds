"""Authored image-plane marks and temporal mechanisms, never pixel measures."""
from __future__ import annotations

from fractions import Fraction
import math

from .design_geometry import number, vector, issue
from .relation_scope import scope_slice
from .light_surface_mechanisms import _positive as _positive_effect


def _positive(value):
    return number(value) and value>0


def _unit(value):
    return number(value) and 0<=value<=1


def _object(value, required, fields):
    """Single schema boundary for structured precision facts."""
    return (isinstance(value,dict) and required<=value.keys()<=fields.keys()
            and all(fields[k](v) for k,v in value.items()))


def _mark(value):
    return _object(value,{'kind','period','coverage'},
                   {'kind':lambda k:k in ('dot','line','grid'),
                    'period':_positive,'coverage':_unit,'angle_deg':number})


def advanced_valid(value, schema):
    validator=FINISH_SCHEMAS.get(schema) or MOTION_SCHEMAS.get(schema)
    return validator(value) if validator else False


def micro_units(facts, graph, row, kinds=('dot',)):
    """Share explicitly authored image marks with color mechanisms.

    Period is in physical frame-width units, not a material texture period.
    Keep explicitly zero-area or zero-coverage units out of positive evidence.
    """
    ids,_,_=scope_slice(facts,row)
    out=[]
    for rid,r in facts.regions.items():
        mark=r.get('finish',{}).get('mark')
        color=r.get('color',{})
        if (rid in ids and mark and mark['kind'] in kinds and mark['coverage']>0
                and color.get('area')!=0 and _mark_fits(facts,graph,rid,mark)):
            out.append({'region':rid,'parent':r.get('parent'),'mark':mark,'color':color})
    return out


def _nonnegative(value):
    return number(value) and value>=0


def _identifier(value):
    return isinstance(value,str) and bool(value.strip())


def _point(value):
    return vector(value,2) and all(0<=x<=1 for x in value)


def _list_of(value, predicate, minimum=0):
    return isinstance(value,list) and len(value)>=minimum and all(predicate(x) for x in value)


def _path(value):
    return _list_of(value,_point,2)


def _reference(value):
    return _object(value,set(),{'region':_identifier,'light':_identifier}) and len(value)==1


def _spread(value):
    return _object(value,{'source','origin'},{
        'source':_reference,'origin':lambda v:v in ('diffusion','film-base','lens-reflection','aperture'),
        'weight':_unit,'radius':_positive,'offsets':lambda v:_list_of(v,lambda p:vector(p,2),1),
        'rays_deg':lambda v:_list_of(v,number,2)})


def _layer(value):
    return _object(value,{'source','operation','opacity','coverage'},{
        'source':_identifier,'operation':lambda v:v in ('over','transmit','deposit','remove','transfer'),
        'opacity':_unit,'coverage':_unit,'path':_path})


def _falloff(value):
    return _object(value,{'center','center_gain','edge_gain'},{
        'center':lambda v:vector(v,2),'center_gain':_nonnegative,'edge_gain':_nonnegative})


def _channels(value):
    return _object(value,set(),{c:lambda v:vector(v,2) for c in 'rgb'}) and len(value)>=2


FINISH_SCHEMAS={
    'image_mark':_mark,'image_spread':lambda v:_list_of(v,_spread),
    'image_layers':lambda v:_list_of(v,_layer),
    'image_falloff':_falloff,'channel_offsets':_channels,
}


def check_finish_motion_references(facts):
    """Reference integrity is independent of positive effect or technique choice."""
    issues=[]
    for rid,r in facts.regions.items():
        local=r.get('finish',{})
        for i,s in enumerate(local.get('spread',[])):
            kind,source=next(iter(s['source'].items()))
            if source not in (facts.regions if kind=='region' else facts.lights):
                issues.append(issue('UNKNOWN_IMAGE_SOURCE',f'relations.regions.{rid}.finish.spread.{i}.source',
                                    '成像光学来源须引用已声明区域或光源。'))
        for i,layer in enumerate(local.get('layer_stack',[])):
            if layer['source'] not in facts.regions:
                issues.append(issue('UNKNOWN_IMAGE_LAYER',f'relations.regions.{rid}.finish.layer_stack.{i}.source',
                                    '成像图层须引用已声明区域。'))
    for i,pulse in enumerate(facts.exposure.get('sampling',{}).get('pulses',[])):
        if 'light' in pulse and pulse['light'] not in facts.lights:
            issues.append(issue('UNKNOWN_EXPOSURE_LIGHT',f'relations.exposure.sampling.pulses.{i}.light',
                                '离散曝光光源须引用已声明光源。'))
    return issues


def _effective_curve(local,global_tone):
    curve=local.get('curve',global_tone.get('curve'))
    mode=local.get('curve_mode','linear' if 'curve' in local else global_tone.get('curve_mode','linear'))
    return curve,mode


def tone_sample(local,global_tone):
    """Explicit local mapping takes priority; step knots are right-continuous."""
    curve,mode=_effective_curve(local,global_tone)
    if curve is None or 'input_value' not in local:return None
    value=local['input_value']
    if value<curve[0][0] or value>curve[-1][0]:return None
    if mode=='step':
        return next(y for x,y in reversed(curve) if x<=value)
    for (i,o),(j,pv) in zip(curve,curve[1:]):
        if i<=value<=j:
            mapped=o+(pv-o)*((value-i)/(j-i))
            return round(mapped,10) or mapped
    return None


def _target_value(facts,graph,rid):
    local=facts.regions[rid].get('finish',{})
    if 'input_value' in local:return local['input_value']
    return graph['palette'].get(rid,{}).get('target_relative_luminance') if facts.regions[rid].get('color',{}).get('area')!=0 else None


def _emitting(facts,rid):
    return any(light.get('emitter')==rid and light.get('strength',0)>0 for light in facts.lights.values())


def _source_positive(facts,graph,source):
    if 'light' in source:return facts.lights[source['light']].get('strength',0)>0
    rid=source['region'];value=_target_value(facts,graph,rid)
    return value>0 if value is not None else _emitting(facts,rid)


def _bounds(facts,rid,*,point=True):
    box=_author_box(facts,rid)
    if box is not None:
        return (max(0,box[0]),max(0,box[1]),min(1,box[0]+box[2]),min(1,box[1]+box[3]))
    anchor=_author_anchor(facts,rid) if point else None
    return (*anchor,*anchor) if anchor is not None else (0,0,1,1)


def _direction(degrees):
    angle=math.remainder(degrees,360)
    if angle%90==0:return ((1,0),(0,1),(-1,0),(0,-1))[int(angle/90)%4]
    angle=math.radians(angle)
    return math.cos(angle),math.sin(angle)


def _difference_bounds(source,target):
    # Possible displacement of any point in the source support to the target.
    return (target[0]-source[2],target[1]-source[3],
            target[2]-source[0],target[3]-source[1])


def _ray_interval(bounds,direction,maximum):
    lo,hi=0,maximum
    for i,v in enumerate(direction):
        a,b=bounds[i],bounds[i+2]
        if v==0:
            if not a<=0<=b:return False
        else:
            x,y=sorted((a/v,b/v));lo=max(lo,x);hi=min(hi,y)
            if hi<lo:return False
    return True


def _path_hits(facts,rid,path):
    target=_bounds(facts,rid,point=False)
    for a,b in zip(path,path[1:]):
        if a==b:continue
        bounds=(target[0]-a[0],target[1]-a[1],target[2]-a[0],target[3]-a[1])
        if _ray_interval(bounds,(b[0]-a[0],b[1]-a[1]),1):return True
    return False


def _spread_reaches(facts,graph,rid,spread,identity):
    source=spread['source']
    source_id=source.get('region') if 'region' in source else facts.lights[source['light']].get('emitter')
    if source_id is None:return True # off-frame light has no authored location to reject
    box=_difference_bounds(_bounds(facts,source_id),_bounds(facts,rid))
    if identity=='lens-ghost':
        return any(any(offset) and box[0]<=offset[0]<=box[2] and box[1]<=offset[1]<=box[3]
                   for offset in spread.get('offsets',[]))
    aspect=graph['geometry']['canvas_aspect']
    # Work in physical frame-width units for distances and ray directions.
    physical=(box[0],box[1]/aspect,box[2],box[3]/aspect)
    if identity=='diffraction-star':
        axes=set()
        for v in spread.get('rays_deg',[]):
            x,y=_direction(v)
            if _ray_interval(physical,(x,-y),spread['radius']):axes.add(v%180)
        return len(axes)>=2
    dx=max(physical[0],-physical[2],0);dy=max(physical[1],-physical[3],0)
    return math.hypot(dx,dy)<=spread['radius']


def _channel_visible(offsets,bounds):
    # A translated region (not merely its anchor) must retain positive support
    # within the actual frame. Two visible distinct offsets are needed.
    visible={tuple(p) for p in offsets.values()
             if bounds[0]+p[0]<1 and bounds[2]+p[0]>0
             and bounds[1]+p[1]<1 and bounds[3]+p[1]>0}
    return len(visible)>=2

def _optical(identity,facts,graph,rid):
    local=facts.regions[rid].get('finish',{})
    if identity=='highlight-bloom':
        glow=local.get('glow',facts.tone.get('glow'))
        if glow==0:return False
        if glow is not None and glow>0 and _emitting(facts,rid):return True
    if identity=='halation' and facts.constraints.get('halation')=='none':return False
    origin={'highlight-bloom':'diffusion','halation':'film-base','lens-ghost':'lens-reflection',
            'diffraction-star':'aperture'}[identity]
    for s in local.get('spread',[]):
        if s['origin']!=origin or s.get('weight')==0 or not _source_positive(facts,graph,s['source']):continue
        if identity=='lens-ghost':
            if any(any(p) for p in s.get('offsets',[])) and _spread_reaches(facts,graph,rid,s,identity):return True
        elif identity=='diffraction-star':
            if ('radius' in s and len({v%180 for v in s.get('rays_deg',[])})>=2
                    and _spread_reaches(facts,graph,rid,s,identity)):return True
        elif 'radius' in s and _spread_reaches(facts,graph,rid,s,identity):return True
    return False


def _covered_after(layers,index,exclude=None):
    # Only a bound on possible opaque occlusion; no inferred mask geometry.
    return sum(l['opaque'] for l in layers if l['index']>index and l['index']!=exclude)


def _visible_layers(facts,rid,stack):
    """Track exact declared coverage and conservative overlap bounds, not pixels."""
    active=[];reveals=[]
    for i,layer in enumerate(stack):
        coverage=Fraction(layer['coverage']);opacity=layer['opacity']
        if coverage==0 or opacity==0:continue
        source=layer['source']
        if layer['operation']!='remove':
            active.append({**layer,'index':i,'coverage':coverage,'opaque':coverage if opacity==1 else 0})
            continue
        idx=next((j for j in range(len(active)-1,-1,-1) if active[j]['source']==source),None)
        if idx is None or not _path_hits(facts,rid,layer.get('path',[])):continue
        prior=active[idx];removed=prior['coverage']*coverage
        # A complete erased layer leaves no local scratch pattern.
        if coverage<1:
            for lower in active[:idx]:
                if lower['source']==source:continue
                intervening=sum(l['opaque'] for l in active[:idx] if l['index']>lower['index'])
                amount=lower['coverage']+removed-1-intervening
                if amount>0:reveals.append((i,prior['index'],amount))
        prior['opaque']=min(prior['opaque'],prior['coverage']-removed)
        if opacity==1:prior['coverage']-=removed
        if prior['coverage']==0:active.pop(idx)
    reveal=any(amount>_covered_after(active,i) and any(l['index']==upper and
               l['coverage']>_covered_after(active,upper) for l in active) for i,upper,amount in reveals)
    return active,reveal


def _guaranteed_overlap(after,lower,upper):
    # Inclusion-exclusion lower bound in the common receiving area; lack
    # of explicit overlap does not become a fabricated shared mask.
    return lower['coverage']+upper['coverage']-1>after[lower['index']]-upper['opaque']

def _screen_difference(a,b):
    if not a or not b or a.get('coverage') in (0,1) or b.get('coverage') in (0,1):return False
    if a['kind']!=b['kind']:return False # different basis lacks a comparable screen direction
    if a['period']!=b['period']:return True
    modulus=90 if a['kind']=='grid' else 180
    return ('angle_deg' in a and 'angle_deg' in b
            and a['angle_deg']%modulus!=b['angle_deg']%modulus)


def _layer_mechanism(identity,facts,graph,rid):
    visible,reveal=_visible_layers(facts,rid,facts.regions[rid].get('finish',{}).get('layer_stack',[]))
    if identity=='sgraffito':return reveal
    after={};covered=0
    for layer in reversed(visible):
        after[layer['index']]=covered;covered+=layer['opaque']
    if identity=='frottage':
        from .visual_precision import surface_supports
        return any(l['operation']=='transfer' and l['source']!=rid and l['coverage']>after[l['index']]
                   and surface_supports(facts.regions[l['source']].get('surface',{}),'texture_surface')
                   for l in visible)
    for index,upper in enumerate(visible):
        u=upper['source'];opacity=upper['opacity']
        for lower in visible[:index]:
            b=lower['source']
            if b==u or not _guaranteed_overlap(after,lower,upper):continue
            if identity=='image-overlay' and upper['operation']=='over' and opacity<1:return True
            if identity=='glazing' and upper['operation']=='transmit' and opacity<1:return True
            if identity=='scumbling' and upper['operation']=='deposit' and (opacity<1 or upper['coverage']<1):
                a_val,b_val=_target_value(facts,graph,u),_target_value(facts,graph,b)
                if a_val is not None and b_val is not None and a_val>b_val:return True
            if identity=='moire' and upper['operation']=='over' and opacity<1:
                a_mark=facts.regions[u].get('finish',{}).get('mark')
                b_mark=facts.regions[b].get('finish',{}).get('mark')
                if (_screen_difference(a_mark,b_mark) and _mark_fits(facts,graph,u,a_mark)
                        and _mark_fits(facts,graph,b,b_mark) and _mark_fits(facts,graph,rid,a_mark)
                        and _mark_fits(facts,graph,rid,b_mark)):return True
    return False


def _author_box(facts,rid):
    region=facts.regions[rid]
    return region.get('box',facts.constraints.get('primary_box') if region['role']=='primary' else None)


def _author_anchor(facts,rid):
    region=facts.regions[rid]
    return region.get('anchor',facts.constraints.get('anchor') if region['role']=='primary' else None)


def _mark_fits(facts,graph,rid,mark):
    box=_author_box(facts,rid)
    # Retain explicitly tiny extents: endpoint addition can round them away.
    # A tolerated author boundary is not extra visible canvas support.
    aspect=graph['geometry']['canvas_aspect']
    if box is None:width,height=1,1/aspect
    else:
        width,height=(max(0,min(box[i+2]+min(0,box[i]),1-max(0,box[i]))) for i in (0,1))
        height/=aspect
    angle=mark.get('angle_deg',facts.regions[rid].get('finish',{}).get('stroke_angle_deg'))
    if mark['kind']=='line' and angle is not None:
        x,y=_direction(angle)
        # Repetition must fit transverse to the actual line direction.
        span=(abs(y)*width if y else 0)+(abs(x)*height if x else 0)
    else:span=max(width,height)
    return mark['period']<span


def finish_evidence(identity,facts,graph,row):
    ids,_,_=scope_slice(facts,row)
    frame=row['scope']['kind']=='frame'
    local=[(rid,r.get('finish',{})) for rid,r in facts.regions.items() if rid in ids]
    if identity=='vignette':
        f=facts.tone.get('falloff')
        return frame and f is not None and f['center_gain']!=f['edge_gain']
    if identity in ('highlight-bloom','halation','lens-ghost','diffraction-star'):
        return any(_optical(identity,facts,graph,rid) for rid,_ in local)
    if identity=='channel-displacement':
        maps=[(f.get('channel_offsets',{}),_bounds(facts,rid,point=False)) for rid,f in local]
        if frame:maps.append((facts.tone.get('channel_offsets',{}),(0,0,1,1)))
        return any(_channel_visible(offsets,box) for offsets,box in maps)
    if identity=='posterize':
        maps=[_effective_curve(f,facts.tone) for _,f in local if 'curve' in f or 'curve_mode' in f]
        if frame:maps.append(_effective_curve({},facts.tone))
        return any(mode=='step' and len({y for x,y in curve or []})>=2 for curve,mode in maps)
    if identity in ('screen-tone','hatching','pixel-grid'):
        kind={'screen-tone':'dot','hatching':'line','pixel-grid':'grid'}[identity]
        for unit in micro_units(facts,graph,row,(kind,)):
            rid=unit['region'];mark=unit['mark'];f=facts.regions[rid]['finish']
            if identity=='pixel-grid':return True
            if mark['coverage']==1 or _target_value(facts,graph,rid) is None:continue
            if identity=='screen-tone':return True
            if ('angle_deg' in mark or 'stroke_angle_deg' in f) and f.get('line_weight')!=0:return True
        return False
    if identity in ('image-overlay','glazing','scumbling','sgraffito','frottage','moire'):
        return any(_layer_mechanism(identity,facts,graph,rid) for rid,_ in local)
    return None


def _pulse(value):
    return _object(value,{'time_s','weight'},
                   {'time_s':_nonnegative,'weight':_unit,'light':_identifier})


def _sampling(value):
    if not _object(value,set(),{'continuous_weight':lambda v:_unit(v) or _list_of(v,_unit,2),'pulses':lambda v:_list_of(v,_pulse)}):return False
    return all(a['time_s']<=b['time_s'] for a,b in zip(value.get('pulses',[]),value.get('pulses',[])[1:]))


def _transform(value):
    return _object(value,{'center'},{
        'center':lambda v:vector(v,2),'scales':lambda v:_list_of(v,_positive,2),
        'angles_deg':lambda v:_list_of(v,number,2)})


def _scan(value):
    return _object(value,{'axis','span_s'},{
        'axis':lambda v:v in ('x','y'),'span_s':_nonnegative,'reverse':lambda v:type(v) is bool})


def _glyph(value):
    if not _object(value,{'operation','path'},{
        'operation':lambda v:v in ('stroke','stretch'),'path':_path,
        'width':_positive,'scale':lambda v:vector(v,2) and all(x>0 for x in v)}):return False
    return ('width' in value if value['operation']=='stroke' else 'scale' in value)


MOTION_SCHEMAS={'exposure_sampling':_sampling,'image_transform':_transform,'row_scan':_scan,
                'motion_glyphs':lambda v:_list_of(v,_glyph)}


def _pulse_applies(rid,pulse,illumination):
    if 'light' not in pulse:return True # explicitly sampled image phase; not proof of physical flash
    return any(e['source']==pulse['light'] and _positive_effect(e) for e in illumination[rid])


def _tracks_at(motion,exposure,time):
    from .visual_precision import exposure_tracks
    track=exposure_tracks(motion,{**exposure,'duration_s':float(time)},complete=False)
    return tuple(p[-1] for p in track) if track is not None else None


def _continuous_windows(exposure):
    duration=exposure.get('duration_s')
    if duration is None:return []
    span=Fraction(duration)
    weight=exposure.get('sampling',{}).get('continuous_weight',0 if 'sampling' in exposure else 1)
    if not isinstance(weight,list):return [(Fraction(0),span)] if weight>0 else []
    windows=[];n=len(weight)-1
    for i,(a,b) in enumerate(zip(weight,weight[1:])):
        if a==0 and b==0:continue
        lo,hi=span*i/n,span*(i+1)/n
        if windows and windows[-1][1]==lo:windows[-1]=(windows[-1][0],hi)
        else:windows.append((lo,hi))
    return windows


def _window_times(motion,exposure,start,end):
    times={start,end};interval=Fraction(motion['interval_s'])
    for path in (motion['path'],exposure.get('camera_path',[])):
        if path:
            times.update(t for i in range(1,len(path)-1)
                         if start<(t:=interval*i/(len(path)-1))<end)
    return sorted(times)


def continuous_track_windows(motion,exposure):
    from .visual_precision import exposure_tracks
    full=exposure_tracks(motion,exposure)
    if full is None:return None
    if 'sampling' not in exposure:return [full]
    out=[]
    for lo,hi in _continuous_windows(exposure):
        rows=[_tracks_at(motion,exposure,t) for t in _window_times(motion,exposure,lo,hi)]
        if all(r is not None for r in rows):out.append(tuple([row[i] for row in rows] for i in range(3)))
    return out


def continuous_motion_witness(facts,rid):
    from .visual_precision import track_moves
    tracks=continuous_track_windows(facts.regions[rid].get('motion',{}),facts.exposure)
    return tracks is not None and any(track_moves(track[2]) for track in tracks)


def motion_summary(facts,rid,aspect,tracks,illumination):
    """Known geometric exposure track and only positive explicitly sampled phases."""
    from .visual_precision import track_length
    if tracks is None:return {}
    motion=facts.regions[rid].get('motion',{});exposure=facts.exposure
    duration=exposure['duration_s']
    out={'exposure_path_length_frame_widths':track_length(tracks[2],aspect)}
    if 'sampling' in exposure:
        samples=[]
        for p in exposure['sampling'].get('pulses',[]):
            if p['time_s']>duration or p['weight']==0 or not _pulse_applies(rid,p,illumination):continue
            track=_tracks_at(motion,exposure,p['time_s'])
            if track is not None:samples.append({**p,'relative_offset':track[2]})
        out['exposure_samples']=samples
    scan=exposure.get('scan');box=_author_box(facts,rid)
    if scan and box and 0<scan['span_s']<=duration:
        axis=0 if scan['axis']=='x' else 1
        # A tolerated author-box boundary does not extend physical exposure.
        # Clip position BEFORE multiplication, preserving the original box.
        points=tuple(max(0,min(1,x)) for x in (box[axis],box[axis]+box[axis+2]))
        if scan.get('reverse'):points=tuple(1-x for x in reversed(points))
        span=Fraction(scan['span_s']);start,end=(Fraction(x)*span for x in points)
        times=set()
        for lo,hi in _continuous_windows(exposure):
            a,b=max(lo,start),min(hi,end)
            if a<b:times.update(_window_times(motion,exposure,a,b))
        samples=[]
        for t in sorted(times):
            track=_tracks_at(motion,exposure,t)
            if track is not None:samples.append({'time_s':float(t),'relative_offset':track[2]})
        out['scan_samples']=samples
    return out


def _active_segments(times,windows):
    idx=0
    for a,b in zip(times,times[1:]):
        while idx<len(windows) and windows[idx][1]<=a:idx+=1
        if idx<len(windows) and windows[idx][0]<b:yield a,b


def _transform_changes(facts,rid,key):
    """Piecewise-linear exposure-time scale/angle changes, not pixel warp.

    Local and shared projected angle tracks combine on the same time base.
    Pure full-turn paths are not reduced to equivalent endpoint angles.
    """
    exposure=facts.exposure;duration=exposure.get('duration_s')
    if duration is None:return False
    region=facts.regions[rid];motion=region.get('motion',{})
    tracks=[]
    for container in (exposure,motion):
        transform=container.get('transform',{})
        if key not in transform:continue
        interval=container.get('interval_s')
        if interval is None or duration>interval:return False
        tracks.append((transform['center'],interval,transform[key]))
    if not tracks:return False
    if len({t[1] for t in tracks})!=1:return False
    interval=Fraction(tracks[0][1]);limit=Fraction(duration)/interval
    windows=[(a/interval,b/interval) for a,b in _continuous_windows(exposure)]
    if not windows:return False
    box=_author_box(facts,rid);anchor=_author_anchor(facts,rid)
    if box is None and (anchor is None or len({tuple(t[0]) for t in tracks})!=1 or anchor==tracks[0][0]):
        return False
    series=[t[2] for t in tracks]
    if key=='scales':
        # On a segment positive linear factors have a constant product
        # exactly when each factor is constant; opposing endpoint scales
        # alone cannot erase intermediate magnification.
        for v in series:
            n=len(v)-1
            # The last sampled segment may be only partly exposed.
            times=sorted({limit,*[Fraction(i,n) for i in range(n+1) if Fraction(i,n)<limit]})
            if any(v[min(int(a*n),n-1)]!=v[min(int(a*n),n-1)+1]
                   for a,b in _active_segments(times,windows)):return True
        return False
    # Add angle paths exactly over the merged knots, avoiding arbitrary
    # degree thresholds and overflow when legitimate authored values are large.
    def value(v,t):
        x=t*(len(v)-1);j=min(int(x),len(v)-2);u=x-j
        return (1-u)*Fraction(v[j])+u*Fraction(v[j+1])
    times={Fraction(0),limit}
    for v in series:
        times.update(t for i in range(1,len(v)-1) if (t:=Fraction(i,len(v)-1))<limit)
    return any(sum(value(v,a) for v in series)!=sum(value(v,b) for v in series)
               for a,b in _active_segments(sorted(times),windows))


def motion_evidence(identity,facts,graph,row):
    ids,_,_=scope_slice(facts,row)
    precision=graph['precision']['motion']
    if identity in ('flash-drag','stroboscopic','scan-time'):
        for rid in ids:
            local=precision[rid]
            if identity=='flash-drag':
                if local.get('exposure_samples') and continuous_motion_witness(facts,rid):return True
            else:
                key='exposure_samples' if identity=='stroboscopic' else 'scan_samples'
                if len({tuple(p['relative_offset']) for p in local.get(key,[]) if p['relative_offset'] is not None})>=2:return True
        return False
    if identity in ('zoom-burst','rotation-blur'):
        key='scales' if identity=='zoom-burst' else 'angles_deg'
        return any(_transform_changes(facts,rid,key) for rid in ids)
    if identity in ('motion-lines','smear-drawing'):
        for rid in ids:
            for glyph in facts.regions[rid].get('motion',{}).get('glyphs',[]):
                path=glyph['path']
                if all(p==path[0] for p in path[1:]):continue
                if identity=='motion-lines' and glyph['operation']=='stroke':return True
                if identity=='smear-drawing' and glyph['operation']=='stretch':
                    along,across=glyph['scale']
                    if along>1 and along>across:return True
        return False
    return None
