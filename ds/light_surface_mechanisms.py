"""Authored illumination and material mechanisms; never a renderer."""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations
import math

from .perceptual_geometry import contact_witness, shared_contour_segments


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def _unit(v):
    magnitude=math.hypot(*v)
    return [x/magnitude for x in v] if magnitude and math.isfinite(magnitude) else None


def position(facts,rid):
    return facts.regions.get(rid,{}).get('space',{}).get('position_m')


def direction_between(start,end):
    """Direction in the surface-normal convention: +z toward camera."""
    if start is None or end is None:return None
    a,b=list(map(float,start)),list(map(float,end))
    return _unit([b[0]-a[0],b[1]-a[1],a[2]-b[2]])


def source_direction(light,rid,facts):
    """An explicitly modeled isotropic point varies direction by receiver."""
    model=light.get('geometry')
    if model!='isotropic-point' and (model!='area' or light['vector'] is not None):
        return light['vector'],light['vector_source'],None
    emitter=position(facts,light.get('emitter'));receiver=position(facts,rid)
    vector=direction_between(receiver,emitter)
    distance=math.dist(emitter,receiver) if vector is not None and model=='isotropic-point' else None
    return vector,'geometry' if vector is not None else 'unbound',distance


def angular_reach(incident,light):
    # The declared angular extent bounds possible directions of an extended
    # source, not their power distribution or the actual illuminated fraction.
    size=light.get('angular_size_deg')
    if incident is None or size is None or size==0 or light.get('geometry')=='isotropic-point':return incident
    angle=max(0,math.acos(max(-1,min(1,incident)))-math.radians(size/2))
    # A tangent direction is exactly zero support, not cos(pi/2)'s
    # floating residual. No aesthetic cut-off is imposed on positive angles.
    return 0. if angle==math.pi/2 else math.cos(angle)


def reachable_incidence(effect):
    return effect.get('angular_reach_cosine',effect.get('incidence_cosine'))


def point_factor(incident,distance):
    if incident is None or distance is None:return None
    factor=max(0,incident)/distance/distance
    return factor if math.isfinite(factor) else None


def _positive(e):
    strength=e.get('effect_strength')
    if strength is None:strength=e.get('strength')
    reach=reachable_incidence(e)
    return (e['active'] and strength is not None and strength>0 and
            (e['direct'] is not True or e['kind'] not in ('diffuse','specular') or reach is None or reach>0))


def _chromaticity(hex_color):
    if hex_color is None:return None
    rgb=[int(hex_color[i:i+2],16)/255 for i in (1,3,5)]
    linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
    total=sum(linear)
    return tuple(v/total for v in linear) if total else None


def distinct_color(a,b):
    x,y=_chromaticity(a),_chromaticity(b)
    return x is not None and y is not None and any(not math.isclose(u,v,rel_tol=1e-8,abs_tol=1e-12) for u,v in zip(x,y))


def sampled_transmission_supported(effect):
    # All explicitly sampled wavelengths undergoing TIR cannot be used as
    # transmission evidence, but a finite set of samples is not the entire spectrum.
    return not any(p['interaction']=='transmission' and p.get('refraction_angles') and
                   all(w['total_internal_reflection'] for w in p['refraction_angles'])
                   for p in effect.get('transport',[]))


def _transmission_paths(effect,regions):
    from .visual_precision import surface_supports
    hops=[p for p in effect['path'] if p['interaction']=='transmission']
    return bool(hops) and sampled_transmission_supported(effect) and all(
        surface_supports(regions[p['region']].get('surface',{}),'translucent_surface') for p in hops)


def _contact(shadow,facts,graph):
    if 'contact_point' not in shadow:return False
    return any(l['kind']=='contacts' and (l['from'],l['to'])==(shadow['blocker'],shadow['receiver'])
               and l.get('contact_point')==shadow['contact_point'] and contact_witness(l,facts,graph)
               for l in facts.links)


