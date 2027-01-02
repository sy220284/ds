"""Reference projection and focal geometry of explicitly authored optical facts.

These are sparse geometric targets, not a lens renderer or pixel predictions.
All region positions remain in the original camera coordinate system.
"""
from __future__ import annotations

from itertools import combinations
import math
from .design_geometry import number, vector, issue
from .relation_geometry import known_anchors
from .relation_scope import scope_slice

ANGULAR_PROJECTIONS={'cylindrical','equirectangular','panini','fisheye'}
PARALLEL_PROJECTIONS={'orthographic','isometric','oblique'}
NEW_PROJECTIONS={'cylindrical','equirectangular','panini','reverse-perspective'}
FISHEYE_MAPPINGS=('equidistant','equisolid','stereographic','orthographic')
OPTICAL_FIELDS={
    'angular_span_deg':'angular_span','panini_compression':'nonnegative',
    'fisheye_mapping':FISHEYE_MAPPINGS,'radial_coefficients':'radial_coefficients',
    'parallel_extent_m':'positive_pair','oblique_depth_scale':'nonnegative','oblique_angle_deg':'finite',
    'views':'view_map','focus_curvature_per_m':'pair','wavelength_nm':'positive',
    'focus_composite':('stacked',),
}
PROJECTION_FIELDS={'sensor_mm':'positive_pair','focal_mm':'positive','shift_mm':'pair',
    **{k:OPTICAL_FIELDS[k] for k in ('angular_span_deg','panini_compression','fisheye_mapping',
        'radial_coefficients','parallel_extent_m','oblique_depth_scale','oblique_angle_deg')}}
OPTICAL_UNITS={
    'angular_span':'[horizontal,vertical] degrees on central axes; 0<h<=360, 0<v<=180',
    'radial_coefficients':'1–3 finite coefficients in ideal normalized camera-plane coordinates',
    'view_map':'named views with origin_m, forward, up, projection and optional same projection fields; positions relative to base camera',
    'identifier':'nonempty authored ID','nonnegative_pair':'two finite nonnegative numbers',
}
OPTICAL_SEMANTICS={
    'optics.angular_span_deg':'reference projection angular spans through center, not inferred physical sensor FOV',
    'optics.shift_mm':'authored optical-center image offset [right,up] mm; do not infer upright perspective from shift',
    'optics.parallel_extent_m':'reference projection full horizontal and vertical extents',
    'optics.focus_curvature_per_m':'authored quadratic focal-surface sag z+=cx*x²+cy*y², not a real lens aberration model',
    'optics.wavelength_nm':'explicit monochromatic wavelength for ideal circular-aperture diffraction only',
    'optics.focus_composite':'authored focus-stack plan; multiple known source planes and per-region plane assignments, not completed merging',
    'region.space.view_id':'reference to a local authored view; position_m remains base-camera coordinates',
    'region.focus_detail.blur_axes_mm':'authored image-plane blur diameters along two orthogonal axes',
    'region.focus_detail.blur_angle_deg':'first blur axis angle in image-plane right/up coordinates',
    'region.focus_detail.blur_core_halo_mm':'explicit core and halo diameters, not measured light-energy fractions',
    'link.incident_refractive_index':'absolute incident medium IOR for refracts view interface, not a lamp path',
}


def _finite(fn):
    try:
        value=fn()
        return value if number(value) else None
    except (OverflowError,ZeroDivisionError,ValueError):
        return None


def _product_ratio(numerators,denominators=()):
    """Combine finite factors via binary exponents before final rounding."""
    m,e=1.,0
    for value in numerators:
        part,exponent=math.frexp(value);m*=part;e+=exponent
    for value in denominators:
        part,exponent=math.frexp(value);m/=part;e-=exponent
    return math.ldexp(m,e)


def _unit(v):
    if not all(number(x) for x in v):return None
    m=max(abs(x) for x in v)
    if not m:return None
    scaled=[x/m for x in v];d=math.hypot(*scaled)
    return tuple(x/d for x in scaled)


def _sub(a,b):return tuple(x-y for x,y in zip(a,b))
def _dot(a,b):return sum(x*y for x,y in zip(a,b))
def _cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def _cross2(a,b):return a[0]*b[1]-a[1]*b[0]
def _same_direction(a,b):return math.hypot(*_cross(a,b))<=1e-10


def _basis(view):
    forward=_unit(view['forward']);up=_unit(view['up'])
    if forward is None or up is None:return None
    right=_unit(_cross(up,forward))
    if right is None:return None
    return (right,_cross(forward,right),forward)


