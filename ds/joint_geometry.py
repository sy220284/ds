"""Small shared, normalized geometry witness functions.

Plans and observations use the same rectangular arithmetic. This module
never supplies missing coordinates, infers a silhouette or reads an image.
"""
from math import hypot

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
