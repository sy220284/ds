"""Scoped color-design witnesses. All colors remain authored render targets."""
from __future__ import annotations
from itertools import combinations
from fractions import Fraction
import math
from .color_math import (hue_distance, linear_rgb, linear_rgb_intervals, luminance, luminance_interval,
                         oklab_distance, oklab_variation_squared, common_interpolation_interval,
                         color_target_active, palette_groups)
from .relation_scope import scope_slice, color_scope_regions
from .finish_motion import micro_units
from .visual_relations import _contains
from .perceptual_geometry import _domain, contour_shape
from .decision_catalog import BY_ID

HUE_RELATIONS={'analogous','complementary','split-complement','triadic','tetradic','tone-on-tone','warm-cool'}
CHROMATIC_HUE_RELATIONS=HUE_RELATIONS-{'tone-on-tone'}
COLOR_EVIDENCE_IDS=HUE_RELATIONS|{'muted-accent','simultaneous-contrast','equiluminant','color-gradation',
        'optical-color-mixing','tonal-color-mapping','color-transparency','color-assimilation','value-bands','high-chroma','neutral'}
CHROMATIC_ROLES={'temperature_contrast','equiluminant_contrast','optical_color_mix','tonal_color_mapping','accent_distribution'}


def hue_carrier_count(identity):
    return 4 if identity=='tetradic' else 3 if identity in {'triadic','split-complement'} else 2


def _circle_span(hues, circumference=360):
    values=sorted({h%circumference for h in hues})
    if not values:return 0,0,[]
    gaps=[b-a for a,b in zip(values,values[1:])]+[values[0]+circumference-values[-1]]
    i=max(range(len(gaps)),key=gaps.__getitem__)
    start=values[(i+1)%len(values)]
    return circumference-gaps[i],start,gaps


def _hue_geometry(identity,hues):
    """Relative sector topology rather than mandatory aesthetic degree limits.

    Sector midpoints distinguish nearby and opposed reference directions. The
    deviation from exact ideal angles is reported, never used to edit colors.
    """
    spread,start,gaps=_circle_span(hues)
    info={'arc_span_deg':round(spread,6),'cyclic_gaps_deg':[round(x,6) for x in gaps]}
    if identity=='analogous':
        chain=sorted(hues,key=lambda h:(h-start)%360)
        info.update(adjacent_hue_chain_deg=chain,adjacent_hue_gaps_deg=[round((b-a)%360,6) for a,b in zip(chain,chain[1:])])
        return spread<90,info
    if identity=='tone-on-tone':return spread<90,info
    if identity in {'complementary','triadic'}:
        count=2 if identity=='complementary' else 3
        sector=360/count
        span,start,_=_circle_span(hues,sector)
        center=(start+span/2)%sector
        offsets=[math.remainder(h-center,sector) for h in hues]
        assigned={round((h-center-d)/sector)%count for h,d in zip(hues,offsets)}
        # The bisectors of a reference wheel define its sectors; all selected
        # hues must fit the same rotation, and every sector must be represented.
        info.update(reference_sector_deg=sector,sector_occupancy=len(assigned),
                    max_reference_deviation_deg=round(max(map(abs,offsets),default=0),6))
        return len(assigned)==count and span<sector/2,info
    if identity=='split-complement':
        if len(hues)!=3:return False,info
        candidates=[]
        for pivot in hues:
            offsets=sorted(math.remainder(h-pivot-180,360) for h in hues if h!=pivot)
            if offsets[0]<0<offsets[1] and max(map(abs,offsets))<90:
                gap=offsets[1]-offsets[0]
                if gap<min(hue_distance(h,pivot) for h in hues if h!=pivot):
                    candidates.append((abs(sum(offsets)),pivot,offsets))
        if candidates:
            _,pivot,offsets=min(candidates)
            info.update(reference_pivot_deg=pivot,complement_flanks_deg=[round(x,6) for x in offsets])
        return bool(candidates),info
    if identity=='tetradic':
        if len(hues)!=4:return False,info
        pairs=[(hues[0],hues[2]),(hues[1],hues[3])]
        spans=[hue_distance(a,b) for a,b in pairs]
        info.update(opposing_pairs_deg=[list(p) for p in pairs],
                    opposite_deviation_deg=[round(180-d,6) for d in spans])
        # Four distinct numerical hues all inside a semicircle do not
        # establish two opposing pairs, regardless of individual distances.
        return spread>180 and all(d>90 for d in spans),info


