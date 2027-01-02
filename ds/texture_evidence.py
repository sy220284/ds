"""Observable authored material/detail structure, distinct from focus and finish."""
from itertools import combinations

from .advanced_perception import reading_group
from .finish_motion import finish_evidence, effective_channel_offsets, visible_channel_positions
from .focus_evidence import texture_frequency_coverage
from .light_surface_mechanisms import _positive
from .visual_precision import surface_supports, visible_texture


def _detail_comparisons(a,b):
    """Compare the same authored detail channel, not a focus setting."""
    sa,sb=a.get('surface',{}),b.get('surface',{})
    # A local detail-retention target describes expressed material detail.
    x,y=(r.get('space',{}).get('detail_retention') for r in (a,b))
    if x is not None and y is not None:yield (x>y)-(x<y)
    pa,pb=(s.get('texture_period_frame') for s in (sa,sb))
    if pa is None and pb is None:pa,pb=(s.get('texture_period_mm') for s in (sa,sb))
    x,y=(s.get('texture_contrast') for s in (sa,sb))
    if x is not None and y is not None and ((pa is not None and pa==pb) or x==0 or y==0):
        yield (x>y)-(x<y)
    bands=[{p['period_mm']:p['contrast'] for p in s.get('texture_bands',[])} for s in (sa,sb)]
    for period in bands[0].keys()&bands[1].keys():
        x,y=(d[period] for d in bands)
        yield (x>y)-(x<y)


def _detail_visible(rid,facts,graph):
    r=facts.regions[rid]
    if (not visible_texture(r.get('surface',{})) or r.get('focus_detail',{}).get('sharpness')==0 or
            r.get('space',{}).get('detail_retention')==0):return False
    scales=texture_frequency_coverage(facts,graph,rid)
    # Material-detail expression is distinct from macro/focal priority.
    # Only when every existing scale is known lost do we withhold relative
    # detail confirmation. A surviving or unknown scale remains.
    return not scales or not all(covered is True for covered in scales)


def _selective_detail(row,facts,graph,regions):
    addressed=set(regions)
    chosen=None
    if row['scope']['kind']=='region':
        chosen=next(iter(addressed),None)
        if chosen is None:return False
        parent=regions[chosen].get('parent')
        if parent is not None:
            addressed.update(rid for rid,r in facts.regions.items() if r.get('parent')==parent)
        # Single-region intent compares explicitly related neighbors; a
        # region group never imports evidence from its surroundings.
        for l in facts.links:
            if l.get('coverage')!=0 and l['kind'] in {'separates','balances','repeats','occludes','contacts','connects'} and chosen in (l['from'],l['to']):
                addressed.update((l['from'],l['to']))
    important,others=reading_group(addressed,facts,selected=chosen)
    if not important or not others:return False
    positive=False
    for rid in important:
        r=facts.regions[rid];visible=_detail_visible(rid,facts,graph)
        for peer in others:
            comparators=list(_detail_comparisons(r,facts.regions[peer]))
            if any(d<0 for d in comparators):return False
            positive |= visible and any(d>0 for d in comparators)
    return positive


def _registered(offsets):
    return offsets and len({tuple(p) for p in offsets.values()})==1


def _clean_edges(row,facts,graph,regions):
    if row['scope']['kind']=='frame':
        ids={rid for rid,r in regions.items() if r['role']=='primary' or r.get('protected')}
    else:ids=set(regions)
    positive=False
    for rid in ids:
        r=regions[rid];f=r.get('finish',{})
        offsets=effective_channel_offsets(facts,rid)
        if offsets and (not _registered(offsets) or not visible_channel_positions(facts,rid,offsets,allow_unknown=True)):
            return False
        local={'id':'clean-edges','scope':{'kind':'region','ids':[rid]}}
        if finish_evidence('lens-ghost',facts,graph,local):return False
        boundary=('contour' in r or 'edge_transition' in r.get('focus_detail',{}) or 'edge_softness' in f)
        # A soft but intentional edge may be clean; only an actually
        # declared registered channel set or absence of added linework is
        # positive integrity evidence. Missing artifact facts prove nothing.
        positive |= bool(boundary and (_registered(offsets) or f.get('line_weight')==0))
    return positive


