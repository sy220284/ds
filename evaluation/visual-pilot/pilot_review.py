"""Offline, external experiment utilities; no DS runtime imports or image mutation."""
import argparse, collections, hashlib, json, math, pathlib, random, io, re, secrets, struct
from fractions import Fraction
from PIL import Image, ImageOps, ImageCms

def ratio_error(w,h,ratio):
    a,b=map(float,re.split(r'[:：/]',ratio))
    if not all(math.isfinite(x) and x>0 for x in (w,h,a,b)):raise ValueError('invalid ratio or dimension')
    target=a/b
    if not math.isfinite(target) or target<=0:raise ValueError('ratio cannot be represented')
    error=abs((w/h)/target-1)
    if not math.isfinite(error):raise ValueError('ratio error cannot be represented')
    return error

def canvas_observation(w,h,ratio):
    error=ratio_error(w,h,ratio)
    a,b=map(Fraction,re.split(r'[:：/]',ratio))
    return {'target_aspect_ratio':ratio,'native_exact':w*b==h*a,
            'relative_error':error,'within_initial_tolerance':error<=.01}


def geometry_observation(target, observed, *, target_anchor=None, target_height=None):
    """Compare explicit known extents and centers; never infer unknown width."""
    if observed is None:return None
    # A partially known box carries only its explicit extent and computable
    # center; the missing width/height never becomes a full-box pass.
    target_width=None
    if target is not None and isinstance(target,(tuple,list)) and len(target)==4 and None in target:
        x,y,w,h=target
        target_width=w
        if target_height is None:target_height=h
        if target_anchor is None:
            target_anchor=[x+w/2 if x is not None and w is not None else None,
                           y+h/2 if y is not None and h is not None else None]
        target=None
    if target is None and target_anchor is None and target_height is None and target_width is None:return None
    for box in (target,observed) if target is not None else (observed,):
        if (not isinstance(box,(list,tuple)) or len(box)!=4 or
            any(not isinstance(x,(int,float)) or isinstance(x,bool) or not math.isfinite(x) for x in box) or
            min(box)<0 or min(box[2:])<=0 or box[0]+box[2]>1.000001 or box[1]+box[3]>1.000001):
            raise ValueError('invalid normalized box')
    if target is None:
        return {'width_error':abs(target_width-observed[2]) if target_width is not None else None,'height_error':abs(target_height-observed[3]) if target_height is not None else None,
                'center_dx':abs(target_anchor[0]-observed[0]-observed[2]/2) if target_anchor is not None and target_anchor[0] is not None else None,
                'center_dy':abs(target_anchor[1]-observed[1]-observed[3]/2) if target_anchor is not None and target_anchor[1] is not None else None,
                'iou':None,'within_initial_tolerance':None}
    dx=abs((target[0]+target[2]/2)-(observed[0]+observed[2]/2))
    dy=abs((target[1]+target[3]/2)-(observed[1]+observed[3]/2))
    dw=abs(target[2]-observed[2]);dh=abs(target[3]-observed[3])
    # Measure box overlap, not mask overlap or perceptual quality. Translate
    # to a common local origin before subtraction to preserve small extents.
    ox,oy=observed[0]-target[0],observed[1]-target[1]
    iw=max(0,min(target[2],ox+observed[2])-max(0,ox))
    ih=max(0,min(target[3],oy+observed[3])-max(0,oy))
    sw=max(target[2],observed[2]);sh=max(target[3],observed[3])
    intersection=(iw/sw)*(ih/sh)
    union=(target[2]/sw)*(target[3]/sh)+(observed[2]/sw)*(observed[3]/sh)-intersection
    iou=max(0,min(1,intersection/union)) if union>0 else None
    return {'width_error':dw,'height_error':dh,'center_dx':dx,'center_dy':dy,'iou':iou,
            'within_initial_tolerance':max(dw,dh)<=.10 and max(dx,dy)<=.07}

