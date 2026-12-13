"""Frozen local-geometry audit on photographed texture; no source pixels exported."""
from __future__ import annotations

import argparse, csv, io, hashlib, json, zipfile
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import numpy as np
from PIL import Image
from .forest import metadata, selected_dataset, frame, unique, digest
from .tri_read import cv2
from .tri_optics import disc_kernel, motion_kernel

PLAN_PATH=Path(__file__).resolve().parents[1]/'examples/texture/protocol.json'
PLAN=json.loads(PLAN_PATH.read_text('utf-8'))
DIRS=((1,0),(-1,0),(0,1),(0,-1))
MODES=('fixed','template','oracle')
SEED=PLAN['noise_seed']


def target(points):
    if not points:return None
    a,b=min(points,key=lambda p:((p[0]-192)**2+(p[1]-128)**2,p[0],p[1]))
    return round(a),round(b)


def patches(meta,archive,totals):
    h=hashlib.sha256()
    with archive.open('rb') as stream:
        for buf in iter(lambda:stream.read(1048576),b''):h.update(buf)
    if h.hexdigest()!=PLAN['archive']['sha256']:raise ValueError("Unverified PNG bundle")
    dataset={v['key']:v for v in selected_dataset(meta) if v['cohort']=='hard'}
    split=unique(json.loads(meta['data/annotations-2026-10-25/splits/evaluation-split-v1.json'])['images'])
    with zipfile.ZipFile(archive) as entries:
        info=json.loads(entries.read('manifest.json'))
        rows=unique(info['images'])
        if (set(rows)!=set(dataset) or len(rows)!=500 or len(entries.namelist())!=501
                or (info['width'],info['height'])!=(384,256)):
            raise ValueError("Unexpected cohort")
        for key,row in sorted(rows.items()):
            raw=entries.read(row['png'])
            if not row['png_sha256']==split[key]['png_sha256']==digest(raw):raise ValueError(key)
            with Image.open(io.BytesIO(raw)) as im:
                if im.mode!='RGB' or im.size!=(384,256):raise ValueError("Unexpected color or size")
                rgb=np.asarray(im)
            sha=digest(np.moveaxis(rgb,2,0).tobytes())
            if not sha==dataset[key]['sha']==row['input_sha256']:raise ValueError('Pixel mismatch '+key)
            f=frame(dataset[key])
            s=split[key]['split']
            if row['group']!=f['group'] or row['historical_split']!=s:raise ValueError("Unexpected split")
            totals[s,'verified']+=1
            center=target(f['gt'])
            if center is None:
                totals[s,'no_eye']+=1
                continue
            totals[s,'labelled']+=1
            x,y=center
            if not(34<=x<=384-34 and 34<=y<=256-34):
                totals[s,'border']+=1
                continue
            totals[s,'eligible']+=1
            gray=cv2.cvtColor(rgb[y-34:y+34,x-34:x+34],cv2.COLOR_RGB2GRAY)
            yield key,f['group'],s,gray


def crop(p,size,xy=(0,0)):
    x,y=xy
    j=p.shape[0]//2+y-size//2
    i=p.shape[1]//2+x-size//2
    if min(i,j)<0 or i+size>p.shape[1] or j+size>p.shape[0]:raise ValueError('Clipped')
    return p[j:j+size,i:i+size]


def gradients(p):
    a=p.astype(np.float32)
    kw=dict(ksize=3,borderType=cv2.BORDER_REFLECT_101)
    u=cv2.Sobel(a,cv2.CV_32F,1,0,**kw)
    v=cv2.Sobel(a,cv2.CV_32F,0,1,**kw)
    return u*u+v*v


def energy(power):return round(float(power.mean()),2)


def compare(ref,cur):
    if not(ref>0 and cur>=0):return None,None
    return int(cur>=2*ref or 2*cur<=ref),int(2*cur<=ref)


