"""Offline, external experiment utilities; no DS runtime imports or image mutation."""
import argparse, collections, hashlib, json, math, pathlib, random, shutil, struct

def ratio_error(w,h,ratio):
    a,b=map(float,ratio.split(':'))
    if min(w,h,a,b)<=0:raise ValueError('invalid ratio or dimension')
    return abs((w/h)/(a/b)-1)

def geometry_observation(target, observed):
    """Compare two explicitly annotated normalized boxes; never infer an image's box."""
    if target is None or observed is None:return None
    for box in (target,observed):
        if (not isinstance(box,(list,tuple)) or len(box)!=4 or
            any(not isinstance(x,(int,float)) or isinstance(x,bool) or not math.isfinite(x) for x in box) or
            min(box)<0 or min(box[2:])<=0 or box[0]+box[2]>1.000001 or box[1]+box[3]>1.000001):
            raise ValueError('invalid normalized box')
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

def png_size(p):
    with p.open('rb') as f: head=f.read(29)
    if len(head)!=29 or head[:8]!=b'\x89PNG\r\n\x1a\n' or head[12:16]!=b'IHDR':
        raise ValueError('not a PNG header')
    w,h=struct.unpack('>II',head[16:24])
    if not w or not h:raise ValueError('invalid PNG size')
    return w,h

def inspect_manifest(path):
    rows=[];seen=set()
    path=pathlib.Path(path)
    for b in json.loads(path.read_text())['briefs']:
        if {(s['arm'],s['rep']) for s in b['samples']}!={(a,n) for a in ('baseline','ds') for n in (1,2)} or len(b['samples'])!=4:
            raise ValueError('missing or extra preregistered slots: '+b['id'])
        for s in b['samples']:
            k=(b['id'],s['arm'],s['rep'])
            if k in seen or s['arm'] not in ('baseline','ds'):raise ValueError('duplicate or invalid sample '+str(k))
            seen.add(k)
            row=dict(brief_id=b['id'],category=b['category'],brief=b['brief'],aspect_ratio=b['aspect_ratio'],
                     arm=s['arm'],rep=s['rep'],status=s['status'],path=None,width=None,height=None,ratio_error=None,ratio_pass=None,
                     prompt_sha256=hashlib.sha256(s['prompt'].encode()).hexdigest(),error=s.get('error'),attempted=s.get('attempted'))
            if s['status']=='generated':
                p=(path.parent/s['path']).resolve()
                if not p.is_relative_to(path.parent.resolve()):raise ValueError('sample escaped manifest directory')
                w,h=png_size(p); e=ratio_error(w,h,b['aspect_ratio'])
                row.update(path=str(p),width=w,height=h,ratio_error=e,ratio_pass=e<=.01,
                           image_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            elif s['status']!='failed':raise ValueError('unknown sample status')
            rows.append(row)
    return rows

def blind_pairs(rows,seed=20270101):
    grouped=collections.defaultdict(dict)
    for r in rows:
        if r['status']=='generated':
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
        key[pid]=dict(brief_id=b,category=arms[left]['category'],rep=rep,ds_side='left' if left=='ds' else 'right')
    return pairs,key

def summarize_judgments(key,judgments,seed=20270101):
    if set(judgments)-set(key):raise ValueError('unknown pair')
    counts=collections.Counter(); by_brief=collections.defaultdict(list)
    for pid,entry in key.items():
        vote=judgments.get(pid)
        if vote in (None,'uncertain'):counts['unreviewed']+=1;continue
        if vote not in ('left','right','tie'):raise ValueError('unknown judgment')
        result='ties' if vote=='tie' else 'wins' if vote==entry['ds_side'] else 'losses'
        counts[result]+=1
        by_brief[entry['brief_id']].append({'wins':1,'ties':.5,'losses':0}[result])
    values=[sum(v)/len(v) for v in by_brief.values()]
    rate=sum(values)/len(values) if values else None; ci=None
    if len(values)>=2:
        rng=random.Random(seed); n=len(values)
        draws=sorted(sum(rng.choices(values,k=n))/n for _ in range(5000))
        ci=[draws[124],draws[4874]]
    return {**{k:counts[k] for k in ('wins','ties','losses','unreviewed')},'briefs':len(values),
            'brief_weighted_win_rate':rate,'exploratory_cluster_bootstrap_95ci':ci,
            'interpretation':'exploratory only; independent brief is the unit, not images or reviewers'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifests',nargs='+',type=pathlib.Path)
    p.add_argument('--out',required=True,type=pathlib.Path)
    args=p.parse_args(); rows=sum((inspect_manifest(m) for m in args.manifests),[])
    identities=[(r['brief_id'],r['arm'],r['rep']) for r in rows]
    if len(set(identities))!=len(identities):raise ValueError('duplicate experiment slots across manifests')
    args.out.mkdir(parents=True,exist_ok=False)
    pairs,key=blind_pairs(rows); blind=args.out/'blind';blind.mkdir()
    for pair in pairs:
        for side in ('left','right'):
            filename=pair['id']+'_'+side+'.png'
            shutil.copyfile(pair[side],blind/filename)
            pair[side]=filename
    for file,value in [('measurements.json',rows),('blind/pairs.json',pairs),('private_key.json',key)]:
        (args.out/file).write_text(json.dumps(value,ensure_ascii=False,indent=2))
    print(json.dumps({'planned':len(rows),'generated':sum(r['status']=='generated' for r in rows),
                       'ratio_pass':sum(r['ratio_pass'] is True for r in rows),'blind_pairs':len(pairs)}))
if __name__=='__main__':main()