def _image_identity(data):
    """Decoded RGBA identity (dimensions included); raw bytes are a separate receipt.
    Color tags deliberately do not distinguish otherwise reused pixel rasters.
    Unsupported high-bit-depth pixels must not be silently quantized.
    """
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format!='PNG' or im.n_frames!=1:
                raise ValueError('expected a single PNG')
            im.load()
            pixels=None
            if data[24]<=8:
                rgba=im.convert('RGBA')
                pixels=hashlib.sha256(struct.pack('>II',*im.size)+rgba.tobytes()).hexdigest()
            return im.size,pixels
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError('generated PNG cannot be decoded') from exc


def png_size(data):
    return _image_identity(data)[0]


def _srgb_display(rgb,info):
    # Shared interpretation for anonymous preview and actual pixel observation.
    profile=info.get('icc_profile')
    if profile:
        try:
            rgb=ImageCms.profileToProfile(rgb,ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                           ImageCms.createProfile('sRGB'),outputMode='RGB')
        except (ImageCms.PyCMSError,OSError,ValueError) as exc:
            raise ValueError('unknown ICC color interpretation') from exc
        encoding='icc_converted_to_srgb'
    else:
        gamma=info.get('gamma')
        chromaticity=info.get('chromaticity')
        srgb=(.3127,.3290,.64,.33,.30,.60,.15,.06)
        if ('srgb' not in info and ((gamma is not None and not math.isclose(gamma,.45455,abs_tol=.001))
                or (chromaticity and any(abs(a-b)>.001 for a,b in zip(chromaticity,srgb))))):
            raise ValueError('untagged nonstandard PNG gamma/chromaticity; supply sRGB export')
        encoding='declared_srgb' if 'srgb' in info else 'assumed_srgb'
    return rgb,encoding


def _safe_display(data):
    """Full raster, not a visual edit. Convert tagged color to sRGB; strip all
    source metadata (including identifying ICC profile contents). Unknown color
    encodings and non-upright files are unavailable for anonymous review.
    """
    with Image.open(io.BytesIO(data)) as im:
        if im.format!='PNG' or im.n_frames!=1:raise ValueError('expected a single PNG')
        if im.getexif().get(274,1)!=1 or data[24]>8:
            raise ValueError('unsupported orientation or bit depth')
        im.load()
        rgba=im.convert('RGBA')
        if rgba.getchannel('A').getextrema()!=(255,255):
            raise ValueError('transparent image: display background unknown')
        rgb=rgba.convert('RGB')
        rgb,encoding=_srgb_display(rgb,im.info)
        return Image.frombytes('RGB',rgb.size,rgb.tobytes()),encoding


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _request_digest(prompt):
    return _sha(prompt.encode('utf-8'))


def _frozen_projection(manifest):
    # Separate preregistration may be independently timestamped by investigators.
    # Include exact content, requested parameters and slot order, not outcomes.
    return {'briefs':[{**{k:b[k] for k in ('id','category','brief','aspect_ratio')},
                       'content_equivalent':b.get('content_equivalent'),
                       'baseline_design':b.get('baseline_design'),'ds_design':b.get('ds_design'),
                       **({'study_target':b['study_target']} if 'study_target' in b else {}),
                       'samples':[{k:s.get(k) for k in ('arm','rep','prompt','requested')}
                                  for s in b['samples']]} for b in manifest['briefs']]}


def _known(value):
    """Unknown values, including nested parameters, cannot prove a match."""
    if value is None:return False
    if isinstance(value,str):
        return bool(value.strip()) and value.strip().casefold() not in {
            'unknown','unavailable','unspecified','not exposed','n/a'}
    if isinstance(value,dict):
        return bool(value) and all(_known(v) for v in value.values())
    if isinstance(value,list):return bool(value) and all(_known(v) for v in value)
    return isinstance(value,(bool,int)) or isinstance(value,float) and math.isfinite(value)


