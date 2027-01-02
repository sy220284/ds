"""Scope-aware focal goals using existing author facts and reference optics.

The goal of a clear visual region can be bound without a lens specification.
A known opposed local target, actual blur estimate or focal geometry is a
different matter. These predicates do not synthesize pixel sharpness.
"""
from itertools import combinations

import math

from .advanced_optics import valid_focal_intersection, _native_frame_compatible
from .relation_scope import scope_slice
from .visual_precision import visible_texture

FOCUS_GOALS={'selective_focus','deep_focus','layered_focus','visual_plane',
             'split_focus','edge_clarity','macro_clarity','near_focus'}
LAYERS={'near':0,'mid':1,'far':2}
PRIORITY={'primary':0,'support':1,'quiet':2}


def _compare(a,b):
    return (a>b)-(a<b)


def _peers(facts,rid,ids):
    """Same ownership domain, or an explicitly linked context."""
    peers={b for b in ids if b!=rid and facts.regions[b].get('parent')==facts.regions[rid].get('parent')}
    for link in facts.links:
        if link.get('coverage')==0:continue
        if link['from']==rid and link['to'] in ids:peers.add(link['to'])
        if link['to']==rid and link['from'] in ids:peers.add(link['from'])
    return peers


def _depth_order(facts,coords,a,b):
    da,db=facts.axis_distances[a],facts.axis_distances[b]
    if da is not None and db is not None:return _compare(da,db)
    la,lb=coords[a]['layer'],coords[b]['layer']
    if la in LAYERS and lb in LAYERS:return _compare(LAYERS[la],LAYERS[lb])
    return None


def near_focus_pairs(facts,coords,ids,frame):
    """Find the addressed near targets and actual deeper comparands.

    Unlabelled regions may use relative axial depth; an expressly different
    author layer is not silently reclassified. Context does not select peers.
    """
    context=ids if frame else facts.regions.keys()
    neighbors={rid:_peers(facts,rid,context) for rid in ids}
    near=set()
    for rid,peers in neighbors.items():
        layer=coords[rid]['layer']
        if layer=='near' or (layer is None and
              any(_depth_order(facts,coords,rid,b)==-1 for b in peers) and
              not any(_depth_order(facts,coords,rid,b)==1 for b in peers)):
            near.add(rid)
    return [(a,b) for a in near for b in neighbors[a] if b not in near and
            coords[b]['layer']!='near' and _depth_order(facts,coords,a,b)==-1]


def _priority_order(facts,a,b):
    ra,rb=facts.regions[a]['role'],facts.regions[b]['role']
    if ra!=rb:return _compare(PRIORITY[ra],PRIORITY[rb])
    # Equal roles have no arbitrary order. Explicit reading order is not
    # the generated fallback ordering of region IDs.
    if a in facts.read_order and b in facts.read_order:
        return _compare(facts.read_order.index(a),facts.read_order.index(b))
    return 0


def layered_main(facts,ids):
    """A local group can have a unique main independently of frame primary."""
    if not ids:return None
    rank=min(PRIORITY[facts.regions[rid]['role']] for rid in ids)
    first=[rid for rid in ids if PRIORITY[facts.regions[rid]['role']]==rank]
    if len(first)==1:return first[0]
    if all(rid in facts.read_order for rid in first):
        return min(first,key=facts.read_order.index)
    return None


def _readable_core(focus):
    return focus.get('distinct_halo') is True and focus.get('core_within_circle_target') is True


def _clear_compatible(facts,precision,rid):
    region=facts.regions[rid];f=precision['focus'][rid];camera=precision['camera']
    if region.get('focus')=='soft' and not _readable_core(f):return False
    if f.get('sharpness')==0 or f['within_circle_target'] is False or f.get('core_within_circle_target') is False:return False
    if 'view_id' not in region.get('space',{}):
        if camera['model']=='rectilinear_thin_lens_approximation':
            minimum=facts.optics['focal_mm']/1000
            if any(d is not None and d<=minimum for d in (f['distance_m'],f['focus_distance_m'])):return False
        circle=facts.optics.get('circle_mm')
        airy=camera.get('diffraction_airy_diameter_mm')
        if circle is not None:
            if airy is not None and airy>circle:return False
            if 'blur_axes_mm' in f and max(f['blur_axes_mm'])>circle:return False
    return True


def _focus_class(facts,graph,rid):
    if _readable_core(graph['precision']['focus'][rid]):return 'sharp'
    r=facts.regions[rid];target=graph['focus_targets'][rid]
    if r.get('focus_detail',{}).get('sharpness')==0:return 'soft'
    if target['source'] in {'author','author_detail'} and target['value'] in {'sharp','soft'}:return target['value']
    return None


