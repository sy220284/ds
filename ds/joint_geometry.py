"""Small shared, normalized geometry witness functions.

Plans and observations use the same rectangular arithmetic. This module
never supplies missing coordinates, infers a silhouette or reads an image.
"""
from math import hypot
from fractions import Fraction

EPS = 1e-12
BOX_METRICS = ("center_x", "center_y", "width_fraction", "height_fraction")


def interval(value, resolution=0.):
    """Declared rounding step, independent of an aesthetic comparison band."""
    return max(0., value-resolution/2), min(1., value+resolution/2)


def physical_problem(metrics, resolutions=None):
    """Feasibility of a partial measured rectangle, including rounding."""
    resolutions = resolutions or {}
    bounds = {}
    for size_key, center_key in (("height_fraction", "center_y"), ("width_fraction", "center_x")):
        center = metrics.get(center_key)
        if center is None:
            maximum = 1.
        else:
            lo, hi = interval(center, resolutions.get(center_key, 0.))
            best = min(hi, max(.5, lo))
            maximum = 2*min(best, 1-best)
        size = metrics.get(size_key)
        lo, hi = (0., maximum) if size is None else interval(size, resolutions.get(size_key, 0.))
        # Zero width/height or boundary centre is not a visible box.
        if size == 0 or maximum <= 0 or lo > maximum+EPS:
            return "可见外接框尺寸与中心位置不能同时成立于完整画框，请复核实测数值。"
        bounds[size_key] = lo, min(maximum, hi)
    area = metrics.get("area_fraction")
    if area is not None:
        if area <= 0:
            return "可见外接框面积为零，请复核实测数值。"
        alo, ahi = interval(area, resolutions.get("area_fraction", 0.))
        h, w = (bounds[k] for k in ("height_fraction","width_fraction"))
        if alo > h[1]*w[1]+EPS or ahi < h[0]*w[0]-EPS:
            return "外接框面积与已测尺寸或中心位置不相容，请复核实测数值。"
    return None


def containment_problem(parent_box, child_height_min):
    """A child cannot be taller than a visible required parent rectangle."""
    return child_height_min > parent_box[3] + EPS


def complete_box(metrics):
    """Exact box from all four measured axes; no fallback to planning data."""
    if not all(key in metrics for key in BOX_METRICS):
        return None
    cx, cy, w, h = (metrics[key] for key in BOX_METRICS)
    return (cx-w/2, cy-h/2, w, h)


def transformed_box(box, *, pivot, center, scale):
    """Translate and equally scale one group member around an explicit pivot."""
    x,y,w,h = box
    return (center[0] + (x-pivot[0])*scale, center[1] + (y-pivot[1])*scale, w*scale, h*scale)


def margins_problem(box, safe):
    x,y,w,h = box
    return any(gap + EPS < safe.get(side, 0.) for side,gap in
               (("left",x),("top",y),("right",1-x-w),("bottom",1-y-h)))


def overlap(first, second):
    x,y,w,h = first
    a,b,u,v = second
    return min(x+w,a+u)-max(x,a), min(y+h,b+v)-max(y,b)


def spatial_problem(kind, first, second, tolerance=0.):
    """Plan/observed rectangular relation test, not a depth or mask claim."""
    lapx,lapy = overlap(first,second)
    eps = tolerance + 1e-9   # same arithmetic tolerance as authored spatial validation
    if kind=="left_of":
        return first[0]+first[2] > second[0]+eps
    if kind=="no_overlap":
        return min(lapx,lapy)>eps
    if kind=="touch":
        return hypot(max(0.,-lapx),max(0.,-lapy))>eps or min(lapx,lapy)>eps
    if kind=="occludes":
        return min(lapx,lapy)<=eps
    return False  # depth relation requires separate evidence


def max_group_scale(box, pivot, center, safe):
    """Largest common scale at a fixed proposed center and explicit margins."""
    maximum=float("inf")
    for axis, sides in ((0,("left","right")),(1,("top","bottom"))):
        lead,trail=safe.get(sides[0],0.),1-safe.get(sides[1],0.)
        off=box[axis]-pivot[axis]
        end=box[axis]+box[axis+2]-pivot[axis]
        if not lead<=center[axis]<=trail:
            return 0.
        if off<0:
            maximum=min(maximum,(center[axis]-lead)/-off)
        if end>0:
            maximum=min(maximum,(trail-center[axis])/end)
    return maximum


