"""Paired diffraction challenge. Checkpoints include measurements without the images."""
from __future__ import annotations
import argparse, gzip, json, hashlib, time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import numpy as np
from .tri_session import classify_all, record, REF
from .tri_bench import match_audit
from .tri_target import presets
from .wave import stand, render, cv2, PROFILES

FILE=Path(__file__).resolve()
PROTOCOL=FILE.parents[1]/'examples/wave/protocol.json'
CFG=json.loads(PROTOCOL.read_text('utf-8'))
METHODS=('raw','guarded','display')


def hashes():
    files=[PROTOCOL,FILE]+[FILE.with_name(x+'.py') for x in
                          ('wave','tri_target','tri_vote','tri_read','tri_session','tri_bench')]
    return {f.name:hashlib.sha256(f.read_text('utf-8').replace('\r\n','\n').encode()).hexdigest()
            for f in files}


def jobs(quick=False):
    out=[]
    for grid,n in ((CFG['grid'],CFG['rig_repeats']),(CFG['sensitivity_grid'],CFG['sensitivity_rig_repeats'])):
        for r in range(1 if quick else n):
            for i,_ in enumerate(presets()):out.append((i,r,grid))
    return out


def path_for(base,job):
    i,r,grid=job
    return base/'parts'/f'g{grid}_s{i:02d}_r{r:02d}.json.gz'


def stimuli(job):
    i,rep,_=job
    serial=i*CFG['rig_repeats']+rep
    start=CFG['image_seed']+CFG['stride']*serial
    rig_seed=CFG['rig_seed']+serial
    jitter=CFG['jitter']
    gen=np.random.default_rng(rig_seed+10000)
    k=0
    for key,step in zip(REF,CFG['manual'],strict=True):
        for _ in range(CFG['manual_count_each']):
            yield key,start+k,rig_seed,step+gen.uniform(-jitter,jitter)
            k+=1
    for step in CFG['steps']:
        for _ in range(CFG['repeats']):
            yield "query",start+k,rig_seed,step
            k+=1


def one(job,base):
    path=path_for(base,job)
    if path.exists():
        with gzip.open(path,'rt',encoding='utf-8') as f:
            prior=json.load(f)
        if (prior['job']!=list(job) or set(prior['profiles'])!=set(PROFILES)
                or any(len(g['query'])!=22 for g in prior['profiles'].values())):
            raise ValueError("Invalid checkpoint")
        return path.stem,"cached"
    cv2.setNumThreads(1)
    i,rep,grid=job
    setup=list(presets())[i]
    profiles={}
    reuse={}
    n=0
    evidence=[]
    for name in PROFILES:
        rows=[]
        for group,seed,rig_seed,step in stimuli(job):
            rig=stand(rig_seed,name)
            if name=='missed_ref' and group!='MF':
                item=dict(reuse[seed])
            else:
                value=step+rig['bias'] if group=='MF' else step
                gray,truth,flux=render(setup,value,rig,seed,grid)
                item=record(group,str(seed),gray)
                status="rejected" if not item["cards"] else (
                    "off" if match_audit(item["cards"],truth) else "ok")
                item.update(status=status,step=value,seed=seed,flux=flux)
                if name=='field':reuse[seed]=dict(item)
                n+=1
                evidence.append((status,flux))
            rows.append(item)
        scored=classify_all(rows,synthetic=True)
        traces=[]
        for row in scored['rows']:
            if row['group']!='query':continue
            traces.append(dict(step=row['step'],seed=row['seed'],status=row['status'],
                               reason=row['reason'],flags=row['flags'],
                               index=row['index'],energy=row['cards'][1]['score'] if row['cards'] else None,
                               **{m:row.get(m,"unknown") for m in METHODS}))
        profiles[name]=dict(query=traces,bias=rig['bias'],calibrated=bool(scored['calibration']),
                            references=[dict(step=a['step'],seed=a['seed'],flags=a['flags'],status=a['status'])
                                        for a in rows if a['group']!='query'])
    if n!=96 or any(len(a["query"])!=22 for a in profiles.values()):
        raise ValueError("Unexpected design")
    for a,b in zip(profiles['field']['query'],profiles['missed_ref']['query'],strict=True):
        if any(a[k]!=b[k] for k in ('step','seed','energy','raw','status','flags')):
            raise RuntimeError("The paired intervention changed a query image")
    result=dict(job=job,profiles=profiles,frames=n,locator=Counter(k for k,_ in evidence),
                min_flux=min(v for _,v in evidence))
    buf=json.dumps(result,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
    tmp=path.with_suffix(".part")
    tmp.write_bytes(gzip.compress(buf,compresslevel=4,mtime=0))
    tmp.replace(path)
    return path.stem,"ok"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--workers',type=int,default=1,choices=range(1,5))
    p.add_argument('--quick',action='store_true',help='Only the first rig of each setup and grid')
    args=p.parse_args()
    root=args.out.resolve()
    stamp=root/'frozen.json'
    freeze=dict(quick=args.quick,hashes=hashes())
    if stamp.exists():
        if freeze!=json.loads(stamp.read_text('utf-8')):raise ValueError("Input changed")
    else:
        root.mkdir(parents=True,exist_ok=False)
        (root/'parts').mkdir()
        stamp.write_text(json.dumps(freeze,sort_keys=True,indent=2)+'\n','utf-8',newline='\n')
    if CFG['profiles']!=list(PROFILES):raise ValueError('Profile mismatch')
    todo=jobs(args.quick)
    t=time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for k,(label,state) in enumerate(pool.map(partial(one,base=root),todo),1):
            print(k,'/',len(todo),label,state,round(time.perf_counter()-t,1),'s',flush=True)
    if hashes()!=freeze['hashes']:raise RuntimeError("Source edited during run")
    print('Completed. Run afnight.wave_stats on this output to build summaries.',flush=True)


if __name__=='__main__':main()
