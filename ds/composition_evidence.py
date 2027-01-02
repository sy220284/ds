"""Evidence requirements for composition mechanisms beyond generic carriers."""
from collections import defaultdict, deque
from itertools import combinations
import math
from .design_geometry import physical_direction
from .perceptual_geometry import _q, _segments, _on_segment, _supports_point, _domain, closed_contour, contour_contains, fully_occluded_regions
from .relation_geometry import known_anchors


def segment_intersection(a,b,c,d,*,inclusive=False):
    """Exact authored segment crossing; shared samples are optional."""
    ab=[b[i]-a[i] for i in (0,1)];cd=[d[i]-c[i] for i in (0,1)]
    det=ab[0]*cd[1]-ab[1]*cd[0]
    if not det:return None
    delta=[c[i]-a[i] for i in (0,1)]
    t=(delta[0]*cd[1]-delta[1]*cd[0])/det
    u=(delta[0]*ab[1]-delta[1]*ab[0])/det
    inside=(0<=t<=1 and 0<=u<=1) if inclusive else (0<t<1 and 0<u<1)
    return tuple(a[i]+t*ab[i] for i in (0,1)) if inside else None


def exact_route(points):
    q=list(map(_q,points))
    return [p for i,p in enumerate(q) if i==0 or p!=q[i-1]]


def interior_arms(route,point):
    """Both path-side rays at an interior point, including sampled vertices."""
    for i,p in enumerate(route[1:-1],1):
        if p==point:yield route[i-1],route[i+1]
    for a,b in _segments(route):
        if point!=a and point!=b and _on_segment(a,b,point):yield a,b


def transverse_at(first,second,point):
    for arms_a in interior_arms(first,point):
        for arms_b in interior_arms(second,point):
            rays=[(tuple(p[i]-point[i] for i in (0,1)),role) for role,arms in enumerate((arms_a,arms_b)) for p in arms]
            if any(a[0]*b[1]==a[1]*b[0] and sum(u*v for u,v in zip(a,b))>0
                   for (a,_),(b,_) in combinations(rays,2)):continue
            order=sorted((math.atan2(float(y/max(abs(x),abs(y))),float(x/max(abs(x),abs(y)))),r) for (x,y),r in rays)
            if all(a[1]!=b[1] for a,b in zip(order,order[1:]+order[:1])):return True
    return False


def path_points(link,anchors):
    if link.get('points'):return link['points']
    endpoints=[anchors.get(link[k]) for k in ('from','to')]
    return endpoints if all(p is not None for p in endpoints) else []


def active_routes(links,anchors):
    for l in links:
        if l['kind']!='leads-to' or l.get('coverage')==0:continue
        p=path_points(l,anchors)
        if p and any(x!=p[0] for x in p[1:]):yield l,p


def _distinct_directions(points,aspect):
    """Remove duplicate/collinear forward samples, not actual path turns."""
    segments=[]
    for a,b in _segments(exact_route(points)):
        u=physical_direction(a,b,aspect)
        if segments and abs(segments[-1][0]*u[1]-segments[-1][1]*u[0])<=1e-10 and sum(x*y for x,y in zip(segments[-1],u))>0:
            continue
        segments.append(u)
    return segments


def z_path_witness(points,aspect,*,complete=False):
    segments=_distinct_directions(points,aspect)
    if len(segments)<3 or complete and len(segments)!=3:return False
    return any(abs(a[1])<abs(a[0])*.25 and abs(c[1])<abs(c[0])*.25 and
               a[0]*c[0]>0 and a[0]*b[0]<0 and abs(b[1])>0
               for a,b,c in zip(segments,segments[1:],segments[2:]))


def _turns(points):
    # Repeated waypoints carry no geometric turn; keep original path elsewhere.
    points=[p for i,p in enumerate(points) if i==0 or p!=points[i-1]]
    for a,b,c in zip(points,points[1:],points[2:]):
        # The turn sign and relative angular test use unit directions, so
        # uniformly tiny finite coordinates are not mistaken for collinearity.
        x,y=physical_direction(a,b,1);u,v=physical_direction(b,c,1)
        cross=x*v-y*u
        if abs(cross)>1e-10:yield 1 if cross>0 else -1


def directed_path_witness(identity,points,aspect=1):
    """Single-route geometric evidence; not a proof of endpoint placement."""
    if identity=='leading-lines':
        return len(points)>=2 and points[0]!=points[-1]
    if identity=='s-curve':
        turns=list(_turns(points))
        return sum(a!=b for a,b in zip(turns,turns[1:]))==1 and not z_path_witness(points,aspect,complete=True)
    if identity=='c-curve':
        turns=list(_turns(points))
        return len(turns)>=2 and len(set(turns))==1 and points[0]!=points[-1]
    return False


def _triangle(anchors):
    points=list(dict.fromkeys(tuple(p) for p in anchors.values() if p is not None))
    return len(points)>=3 and any(any(_turns([points[0],points[1],p])) for p in points[2:])


def _radial(routes,anchors,target,facts,aspect):
    directions={}
    for l,points in routes:
        if l['to']!=target:continue
        p=exact_route(points);end=p[-1]
        # A known addressed target must really contain this endpoint. An
        # unknown target may still be supplied by the actual common route point.
        region=facts.regions[target]
        if (anchors[target] is not None or 'contour' in region) and not (
                _supports_point(target,end,facts) or anchors[target] is not None and _q(anchors[target])==end):continue
        if len(p)<2 or p[0]==p[-1]:continue
        u=physical_direction(p[-2],end,aspect)
        for prior in directions.get(end,[]):
            if math.hypot(u[0]-prior[0],u[1]-prior[1])>1e-9:return True
        directions.setdefault(end,[]).append(u)
    return False


