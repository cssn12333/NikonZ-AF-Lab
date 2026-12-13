"""Fixed reference and unilateral artifact experiment on a fresh synthetic cohort."""
from __future__ import annotations
import argparse, csv, hashlib, json, math, time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from statistics import median
import numpy as np
from .tri_session import record, classify_all
from .tri_target import Setup
from .wave import render, stand, cv2

HERE=Path(__file__).resolve()
PLAN=HERE.parents[1]/'examples/witness/protocol.json'
CFG=json.loads(PLAN.read_text('utf8'))
CONDITIONS=tuple(CFG['conditions'])
CALS=tuple(CFG['calibrations'])
COUNT=len(CFG['steps'])*CFG['reps']*len(CONDITIONS)*len(CALS)


def fingerprint():
    files=[PLAN,HERE]+[HERE.with_name(n+'.py') for n in
                      ('wave','tri_target','tri_session','tri_read','tri_vote')]
    return {p.name:hashlib.sha256(p.read_text('utf8').replace('\r\n','\n').encode()).hexdigest()
            for p in files}


def jobs(pilot=False):
    # Pilot runs use different scene indices and never count towards the main set.
    indices=(CFG['rigs'],) if pilot else range(CFG['rigs'])
    return [(i,j) for j in indices for i in range(len(CFG['setups']))]


def name(job):
    return "s%d_r%02d.csv"%job


def stimuli(job):
    setup,rep=job
    serial=rep*len(CFG['setups'])+setup
    seed=CFG['stand_seed']+serial
    start=CFG['image_seed']+100*serial
    rng=np.random.default_rng(seed+450000)
    bias=float(rng.choice((-1,1)))*rng.uniform(.23,.47)
    refs={k:[] for k in ('ends',*CALS)}
    for i,(k,d) in enumerate((('NEAR',1),('FAR',-1))):
        for j in range(3):
            refs['ends'].append((k,d+rng.uniform(-.04,.04),start+i*3+j))
    for j in range(3):
        off=rng.uniform(-.04,.04)
        refs['centered'].append(('MF',off,start+6+j))
        refs['biased'].append(('MF',bias+off,start+6+j))
    for j in range(9):
        step=bias+(j-4)*.15+rng.uniform(-.04,.04)
        refs['sweep'].append(('MF',step,start+9+j))
    queries=[]
    for d in CFG['steps']:
        for j in range(CFG['reps']):
            queries.append((d,j,start+18+len(queries),int(rng.choice((0,2))),
                            rng.uniform(.45,.70),rng.uniform(.85,1.60)))
    return seed,bias,refs,queries


def altered(im,side,gain,sigma):
    if im.ndim!=2 or im.dtype!=np.uint8 or side not in (0,2) or not (0<gain<1 and sigma>0):
        raise ValueError('Expected a luma image and side index 0 or 2')
    w=im.shape[1]//3
    section=slice(0,w) if side==0 else slice(im.shape[1]-w,None)
    def quant(v):
        return np.clip(np.rint(255*np.maximum(v,0)**(1/2.2)),0,255).astype(np.uint8)
    a=(im.astype(np.float32)/255)**2.2
    b=cv2.GaussianBlur(a,(0,0),sigma)
    yield 'clean',im
    for label,src,amount in [('dim_one',a,gain),('soft_one',b,1.),('joint',b,gain)]:
        result=im.copy()
        result[:,section]=quant(src[:,section]*amount)
        yield label,result
    yield 'soft_all',quant(b)


def top_three(records):
    visible=[q for q in records if q['cards']]
    return sorted(visible,key=lambda r:-r['cards'][1]['score'])[:3]


def relative(cards,refs):
    if not cards or len(refs)<3 or not all(r['cards'] for r in refs):
        return None
    return tuple(cards[k]['score']/median(r['cards'][k]['score'] for r in refs) for k in (0,2))


def require_two(label,ratios):
    if label in ('unknown','center'):return label
    if label not in ('near','far'):raise ValueError('Invalid label')
    if ratios is None:return 'unknown'
    up,down=ratios if label=='near' else ratios[::-1]
    if not all(math.isfinite(v) and v>0 for v in (up,down)):raise ValueError('Invalid score')
    return label if up>=1.08 and down<=1./1.08 else 'unknown'


