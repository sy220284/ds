"""Scope-bound evidence for perceptual grouping and spatial grounding.

Only declared carriers are consumed; geometry supports design intent, never
a claim that human observers necessarily see an illusion or grouping.
"""
from collections import defaultdict
from fractions import Fraction
from itertools import combinations

from .perceptual_geometry import (
    _area2, _domain, _forward, _open_points, _q, contour_contains, contour_shape,
    _vector, authored_anchor, authored_box,
)
from .relation_scope import scope_slice
from .visual_precision import synchronized_offsets, _delta


def _addressed(row,facts,graph,*,neighbors=()):
    ids,indexed,_=scope_slice(facts,row,graph['links'],neighbors=neighbors)
    measures=graph['precision']['composition']
    return ids,[(l,measures[i].get('geometry',{})) for i,l in indexed if l.get('coverage')!=0]


def _groups(ids,regions):
    # Containers identify visual organization; don't compare a parent
    # bounding anchor to one of its own parts as if they were separate items.
    containers={regions[rid].get('parent') for rid in ids}
    groups=defaultdict(list)
    for rid in sorted(ids-containers):
        parent=regions[rid].get('parent')
        groups[('parent',parent) if parent is not None else ('ungrouped',rid)].append(rid)
    return list(groups.values())


def _proximity(ids,facts,coords,aspect):
    groups=_groups(ids,facts.regions)
    anchors={r:authored_anchor(r,coords) for group in groups for r in group}
    if any(p is None for p in anchors.values()):return False
    q={r:_q(p) for r,p in anchors.items()};aspect=Fraction(str(aspect))
    def distance(a,b):
        x,y=_vector(q[a],q[b]);return x*x+(y/aspect)**2
    for group in groups:
        outsiders=set(q)-set(group)
        if len(group)<2 or not outsiders:continue
        # Relative intra/inter-group distances, not an arbitrary "good"
        # distance threshold. All addressed positions must actually exist.
        inner=[distance(a,b) for a,b in combinations(group,2)]
        if max(inner)<min(distance(a,b) for a in group for b in outsiders):return True
    return False


def _similarity(ids,facts,scope):
    traits={}
    for rid in ids:
        r=facts.regions[rid];c=r.get('color',{});surface=r.get('surface',{})
        box=authored_box(rid,facts)
        attrs={}
        if 'hex' in c and c.get('area')!=0:attrs['color']=c['hex'].casefold()
        if 'shape_ratio' in r:attrs['shape_ratio']=r['shape_ratio']
        if 'contour' in r:attrs['contour_shape']=contour_shape(r['contour'])
        if box is not None:attrs['size']=tuple(box[2:])
        if 'texture_angle_deg' in surface and surface.get('texture_contrast')!=0:attrs['orientation']=surface['texture_angle_deg']%180
        traits[rid]=attrs
    if scope=='regions':
        groups=[sorted(ids)] # the selected group itself is explicit
    else:groups=_groups(ids,facts.regions)
    compared=set(r for group in groups for r in group)
    def difference(key,a,b):
        if key=='color':return _delta(a,b)
        if key=='size':return sum((Fraction(str(x))-Fraction(str(y)))**2 for x,y in zip(a,b))
        if key=='shape_ratio':return abs(Fraction(str(a))-Fraction(str(b)))
        if key=='orientation':
            gap=abs(a-b);return min(gap,180-gap)
        return None
    for group in groups:
        if len(group)<2:continue
        keys=set.intersection(*(set(traits[r]) for r in group))
        for key in keys:
            values=[traits[r][key] for r in group]
            outside=[traits[r][key] for r in compared-set(group) if key in traits[r]]
            if all(v==values[0] for v in values):
                if compared==set(group) or any(v!=values[0] for v in outside):return True
            if outside and key!='contour_shape':
                inner=max(difference(key,a,b) for a,b in combinations(values,2))
                cross=min(difference(key,a,b) for a in values for b in outside)
                if inner<cross:return True
    return False

