"""Authored image-plane marks and temporal mechanisms, never pixel measures."""
from __future__ import annotations

from fractions import Fraction
import math

from .design_geometry import number, vector, issue
from .color_math import palette_groups
from .relation_scope import scope_slice
from .light_surface_mechanisms import _positive as _positive_effect
from .perceptual_geometry import (_q, _domain, _segments, _inside_contour, _ray_hits,
                                  _vector, _vdot, _gap_through, _area2, closed_contour, shared_contour_segments)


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
        'source':_reference,'origin':lambda v:v in ('diffusion','film-base','lens-reflection','aperture','pigment-flow'),
        'weight':_unit,'radius':_positive,'offsets':lambda v:_list_of(v,lambda p:vector(p,2),1),
        'rays_deg':lambda v:_list_of(v,number,2)})


def _layer(value):
    return _object(value,{'source','operation','opacity','coverage'},{
        'source':_identifier,'operation':lambda v:v in ('over','transmit','deposit','remove','transfer'),
        'opacity':_unit,'coverage':_unit,'path':_path,'relief_height_frame_widths':_nonnegative})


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
    # A genuine interior interval or a shared edge is visible; one touching
    # point is not a deposited/removed stroke. Reuse the authored contour.
    domain=_domain(rid,facts,closed=True) or list(map(_q,((0,0),(1,0),(1,1),(0,1),(0,0))))
    points=list(map(_q,path))
    return (any(_gap_through(a,b,domain) for a,b in _segments(points)) or
            bool(shared_contour_segments(points,domain)))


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


def effective_channel_offsets(facts,rid):
    """The explicit local map replaces the global map as one target."""
    return facts.regions[rid].get('finish',{}).get('channel_offsets',facts.tone.get('channel_offsets',{}))


def visible_channel_positions(facts,rid,offsets,*,allow_unknown=False):
    """Known support of declared offsets in the frame; no inferred pixels."""
    if rid is None:bounds=(0,0,1,1)
    elif _author_box(facts,rid) is not None:bounds=_bounds(facts,rid)
    elif (contour:=facts.regions[rid].get('contour')):
        xs,ys=zip(*contour);bounds=(min(xs),min(ys),max(xs),max(ys))
    elif _author_anchor(facts,rid) is not None:bounds=_bounds(facts,rid)
    elif allow_unknown:bounds=(0,0,1,1)
    else:return set()
    return {tuple(p) for p in offsets.values()
            if bounds[0]+p[0]<1 and bounds[2]+p[0]>0
            and bounds[1]+p[1]<1 and bounds[3]+p[1]>0}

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
        coverage=Fraction(str(layer['coverage']));opacity=layer['opacity']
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


def _opaque_suffix(layers):
    after={};covered=0
    for layer in reversed(layers):
        after[layer['index']]=covered;covered+=layer['opaque']
    return after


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
    after=_opaque_suffix(visible)
    if identity=='impasto':
        local=facts.regions[rid].get('finish',{})
        stroke=local.get('stroke') in ('fine','visible','broad') and 'stroke_angle_deg' in local
        return any(l['operation']=='deposit' and l.get('relief_height_frame_widths',0)>0
                   and l['coverage']>after[l['index']]
                   and (_path_hits(facts,rid,l['path']) if 'path' in l else stroke) for l in visible)
    if identity=='limited-print':
        plates=[l for l in visible if l['coverage']>after[l['index']] and _source_color(facts,l['source']) is not None]
        return len({_source_color(facts,l['source']) for l in plates})>=2 and any(l['operation']=='deposit' for l in plates)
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
                a_mark=_effective_mark(facts,u)
                b_mark=_effective_mark(facts,b)
                if (_screen_difference(a_mark,b_mark) and _mark_fits(facts,graph,u,a_mark)
                        and _mark_fits(facts,graph,b,b_mark) and _mark_fits(facts,graph,rid,a_mark)
                        and _mark_fits(facts,graph,rid,b_mark)
                        and _screen_beat_visible(facts,graph,rid,a_mark,b_mark,u,b)):return True
    return False