def special_valid(v,kind,valid):
    """The existing schema validator delegates only new fact shapes here."""
    if kind=='angular_span':return vector(v,2) and 0<v[0]<=360 and 0<v[1]<=180
    if kind=='radial_coefficients':return isinstance(v,list) and 1<=len(v)<=3 and all(number(x) for x in v)
    if kind=='identifier':return isinstance(v,str) and bool(v.strip())
    if kind=='nonnegative_pair':return vector(v,2) and all(x>=0 for x in v)
    if kind=='view_map':
        if not isinstance(v,dict):return False
        required={'origin_m','forward','up','projection'}
        for identity,row in v.items():
            if not (special_valid(identity,'identifier',valid) and isinstance(row,dict)
                    and required<=row.keys()<=required|PROJECTION_FIELDS.keys()
                    and all(vector(row[k],3) for k in ('origin_m','forward','up'))
                    and _basis(row) is not None
                    and isinstance(row['projection'],str) and row['projection'] in ANGULAR_PROJECTIONS|PARALLEL_PROJECTIONS|{'perspective'}
                    and all(valid(row[k],PROJECTION_FIELDS[k]) for k in row.keys()&PROJECTION_FIELDS.keys())):
                return False
        return True
    return False


def inspect_views(facts):
    views=facts.optics.get('views',{})
    result=[]
    for rid,r in facts.regions.items():
        vid=r.get('space',{}).get('view_id')
        if vid is not None and vid not in views:
            result.append(issue('UNKNOWN_OPTICAL_VIEW','relations.regions.'+rid+'.space.view_id','局部观察引用须为已声明的视域。'))
    return result


def _in_view(position,view):
    if not view:return tuple(position)
    delta=_sub(position,view['origin_m'])
    result=tuple(_dot(v,delta) for v in _basis(view))
    return result if all(number(x) for x in result) else None


def _fisheye_domain(mapping,h,v,angle=0):
    limit=max(h,v,angle)
    return not (mapping=='orthographic' and limit>math.pi/2 or
                mapping=='stereographic' and limit>=math.pi)


def camera_goal_witness(identity,role,camera,optic):
    """Convenience poses are expressions, not exact reference-value matches.

    A sparse projection goal is legitimate; an explicit degenerate
    mathematical parameterization cannot confirm the named projection.
    """
    if role=='camera_height':
        allowed={'eye-level':{'eye-level'},'low-angle':{'low','ground'},
                 'high-angle':{'high','overhead'},'overhead':{'high','overhead'}}
        if identity in allowed:return camera.get('height') in allowed[identity]
    if role=='camera_pitch' and identity=='overhead':
        return math.remainder(camera['pitch_deg'],360)==-90
    if role=='camera_yaw' and identity in {'oblique','side-view'}:
        yaw=abs(math.remainder(camera['yaw_deg'],360))
        return yaw==90 if identity=='side-view' else yaw not in (0,90,180)
    if role=='camera_roll' and identity=='dutch':
        return math.remainder(camera['roll_deg'],180)!=0
    if identity=='oblique-projection':return optic.get('oblique_depth_scale')!=0
    if identity=='fisheye':
        span=optic.get('angular_span_deg')
        mapping=optic.get('fisheye_mapping')
        return span is None or mapping is None or _fisheye_domain(mapping,*(math.radians(s/2) for s in span))
    return None


def _angle_projection(model,opt,p):
    span=opt.get('angular_span_deg')
    if span is None:return None
    x,y,z=_unit(p);h,v=(math.radians(s/2) for s in span)
    phi=math.atan2(x,z);theta=math.atan2(y,math.hypot(x,z))
    if model=='cylindrical':
        if span[1]>=180 or math.hypot(x,z)==0:return None
        return phi/h,math.tan(theta)/math.tan(v)
    if model=='equirectangular':return phi/h,theta/v
    if model=='panini':
        d=opt.get('panini_compression')
        if d is None or d<=0 or span[1]>=180 or math.hypot(x,z)==0:return None
        a,b=d+math.cos(phi),d+math.cos(h)
        if a<=0 or b<=0 or math.sin(h)==0 or 1+d*math.cos(h)<=0 or 1+d*math.cos(phi)<=0:return None
        return (math.sin(phi)/math.sin(h))*(b/a),(d+1)/a*math.tan(theta)/math.tan(v)
    if model=='fisheye':
        mapping=opt.get('fisheye_mapping')
        if mapping is None:return None
        radius=math.hypot(x,y);angle=math.atan2(radius,z)
        if not _fisheye_domain(mapping,h,v,angle):return None
        g={'equidistant':lambda a:a,'equisolid':lambda a:2*math.sin(a/2),
           'stereographic':lambda a:2*math.tan(a/2),'orthographic':math.sin}[mapping]
        if radius==0:return (0,0) if z>0 else None
        return (x/radius)*g(angle)/g(h),(y/radius)*g(angle)/g(v)
    return None


