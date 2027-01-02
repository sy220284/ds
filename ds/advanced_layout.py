"""Scoped authored layout measurements, not perception or pixel predictions."""
from collections import Counter, defaultdict
from fractions import Fraction
from decimal import Decimal
from itertools import combinations
import math

from .design_geometry import guides, physical_direction
from .perceptual_geometry import _q, _segments, _cross, _on_segment, _inside_contour, _supports_point, authored_box, _area2
from .relation_geometry import area_exceeds_capacity, known_anchors, repeat_chains
from .relation_scope import link_applies, scope_slice

LAYOUT_MECHANISMS = frozenset({
    'polycentric-focus','all-over-focus','branching-focus','hieratic-scale',
    'axial-symmetry','rotational-symmetry','concentric','spiral','cross-path',
    'outward-radial','register-bands','tessellation','recursive-similarity',
    'grid','isolation-focus','break-rhythm',
})
_MEASURED = LAYOUT_MECHANISMS | {'ranked-focus','single-focus','environment-focus','asymmetric','corner-balance',
                         'rhythm','thirds','five-grid','golden-ratio','diagonal','harmonious-triangle','dynamic-symmetry'}


def _close(a,b):
    return math.isclose(a,b,rel_tol=1e-9,abs_tol=0)


def _siblings(row,facts,coords,ids):
    """A frame uses its top-level units; explicit groups use their own siblings."""
    if row['scope']['kind']=='frame':
        ids={rid for rid in ids if facts.regions[rid].get('parent') is None}
    if len(ids)<2:return None
    parents={facts.regions[rid].get('parent') for rid in ids}
    if len(parents)!=1:return None
    parent=next(iter(parents))
    domain=[0,0,1,1] if parent is None else (
        coords[parent]['box'] if 'box' in facts.regions[parent] or
        facts.regions[parent]['role']=='primary' and 'primary_box' in facts.constraints else None)
    return sorted(ids),parent,domain


def _weights(facts,graph,ids):
    if all('weight' in facts.regions[r] for r in ids):
        return {r:facts.regions[r]['weight'] for r in ids}
    if any('weight' in facts.regions[r] for r in ids):return None
    targets={r:graph['precision']['hierarchy'][r]['weighted_target'] for r in ids}
    if all(w is not None for w in targets.values()):return targets
    return None


def _tiers(weights):
    groups=[]
    for rid in sorted(weights,key=lambda r:(-weights[r],r)):
        if groups and _close(weights[rid],weights[groups[-1][0]]):groups[-1].append(rid)
        else:groups.append([rid])
    return groups


def _attention_measure(facts,graph,ids):
    result={}
    weights=_weights(facts,graph,ids)
    if weights is not None:
        result['read_tiers']=_tiers(weights)
        result['weight_basis']='author_weight' if all('weight' in facts.regions[r] for r in ids) else 'author_attention_mix'
    order=[r for r in facts.read_order if r in ids]
    if len(order)>=2:result['author_group_read_order']=order
    active=[k for k,v in facts.attention_mix.items() if v>0]
    channels={rid:facts.regions[rid].get('attention',{}) for rid in ids}
    if active and all(k in channels[r] for r in ids for k in active):
        result['channel_leaders']={k:[r for r in ids if channels[r][k]==max(channels[s][k] for s in ids)] for k in active}
    return result


def _paths(links,anchors):
    for l in links:
        if l['kind']!='leads-to' or l.get('coverage')==0:continue
        a,b=l['from'],l['to']
        p=l.get('points')
        if p is None and anchors[a] is not None and anchors[b] is not None:p=[anchors[a],anchors[b]]
        if p and any(x!=p[0] for x in p[1:]):yield l,p


def _route_endpoints(l,p,facts,anchors):
    # Authored routes need no second carrier declaration. If the actual
    # addressed endpoint is known, however, a different point cannot stand in.
    for rid,point in ((l['from'],p[0]),(l['to'],p[-1])):
        r=facts.regions[rid]
        if anchors[rid] is not None or 'contour' in r:
            if not _supports_point(rid,point,facts):return False
    return True


