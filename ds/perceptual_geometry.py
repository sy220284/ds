"""Shared authored contour/contact geometry; never infer image segmentation."""
from collections import defaultdict
from fractions import Fraction
import math


def _q(point):
    return tuple(Fraction(str(x)) for x in point)


def _segments(points):
    return [(a,b) for a,b in zip(points,points[1:]) if a!=b]


def _cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _on_segment(a,b,p):
    return _cross(a,b,p)==0 and all(min(a[i],b[i])<=p[i]<=max(a[i],b[i]) for i in (0,1))


def _common_segments(first,second):
    for a,b in _segments(first):
        for c,d in _segments(second):
            if _cross(a,b,c)!=0 or _cross(a,b,d)!=0:continue
            start=max(min(a,b),min(c,d));end=min(max(a,b),max(c,d))
            if start<end:yield start,end,a<b,c<d


def _wire_segments(segments):
    return [[list(map(float,a)),list(map(float,b))] for a,b in sorted(set(segments))]


def shared_contour_segments(first,second):
    """Positive-length coincident authored segments, irrespective of direction.

    A single touching point is not a common boundary. Decimal author points
    retain their exact geometry even when their extent is very small.
    """
    return _wire_segments((a,b) for a,b,_,_ in _common_segments(list(map(_q,first)),list(map(_q,second))))

def _inside_contour(points,p):
    if any(_on_segment(a,b,p) for a,b in _segments(points)):return True
    if len(points)<4 or points[0]!=points[-1]:return False
    # Even-odd containment on the explicitly closed boundary.
    x,y=p;inside=False
    for a,b in _segments(points):
        if (a[1]>y)!=(b[1]>y):
            if x<a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]):inside=not inside
    return inside


def _supports_point(rid,point,facts,*,boundary=False):
    r=facts.regions[rid];p=_q(point)
    if 'contour' in r:
        contour=list(map(_q,r['contour']))
        return (any(_on_segment(a,b,p) for a,b in _segments(contour))
                if boundary else _inside_contour(contour,p))
    box=authored_box(rid,facts)
    if box is not None:
        x,y,w,h=_q(box)
        return x<=p[0]<=x+w and y<=p[1]<=y+h
    anchor=r.get('anchor',facts.constraints.get('anchor') if r['role']=='primary' else None)
    return anchor is not None and _q(anchor)==p


def fully_occluded_regions(facts):
    """Explicit full scene occlusion hides the target and its authored parts."""
    hidden={l['to'] for l in facts.links if l['kind']=='occludes' and l.get('coverage')==1}
    children=defaultdict(list)
    for rid,r in facts.regions.items():children[r.get('parent')].append(rid)
    pending=list(hidden)
    while pending:
        parent=pending.pop()
        for child in children.get(parent,()):
            if child not in hidden:
                hidden.add(child);pending.append(child)
    return hidden


def contact_witness(link,facts,graph):
    """Declared touch/support must bind to both authored visible domains.

    The shared point is not obtained from intersecting projection boxes.
    If a declared 3D contact and receiving plane are both known, they must
    also agree in the camera coordinate system.
    """
    if link['kind']!='contacts' or link.get('coverage')==0 or 'contact_point' not in link:return False
    a,b=link['from'],link['to'];p=link['contact_point']
    if not (_supports_point(a,p,facts,boundary=True) and _supports_point(b,p,facts)):return False
    receiver=facts.regions[b]
    point=link.get('point_m');origin=receiver.get('space',{}).get('position_m')
    normal=receiver.get('surface',{}).get('normal')
    if point is not None and origin is not None and normal is not None:
        delta=[x-y for x,y in zip(_q(point),_q(origin))]
        delta[2]=-delta[2] # position z away, authored surface normal z toward camera
        return sum(x*y for x,y in zip(delta,_q(normal)))==0
    return True


def _area2(points):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(points,points[1:]+points[:1]))


def closed_contour(points):
    q=list(map(_q,points))
    return len(q)>=4 and q[0]==q[-1] and _area2(q)!=0


def opposite_shared_boundaries(first,second):
    """A common edge with opposing locally declared polygon interiors."""
    if not closed_contour(first) or not closed_contour(second):return []
    a=list(map(_q,first));b=list(map(_q,second));sa,sb=_area2(a),_area2(b)
    return _wire_segments((p,q) for p,q,forward_a,forward_b in _common_segments(a,b)
                          if ((sa>0)==forward_a)!=((sb>0)==forward_b))

def authored_box(rid,facts):
    r=facts.regions[rid]
    return r.get('box',facts.constraints.get('primary_box') if r['role']=='primary' else None)


def authored_anchor(rid,coords):
    row=coords[rid]
    return row['anchor'] if row.get('anchor_source')=='author' else None


def _domain(rid,facts,*,closed=False):
    r=facts.regions[rid]
    if 'contour' in r and (not closed or closed_contour(r['contour'])):
        return list(map(_q,r['contour']))
    box=authored_box(rid,facts)
    if box is None:return []
    x,y,w,h=_q(box)
    return [(x,y),(x+w,y),(x+w,y+h),(x,y+h),(x,y)]


