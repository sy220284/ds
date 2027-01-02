"""Offline, external experiment utilities; no DS runtime imports or image mutation."""
import argparse, collections, hashlib, json, math, pathlib, random, io, re, secrets, struct, zlib
from contextlib import contextmanager
from fractions import Fraction
from PIL import Image, ImageOps, ImageCms

def _ratio_error(w,h,ratio):
    a,b=re.split(r'[:：/]',ratio)
    fw,fh,fa,fb=map(float,(w,h,a,b))
    if not all(math.isfinite(v) and v>0 for v in (fw,fh,fa,fb)):
        raise ValueError('invalid ratio or dimension')
    if not math.isfinite(fa/fb) or fa/fb<=0:raise ValueError('ratio cannot be represented')
    error=abs(Fraction(w)*Fraction(b)/(Fraction(h)*Fraction(a))-1)
    try:relative_error=float(error)
    except OverflowError as exc:raise ValueError('ratio error cannot be represented') from exc
    return error,relative_error


def ratio_error(w,h,ratio):
    return _ratio_error(w,h,ratio)[1]


def canvas_observation(w,h,ratio):
    error,relative_error=_ratio_error(w,h,ratio)
    return {'target_aspect_ratio':ratio,'native_exact':error==0,
            'relative_error':relative_error,'within_initial_tolerance':error<=Fraction(1,100)}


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
    # JSON's normalized decimal coordinates define the study tolerances.
    # Compare their exact decimal values, not binary subtraction artifacts.
    tx,ty,tw,th=(Fraction(str(v)) for v in target)
    x,y,w,h=(Fraction(str(v)) for v in observed)
    dx=abs((tx+tw/2)-(x+w/2));dy=abs((ty+th/2)-(y+h/2))
    dw=abs(tw-w);dh=abs(th-h)
    # Box overlap uses the very same decimal extents as the study tolerances.
    iw=max(0,min(tx+tw,x+w)-max(tx,x))
    ih=max(0,min(ty+th,y+h)-max(ty,y))
    intersection=iw*ih
    iou=float(intersection/(tw*th+w*h-intersection))
    return {'width_error':float(dw),'height_error':float(dh),'center_dx':float(dx),'center_dy':float(dy),'iou':iou,
            'within_initial_tolerance':max(dw,dh)<=Fraction(1,10) and max(dx,dy)<=Fraction(7,100)}

def _png_cicp(data):
    """Check complete PNG chunk framing and CRCs and read its cICP declaration."""
    offset=8;cicp=None;view=memoryview(data)
    while offset+12<=len(data):
        size,kind=struct.unpack_from('>I4s',data,offset)
        end=offset+size+12
        if end>len(data) or zlib.crc32(view[offset+4:end-4])!=struct.unpack_from('>I',data,end-4)[0]:
            raise ValueError('invalid PNG chunk length or CRC')
        if kind==b'cICP':
            if cicp is not None or size!=4:raise ValueError('invalid PNG cICP declaration')
            cicp=data[offset+8:end-4]
        if kind==b'IEND':
            if size or end!=len(data):raise ValueError('invalid PNG end')
            return cicp
        offset=end
    raise ValueError('missing complete PNG end')


@contextmanager
def _verified_image(data):
    # Validate integrity and color metadata before consuming pixels. Pillow
    # performs the actual decode, while the PNG scan also verifies IEND.
    try:
        with Image.open(io.BytesIO(data)) as im:
            yield im,_png_cicp(data) if im.format=='PNG' else None
    except (OSError,SyntaxError,Image.DecompressionBombError) as exc:
        raise ValueError('image cannot be decoded') from exc


def _raster_identity(im):
    return _sha(struct.pack('>II',*im.size)+im.tobytes()) if im is not None else None


def _srgb_display(rgb,info,cicp=None):
    # Shared interpretation for anonymous preview and actual pixel observation.
    # cICP is a PNG color declaration, not an untagged image; do not let
    # decoder omission silently treat its non-sRGB code values as sRGB.
    if cicp is not None:
        if cicp!=bytes((1,13,0,1)):
            raise ValueError('unsupported PNG cICP color interpretation; supply sRGB export')
        return rgb,'declared_srgb'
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


def _display_png(im,rgba,cicp):
    if im.getexif().get(274,1)!=1 or rgba is None:
        raise ValueError('unsupported orientation or bit depth')
    if rgba.getchannel('A').getextrema()!=(255,255):
        raise ValueError('transparent image: display background unknown')
    rgb,encoding=_srgb_display(rgba.convert('RGB'),im.info,cicp)
    return Image.frombytes('RGB',rgb.size,rgb.tobytes()),encoding


