"""Address authored carriers once for selection, coordination and evidence."""
from .decision_catalog import BY_ID


def link_applies(identity, link):
    # A composition tag assigns a specific composition role. It does not
    # erase the same link's geometric facts for other visual axes.
    return BY_ID[identity].axis!='composition' or link.get('technique',identity)==identity


def color_scope_regions(facts,scope,role):
    """Color targets and witnesses address the same authored participants."""
    kind=scope['kind'];ids=scope['ids']
    if kind=='frame':return set(facts.regions)
    if kind!='link':return set(ids)
    links=[facts.links[i] for i in ids]
    regions={l[k] for l in links for k in ('from','to')}
    if role=='pictorial_transparency':
        # Only the chosen pictorial-overlap relation identifies a third
        # participant. Other local techniques cannot borrow that region.
        regions.update(l['color_overlap'] for l in links if l['kind']=='color-overlap')
    return regions


def scope_slice(facts, row, links=None, *, neighbors=()):
    """Return addressed region/light IDs and index-preserving links.

    A single-region mechanism may explicitly use an incident relation as
    comparison context. It does not thereby select its neighbor's targets.
    Group scopes never expand implicitly.
    """
    kind,ids=row['scope']['kind'],set(row['scope']['ids'])
    links=facts.links if links is None else links
    indexed=[(i,links[i]) for i in sorted(ids)] if kind=='link' else list(enumerate(links))
    region_ids=set(facts.regions)
    light_ids=set(facts.lights)
    if kind in {'region','regions'}:
        region_ids=ids
        indexed=[(i,l) for i,l in indexed if {l['from'],l['to']}<=ids
                 or kind=='region' and l['kind'] in neighbors and
                 (l['from'] in ids or l['kind']!='mirror' and l['to'] in ids)]
    elif kind=='link':
        region_ids={l[k] for _,l in indexed for k in ('from','to')}
    elif kind=='light':
        light_ids=ids
        region_ids={e['region'] for lid in ids for e in facts.lights[lid].get('effects',[])}
        region_ids.update(r for s in facts.shadows if s['light'] in ids for r in (s['blocker'],s['receiver']))
        indexed=[(i,l) for i,l in indexed if {l['from'],l['to']}<=region_ids]
    return region_ids,[(i,l) for i,l in indexed if link_applies(row['id'],l)],light_ids