def shadow_gap(shadow,facts,graph):
    if _contact(shadow,facts,graph):
        return {'projection_gap_m':0.,'gap_scope':'explicit_contact'}
    # An unsupported explicitly claimed contact never turns into a numeric gap.
    if 'contact_point' in shadow:return {}
    vector=shadow['light_vector'];a=position(facts,shadow['blocker']);b=position(facts,shadow['receiver'])
    if vector is None or a is None or b is None:return {}
    a,b=list(map(float,a)),list(map(float,b));delta=[b[0]-a[0],b[1]-a[1],a[2]-b[2]]
    normal=facts.normals[shadow['receiver']]
    if normal is not None:
        denominator=-_dot(vector,normal)
        gap=_dot(delta,normal)/denominator if denominator else None
        scope='ray_to_declared_receiver_plane'
    else:
        gap=-_dot(delta,vector);scope='representative_axis_gap_not_actual_plane'
    return {'projection_gap_m':gap,'gap_scope':scope} if gap is not None and math.isfinite(gap) and gap>0 else {}


def directional_shadow_witness(graph,regions,light_ids):
    return any(s['light'] in light_ids and s['blocker'] in regions and s['receiver'] in regions
               and s['active'] and s.get('light_vector') is not None for s in graph['shadows'])


def _lighting_witness(evidence,row,facts,graph,regions,illumination,light_ids):
    authored=facts.regions
    sources={l['id']:l for l in graph['lights']}
    entries=[(rid,e) for rid,es in illumination.items() for e in es if _positive(e)]
    if evidence=='motivated_light':
        return any((emitter:=sources[e['source']].get('emitter')) is not None and emitter!=rid and
                   graph['regions'][emitter]['anchor_source']=='author' and graph['regions'][emitter]['anchor'] is not None
                   for rid,e in entries)
    if evidence=='transmitted_light':
        return any(_transmission_paths(e,authored) and any(p['interaction']=='transmission' and p['region']!=rid for p in e['path'])
                   for rid,e in entries)
    shadows=[s for s in graph['shadows'] if s['active'] and s['light'] in light_ids and s['receiver'] in regions
             and s.get('coverage',0)>0 and sources[s['light']].get('strength',0)>0]
    if evidence=='colored_shadow':
        for shadow in shadows:
            rid=shadow['receiver'];source=sources[shadow['light']]
            for receiver,e in entries:
                if receiver!=rid or e['source']==shadow['light'] or e['direct'] is not True:continue
                # A whole shadow domain or provable overlap of the declared
                # coverage fractions. Unrelated lit pixels cannot prove color.
                if (shadow['coverage']==1 or shadow['coverage']+(e['coverage'] or 0)>1) and distinct_color(source.get('color_hex'),e['color_hex']):
                    return True
        return False
    if evidence=='ambient_occlusion':
        return any(sources[s['light']]['role']=='ambient' and ('contact_point' not in s or _contact(s,facts,graph)) for s in shadows)
    if evidence=='contact_hardening':
        for a,b in combinations(shadows,2):
            if a['light']!=b['light'] or not sources[a['light']].get('angular_size_deg',0)>0:continue
            ga,gb=a.get('projection_gap_m'),b.get('projection_gap_m')
            sa,sb=a.get('edge_softness'),b.get('edge_softness')
            if None not in (ga,gb,sa,sb) and (ga-gb)*(sa-sb)>0:return True
        return False
    by_source=defaultdict(list)
    for rid,e in entries:by_source[e['source']].append((rid,e))
    if evidence=='wrap_light':
        for rows in by_source.values():
            lit={rid for rid,e in rows if e['kind']=='diffuse' and e['direct'] is True and e['incidence_cosine'] is not None and e['incidence_cosine']>0}
            wrapped={rid for rid,e in rows if e['kind']=='diffuse' and e['direct'] is True and e['incidence_cosine'] is not None and e['incidence_cosine']<0 and e.get('angular_reach_cosine',0)>0}
            if lit and wrapped and any(a!=b for a in lit for b in wrapped):return True
        return False
    if evidence=='distance_falloff':
        for rows in by_source.values():
            comparable=[(rid,e['point_distance_m'],e['cosine_inverse_square']) for rid,e in rows
                        if e['kind']=='diffuse' and e['direct'] is True and e.get('cosine_inverse_square') is not None and e['cosine_inverse_square']>0]
            if any(a!=b and (d-f)*(g-h)<0 for (a,d,g),(b,f,h) in combinations(comparable,2)):return True
        return False
    if evidence=='caustics':
        from .visual_precision import surface_supports
        for rows in by_source.values():
            rays=[]
            for rid,e in rows:
                points=e.get('ray_points_m')
                path=e['path']
                if not points or not path or not sampled_transmission_supported(e):continue
                # At least one compatible specular/transmission carrier and
                # distinct recorded rays arriving at the same receiver point.
                if not all(h['interaction'] in ('transmission','reflection') and
                           surface_supports(authored[h['region']].get('surface',{}),
                                            'translucent_surface' if h['interaction']=='transmission' else 'reflective_surface')
                           for h in path):continue
                direction=direction_between(points[-2],points[-1])
                if direction is not None:rays.append((rid,points[-1],direction))
            if any(a==b and p==q and any(not math.isclose(x,y,rel_tol=1e-12,abs_tol=1e-12) for x,y in zip(u,v))
                   for (a,p,u),(b,q,v) in combinations(rays,2)):return True
        return False
    return None


