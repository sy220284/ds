"""Evidence requirements for composition mechanisms beyond generic carriers."""
from collections import defaultdict, deque
import math


def _turns(points):
    # Repeated waypoints carry no geometric turn; keep original path elsewhere.
    points=[p for i,p in enumerate(points) if i==0 or p!=points[i-1]]
    for a,b,c in zip(points,points[1:],points[2:]):
        x,y=b[0]-a[0],b[1]-a[1];u,v=c[0]-b[0],c[1]-b[1]
        cross=x*v-y*u;scale=math.hypot(x,y)*math.hypot(u,v)
        if scale and abs(cross)>1e-10*scale:yield 1 if cross>0 else -1


def directed_path_witness(identity,points):
    """Single-route geometric evidence; not a proof of endpoint placement."""
    if identity=='leading-lines':
        return len(points)>=2 and points[0]!=points[-1]
    if identity=='s-curve':
        return set(_turns(points))=={-1,1}
    if identity=='c-curve':
        turns=list(_turns(points))
        return len(turns)>=2 and len(set(turns))==1 and points[0]!=points[-1]
    return False


def _triangle(anchors):
    points=list(dict.fromkeys(tuple(p) for p in anchors.values() if p is not None))
    return len(points)>=3 and any(any(_turns([points[0],points[1],p])) for p in points[2:])


def _radial(links,anchors,primary,coords):
    by_target={}
    box=coords[primary]['box'] if primary is not None else None
    anchor=anchors.get(primary)
    for link in links:
        if link['to']!=primary:continue
        points=link.get('points')
        if points:source,target=points[0],points[-1]
        else:source,target=anchors[link['from']],anchor
        if source is None or target is None or source==target:continue
        if box is not None:
            if not (box[0]<=target[0]<=box[0]+box[2] and box[1]<=target[1]<=box[1]+box[3]):continue
        elif anchor is not None and math.dist(target,anchor)>1e-8:continue
        angle=math.atan2(source[1]-target[1],source[0]-target[0])
        key=primary if box is not None or anchor is not None else tuple(target)
        if key not in by_target:by_target[key]=angle
        elif abs(math.remainder(angle-by_target[key],math.tau))>1e-8:return True
    return False


def _loop(links):
    for l in links:
        pts=l.get('points',[])
        if len(pts)>2 and pts[0]==pts[-1] and any(p!=pts[0] for p in pts[1:-1]):return True
    # Remove acyclic vertices. Nonempty remainder proves a directed cycle,
    # without recursing through arbitrary user graph depth.
    edges=defaultdict(set);degree={}
    for l in links:
        a,b=l['from'],l['to'];degree.setdefault(a,0);degree.setdefault(b,0)
        if b not in edges[a]:edges[a].add(b);degree[b]+=1
    queue=deque(k for k,v in degree.items() if v==0)
    visited=0
    while queue:
        a=queue.popleft();visited+=1
        for b in edges[a]:
            degree[b]-=1
            if degree[b]==0:queue.append(b)
    return visited<len(degree)


def composition_evidence(identity, scope, graph):
    """Specific composition evidence from the resolved graph, restricted to scope.

    True confirms geometry; False means no confirming observations; None
    means this function does not implement the selected mechanism.
    """
    kind=scope['kind'];ids=set(scope['ids'])
    coords=graph['regions'];links=graph['links']
    if kind=='link':
        links=[l for i,l in enumerate(links) if i in ids]
        ids={rid for l in links for rid in (l['from'],l['to'])}
    elif kind in {'region','regions'}:
        links=[l for l in links if l['from'] in ids and l['to'] in ids]
    else:
        ids=set(coords)
    anchors={rid:row['anchor'] if row.get('anchor_source')=='author' else None
             for rid,row in coords.items() if rid in ids}
    paths=[l for l in links if l['kind']=='leads-to' and
           ('technique' not in l or l['technique']==identity or
            {'s_curve':'s-curve','loop':'closed-loop','triangle':'triangular'}.get(identity)==l['technique'])]
    if identity in {'triangular','triangle'}:return _triangle(anchors)
    if identity=='radial':
        targets=[rid for rid in ids if coords[rid]['role']=='primary' or kind in {'region','regions','link'}]
        return any(_radial(paths,anchors,rid,coords) for rid in targets)
    if identity in {'closed-loop','loop'}:return _loop(paths)
    if identity in {'s-curve','s_curve'}:return any(directed_path_witness('s-curve',l.get('points',[])) for l in paths)
    return None
