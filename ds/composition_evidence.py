"""Evidence requirements for composition mechanisms beyond generic carriers."""
from collections import defaultdict, deque
import math
from .design_geometry import issue
from .relation_geometry import known_anchors

from .decision_catalog import BY_ID, COMPOSITION_EVIDENCE


def _turns(points):
    # Repeated waypoints carry no geometric turn; keep original path elsewhere.
    points=[p for i,p in enumerate(points) if i==0 or p!=points[i-1]]
    for a,b,c in zip(points,points[1:],points[2:]):
        x,y=b[0]-a[0],b[1]-a[1];u,v=c[0]-b[0],c[1]-b[1]
        cross=x*v-y*u;scale=math.hypot(x,y)*math.hypot(u,v)
        if scale and abs(cross)>1e-10*scale:yield 1 if cross>0 else -1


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


def evidence_issues(plan):
    comp=plan['decisions']['composition']
    chosen=[comp['technique'],*[r['technique'] for r in comp['supports']]]
    selected=[x for x in chosen if x in COMPOSITION_EVIDENCE]
    if not selected:return []
    raw=plan.get('author_relations',{});regions={r['id']:r for r in raw.get('regions',[])}
    coords=plan.get('relations',{}).get('regions',{})
    anchors=known_anchors(regions,coords,plan['author_constraints'])
    primary=next((rid for rid,r in regions.items() if r['role']=='primary'),None)
    links=[l for l in raw.get('links',[]) if l['kind']=='leads-to']
    issues=[]
    for tech in selected:
        # Generic missing carrier is already reported by the semantic gate.
        # If it is present, verify this more specific arrangement.
        if not all(plan['available'].get(k) is True for k in BY_ID[tech].requires):continue
        paths=[l for l in links if 'technique' not in l or l['technique']==tech]
        confirmed=(_triangle(anchors) if tech=='triangular' else
                   _radial(paths,anchors,primary,coords) if tech=='radial' else
                   _loop(paths) if tech=='closed-loop' else
                   any(set(_turns(l.get('points',[])))=={-1,1} for l in paths))
        if not confirmed:
            issues.append(issue('COMPOSITION_EVIDENCE_UNCONFIRMED','composition.'+tech,
                                '需明确'+COMPOSITION_EVIDENCE[tech]+'；通用载体不能证明该具体结构。','conditional'))
    return issues