def _surface_view(surface,point,projection):
    normal=surface.get('normal')
    if normal is None:return None
    view=[0,0,1] if projection=='orthographic' else (
        direction_between(point,[0,0,0]) if projection in (None,'perspective') else None)
    return max(-1,min(1,_dot(normal,view))) if view is not None else None


def _fresnel(n1,n2,cosine):
    """Exact unpolarized smooth dielectric interface, not rendered BRDF."""
    if n1==n2:return 0.
    scale=max(n1,n2);a,b=n1/scale,n2/scale
    if not a or not b:return 1.
    if cosine==1:return ((a-b)/(a+b))**2
    sine_t=(a/b)*math.sqrt(max(0,1-cosine*cosine))
    if sine_t>=1:return 1.
    t=math.sqrt(max(0,1-sine_t*sine_t))
    terms=((a*cosine,b*t),(b*cosine,a*t))
    if any(u+v==0 for u,v in terms):return None
    return .5*sum(((u-v)/(u+v))**2 for u,v in terms)


def surface_measurements(surface,point,projection,magnification):
    """Precision for authored material details; no absent device/material invented."""
    result={}
    if any(k in surface for k in ('refractive_index','angular_colors','fiber_sheen')):
        cosine=_surface_view(surface,point,projection)
        if cosine is not None:
            result['view_incidence_cosine']=cosine
            n1,n2=surface.get('surrounding_refractive_index'),surface.get('refractive_index')
            if n1 is not None and n2 is not None and surface.get('metallic')==0 and cosine>=0:
                normal,view=_fresnel(n1,n2,1.),_fresnel(n1,n2,cosine)
                if normal is not None and view is not None:
                    result['dielectric_interface']={'normal_reflectance':normal,'view_reflectance':view,
                        'scope':'unpolarized_smooth_interface_not_rendered_intensity'}
            samples=surface.get('angular_colors',[])
            if samples and cosine>=0:
                angle=math.degrees(math.acos(cosine))
                result['view_angle_deg']=angle
                sample=next((s['hex'] for s in samples if math.isclose(s['angle_deg'],angle,abs_tol=1e-10)),None)
                if sample is not None:result['angular_color_target']=sample
    if 'texture_bands' in surface:
        bands={b['period_mm']:dict(b) for b in surface['texture_bands']}
        if 'texture_period_mm' in surface and 'texture_contrast' in surface:
            p=surface['texture_period_mm'];bands.setdefault(p,{'period_mm':p,'contrast':surface['texture_contrast']})
        rows=[]
        for p,b in sorted(bands.items()):
            projected=p*magnification if magnification is not None else None
            rows.append({**b,'projected_period_mm':projected if projected is not None and math.isfinite(projected) else None})
        result['projected_texture_bands']=rows
    if 'relief_height_mm' in surface and 'texture_period_mm' in surface:
        ratio=float(surface['relief_height_mm'])/float(surface['texture_period_mm'])
        if math.isfinite(ratio):result['relief_height_to_period']=ratio
    return result