def _known_settings(requested,actual):
    settings=requested.get('settings')
    if not isinstance(settings,dict) or actual.get('settings')!=settings:return False
    status=requested.get('settings_status','known')
    if status!=actual.get('settings_status','known'):return False
    # Empty controls only have evidential meaning when explicitly reported
    # unsupported by the provider, not as an absent or unknown settings map.
    if status=='unsupported':return settings=={}
    return status=='known' and _known(settings)


def _receipt_matches(sample):
    requested=sample.get('requested');actual=sample.get('actual')
    if not isinstance(requested,dict) or not isinstance(actual,dict):return False
    if any(not isinstance(requested.get(k),str) or not _known(requested[k])
           or requested[k].strip().casefold()=='unsupported' for k in ('model','version')):return False
    return (_known_settings(requested,actual) and
            all(actual.get(k)==requested[k] for k in ('model','version')) and
            actual.get('request_sha256')==_request_digest(sample['prompt']) and
            isinstance(actual.get('receipt'),str) and _known(actual['receipt']) and
            actual['receipt'].strip().casefold()!='unsupported' and sample.get('attempted') is True and
            sample.get('retries')==[])


def _ds_replay_status(report,aspect_ratio):
    """Current deterministic DS replay, without requiring DS for descriptive pilots."""
    if not isinstance(report,dict):return 'missing'
    if report.get('schema_version')!=3:return 'invalid'
    try:
        from ds.decision_engine import validate_report
    except ImportError:
        return 'unavailable'
    result=validate_report(report)
    status=result.get('status')
    if status not in ('valid','conditional'):return 'invalid'
    # Bind the replayed design to the same declared frame as both arms.
    ratio=report['options'][0]['decisions']['composition']['aspect_ratio']
    if ratio is None:return 'frame_unknown'
    a,b=map(Fraction,re.split(r'[:：/]',ratio))
    x,y=map(Fraction,re.split(r'[:：/]',aspect_ratio))
    return status if a*y==b*x else 'frame_mismatch'


def _design_target(brief):
    """Replay before trusting receipts. Binding proves a design target, never causation."""
    report=brief.get('ds_design')
    replay=_ds_replay_status(report,brief['aspect_ratio'])
    result={'ds_replay_status':replay}
    if 'study_target' not in brief:return result
    target=brief['study_target']
    if not isinstance(target,dict) or set(target)!={'id','scope'}:
        binding='invalid_selector'
    elif replay not in ('valid','conditional'):
        binding='replay_unavailable_or_invalid'
    else:
        # Compare exact canonical JSON selectors: e.g. link 0 is not false.
        selector=json.dumps(target,sort_keys=True,allow_nan=False)
        receipts=report['options'][0]['technique_receipts']
        binding=next((r['status'] for r in receipts if json.dumps(
            {'id':r['id'],'scope':r['scope']},sort_keys=True)==selector),
            'not_selected_in_scope')
    return {**result,'study_target':target,'study_target_binding':binding}


def _invalid_constant(value):
    raise ValueError('invalid JSON constant: '+value)