def _png_rasters(data):
    """Decode once; retain source RGBA identity and actual anonymous sRGB raster."""
    with _verified_image(data) as (im,cicp):
        if im.format!='PNG' or im.n_frames!=1:raise ValueError('expected a single PNG')
        im.load()
        rgba=im.convert('RGBA') if data[24]<=8 else None
        try:
            display,encoding=_display_png(im,rgba,cicp);error=None
        except ValueError as exc:
            display=encoding=None;error=str(exc)
        return im.size,rgba,display,encoding,error


def _safe_display(data):
    """Full, metadata-free anonymous sRGB raster, without visual edits."""
    _,_,display,encoding,error=_png_rasters(data)
    if error:raise ValueError(error)
    return display,encoding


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
    if not isinstance(settings,dict) or _json_value(actual.get('settings'))!=_json_value(settings):return False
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
        selector=_json_value(target)
        receipts=report['options'][0]['technique_receipts']
        selected=next((r for r in receipts if _json_value(
            {'id':r['id'],'scope':r['scope']})==selector),None)
        if selected is None:binding='not_selected_in_scope'
        else:
            binding=selected['status']
            result['study_target_entry_kind']=selected['entry_kind']
    return {**result,'study_target':target,'study_target_binding':binding}


def _invalid_constant(value):
    raise ValueError('invalid JSON constant: '+value)


def _finite_float(value):
    result=float(value)
    if not math.isfinite(result):raise ValueError('invalid JSON number: '+value)
    return result


def _unique_members(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON member: '+key)
        result[key]=value
    return result


def _parse_json(raw):
    return json.loads(raw,parse_constant=_invalid_constant,parse_float=_finite_float,
                      object_pairs_hook=_unique_members)


def _json_value(value):
    # Canonical typed JSON values: true is not 1 and member ordering is irrelevant.
    return json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':'))


def inspect_manifest(path):
    rows=[];seen=set()
    path=pathlib.Path(path)
    manifest_raw=path.read_bytes()
    manifest=_parse_json(manifest_raw);manifest_hash=_sha(manifest_raw)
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
                     manifest_sha256=manifest_hash,
                     **design_target,
                     content_reviewed=(b.get('content_equivalent') is True and
                         _known(b.get('baseline_design')) and design_target['ds_replay_status'] in ('valid','conditional')))
            if s['status']=='generated':
                p=(path.parent/s['path']).resolve()
                if not p.is_relative_to(path.parent.resolve()):raise ValueError('sample escaped manifest directory')
                stat=p.stat();data=p.read_bytes()
                (w,h),rgba,display,encoding,display_error=_png_rasters(data)
                canvas=canvas_observation(w,h,b['aspect_ratio'])
                row.update(path=str(p),file_identity=[stat.st_dev,stat.st_ino],width=w,height=h,ratio_error=canvas['relative_error'],
                           ratio_pass=canvas['within_initial_tolerance'],native_exact=canvas['native_exact'],
                           image_sha256=_sha(data),pixel_sha256=_raster_identity(rgba),
                           display_pixel_sha256=_raster_identity(display),display_encoding=encoding,display_error=display_error)
            rows.append(row)
    frozen_hash=None;frozen_matches=False
    frozen_source=None
    if isinstance(manifest.get('frozen'),str):
        source=(path.parent/manifest['frozen']).resolve()
        if not source.is_relative_to(path.parent.resolve()):raise ValueError('freeze escaped manifest directory')
        raw=source.read_bytes();frozen_hash=_sha(raw);frozen_source=str(source)
        frozen_matches=_json_value(_parse_json(raw))==_json_value(_frozen_projection(manifest))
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
                      pixel_sha256=[arms[left].get('pixel_sha256'),arms[right].get('pixel_sha256')],
                      display_pixel_sha256=[arms[left].get('display_pixel_sha256'),arms[right].get('display_pixel_sha256')])
    return pairs,{'schema_version':2,'assignment_seed':seed,'pairs':key,'slots':rows}


def _wilson(successes,total):
    if not total:return None
    p=successes/total;z=1.959963984540054;den=1+z*z/total
    center=(p+z*z/(2*total))/den
    half=z*math.sqrt(p*(1-p)/total+z*z/(4*total*total))/den
    return [max(0,center-half),min(1,center+half)]


_PIXEL_FIELDS=('pixel_sha256','display_pixel_sha256')


def _slot_identity(slot):
    return slot['brief_id'],slot['rep'],slot['arm']