def offsets(gray):
    halo=gradients(gray)
    for size in PLAN['sizes']:
        ref=energy(gradients(crop(gray,size)))
        whole=energy(crop(halo,size))
        for delta in PLAN['offsets']:
            for a,b in DIRS:
                xy=(a*delta,b*delta)
                now=energy(gradients(crop(gray,size,xy)))
                around=energy(crop(halo,size,xy))
                for method,left,right in (('crop',ref,now),('halo',whole,around)):
                    jump,drop=compare(left,right)
                    yield size,delta,method,jump,drop


def correlate(ref,test,guess):
    template=crop(ref,32)
    if template.max()==template.min():return None
    block=crop(test,48,guess)
    cc=cv2.matchTemplate(block,template,cv2.TM_CCOEFF_NORMED)
    _,value,_,index=cv2.minMaxLoc(cc)
    if not value>=.60:return None
    return guess[0]+index[0]-8,guess[1]+index[1]-8


def asgray(x):return np.clip(np.rint(x),0,255).astype(np.uint8)


def variants(gray,n1,n2,angle):
    base=gray.astype(np.float32)
    a=asgray(base+n1)
    b=asgray(base+n2)
    yield 'unchanged',gray,gray
    yield 'noise',a,b
    yield 'gain',a,asgray(.7*base+n2)
    ok,encoded=cv2.imencode('.jpg',b,[cv2.IMWRITE_JPEG_QUALITY,55])
    if not ok:raise RuntimeError('JPEG')
    yield 'jpeg55',a,cv2.imdecode(encoded,cv2.IMREAD_GRAYSCALE)
    for name,k in (('disk2',disc_kernel(2)),('disk3',disc_kernel(3)),('motion6',motion_kernel(6,angle))):
        yield name,a,asgray(cv2.filter2D(base,-1,k)+n2)


def scores(chart,xy):
    q=crop(chart,24,xy)
    var=float(np.var(q,dtype=np.float64))
    e=energy(gradients(q))
    return e,e/var if var>0 else -1.


def challenges(gray,index):
    for d,(a,b) in enumerate(DIRS):
        guess=(4*a,4*b)
        for rep in range(4):
            rng=np.random.default_rng([SEED,index,d,rep])
            n1,n2=rng.normal(0,1.2,(2,*gray.shape)).astype(np.float32)
            trials=variants(gray,n1,n2,rng.uniform(0,np.pi))
            for expected,(name,ref,query) in zip(PLAN['profiles'],trials,strict=True):
                if name!=expected:raise ValueError(name)
                baseline=scores(ref,(0,0))
                match=correlate(ref,query,guess)
                for mode,xy in zip(MODES,(guess,match,(0,0)),strict=True):
                    vals=scores(query,xy) if xy is not None else [-1,-1]
                    for metric,one,two in zip(('energy','variance_scaled'),baseline,vals,strict=True):
                        _,drop=compare(one,two)
                        yield name,mode,metric,drop,xy==(0,0),xy is None

def agg(values):
    """N comparisons, including unmeasurable trials in the denominator."""
    arr=list(values)
    if not arr:raise ValueError('No cases')
    return len(arr),sum(v==1 for v in arr),sum(v is None for v in arr)


def weighted(by_frame):
    """Each leakage group has equal weight, each source equal within group."""
    by_group=defaultdict(list)
    for (split,g,key),rows in by_frame.items():
        n,h,u=agg(rows)
        by_group[split,g].append((h/n,u/n))
    hit=mean(mean(x[0] for x in v) for v in by_group.values())
    return len(by_group),round(100*hit,4)


def rates(by_frame):
    n,h,u=agg(x for v in by_frame.values() for x in v)
    ng,p=weighted(by_frame)
    return dict(images=len(by_frame),groups=ng,comparisons=n,events=h,unknown=u,
                percentage=round(100*h/n,4),equal_group_percentage=p)


def stratified(by_frame):
    """Descriptive group bootstrap. Identical stream for all paired outcomes."""
    rng=np.random.default_rng(PLAN['bootstrap_seed'])
    by_group=defaultdict(list)
    for (split,g,key),rows in sorted(by_frame.items()):
        n,h,u=agg(rows)
        by_group[split,g].append(h/n)
    series=defaultdict(list)
    for (s,g),obs in sorted(by_group.items()):series[s].append(mean(obs))
    draws=[]
    for s,vals in sorted(series.items()):
        draws.append(rng.choice(np.asarray(vals,dtype=float),size=(4096,len(vals)),replace=True))
    pct=100*np.hstack(draws).mean(axis=1)
    return [round(float(x),4) for x in np.quantile(pct,[.025,.975])]