def _projection(model,opt,p):
    """Known forward point mapped into a reference coordinate, never cropped."""
    if p is None or not any(p) and model not in PARALLEL_PROJECTIONS:return None
    x,y,z=p;original=None
    try:
        if model in ANGULAR_PROJECTIONS:
            result=_angle_projection(model,opt,p)
            if result is None:return None
            px,py=(.5+result[0]/2,.5-result[1]/2)
        elif model in PARALLEL_PROJECTIONS:
            if (span:=opt.get('parallel_extent_m')) is None:return None
            if model=='oblique':
                scale=opt.get('oblique_depth_scale');angle=opt.get('oblique_angle_deg')
                if scale is None or angle is None:return None
                angle=math.radians(angle%360);x+=z*scale*math.cos(angle);y+=z*scale*math.sin(angle)
            px,py=.5+x/span[0],.5-y/span[1]
        elif model in (None,'perspective'):
            if z<=0 or 'sensor_mm' not in opt or 'focal_mm' not in opt:return None
            sw,sh=opt['sensor_mm'];f=opt['focal_mm'];sx,sy=opt.get('shift_mm',(0,0))
            cx,cy=.5+sx/sw,.5-sy/sh
            u,v=_product_ratio((x,f),(z,sw)),_product_ratio((y,f),(z,sh))
            px,py=cx+u,cy-v
            if 'radial_coefficients' in opt:
                scale=max(abs(x),abs(y));radius=math.hypot(x/scale,y/scale) if scale else 0.
                factor=1+math.fsum(_product_ratio((k,)+((scale,radius)*(2*(i+1))),(z,)*(2*(i+1)))
                                   for i,k in enumerate(opt['radial_coefficients']) if k)
                if not number(factor) or factor<=0:return None
                original=[px,py];px,py=cx+u*factor,cy-v*factor
        else:return None
    except (OverflowError,ZeroDivisionError,ValueError):return None
    if not all(number(v) for v in (px,py)):return None
    result={'point':[px,py]}
    if original is not None and all(number(x) for x in original):result['undistorted_point']=original
    return result


def _author_edge_points(l,anchors):
    a,b=l['from'],l['to'];pts=l.get('points',[anchors[a],anchors[b]])
    if len(pts)!=2 or any(p is None for p in pts) or pts[0]==pts[1]:return None
    if any(anchors[r] is not None and not all(math.isclose(u,v,rel_tol=1e-10,abs_tol=0) for u,v in zip(anchors[r],q))
           for r,q in zip((a,b),pts)):return None
    return pts


def _edge_rows(facts,coords,links):
    anchors=known_anchors(coords);rows=[]
    for i,l in enumerate(links):
        if l['kind']!='projection-edge' or l.get('coverage')==0 or l.get('shape','straight')!='straight':continue
        a,b=l['from'],l['to'];sa,sb=(facts.regions[r].get('space',{}) for r in (a,b))
        if sa.get('view_id')!=sb.get('view_id') or sa.get('view_id') is not None:continue
        if 'position_m' not in sa or 'position_m' not in sb:continue
        pa,pb=sa['position_m'],sb['position_m'];direction=_unit(_sub(pb,pa))
        pts=_author_edge_points(l,anchors)
        if pts is None or direction is None:continue
        rows.append({'index':i,'direction':direction,'space_points':(pa,pb),'points':pts})
    return rows


def _edge_groups(rows):
    groups=[]
    for row in rows:
        group=next((g for g in groups if _same_direction(g[0]['direction'],row['direction'])),None)
        if group is None:groups.append([row])
        else:group.append(row)
    return groups


def _distinct_world_lines(a,b):
    offset=_unit(_sub(b['space_points'][0],a['space_points'][0]))
    return offset is not None and not _same_direction(a['direction'],offset)


def _vanishing_group(rows):
    if not any(_distinct_world_lines(a,b) for a,b in combinations(rows,2)):return None
    origin=rows[0]['points'][0];extent=max(abs(v-o) for r in rows for p in r['points'] for v,o in zip(p,origin))
    # Normalize the actual authored span, not an arbitrary canvas-sized
    # tolerance. Tiny legal line sets retain the same incidence test.
    lines=[(tuple((v-o)/extent for v,o in zip(r['points'][0],origin)),_unit(_sub(*reversed(r['points'])))) for r in rows]
    d=rows[0]['direction'];a,u=lines[0]
    parallel=all(abs(_cross2(u,v))<=1e-10 for _,v in lines[1:])
    distinct=any(abs(_cross2(_sub(b,a),u))>1e-10 for b,_ in lines[1:])
    if not distinct and parallel:return None
    common={'screen_extent':extent}
    if d[2]==0:
        return {**common,'at_infinity':True,'point':None,'consistent':parallel,'screen_direction':list(u)}
    b,v=max(lines[1:],key=lambda line:abs(_cross2(u,line[1])))
    den=_cross2(u,v)
    if den==0:return {**common,'at_infinity':False,'point':None,'consistent':False}
    t=_finite(lambda:_cross2(_sub(b,a),v)/den)
    if t is None:return None
    p=[_finite(lambda i=i:a[i]+t*u[i]) for i in (0,1)]
    if None in p:return None
    consistent=all(abs(_cross2(_sub(p,b),v))<=1e-9*max(1,math.hypot(*_sub(p,b))) for b,v in lines)
    point=[_finite(lambda i=i:origin[i]+extent*p[i]) for i in (0,1)]
    if None in point:return None
    return {**common,'at_infinity':False,'point':point,'consistent':consistent}