def _temperature_geometry(known):
    """Stable warm/cool reference sides, not physical color temperature.

    The existing 30/210° reference axes divide the HSV wheel at 120/300°,
    precisely the R=B boundary in RGB. Quantized channel intervals must
    lie on opposite sides, not merely touch it by a single code value.
    """
    warm=[];cool=[];transitional=[];strengths=[]
    for rid,p in known.items():
        r,_,b=linear_rgb_intervals(p['hex']);values=linear_rgb(p['hex'])
        lo,hi=r[0]-b[1],r[1]-b[0]
        strength=values[0]-values[2]
        strengths.append({'region':rid,'linear_red_minus_blue':strength,'quantized_interval':[lo,hi]})
        (warm if lo>0 else cool if hi<0 else transitional).append(rid)
    projected=[v['linear_red_minus_blue'] for v in strengths]
    spread,_,gaps=_circle_span(v['target_hue_deg'] for v in known.values())
    return bool(warm and cool),{'arc_span_deg':round(spread,6),'cyclic_gaps_deg':[round(x,6) for x in gaps],
                                'warm_reference_deg':30,'cool_reference_deg':210,
                                'warm_hues_deg':sorted({known[r]['target_hue_deg'] for r in warm}),
                                'cool_hues_deg':sorted({known[r]['target_hue_deg'] for r in cool}),
                                'warm_regions':warm,'cool_regions':cool,'transitional_regions':transitional,
                                'reference_strengths':strengths,'reference_strength_span':max(projected)-min(projected)}


def _family_variation(known):
    colors=sorted({v['hex'].upper() for v in known.values()})
    pairs=[oklab_variation_squared(a,b) for a,b in combinations(colors,2)]
    return {'distinct_tonal_targets':len(colors),'comparison_pairs':len(pairs),
            'tonal_variation_squared':sum(t for t,_ in pairs),'hue_variation_squared':sum(h for _,h in pairs)}


def _hue_evidence(identity,row,facts,graph,carriers,color_plan):
    kind=row['scope']['kind'];members=set(row['scope']['ids']) if kind=='regions' else set(facts.regions)
    tonal,hue=carriers
    effective=members&(tonal if identity=='tone-on-tone' else hue)
    palette=graph['palette']
    if identity=='tone-on-tone' and kind=='frame' and color_plan.get('mode')=='achromatic':
        # A legally authored local color exception is a different visual
        # responsibility from the gray tonal base, not a global hue sample.
        exceptions={rid for local in color_plan['local_targets'] if local['targets'].get('mode')=='color'
                    for rid in color_scope_regions(facts,local['scope'],local['role'])
                    if rid in palette and palette[rid]['target_hue_deg'] is not None}
        effective-=exceptions
    known={rid:palette[rid] for rid in sorted(effective) if rid in palette}
    hues=sorted({v['target_hue_deg'] for v in known.values()}-{None});unknown=sorted(effective-known.keys())
    needed=hue_carrier_count(identity)
    complete=(len(known)>=needed if identity=='tone-on-tone' else len(hues)>=needed)
    info={'active_regions':sorted(effective),'known_regions':list(known),'unknown_regions':unknown,'hues_deg':hues}
    if complete:
        confirmed,detail=(_temperature_geometry(known) if identity=='warm-cool' else _hue_geometry(identity,hues))
        if identity in {'analogous','tone-on-tone'}:detail.update(_family_variation(known))
        if identity=='tone-on-tone':
            coords=graph['regions'];pairs=[]
            for a,b in combinations(known,2):
                ca,cb=coords[a],coords[b]
                if (known[a]['target_hue_deg']==known[b]['target_hue_deg'] and ca['anchor_source']==cb['anchor_source']=='author'
                        and ca['anchor']!=cb['anchor'] and ca['anchor'] is not None and cb['anchor'] is not None):
                    pairs.append([a,b])
            detail['color_recurrence_pairs']=pairs
            # Variation is mainly lightness/chroma, not merely a nearby
            # hue geometry shared with analogous. Relative components do
            # not impose a minimum artistic contrast or perceptual score.
            tonal=detail['tonal_variation_squared'];hue=detail['hue_variation_squared']
            confirmed=confirmed and tonal>0 and tonal>=hue
        if kind=='regions' and unknown:
            # The selected group is explicit. Its known subset may be
            # coherent, but cannot settle unknown selected member colors.
            return {**info,**detail,'geometry_status':'unconfirmed','confirmed':False}
        if identity in {'analogous','tone-on-tone','warm-cool'} and kind=='frame' and unknown and confirmed:
            return {**info,**detail,'geometry_status':'intent_only','known_geometry_status':'supported','confirmed':True}
        return {**info,**detail,'geometry_status':'supported' if confirmed else 'deviation','confirmed':confirmed}
    # Keep a sparse frame's explicit palette intention, not an assertion that
    # there are measured hue relations. A specific local group must be known.
    intent=kind=='frame' and identity!='tetradic' and (not facts.regions or bool(unknown))
    return {**info,'geometry_status':'intent_only' if intent else 'unconfirmed','confirmed':intent}