def _point_vectors(points,center,aspect):
    """Normalize exact author offsets before converting to angular floats."""
    cx,cy=_q(center);a=Fraction(str(aspect))
    vectors=[((x-cx)*a,y-cy) for x,y in map(_q,points)]
    scale=max((max(abs(x),abs(y)) for x,y in vectors),default=0)
    return [complex(float(x/scale),float(y/scale)) for x,y in vectors] if scale else []


def _match(points,targets,compatible=lambda i,j:True):
    remaining=set(range(len(targets)))
    for i,p in enumerate(points):
        hits=[(abs(p-targets[j]),j) for j in remaining
              if abs(p-targets[j])<=1e-9 and compatible(i,j)]
        if not hits:return False
        remaining.remove(min(hits)[1])
    return not remaining


def _extent_compatible(turn,first,second,aspect):
    """Axis-preserving transforms also preserve known box extents."""
    if first is None or second is None:return True
    a=Fraction(str(aspect))
    x,y=_q(first[2:]);u,v=_q(second[2:])
    pairs=(((x,u),(y,v)) if abs(turn.imag)<=1e-9 else
           ((x*a,v),(y,u*a)) if abs(turn.real)<=1e-9 else ())
    return all(abs(p-q)<=max(p,q)/10**9 for p,q in pairs)


def _symmetry(kind,ids,anchors,domain,aspect,facts,coords):
    if domain is None or any(anchors[r] is None for r in ids):return None
    center=[domain[i]+domain[i+2]/2 for i in (0,1)]
    pts=_point_vectors([anchors[r] for r in ids],center,aspect)
    if not pts or len(set(pts))<2:return None
    boxes=[authored_box(r,facts) for r in ids]
    base=max(pts,key=abs)
    for other in pts:
        turn=other/(base.conjugate() if kind=='axial-symmetry' else base)
        if not _close(abs(turn),1):continue
        transformed=[turn*z.conjugate() if kind=='axial-symmetry' else turn*z for z in pts]
        if not any(abs(a-b)>1e-9 for a,b in zip(pts,transformed)):continue
        if not _match(transformed,pts,lambda i,j:_extent_compatible(turn,boxes[i],boxes[j],aspect)):continue
        angle=math.degrees(math.atan2(turn.imag,turn.real))%360
        if kind=='axial-symmetry':
            axis='horizontal' if abs(turn-1)<=1e-9 else 'vertical' if abs(turn+1)<=1e-9 else 'oblique'
            return {'regions':ids,'axis':axis,'axis_angle_deg':angle/2,'axis_center':center}
        return {'regions':ids,'center':center,'rotation_deg':angle}
    return None


def _intersection(a,b,c,d,*,inclusive=False):
    """Exact proper crossing of two segments, excluding shared endpoints."""
    ab=[b[i]-a[i] for i in (0,1)];cd=[d[i]-c[i] for i in (0,1)]
    det=ab[0]*cd[1]-ab[1]*cd[0]
    if not det:return None
    delta=[c[i]-a[i] for i in (0,1)]
    t=(delta[0]*cd[1]-delta[1]*cd[0])/det
    u=(delta[0]*ab[1]-delta[1]*ab[0])/det
    inside=(0<=t<=1 and 0<=u<=1) if inclusive else (0<t<1 and 0<u<1)
    return tuple(a[i]+t*ab[i] for i in (0,1)) if inside else None


def _touch(a,b,c,d):
    return (_intersection(a,b,c,d) is not None or _on_segment(a,b,c) or _on_segment(a,b,d)
            or _on_segment(c,d,a) or _on_segment(c,d,b))


def _polygon(points):
    """Only a simple explicitly closed nonzero-area boundary supports area."""
    poly=[p for i,p in enumerate(map(_q,points)) if i==0 or p!=_q(points[i-1])]
    if len(poly)<4 or poly[0]!=poly[-1] or len(set(poly[:-1]))!=len(poly)-1:return None
    edges=_segments(poly)
    for i,(a,b) in enumerate(edges):
        for j,(c,d) in enumerate(edges[i+1:],i+1):
            if j==i+1 or i==0 and j==len(edges)-1:continue
            if _touch(a,b,c,d):return None
    # Adjacent edges may share a vertex but cannot retrace a boundary.
    for a,b,c in zip(poly[-2:-1]+poly[:-2],poly[:-1],poly[1:]):
        if _on_segment(a,b,c) or _on_segment(b,c,a):return None
    area=_area2(poly)
    if not area:return None
    return poly if area>0 else poly[::-1]


