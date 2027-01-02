"""Offline, external experiment utilities; no DS runtime imports or image mutation."""
import argparse, collections, hashlib, json, math, pathlib, random, io, re
from fractions import Fraction
from PIL import Image, ImageOps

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
    if observed is None or (target is None and target_anchor is None and target_height is None):return None
    for box in (target,observed) if target is not None else (observed,):
        if (not isinstance(box,(list,tuple)) or len(box)!=4 or
            any(not isinstance(x,(int,float)) or isinstance(x,bool) or not math.isfinite(x) for x in box) or
            min(box)<0 or min(box[2:])<=0 or box[0]+box[2]>1.000001 or box[1]+box[3]>1.000001):
            raise ValueError('invalid normalized box')
    if target is None:
        return {'width_error':None,'height_error':abs(target_height-observed[3]) if target_height is not None else None,
                'center_dx':abs(target_anchor[0]-observed[0]-observed[2]/2) if target_anchor is not None else None,
                'center_dy':abs(target_anchor[1]-observed[1]-observed[3]/2) if target_anchor is not None else None,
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

def png_size(data):
    """Require an actually decodable single native PNG, not just its header."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format!='PNG' or im.n_frames!=1 or im.getexif().get(274,1)!=1:
                raise ValueError('expected a single upright PNG')
            im.load()
            return im.size
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError('generated PNG cannot be decoded') from exc

def _invalid_constant(value):
    raise ValueError('invalid JSON constant: '+value)


def inspect_manifest(path):
    rows=[];seen=set()
    path=pathlib.Path(path)
    manifest=json.loads(path.read_text(),parse_constant=_invalid_constant)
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
                    or (sample.get('error') is not None and not isinstance(sample['error'],str))
                    or (sample['status']=='generated' and (not isinstance(sample.get('path'),str) or not sample['path']
                        or sample.get('attempted') is False or sample.get('error') is not None))
                    or (sample['status']=='failed' and (sample.get('path') is not None
                        or not isinstance(sample.get('error'),str) or not sample['error'].strip()))):
                raise ValueError('invalid sample metadata: '+b['id'])
        if {(s['arm'],s['rep']) for s in b['samples']}!={(a,n) for a in ('baseline','ds') for n in (1,2)} or len(b['samples'])!=4:
            raise ValueError('missing or extra preregistered slots: '+b['id'])
        for s in b['samples']:
            k=(b['id'],s['arm'],s['rep'])
            if k in seen:raise ValueError('duplicate or invalid sample '+str(k))
            seen.add(k)
            row=dict(brief_id=b['id'],category=b['category'],brief=b['brief'],aspect_ratio=b['aspect_ratio'],
                     arm=s['arm'],rep=s['rep'],status=s['status'],path=None,width=None,height=None,ratio_error=None,ratio_pass=None,native_exact=None,
                     prompt_sha256=hashlib.sha256(s['prompt'].encode()).hexdigest(),error=s.get('error'),attempted=s.get('attempted',True if s['status']=='generated' else None))
            if s['status']=='generated':
                p=(path.parent/s['path']).resolve()
                if not p.is_relative_to(path.parent.resolve()):raise ValueError('sample escaped manifest directory')
                data=p.read_bytes();w,h=png_size(data);canvas=canvas_observation(w,h,b['aspect_ratio'])
                row.update(path=str(p),width=w,height=h,ratio_error=canvas['relative_error'],
                           ratio_pass=canvas['within_initial_tolerance'],native_exact=canvas['native_exact'],
                           image_sha256=hashlib.sha256(data).hexdigest())
            rows.append(row)
    return rows

def blind_pairs(rows,seed=20270101):
    grouped=collections.defaultdict(dict);paths=set()
    for r in rows:
        if r['status']=='generated':
            if r['path'] in paths:raise ValueError('one physical file cannot occupy multiple experiment slots')
            paths.add(r['path'])
            key=(r['brief_id'],r['rep'])
            if r['arm'] in grouped[key]:raise ValueError('duplicate pair arm')
            grouped[key][r['arm']]=r
    rng=random.Random(seed); choices=list(sorted(grouped.items()));rng.shuffle(choices)
    pairs=[];key={}
    for (b,rep),arms in choices:
        if set(arms)!= {'baseline','ds'}:continue
        pid=f'P{len(pairs)+1:03d}'
        left='ds' if rng.randrange(2) else 'baseline'
        right='baseline' if left=='ds' else 'ds'
        pairs.append(dict(id=pid,brief=arms[left]['brief'],aspect_ratio=arms[left]['aspect_ratio'],
                          left=arms[left]['path'],right=arms[right]['path']))
        key[pid]=dict(brief_id=b,category=arms[left]['category'],rep=rep,ds_side='left' if left=='ds' else 'right',
                      image_sha256=[arms[left]['image_sha256'],arms[right]['image_sha256']])
    return pairs,key

def summarize_judgments(key,judgments,seed=20270101):
    if set(judgments)-set(key):raise ValueError('unknown pair')
    counts=collections.Counter(); by_brief=collections.defaultdict(list);hash_briefs=collections.defaultdict(set);hash_pairs=collections.Counter();provenance=True
    for pid,entry in key.items():
        if entry['ds_side'] not in ('left','right') or not isinstance(entry['brief_id'],str) or not entry['brief_id']:
            raise ValueError('invalid review direction or brief identity')
        hashes=entry.get('image_sha256')
        if hashes is not None and (not isinstance(hashes,list) or len(hashes)!=2
                or any(not isinstance(h,str) or not re.fullmatch(r'[0-9a-f]{64}',h) for h in hashes)):
            raise ValueError('invalid sample hash provenance')
        vote=judgments.get(pid)
        if vote in (None,'uncertain'):counts['unreviewed']+=1;continue
        if vote not in ('left','right','tie'):raise ValueError('unknown judgment')
        if hashes is None:provenance=False
        else:
            for h in set(hashes):
                hash_briefs[h].add(entry['brief_id'])
                hash_pairs[(entry['brief_id'],h)]+=1
            if hashes[0]==hashes[1]:
                counts['identical_pairs']+=1
                continue
        result='ties' if vote=='tie' else 'wins' if vote==entry['ds_side'] else 'losses'
        counts[result]+=1
        by_brief[entry['brief_id']].append({'wins':1,'ties':.5,'losses':0}[result])
    values=[sum(v)/len(v) for v in by_brief.values()]
    rate=sum(values)/len(values) if values else None; ci=None
    cross_duplicates=sum(len(bs)>1 for bs in hash_briefs.values())
    within_duplicates=sum(n>1 for n in hash_pairs.values())
    if len(values)>=2 and provenance and not (cross_duplicates or within_duplicates or counts['identical_pairs']):
        rng=random.Random(seed); n=len(values)
        draws=sorted(sum(rng.choices(values,k=n))/n for _ in range(5000))
        ci=[draws[124],draws[4874]]
    return {**{k:counts[k] for k in ('wins','ties','losses','unreviewed')},'briefs':len(values),
            'brief_weighted_win_rate':rate,'exploratory_cluster_bootstrap_95ci':ci,
            'cross_brief_duplicate_groups':cross_duplicates if provenance else None,
            'within_brief_duplicate_groups':within_duplicates if provenance else None,
            'identical_pairs':counts['identical_pairs'],
            'interpretation':'exploratory only; independent brief is the unit, not images or reviewers'}

def review_views(path,prefix,max_edge=320):
    """Separate diagnostic thumbnails; no source mutation, crop or scoring."""
    if type(max_edge) is not int or max_edge<1:raise ValueError('max_edge must be positive')
    prefix=pathlib.Path(prefix)
    paths={k:prefix.with_name(prefix.name+'_'+k+'.png') for k in ('color','gray')}
    with Image.open(path) as im:
        if im.format!='PNG' or im.n_frames!=1 or im.getexif().get(274,1)!=1:
            raise ValueError('expected a single upright PNG')
        im.load()
        alpha=im.convert('RGBA').getchannel('A') if 'A' in im.getbands() or 'transparency' in im.info else None
        color=im.convert('RGB');color.thumbnail((max_edge,max_edge),Image.Resampling.LANCZOS)
        gray=ImageOps.grayscale(color)
        if alpha is not None:
            alpha=alpha.resize(color.size,Image.Resampling.LANCZOS)
            color.putalpha(alpha);gray.putalpha(alpha)
        for key,preview in [('color',color),('gray',gray)]:
            with paths[key].open('xb') as out:
                preview.save(out,format='PNG',**({'icc_profile':im.info['icc_profile']} if key=='color' and im.info.get('icc_profile') else {}))
    return paths


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifests',nargs='+',type=pathlib.Path)
    p.add_argument('--out',required=True,type=pathlib.Path)
    p.add_argument('--review-views',action='store_true',help='optional separate color/grayscale thumbnails for human review')
    args=p.parse_args()
    try:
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
    for pair in pairs:
        for side in ('left','right'):
            filename=pair['id']+'_'+side+'.png'
            sample=pathlib.Path(pair[side]).read_bytes()
            if hashlib.sha256(sample).hexdigest()!=key[pair['id']]['image_sha256'][0 if side=='left' else 1]:
                raise ValueError('sample changed after inspection: '+pair['id'])
            (blind/filename).write_bytes(sample)
            pair[side]=filename
    if previews:
        views=blind/'views';views.mkdir()
        for pair in pairs:
            for side in ('left','right'):
                review_views(blind/pair[side],views/(pair['id']+'_'+side))
    for file,value in [('measurements.json',rows),('blind/pairs.json',pairs),('private_key.json',key)]:
        (out/file).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))
    duplicates=collections.Counter(r['image_sha256'] for r in rows if r['status']=='generated')
    return {'planned':len(rows),'generated':sum(r['status']=='generated' for r in rows),
                       'ratio_pass':sum(r['ratio_pass'] is True for r in rows),
                       'native_exact':sum(r['native_exact'] is True for r in rows),'blind_pairs':len(pairs),
                       'identical_pairs':sum(e['image_sha256'][0]==e['image_sha256'][1] for e in key.values()),
                       'duplicate_image_hash_groups':sum(v>1 for v in duplicates.values())}
if __name__=='__main__':main()