def _active_palette(graph,ids):
    return {rid:graph['palette'][rid] for rid in sorted(ids) if color_target_active(graph['palette'],rid)}


def _edges(indexed,palette,kinds):
    return [(i,e) for i,e in indexed if e['kind'] in kinds and e.get('coverage')!=0 and e['from'] in palette and e['to'] in palette]


def _different(a,b):return a['hex'].lower()!=b['hex'].lower()


def _pair_info(a,b,palette):
    p,q=palette[a],palette[b]
    return {'from':a,'to':b,'target_hexes':[p['hex'],q['hex']],
            'luminance_difference':round(luminance(linear_rgb(p['hex']))-luminance(linear_rgb(q['hex'])),8),
            'target_oklab_distance':oklab_distance(p['hex'],q['hex'])}


def _equiluminant(indexed,palette):
    pairs=[]
    for i,e in _edges(indexed,palette,{'separates','color-context'}):
        a,b=e['from'],e['to'];p,q=palette[a],palette[b]
        if not _different(p,q) or p['target_hue_deg'] is None and q['target_hue_deg'] is None:continue
        x,y=luminance_interval(p['hex']),luminance_interval(q['hex'])
        pairs.append({**_pair_info(a,b,palette),'link':i,'relative_y_intervals':[list(x),list(y)],
                      'equal_within_8bit_quantization':max(x[0],y[0])<=min(x[1],y[1])})
    return {'pairs':pairs,'confirmed':any(p['equal_within_8bit_quantization'] for p in pairs)}


def _gradient(facts,graph,indexed,palette):
    transitions=[]
    coords=graph['regions']
    def endpoint(rid,p):
        r=facts.regions[rid];box=r.get('box',facts.constraints.get('primary_box') if r['role']=='primary' else None)
        if box is not None:return _contains(box,p)
        anchor=coords[rid]['anchor'] if coords[rid]['anchor_source']=='author' else None
        return anchor is None or p==anchor
    for i,e in _edges(indexed,palette,{'color-gradient'}):
        a,b=e['from'],e['to']
        if not _different(palette[a],palette[b]):continue
        points=e.get('points')
        if points is None:
            if not all(coords[r]['anchor_source']=='author' and coords[r]['anchor'] is not None for r in (a,b)):continue
            points=[coords[a]['anchor'],coords[b]['anchor']]
        if not any(p!=points[0] for p in points[1:]) or points[0]==points[-1]:continue
        if not endpoint(a,points[0]) or not endpoint(b,points[-1]):continue
        transitions.append({**_pair_info(a,b,palette),'link':i,'points':points,'interpolation':'author_declared_continuous_transition'})
    return {'transitions':transitions,'confirmed':bool(transitions)}


def _induction(indexed,palette):
    contexts=_edges(indexed,palette,{'color-context'});comparisons=[]
    for (i,a),(j,b) in combinations(contexts,2):
        p,q=palette[a['from']],palette[b['from']]
        if a['from']==b['from'] or _different(p,q):continue
        ca,cb=palette[a['to']],palette[b['to']]
        if not _different(ca,cb):continue
        comparisons.append({'targets':[a['from'],b['from']],'target_hex':p['hex'],
                            'grounds':[a['to'],b['to']],'ground_hexes':[ca['hex'],cb['hex']],'links':[i,j]})
    return {'matching_targets':comparisons,'confirmed':bool(comparisons)}