def _centroid(poly):
    area=_area2(poly)
    return tuple(sum((a[i]+b[i])*(a[0]*b[1]-a[1]*b[0]) for a,b in _segments(poly))/(3*area) for i in (0,1))


def _concentric(paths,facts,ids):
    rings=[]
    boundaries=[({'kind':'link','from':l['from'],'to':l['to']},p) for l,p in paths]
    boundaries.extend(({'kind':'region','id':r},facts.regions[r]['contour']) for r in sorted(ids) if 'contour' in facts.regions[r])
    for ref,p in boundaries:
        poly=_polygon(p)
        if poly:rings.append((poly,_area2(poly),_centroid(poly),ref))
    for (a,aa,ac,ar),(b,ba,bc,br) in combinations(sorted(rings,key=lambda x:x[1]),2):
        extent=max(max(p[i] for p in b)-min(p[i] for p in b) for i in (0,1))
        if aa==ba or any(abs(u-v)>extent/10**9 for u,v in zip(ac,bc)):continue
        if all(_inside_contour(b,p) for p in a[:-1]) and not any(_touch(*x,*y) for x in _segments(a) for y in _segments(b)):
            return {'center':list(map(float,ac)),'nested_boundary_count':2,
                    'inner_outer_area_ratio':float(aa/ba),'boundaries':[ar,br]}
    return None


def _spiral(paths,anchors,aspect):
    scale=Fraction(str(aspect))
    for l,p in paths:
        for rid in (l['to'],l['from']):
            center=anchors[rid]
            if center is None:continue
            cx,cy=_q(center)
            pts=[((x-cx)*scale,y-cy) for x,y in map(_q,p)]
            radii=[x*x+y*y for x,y in pts]
            diffs=[b-a for a,b in zip(radii,radii[1:])]
            if not (all(x>0 for x in diffs) or all(x<0 for x in diffs)):continue
            active=[z for z in pts if z!=(0,0)]
            turns=[a[0]*b[1]-a[1]*b[0] for a,b in zip(active,active[1:])]
            if len(turns)>=2 and (all(t>0 for t in turns) or all(t<0 for t in turns)):
                return {'center_region':rid,'radial_direction':'outward' if diffs[0]>0 else 'inward',
                        'normalized_radii':[math.sqrt(float(r/max(radii))) for r in radii]}
    return None


def _arms(route,point):
    """Incident ray pairs at actual path-interior crossings, even at samples."""
    for i,p in enumerate(route[1:-1],1):
        if p==point:yield route[i-1],route[i+1]
    for a,b in _segments(route):
        if point!=a and point!=b and _on_segment(a,b,point):yield a,b


def _transverse(first,second,point):
    for arms_a in _arms(first,point):
        for arms_b in _arms(second,point):
            rays=[(tuple(p[i]-point[i] for i in (0,1)),role) for role,arms in enumerate((arms_a,arms_b)) for p in arms]
            # Coincident half-rays are contacts/overlap, not four distinct arms.
            if any(a[0]*b[1]==a[1]*b[0] and sum(u*v for u,v in zip(a,b))>0
                   for (a,_),(b,_) in combinations(rays,2)):continue
            order=sorted((math.atan2(float(y/max(abs(x),abs(y))),float(x/max(abs(x),abs(y)))),r) for (x,y),r in rays)
            if all(a[1]!=b[1] for a,b in zip(order,order[1:]+order[:1])):return True
    return False


