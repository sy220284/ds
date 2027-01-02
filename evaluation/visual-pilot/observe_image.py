"""Optional offline measurements of explicit, aligned image and mask pixels.

No detection, crop, resampling, model scoring or aesthetic prediction.
"""
import argparse
import hashlib
from pathlib import Path
import io
import json
import math
import re
from functools import lru_cache
from pilot_review import geometry_observation, canvas_observation
from PIL import Image, ImageCms

MAX_PIXELS=20_000_000


def _check_grid(im):
    if im.format=='PNG' and im.n_frames!=1:raise ValueError('supply one explicit image frame')
    if im.width*im.height>MAX_PIXELS:
        raise ValueError('image exceeds 20 million pixels')
    if im.getexif().get(274,1)!=1:
        raise ValueError('supply upright image and masks on the same pixel grid')


def _mask_bytes(raw):
    with Image.open(io.BytesIO(raw)) as im:
        _check_grid(im)
        if im.format!='PNG' or im.mode not in ('1','L') or 'transparency' in im.info:
            raise ValueError('mask must be an opaque binary PNG in 1 or L mode')
        im.load()
        data=im.convert('L').tobytes()
        if data.count(0)+data.count(255)!=len(data):
            raise ValueError('mask must contain only 0 and 255; no inferred threshold')
        return im.size,data


def _mask(path):
    return _mask_bytes(Path(path).read_bytes())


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
    return _mask_metrics(size,target,observed,protected)


def _mask_metrics(size,target,observed,protected=None):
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


def _rgb_bytes(raw):
    with Image.open(io.BytesIO(raw)) as im:
        _check_grid(im)
        if im.format not in ('PNG','JPEG') or im.mode!='RGB' or 'transparency' in im.info:
            raise ValueError('supply opaque 8-bit RGB PNG or JPEG')
        if im.format=='PNG':
            if raw[24]!=8:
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


def _rgb(path):
    return _rgb_bytes(Path(path).read_bytes())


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
    ref=None
    if reference_path is not None:
        rsize,ref=_mask(reference_path);_require_size(rsize,size)
    return _color_metrics(data,mask,encoding,target_hex,ref)