def contour_shape(points,*,normalize=True):
    """Canonical segment geometry, optionally independent of position/scale."""
    q=list(map(_q,points))
    if normalize:
        x=min(p[0] for p in q);y=min(p[1] for p in q)
        scale=max(max(p[0] for p in q)-x,max(p[1] for p in q)-y)
        q=[((p[0]-x)/scale,(p[1]-y)/scale) for p in q]
    # A straight edge is unchanged by more collinear samples or a
    # different starting vertex. Canonicalize its exact covered intervals
    # while retaining every gap and every distinct line.
    lines=defaultdict(list)
    for a,b in _segments(q):
        if a[0]==b[0]:
            line=(None,a[0]);lo,hi=sorted((a[1],b[1]))
        else:
            slope=(b[1]-a[1])/(b[0]-a[0])
            line=(slope,a[1]-slope*a[0]);lo,hi=sorted((a[0],b[0]))
        lines[line].append((lo,hi))
    covered=set()
    for line,intervals in lines.items():
        merged=[]
        for lo,hi in sorted(intervals):
            if merged and lo<=merged[-1][1]:
                merged[-1]=(merged[-1][0],max(hi,merged[-1][1]))
            else:merged.append((lo,hi))
        covered.update((line,lo,hi) for lo,hi in merged)
    return frozenset(covered)

def _vector(a,b):
    return b[0]-a[0],b[1]-a[1]


def _vcross(a,b):
    return a[0]*b[1]-a[1]*b[0]


def _vdot(a,b):
    return a[0]*b[0]+a[1]*b[1]


def _forward(a,b):
    return _vcross(a,b)==0 and _vdot(a,b)>0


def _ray_hits(origin,direction,points):
    """Parameters on a directed line intersecting the known segments."""
    hits=set();p=origin;d=direction
    axis=0 if d[0] else 1
    for a,b in _segments(points):
        e=_vector(a,b);delta=_vector(p,a);det=_vcross(d,e)
        if det:
            t=_vcross(delta,e)/det;u=_vcross(delta,d)/det
            if 0<=u<=1:hits.add(t)
        elif _vcross(delta,d)==0:
            hits.update((q[axis]-p[axis])/d[axis] for q in (a,b))
    return hits


def direction_observation(link,facts,coords,aspect):
    if 'direction' not in link:return {}
    a,b=link['from'],link['to']
    source=authored_anchor(a,coords)
    if source is None:return {}
    p,d=_q(source),_q(link['direction'])
    target=_domain(b,facts)
    hits=_ray_hits(p,d,target) if target else set()
    if not target:
        anchor=authored_anchor(b,coords)
        if anchor is not None:
            delta=_vector(p,_q(anchor))
            if _forward(d,delta):hits.add(delta[0]/d[0] if d[0] else delta[1]/d[1])
    ahead=sorted(t for t in hits if t>0)
    if not ahead:return {}
    result={'direction_target_intersected':True}
    if facts.regions[b]['role']=='quiet' and link.get('negative_shape'):
        boundary=_domain(a,facts,closed=True);quiet=_domain(b,facts,closed=True)
        if not boundary or not quiet:return result
        exits=[t for t in _ray_hits(p,d,boundary) if t>=0]
        quiet_hits=[t for t in _ray_hits(p,d,quiet) if t>0]
        if exits and quiet_hits:
            gap=min(quiet_hits)-max(exits)
            if gap>0:
                length=_frame_distance((gap*d[0],gap*d[1]),aspect)
                if length is not None:result['directional_gap_frame_widths']=length
    return result


def contour_contains(outer,inner):
    if not inner or any(not _inside_contour(outer,p) for p in inner):return False
    for a,b in _segments(inner):
        d=_vector(a,b);cuts=sorted({Fraction(0),Fraction(1),*(t for t in _ray_hits(a,d,outer) if 0<t<1)})
        for t,u in zip(cuts,cuts[1:]):
            p=tuple(a[i]+(t+u)/2*d[i] for i in (0,1))
            if not _inside_contour(outer,p):return False
    return True


def _open_points(points):
    q=list(map(_q,points));q=[p for i,p in enumerate(q) if i==0 or p!=q[i-1]]
    return q if len(q)>=2 and q[0]!=q[-1] else []


def _frame_distance(delta,aspect):
    value=math.hypot(float(delta[0]),float(delta[1])/aspect)
    return value if math.isfinite(value) else None


def _gap_through(a,b,domain):
    if a==b or len(domain)<4 or domain[0]!=domain[-1]:return False
    d=_vector(a,b);cuts=sorted({Fraction(0),Fraction(1),*(t for t in _ray_hits(a,d,domain) if 0<t<1)})
    for t,u in zip(cuts,cuts[1:]):
        p=tuple(a[i]+(t+u)/2*d[i] for i in (0,1))
        if _inside_contour(domain,p) and not any(_on_segment(x,y,p) for x,y in _segments(domain)):return True
    return False