def _diverging_edges(a,b):
    """Distinct projected lines may diverge, not cross within their visible segments."""
    u,v,w=_sub(a[1],a[0]),_sub(b[1],b[0]),_sub(b[0],a[0])
    scale=max(map(abs,(*u,*v,*w)))
    u,v,w=(tuple(x/scale for x in q) for q in (u,v,w))
    den=_cross2(u,v)
    if den==0:return False
    t,s=_cross2(w,v)/den,_cross2(w,u)/den
    return not (0<=t<=1 and 0<=s<=1)


def _reverse_groups(groups,aspect):
    pairs=[]
    for group in groups:
        for a,b in combinations(group,2):
            if not _distinct_world_lines(a,b):continue
            ordered=[]
            for r in (a,b):
                z=[p[2] for p in r['space_points']]
                if z[0]==z[1]:break
                order=(0,1) if z[0]<z[1] else (1,0)
                ordered.append(([z[j] for j in order],[r['points'][j] for j in order]))
            if len(ordered)!=2 or not all(math.isclose(x,y,rel_tol=1e-10) for x,y in zip(ordered[0][0],ordered[1][0])):continue
            gaps=[_finite(lambda j=j:math.hypot(ordered[0][1][j][0]-ordered[1][1][j][0],(ordered[0][1][j][1]-ordered[1][1][j][1])/aspect)) for j in (0,1)]
            if None not in gaps and gaps[0]>0:
                pairs.append({'links':[a['index'],b['index']],'near_gap_frame_widths':gaps[0],'far_gap_frame_widths':gaps[1],
                              'diverges':gaps[1]>gaps[0] and _diverging_edges(ordered[0][1],ordered[1][1])})
    return pairs


def _local_view_ray(model,opt,p):
    if model in {'orthographic','isometric'}:return (0,0,1)
    if model=='oblique':
        k=opt.get('oblique_depth_scale');angle=opt.get('oblique_angle_deg')
        if k is None or angle is None:return None
        angle=math.radians(angle%360)
        return _unit((-k*math.cos(angle),-k*math.sin(angle),1))
    if p is not None and (model in ANGULAR_PROJECTIONS or model in (None,'perspective') and p[2]>0):return _unit(p)
    return None


def _world_vector(local,view):
    if not view:return local
    basis=_basis(view)
    return tuple(sum(local[i]*basis[i][j] for i in range(3)) for j in range(3))


def _point_visible(projected):
    return all(0<=v<=1 for v in projected['point']) if projected is not None else None


def _refraction(facts,l,index,model,point_rows):
    a,b=(facts.regions[r] for r in (l['from'],l['to']));sa,sb=(r.get('space',{}) for r in (a,b));surf=a.get('surface',{})
    if l.get('coverage')==0 or surf.get('transmission')!='transparent' or surf.get('transmission_factor')==0:return None
    n1=l.get('incident_refractive_index',surf.get('surrounding_refractive_index'));n2=surf.get('refractive_index')
    if n1 is None or n2 is None or 'normal' not in surf or 'position_m' not in sa or 'position_m' not in sb:return None
    vid=sa.get('view_id')
    if sb.get('view_id') not in (None,vid):return None
    view=facts.optics.get('views',{}).get(vid);local_model=view['projection'] if view else model;opt=view or facts.optics
    p,q=sa['position_m'],sb['position_m'];local=_local_view_ray(local_model,opt,_in_view(p,view));actual=_unit(_sub(q,p))
    if local is None or actual is None:return None
    ray=_world_vector(local,view);visible=_point_visible(point_rows.get(l['from']))
    nn=surf['normal'];n=_unit((nn[0],nn[1],-nn[2]));cosi=-_dot(ray,n)
    if cosi<0:n=tuple(-x for x in n);cosi=-cosi
    cosi=min(1,cosi);eta=_finite(lambda:n1/n2)
    if eta is None:return None
    sin_i=math.hypot(*_cross(ray,n));sin_t=eta*sin_i
    if not number(sin_t) or sin_t>1:return {'link':index,'from':l['from'],'to':l['to'],'total_internal_reflection':True,'target_aligned':False,'bend_deg':None,'reference_ray_in_view':visible}
    # Tangential vector is computed in the interface frame, not a light-effect path.
    tangent=_sub(ray,tuple(-cosi*x for x in n));t=_unit(tuple(eta*x-math.sqrt(max(0,1-sin_t*sin_t))*y for x,y in zip(tangent,n)))
    if n1==n2 or sin_i==0:t=ray
    if t is None:return None
    angle=math.degrees(math.atan2(math.hypot(*_cross(ray,t)),_dot(ray,t)))
    return {'link':index,'from':l['from'],'to':l['to'],'total_internal_reflection':False,'transmitted_direction':list(t),
            'target_aligned':_dot(t,actual)>0 and _same_direction(t,actual),'bend_deg':angle,'reference_ray_in_view':visible}