def _author_box(facts,rid):
    region=facts.regions[rid]
    return region.get('box',facts.constraints.get('primary_box') if region['role']=='primary' else None)


def _author_anchor(facts,rid):
    region=facts.regions[rid]
    return region.get('anchor',facts.constraints.get('anchor') if region['role']=='primary' else None)


def _image_extent(facts,rid):
    box=_author_box(facts,rid)
    if box is None:return (1,1)
    # Preserve explicit tiny widths; do not infer a larger viewport from
    # an author-box tolerance near the frame boundary.
    return tuple(max(0,min(box[i+2]+min(0,box[i]),1-max(0,box[i]))) for i in (0,1))


def _mark_angle(facts,rid,mark):
    return mark.get('angle_deg',facts.regions[rid].get('finish',{}).get('stroke_angle_deg'))


def _mark_fits(facts,graph,rid,mark):
    width,height=_image_extent(facts,rid)
    height/=graph['geometry']['canvas_aspect']
    angle=_mark_angle(facts,rid,mark)
    if mark['kind']=='line' and angle is not None:
        x,y=_direction(angle)
        span=(abs(y)*width if y else 0)+(abs(x)*height if x else 0)
    else:span=max(width,height)
    return mark['period']<span


def _line_beat_fits(facts,graph,rid,a,b,angle_a,angle_b):
    """First-order difference frequency in actual frame-width coordinates.

    Exact aligned ratios avoid losing tiny positive period differences.
    A full reference modulation must fit the receiving domain; partial
    artistic interference remains possible, not invalid.
    """
    width,height=(Fraction(x) for x in _image_extent(facts,rid))
    height/=Fraction(graph['geometry']['canvas_aspect'])
    aa=math.remainder(angle_a,180);bb=math.remainder(angle_b,180)
    p,q=Fraction(a['period']),Fraction(b['period'])
    x,y=_direction(aa)
    if aa==bb or abs(aa-bb)==180:
        cycles=abs(1/p-1/q)*(abs(Fraction(y))*width+abs(Fraction(x))*height)
        return cycles>=1
    j,k=_direction(bb)
    # The signs of reciprocal directions describe the same grating.
    if x*j+y*k<0:j,k=-j,-k
    # Scale by the shorter period before comparing frequencies; neither
    # raw reciprocal magnitude nor a huge beat period is needed.
    short=min(p,q)
    dx=-Fraction(y)*(short/p)+Fraction(k)*(short/q)
    dy=Fraction(x)*(short/p)-Fraction(j)*(short/q)
    return abs(dx)*width+abs(dy)*height>=short


def _effective_mark(facts,rid):
    mark=facts.regions[rid].get('finish',{}).get('mark')
    if mark is None:return None
    angle=_mark_angle(facts,rid,mark)
    return {**mark,'angle_deg':angle} if angle is not None else mark


def _screen_beat_visible(facts,graph,rid,a,b,source_a,source_b):
    aa=_mark_angle(facts,source_a,a);bb=_mark_angle(facts,source_b,b)
    if aa is None or bb is None:return False
    aa,bb=math.remainder(aa,180),math.remainder(bb,180)
    if a['kind']=='grid':
        # Match nearest orthogonal reciprocal axes. Dot screens expose only
        # their declared reference axis, not an inferred full lattice.
        bb=aa+math.remainder(bb-aa,90)
        return any(_line_beat_fits(facts,graph,rid,a,b,aa+d,bb+d) for d in (0,90))
    return _line_beat_fits(facts,graph,rid,a,b,aa,bb)


def _source_color(facts,rid):
    c=facts.regions[rid].get('color',{}).get('hex')
    return c.upper() if c is not None else None


def _comparable_pigment(facts,base,pigment):
    b,p=_source_color(facts,base),_source_color(facts,pigment)
    if b is not None and p is not None:return b!=p
    bv=facts.regions[base].get('finish',{}).get('input_value')
    pv=facts.regions[pigment].get('finish',{}).get('input_value')
    return bv is not None and pv is not None and bv!=pv


