"""Numerical geometry of explicit visual links, never a composition score."""
import math
from fractions import Fraction
from collections import defaultdict


def _finite(fn):
    try:
        v=fn()
        return v if math.isfinite(v) else None
    except (OverflowError, ZeroDivisionError, ValueError):
        return None


def known_anchors(coords):
    """Only authored coordinate facts, not guide/technique targets."""
    return {k:r['anchor'] if r.get('anchor_source')=='author' else None for k,r in coords.items()}


def _coverage(source, target):
    # Common local origin avoids loss of tiny widths at nonzero coordinates.
    fractions=[]
    for i in (0,1):
        offset=source[i]-target[i]
        overlap=max(0,min(target[i+2],offset+source[i+2])-max(0,offset))
        fractions.append(min(1,overlap/target[i+2]))
    return math.prod(fractions),all(math.isclose(f,1,abs_tol=1e-10) for f in fractions)


def weighted_center(anchors,weights):
    """Single scale-stable position/visual-weight calculation for addressed units."""
    w=max(weights.values());den=sum(v/w for v in weights.values())
    return [sum(anchors[r][i]*(weights[r]/w) for r in weights)/den for i in (0,1)]


def area_exceeds_capacity(area,box,parent_box=None,*,local=False):
    """Compare authored area with the known box upper bound in the same domain."""
    if box is None or local and parent_box is None:return False
    width,height=map(lambda v:Fraction(str(v)),box[2:])
    capacity=width*height
    if local:
        pw,ph=map(lambda v:Fraction(str(v)),parent_box[2:])
        capacity/=pw*ph
    return Fraction(str(area))-capacity>capacity/10**9


def repeat_chains(indexed):
    """Index-preserving unbranched active repeat chains for scoped measurements."""
    incoming=defaultdict(list);outgoing=defaultdict(list);links={}
    for i,l in indexed:
        if l['kind']!='repeats' or l.get('coverage')==0:continue
        a,b=l['from'],l['to'];incoming[b].append(i);outgoing[a].append(i);links[i]=l
    for start,edges in outgoing.items():
        if incoming.get(start) or len(edges)!=1:continue
        chain=[];node=start;seen={start};valid=True
        while outgoing.get(node):
            if len(outgoing[node])!=1:
                valid=False;break
            i=outgoing[node][0];nxt=links[i]['to']
            if nxt in seen or len(incoming[nxt])!=1:
                valid=False;break
            chain.append(i);seen.add(nxt);node=nxt
        if valid:yield chain


def measure_links(regions, coords, links, aspect):
    """Return index-aligned derived measurements for explicitly authored links."""
    results=[{} for _ in links]
    anchors=known_anchors(coords)
    for i,l in enumerate(links):
        a,b=l['from'],l['to'];kind=l['kind']
        src,dst=coords[a]['box'],coords[b]['box'];pa,pb=anchors[a],anchors[b]
        m=results[i]
        if kind=='frames' and src is not None and dst is not None:
            m['target_box_coverage'],m['target_inside_source_box']=_coverage(src,dst)
        elif kind=='balances':
            ra,rb=regions[a],regions[b];parent=ra.get('parent')
            if (parent==rb.get('parent') and pa is not None and pb is not None
                    and 'weight' in ra and 'weight' in rb):
                origin=(.5,.5) if parent is None else anchors[parent]
                if origin is not None:
                    c=weighted_center({a:pa,b:pb},{a:ra['weight'],b:rb['weight']})
                    m['balance_center']=[round(v,10) for v in c]
                    y=_finite(lambda:(c[1]-origin[1])/aspect)
                    if y is not None:m['balance_offset_frame_widths']=[round(c[0]-origin[0],10),round(y,10)]
        elif kind=='repeats':
            if pa is not None and pb is not None:
                d=_finite(lambda:math.hypot(pb[0]-pa[0],(pb[1]-pa[1])/aspect))
                if d is not None:m['anchor_distance_frame_widths']=d
            if src is not None and dst is not None:
                scale=[_finite(lambda j=j:dst[j]/src[j]) for j in (2,3)]
                if all(v is not None for v in scale):m['extent_ratio']=scale
                # Compare matching left/center/right and top/center/bottom
                # positions; touching opposite edges are not alignment.
                dx=min(abs((dst[0]-src[0])+q*(dst[2]-src[2])) for q in (0,.5,1))
                dy=min(abs((dst[1]-src[1])+q*(dst[3]-src[3])) for q in (0,.5,1))
                y=_finite(lambda:dy/aspect)
                if y is not None:m['edge_alignment_error_frame_widths']=[round(dx,10),round(y,10)]
    # Only a directed repetition chain with an unambiguous beginning and end
    # supports comparing successive spacing. Branches/cycles keep pair facts.
    for chain in repeat_chains(enumerate(links)):
        for prev,cur in zip(chain,chain[1:]):
            a=results[prev].get('anchor_distance_frame_widths')
            b=results[cur].get('anchor_distance_frame_widths')
            if a is not None and b is not None and a>0:
                ratio=_finite(lambda:b/a)
                if ratio is not None:results[cur]['previous_gap_ratio']=ratio
    return results