def _mirror_view(facts,l,index,model):
    a,b=(facts.regions[r] for r in (l['from'],l['to']));sa,sb=(r.get('space',{}) for r in (a,b));surf=a.get('surface',{})
    if l.get('coverage')==0 or surf.get('reflectance')!='mirror' or 'normal' not in surf or 'position_m' not in sa or 'position_m' not in sb:return None
    result={'link':index,'from':l['from'],'to':l['to'],'view_path_consistent':None,
            'scope':'infinite_mirror_plane_reference_not_visible_patch_or_auto_focus'}
    vid=sa.get('view_id')
    if sb.get('view_id') not in (None,vid):return result
    view=facts.optics.get('views',{}).get(vid);opt=view or facts.optics;local_model=view['projection'] if view else model
    origin=view['origin_m'] if view else (0,0,0);m,q=sa['position_m'],sb['position_m'];nn=surf['normal'];n=_unit((nn[0],nn[1],-nn[2]))
    offset=_dot(_sub(q,m),n);virtual=[v-2*offset*c for v,c in zip(q,n)]
    if not all(number(v) for v in virtual):return result
    local=_in_view(virtual,view);local_surface=_in_view(m,view)
    ray=_local_view_ray(local_model,opt,local)
    if local is None or local_surface is None or ray is None:return result
    if local_model in PARALLEL_PROJECTIONS:
        distance=_finite(lambda:local[2]/ray[2]);world=_world_vector(ray,view)
        if distance is None or distance<=0:return result
        origin=[p-distance*v for p,v in zip(virtual,world)]
    delta=_sub(virtual,origin);den=_dot(delta,n)
    t=_finite(lambda:_dot(_sub(m,origin),n)/den) if den else None
    if t is None:return result
    if not 0<t<1:return {**result,'view_path_consistent':False}
    hit=[o+t*v for o,v in zip(origin,delta)]
    if not all(number(v) for v in hit):return result
    visible=_point_visible(_projection(local_model,opt,_in_view(hit,view)))
    return {**result,'view_path_consistent':visible is not False,'virtual_position_m':virtual,'plane_hit_m':hit,
            'virtual_image_distance_m':local[2] if local[2]>0 else None,'surface_distance_m':local_surface[2],
            'reference_ray_in_view':visible}


def reflection_witness(row,facts,graph):
    _,indexed,_=scope_slice(facts,row,graph['links'],neighbors=('mirror',))
    resolved={r['link']:r for r in graph['precision']['camera'].get('reflected_views',[])}
    return any(l['kind']=='mirror' and l.get('coverage')!=0 and facts.regions[l['from']].get('surface',{}).get('reflectance')=='mirror'
               and (i not in resolved or resolved[i]['view_path_consistent'] is True) for i,l in indexed)


def _native_frame_compatible(model,opt,aspect):
    if model in (None,'perspective'):
        s=opt.get('sensor_mm')
        return s is not None and math.isclose(s[0]/s[1],aspect,rel_tol=1e-8)
    # Angular and parallel spans explicitly define the reference frame.
    return True


def _view_comparisons(facts,model,aspect):
    """Equal primary image scale under two declared rectilinear viewpoints."""
    opt=facts.optics
    if model not in (None,'perspective') or 'focal_mm' not in opt or not _native_frame_compatible(model,opt,aspect) or any(opt.get('radial_coefficients',[])):return []
    primary=next(((rid,r) for rid,r in facts.regions.items() if r['role']=='primary'),None)
    if primary is None or primary[1].get('space',{}).get('view_id') is not None:return []
    pid=primary[0];d=facts.axis_distances.get(pid)
    if d is None:return []
    def scale(f,sensor,z):return [_finite(lambda j=j:_product_ratio((f,),(sensor[j],z))) for j in (0,1)]
    base_scale=scale(opt['focal_mm'],opt['sensor_mm'],d);result=[]
    if None in base_scale or not all(base_scale):return []
    for vid,v in opt.get('views',{}).items():
        if v['projection']!='perspective' or 'focal_mm' not in v or not _native_frame_compatible(v['projection'],v,aspect) or any(v.get('radial_coefficients',[])) or _basis(v)!=((1.,0.,0.),(0.,1.,0.),(0.,0.,1.)):continue
        # Only parallel viewing directions allow a comparison by unchanged
        # frontoparallel unit extent. Different poses retain independent views.
        dv=_finite(lambda:d-v['origin_m'][2])
        if dv is None or dv<=0:continue
        alt_scale=scale(v['focal_mm'],v['sensor_mm'],dv)
        if None in alt_scale or not all(alt_scale):continue
        same=all(math.isclose(a,b,rel_tol=1e-9) for a,b in zip(base_scale,alt_scale));comparisons=[]
        for rid,r in facts.regions.items():
            if rid==pid or r.get('space',{}).get('view_id') is not None:continue
            z=facts.axis_distances.get(rid)
            if z is None or z<=d:continue
            zv=_finite(lambda:z-v['origin_m'][2])
            if zv is None or zv<=dv:continue
            comparisons.append({'region':rid,'base_relative_scale':d/z,'other_relative_scale':dv/zv})
        result.append({'view_id':vid,'base_primary_distance_m':d,'other_primary_distance_m':dv,
            'primary_scale_equal':same,'relative_background_scales':comparisons,
            'compression_in_base':same and d>dv and any(r['base_relative_scale']>r['other_relative_scale'] for r in comparisons),
            'scope':'frontoparallel_ideal_projection_scale_not_rendered_image'})
    return result