def _material_fields(s):
    common=('reflectance','transmission','roughness','metallic','subsurface','anisotropy',
            'fiber_sheen','coat_strength','refractive_index','relief_height_mm')
    fields={k:s[k] for k in common if k in s}
    if s.get('coat_strength',0)>0 and 'coat_roughness' in s:fields['coat_roughness']=s['coat_roughness']
    transmitted=s.get('transmission')!='opaque' and s.get('transmission_factor')!=0
    scattering=transmitted or s.get('subsurface',0)>0
    if transmitted:
        for k in ('transmission_factor','absorption_per_mm'):
            if k in s:fields[k]=s[k]
    elif s.get('transmission')!='opaque' and 'transmission_factor' in s:
        # Zero versus positive transmissive contribution is itself a valid
        # material difference, unlike dormant thickness or coat roughness.
        fields['transmission_factor']=s['transmission_factor']
    if scattering and 'scattering_per_mm' in s:fields['scattering_per_mm']=s['scattering_per_mm']
    if 'optical_thickness_mm' in s and (
            transmitted and s.get('absorption_per_mm',0)>0 or scattering and s.get('scattering_per_mm',0)>0):
        fields['optical_thickness_mm']=s['optical_thickness_mm']
    return fields


def _materials(surfaces):
    properties=[_material_fields(s) for s in surfaces.values()]
    return any(any(a[k]!=b[k] for k in a.keys()&b.keys()) for a,b in combinations(properties,2))


def _micro_relief(surfaces,illumination):
    for rid,s in surfaces.items():
        if s.get('relief_height_mm',0)<=0:continue
        for e in illumination[rid]:
            # An oblique positive response has a lateral component over the
            # actual geometric relief. A head-on or inactive source does not.
            inc=e.get('incidence_cosine')
            if e['kind'] in ('diffuse','specular') and _positive(e) and inc is not None and 0<inc<1:
                return True
    return False


def _translucent(rid,s,graph):
    if not surface_supports(s,'translucent_surface') or s.get('transmission_factor')==0:return False
    for receiver,entries in graph['illumination'].items():
        for e in entries:
            if not _positive(e):continue
            path=[h for h in e['path'] if h['region']==rid and h['interaction']=='transmission']
            if not path and not (receiver==rid and e['kind']=='transmission'):
                if receiver==rid and e['kind']=='diffuse' and any(t.get('subsurface_return') for t in e.get('transport',[])):
                    return True
                continue
            if s.get('transmission')=='translucent' or 0<s.get('transmission_factor',1)<1:return True
            if any(0<h.get('factor',1)<1 or 'transfer_rgb' in h and any(v<1 for v in h['transfer_rgb']) for h in path):return True
            for t in e.get('transport',[]):
                if t['region']!=rid or t['interaction']!='transmission':continue
                if t.get('absorption_per_mm',0)>0 or t.get('scattering_per_mm',0)>0:return True
                # Real dispersion/refraction geometry can establish
                # transmissive layering even with a unit generic gain.
                angles={w['transmitted_angle_deg'] for w in t.get('refraction_angles',[]) if not w['total_internal_reflection']}
                if len(angles)>1:return True
    return False


def _directional_grain(row,graph,surfaces):
    if not surfaces or any('texture_angle_deg' not in s or not visible_texture(s) for s in surfaces.values()):return False
    if row['scope']['kind']=='region':return True
    # A collection of separate connected pairs is not one directional
    # group. Use the actual shared contour/contact evidence already derived.
    if len(surfaces)<2:return False
    texture=graph['precision']['texture']
    seen=set();remaining=[next(iter(surfaces))]
    while remaining:
        rid=remaining.pop()
        if rid in seen:continue
        seen.add(rid)
        remaining.extend(c['other_region'] for c in texture[rid].get('direction_connections',[]) if c['other_region'] in surfaces and c['other_region'] not in seen)
    return seen==set(surfaces)


def texture_witness(evidence,row,facts,graph,regions,surfaces,illumination):
    if evidence=='selective_detail':return _selective_detail(row,facts,graph,regions)
    if evidence=='clean_edges':return _clean_edges(row,facts,graph,regions)
    if evidence=='materials':return _materials(surfaces)
    if evidence=='micro_relief':return _micro_relief(surfaces,illumination)
    if evidence=='transmission':return any(_translucent(rid,s,graph) for rid,s in surfaces.items())
    if evidence=='texture_direction':return _directional_grain(row,graph,surfaces)
    return None