def _cross_path(paths,facts,anchors,ids,kind):
    routes=[]
    for _,p in paths:
        q=list(map(_q,p));routes.append([v for i,v in enumerate(q) if i==0 or v!=q[i-1]])
    for first,second in combinations(routes,2):
        for a,b in _segments(first):
            for c,d in _segments(second):
                point=_intersection(a,b,c,d,inclusive=True)
                if point is None or not _transverse(first,second,point):continue
                carriers=[r for r in sorted(ids) if facts.regions[r]['role']!='quiet' and
                          (anchors[r] is not None and _q(anchors[r])==point or
                           (kind!='frame' or facts.regions[r]['role']=='primary') and _supports_point(r,point,facts))]
                if carriers:return {'intersection':list(map(float,point)),'read_regions':carriers}
    return None


def _radial_out(paths,facts,anchors,aspect,ids,kind):
    rays=defaultdict(list)
    for l,p in paths:
        a=l['from']
        if kind=='frame' and facts.regions[a]['role']!='primary':continue
        if a not in ids or not _route_endpoints(l,p,facts,anchors):continue
        if p[0]==p[-1]:continue
        direction=physical_direction(p[0],p[-1],aspect)
        rays[(a,tuple(p[0]))].append((l['to'],direction))
    for (a,origin),items in rays.items():
        for (b,u),(c,v) in combinations(items,2):
            if b!=c and math.hypot(u[0]-v[0],u[1]-v[1])>1e-9:
                return {'origin_region':a,'origin':list(origin),'outgoing_regions':[b,c]}
    return None


def _bands(facts,coords,ids,aspect):
    groups=[]
    for rid in sorted(ids):
        b=authored_box(rid,facts)
        children=[r for r in facts.regions if facts.regions[r].get('parent')==rid
                  and coords[r]['anchor_source']=='author']
        if b is not None and children:groups.append((rid,list(_q(b)),children))
    if len(groups)<2:return None
    for dim in (0,1): # stacked along dim, extending along the other
        other=1-dim
        if not all((b[2]*Fraction(str(aspect))>b[3]) if dim==1 else
                   (b[2]*Fraction(str(aspect))<b[3]) for _,b,_ in groups):continue
        ordered=sorted(groups,key=lambda g:g[1][dim])
        if (all(a[1][dim]+a[1][dim+2]<=b[1][dim] for a,b in zip(ordered,ordered[1:]))
              and max(g[1][other] for g in groups)<min(g[1][other]+g[1][other+2] for g in groups)):
            return {'band_order':[g[0] for g in ordered],'orientation':'horizontal' if dim==1 else 'vertical',
                    'members':{g[0]:g[2] for g in ordered}}
    return None


def _tessellation(facts,ids,domain,parent):
    if parent is not None and 'contour' in facts.regions[parent]:
        outer=_polygon(facts.regions[parent]['contour'])
        if outer is None:return None
    else:
        if domain is None:return None
        x,y,w,h=_q(domain)
        outer=[(x,y),(x+w,y),(x+w,y+h),(x,y+h),(x,y)]
    polygons=[_polygon(facts.regions[r].get('contour',[])) for r in ids]
    if any(p is None for p in polygons):return None
    if not all(_inside_contour(outer,p) for poly in polygons for p in poly[:-1]):return None
    if sum(map(_area2,polygons))!=_area2(outer):return None
    # Exact boundary cancellation: split T-junctions at every existing
    # vertex. Consistently oriented simple tiles sum to the outer boundary
    # only when there are no interior gaps or overlaps.
    vertices={p for poly in [*polygons,outer] for p in poly}
    edges=Counter()
    for poly in [*polygons,outer[::-1]]:
        for a,b in _segments(poly):
            parts=sorted((p for p in vertices if _on_segment(a,b,p)),reverse=a>b)
            for u,v in zip(parts,parts[1:]):edges[(min(u,v),max(u,v))]+=1 if u<v else -1
    if any(edges.values()):return None
    total=_area2(outer)
    return {'tiles':ids,'parent':parent,'coverage_ratio':1,
            'tile_area_fractions':{rid:float(_area2(poly)/total) or None for rid,poly in zip(ids,polygons)}}