def beam_details(light,effect,regions):
    result={}
    span=light.get('angular_span_deg')
    if span is not None and span[1]>0:
        aspect=span[0]/span[1]
        if math.isfinite(aspect):result['angular_aspect']=aspect
    axis,profile=light.get('beam_axis'),light.get('beam_profile')
    points=effect.get('ray_points_m')
    if points:a,b=points[:2] # Actual emission segment, not final indirect receiver.
    elif effect.get('direct') is True:
        a=regions.get(light.get('emitter'),{}).get('space',{}).get('position_m')
        b=regions[effect['region']].get('space',{}).get('position_m')
    else:a=b=None
    if axis is not None and profile and a is not None and b is not None:
        aim=_unit(axis);direction=_unit([float(y)-float(x) for x,y in zip(a,b)])
        if aim is not None and direction is not None:
            angle=math.degrees(math.acos(max(-1,min(1,_dot(aim,direction)))))
            result['beam_off_axis_deg']=angle
            for left,right in zip(profile,profile[1:]):
                x,y=left['angle_deg'],right['angle_deg']
                if x<=angle<=y:
                    result['beam_gain_target']=left['gain']+(right['gain']-left['gain'])*(angle-x)/(y-x)
                    break
            else:
                if len(profile)==1 and angle==profile[0]['angle_deg']:result['beam_gain_target']=profile[0]['gain']
    return result


def rgb_transfer_active(path):
    # A series of explicit channel masks with disjoint support transmits
    # nothing in this declared linear working-space model even when an
    # intermediate factor is unknown. Do not use float products as zero tests.
    known=[hop['transfer_rgb'] for hop in path if 'transfer_rgb' in hop]
    return not known or any(all(rgb[i]>0 for rgb in known) for i in range(3))


def relative_rgb_transfer(effect):
    path=effect.get('path',[])
    if path and not rgb_transfer_active(path):return [0,0,0]
    if path and all('transfer_rgb' in p for p in path):
        return [math.prod(p['transfer_rgb'][i] for p in path) for i in range(3)]
    return None


def transport_details(effect,facts):
    """Explicit material, attenuation and ray geometry; not a radiance solver."""
    hits=[(p['region'],p['interaction'],p) for p in effect.get('path',[])]
    if effect['kind']=='transmission':hits.append((effect['region'],'transmission',{}))
    points=effect.get('ray_points_m')
    result=[]
    for index,(rid,kind,hop) in enumerate(hits):
        surface=facts.regions[rid].get('surface',{});detail={}
        length=hop.get('length_mm',surface.get('optical_thickness_mm'))
        absorption=surface.get('absorption_per_mm');scattering=surface.get('scattering_per_mm')
        if kind in ('transmission','scattering') and length is not None:
            if absorption is not None:detail.update(optical_length_mm=length,absorption_per_mm=absorption,absorption_transmittance=math.exp(-float(absorption)*float(length)))
            if scattering is not None:detail.update(optical_length_mm=length,scattering_per_mm=scattering,scattering_transmittance=math.exp(-float(scattering)*float(length)))
            if absorption is not None and scattering is not None:
                detail['unscattered_transmittance']=math.exp(-float(absorption)*float(length)-float(scattering)*float(length))
        if 'transfer_rgb' in hop:detail['transfer_rgb']=list(hop['transfer_rgb'])
        if kind in ('reflection','transmission') and 'intrinsic_hex' in facts.regions[rid].get('color',{}):
            detail['carrier_intrinsic_hex']=facts.regions[rid]['color']['intrinsic_hex']
        if points is not None and index+2<len(points):
            incoming=direction_between(points[index],points[index+1]);outgoing=direction_between(points[index+1],points[index+2])
            if kind=='scattering' and incoming is not None and outgoing is not None:
                cosine=max(-1,min(1,_dot(incoming,outgoing)))
                detail['scattering_angle_deg']=math.degrees(math.acos(cosine))
                g=surface.get('scattering_asymmetry')
                if g is not None and -1<g<1:
                    denominator=(g-cosine)**2+max(0,1-cosine*cosine)
                    phase=(1-g*g)/(denominator**1.5) if denominator else None
                    if phase is not None and math.isfinite(phase):detail['phase_relative_to_isotropic']=phase
            if kind=='transmission' and incoming is not None and 'dispersion' in surface and 'surrounding_refractive_index' in surface:
                normal=facts.normals[rid]
                if normal is not None:
                    cosine=max(-1,min(1,-_dot(incoming,normal)))
                    # The explicit outward normal identifies the incident side.
                    if cosine!=0:
                        sine=math.sqrt(max(0,1-cosine*cosine));outer=surface['surrounding_refractive_index']
                        samples=[]
                        for sample in surface['dispersion']:
                            inner=sample['refractive_index'];n1,n2=(outer,inner) if cosine>0 else (inner,outer)
                            transmitted=(float(n1)/float(n2))*sine if sine else 0.
                            samples.append({**sample,'transmitted_angle_deg':math.degrees(math.asin(transmitted)) if transmitted<=1 else None,
                                            'total_internal_reflection':transmitted>1})
                        detail['refraction_angles']=samples
        if kind=='scattering' and surface.get('subsurface',0)>0 and rid==effect['region']:
            detail['subsurface_return']=True
        if detail:result.append({'region':rid,'interaction':kind,**detail,'scope':'declared_single_material_path_not_rendered_radiance'})
    return result