def continuation_observation(link,facts,aspect):
    a,b=link['from'],link['to']
    p=_open_points(facts.regions[a].get('contour',[]));q=_open_points(facts.regions[b].get('contour',[]))
    if not p or not q:return {}
    gap=_vector(p[-1],q[0]);u=_vector(p[-2],p[-1]);v=_vector(q[0],q[1])
    aligned=_forward(u,v) and (not any(gap) or _forward(u,gap))
    result={'continuation_endpoints':[list(map(float,p[-1])),list(map(float,q[0]))],
            'continuation_gap_frame_widths':_frame_distance(gap,aspect),'continuation_aligned':aligned}
    # The continuation belongs to one already declared visual form; the
    # intervening occluder must be addressed by an actual occlusion relation.
    parent=facts.regions[a].get('parent')
    if aligned and parent is not None and facts.regions[b].get('parent')==parent:
        blockers=sorted({l['from'] for l in facts.links if l['kind']=='occludes' and l.get('coverage')!=0
                         and l['to'] in (a,b) and l['from'] not in (a,b)
                         and _gap_through(p[-1],q[0],_domain(l['from'],facts,closed=True))})
        if blockers:result['continuation_blockers']=blockers
    return result


def _tangents(points,p):
    # For an interior point the path has two rays. At a sampled vertex
    # use its actual adjacent segments; endpoints alone cannot interweave.
    for a,b in _segments(points):
        if p!=a and p!=b and _on_segment(a,b,p):yield _vector(p,a),_vector(p,b)
    clean=[q for i,q in enumerate(points) if i==0 or q!=points[i-1]]
    if clean and clean[0]==clean[-1]:clean=[clean[-2],*clean]
    for a,q,b in zip(clean,clean[1:],clean[2:]):
        if q==p:yield _vector(p,a),_vector(p,b)


def crossing_witness(first,second,point):
    p=_q(point)
    def bearing(u):
        m=max(abs(v) for v in u)
        return math.atan2(float(u[1]/m),float(u[0]/m))
    for a,b in _tangents(list(map(_q,first)),p):
        for c,d in _tangents(list(map(_q,second)),p):
            rays=(a,b,c,d)
            # A shared ray is a touch, not alternating cross arms.
            if any(_forward(u,v) for i,u in enumerate(rays) for v in rays[i+1:]):continue
            order=[i//2 for i in sorted(range(4),key=lambda i:bearing(rays[i]))]
            if all(x!=y for x,y in zip(order,order[1:]+order[:1])):return True
    return False


def horizon_distance(point,line,aspect):
    # Signed distance in physical frame-width units; same-side ordering
    # matters, not the sign chosen by the author's line direction.
    a,b=map(_q,line);p=_q(point)
    dx,dy=_vector(a,b);px,py=_vector(a,p)
    scale=max(abs(dx),abs(dy))
    x,y=float(dx/scale),float(dy/scale)
    denom=math.hypot(x,y/aspect)
    value=(x*float(py)-y*float(px))/aspect/denom
    return value if math.isfinite(value) else None


def link_perception_geometry(link,facts,coords,aspect,palette):
    """Single numerical view of the specifically declared new relations."""
    a,b=link['from'],link['to'];kind=link['kind']
    if link.get('coverage')==0:return {}
    r,s=facts.regions[a],facts.regions[b]
    c,d=r.get('contour',[]),s.get('contour',[])
    if kind=='contacts':
        bound=contact_witness(link,facts,{'regions':coords})
        data={'contact_witness':bound}
        if bound and 'horizon_line' in facts.optics:
            distance=horizon_distance(link['contact_point'],facts.optics['horizon_line'],aspect)
            if distance is not None:data['horizon_distance_frame_widths']=distance
        return data
    if kind=='directs':return direction_observation(link,facts,coords,aspect)
    if kind=='continues':return continuation_observation(link,facts,aspect)
    if kind=='connects':
        path=link.get('points',[])
        bound=(bool(path and path[0]!=path[-1] and _supports_point(a,path[0],facts) and _supports_point(b,path[-1],facts))
               or bool(shared_contour_segments(c,d)))
        return {'connection_witness':bound}
    if kind=='occludes' and 'crossing_point' in link:
        return {'crossing_witness':crossing_witness(c,d,link['crossing_point'])}
    if kind=='separates' and 'edge_relation' in link:
        common=opposite_shared_boundaries(c,d)
        data={'opposed_shared_contour_segments':common}
        if not common:return data
        if link['edge_relation']=='complementary' and link.get('negative_shape') and 'quiet' in (r['role'],s['role']):
            data['complementary_negative_shape']=True
        p1,p2=palette.get(a,{}),palette.get(b,{})
        if (link['edge_relation']=='merged' and 'hex' in p1 and 'hex' in p2 and p1.get('area')!=0 and p2.get('area')!=0
                and p1['hex'].casefold()==p2['hex'].casefold()
                and all(z.get('finish',{}).get('edge_softness',0)>0 for z in (r,s))):
            data['merged_edge']=True
        return data
    return {}