def summary(source,archive,dest):
    if dest.exists():raise FileExistsError(dest)
    cv2.setNumThreads(1)
    tallies=Counter()
    values=defaultdict(lambda:defaultdict(list))
    extra=defaultdict(lambda:defaultdict(list))
    counts=defaultdict(Counter)
    for j,(key,g,s,gray) in enumerate(patches(metadata(source),archive,tallies)):
        unit=(s,g,key)
        for size,d,m,jump,drop in offsets(gray):
            values[size,d,m,'either'][unit].append(jump)
            values[size,d,m,'drop'][unit].append(drop)
        for name,mode,metric,event,exact,failed in challenges(gray,j):
            k=name,mode,metric
            extra[k][unit].append(event)
            counts[k]['exact']+=int(exact)
            counts[k]['failed']+=int(failed)
        if j%20==0:print('Measured',j+1,flush=True)
    included=sum(tallies[s,'eligible'] for s in ('train','val','test'))
    if (sum(tallies[s,'labelled'] for s in ('train','val','test'))!=192 or
            sum(tallies[s,'verified'] for s in ('train','val','test'))!=500):
        raise ValueError(tallies)
    tables=defaultdict(list)
    for k,v in sorted(values.items()):
        if len(v)!=included or any(len(a)!=4 for a in v.values()):raise ValueError("Unbalanced offset")
        size,d,m,outcome=k
        row=dict(size=size,offset=d,method=m,outcome=outcome,**rates(v))
        tables['offsets'].append(row)
        if k[:3]==(24,4,'crop'):
            a,b=stratified(v)
            tables['primary'].append(dict(**row,lower_pct=a,upper_pct=b))
            for split in ('train','val','test'):
                part={i:t for i,t in v.items() if i[0]==split}
                if part:tables['by_split'].append(dict(outcome=outcome,split=split,**rates(part)))
            for (s,g,image),obs in sorted(v.items()):
                n,h,u=agg(obs)
                tables['per_image'].append(dict(split=s,group=g,image=image,outcome=outcome,n=n,events=h,unknown=u))
    for k,v in sorted(extra.items()):
        if len(v)!=included or any(len(a)!=16 for a in v.values()):raise ValueError("Unbalanced challenge")
        name,mode,metric=k
        tables['challenge'].append(dict(profile=name,mode=mode,metric=metric,**rates(v),**counts[k]))
        groups=defaultdict(list)
        for (s,g,key),obs in sorted(v.items()):groups[s,g].extend(obs)
        for (s,g),obs in sorted(groups.items()):
            n,h,u=agg(obs)
            tables['by_group'].append(dict(profile=name,mode=mode,metric=metric,split=s,group=g,
                                           images=n//16,n=n,events=h,unknown=u))
    dest.mkdir(parents=True)
    for title,rows in tables.items():
        with (dest/(title+'.csv')).open('w',encoding='utf8',newline='') as stream:
            w=csv.DictWriter(stream,fieldnames=rows[0])
            w.writeheader()
            w.writerows(rows)
    inventory={s:{name:tallies[s,name] for name in ('verified','labelled','no_eye','border','eligible')}
               for s in ('train','val','test')}
    report=dict(archive_sha256=PLAN['archive']['sha256'],counts=inventory,
                sources={p.name:digest(p.read_text('utf-8').encode()) for p in [
                    PLAN_PATH,Path(__file__),Path(__file__).with_name('forest.py'),
                    Path(__file__).with_name('tri_optics.py')]})
    (dest/'checks.json').write_text(json.dumps(report,indent=2)+'\n','utf-8',newline='\n')
    return tables['primary']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',required=True,type=Path)
    p.add_argument('--archive',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    print(summary(a.data,a.archive,a.out),flush=True)


if __name__=='__main__':main()