def _wash_loads(facts,rid):
    """Nominal applied pigment fractions from explicit shared substrate/source.
    No physical pigment concentration or final RGB simulation is inferred.
    """
    stack=facts.regions[rid].get('finish',{}).get('layer_stack',[])
    active,_=_visible_layers(facts,rid,stack)
    after=_opaque_suffix(active);by_index={l['index']:l for l in active};rows={}
    for i,raw in enumerate(stack):
        if raw['operation'] not in ('transmit','deposit'):continue
        pigment=raw['source'];paint=by_index.get(i)
        base=next((l for l in reversed(active) if l['index']<i and l['source']!=pigment),None)
        if base is None or not _comparable_pigment(facts,base['source'],pigment):continue
        if paint is not None:
            if paint['coverage']<=after[i] or not _guaranteed_overlap(after,base,paint):continue
            load=paint['coverage']*Fraction(str(paint['opacity']))
        elif (raw['coverage']==0 or raw['opacity']==0) and base['coverage']>after[base['index']] and not any(
                l['source']==pigment for l in active):
            load=Fraction(0) # an explicitly reserved substrate, not missing data
        else:continue
        key=(base['source'],pigment)
        rows.setdefault(key,[]).append(load)
    # Multiple applications of the same pair have no single known local
    # load without their overlap masks; do not invent a blend.
    return {k:v[0] for k,v in rows.items() if len(v)==1}


def _scoped_groups(facts,row,ids,*,children=False):
    kind=row['scope']['kind']
    members=set(ids)
    if children and kind=='region':
        members={rid for rid,r in facts.regions.items() if r.get('parent') in ids}
    groups={}
    for rid in members:
        groups.setdefault(facts.regions[rid].get('parent'),[]).append(rid)
    return groups


def _wash_witness(facts,row,ids):
    groups=_scoped_groups(facts,row,ids,children=True)
    for group in groups.values():
        loads={}
        for rid in group:
            for key,value in _wash_loads(facts,rid).items():
                loads.setdefault(key,set()).add(value)
        if any(len(v)>=2 and max(v)>0 for v in loads.values()):return True
    return False


def _key_area(facts,graph,row,ids,identity):
    kind=row['scope']['kind']
    groups=_scoped_groups(facts,row,ids,children=True)
    if kind=='frame':groups={None:groups.get(None,[])}
    if kind=='regions' and len(groups)!=1:return False
    for parent,members in groups.items():
        if len(members)<2:continue
        colors=palette_groups(facts.regions,graph['palette'],members).get(parent,{})
        values=[];known_area=Fraction(0);unknown_area=False
        for rid in members:
            r=facts.regions[rid];area=r.get('color',{}).get('area')
            if area==0:continue
            if area is None:
                unknown_area=True;continue
            weight=Fraction(str(area));known_area+=weight
            val=colors.get(rid,{}).get('target_relative_luminance')
            if val is None:val=graph['precision']['finish']['regions'][rid].get('tone_curve_sample')
            if val is not None:values.append((Fraction(val),weight))
        if len({v for v,w in values})<2:continue
        lo=min(v for v,w in values);hi=max(v for v,w in values)
        pivot=(lo+hi)/2
        selected=sum(w for v,w in values if (v<pivot if identity=='low-key' else v>pivot))
        domain=known_area if kind=='regions' and not unknown_area else 1
        # The compared range is relative to known author's bands. Unknown
        # area is not assigned; known majority must withstand the entire
        # unallocated part of a full frame/parent domain.
        if selected*2>domain:return True
    return False


def _linework(facts,row,ids):
    if row['scope']['kind']=='region' or len(facts.regions)==1:
        return any(facts.regions[rid].get('finish',{}).get('line_weight',0)>0 for rid in ids)
    for members in _scoped_groups(facts,row,ids).values():
        weights={f['line_weight'] for rid in members if 'line_weight' in (f:=facts.regions[rid].get('finish',{}))}
        if len(weights)>=2 and max(weights)>0:return True
    return False