def _tone(facts,palette):
    samples=[]
    for rid,p in palette.items():
        value=facts.regions[rid].get('finish',{}).get('input_value')
        if value is not None:samples.append({'region':rid,'input_value':value,'target_hex':p['hex'],'hue_deg':p['target_hue_deg']})
    samples.sort(key=lambda s:(s['input_value'],s['region']))
    groups={}
    for sample in samples:groups.setdefault(sample['input_value'],set()).add(sample['hue_deg'])
    consistent=all(len(hues)==1 for hues in groups.values())
    distinct_hues={s['hue_deg'] for s in samples}
    return {'samples':samples,'same_input_hue_consistent':consistent,'confirmed':consistent and len(groups)>=2 and len(distinct_hues)>=2}


def _transparency(indexed,palette):
    overlaps=[]
    for i,e in _edges(indexed,palette,{'color-overlap'}):
        a,b,c=e['from'],e['to'],e['color_overlap']
        if c not in palette:continue
        p,q,r=palette[a],palette[b],palette[c]
        if not (_different(p,q) and _different(p,r) and _different(q,r)):continue
        x,y,z=map(lambda v:linear_rgb(v['hex']),(p,q,r))
        d=[v-u for u,v in zip(x,y)];t=sum((w-u)*v for u,w,v in zip(x,z,d))/sum(v*v for v in d)
        residual=math.dist(z,[u+t*v for u,v in zip(x,d)])
        # One common fraction rather than three unrelated in-range channel
        # values. Unmatched artwork remains an artistic conditional design.
        interval=common_interpolation_interval(p['hex'],q['hex'],r['hex'])
        overlaps.append({'link':i,'planes':[a,b],'overlap':c,'hexes':[p['hex'],q['hex'],r['hex']],
                         'linear_rgb_interpolation_fraction':round(t,6),'linear_rgb_residual':round(residual,6),
                         'linear_rgb_common_quantized_t_interval':interval,
                         'intermediate_color_supported':interval is not None})
    return {'overlaps':overlaps,'confirmed':any(o['intermediate_color_supported'] for o in overlaps)}


def _mix_domains_compatible(a,b,facts,aspect):
    # An explicit color-mix relation supplies the positive juxtaposition
    # intent. Reject only a spatially impossible common micro-domain at the
    # author's declared mark scale, not unknown domains or full coverage.
    domains=[_domain(u['region'],facts,closed=True) for u in (a,b)]
    if all(domains):
        periods=[Fraction(str(u['mark']['period'])) for u in (a,b)]
        for axis,scale in ((0,1),(1,Fraction(str(aspect)))):
            spans=[(min(p[axis] for p in domain),max(p[axis] for p in domain)) for domain in domains]
            separation=max(lo for lo,hi in spans)-min(hi for lo,hi in spans)
            if separation<0:continue
            if separation/scale>max(periods) or all((hi-lo)/scale>period for (lo,hi),period in zip(spans,periods)):
                return False
    return True


def _optical_mix(facts,graph,row,indexed,palette):
    units={u['region']:u for u in micro_units(facts,graph,row,kinds=('dot','line','grid'))
           if u['region'] in palette and u['color'].get('area',0)>0}
    peers={rid:set() for rid in units}
    for _,e in _edges(indexed,palette,{'color-mix'}):
        a,b=e['from'],e['to']
        if (a in units and b in units and units[a]['parent']==units[b]['parent'] and
                _mix_domains_compatible(units[a],units[b],facts,graph['geometry']['canvas_aspect'])):
            peers[a].add(b);peers[b].add(a)
    groups=[];unseen=set(peers)
    while unseen:
        seed=min(unseen);todo=[seed];group=set()
        while todo:
            rid=todo.pop()
            if rid in group:continue
            group.add(rid);todo.extend(peers[rid]-group)
        unseen-=group
        if len(group)<2:continue
        samples=[units[rid] for rid in sorted(group)]
        colors=[palette[s['region']] for s in samples]
        if len({c['hex'].lower() for c in colors})<2 or not any(c['target_hue_deg'] is not None for c in colors):continue
        weights=[s['color']['area'] for s in samples];total=sum(weights)
        linear=[linear_rgb(c['hex']) for c in colors]
        target=[round(sum(v[i]*(w/total) for v,w in zip(linear,weights)),8) for i in range(3)]
        groups.append({'regions':[s['region'] for s in samples],'parent':samples[0]['parent'],
                       'marks':[s['mark'] for s in samples],'areas':weights,'linear_rgb_reference':target})
    return {'groups':groups,'confirmed':bool(groups)}