def _parallel_axis_scales(views,aspect):
    result={}
    for vid,v in views.items():
        if v['projection'] not in PARALLEL_PROJECTIONS or 'parallel_extent_m' not in v:continue
        basis=_basis(v);origin=_projection(v['projection'],v,(0,0,0))
        values=[_projection(v['projection'],v,tuple(b[j] for b in basis)) for j in range(3)]
        if origin is None or any(p is None for p in values):continue
        scales=[_finite(lambda p=p:math.hypot(p['point'][0]-origin['point'][0],(p['point'][1]-origin['point'][1])/aspect)) for p in values]
        if None not in scales:result[vid]=scales
    return result


def isometric_witness(facts,graph):
    """Pure declared intent is legal; actual non-isometric assigned axes are not proof."""
    axes=graph['precision']['camera'].get('parallel_axis_scales',{})
    assigned={r.get('space',{}).get('view_id') for r in facts.regions.values()}
    return all(min(scales)>0 and all(math.isclose(v,scales[0],rel_tol=1e-9) for v in scales[1:])
               for vid,scales in axes.items() if vid in assigned and facts.optics['views'][vid]['projection']=='isometric')


def vertical_correction_witness(facts,graph):
    opt=facts.optics;shift=opt.get('shift_mm')
    cam=graph['precision']['camera'];model=cam.get('projection_geometry',{}).get('model')
    if shift is None or shift[1]==0 or model not in (None,'perspective'):return False
    pitch=facts.constraints.get('pitch_deg');roll=facts.constraints.get('roll_deg')
    if pitch is not None and math.remainder(pitch,360)!=0 or roll is not None and math.remainder(roll,360)!=0:return False
    if pitch is not None and roll is not None:return True
    # Explicit vertical, parallel actual edges also witness the intended
    # relationship when pitch/roll metadata was not supplied.
    return any(g['consistent'] and g['at_infinity'] and g['world_direction'][0]==0 and g['world_direction'][2]==0
               and abs(g['screen_direction'][0])<=1e-10 for g in cam.get('vanishing_groups',[]))


def vanishing_witness(evidence,facts,graph,links):
    if not any(l['kind']=='projection-edge' and l.get('coverage')!=0 for l in links):return None
    groups=graph['precision']['camera'].get('vanishing_groups',[])
    finite=[g for g in groups if not g['at_infinity']]
    if len(finite)!={'one_point':1,'two_point':2,'three_point':3}[evidence] or not all(g['consistent'] and g.get('model_consistent',True) for g in groups):return False
    return all(not all(math.isclose(x,y,rel_tol=1e-10,abs_tol=max(a['screen_extent'],b['screen_extent'])*1e-10)
                       for x,y in zip(a['point'],b['point'])) for a,b in combinations(finite,2))


def _designated_view_edges(links,points,anchors,aspect):
    """Compare the *same* authored reference edge in a selected and base view."""
    result=[]
    for i,l in enumerate(links):
        if l['kind']!='projection-edge' or l.get('coverage')==0 or l.get('shape','straight')!='straight':continue
        a,b=l['from'],l['to'];rows=[points.get(rid) for rid in (a,b)]
        if any(r is None or r['view_id'] is None or 'base_projection_point' not in r for r in rows):continue
        if rows[0]['view_id']!=rows[1]['view_id']:continue
        authored=_author_edge_points(l,anchors)
        if authored is None:continue
        local=[r['point'] for r in rows];base=[r['base_projection_point'] for r in rows]
        def error(projected):
            return [_finite(lambda j=j:math.hypot(projected[j][0]-authored[j][0],(projected[j][1]-authored[j][1])/aspect)) for j in (0,1)]
        def matches(projected):
            return all(math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-10) for p,q in zip(projected,authored) for x,y in zip(p,q))
        result.append({'link':i,'view_id':rows[0]['view_id'],'authored_points':authored,
            'base_error_frame_widths':error(base),'designated_error_frame_widths':error(local),
            'matches_designated_not_base':local[0]!=local[1] and matches(local) and not matches(base),
            'scope':'same_reference_edge_correspondence_not_full_image_anamorphosis'})
    return result