def _visits(rid,points,anchors,facts):
    anchor=anchors.get(rid)
    route=exact_route(points)
    if any(_supports_point(rid,p,facts) for p in route):return True
    if anchor is not None and any(_on_segment(a,b,_q(anchor)) for a,b in _segments(route)):return True
    target=_domain(rid,facts)
    return any(segment_intersection(a,b,c,d,inclusive=True) is not None
               for a,b in _segments(route) for c,d in _segments(target))


def _dual(routes,anchors,kind,coords,facts):
    for l,p in routes:
        a,b=l['from'],l['to']
        if kind=='frame':
            roles={coords[a]['role'],coords[b]['role']}
            if roles!={'primary','support'}:continue
        if anchors[a] is None or anchors[b] is None or anchors[a]==anchors[b]:continue
        if _visits(a,p,anchors,facts) and _visits(b,p,anchors,facts):return True
    return False


def _incident_rays(routes,point):
    """All distinct actual arms, including an earlier through-pass."""
    rays=set()
    for route in routes:
        for a,b in _segments(route):
            if not _on_segment(a,b,point):continue
            for end in (a,b):
                if end==point:continue
                x,y=end[0]-point[0],end[1]-point[1]
                scale=max(abs(x),abs(y));rays.add((x/scale,y/scale))
    return rays


def _t_junction(routes,aspect):
    exact=[exact_route(p) for _,p in routes]
    for i,bar in enumerate(exact):
        for j,stem in enumerate(exact):
            if i==j or stem[0]==stem[-1]:continue
            for point,neighbor in ((stem[0],stem[1]),(stem[-1],stem[-2])):
                for a,b in interior_arms(bar,point):
                    # A through-line has arms in opposite directions. A
                    # sampled X has no terminating stem at this point.
                    u=physical_direction(point,a,aspect);v=physical_direction(point,b,aspect)
                    if abs(u[0]*v[1]-u[1]*v[0])>1e-10 or sum(x*y for x,y in zip(u,v))>=0:continue
                    stem_u=physical_direction(point,neighbor,aspect)
                    if abs(sum(x*y for x,y in zip(u,stem_u)))<=.25 and len(_incident_rays(exact,point))==3:return True
    return False


def _loop(routes,anchors,facts):
    routes=[(l,exact_route(p)) for l,p in routes if all((anchors[l[k]] is None and not _domain(l[k],facts)) or _visits(l[k],p,anchors,facts) for k in ('from','to'))]
    for _,pts in routes:
        if len(pts)>2 and pts[0]==pts[-1]:return True
    # Remove acyclic vertices. Nonempty remainder proves a directed cycle,
    # without recursing through arbitrary user graph depth.
    edges=defaultdict(set);degree={}
    for _,p in routes:
        a,b=p[0],p[-1];degree.setdefault(a,0);degree.setdefault(b,0)
        if b not in edges[a]:edges[a].add(b);degree[b]+=1
    queue=deque(k for k,v in degree.items() if v==0)
    visited=0
    while queue:
        a=queue.popleft();visited+=1
        for b in edges[a]:
            degree[b]-=1
            if degree[b]==0:queue.append(b)
    return visited<len(degree)


def frame_boundary_witness(facts,coords,links,measures):
    """Actual contour enclosure takes precedence over a rectangle guide."""
    rectangles={(m['from'],m['to']):m.get('geometry',{}) for m in measures if m['kind']=='frames'}
    anchors=known_anchors(coords);hidden=fully_occluded_regions(facts)
    for l in links:
        if l['kind']!='frames' or l.get('coverage')==0 or {l['from'],l['to']}&hidden:continue
        a,b=l['from'],l['to'];outer=facts.regions[a].get('contour',[])
        if closed_contour(outer):
            inner=_domain(b,facts)
            if not inner and anchors[b] is not None:inner=[_q(anchors[b])]
            if contour_contains(list(map(_q,outer)),inner):return True
            continue
        # An authored box can support a planned framing guide. It is not
        # an assertion of a real visible contour.
        if rectangles.get((a,b),{}).get('target_inside_source_box'):return True
        if coords[b]['box'] is None and anchors[b] is not None and _domain(a,facts,closed=True) and _supports_point(a,anchors[b],facts):
            return True
    return False


def composition_evidence(identity,kind,coords,links,facts,aspect):
    """Use scoped actual paths rather than untyped relation existence."""
    if identity not in {'triangular','radial','closed-loop','s-curve','dual-focus','t-junction','z-path'}:return None
    hidden=fully_occluded_regions(facts)
    coords={r:c for r,c in coords.items() if r not in hidden}
    links=[l for l in links if not {l['from'],l['to']}&hidden]
    anchors=known_anchors(coords)
    if identity=='triangular':return _triangle(anchors)
    routes=list(active_routes(links,anchors))
    if identity=='radial':
        targets=[rid for rid in coords if coords[rid]['role']=='primary' or kind in {'region','regions','link'}]
        return any(_radial(routes,anchors,rid,facts,aspect) for rid in targets)
    if identity=='closed-loop':return _loop(routes,anchors,facts)
    if identity=='s-curve':return any(directed_path_witness('s-curve',p,aspect) for _,p in routes)
    if identity=='dual-focus':return _dual(routes,anchors,kind,coords,facts)
    if identity=='t-junction':return _t_junction(routes,aspect)
    if identity=='z-path':return any(z_path_witness(p,aspect) for _,p in routes)
    return None