def inspect_manifest(path):
    rows=[];seen=set()
    path=pathlib.Path(path)
    manifest_raw=path.read_bytes()
    manifest=json.loads(manifest_raw,parse_constant=_invalid_constant)
    if not isinstance(manifest,dict) or not isinstance(manifest.get('briefs'),list) or not manifest['briefs']:
        raise ValueError('expected manifest briefs list')
    for b in manifest['briefs']:
        if (not isinstance(b,dict) or any(not isinstance(b.get(k),str) or not b[k] for k in ('id','category','brief','aspect_ratio'))
                or not isinstance(b.get('samples'),list)):
            raise ValueError('invalid brief metadata or sample slots')
        ratio_error(1,1,b['aspect_ratio'])
        for sample in b['samples']:
            if (not isinstance(sample,dict) or sample.get('arm') not in ('baseline','ds')
                    or type(sample.get('rep')) is not int or sample['rep'] not in (1,2)
                    or sample.get('status') not in ('generated','failed') or not isinstance(sample.get('prompt'),str)
                    or ('attempted' in sample and type(sample['attempted']) is not bool)
                    or ('retries' in sample and sample['retries']!='unknown' and not isinstance(sample['retries'],list))
                    or (sample.get('error') is not None and not isinstance(sample['error'],str))
                    or (sample['status']=='generated' and (not isinstance(sample.get('path'),str) or not sample['path']
                        or sample.get('attempted') is False or sample.get('error') is not None))
                    or (sample['status']=='failed' and (sample.get('path') is not None
                        or not isinstance(sample.get('error'),str) or not sample['error'].strip()))):
                raise ValueError('invalid sample metadata: '+b['id'])
        if {(s['arm'],s['rep']) for s in b['samples']}!={(a,n) for a in ('baseline','ds') for n in (1,2)} or len(b['samples'])!=4:
            raise ValueError('missing or extra preregistered slots: '+b['id'])
        design_target=_design_target(b)
        for s in b['samples']:
            k=(b['id'],s['arm'],s['rep'])
            if k in seen:raise ValueError('duplicate or invalid sample '+str(k))
            seen.add(k)
            row=dict(brief_id=b['id'],category=b['category'],brief=b['brief'],aspect_ratio=b['aspect_ratio'],
                     arm=s['arm'],rep=s['rep'],status=s['status'],path=None,width=None,height=None,ratio_error=None,ratio_pass=None,native_exact=None,
                     prompt_sha256=_request_digest(s['prompt']),prompt=s['prompt'],error=s.get('error'),
                     attempted=s.get('attempted',True if s['status']=='generated' else None),
                     requested=s.get('requested','unknown'),actual=s.get('actual','unknown'),
                     retries=s.get('retries','unknown'),receipt_matches=_receipt_matches(s),
                     manifest_sha256=_sha(manifest_raw),
                     **design_target,
                     content_reviewed=(b.get('content_equivalent') is True and
                         _known(b.get('baseline_design')) and design_target['ds_replay_status'] in ('valid','conditional')))
            if s['status']=='generated':
                p=(path.parent/s['path']).resolve()
                if not p.is_relative_to(path.parent.resolve()):raise ValueError('sample escaped manifest directory')
                stat=p.stat();data=p.read_bytes();(w,h),pixels=_image_identity(data);canvas=canvas_observation(w,h,b['aspect_ratio'])
                try:
                    _,encoding=_safe_display(data);display_error=None
                except (ValueError,OSError) as exc:
                    encoding=None;display_error=str(exc)
                row.update(path=str(p),file_identity=[stat.st_dev,stat.st_ino],width=w,height=h,ratio_error=canvas['relative_error'],
                           ratio_pass=canvas['within_initial_tolerance'],native_exact=canvas['native_exact'],
                           image_sha256=_sha(data),pixel_sha256=pixels,display_encoding=encoding,display_error=display_error)
            rows.append(row)
    frozen_hash=None;frozen_matches=False
    frozen_source=None
    if isinstance(manifest.get('frozen'),str):
        source=(path.parent/manifest['frozen']).resolve()
        if not source.is_relative_to(path.parent.resolve()):raise ValueError('freeze escaped manifest directory')
        raw=source.read_bytes();frozen_hash=_sha(raw);frozen_source=str(source)
        frozen_matches=json.loads(raw,parse_constant=_invalid_constant)==_frozen_projection(manifest)
    for row in rows:
        row.update(frozen_sha256=frozen_hash,frozen_matches=frozen_matches,frozen_source=frozen_source,manifest_source=str(path.resolve()))
    return rows