def _common_region(indexed,facts,coords):
    groups=defaultdict(set)
    for l,_ in indexed:
        if l['kind']!='frames':continue
        a,b=l['from'],l['to'];domain=_domain(a,facts,closed=True)
        if len(domain)<4 or domain[0]!=domain[-1] or not _area2(domain):continue
        target=_domain(b,facts,closed=True) or _domain(b,facts)
        anchor=authored_anchor(b,coords)
        points=target if target else [_q(anchor)] if anchor is not None else []
        if contour_contains(domain,points):groups[a].add(b)
    return any(len(v)>=2 for v in groups.values())


def _closure(indexed,facts):
    incoming=defaultdict(set);outgoing=defaultdict(set);edges={}
    for l,g in indexed:
        if l['kind']=='continues' and 'continuation_endpoints' in g:
            a,b=l['from'],l['to'];incoming[b].add(a);outgoing[a].add(b);edges[a,b]=g
    seen=set()
    for first in sorted(outgoing):
        if first in seen:continue
        route=[];positions={};node=first
        while node not in positions and node not in seen and len(outgoing[node])==len(incoming[node])==1:
            positions[node]=len(route);route.append(node);node=next(iter(outgoing[node]))
        seen.update(route)
        if node not in positions:continue
        cycle=route[positions[node]:]
        if len(cycle)<2:continue
        contour=[];gap=False
        for a,b in zip(cycle,cycle[1:]+cycle[:1]):
            contour.extend(_open_points(facts.regions[a]['contour']))
            start,end=edges[a,b]['continuation_endpoints'];gap |= start!=end
        if gap and _area2(contour)!=0:return True
    return False


def _synchronized_motion(regions,exposure):
    motions=[r.get('motion',{}) for r in regions]
    if not motions or any(not m.get('path') or 'interval_s' not in m for m in motions):return False
    interval=motions[0]['interval_s']
    if any(m['interval_s']!=interval for m in motions):return False
    camera=exposure.get('camera_path')
    if camera and exposure.get('interval_s')!=interval:return False
    duration=exposure.get('duration_s',interval)
    if duration>interval:return False
    end=Fraction(str(duration))/Fraction(str(interval))
    paths=[list(map(_q,m['path'])) for m in motions]
    observer=list(map(_q,camera)) if camera else [(Fraction(0),Fraction(0))]*2
    *tracks,camera_track=synchronized_offsets([*paths,observer],end)
    moves=False
    for i in range(1,len(camera_track)):
        camera_step=_vector(camera_track[i-1],camera_track[i])
        steps=[tuple(a-b for a,b in zip(_vector(p[i-1],p[i]),camera_step)) for p in tracks]
        if not any(any(v) for v in steps):continue
        if not all(_forward(steps[0],v) for v in steps):return False
        moves=True
    return moves


def _off_frame(contour):
    points=_open_points(contour)
    if not points:return False
    for tip,previous in ((points[0],points[1]),(points[-1],points[-2])):
        if any(tip[i]==0 and previous[i]>0 or tip[i]==1 and previous[i]<1 for i in (0,1)):return True
    return False


def _interweaving(indexed):
    crossings=defaultdict(set)
    for l,g in indexed:
        if l['kind']=='occludes' and g.get('crossing_witness'):
            crossings[l['from'],l['to']].add(tuple(l['crossing_point']))
    return any(p!=q for (a,b),points in crossings.items() for p in points for q in crossings.get((b,a),()))


def _contact_depth_order(a,b,facts,graph):
    # Known contact points measure the actual ground intersections, not
    # arbitrary representative centers. Never compare unlike depth units.
    pa,pb=a.get('point_m'),b.get('point_m')
    if pa is not None or pb is not None:return pa is not None and pb is not None and pa[2]<pb[2]
    ra,rb=a['from'],b['from']
    da,db=facts.axis_distances[ra],facts.axis_distances[rb]
    if da is not None and db is not None:return da<db
    order={'near':0,'mid':1,'far':2}
    la,lb=(graph['regions'][rid]['layer'] for rid in (ra,rb))
    return la in order and lb in order and order[la]<order[lb]