def _axis_clarity(a,b):
    first,second=a['blur_axes_mm'],b['blur_axes_mm']
    if 'blur_angle_deg' in a and 'blur_angle_deg' in b:
        turn=(a['blur_angle_deg']%180-b['blur_angle_deg']%180)%180
        if turn==90:second=second[::-1]
        elif turn!=0:
            # With crossed known directions only complete diameter
            # dominance establishes the same ordering in every direction.
            if max(first)<=min(second):return _compare(max(second),min(first))
            if max(second)<=min(first):return -1
            return None
    else:
        # Without axis orientation compare principal extents, not a guessed
        # direction. Crossing sizes do not define one relative sharpness.
        first,second=sorted(first),sorted(second)
    signs={_compare(y,x) for x,y in zip(first,second)}-{0}
    return next(iter(signs),0) if len(signs)<=1 else None


def _clarity_order(facts,graph,a,b):
    """Compare only common units and actual authored/optical evidence.

    Positive values favor a. Planned targets never count as observations.
    An explicit core and halo do not imply the same energy or total blur.
    """
    fa,fb=(graph['precision']['focus'][rid] for rid in (a,b))
    values=[]
    if 'sharpness' in fa and 'sharpness' in fb:values.append(_compare(fa['sharpness'],fb['sharpness']))
    ca,cb=(_focus_class(facts,graph,rid) for rid in (a,b))
    if ca is not None and cb is not None:values.append(_compare(ca=='sharp',cb=='sharp'))
    da,db=fa['defocus_mm'],fb['defocus_mm']
    if da is not None and db is not None:values.append(_compare(db,da))
    if facts.regions[a].get('space',{}).get('view_id')==facts.regions[b].get('space',{}).get('view_id'):
        if 'blur_axes_mm' in fa and 'blur_axes_mm' in fb:
            order=_axis_clarity(fa,fb)
            if order is not None:values.append(order)
        if 'blur_core_halo_mm' in fa and 'blur_core_halo_mm' in fb:
            # Compare the explicitly readable core, not the independent halo.
            values.append(_compare(fb['blur_core_halo_mm'][0],fa['blur_core_halo_mm'][0]))
    return values


def frame_focus_ids(facts,decisions):
    """Local precedence is identical for planning and evidence."""
    local={rid for target in decisions.get('local_targets',[]) if 'focus' in target['targets'] for rid in target['scope']['ids']}
    return set(facts.regions)-local


def _focus_distribution_ids(row,facts,decisions):
    return frame_focus_ids(facts,decisions) if row['scope']['kind']=='frame' else set(row['scope']['ids'])


def _directed_focus(facts,graph,pairs):
    orders=[_clarity_order(facts,graph,a,b) for a,b in pairs]
    return (not any(-1 in values for values in orders)
            and (not orders or any(not values or 1 in values for values in orders)))


def _layered(facts,graph,ids,frame):
    main=layered_main(facts,ids)
    if main is not None and not _clear_compatible(facts,graph['precision'],main):return False
    pairs=[]
    for a,b in combinations(sorted(ids),2):
        if frame and facts.regions[a].get('parent')!=facts.regions[b].get('parent'):continue
        rank=_priority_order(facts,a,b)
        if rank>0:a,b=b,a
        if rank:pairs.append((True,_clarity_order(facts,graph,a,b)))
        else:pairs.append((False,_clarity_order(facts,graph,a,b)))
    if not pairs:return frame and not facts.regions
    if any((-1 in values and (ranked or 1 in values)) for ranked,values in pairs):return False
    if any(ranked and 1 in values or not ranked and any(values) for ranked,values in pairs):return True
    # Unknown measurements do not preclude a legitimate reading hierarchy
    # target. Without a rank or distinct authored clarity there is no tier.
    return any(ranked and not values for ranked,values in pairs)


def _edge_focus(facts,graph,ids,frame):
    if frame:
        ids={r for r in ids if facts.regions[r]['role']=='primary'}
    for rid in ids:
        # A directed local-contrast cue on a real separation is independent
        # of the transition width. Unrelated finish targets are not edges.
        if any(l['kind']=='separates' and l.get('coverage')!=0 and
               l['separation_cues']['stronger_local_contrast_region']==rid for l in graph['links']):
            return True
        edge=facts.regions[rid].get('focus_detail',{}).get('edge_transition')
        if edge is None:continue
        peers=_peers(facts,rid,facts.regions.keys())
        others=[v for b in peers if (v:=facts.regions[b].get('focus_detail',{}).get('edge_transition')) is not None]
        if frame and others:
            if all(v>=edge for v in others) and any(v>edge for v in others):return True
        elif edge==0 or any(edge<v for v in others):return True
    return False