def enrich_material_relations(facts,illumination,precision,graph):
    """Share actual boundary/illumination comparisons without inventing areas."""
    connections={}
    for link in facts.links:
        if link['kind'] not in ('contacts','connects') or link.get('coverage')==0:continue
        a,b=link['from'],link['to'];ra,rb=facts.regions[a],facts.regions[b]
        if link['kind']=='contacts' and not contact_witness(link,facts,graph):continue
        shared=shared_contour_segments(ra['contour'],rb['contour']) if 'contour' in ra and 'contour' in rb else []
        if link['kind']=='connects' and not shared:continue
        pair=tuple(sorted((a,b)));scope='authored_shared_contour' if shared else 'authored_contact_point'
        if pair not in connections or shared:connections[pair]=scope
    by_source=defaultdict(lambda:defaultdict(list))
    for rid,entries in illumination.items():
        for e in entries:
            if e['kind']=='diffuse' and e['direct'] is True:by_source[e['source']][rid].append(e)
    def author_box(rid):
        r=facts.regions[rid]
        return r.get('box',facts.constraints.get('primary_box') if r['role']=='primary' else None)
    def related(a,b):
        pa,pb=facts.regions[a].get('parent'),facts.regions[b].get('parent')
        return pa is not None and pa==pb or tuple(sorted((a,b))) in connections
    for source,entries in by_source.items():
        lit=[rid for rid,es in entries.items() if any(_positive(e) and (e.get('angular_reach_cosine',e['incidence_cosine']) or 0)>0 for e in es)]
        dark=[rid for rid,es in entries.items() if all(e.get('effect_strength')==0 or e.get('coverage')==0 for e in es)]
        for a in lit:
            ab=author_box(a)
            if ab is None:continue
            comparisons=[]
            for b in dark:
                if a==b or not related(a,b):continue
                bb=author_box(b)
                if bb is None:continue
                av,bv=ab[2]*ab[3],bb[2]*bb[3]
                comparisons.append({'lit_region':a,'other_region':b,'lit_box_area':av,'other_box_area':bv,
                    'larger_projected_side':a if av>bv else b if bv>av else None,
                    'scope':'authored_box_area_comparison_not_visible_surface_area'})
            if comparisons:
                for target in precision['lighting'][source]:
                    if target['region']==a and target['kind']=='diffuse':target['side_comparison']=comparisons
    for rid,entries in illumination.items():
        surface=facts.regions[rid].get('surface',{})
        metallic=surface.get('metallic')
        sources=sorted({e['source'] for e in entries if e['kind']=='specular' and _positive(e) and
                        (e.get('angular_reach_cosine',e['incidence_cosine']) or 0)>0})
        if metallic is not None and sources:
            precision['texture'][rid]['material_reflectance']={
                'metallic_fraction':metallic,'regime':'dielectric' if metallic==0 else 'metallic' if metallic==1 else 'mixed',
                'active_specular_sources':sources,'scope':'authored_material_response_not_rendered_highlight_color'}
    for (a,b),scope in connections.items():
        tsa,tsb=(facts.regions[r].get('surface',{}) for r in (a,b))
        if 'texture_angle_deg' not in tsa or 'texture_angle_deg' not in tsb:continue
        difference=abs(math.remainder((tsa['texture_angle_deg']%180)-(tsb['texture_angle_deg']%180),180))
        for current,other in ((a,b),(b,a)):
            precision['texture'][current].setdefault('direction_connections',[]).append({'other_region':other,
                'angle_difference_deg':difference,'scope':scope})