def _color_metrics(data,mask,encoding,target_hex=None,reference=None):
    if target_hex is not None and (not isinstance(target_hex,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',target_hex)):
        raise ValueError('target must be explicit sRGB #RRGGBB')
    mean,y,hue,contrast,n=_region(data,mask)
    result={'sample_pixels':n,'mean_lab':[round(v,6) for v in mean],
            'mean_hue_deg':round(hue,6) if hue is not None else None,
            'mean_relative_luminance':round(y,6),'lightness_p90_minus_p10':contrast,
            'color_encoding':encoding,'scope':'measured_srgb_d65_lab_not_aesthetic_score'}
    if target_hex is not None:
        target,_=_lab(*(int(target_hex[i:i+2],16) for i in (1,3,5)))
        result['target_delta_e76']=round(_delta(mean,target),6)
    if reference is not None:
        ref,*_=_region(data,reference)
        result['reference_delta_e76']=round(_delta(mean,ref),6)
        result['reference_lightness_difference']=round(mean[0]-ref[0],6)
    return result


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _mask_box(size, mask):
    bounds=Image.frombytes('L',size,mask).getbbox()
    if bounds is None:return None
    x,y,right,bottom=bounds;w,h=size
    return [x/w,y/h,(right-x)/w,(bottom-y)/h]


def _boundary_contrast(size,data,a,b):
    """Measure only adjacent, exclusive annotation pixels, not all-region means."""
    w,h=size;n=0;lightness=delta=0.
    for i,m in enumerate(a):
        if not m or b[i]:continue
        y,x=divmod(i,w)
        neighbors=(i-1 if x else -1,i+1 if x+1<w else -1,
                   i-w if y else -1,i+w if y+1<h else -1)
        lab=None
        for j in neighbors:
            if j<0 or not b[j] or a[j]:continue
            if lab is None:lab,_=_lab(*data[3*i:3*i+3])
            other,_=_lab(*data[3*j:3*j+3])
            n+=1;lightness+=abs(lab[0]-other[0]);delta+=_delta(lab,other)
    return {'sample_pairs':n,'mean_lightness_difference':round(lightness/n,6) if n else None,
            'mean_delta_e76':round(delta/n,6) if n else None,
            'scope':'adjacent_exclusive_mask_pixels_not_perceptual_edge_score'}


def decision_evidence(decision_path,image_path,annotations_path):
    """Bind external pixel measurements to one independently replayed DS plan."""
    # Only this optional mode consumes an installed DS; mask/color stay independent.
    from ds.cli import parse_json
    from ds.decision_engine import validate,validate_report
    decision_raw=Path(decision_path).read_bytes();source=parse_json(decision_raw.decode('utf-8'))
    if isinstance(source,dict) and 'options' in source:
        verification=validate_report(source)
    else:
        verification=validate(source)
    if verification['status']=='invalid':raise ValueError('design failed DS validation: '+json.dumps(verification,ensure_ascii=False))
    plan=source['options'][0] if 'options' in source else source
    graph=plan.get('relations',{})
    regions=graph.get('regions',{});palette=graph.get('palette',{})
    annotations_path=Path(annotations_path);annotations_raw=annotations_path.read_bytes()
    annotations=parse_json(annotations_raw.decode('utf-8'))
    if not isinstance(annotations,dict) or not annotations or annotations.keys()-regions.keys():
        raise ValueError('annotations must name existing decision region IDs')
    image_raw=Path(image_path).read_bytes();size,data,encoding=_rgb_bytes(image_raw)
    target_ratio=plan['decisions']['composition']['aspect_ratio']
    canvas=canvas_observation(*size,target_ratio)
    result={};boundary_masks={}
    boundary_regions={rid for l in graph.get('links',[]) if l['kind']=='separates' for rid in (l['from'],l['to'])}
    def read_mask(filename):
        raw=(annotations_path.parent/filename).read_bytes()
        msize,mask=_mask_bytes(raw);_require_size(msize,size)
        return mask,_sha(raw)
    for rid,entry in annotations.items():
        if (not isinstance(entry,dict) or set(entry)-{'observed','target'}
                or 'observed' not in entry or any(not isinstance(v,str) or not v for v in entry.values())):
            raise ValueError('each region needs observed mask and optional target mask: '+rid)
        observed,observed_hash=read_mask(entry['observed'])
        if rid in boundary_regions:boundary_masks[rid]=observed
        row={'observed_mask_sha256':observed_hash,'observed_area_fraction':observed.count(255)/(size[0]*size[1])}
        observed_box=_mask_box(size,observed)
        design_box=regions[rid].get('box')
        design_anchor=regions[rid].get('anchor')
        design_height=graph['geometry']['visible_height'] if regions[rid]['role']=='primary' else None
        def compare(bbox):
            return geometry_observation(design_box,bbox,target_anchor=design_anchor,target_height=design_height)
        geometry={'design_box':design_box,'design_anchor':design_anchor,'design_height':design_height,
                  'observed_box':observed_box,'observed_vs_design':compare(observed_box),
                  'scope':'normalized_bounding_boxes_not_mask_overlap'}
        if 'target' in entry:
            target,target_hash=read_mask(entry['target'])
            row.update(target_mask_sha256=target_hash,mask=_mask_metrics(size,target,observed))
            target_box=_mask_box(size,target)
            geometry.update(target_box=target_box,target_vs_design=compare(target_box))
        row['geometry']=geometry
        if observed.count(255):
            row['color']=_color_metrics(data,observed,encoding,palette.get(rid,{}).get('hex'))
        result[rid]=row
    separations=[]
    for link in graph.get('links',[]):
        a,b=link['from'],link['to']
        if link['kind']!='separates' or a not in result or b not in result:continue
        x,y=result[a].get('color'),result[b].get('color')
        if x is None or y is None:continue
        separations.append({'from':a,'to':b,'measured_delta_e76':round(_delta(x['mean_lab'],y['mean_lab']),6),
            'measured_luminance_difference':round(abs(x['mean_relative_luminance']-y['mean_relative_luminance']),6),
            'target_luminance_difference':link.get('target_luminance_difference'),
            'boundary':_boundary_contrast(size,data,boundary_masks[a],boundary_masks[b])})
    return {'decision_sha256':_sha(decision_raw),'image_sha256':_sha(image_raw),'annotation_sha256':_sha(annotations_raw),
            'design_status':verification['status'],'image_size':list(size),'canvas':canvas,'regions':result,'separations':separations,
            'image_quality':'not_inspected','scope':'external_pixel_evidence_bound_to_replayed_design_not_aesthetic_score'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    s=p.add_subparsers(dest='kind',required=True)
    m=s.add_parser('mask');m.add_argument('target');m.add_argument('observed');m.add_argument('--protected')
    c=s.add_parser('color');c.add_argument('image');c.add_argument('region');c.add_argument('--target');c.add_argument('--reference')
    e=s.add_parser('evidence');e.add_argument('decision');e.add_argument('image');e.add_argument('annotations')
    a=p.parse_args()
    try:
        if a.kind=='mask':value=mask_observation(a.target,a.observed,a.protected)
        elif a.kind=='color':value=region_color_observation(a.image,a.region,a.target,a.reference)
        else:value=decision_evidence(a.decision,a.image,a.annotations)
    except (ValueError,OSError,Image.DecompressionBombError) as exc:
        p.error(str(exc))
    print(json.dumps(value,ensure_ascii=False,allow_nan=False))


if __name__=='__main__':
    main()