def _shape_signature(points,aspect):
    origin=points[0]
    # Exact decimal distances support both very small coordinates and
    # any canvas aspect without underflow; normalize once to compare.
    scale=Fraction(str(aspect));p=[((a[0]-origin[0])*scale,a[1]-origin[1]) for a in points]
    if not any(_cross(p[0],p[1],v) for v in p[2:]):return None
    diameter=max((x-u)**2+(y-v)**2 for (x,y),(u,v) in combinations(p,2))
    m=max(max(abs(x),abs(y)) for x,y in p)
    return [complex(float(x/m),float(y/m)) for x,y in p],diameter


def _recursive(facts,anchors,ids,aspect):
    children=defaultdict(list)
    for rid,r in facts.regions.items():children[r.get('parent')].append(rid)
    for a in sorted(ids):
        members=children[a]
        if len(members)<3 or any(anchors[r] is None for r in members):continue
        first=_shape_signature([_q(anchors[r]) for r in members],aspect)
        if first is None:continue
        for b in members:
            if b not in ids or len(children[b])!=len(members) or any(anchors[r] is None for r in children[b]):continue
            second=_shape_signature([_q(anchors[r]) for r in children[b]],aspect)
            if second is None:continue
            p,outer=first;q,inner=second
            if inner>=outer:continue
            squared=inner/outer
            ratio=float((Decimal(squared.numerator)/Decimal(squared.denominator)).sqrt())
            for reflected,shape in ((False,p),(True,[z.conjugate() for z in p])):
                base=max(shape,key=abs)
                for origin in q:
                    shifted=[r-origin for r in q]
                    for target in shifted:
                        if target==0:continue
                        factor=target/base
                        if _match(shifted,[v*factor for v in shape]):
                            return {'outer_group':a,'inner_group':b,'scale_ratio':ratio if 0<ratio<1 else None,
                                    'strictly_smaller':True,'reflected':reflected}
    return None


def _repeat_groups(links):
    neighbors=defaultdict(set)
    for l in links:
        if l['kind']=='repeats' and l.get('coverage')!=0:
            a,b=l['from'],l['to'];neighbors[a].add(b);neighbors[b].add(a)
    todo=set(neighbors)
    while todo:
        queue=[min(todo)];group=set()
        while queue:
            rid=queue.pop()
            if rid in group:continue
            group.add(rid);queue.extend(neighbors[rid]-group)
        todo-=group;yield sorted(group)


def _outlier(values):
    if len(values)<3:return []
    counts=Counter(values.values())
    if sorted(counts.values())!=[1,len(values)-1]:return []
    return [r for r,v in values.items() if counts[v]==1]


def _isolation(identity,facts,coords,ids,links,anchors,aspect,kind):
    for group in _repeat_groups(links):
        if len(group)<3:continue
        target=set(group)&ids
        if identity=='isolation-focus' and kind=='frame':
            target={r for r in group if facts.regions[r]['role']=='primary'}
        fields={
            'size':{r:tuple(b[2:]) for r in group if (b:=authored_box(r,facts)) is not None},
            'color':{r:c['hex'].casefold() for r in group if (c:=facts.regions[r].get('color',{})).get('area')!=0 and 'hex' in c},
            'texture_direction':{r:s['texture_angle_deg']%180 for r in group if 'texture_angle_deg' in (s:=facts.regions[r].get('surface',{}))},
            'stroke_direction':{r:s['stroke_angle_deg']%180 for r in group if 'stroke_angle_deg' in (s:=facts.regions[r].get('finish',{}))},
        }
        if all(anchors[r] is not None for r in group) and len({tuple(anchors[r]) for r in group})==len(group):
            p={r:_q(anchors[r]) for r in group};a=Fraction(str(aspect))
            gaps={r:min(((p[r][0]-p[s][0])*a)**2+(p[r][1]-p[s][1])**2 for s in group if s!=r) for r in group}
            greatest=max(gaps.values())
            different=[r for r,d in gaps.items() if greatest-d<=greatest/10**9]
            if len(different)==1 and different[0] in target:
                others=[d for r,d in gaps.items() if r!=different[0]]
                if max(others)-min(others)<=max(others)/10**9:
                    return {'repeat_group':group,'outlier_regions':different,'contrast_channel':'spacing'}
        for k,values in fields.items():
            if len(values)==len(group):
                odd=sorted(target&set(_outlier(values)))
                if odd:return {'repeat_group':group,'outlier_regions':odd,'contrast_channel':k}
    return None