def score(anchors,queries,calibration):
    refs=anchors[calibration]
    if calibration=='sweep':refs=top_three(refs)
    picked=','.join(str(r['file']) for r in refs)
    mid=median(v['focus'] for v in refs) if len(refs)==3 else None
    # classify_all updates its row records, so each calibration gets separate copies.
    result=classify_all([dict(v) for v in [*anchors['ends'],*refs,*queries]],synthetic=True)
    for r in result['rows']:
        if r['group']!='query':continue
        ratios=relative(r['cards'],refs)
        label=require_two(r['display'],ratios)
        yield dict(cal=calibration,cal_ok=int(bool(result['calibration'])),picked=picked,
                   mf_mid=round(mid,7) if mid is not None else None,seed=int(r['file']),
                   step=r['step'],sample=r['sample'],condition=r['condition'],side=r['side'],
                   gain=round(r['gain'],7),sigma=round(r['sigma'],7),
                   left=round(ratios[0],7) if ratios else None,right=round(ratios[1],7) if ratios else None,
                   display=r['display'],reciprocal=label,flags='|'.join(r['flags']),reason=r['reason'])


def generate(job):
    i,j=job
    cfg=Setup(*CFG['setups'][i],diameter_px=CFG['gap'])
    seed,bias,refs,queries=stimuli(job)
    rig=stand(seed,'field')
    anchors={k:[] for k in refs}
    flux=1.
    for key,frames in refs.items():
        for group,step,rng in frames:
            im,_,ratio=render(cfg,step,rig,rng)
            flux=min(flux,ratio)
            item=record(group,str(rng),im)
            item.update(focus=step)
            anchors[key].append(item)
    data=[]
    for d,rep,rng,side,gain,sigma in queries:
        im,truth,ratio=render(cfg,d,rig,rng)
        flux=min(flux,ratio)
        # Check only the stimulus design using truth. The score functions see just observations.
        w=im.shape[1]//3
        for p,card in enumerate(truth):
            if abs(card['x']-(p+.5)*w)+card['side']*.60>w*.5:
                raise RuntimeError('A card could straddle the intervention boundary')
        for condition,test in altered(im,side,gain,sigma):
            row=record('query',str(rng),test)
            row.update(step=d,sample=rep,condition=condition,side=side,gain=gain,sigma=sigma)
            data.append(row)
    if set(r['condition'] for r in data)!=set(CONDITIONS):raise ValueError('Condition mismatch')
    rows=[dict(setup=i,rep=j,bias=round(bias,7),flux=round(flux,8),**row)
          for q in CALS for row in score(anchors,data,q)]
    if len(rows)!=COUNT:raise ValueError('Incomplete scores')
    return rows


def run(job,base):
    cv2.setNumThreads(1)
    out=base/'parts'/name(job)
    if out.is_file():
        with out.open('r',encoding='utf8',newline='') as f:
            if len(list(csv.DictReader(f)))!=COUNT:raise ValueError('Bad checkpoint')
        return out.name,'cached'
    rows=generate(job)
    tmp=out.with_suffix('.part')
    with tmp.open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(out)
    return out.name,'done'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--pilot',action='store_true')
    p.add_argument('--workers',default=1,choices=(1,2,3),type=int)
    a=p.parse_args()
    root=a.out.resolve()
    marker=root/'frozen.json'
    freeze=dict(hashes=fingerprint(),pilot=a.pilot)
    if marker.exists():
        if freeze!=json.loads(marker.read_text('utf8')):raise ValueError('Inputs changed')
    else:
        root.mkdir(parents=True,exist_ok=False)
        (root/'parts').mkdir()
        marker.write_text(json.dumps(freeze,indent=2)+'\n','utf8',newline='\n')
    joblist=jobs(a.pilot)
    start=time.perf_counter()
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for k,(path,status) in enumerate(pool.map(partial(run,base=root),joblist),1):
            print(k,'/',len(joblist),path,status,round(time.perf_counter()-start,1),'s',flush=True)
    if fingerprint()!=freeze['hashes']:raise ValueError('Inputs changed')
    print('Ready for afnight.witness_stats')


if __name__=='__main__':main()
