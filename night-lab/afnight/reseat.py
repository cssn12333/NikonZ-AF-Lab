"""Independent test of selecting a setting, then re-shooting three references."""
from __future__ import annotations
import argparse, csv, hashlib, json, time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import numpy as np
from .witness import stimuli, top_three
from .tri_target import Setup
from .tri_session import record, classify_all
from .wave import stand,render,cv2

FILE=Path(__file__).resolve()
PLAN=FILE.parents[1]/'examples/reseat/protocol.json'
CFG=json.loads(PLAN.read_text('utf8'))
ARMS=tuple(CFG['methods'])


def hashes():
    core=['wave','tri_target','tri_vote','tri_read','tri_session','witness']
    src=[FILE,PLAN,PLAN.parents[1]/'witness/protocol.json']+[FILE.with_name(k+'.py') for k in core]
    return {f.relative_to(FILE.parents[1]).as_posix():hashlib.sha256(f.read_text('utf8').encode()).hexdigest()
            for f in src}


def jobs(pilot=False):
    return [(i,r) for r in ((CFG['rigs'],) if pilot else range(CFG['rigs'])) for i in range(4)]


def name(job):
    return 's%d_r%03d.csv'%job


def schedule(job):
    i,r=job
    rig,bias,refs,queries=stimuli((i,r+CFG['rep_offset']))
    index=4*r+i
    key=CFG['seed_new']+100*index
    probe=CFG['seed_probe']+100*index
    displacement=np.random.default_rng(key+95).uniform(-.2,.2)
    return rig,bias,refs,queries,key,probe,displacement


def energy(r):
    return r['cards'][1]['score'] if r['cards'] else None


def rank(trials):
    valid=[i for i,r in enumerate(trials) if energy(r) is not None]
    # Keep the earliest tied trial. No use of focus, scene identity or query data.
    return sorted(valid,key=lambda i:-energy(trials[i]))


def challenge(job):
    i,j=job
    seed,bias,refs,queries,base,probe,displacement=schedule(job)
    cfg=Setup(*CFG['setups'][i])
    fixture=stand(seed,'field')
    fractions=[]
    def capture(group,step,q):
        frame,_,flux=render(cfg,step,fixture,q)
        fractions.append(flux)
        return record(group,str(q),frame)
    anchors={k:[capture(*x) for x in draw] for k,draw in refs.items()}
    order=rank(anchors['sweep'])
    valid=bool(order)
    # A failed search gets no locked references. Still generate every planned query.
    chosen=order[0] if valid else -1
    target=refs['sweep'][chosen][1] if valid else 0.
    arms={'nominal':anchors['centered'],'biased':anchors['biased'],'mixed':top_three(anchors['sweep'])}
    for group,shift in [('locked',0),('returned',displacement)]:
        batch=[capture('MF',target+shift,base+v) for v in range(3)]
        arms[group]=batch if valid else []
    trials=[energy(capture('extra',d,probe+k)) for k,(_,d,_) in enumerate(refs['sweep'])]
    center=energy(capture('extra',0,probe+9))
    complete=valid and center is not None and all(v is not None for v in trials)
    regret=1.-trials[chosen]/max(trials+[center]) if complete else None
    test=[]
    for step,k,q,_,_,_ in queries:
        item=capture('query',step,q)
        item.update(step=step,sample=k,test='geometric')
        test.append(item)
    for k in range(2):
        item=capture('query',target,base+3+k)
        item.update(step=0,sample=k,test='repeat')
        test.append(item)
    # 21 references + six reshoots + ten independent peak checks + 20 questions.
    if len(fractions)!=57:raise ValueError('Render count')
    rig=dict(setup=i,rep=j,bias=round(bias,9),selected=chosen,
             chosen_step=round(target,9) if valid else '',return_error=round(displacement,9),
             regret=round(regret,9) if regret is not None else '',min_flux=round(min(fractions),9))
    rows=[]
    for group in ARMS:
        batch=[dict(q) for q in [*anchors['ends'],*arms[group],*test]]
        score=classify_all(batch,synthetic=True)
        why=next((w.partition('。')[2] for w in score['warnings'] if w.startswith('无法标定')),'')
        for r in score['rows']:
            if r['group']!='query':continue
            label=r['display']
            if r['test']=='repeat' and not valid:label='unknown'
            rows.append(dict(**rig,arm=group,calibrated=int(bool(score['calibration'])),
                             failure=why,seed=r['file'],test=r['test'],step=r['step'],replicate=r['sample'],
                             display=label,reason=r['reason'],flags='|'.join(r['flags'])))
    if len(rows)!=100:raise ValueError('Query count')
    return rows


def run(job,base):
    cv2.setNumThreads(1)
    out=base/'parts'/name(job)
    if out.is_file():
        with out.open('r',encoding='utf8',newline='') as f:
            if len(list(csv.DictReader(f)))!=100:raise ValueError('Bad checkpoint')
        return out.name,'cached'
    rows=challenge(job)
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
    freeze=dict(hashes=hashes(),pilot=a.pilot)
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
    if hashes()!=freeze['hashes']:raise ValueError('Inputs changed')
    print('Ready for afnight.reseat_stats')


if __name__=='__main__':main()