def _surface_witness(evidence,row,facts,graph,regions,illumination):
    from .visual_precision import surface_supports
    for rid,r in regions.items():
        surf=r.get('surface',{});data=graph['precision']['texture'][rid]
        entries=[e for e in illumination.get(rid,[]) if _positive(e)]
        # Reflected response is distinct from arbitrary bright pixel targets.
        specular=surface_supports(surf,'reflective_surface') and any(e['kind']=='specular' and
                    (e.get('angular_reach_cosine',e['incidence_cosine']) or 0)>0 for e in entries)
        cosine=data.get('view_incidence_cosine')
        if evidence=='anisotropic_specular' and specular and surf.get('anisotropy',0)>0 and 'texture_angle_deg' in surf:return True
        if evidence=='fresnel_grazing' and specular and 'dielectric_interface' in data:
            f=data['dielectric_interface']
            if f['view_reflectance']>f['normal_reflectance']:return True
        if evidence=='fiber_sheen' and surf.get('fiber_sheen',0)>0 and cosine is not None and 0<=cosine<1 and any(
                e['kind'] in ('diffuse','specular') and (e.get('angular_reach_cosine',e['incidence_cosine']) or 0)>0 for e in entries):return True
        if evidence=='dual_lobe_highlight' and specular and surf.get('coat_strength',0)>0 and 'roughness' in surf and 'coat_roughness' in surf and surf['roughness']!=surf['coat_roughness']:return True
        if evidence=='angle_dependent_color' and entries and 'view_angle_deg' in data:
            samples=surf['angular_colors'];angle=data['view_angle_deg']
            if samples[0]['angle_deg']<=angle<=samples[-1]['angle_deg'] and any(distinct_color(a['hex'],b['hex']) for a,b in combinations(samples,2)):return True
        if evidence=='multiscale_texture' and len({b['period_mm'] for b in data.get('projected_texture_bands',[]) if b['contrast']>0})>=2:return True
        if evidence=='thickness_absorption' and surface_supports(surf,'translucent_surface'):
            # The addressed material can be a traversed carrier rather than
            # the final illuminated receiver; retain the actual path relation.
            if any(p['region']==rid and p['interaction']=='transmission' and p.get('absorption_per_mm',0)>0
                   for es in graph['illumination'].values() for e in es if _positive(e) and sampled_transmission_supported(e)
                   for p in e.get('transport',[])):return True
    return False


def advanced_witness(evidence,row,facts,graph,regions,illumination,light_ids):
    """Return None for a responsibility owned by the pre-existing engine."""
    if evidence in {'motivated_light','transmitted_light','colored_shadow','ambient_occlusion',
                    'contact_hardening','wrap_light','distance_falloff','caustics'}:
        return _lighting_witness(evidence,row,facts,graph,regions,illumination,light_ids)
    if evidence=='pattern_projection':
        from .visual_precision import surface_supports
        for rid,entries in illumination.items():
            for e in entries:
                carrier=e.get('pattern_source')
                if carrier is None or carrier==rid or not _positive(e) or e.get('coverage',0)==0:continue
                r=facts.regions[carrier]
                if (e['vector'] is not None or 'ray_points_m' in e) and ('contour' in r or surface_supports(r.get('surface',{}),'texture_surface')):return True
        return directional_shadow_witness(graph,regions,light_ids)
    if evidence=='scattering' and facts.available.get('scattering_medium') is True:
        if any(_positive(e) and any('scattering_angle_deg' in p for p in e.get('transport',[]))
               for es in illumination.values() for e in es):return True
    if evidence in {'diffuse','transmission'}:
        from .visual_precision import surface_supports
        carrier='diffuse_surface' if evidence=='diffuse' else 'translucent_surface'
        if any(surface_supports(regions[rid].get('surface',{}),carrier) and any(
                   _positive(e) and e['kind']=='diffuse' and any(p.get('subsurface_return') for p in e.get('transport',[])) for e in es)
               for rid,es in illumination.items()):return True
    if evidence=='texture_direction' and row['scope']['kind']=='regions':
        return len(regions)>=2 and all(any(c['other_region'] in regions for c in graph['precision']['texture'][rid].get('direction_connections',[])) for rid in regions)
    if evidence in {'anisotropic_specular','fresnel_grazing','fiber_sheen','dual_lobe_highlight',
                    'angle_dependent_color','multiscale_texture','thickness_absorption'}:
        return _surface_witness(evidence,row,facts,graph,regions,illumination)
    return None