def blind_pairs(rows,seed=None):
    grouped=collections.defaultdict(dict);paths=set();files=set()
    for r in rows:
        if r['status']=='generated':
            if r['path'] in paths:raise ValueError('one physical file cannot occupy multiple experiment slots')
            paths.add(r['path'])
            physical=tuple(r.get('file_identity',[]))
            if physical and physical in files:raise ValueError('one physical file cannot occupy multiple experiment slots')
            if physical:files.add(physical)
            key=(r['brief_id'],r['rep'])
            if r['arm'] in grouped[key]:raise ValueError('duplicate pair arm')
            grouped[key][r['arm']]=r
    seed=secrets.randbits(128) if seed is None else seed
    rng=random.Random(seed); choices=list(sorted(grouped.items()));rng.shuffle(choices)
    pairs=[];key={}
    for (b,rep),arms in choices:
        if set(arms)!= {'baseline','ds'} or any(r.get('display_error') for r in arms.values()):continue
        pid=f'P{len(pairs)+1:03d}'
        left='ds' if rng.randrange(2) else 'baseline'
        right='baseline' if left=='ds' else 'ds'
        pairs.append(dict(id=pid,brief=arms[left]['brief'],aspect_ratio=arms[left]['aspect_ratio'],
                          left=arms[left]['path'],right=arms[right]['path']))
        key[pid]=dict(brief_id=b,category=arms[left]['category'],rep=rep,ds_side='left' if left=='ds' else 'right',
                      image_sha256=[arms[left]['image_sha256'],arms[right]['image_sha256']],
                      pixel_sha256=[arms[left].get('pixel_sha256'),arms[right].get('pixel_sha256')])
    return pairs,{'schema_version':2,'assignment_seed':seed,'pairs':key,'slots':rows}


def _wilson(successes,total):
    if not total:return None
    p=successes/total;z=1.959963984540054;den=1+z*z/total
    center=(p+z*z/(2*total))/den
    half=z*math.sqrt(p*(1-p)/total+z*z/(4*total*total))/den
    return [max(0,center-half),min(1,center+half)]