def _pair_slots(pid,entry,modern):
    return [(entry['brief_id'],entry.get('rep'),'ds' if side==entry['ds_side'] else 'baseline')
            if modern else (entry['brief_id'],pid,side)
            for side in ('left','right')]


def _pair_hashes(entry,modern):
    fields=_PIXEL_FIELDS if modern else ('image_sha256',)
    for field in fields:
        hashes=entry.get(field)
        if hashes is not None:
            if not isinstance(hashes,list) or len(hashes)!=2:raise ValueError('invalid sample hash provenance')
            yield field,hashes


def _identical_pair(entry,modern):
    return any(h[0] is not None and h[0]==h[1] for _,h in _pair_hashes(entry,modern))


def _duplicate_groups(rows):
    """The same raw raster OR displayed raster disqualifies the same sample.
    Count each group of slots once when both identities detect the same reuse.
    """
    by_hash=collections.defaultdict(set)
    for slot,field,h in rows:
        if h is None:continue
        if not isinstance(h,str) or not re.fullmatch(r'[0-9a-f]{64}',h):
            raise ValueError('invalid sample hash provenance')
        by_hash[field,h].add(slot)
    return {frozenset(group) for group in by_hash.values() if len(group)>1}


def _slot_hashes(slots):
    return ((_slot_identity(s),field,s.get(field)) for s in slots
            if s['status']=='generated' for field in _PIXEL_FIELDS)


def _distinct_study(slots):
    """Rule out provable pseudoreplication or identical requests, not semantics."""
    contents=collections.defaultdict(set)
    prompts=collections.defaultdict(lambda:collections.defaultdict(set))
    conditions={}
    for s in slots:
        # Repeated content under different IDs is still one task.
        if not isinstance(s.get('brief'),str) or not s['brief'].strip():return False
        bid=s['brief_id']
        contents[s['brief'].strip()].add(bid)
        prompts[bid][s['arm']].add(s['prompt'])
        # Matched receipt checks precede this test: these are the actual
        # generation conditions, not the arbitrary receipt or brief IDs.
        if bid not in conditions:
            actual=s['actual']
            conditions[bid]=_json_value([actual['model'],actual['version'],actual['settings'],
                                         actual.get('settings_status','known')])
    # The same two request sets under the same generation conditions remain
    # one contrast even if replicates are reordered or arms are swapped.
    groups={(conditions[bid],frozenset(frozenset(p) for p in arms.values()))
            for bid,arms in prompts.items()}
    return (all(len(ids)==1 for ids in contents.values()) and
            all(arms['baseline'].isdisjoint(arms['ds']) for arms in prompts.values()) and
            len(groups)==len(prompts))