def resolve_camera_geometry(facts,decisions,coords,links,aspect):
    model=decisions['camera'].get('projection');opt=facts.optics;views=opt.get('views',{})
    point_rows={};orientation={};anchors=known_anchors(coords)
    for rid,r in facts.regions.items():
        sp=r.get('space',{});pos=sp.get('position_m');vid=sp.get('view_id');view=views.get(vid)
        local_model=view['projection'] if view else model;local_opt=view if view else opt
        local_pos=_in_view(pos,view) if pos is not None else None
        row=_projection(local_model,local_opt,local_pos)
        if row is not None:
            native=_native_frame_compatible(local_model,local_opt,aspect)
            row.update(view_id=vid,model=local_model or 'perspective',native_frame_compatible=native,in_frame=all(0<=v<=1 for v in row['point']) if native else None)
            if view and native and _native_frame_compatible(model,opt,aspect) and (base:=_projection(model,opt,pos)) is not None:row['base_projection_point']=base['point']
            if native and anchors[rid] is not None:row['authored_anchor_delta']=[_finite(lambda i=i:row['point'][i]-anchors[rid][i]) for i in (0,1)]
            point_rows[rid]=row
        surf=r.get('surface',{});normal=surf.get('normal')
        if normal is not None:
            n=_unit((normal[0],normal[1],-normal[2]))
            if view:n=tuple(_dot(b,n) for b in _basis(view))
            ray=_local_view_ray(local_model,local_opt,local_pos) if local_model is not None or 'focal_mm' in local_opt else None
            if ray is not None:orientation[rid]={'orientation_cosine':min(1,abs(_dot(ray,n))),
                'oblique_to_view':not _same_direction(ray,n),'scope':'local_surface_orientation_not_rendered_shape'}
    edges=_edge_rows(facts,coords,links);groups=_edge_groups(edges)
    vg=[]
    for g in groups:
        row=_vanishing_group(g)
        if row is not None:
            direction=g[0]['direction']
            if model in (None,'perspective') and _native_frame_compatible(model,opt,aspect) and not any(opt.get('radial_coefficients',[])) and row['at_infinity']:
                sw,sh=opt['sensor_mm'];expected=_unit((direction[0]/sw,-direction[1]/sh))
                if expected is not None:row['model_consistent']=abs(_cross2(expected,row['screen_direction']))<=1e-10
            elif model in (None,'perspective') and row['point'] is not None and _native_frame_compatible(model,opt,aspect) and not any(opt.get('radial_coefficients',[])):
                d=tuple(-v for v in direction) if direction[2]<0 else direction
                if (expected:=_projection('perspective',opt,d)) is not None:
                    row['reference_point']=expected['point']
                    row['model_consistent']=all(math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-10) for a,b in zip(row['point'],expected['point']))
            vg.append({**row,'links':[r['index'] for r in g],'world_direction':list(direction)})
    refs=[row for i,l in enumerate(links) if l['kind']=='refracts' and (row:=_refraction(facts,l,i,model,point_rows)) is not None]
    mirrors=[row for i,l in enumerate(links) if l['kind']=='mirror' and (row:=_mirror_view(facts,l,i,model)) is not None]
    result={'projection_geometry':{'model':model,'points':point_rows,'scope':'reference_projection_of_authored_points_not_rendered_pixels'}}
    for key,rows in (('view_facts',orientation),('vanishing_groups',vg),('reverse_recession',_reverse_groups(groups,aspect)),
                     ('refractions',refs),('reflected_views',mirrors),('view_comparisons',_view_comparisons(facts,model,aspect)),
                     ('parallel_axis_scales',_parallel_axis_scales(views,aspect)),('designated_view_edges',_designated_view_edges(links,point_rows,anchors,aspect))):
        if rows:result[key]=rows
    return result


def valid_focal_intersection(facts,precision,rid):
    fd=precision['focus'][rid]['focus_distance_m']
    minimum=facts.optics['focal_mm']/1000 if precision['camera']['model']=='rectilinear_thin_lens_approximation' else 0
    return fd is not None and fd>minimum


def curved_distance(fd,position,curvature):
    if fd is None or position is None:return None,None
    sag=_finite(lambda:math.fsum(_product_ratio((c,x,x)) for c,x in zip(curvature,position[:2])))
    candidate=_finite(lambda:fd+sag) if sag is not None else None
    return (candidate if candidate is not None and candidate>0 else None),sag