def _assimilation(facts,graph,row,indexed,palette):
    units={u['region']:u for u in micro_units(facts,graph,row,kinds=('dot','line','grid'))}
    cases=[]
    for i,e in _edges(indexed,palette,{'color-context'}):
        a,b=e['from'],e['to']
        if a in units and _different(palette[a],palette[b]):
            cases.append({**_pair_info(a,b,palette),'link':i,'target_mark':units[a]['mark']})
    return {'contexts':cases,'confirmed':bool(cases)}


def _accent(facts,palette,ids):
    group={}
    for rid in sorted(ids):
        c=facts.regions[rid].get('color',{})
        if rid in palette and c.get('role') in {'accent','dominant','support'} and c.get('area',0)>0:
            group.setdefault(facts.regions[rid].get('parent'),[]).append(rid)
    comparisons=[]
    for parent,members in group.items():
        accent=[palette[r] for r in members if palette[r].get('role')=='accent']
        base=[palette[r] for r in members if palette[r].get('role') in {'dominant','support'}]
        if not accent or not base:continue
        aa=sum(c['area'] for c in accent);ba=sum(c['area'] for c in base)
        ac=sum(c['target_oklab_chroma']*(c['area']/aa) for c in accent)
        bc=sum(c['target_oklab_chroma']*(c['area']/ba) for c in base)
        comparisons.append({'parent':parent,'regions':members,'accent_area':aa,'base_area':ba,
                            'accent_area_weighted_chroma':round(ac,6),'base_area_weighted_chroma':round(bc,6),
                            'small_higher_chroma_accent':aa<ba and ac>bc})
    return {'comparisons':comparisons,'confirmed':any(c['small_higher_chroma_accent'] for c in comparisons)}


def _value_bands(facts,row,ids,palette):
    groups=[]
    unknown=sorted(r for r in ids if facts.regions[r].get('color',{}).get('area')!=0 and r not in palette)
    for parent,members in palette_groups(facts.regions,palette,ids).items():
        samples=[];domains={}
        for rid,c in members.items():
            domain=_domain(rid,facts,closed=True)
            if domain:domains[rid]=contour_shape(domain,normalize=False)
            samples.append((luminance_interval(c['hex']),rid,c.get('area')))
        bands=[];domain_bands={}
        for (lo,hi),rid,area in sorted(samples,key=lambda x:(x[0],x[1])):
            if not bands or lo>bands[-1]['relative_y_interval'][1]:
                bands.append({'relative_y_interval':[lo,hi],'regions':[],'areas':[],'spatial_support':{}})
            band=bands[-1];band['relative_y_interval'][1]=max(hi,band['relative_y_interval'][1])
            band['regions'].append(rid);band['areas'].append(area)
            if rid in domains:domain_bands.setdefault(domains[rid],set()).add(len(bands)-1)
        for band in bands:
            areas=band.pop('areas')
            band['authored_area']=sum(areas) if all(a is not None for a in areas) else None
            for rid,area in zip(band['regions'],areas):
                # Positive area is an independent author target. A known
                # domain alone supports only one band; identical geometry
                # across distinct levels does not specify visible regions.
                if area is not None and area>0:band['spatial_support'][rid]='author_color_area'
                elif rid in domains and len(domain_bands[domains[rid]])==1:
                    band['spatial_support'][rid]='author_closed_domain'
        supported=sum(bool(b['spatial_support']) for b in bands)
        groups.append({'parent':parent,'bands':bands,'supported_band_count':supported})
    complete=row['scope']['kind']!='regions' or not unknown
    return {'groups':groups,'unknown_regions':unknown,'confirmed':complete and any(g['supported_band_count']>=2 for g in groups)}