def perceptual_mechanism(evidence,row,facts,graph):
    """Return None for mechanisms owned elsewhere, otherwise scoped evidence."""
    kinds={'proximity_grouping','similarity_grouping','common_region','connectedness','good_continuation',
           'perceptual_closure','figure_ground_reversal','common_fate','off_frame_extension','interweaving',
           'implied_direction','horizon_distance','shadow_grounding','contact_support'}
    if evidence not in kinds and row['id']!='reveal':return None
    ids,indexed=_addressed(row,facts,graph)
    coords=graph['regions'];regions=facts.regions;aspect=graph['geometry']['canvas_aspect']
    if row['id']=='reveal':
        continuations=[g for l,g in indexed if l['kind']=='continues']
        if not continuations:return None
        # A selected explicit continuation asserts more than generic overlap.
        return any(set(g.get('continuation_blockers',[]))&ids for g in continuations)
    if evidence=='proximity_grouping':return _proximity(ids,facts,coords,aspect)
    if evidence=='similarity_grouping':return _similarity(ids,facts,row['scope']['kind'])
    if evidence=='common_region':return _common_region(indexed,facts,coords)
    if evidence=='connectedness':return any(g.get('connection_witness') for l,g in indexed if l['kind']=='connects')
    if evidence=='good_continuation':return any(g.get('continuation_aligned') for l,g in indexed if l['kind']=='continues')
    if evidence=='perceptual_closure':return _closure(indexed,facts)
    if evidence=='figure_ground_reversal':
        return any(l['kind']=='separates' and l.get('edge_relation')=='reversible'
                   and g.get('opposed_shared_contour_segments') and l['separation_cues']['channels'] for l,g in indexed)
    if evidence=='common_fate':
        if row['scope']['kind']=='regions':return len(ids)>=2 and _synchronized_motion([regions[r] for r in sorted(ids)],facts.exposure)
        return any(_synchronized_motion([regions[a],regions[b]],facts.exposure) for a,b in combinations(sorted(ids),2))
    if evidence=='off_frame_extension':return any(_off_frame(regions[r].get('contour',[])) for r in ids)
    if evidence=='interweaving':return _interweaving(indexed)
    if evidence=='implied_direction':return any(l['kind']=='directs' and g.get('direction_target_intersected') for l,g in indexed)
    contacts=[(l,g) for l,g in indexed if l['kind']=='contacts' and g.get('contact_witness')]
    if evidence=='contact_support':return bool(contacts)
    if evidence=='shadow_grounding':
        return any(s['active'] and s['blocker']==l['from'] and s['receiver']==l['to']
                   and s.get('contact_point')==l['contact_point'] for l,_ in contacts for s in graph['shadows'])
    if evidence=='horizon_distance':
        rows=[(l,g['horizon_distance_frame_widths']) for l,g in contacts if 'horizon_distance_frame_widths' in g]
        ordered=False
        for a,x in rows:
            for b,y in rows:
                if a['from']==b['from'] or a['to']!=b['to'] or not _contact_depth_order(a,b,facts,graph):continue
                if (x>0)!=(y>0) or x==0 or y==0 or abs(x)<=abs(y):return False
                ordered=True
        return ordered
    return False


def space_intent(row,facts,graph):
    """Related explicit leave-room/complement constraints deepen old duties."""
    identity=row['id']
    if identity not in ('negative-space','count-white'):return None
    ids,indexed=_addressed(row,facts,graph,neighbors=('directs','separates'))
    relevant=[]
    if identity=='negative-space':
        relevant=[g for l,g in indexed if l['kind']=='directs' and l.get('negative_shape') and l['from'] in ids]
        if relevant:return any(g.get('directional_gap_frame_widths',0)>0 for g in relevant)
    if identity=='count-white':
        relevant=[g for l,g in indexed if l['kind']=='separates' and l.get('edge_relation')=='complementary']
        if relevant:return any(g.get('complementary_negative_shape') for g in relevant)
    return None
