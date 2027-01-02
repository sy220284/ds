"""Local facial light patterns from named author landmarks and cast contours.

No face mesh, landmark estimation, pixel segmentation or angle preset is
used as evidence. Unknown or approximate geometry remains conditional.
"""
from collections import defaultdict
from fractions import Fraction
from itertools import combinations

from .light_surface_mechanisms import _positive, direct_diffuse
from .visual_relations import _ancestor_chain
from .perceptual_geometry import (authored_anchor, closed_contour, contour_shape,
                                  opposite_shared_boundaries, fully_occluded_regions)


def _point(p,aspect):
    return Fraction(str(p[0]))*aspect,Fraction(str(p[1]))


def _sub(a,b):return a[0]-b[0],a[1]-b[1]

def _dot(a,b):return a[0]*b[0]+a[1]*b[1]

def _cross(a,b):return a[0]*b[1]-a[1]*b[0]


def _face_local(eyes,nose):
    # Eye line establishes lateral orientation, nose selects the downward
    # side; roll and image aspect do not change the facial relationship.
    a,b=eyes;u=_sub(b,a);v=(-u[1],u[0]);mid=((a[0]+b[0])/2,(a[1]+b[1])/2)
    down=_dot(_sub(nose,mid),v)
    if down==0:return None
    if down<0:v=tuple(-x for x in v)
    def local(p):
        d=_sub(p,nose)
        return _dot(d,u),_dot(d,v)
    if local(a)[0]*local(b)[0]>=0:return None
    return local,local(mid)[1]


def _triangle(points):
    if not closed_contour(points):return False
    # Repeated or subdivided edge samples do not create new corners;
    # a reversal is a genuine change of direction, not a straight edge.
    vertices=[]
    for p in points[:-1]:
        q=_point(p,1)
        if not vertices or q!=vertices[-1]:vertices.append(q)
    if vertices[0]==vertices[-1]:vertices.pop()
    corners=[]
    for i,p in enumerate(vertices):
        a,b=_sub(p,vertices[i-1]),_sub(vertices[(i+1)%len(vertices)],p)
        if _cross(a,b)!=0 or _dot(a,b)<0:corners.append(p)
    return len(corners)==len(set(corners))==3


def _touches(a,b):
    return bool(opposite_shared_boundaries(a,b) or set(map(tuple,a))&set(map(tuple,b)))


def _bilateral_shadow(points,local,mouth):
    if not closed_contour(points):return False
    xs,ys=zip(*points)
    # The shape must lie in the nose-to-mouth interval. Confirm bilateral
    # authored contours by geometry, not an invented tolerance or aesthetic
    # judgment; arbitrary style differences may remain conditional.
    return (min(xs)<0<max(xs) and min(xs)==-max(xs) and 0<=min(ys)<max(ys)<local(mouth)[1]
            and contour_shape(points)==contour_shape([(-x,y) for x,y in points]))


def _area2(points):
    return abs(sum(_cross(a,b) for a,b in zip(points,points[1:])))


def face_light_witness(row,facts,graph,light_ids):
    regions=facts.regions;coords=graph['regions'];groups=defaultdict(list)
    hidden=fully_occluded_regions(facts)
    # Nearest expressly declared facial owner is authoritative, even in
    # multi-subject scenes. Neither IDs nor a generic available flag suffice.
    for rid in regions:
        if rid in hidden:continue
        f=rid
        while f is not None and regions[f].get('landmark')!='face':f=regions[f].get('parent')
        if f is not None:groups[f].append(rid)
    aspect=Fraction(str(graph['geometry']['canvas_aspect']))
    sources=light_ids if row['scope']['kind']=='light' else {facts.key_id}
    for group in groups.values():
        landmarks=defaultdict(list)
        for rid in group:
            mark=regions[rid].get('landmark');anchor=authored_anchor(rid,coords)
            if mark is not None and anchor is not None:landmarks[mark].append((rid,_point(anchor,aspect)))
        if not (landmarks['nose'] and len(landmarks['eye'])>=2 and len(landmarks['cheek'])>=2):continue
        polygons={rid:regions[rid]['contour'] for rid in group if 'contour' in regions[rid] and closed_contour(regions[rid]['contour'])}
        for source in sources:
            direct={rid:[e for e in graph['illumination'][rid] if e['source']==source and direct_diffuse(e)] for rid in group}
            lit={rid for rid,es in direct.items() if any(_positive(e) for e in es)}
            full_lit={rid for rid in lit if any(_positive(e) and e['coverage']==1 for e in direct[rid])}
            shadows=[s for s in graph['shadows'] if s['light']==source and s['active'] and s.get('coverage')==1 and
                     s['receiver'] in polygons and s['blocker'] in direct and s['receiver'] not in lit]
            dark={s['receiver'] for s in shadows}|{rid for rid,es in direct.items() if rid not in lit and
                                                 any(e['effect_strength']==0 or e['coverage']==0 for e in es)}
            for nose,n in landmarks['nose']:
                cast={s['receiver'] for s in shadows if s['blocker']==nose}
                if not cast:continue
                for (_,a),(_,b) in combinations(landmarks['eye'],2):
                    local_axes=_face_local((a,b),n)
                    if local_axes is None:continue
                    local,eye_y=local_axes
                    local_polygons={rid:[local(_point(p,aspect)) for p in pts] for rid,pts in polygons.items()}
                    for (left,lpt),(right,rpt) in combinations(landmarks['cheek'],2):
                        ls,rs=local(lpt)[0],local(rpt)[0]
                        if ls*rs>=0:continue
                        if row['id']=='butterfly':
                            if left in lit and right in lit and any(
                                _bilateral_shadow(local_polygons[s],local,mouth)
                                for s in cast for _,mouth in landmarks['mouth']):return True
                            continue
                        for bright,cheek,side in ((left,right,rs),(right,left,ls)):
                            if bright not in lit or cheek in full_lit:continue
                            within={rid for rid in polygons if rid==cheek or cheek in _ancestor_chain(regions,rid)}
                            for t in full_lit&within:
                                if not _triangle(polygons[t]) or not all(x*side>0 and y>eye_y for x,y in local_polygons[t]):continue
                                # One lit triangle edge borders nose cast;
                                # a different dark cheek patch touches that
                                # cast and borders the triangle. This is a
                                # joined two-shadow pattern, not side light.
                                for ns in cast&within:
                                    if not opposite_shared_boundaries(polygons[t],polygons[ns]):continue
                                    if any(cs!=ns and _touches(polygons[ns],polygons[cs]) and
                                           opposite_shared_boundaries(polygons[t],polygons[cs]) and
                                           _area2(local_polygons[t])<_area2(local_polygons[ns])+_area2(local_polygons[cs])
                                           for cs in dark&within):return True
    return False