def _parameter_chroma(identity,row,palette,color_plan):
    """Read back an explicit saturation preference, not an independent effect.

    A known target on the opposite existing preset's side is contrary
    evidence. A mixed or unknown frame does not pretend to be a measured
    global saturation. An explicit frame saturation on the opposite side
    is itself contrary evidence; the lock remains untouched.
    """
    requested=BY_ID[identity].uses[0].targets['saturation']
    other=BY_ID['neutral' if identity=='high-chroma' else 'high-chroma'].uses[0].targets['saturation']
    midpoint=(requested+other)/2
    def is_opposed(value):return value<midpoint if requested>other else value>midpoint
    effective=(color_plan.get('saturation',requested) if row['scope']['kind']=='frame' else
               next((r['targets']['saturation'] for r in color_plan['local_targets']
                     if r['role']=='color_chroma' and r['scope']==row['scope']),requested))
    values={rid:c['target_saturation'] for rid,c in palette.items()}
    opposed=[rid for rid,v in values.items() if is_opposed(v)]
    excluded=is_opposed(effective) or (bool(values) and len(opposed)==len(values))
    status='deviation' if excluded else 'mixed_intent' if opposed else 'supported_reference' if values else 'intent_only'
    return {'requested_saturation':requested,
            'effective_saturation':effective,
            'comparison_reference_saturation':other,'known_target_saturations':values,
            'opposed_regions':opposed,'geometry_status':status,'evidence_kind':'parameter_preference','confirmed':not excluded}


def color_evidence(facts,graph,selections,carriers,color_plan):
    rows=[]
    for row in selections:
        identity=row['id']
        if identity not in COLOR_EVIDENCE_IDS:continue
        _,indexed,_=scope_slice(facts,row,graph['links'])
        ids=color_scope_regions(facts,row['scope'],row['roles'][0])
        palette=_active_palette(graph,ids)
        if identity in HUE_RELATIONS:result=_hue_evidence(identity,row,facts,graph,carriers,color_plan)
        elif identity=='equiluminant':result=_equiluminant(indexed,palette)
        elif identity=='color-gradation':result=_gradient(facts,graph,indexed,palette)
        elif identity=='simultaneous-contrast':result=_induction(indexed,palette)
        elif identity=='tonal-color-mapping':result=_tone(facts,palette)
        elif identity=='color-transparency':result=_transparency(indexed,palette)
        elif identity=='optical-color-mixing':result=_optical_mix(facts,graph,row,indexed,palette)
        elif identity=='color-assimilation':result=_assimilation(facts,graph,row,indexed,palette)
        elif identity=='value-bands':result=_value_bands(facts,row,ids,palette)
        elif identity in {'high-chroma','neutral'}:result=_parameter_chroma(identity,row,palette,color_plan)
        else:result=_accent(facts,palette,ids)
        rows.append({'id':identity,'scope':row['scope'],**result,'scope_note':'authored_spatial_color_relationship_not_perceived_color'})
    return rows


def color_reference_evidence(graph):
    """Compare known render targets sharing an authored intrinsic color.

    Not a material-identity inference, chromatic adaptation model or recoloring.
    """
    palette=_active_palette(graph,graph['palette']);groups={}
    for rid,c in palette.items():
        if 'intrinsic_hex' in c:groups.setdefault(c['intrinsic_hex'].upper(),[]).append(rid)
    rows=[]
    for reference,ids in sorted(groups.items()):
        if len(ids)<2:continue
        targets=[palette[r]['hex'] for r in ids]
        illumination=[palette[r].get('illumination_hex') for r in ids]
        distinct_illumination={v.upper() for v in illumination if v is not None}
        rows.append({'intrinsic_hex':reference,'regions':ids,'target_hexes':targets,
                     'illumination_hexes':illumination,
                     'illumination_varied':True if len(distinct_illumination)>1 else False if all(v is not None for v in illumination) else None,
                     'target_oklab_span':max(oklab_distance(a,b) for a,b in combinations(targets,2)),
                     'scope_note':'shared_authored_color_reference_not_material_identity_or_color_constancy'})
    return rows


def color_confirmed(row,graph):
    return next(r['confirmed'] for r in graph['color_evidence'] if r['id']==row['id'] and r['scope']==row['scope'])