def _grain_witness(facts,row,ids):
    if facts.constraints.get('grain')=='none':return False
    global_strength=facts.tone.get('grain')
    strengths=[facts.regions[rid].get('finish',{}).get('grain',global_strength or 0) for rid in ids]
    if row['scope']['kind']=='frame':
        return any(v>0 for v in strengths) if ids else bool(global_strength and global_strength>0)
    return bool(strengths) and all(v>0 for v in strengths)


def _compression(curve,mode):
    if not curve or mode!='linear' or len(curve)<3:return False
    # Decimal authored knots avoid introducing an artistic slope change
    # solely from binary representation of an otherwise linear decimal map.
    slopes=[(Fraction(str(y))-Fraction(str(v)))/(Fraction(str(x))-Fraction(str(u)))
            for (u,v),(x,y) in zip(curve,curve[1:])]
    if any(s<0 for s in slopes):return False
    return slopes[0]<max(slopes[1:]) or slopes[-1]<max(slopes[:-1])


def _frame_covered(facts,ids):
    """Known root allocation or exact authored rectangular frame union."""
    area=Fraction(0);boxes=[]
    for rid in ids:
        r=facts.regions[rid]
        if r.get('parent') is not None:continue
        a=r.get('color',{}).get('area');target=None if a is None else Fraction(str(a))
        box=_author_box(facts,rid);capacity=None
        if box is not None:
            x,y,w,h=_q(box)
            left,top,right,bottom=max(0,x),max(0,y),min(1,x+w),min(1,y+h)
            capacity=(right-left)*(bottom-top)
            if 'contour' not in r and (target is None or target>=capacity):
                boxes.append((left,top,right,bottom))
        contour=r.get('contour',[])
        if closed_contour(contour):
            measured=abs(_area2(list(map(_q,contour))))/2
            capacity=measured if capacity is None else min(capacity,measured)
        if target is not None and (capacity is None or target<=capacity):area+=target
    if area>=1:return True # same-root target areas are mutually exclusive
    # Box union, not the sum of possibly overlapping bounds.
    columns=sorted({0,1,*[x for b in boxes for x in (b[0],b[2])]})
    for left,right in zip(columns,columns[1:]):
        covered=0
        for bottom,top in sorted((y,t) for x,y,z,t in boxes if x<=left and z>=right):
            if bottom>covered:break
            covered=max(covered,top)
            if covered>=1:break
        if covered<1:return False
    return True

def _effective_maps(facts,local,frame):
    active=[(rid,f) for rid,f in local if facts.regions[rid].get('color',{}).get('area')!=0]
    for _,f in active:yield _effective_curve(f,facts.tone)
    if frame and not _frame_covered(facts,{rid for rid,f in active}):
        yield _effective_curve({},facts.tone)


def _flat_fill(facts,rid):
    region=facts.regions[rid];local=region.get('finish',{})
    curve=local.get('curve');area=region.get('color',{}).get('area')
    c=facts.constraints
    gray=c.get('color_mode')=='achromatic' or c.get('color_relationship')=='achromatic' or c.get('saturation')==0
    return (curve is not None and len({y for x,y in curve})==1 and area!=0
            and (_author_box(facts,rid) is not None or area is not None and area>0)
            and (_source_color(facts,rid) is not None or gray))


def _image_domain(facts,rid,aspect):
    domain=_domain(rid,facts)
    if not domain:
        anchor=_author_anchor(facts,rid)
        if anchor is None:return []
        domain=[_q(anchor)]
    return [(x,y/aspect) for x,y in domain]


def _point_segment_distance2(p,a,b):
    d=_vector(a,b);v=_vector(a,p);length2=_vdot(d,d)
    if length2:
        t=max(0,min(1,_vdot(v,d)/length2))
        v=tuple(v[i]-t*d[i] for i in (0,1))
    return _vdot(v,v)


def _radial_reach(source,receiver,radius):
    """Strictly positive radial reach, not merely a tangent bounding box."""
    if any(_inside_contour(receiver,p) for p in source) or any(_inside_contour(source,p) for p in receiver):return True
    src=_segments(source) or [(source[0],source[0])]
    dst=_segments(receiver) or [(receiver[0],receiver[0])]
    limit=radius*radius
    for a,b in src:
        if a!=b and any(0<=t<=1 for t in _ray_hits(a,_vector(a,b),receiver)):return True
        for c,d in dst:
            if min(_point_segment_distance2(a,c,d),_point_segment_distance2(b,c,d),
                   _point_segment_distance2(c,a,b),_point_segment_distance2(d,a,b))<limit:return True
    return False