def camera_depth_quantities(opt,geometric):
    """Ideal monochromatic diffraction and thin-lens geometric depth limits are separate."""
    f,n,c=opt.get('focal_mm'),opt.get('f_number'),opt.get('circle_mm');out={}
    if geometric and f is not None and n is not None and c is not None:
        h=_finite(lambda:_product_ratio((f,f),(n,c,1000))+f/1000)
        if h is not None:out['hyperfocal_m']=h
    if n is not None and 'wavelength_nm' in opt:
        diameter=_finite(lambda:_product_ratio((2.44,opt['wavelength_nm'],n),(1e6,)))
        if diameter is not None:out['diffraction_airy_diameter_mm']=diameter
    return out


def focus_depth_quantities(opt,camera,fd,od):
    out={};f,n,c=opt.get('focal_mm'),opt.get('f_number'),opt.get('circle_mm')
    if fd is None or f is None or fd<=f/1000:return out
    if od is not None:out['defocus_side']='near' if od<fd else 'far' if od>fd else 'plane'
    h=camera.get('hyperfocal_m')
    if h is None or c is None or n is None:return out
    ratio=_finite(lambda:_product_ratio((c,n,fd-f/1000,1000),(f,f)))
    if ratio is None:return out
    near=_finite(lambda:fd/(1+ratio))
    far_unbounded=fd>=h or ratio>=1
    far=None if far_unbounded else _finite(lambda:fd/(1-ratio))
    out['depth_limits']={'near_m':near,'far_m':far,'far_unbounded':far_unbounded,
                         'scope':'ideal_geometric_circle_limits_not_real_sharpness'}
    return out


def focus_stack_plan(facts,focus):
    if facts.optics.get('focus_composite')!='stacked':return None
    planes=facts.optics.get('focus_planes_m',[]);assigned={};unbound=[]
    for rid,r in facts.regions.items():
        idx=r.get('focus_detail',{}).get('plane_index')
        if idx is not None and idx<len(planes) and 'view_id' not in r.get('space',{}) and focus[rid]['within_circle_target'] is True:
            assigned.setdefault(idx,[]).append(rid)
        else:unbound.append(rid)
    return {'planes':[{'index':i,'distance_m':planes[i],'regions':assigned[i]} for i in sorted(assigned)],
            'unbound_regions':unbound,'complete':len({planes[i] for i in assigned})>=2 and not unbound,
            'scope':'authored_distinct_source_focus_targets_not_pixel_merge'}


NEW_WITNESSES={'foreshortening','angular_projection','reverse_recession','multiple_views','refraction_view',
               'radial_distortion','bokeh_structure','curved_focus','directional_focus'}


def optical_witness(evidence,row,facts,graph):
    precision=graph['precision'];cam=precision['camera'];focus=precision['focus']
    ids,indexed,_=scope_slice(facts,row,graph['links'],neighbors=('refracts',))
    link_ids={i for i,_ in indexed};points=cam.get('projection_geometry',{}).get('points',{})
    if evidence=='foreshortening':return any(rid in ids and v['oblique_to_view'] and v['orientation_cosine']>0 for rid,v in cam.get('view_facts',{}).items())
    if evidence=='angular_projection':
        expected={'cylindrical-projection':'cylindrical','equirectangular-projection':'equirectangular','panini-projection':'panini'}[row['id']]
        return any(rid in ids and p['model']==expected and p['view_id'] is None and p['in_frame'] and p['point']!=[.5,.5] for rid,p in points.items())
    if evidence=='reverse_recession':return any(set(v['links'])<=link_ids and v['diverges'] for v in cam.get('reverse_recession',[]))
    if evidence=='multiple_views':
        origins={tuple(facts.optics['views'][p['view_id']]['origin_m']) for rid,p in points.items() if rid in ids and p['view_id'] is not None and p['in_frame']}
        return len(origins)>=2
    if evidence=='refraction_view':return any(r['link'] in link_ids and {r['from'],r['to']}&ids and r['target_aligned'] and r.get('reference_ray_in_view') is not False and (r['bend_deg'] or 0)>0 for r in cam.get('refractions',[]))
    if evidence=='radial_distortion':return any(rid in ids and p['in_frame'] and 'undistorted_point' in p and p['point']!=p['undistorted_point'] for rid,p in points.items())
    if evidence=='bokeh_structure':
        return any('bokeh' in f and ((f.get('defocus_mm') or 0)>0 or f.get('defocus_mm') is None and any(f.get('blur_axes_mm',[]))) for rid,f in focus.items() if rid in ids)
    if evidence=='curved_focus':
        return any(rid in ids and valid_focal_intersection(facts,precision,rid) and (f.get('curvature_offset_m') or 0)!=0 for rid,f in focus.items())
    if evidence=='directional_focus':return any(rid in ids and 'blur_axes_mm' in f and f['blur_axes_mm'][0]!=f['blur_axes_mm'][1] and 'blur_angle_deg' in f for rid,f in focus.items())
    return False