def summarize_judgments(key,judgments):
    # Old review keys can be read descriptively, but raw identity alone cannot
    # establish visual independence, completeness or matched generation.
    modern=key.get('schema_version')==2
    pairs=key['pairs'] if modern else key
    slots=key['slots'] if modern else []
    if set(judgments)-set(pairs):raise ValueError('unknown pair')
    counts=collections.Counter();by_brief=collections.defaultdict(list)
    hash_briefs=collections.defaultdict(set);hash_slots=collections.Counter()
    provenance=modern
    def add(b,h):
        nonlocal provenance
        if h is None:provenance=False;return
        if not isinstance(h,str) or not re.fullmatch(r'[0-9a-f]{64}',h):
            raise ValueError('invalid sample hash provenance')
        hash_briefs[h].add(b);hash_slots[(b,h)]+=1
    if modern:
        for s in slots:
            if s['status']=='generated':add(s['brief_id'],s.get('pixel_sha256'))
    else:
        for e in pairs.values():
            for h in e.get('image_sha256',[]):add(e['brief_id'],h)
    duplicates={h for (b,h),n in hash_slots.items() if n>1 or len(hash_briefs[h])>1}
    for pid,entry in pairs.items():
        if entry['ds_side'] not in ('left','right') or not isinstance(entry['brief_id'],str) or not entry['brief_id']:
            raise ValueError('invalid review direction or brief identity')
        hashes=entry.get('pixel_sha256' if modern else 'image_sha256')
        if hashes is not None and (not isinstance(hashes,list) or len(hashes)!=2):
            raise ValueError('invalid sample hash provenance')
        vote=judgments.get(pid)
        if vote not in (None,'uncertain','left','right','tie'):raise ValueError('unknown judgment')
        if vote in (None,'uncertain'):
            counts['unreviewed']+=1
            counts['uncertain' if vote=='uncertain' else 'not_reviewed']+=1
        if hashes and hashes[0] is not None and hashes[0]==hashes[1]:
            counts['identical_pairs']+=1;continue
        if hashes and any(h in duplicates for h in hashes):
            counts['duplicate_pairs']+=1;continue
        if vote in (None,'uncertain'):continue
        result='ties' if vote=='tie' else 'wins' if vote==entry['ds_side'] else 'losses'
        counts[result]+=1
        by_brief[entry['brief_id']].append({'wins':1,'ties':.5,'losses':0}[result])
    values=[sum(v)/len(v) for v in by_brief.values()]
    rate=sum(values)/len(values) if values else None
    cross_duplicates=sum(len(bs)>1 for bs in hash_briefs.values())
    within_duplicates=len({h for (b,h),n in hash_slots.items() if n>1})
    # Only complete matched, independently reviewed slots are eligible for the
    # brief-majority binomial interval. Ties count as not a majority success.
    requested_by_brief=collections.defaultdict(list)
    for s in slots:requested_by_brief[s['brief_id']].append(s.get('requested'))
    matched=bool(slots) and all(s.get('receipt_matches') and _receipt_matches(s) and s.get('frozen_matches') and
                                  s.get('content_reviewed') and s.get('ds_replay_status') in ('valid','conditional') for s in slots)
    matched=matched and all(len(v)==4 and all(x==v[0] for x in v) for v in requested_by_brief.values())
    slot_index={(s['brief_id'],s['rep'],s['arm']):s for s in slots}
    paired=set();pair_matching=modern
    for e in pairs.values():
        if not modern:break
        for i,side in enumerate(('left','right')):
            k=(e['brief_id'],e.get('rep'),'ds' if side==e['ds_side'] else 'baseline')
            slot=slot_index.get(k)
            if (slot is None or k in paired or
                    any(not isinstance(e.get(field),list) or len(e[field])!=2 or
                        e[field][i]!=slot.get(field) for field in ('pixel_sha256','image_sha256'))):
                pair_matching=False
            paired.add(k)
    complete=(bool(slots) and len(slots)==len(slot_index)==len(paired)==2*len(pairs)
              and pair_matching and all(s['status']=='generated' for s in slots))
    eligible=(modern and provenance and matched and complete and not duplicates and not counts['unreviewed']
              and len(values)>=2 and all(len(v)==2 for v in by_brief.values()))
    successes=sum(v>.5 for v in values)
    ci=_wilson(successes,len(values)) if eligible else None
    return {**{k:counts[k] for k in ('wins','ties','losses','unreviewed','uncertain','not_reviewed','identical_pairs','duplicate_pairs')},
            'planned_slots':len(slots) if modern else None,
            'failed_slots':sum(s['status']=='failed' for s in slots) if modern else None,
            'unknown_attempt_slots':sum(s.get('attempted') is None for s in slots) if modern else None,
            'unattempted_slots':sum(s.get('attempted') is False for s in slots) if modern else None,
            'unavailable_display_slots':sum(bool(s.get('display_error')) for s in slots) if modern else None,
            'briefs':len(values),'brief_weighted_win_rate':rate,
            'brief_majority_successes':successes,'brief_majority_wilson_95ci':ci,
            'cross_brief_duplicate_groups':cross_duplicates,
            'within_brief_duplicate_groups':within_duplicates,
            'confirmatory_eligible':bool(eligible),
            'interpretation':'exploratory description; interval only for complete matched brief-majority evidence, not pair preference or a proof of benefit'}