def summarize_judgments(key,judgments):
    # Old review keys can be read descriptively, but raw identity alone cannot
    # establish visual independence, completeness or matched generation.
    modern=key.get('schema_version')==2
    pairs=key['pairs'] if modern else key
    slots=key['slots'] if modern else []
    if set(judgments)-set(pairs):raise ValueError('unknown pair')
    counts=collections.Counter();by_brief=collections.defaultdict(list)
    records=list(_slot_hashes(slots)) if modern else [
        (slot,field,h) for pid,e in pairs.items() for field,hashes in _pair_hashes(e,False)
        for slot,h in zip(_pair_slots(pid,e,False),hashes)]
    provenance=modern and all(h is not None for _,_,h in records)
    duplicates=_duplicate_groups(records)
    reused=set().union(*duplicates)
    for pid,entry in pairs.items():
        if entry['ds_side'] not in ('left','right') or not isinstance(entry['brief_id'],str) or not entry['brief_id']:
            raise ValueError('invalid review direction or brief identity')
        vote=judgments.get(pid)
        if vote not in (None,'uncertain','left','right','tie'):raise ValueError('unknown judgment')
        if vote in (None,'uncertain'):
            counts['unreviewed']+=1
            counts['uncertain' if vote=='uncertain' else 'not_reviewed']+=1
        if _identical_pair(entry,modern):
            counts['identical_pairs']+=1;continue
        if reused.intersection(_pair_slots(pid,entry,modern)):
            counts['duplicate_pairs']+=1;continue
        if vote in (None,'uncertain'):continue
        result='ties' if vote=='tie' else 'wins' if vote==entry['ds_side'] else 'losses'
        counts[result]+=1
        by_brief[entry['brief_id']].append({'wins':1,'ties':.5,'losses':0}[result])
    values=[sum(v)/len(v) for v in by_brief.values()]
    rate=sum(values)/len(values) if values else None
    cross_duplicates=sum(len({slot[0] for slot in group})>1 for group in duplicates)
    within_duplicates=sum(len({slot[0] for slot in group})<len(group) for group in duplicates)
    # Only complete matched, independently reviewed slots are eligible for the
    # brief-majority binomial interval. Ties count as not a majority success.
    requested_by_brief=collections.defaultdict(list)
    for s in slots:requested_by_brief[s['brief_id']].append(s.get('requested'))
    matched=bool(slots) and all(s.get('receipt_matches') and _receipt_matches(s) and s.get('frozen_matches') and
                                  s.get('content_reviewed') and s.get('ds_replay_status') in ('valid','conditional') for s in slots)
    matched=matched and all(len(v)==4 and len({_json_value(x) for x in v})==1 for v in requested_by_brief.values())
    slot_index={(s['brief_id'],s['rep'],s['arm']):s for s in slots}
    paired=set();pair_matching=modern
    for e in pairs.values():
        if not modern:break
        for i,side in enumerate(('left','right')):
            k=(e['brief_id'],e.get('rep'),'ds' if side==e['ds_side'] else 'baseline')
            slot=slot_index.get(k)
            if (slot is None or k in paired or
                    any(not isinstance(e.get(field),list) or len(e[field])!=2 or
                        e[field][i]!=slot.get(field) for field in (*_PIXEL_FIELDS,'image_sha256'))):
                pair_matching=False
            paired.add(k)
    complete=(bool(slots) and len(slots)==len(slot_index)==len(paired)==2*len(pairs)
              and pair_matching and all(s['status']=='generated' for s in slots))
    eligible=(modern and provenance and matched and complete and _distinct_study(slots) and not duplicates and not counts['unreviewed']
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
                frozen=_parse_json(path.read_bytes())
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
    rows=[row for m in manifests for row in inspect_manifest(m)]
    identities=[(r['brief_id'],r['arm'],r['rep']) for r in rows]
    if len(set(identities))!=len(identities):raise ValueError('duplicate experiment slots across manifests')
    pairs,key=blind_pairs(rows)
    out.mkdir(parents=True,exist_ok=False);blind=out/'blind';blind.mkdir()
    originals=out/'originals';originals.mkdir()
    # Keep exact private manifest and freeze receipts as well as raw image bytes.
    for source_field,hash_field in (('manifest_source','manifest_sha256'),('frozen_source','frozen_sha256')):
        preserved={}
        for row in rows:
            if row.get(source_field):
                source=row[source_field];digest=row[hash_field]
                if (source,digest) not in preserved:
                    raw=pathlib.Path(source).read_bytes()
                    if _sha(raw)!=digest:raise ValueError('experiment document changed after inspection')
                    name=hash_field+'-'+digest+'.json'
                    destination=originals/name
                    if not destination.exists():destination.write_bytes(raw)
                    preserved[source,digest]='originals/'+name
                row['preserved_'+source_field]=preserved[source,digest]
    displays={}
    for pair in pairs:
        for side in ('left','right'):
            filename=pair['id']+'_'+side+'.png'
            displays[pair[side]]=filename
            pair[side]=filename
    for i,row in enumerate(rows):
        if row['status']!='generated':continue
        sample=pathlib.Path(row['path']).read_bytes()
        if _sha(sample)!=row['image_sha256']:raise ValueError('sample changed after inspection')
        name=f'slot{i+1:04d}.png';(originals/name).write_bytes(sample)
        row['preserved_original']='originals/'+name
        if row['path'] in displays:
            display,_=_safe_display(sample)
            if _raster_identity(display)!=row['display_pixel_sha256']:
                raise ValueError('anonymous display changed after inspection')
            display.save(blind/displays[row['path']],format='PNG')
    if previews:
        views=blind/'views';views.mkdir()
        for pair in pairs:
            for side in ('left','right'):
                review_views(blind/pair[side],views/(pair['id']+'_'+side))
    for file,value in [('measurements.json',rows),('blind/pairs.json',pairs),('private_key.json',key)]:
        (out/file).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))
    duplicates=_duplicate_groups(_slot_hashes(rows))
    return {'planned':len(rows),'generated':sum(r['status']=='generated' for r in rows),
                       'ratio_pass':sum(r['ratio_pass'] is True for r in rows),
                       'native_exact':sum(r['native_exact'] is True for r in rows),'blind_pairs':len(pairs),
                       'identical_pairs':sum(_identical_pair(e,True) for e in key['pairs'].values()),
                       'duplicate_pixel_groups':len(duplicates)}
if __name__=='__main__':main()
