"""Lighting witnesses on existing authored receivers, not inferred image pixels."""
import math

from .light_surface_mechanisms import _positive, reachable_incidence, direct_diffuse, rim_contribution
from .face_light_evidence import face_light_witness
from .visual_relations import _ancestor_chain
from .perceptual_geometry import contact_witness, shared_contour_segments, closed_contour


WITNESSES={'soft_frontal','side_light','split_light','rim_light','shadow','negative_fill',
           'raking','soft_ambient','pattern_projection','reflection_fill','face_light'}


def _same_form(facts,graph,a,b):
    if a==b:return True
    regions=facts.regions
    pa,pb=regions[a].get('parent'),regions[b].get('parent')
    if (pa is not None and pa==pb) or a in _ancestor_chain(regions,b) or b in _ancestor_chain(regions,a):return True
    for link in facts.links:
        if {link['from'],link['to']}!={a,b} or link.get('coverage')==0:continue
        if link['kind']=='contacts' and contact_witness(link,facts,graph):return True
        if (link['kind']=='connects' and 'contour' in regions[a] and 'contour' in regions[b] and
                shared_contour_segments(regions[a]['contour'],regions[b]['contour'])):return True
    return False


def _texture_reachable(surface):
    from .visual_precision import visible_texture
    return visible_texture(surface) or surface.get('relief_height_mm',0)>0


def _dominates(component,other):
    # Dominant direction is a comparison of actual vector components; a
    # representable equality at the diagonal supports either orientation.
    return component>0 and math.nextafter(component,math.inf)>=other


def lighting_witness(evidence,row,facts,graph,regions,illumination,light_ids):
    if evidence not in WITNESSES:return None
    if evidence=='face_light':return face_light_witness(row,facts,graph,light_ids)
    source_by_id={l['id']:l for l in graph['lights']}
    key_recipe=evidence in {'soft_frontal','side_light','rim_light','split_light'}
    # A frame key recipe belongs to the actual single key, never a
    # convenient unrelated fill. A local recipe can address any source.
    active_sources={facts.key_id} if key_recipe and row['scope']['kind']=='frame' else light_ids
    if evidence=='rim_light':
        return any(e['source'] in active_sources and rim_contribution(e) for es in illumination.values() for e in es)
    entries=[(rid,e) for rid,es in illumination.items() for e in es if e['source'] in active_sources and _positive(e)]
    if key_recipe:
        if evidence=='soft_frontal':
            return any(direct_diffuse(e) and e['vector'] is not None and _dominates(e['vector'][2],abs(e['vector'][0])) and
                       source_by_id[e['source']].get('quality') in ('soft','diffuse') for _,e in entries)
        if evidence=='side_light':
            for rid,e in entries:
                v=e['vector'];normal=facts.normals[rid]
                if not direct_diffuse(e) or v is None or not _dominates(abs(v[0]),abs(v[2])):continue
                if normal is not None and normal[0]*v[0]>0:return True
                # An actual neighboring normal/incidence difference is also
                # lateral modeling evidence; a uniform flat front plane is not.
                if e['incidence_cosine'] is not None and any(
                        peer!=rid and _same_form(facts,graph,peer,rid) and direct_diffuse(f) and
                        f['source']==e['source'] and f['incidence_cosine'] is not None and
                        f['incidence_cosine']!=e['incidence_cosine'] for peer,es in illumination.items() for f in es):return True
            return False
        lit={(rid,e['source']) for rid,e in entries if direct_diffuse(e) and (reachable_incidence(e) or 0)>0}
        dark={(rid,e['source']) for rid,es in illumination.items() for e in es if direct_diffuse(e) and
              e['source'] in active_sources and reachable_incidence(e) is not None and reachable_incidence(e)<=0 and
              (reachable_incidence(e)==0 and e['active'] or e['effect_strength']==0 or e['coverage']==0)}
        return any(a!=b and u==v and _same_form(facts,graph,a,b) for a,u in lit for b,v in dark)
    if evidence=='raking':
        for rid,e in entries:
            incidence=e['incidence_cosine']
            if (direct_diffuse(e) and incidence is not None and 0<incidence and
                    math.sqrt(max(0,1-incidence*incidence))>incidence and
                    _texture_reachable(regions[rid].get('surface',{}))):return True
        return False
    if evidence=='soft_ambient':
        return any(e['role']=='ambient' and source_by_id[e['source']].get('quality') in ('soft','diffuse') for _,e in entries)
    if evidence=='reflection_fill':
        kind=row['scope']['kind'];addressed=set(regions)
        if kind=='link' and facts.links[row['scope']['ids'][0]].get('coverage')==0:return False
        # The same source can act directly as key and indirectly as fill.
        # Diffuse reflectors also serve as bounce carriers, not only mirrors.
        for rid,es in graph['illumination'].items():
            for e in es:
                if e['source'] not in light_ids or not _positive(e):continue
                for hop in e['path']:
                    if hop['interaction']!='reflection':continue
                    actor=hop['region']
                    if (kind=='light' or kind=='region' and (actor in addressed or rid in addressed) or
                            kind=='link' and {actor,rid}==addressed):return True
        return False
    shadows=[s for s in graph['shadows'] if s['active'] and s['light'] in light_ids and s['receiver'] in regions]
    if evidence=='shadow':
        return any(s['light_vector'] is not None and (s.get('edge_softness')==0 or
                   s.get('edge_softness')!=1 and source_by_id[s['light']].get('quality')=='hard') for s in shadows)
    if evidence=='pattern_projection':
        for rid,e in entries:
            carrier=e.get('pattern_source')
            if carrier is None or carrier==rid or e.get('coverage')==0:continue
            r=facts.regions[carrier]
            if (e['vector'] is not None or 'ray_points_m' in e) and ('contour' in r or _texture_reachable(r.get('surface',{}))):return True
        whole={(s['light'],s['receiver']) for s in shadows if s.get('coverage')==1}
        for s in shadows:
            if s['light_vector'] is None or s.get('coverage') is None:continue
            if 0<s['coverage']<1 and (s['light'],s['receiver']) not in whole:return True
            receiver=s['receiver']
            # A fully shadowed, expressly bounded subregion may still form a
            # pattern within its parent alongside a real lit neighboring part.
            polygon=facts.regions[receiver].get('contour',[])
            if closed_contour(polygon) and any(rid!=receiver and e['source']==s['light'] and
                    _same_form(facts,graph,rid,receiver) for rid,e in entries):return True
        return False
    if evidence=='negative_fill':
        for s in shadows:
            lamp=source_by_id[s['light']];receiver=s['receiver']
            if lamp['role'] not in ('ambient','fill') or not lamp.get('strength',0)>0 or not s.get('coverage',0)>0:continue
            if s['coverage']==1 and any(e['source']==s['light'] and direct_diffuse(e) and _positive(e)
                                        for e in graph['illumination'][receiver]):continue
            # The blocked positive fill is a real subtractive operation.
            # A surviving contribution may be from the same natural ambient
            # into a neighboring part, or another source within this form.
            compared=illumination if row['scope']['kind']=='regions' else graph['illumination']
            for rid,es in compared.items():
                if not _same_form(facts,graph,rid,receiver):continue
                if any(_positive(e) and (rid!=receiver or e['source']!=s['light']) for e in es):return True
        return False
    return None
