"""Optional offline measurements of explicit, aligned image and mask pixels.

No detection, crop, resampling, model scoring or aesthetic prediction.
"""
import argparse
import io
import json
import math
import re
from functools import lru_cache
from PIL import Image, ImageCms

MAX_PIXELS=20_000_000


def _check_grid(im):
    if im.width*im.height>MAX_PIXELS:
        raise ValueError('image exceeds 20 million pixels')
    if im.getexif().get(274,1)!=1:
        raise ValueError('supply upright image and masks on the same pixel grid')


def _mask(path):
    with Image.open(path) as im:
        _check_grid(im)
        if im.format!='PNG' or im.mode not in ('1','L') or 'transparency' in im.info:
            raise ValueError('mask must be an opaque binary PNG in 1 or L mode')
        im.load()
        data=im.convert('L').tobytes()
        if data.count(0)+data.count(255)!=len(data):
            raise ValueError('mask must contain only 0 and 255; no inferred threshold')
        return im.size,data


def _require_size(actual,expected):
    if actual!=expected:
        raise ValueError('image and masks must be on the same pixel grid; no resampling')


def _boundary(m,i,x,y,w,h):
    return bool(m[i] and (x==0 or x==w-1 or y==0 or y==h-1
                         or not (m[i-1] and m[i+1] and m[i-w] and m[i+w])))


def mask_observation(target_path,observed_path,protected_path=None):
    """Compare two human/externally annotated binary masks on the same grid."""
    size,target=_mask(target_path);osize,observed=_mask(observed_path)
    _require_size(osize,size)
    protected=None
    if protected_path is not None:
        psize,protected=_mask(protected_path);_require_size(psize,size)
        if not protected.count(255):
            raise ValueError('protected mask is empty')
    w,h=size
    nt,no=target.count(255),observed.count(255)
    if nt==0:raise ValueError('target mask is empty')
    intersection=tx=ty=ox=oy=pvisible=bi=bu=0
    for i,(t,o) in enumerate(zip(target,observed)):
        if t or o:
            y,x=divmod(i,w)
            if t:tx+=x;ty+=y
            if o:ox+=x;oy+=y
            if t and o:intersection+=1
            tb=_boundary(target,i,x,y,w,h);ob=_boundary(observed,i,x,y,w,h)
            bi+=tb and ob;bu+=tb or ob
        if protected is not None and protected[i]:
            if not t:raise ValueError('protected mask must be a subset of target')
            if o:pvisible+=1
    result={'target_area_fraction':nt/(w*h),'observed_area_fraction':no/(w*h),
            'retained_fraction':intersection/nt,'iou':intersection/(nt+no-intersection),
            'boundary_iou':bi/bu,
            'added_fraction':(no-intersection)/no if no else None,
            # Pixel centers have the same +0.5 offset on aligned grids.
            'centroid_dx':abs(tx/nt-ox/no)/w if no else None,
            'centroid_dy':abs(ty/nt-oy/no)/h if no else None,
            'scope':'explicit_binary_masks_same_grid_not_inferred_visibility'}
    if protected is not None:result['protected_visible_fraction']=pvisible/protected.count(255)
    return result


def _rgb(path):
    with Image.open(path) as im:
        _check_grid(im)
        if im.format not in ('PNG','JPEG') or im.mode!='RGB' or 'transparency' in im.info:
            raise ValueError('supply opaque 8-bit RGB PNG or JPEG')
        if im.format=='PNG':
            with open(path,'rb') as f:header=f.read(25)
            if len(header)!=25 or header[24]!=8:
                raise ValueError('supply opaque 8-bit RGB PNG or JPEG')
        im.load()
        profile=im.info.get('icc_profile')
        if profile:
            try:
                # Convert the tagged opaque image to sRGB; masks remain on
                # exactly the same raster and no disk content is rewritten.
                converted=ImageCms.profileToProfile(im,ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                                   ImageCms.createProfile('sRGB'),outputMode='RGB')
            except (ImageCms.PyCMSError, OSError, ValueError) as exc:
                raise ValueError('unsupported or invalid ICC profile') from exc
            return im.size,converted.tobytes(),'icc_converted_to_srgb'
        # Explicit nonstandard PNG gamma/chromaticity is not assumed sRGB.
        gamma=im.info.get('gamma')
        if gamma is not None and 'srgb' not in im.info and not math.isclose(gamma,.45455,abs_tol=.001):
            raise ValueError('untagged nonstandard PNG gamma; supply sRGB export')
        chromaticity=im.info.get('chromaticity')
        if chromaticity and 'srgb' not in im.info:
            srgb=(.3127,.3290,.64,.33,.30,.60,.15,.06)
            if len(chromaticity)!=8 or any(abs(x-y)>.001 for x,y in zip(chromaticity,srgb)):
                raise ValueError('untagged nonstandard PNG chromaticity; supply sRGB export')
        return im.size,im.tobytes(),'declared_srgb' if 'srgb' in im.info else 'assumed_srgb'