def disjoint_translations(first, second, tolerance=0.):
    """Four exact candidate translations that resolve rectangular overlap."""
    x,y,w,h=first
    a,b,u,v=second
    return ((a+tolerance-x-w,0.),(a+u-tolerance-x,0.),
            (0.,b+tolerance-y-h),(0.,b+v-tolerance-y))


def outline_gap(first, second):
    lapx,lapy=overlap(first,second)
    return hypot(max(0.,-lapx),max(0.,-lapy))


def fit_group_at_scale(box, pivot, desired, center_bands, safe, preferred_scale, scale_band=(0.,float("inf"))):
    """Bounded common scale + centers for a known union, no stretch.

    Pivot must be inside the union. Each centre band is predeclared; fixed
    axes use a singleton band. No grid search or fabricated unmeasured box.
    """
    maximum=scale_band[1]
    for axis,sides in enumerate((("left","right"),("top","bottom"))):
        lead= safe.get(sides[0],0.);trail=1-safe.get(sides[1],0.)
        cl,ch=center_bands[axis]
        off=box[axis]-pivot[axis];end=off+box[axis+2]
        if not off<=0<=end or end<=off or cl>ch or trail<=lead or ch<lead or cl>trail:
            return None
        maximum=min(maximum,(trail-lead)/(end-off))
        if off<0: maximum=min(maximum,(ch-lead)/-off)
        if end>0: maximum=min(maximum,(trail-cl)/end)
    minimum=scale_band[0]
    if maximum<=0 or maximum<minimum-EPS:
        return None
    scale=min(maximum,max(minimum,preferred_scale))
    centers=[]
    for axis,sides in enumerate((("left","right"),("top","bottom"))):
        lead=safe.get(sides[0],0.);trail=1-safe.get(sides[1],0.)
        off=box[axis]-pivot[axis];end=off+box[axis+2]
        lo=max(center_bands[axis][0],lead-off*scale)
        hi=min(center_bands[axis][1],trail-end*scale)
        if lo>hi+EPS:
            return None
        centers.append(min(hi,max(lo,desired[axis])))
    return {"scale":scale,"center":centers,"max_scale":maximum,
            "union_box":list(transformed_box(box,pivot=pivot,center=centers,scale=scale))}


def rounded_box_bounds(metrics, resolutions):
    """Outer union & inner guaranteed intersection of all rounded boxes.

    Empty inner rectangles prove nothing. The outer box may extend beyond
    the frame; it is an uncertainty envelope rather than a measured box.
    """
    if not all(key in metrics for key in BOX_METRICS):
        return None,None
    outside,inside=[],[]
    for center,size in (("center_x","width_fraction"),("center_y","height_fraction")):
        cl,ch=interval(metrics[center],resolutions.get(center,0.))
        sl,sh=interval(metrics[size],resolutions.get(size,0.))
        outside.append((cl-sh/2,ch+sh/2))
        inside.append((ch-sl/2,cl+sl/2))
    def box(edges):
        x,right=edges[0];y,bottom=edges[1]
        return (x,y,right-x,bottom-y) if right>x and bottom>y else None
    return box(outside),box(inside)


def union_covers_edges(target, occluders, eps=1e-9):
    """Exact rectangular union coverage on edge coordinates, not pixel masks."""
    b = target
    if b[2] <= b[0] or b[3] <= b[1] or not occluders:
        return False
    clipped = []
    for a in occluders:
        x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
        if x1 > x0 and y1 > y0:
            clipped.append((x0, y0, x1, y1))
    # Every vertical strip has an unchanged covering set. Merge intervals
    # before checking it, so overlap between occluders is never counted twice.
    if not clipped:
        return False
    edges = sorted({b[0], b[2], *(x for row in clipped for x in (row[0], row[2]))})
    for left, right in zip(edges, edges[1:]):
        if right - left <= eps:
            continue
        intervals = sorted((y0, y1) for x0, y0, x1, y1 in clipped if x0 <= left and right <= x1)
        covered = b[1]
        for start, end in intervals:
            if start > covered + eps:
                break
            covered = max(covered, end)
        if covered < b[3] - eps:
            return False
    return True