def _pigment_bleed(facts,graph,rid):
    aspect=Fraction(str(graph['geometry']['canvas_aspect']))
    receiver=_image_domain(facts,rid,aspect)
    if not receiver or facts.regions[rid].get('color',{}).get('area')==0:return False
    for s in facts.regions[rid].get('finish',{}).get('spread',[]):
        if s['origin']!='pigment-flow' or s.get('weight')==0 or 'radius' not in s or 'region' not in s['source']:continue
        source=s['source']['region'];r=facts.regions[source]
        if source==rid:continue
        domain=_image_domain(facts,source,aspect)
        if not domain:continue
        color=_source_color(facts,source);value=r.get('finish',{}).get('input_value')
        if color is None and value is None:continue
        if _radial_reach(domain,receiver,Fraction(str(s['radius']))):return True
    return False


def finish_evidence(identity,facts,graph,row):
    ids,_,_=scope_slice(facts,row)
    frame=row['scope']['kind']=='frame'
    local=[(rid,r.get('finish',{})) for rid,r in facts.regions.items() if rid in ids]
    if identity in ('low-key','high-key'):return _key_area(facts,graph,row,ids,identity)
    if identity=='film-grain':return _grain_witness(facts,row,ids)
    if identity=='linework':return _linework(facts,row,ids)
    if identity=='ink-wash':return _wash_witness(facts,row,ids)
    if identity=='flat-fill':return any(_flat_fill(facts,rid) for rid,_ in local)
    if identity=='pigment-bleed':return any(_pigment_bleed(facts,graph,rid) for rid,_ in local)
    if identity=='tone-compression':
        return any(_compression(curve,mode) for curve,mode in _effective_maps(facts,local,frame))
    if identity=='vignette':
        f=facts.tone.get('falloff')
        return frame and f is not None and f['center_gain']!=f['edge_gain']
    if identity in ('highlight-bloom','halation','lens-ghost','diffraction-star'):
        return any(_optical(identity,facts,graph,rid) for rid,_ in local)
    if identity=='channel-displacement':
        explicit={rid for rid,f in local if 'channel_offsets' in f}
        candidates=explicit if frame else ids
        for rid in candidates:
            offsets=effective_channel_offsets(facts,rid)
            if len(visible_channel_positions(facts,rid,offsets,allow_unknown=rid in explicit))>=2:return True
        return frame and not _frame_covered(facts,explicit) and len(
            visible_channel_positions(facts,None,facts.tone.get('channel_offsets',{})))>=2
    if identity=='posterize':
        return any(mode=='step' and len({y for x,y in curve or []})>=2 for curve,mode in _effective_maps(facts,local,frame))
    if identity in ('screen-tone','hatching','pixel-grid'):
        kind={'screen-tone':'dot','hatching':'line','pixel-grid':'grid'}[identity]
        for unit in micro_units(facts,graph,row,(kind,)):
            rid=unit['region'];mark=unit['mark'];f=facts.regions[rid]['finish']
            if identity=='pixel-grid':return True
            if mark['coverage']==1 or _target_value(facts,graph,rid) is None:continue
            if identity=='screen-tone':return True
            if ('angle_deg' in mark or 'stroke_angle_deg' in f) and f.get('line_weight')!=0:return True
        return False
    if identity in ('image-overlay','glazing','scumbling','sgraffito','frottage','moire','impasto','limited-print'):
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


def _authored_motion(path):
    return bool(path) and any(p!=path[0] for p in path[1:])