def _grid(ids,anchors,facts,coords):
    points={tuple(anchors[r]) for r in ids if anchors[r] is not None}
    if len(points)!=len(ids):return None
    xs={p[0] for p in points};ys={p[1] for p in points}
    if len(xs)>=2 and len(ys)>=2 and len(points)==len(xs)*len(ys):
        return {'regions':ids,'structure':'complete-grid'}
    for dim in (0,1):
        rows=defaultdict(list)
        for p in points:rows[p[dim]].append(p[1-dim])
        if len(rows)<2 or any(len(v)<2 for v in rows.values()):continue
        spacings=[b-a for v in rows.values() for a,b in zip(sorted(v),sorted(v)[1:])]
        if spacings and all(_close(d,spacings[0]) for d in spacings):
            return {'regions':ids,'structure':'staggered-grid','axis_spacing':spacings[0],
                    'rows_along':'horizontal' if dim==1 else 'vertical'}
    boxes=[authored_box(r,facts) for r in ids]
    if any(b is None for b in boxes):return None
    for dim in (0,1):
        rows=defaultdict(list);other=1-dim
        for box in map(_q,boxes):
            rows[(box[dim],box[dim+2])].append((box[other],box[other]+box[other+2]))
        if len(rows)<2 or any(len(v)<2 for v in rows.values()):continue
        if any(a+w>b for (a,w),(b,_) in zip(sorted(rows),sorted(rows)[1:])):continue
        if any(any(a_end>b for (_,a_end),(b,_) in zip(sorted(v),sorted(v)[1:])) for v in rows.values()):continue
        shared=set.intersection(*({e for segment in v for e in segment} for v in rows.values()))
        if len(shared)>=3 and len({(min(v)[0],max(v)[1]) for v in rows.values()})==1:
            return {'regions':ids,'structure':'modular-rows','rows_along':'horizontal' if dim==1 else 'vertical',
                    'shared_grid_edges':list(map(float,sorted(shared)))}
    return None


def _guide_measure(identity,ids,anchors,paths,graph):
    anchor=graph['geometry']['anchor']
    guide=guides([identity],anchor)[0]
    axes=[guide['vertical_guides'],guide['horizontal_guides']]
    aligned={rid:[i for i in (0,1) if any(math.isclose(anchors[rid][i],v,rel_tol=1e-9,abs_tol=0)
                                                 for v in axes[i])]
             for rid in sorted(ids) if anchors[rid] is not None}
    aligned={r:v for r,v in aligned.items() if v}
    matches=[]
    for l,p in paths:
        for i,line in enumerate(guide['line_segments']):
            a,b=map(_q,line)
            if any(_on_segment(a,b,c) and _on_segment(a,b,d) for c,d in _segments(list(map(_q,p)))):
                matches.append({'from':l['from'],'to':l['to'],'guide_index':i})
    return {k:v for k,v in {'anchors_on_guides':aligned,'routes_on_guides':matches}.items() if v}