def union_covers_box(target, occluders):
    """Apply the authored spatial rectangle coverage rule to measured boxes."""
    def edges(box):
        x, y, w, h = box
        return x, y, x+w, y+h
    return union_covers_edges(edges(target), [edges(box) for box in occluders])


# Full-figure height corresponds to a complete visible body envelope. These
# are the existing hard admission limits, not an aesthetic scale estimate.

_RANGE_OPERATORS = frozenset(("interval","exclude_interval","gte","lte","gt","lt"))


def ranged_height(constraint):
    return constraint is not None and constraint.operator in _RANGE_OPERATORS


def approximate_height(constraint):
    return (constraint is not None and constraint.operator=="approx"
            and constraint.lower is not None and constraint.lower == constraint.upper)


def design_height_claim(constraint):
    return ranged_height(constraint) or approximate_height(constraint)


def _band_intersection(a,b):
    lo,hi=max(a[0],b[0]),min(a[1],b[1])
    left=(a[2] if lo==a[0] else True) and (b[2] if lo==b[0] else True)
    right=(a[3] if hi==a[1] else True) and (b[3] if hi==b[1] else True)
    return (lo,hi,left,right) if lo<hi or lo==hi and left and right else None


def height_domains(constraints, *, allow_nominal=False):
    """Intersect exact author bounds before geometry. None means unsupported.

    Rational endpoints stay exact while testing domain feasibility. Closed
    or open bounds and negative intervals remain distinct, even when a
    resulting connected component happens to have zero width. A nominal
    approximate target is admitted as a design point only when explicitly
    requested by the caller, never as an author measurement interval.
    """
    low,high=Fraction(1,100),Fraction(98,100)
    bands=[(low,high,True,True)]
    for c in constraints:
        if c is None:
            return None
        op,a,b=c.operator,c.lower,c.upper
        if (op in ("exact","interval") or allow_nominal and approximate_height(c)) and a is not None and b is not None:
            choices=[(a,b,True,True)]
        elif op in ("gte","gt") and a is not None:
            choices=[(a,high,op=="gte",True)]
        elif op in ("lte","lt") and b is not None:
            choices=[(low,b,True,op=="lte")]
        elif op=="exclude_interval" and a is not None and b is not None:
            choices=[(low,a,True,False),(b,high,False,True)]
        elif op=="exclude" and a is not None:
            # Preserve the historical exact-exclusion tolerance. A negative
            # interval, unlike an excluded point, has no added tolerance.
            radius=Fraction("0.0050001")
            choices=[(low,a-radius,True,False),(a+radius,high,False,True)]
        else:
            return None
        bands=[result for first in bands for second in choices
               if (result:=_band_intersection(first,second)) is not None]
    return [[float(lo),float(hi),left,right] for lo,hi,left,right in bands]


def height_in_domain(value,bands):
    return any((value>=lo-EPS if closed_lo else value>lo+EPS) and
               (value<=hi+EPS if closed_hi else value<hi-EPS)
               for lo,hi,closed_lo,closed_hi in bands)


def choose_height(bands, preferred, maximum, minimum=.01):
    """Nearest feasible design scale; a strict edge needs an interior design.

    The preferred scale is a prior, not an authored point. No arbitrary
    tolerance for approximate wording and no midpoint treated as author fact.
    """
    candidates=[]
    for lo,hi,closed_lo,closed_hi in bands:
        a,b=max(lo,minimum),min(hi,maximum)
        if a>b+EPS:
            continue
        value=min(b,max(a,preferred))
        if not height_in_domain(value,[(lo,hi,closed_lo,closed_hi)]):
            if b-a<=2*EPS:
                continue
            # An interior design choice close to the preferred edge, at
            # most the existing one-percent frame margin from that edge.
            # This step is not an author tolerance or an inferred constraint.
            step=min(.01,(b-a)/2)
            value=a+step if preferred<=a else b-step
        if height_in_domain(value,[(lo,hi,closed_lo,closed_hi)]):
            candidates.append(value)
    return min(candidates,key=lambda h:abs(h-preferred),default=None)