def _freeze_witness(facts,graph,rid,stroboscopic):
    from .visual_precision import track_moves
    motion=facts.regions[rid].get('motion',{})
    if motion.get('blur',0)>0 or not (_authored_motion(motion.get('path')) or
                                     _authored_motion(facts.exposure.get('camera_path'))):
        return False
    windows=continuous_track_windows(motion,facts.exposure)
    if (windows is None or any(track_moves(track[2]) for track in windows)
            or any(_transform_changes(facts,rid,key) for key in ('scales','angles_deg'))):return False
    samples=graph['precision']['motion'][rid].get('exposure_samples',[])
    pulses={tuple(p['relative_offset']) for p in samples}
    positions=pulses|{tuple(t[2][0]) for t in windows}
    # A single freeze is one actual relative phase. An explicitly selected
    # strobe can instead preserve multiple individually crisp pulse phases.
    return len(positions)==1 or (stroboscopic and len(pulses)>=2)


def _trace_witness(facts,rid):
    motion=facts.regions[rid].get('motion',{})
    trail=motion.get('trail')
    if trail is not None and trail!='continuous':return False
    return (trail=='continuous' or _emitting(facts,rid)) and continuous_motion_witness(facts,rid)


def _ancestor(regions,ancestor,rid):
    while 'parent' in regions[rid]:
        rid=regions[rid]['parent']
        if rid==ancestor:return True
    return False


def _background(facts,primary,rid):
    if primary==rid or _ancestor(facts.regions,primary,rid) or _ancestor(facts.regions,rid,primary):return False
    a,b=(facts.regions[q] for q in (primary,rid))
    near,far=facts.axis_distances.get(primary),facts.axis_distances.get(rid)
    if near is not None and far is not None:
        if far<near:return False
        if far>near:return True
    levels={'near':0,'mid':1,'far':2}
    la,lb=a.get('layer'),b.get('layer')
    if la is not None and lb is not None:
        if levels[lb]<levels[la]:return False
        if levels[lb]>levels[la]:return True
    # A declared same depth needs another real foreground/background link.
    if near is not None and far is not None or la is not None and lb is not None:
        return any(l['kind']=='occludes' and l.get('coverage')!=0 and
                   l['from']==primary and l['to']==rid for l in facts.links)
    return True # independent authored paths can establish background contrast


def _panning_witness(facts,graph,ids):
    from .visual_precision import track_moves,track_length
    aspect=graph['geometry']['canvas_aspect']
    for primary in ids:
        r=facts.regions[primary]
        if r['role']!='primary':continue
        windows=continuous_track_windows(r.get('motion',{}),facts.exposure)
        if windows is None or not any(track_moves(t[1]) for t in windows):continue
        lengths=[track_length(t[i],aspect) for t in windows for i in (0,2)]
        if any(v is None for v in lengths) or sum(lengths[1::2])>=sum(lengths[::2]):continue
        # Actual background streak cannot be supplied by an attached detail
        # of the moving subject. Unknown background keeps the capture target
        # but does not certify the visual contrast.
        for rid in ids:
            motion=facts.regions[rid].get('motion',{})
            if not _background(facts,primary,rid) or motion.get('blur')==0:continue
            background=continuous_track_windows(motion,facts.exposure)
            if background is None:continue
            residuals=[track_length(t[2],aspect) for t in background]
            if all(v is not None for v in residuals) and sum(residuals)>0 and sum(residuals)>=sum(lengths[1::2]):return True
    return False

def motion_evidence(identity,facts,graph,row,selections=()):
    ids,_,_=scope_slice(facts,row)
    precision=graph['precision']['motion']
    if identity=='freeze':
        strobe={rid for s in selections if s['id']=='stroboscopic' for rid in scope_slice(facts,s)[0]}
        return any(_freeze_witness(facts,graph,rid,rid in strobe) for rid in ids)
    if identity=='directional-blur':
        # Trace decoration is distinct from integration blur: trail=none
        # need not suppress an actual directional smear; explicit blur=0 does.
        return any(facts.regions[rid].get('motion',{}).get('blur')!=0
                   and continuous_motion_witness(facts,rid) for rid in ids)
    if identity=='long-exposure':return any(_trace_witness(facts,rid) for rid in ids)
    if identity=='panning':return _panning_witness(facts,graph,ids)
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