def _linear(x):
    x=x/255
    return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4


LINEAR=tuple(_linear(i) for i in range(256))


def _f(v):
    d=6/29
    return v**(1/3) if v>d**3 else v/(3*d*d)+4/29


@lru_cache(maxsize=8192)
def _lab(r,g,b):
    r,g,b=LINEAR[r],LINEAR[g],LINEAR[b]
    # IEC sRGB linear RGB -> CIE XYZ (D65); D65 white-normalized Lab.
    x=(.4124564*r+.3575761*g+.1804375*b)/.95047
    y=.2126729*r+.7151522*g+.0721750*b
    z=(.0193339*r+.1191920*g+.9503041*b)/1.08883
    fx,fy,fz=_f(x),_f(y),_f(z)
    return (min(100,max(0,116*fy-16)),500*(fx-fy),200*(fy-fz)),.2126*r+.7152*g+.0722*b


def _delta(a,b):
    return math.dist(a,b)


def _quantile(hist,n,q):
    # Nearest-rank quantiles on 0.1-L* bins; no unstated interpolation.
    rank=max(1,math.ceil(n*q));total=0
    for i,k in enumerate(hist):
        total+=k
        if total>=rank:return i/10
    raise AssertionError('nonempty histogram must have quantile')


def _region(data,mask):
    n=mask.count(255)
    if n==0:raise ValueError('region mask is empty')
    sl=sa=sb=sy=0.;hist=[0]*1001
    for i,m in enumerate(mask):
        if not m:continue
        j=3*i;(l,a,b),y=_lab(data[j],data[j+1],data[j+2])
        sl+=l;sa+=a;sb+=b;sy+=y
        hist[min(1000,max(0,round(l*10)))]+=1
    mean=(sl/n,sa/n,sb/n)
    hue=math.degrees(math.atan2(mean[2],mean[1]))%360 if math.hypot(mean[1],mean[2])>=.1 else None
    return mean,sy/n,hue,round(_quantile(hist,n,.9)-_quantile(hist,n,.1),1),n


def region_color_observation(image_path,region_path,target_hex=None,reference_path=None):
    """Measure a declared image region; optional target/reference comparisons."""
    size,data,encoding=_rgb(image_path);msize,mask=_mask(region_path)
    _require_size(msize,size)
    if target_hex is not None and (not isinstance(target_hex,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',target_hex)):
        raise ValueError('target must be explicit sRGB #RRGGBB')
    mean,y,hue,contrast,n=_region(data,mask)
    result={'sample_pixels':n,'mean_lab':[round(v,6) for v in mean],
            'mean_hue_deg':round(hue,6) if hue is not None else None,
            'mean_relative_luminance':round(y,6),'lightness_p90_minus_p10':contrast,
            'color_encoding':encoding,'scope':'measured_srgb_d65_lab_not_aesthetic_score'}
    if target_hex is not None:
        reference,_=_lab(*(int(target_hex[i:i+2],16) for i in (1,3,5)))
        result['target_delta_e76']=round(_delta(mean,reference),6)
    if reference_path is not None:
        rsize,rmask=_mask(reference_path);_require_size(rsize,size)
        ref,*_=_region(data,rmask)
        result['reference_delta_e76']=round(_delta(mean,ref),6)
        result['reference_lightness_difference']=round(mean[0]-ref[0],6)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    s=p.add_subparsers(dest='kind',required=True)
    m=s.add_parser('mask');m.add_argument('target');m.add_argument('observed');m.add_argument('--protected')
    c=s.add_parser('color');c.add_argument('image');c.add_argument('region');c.add_argument('--target');c.add_argument('--reference')
    a=p.parse_args()
    try:
        value=(mask_observation(a.target,a.observed,a.protected) if a.kind=='mask'
               else region_color_observation(a.image,a.region,a.target,a.reference))
    except (ValueError,OSError,Image.DecompressionBombError) as exc:
        p.error(str(exc))
    print(json.dumps(value,ensure_ascii=False,allow_nan=False))


if __name__=='__main__':
    main()