def texture_frequency_coverage(facts,graph,rid):
    """Known image-plane blur coverage of each active authored texture scale.

    True is a diameter at least as large as a comparable texture period,
    False is a known smaller diameter, and None preserves missing scale or
    optics. This is a design-resolution check, not recovered image detail.
    """
    p=graph['precision'];f=p['focus'][rid];texture=p['texture'][rid];camera=p['camera']
    base=texture.get('texture_contrast')!=0
    active=[b for b in texture.get('projected_texture_bands',[]) if b['contrast']>0]
    local_view='view_id' in facts.regions[rid].get('space',{})
    # A broad halo does not necessarily erase its narrow core; unequal
    # principal blur axes still permit a readable direction along the narrow
    # axis. Only both axes at/above the period erase every such direction.
    widths=[f['defocus_mm'],camera.get('diffraction_airy_diameter_mm') if not local_view else None]
    if 'blur_axes_mm' in f:widths.append(min(f['blur_axes_mm']))
    if 'blur_core_halo_mm' in f:widths.append(f['blur_core_halo_mm'][0])
    widths=[v for v in widths if v is not None]
    def covered(period,blurs):
        if period is None or period<=0 or not blurs:return None
        return any(v>=period for v in blurs)

    same_distance=f['distance_m']==p['space'][rid]['distance_m']
    periods=[b['projected_period_mm'] for b in active]
    if base and 'texture_period_mm' in texture:periods.append(texture['projected_period_mm'])
    states=[covered(period,widths) if same_distance else None for period in periods]
    if base and 'texture_period_frame' in texture:
        # Only the declared sensor/native canvas correspondence converts
        # apparent frame-width units into image-plane millimeters.
        projection=camera['projection_geometry']['model'];sensor=camera.get('sensor_mm')
        native=(not local_view and projection in (None,'perspective') and
                _native_frame_compatible(projection,facts.optics,graph['geometry']['canvas_aspect']))
        period=texture['texture_period_frame']
        states.append(covered(period,[v/sensor[0] for v in widths]) if native else None)
    if (base and 'texture_period_mm' not in texture and 'texture_period_frame' not in texture and
            (texture.get('texture_contrast',0)>0 or not active)):
        # A separately declared positive generic texture has unknown scale.
        # A dormant explicit band cannot stand in for or negate it.
        states.append(None)
    return states


def _macro_readable(facts,graph,rid):
    if not visible_texture(facts.regions[rid].get('surface',{})) or not _clear_compatible(facts,graph['precision'],rid):return False
    return not any(covered is True for covered in texture_frequency_coverage(facts,graph,rid))


def focal_goal_witness(evidence,row,facts,graph,decisions):
    frame=row['scope']['kind']=='frame'
    ids=_focus_distribution_ids(row,facts,decisions) if evidence in {'selective_focus','deep_focus','layered_focus','near_focus','split_focus'} else scope_slice(facts,row)[0]
    p=graph['precision'];focus=p['focus']
    if frame and facts.regions and not ids:return False
    if evidence=='selective_focus':
        main={rid for rid in ids if facts.regions[rid]['role']=='primary'} if frame else ids
        if frame and facts.regions and not main:return False
        if not all(_clear_compatible(facts,p,rid) for rid in main):return False
        return not frame or _directed_focus(facts,graph,((a,b) for a in main for b in _peers(facts,a,ids)-main))
    if evidence=='deep_focus':
        return all(_clear_compatible(facts,p,rid) for rid in ids)
    if evidence=='layered_focus':
        return _layered(facts,graph,ids,frame)
    if evidence=='near_focus':
        pairs=near_focus_pairs(facts,graph['regions'],ids,frame)
        targets={a for a,b in pairs}|{rid for rid in ids if graph['regions'][rid]['layer']=='near'}
        return bool(pairs) and all(_clear_compatible(facts,p,a) for a in targets) and _directed_focus(facts,graph,pairs)
    if evidence=='edge_clarity':
        return _edge_focus(facts,graph,ids,frame)
    if evidence=='macro_clarity':
        return any(_macro_readable(facts,graph,rid) for rid in ids)
    if evidence=='visual_plane':
        normal=facts.optics.get('focus_plane_normal')
        return bool(normal and any(normal[:2]) and normal[2]!=0 and
                    any(valid_focal_intersection(facts,p,rid) for rid in ids))
    if evidence=='split_focus':
        planes=facts.optics.get('focus_planes_m',[])
        assigned=[rid for rid in ids if facts.focus_planes[rid] is not None]
        if not all(_clear_compatible(facts,p,rid) for rid in assigned):return False
        witnessed=[rid for rid in assigned if valid_focal_intersection(facts,p,rid) and focus[rid]['distance_m'] is not None and
                   (focus[rid]['within_circle_target'] is True or math.isclose(focus[rid]['distance_m'],focus[rid]['focus_distance_m'],rel_tol=1e-8))]
        return any(planes[facts.focus_planes[a]]!=planes[facts.focus_planes[b]] and focus[a]['distance_m']!=focus[b]['distance_m']
                   for a,b in combinations(witnessed,2))
    return False