def _rhythm_measure(facts,coords,graph,indexed):
    measured=graph['precision']['composition'];links=graph['links']
    witnesses=[]
    for chain in repeat_chains(indexed):
        if len(chain)<2:continue
        ids=[links[chain[0]]['from'],*(links[i]['to'] for i in chain)]
        witness={'regions':ids}
        gaps=[measured[i].get('geometry',{}).get('anchor_distance_frame_widths') for i in chain]
        if all(g is not None and g>0 for g in gaps):
            if all(_close(a,b) for a,b in zip(gaps,gaps[1:])):trend='uniform'
            elif all(a<b and not _close(a,b) for a,b in zip(gaps,gaps[1:])):trend='increasing'
            elif all(a>b and not _close(a,b) for a,b in zip(gaps,gaps[1:])):trend='decreasing'
            else:trend='varied'
            witness['gap_trend']=trend
            if trend=='varied':
                period=next((n for n in range(2,len(gaps)//2+1) if all(_close(g,gaps[i%n]) for i,g in enumerate(gaps))),None)
                if period:witness['gap_period']=period
        colors=[facts.regions[r].get('color',{}) for r in ids]
        sizes=[authored_box(r,facts) for r in ids]
        for channel,values in (
            ('color',[c['hex'].casefold() if 'hex' in c and c.get('area')!=0 else None for c in colors]),
            ('size',[tuple(b[2:]) if b is not None else None for b in sizes])):
            if (len(values)>=4 and all(v is not None for v in values) and values[0]!=values[1]
                    and all(v==values[i%2] for i,v in enumerate(values))):witness[channel+'_alternation']=True
        if len(witness)>1:witnesses.append(witness)
    return {'chains':witnesses} if witnesses else None


def _layout_witness(row,facts,graph,decisions):
    identity=row['id'];kind=row['scope']['kind']
    ids,indexed,_=scope_slice(facts,row,graph['links'])
    coords=graph['regions'];anchors=known_anchors(coords);aspect=graph['geometry']['canvas_aspect']
    links=[l for _,l in indexed]
    if identity in {'isolation-focus','break-rhythm'} and kind=='link':
        if not links or links[0]['kind']!='repeats' or links[0].get('coverage')==0:return None
        # Explicit relation selects its connected repeated group, but only an
        # outlier at an addressed endpoint can witness the selected role.
        links=[l for l in graph['links'] if link_applies(identity,l)]
    paths=list(_paths(links,anchors))
    group=_siblings(row,facts,coords,ids)
    if identity in {'polycentric-focus','all-over-focus','hieratic-scale','axial-symmetry','rotational-symmetry','tessellation','grid',
                    'ranked-focus','single-focus','environment-focus','asymmetric','corner-balance'}:
        if identity in {'ranked-focus','single-focus','environment-focus'}:
            result=_attention_measure(facts,graph,group[0]) if group else {}
            if kind=='frame':
                children=defaultdict(list)
                for rid,r in facts.regions.items():
                    if r.get('parent') is not None:children[r['parent']].append(rid)
                local=[{'parent':p,**m} for p,rs in sorted(children.items()) if len(rs)>=2
                       and (m:=_attention_measure(facts,graph,sorted(rs)))]
                if local:result['local_groups']=local
            if kind!='frame' and identity=='ranked-focus' and len(result.get('read_tiers',[]))<2 and 'author_group_read_order' not in result:
                return None
            return result
        if group is None:return None
        members,parent,domain=group
        weights=_weights(facts,graph,members)
        if identity in {'asymmetric','corner-balance'}:
            if domain is None or weights is None or max(weights.values())<=0 or any(anchors[r] is None for r in members):return None
            w=max(weights.values());den=sum(v/w for v in weights.values())
            center=[sum(anchors[r][i]*(weights[r]/w) for r in members)/den for i in (0,1)]
            return {'regions':members,'balance_center':center,
                    'domain_offset':[center[i]-(domain[i]+domain[i+2]/2) for i in (0,1)]}
        if identity in {'axial-symmetry','rotational-symmetry'}:return _symmetry(identity,members,anchors,domain,aspect,facts,coords)
        if identity=='tessellation':return _tessellation(facts,members,domain,parent)
        if identity=='grid':return _grid(members,anchors,facts,coords)
        if weights is None or max(weights.values())<=0:return None
        tiers=_tiers(weights)
        if identity=='polycentric-focus':
            leaders=tiers[0]
            if kind=='frame':
                primary=next(r for r in facts.regions if facts.regions[r]['role']=='primary')
                while facts.regions[primary].get('parent') is not None:primary=facts.regions[primary]['parent']
                if primary not in leaders:return None
            if any(facts.regions[r]['role']=='quiet' for r in leaders):return None
            if len(leaders)>=2 and all(anchors[r] is not None for r in leaders) and len({tuple(anchors[r]) for r in leaders})==len(leaders):
                return {'co_leaders':leaders,'read_tiers':tiers}
        elif identity=='all-over-focus':
            areas={r:facts.regions[r].get('color',{}).get('area') for r in members}
            complete=all(a is not None for a in areas.values())
            tiling=_tessellation(facts,members,domain,parent)
            if complete:
                if not all(a>0 for a in areas.values()) or not _close(sum(areas.values()),1):return None
                if any(area_exceeds_capacity(areas[r],authored_box(r,facts),domain,local=parent is not None) for r in members):return None
                if tiling and any(f is None or areas[r]>f and not _close(areas[r],f) for r,f in tiling['tile_area_fractions'].items()):return None
                basis='author_area_allocation'
            elif tiling:
                areas=tiling['tile_area_fractions'];basis='closed_contour_partition'
                if not all(a is not None and a>0 for a in areas.values()):return None
            else:return None
            densities=[Fraction(str(weights[r]))/Fraction(str(areas[r])) for r in members]
            if (all(d>0 for d in densities) and all(anchors[r] is not None for r in members)
                    and len({tuple(anchors[r]) for r in members})==len(members)
                    and all(abs(d-densities[0])<=max(d,densities[0])/10**9 for d in densities)):
                return {'regions':members,'areas':areas,'area_basis':basis,'uniform_attention_density':True}
        else: # hieratic scale
            if len(tiers)<2:return None
            distances={facts.axis_distances[r] for r in members}
            flat=(decisions['space'].get('depth')=='flat' or decisions['camera'].get('projection') in {'orthographic','isometric','oblique'})
            if not flat and not (len(distances)==1 and None not in distances):return None
            boxes={r:authored_box(r,facts) for r in members}
            if any(b is None for b in boxes.values()):return None
            if all(all(boxes[a][i]>=boxes[b][i] for i in (2,3)) and any(boxes[a][i]>boxes[b][i] for i in (2,3))
                   for n,tier in enumerate(tiers) for a in tier for later in tiers[n+1:] for b in later):
                return {'read_tiers':tiers,'size_order':'nonperspective_author_priority'}
        return None
    if identity=='branching-focus':
        branches=defaultdict(set)
        for l,p in paths:
            rid=l['from']
            if rid in ids and _route_endpoints(l,p,facts,anchors):
                origin=None if anchors[rid] is not None or 'contour' in facts.regions[rid] else tuple(p[0])
                branches[(rid,origin)].add(l['to'])
        for (rid,origin),targets in branches.items():
            if kind=='frame' and facts.regions[rid]['role']!='primary':continue
            if len(targets)>=2 and all(anchors[r] is not None for r in targets) and len({tuple(anchors[r]) for r in targets})>=2:
                return {'branch_origin':rid,'origin_point':list(origin) if origin is not None else None,'branch_destinations':sorted(targets)}
        return None
    if identity=='concentric':return _concentric(paths,facts,ids)
    if identity=='spiral':return _spiral(paths,anchors,aspect)
    if identity=='cross-path':return _cross_path(paths,facts,anchors,ids,kind)
    if identity=='outward-radial':return _radial_out(paths,facts,anchors,aspect,ids,kind)
    if identity=='register-bands':return _bands(facts,coords,ids,aspect)
    if identity=='recursive-similarity':return _recursive(facts,anchors,ids,aspect)
    if identity in {'isolation-focus','break-rhythm'}:return _isolation(identity,facts,coords,ids,links,anchors,aspect,kind)
    if identity=='rhythm':return _rhythm_measure(facts,coords,graph,indexed)
    return _guide_measure(identity,ids,anchors,paths,graph)


def resolve_layout(facts,graph,selections,decisions):
    """Single derived witness pass; the engine and replay consume this view."""
    rows=[]
    for row in selections:
        if row['id'] not in _MEASURED:continue
        witness=_layout_witness(row,facts,graph,decisions)
        if witness:rows.append({'id':row['id'],'scope':row['scope'],'witness':witness})
    return rows


def layout_bound(row,graph):
    return any(x['id']==row['id'] and x['scope']==row['scope'] for x in graph['precision'].get('layout',[]))