def review_views(path,prefix,max_edge=320):
    """Separate diagnostic thumbnails; no source mutation, crop or scoring."""
    if type(max_edge) is not int or max_edge<1:raise ValueError('max_edge must be positive')
    prefix=pathlib.Path(prefix)
    paths={k:prefix.with_name(prefix.name+'_'+k+'.png') for k in ('color','gray')}
    color,_=_safe_display(pathlib.Path(path).read_bytes())
    color.thumbnail((max_edge,max_edge),Image.Resampling.LANCZOS)
    gray=ImageOps.grayscale(color)
    for key,preview in [('color',color),('gray',gray)]:
        with paths[key].open('xb') as out:
            preview.save(out,format='PNG')
    return paths


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifests',nargs='+',type=pathlib.Path)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out',type=pathlib.Path)
    mode.add_argument('--check-targets',action='store_true',help='inspect frozen scoped design targets without images or output files')
    p.add_argument('--review-views',action='store_true',help='optional separate color/grayscale thumbnails for human review')
    args=p.parse_args()
    try:
        if args.check_targets:
            if args.review_views:p.error('--review-views requires --out')
            results=[]
            for path in args.manifests:
                frozen=json.loads(path.read_bytes(),parse_constant=_invalid_constant)
                if not isinstance(frozen,dict) or not isinstance(frozen.get('briefs'),list) or not frozen['briefs']:
                    raise ValueError('expected frozen briefs')
                for b in frozen['briefs']:
                    if not isinstance(b,dict) or not isinstance(b.get('aspect_ratio'),str) or not isinstance(b.get('id'),str):
                        raise ValueError('expected frozen brief id and aspect ratio')
                    ratio_error(1,1,b['aspect_ratio'])
                    results.append({'brief_id':b['id'],**_design_target(b)})
            result={'scope':'design_binding_only','briefs':results}
        else:
            result=prepare_blind(args.manifests,args.out,previews=args.review_views)
    except (ValueError,OSError) as exc:
        p.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))


def prepare_blind(manifests,out,previews=False):
    rows=sum((inspect_manifest(m) for m in manifests),[])
    identities=[(r['brief_id'],r['arm'],r['rep']) for r in rows]
    if len(set(identities))!=len(identities):raise ValueError('duplicate experiment slots across manifests')
    pairs,key=blind_pairs(rows)
    out.mkdir(parents=True,exist_ok=False);blind=out/'blind';blind.mkdir()
    originals=out/'originals';originals.mkdir()
    # Keep exact private manifest and freeze receipts as well as raw image bytes.
    for source_field,hash_field in (('manifest_source','manifest_sha256'),('frozen_source','frozen_sha256')):
        for row in rows:
            if row.get(source_field):
                raw=pathlib.Path(row[source_field]).read_bytes()
                if _sha(raw)!=row[hash_field]:raise ValueError('experiment document changed after inspection')
                name=hash_field+'-'+row[hash_field]+'.json'
                destination=originals/name
                if not destination.exists():destination.write_bytes(raw)
                row['preserved_'+source_field]='originals/'+name
    for i,row in enumerate(rows):
        if row['status']!='generated':continue
        sample=pathlib.Path(row['path']).read_bytes()
        if _sha(sample)!=row['image_sha256']:raise ValueError('sample changed after inspection')
        name=f'slot{i+1:04d}.png';(originals/name).write_bytes(sample)
        row['preserved_original']='originals/'+name
    for pair in pairs:
        for side in ('left','right'):
            filename=pair['id']+'_'+side+'.png'
            sample=pathlib.Path(pair[side]).read_bytes()
            if hashlib.sha256(sample).hexdigest()!=key['pairs'][pair['id']]['image_sha256'][0 if side=='left' else 1]:
                raise ValueError('sample changed after inspection: '+pair['id'])
            display,_=_safe_display(sample);display.save(blind/filename,format='PNG')
            pair[side]=filename
    if previews:
        views=blind/'views';views.mkdir()
        for pair in pairs:
            for side in ('left','right'):
                review_views(blind/pair[side],views/(pair['id']+'_'+side))
    for file,value in [('measurements.json',rows),('blind/pairs.json',pairs),('private_key.json',key)]:
        (out/file).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))
    duplicates=collections.Counter(r['pixel_sha256'] for r in rows if r['status']=='generated')
    return {'planned':len(rows),'generated':sum(r['status']=='generated' for r in rows),
                       'ratio_pass':sum(r['ratio_pass'] is True for r in rows),
                       'native_exact':sum(r['native_exact'] is True for r in rows),'blind_pairs':len(pairs),
                       'identical_pairs':sum(e['pixel_sha256'][0] is not None and e['pixel_sha256'][0]==e['pixel_sha256'][1] for e in key['pairs'].values()),
                       'duplicate_pixel_groups':sum(v>1 for h,v in duplicates.items() if h is not None)}
if __name__=='__main__':main()
