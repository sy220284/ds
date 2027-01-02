"""One sRGB design-color math path, not a simulation of pigment or perception."""
from __future__ import annotations
from fractions import Fraction
import math


def rgb8(hex_color):
    return tuple(int(hex_color[i:i+2],16) for i in (1,3,5))


def rgb(hex_color):
    return tuple(v/255 for v in rgb8(hex_color))


def _hue_fraction(channels):
    r,g,b=channels;mx=max(channels);d=mx-min(channels)
    if not d:return None
    sector=Fraction(g-b,d) if mx==r else Fraction(b-r,d)+2 if mx==g else Fraction(r-g,d)+4
    return (sector*60)%360


def active_color_has_hue(color):
    """Known visible authored chromatic target; no intrinsic/light inference."""
    return 'hex' in color and color.get('area')!=0 and _hue_fraction(rgb8(color['hex'])) is not None


def color_target_active(palette,rid):
    """Declared final color with no explicit zero area; never a pixel measure."""
    return rid in palette and palette[rid].get('area')!=0


def palette_groups(regions,palette,ids):
    """Known active target colors grouped by their own area ownership domain."""
    groups={}
    for rid in sorted(ids):
        if color_target_active(palette,rid):
            groups.setdefault(regions[rid].get('parent'),{})[rid]=palette[rid]
    return groups


def linear_channel(value):
    return value/12.92 if value<=.04045 else ((value+.055)/1.055)**2.4


def linear_rgb(hex_color):
    return tuple(linear_channel(v) for v in rgb(hex_color))


def luminance(values):
    return sum(v*w for v,w in zip(values,(.2126,.7152,.0722)))


def linear_rgb_intervals(hex_color):
    """Continuous linear-light intervals represented by each 8-bit channel."""
    # Integer half-code boundaries give adjacent channels the identical
    # float endpoint, avoiding fictitious positive gaps from v ± .5/255.
    return [(linear_channel(max(0,2*v-1)/510),linear_channel(min(510,2*v+1)/510)) for v in rgb8(hex_color)]


def luminance_interval(hex_color):
    """Relative Y interval from 8-bit rounding only, not visual tolerance."""
    channels=linear_rgb_intervals(hex_color)
    return (luminance([lo for lo,_ in channels]),luminance([hi for _,hi in channels]))


def common_interpolation_interval(a,b,overlap):
    """One shared linear-light interpolation fraction supported by all channels.

    With quantized endpoints, (1-t)A+tB spans the interpolated channel
    interval. Intersect the linear inequalities for that interval to overlap
    the authored sample's interval. This is a numeric reference, not pigment.
    """
    low,high=0.,1.
    for (a0,a1),(b0,b1),(c0,c1) in zip(*(linear_rgb_intervals(v) for v in (a,b,overlap))):
        for origin,slope,limit in ((a0,b0-a0,c1),(-a1,a1-b1,-c0)):
            # origin + slope*t <= limit
            if slope>0:high=min(high,(limit-origin)/slope)
            elif slope<0:low=max(low,(limit-origin)/slope)
            elif origin>limit:return None
    return [low,high] if low<=high and low<1 and high>0 else None


def hue_distance(a,b):
    return abs(math.remainder(a-b,360))


def rgb_distance(a,b):
    if a is None or b is None:return None
    return round(math.dist(rgb(a),rgb(b))/math.sqrt(3),6)


def hue_delta(a,b):
    if a is None or b is None:return None
    h,j=_hue_fraction(rgb8(a)),_hue_fraction(rgb8(b))
    if h is None or j is None:return None
    difference=abs(h-j)
    return round(float(min(difference,360-difference)),6)


def oklab(hex_color):
    # W3C CSS Color 4, linear sRGB -> OKLab (D65), no gamut adaptation.
    r,g,b=linear_rgb(hex_color)
    l=(.4122214708*r+.5363325363*g+.0514459929*b)**(1/3)
    m=(.2119034982*r+.6806995451*g+.1073969566*b)**(1/3)
    s=(.0883024619*r+.2817188376*g+.6299787005*b)**(1/3)
    return (.2104542553*l+.793617785*m-.0040720468*s,
            1.9779984951*l-2.428592205*m+.4505937099*s,
            .0259040371*l+.7827717662*m-.808675766*s)


def oklab_variation_squared(a,b):
    """Decompose squared OKLab difference into lightness/chroma vs hue.

    The hue term uses the distance between unit chromatic directions,
    multiplied by both chromas. Neutral targets have no hue direction.
    No arbitrary perceived-difference threshold is used.
    """
    l1,a1,b1=oklab(a);l2,a2,b2=oklab(b)
    c1=math.hypot(a1,b1) if _hue_fraction(rgb8(a)) is not None else 0.
    c2=math.hypot(a2,b2) if _hue_fraction(rgb8(b)) is not None else 0.
    tonal=(l1-l2)**2+(c1-c2)**2
    hue=c1*c2*((a1/c1-a2/c2)**2+(b1/c1-b2/c2)**2) if c1 and c2 else 0.
    return tonal,hue


def oklab_distance(a,b):
    return round(math.dist(oklab(a),oklab(b)),6) if a is not None and b is not None else None


def palette_metrics(hex_color):
    channels=rgb8(hex_color);mx=max(channels);s=(mx-min(channels))/mx if mx else 0
    h=_hue_fraction(channels);v=mx/255
    lab=oklab(hex_color)
    return {'target_relative_luminance':round(luminance(linear_rgb(hex_color)),5),
            'target_hue_deg':round(float(h),6) if h is not None else None,
            'target_saturation':round(s,5),'target_value':round(v,5),
            'target_oklab_chroma':round(math.hypot(*lab[1:]),6) if s>0 else 0.0}
