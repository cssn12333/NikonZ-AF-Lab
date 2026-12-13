"""First-order tracking sensitivity with matched synthetic noise and measured motion."""
from __future__ import annotations
from concurrent.futures import ProcessPoolExecutor
import argparse, csv, gzip, hashlib, io, json, time
from pathlib import Path
from fractions import Fraction as F
from itertools import product
import numpy as np
from . import rates as g

ROOT=Path(__file__).resolve().parents[1]/'examples/lag'
HASH="0f68ce1adb2e95c2d4881028c76e286487b075395fa65b2ad0bf719165744eac"
CLOCK,STEP=g.CLOCK,g.STEP
PLAN=(ROOT/'plan.json').read_text('utf8')
if hashlib.sha256(PLAN.encode()).hexdigest()!=HASH:raise ValueError("Plan changed")
C=json.loads(PLAN)
V=np.array(C["cap"],float)[:,None,None]
TAU=np.array(C["tau_ms"][1:])[:,None,None,None]/1000
N=C["noisy_draws"]
DRAW=[slice(0,1),slice(1,N+1),slice(N+1,2*N+1)]
H=STEP/CLOCK
KEYS=("run","slot","fps","delay","mm","aperture","cap","policy","tau_ms","sd")
COUNTS=("hit","near","far","hit_in","near_in","far_in")


def follow(x,y,velocity,stop,duration,tau=TAU):
    """Track piecewise linear demand x(s)=x+v min(s, stop) from y. tau>0."""
    dt=np.minimum(duration,stop)
    pos=x+velocity*dt
    # Integrate during travel, then exponentially approach a stationary target.
    residual=(y-x)*np.exp(-dt/tau)+velocity*tau*np.expm1(-dt/tau)
    actual=pos+residual*np.exp(-(duration-dt)/tau)
    return pos,actual


def observations(seq,run_idx,slot):
    truth=np.array([float(1/y) for x,y in seq])[:,None]
    z=np.random.default_rng([C["seed"],run_idx,slot]).normal(size=(len(seq),N))
    z[0]=0.
    return np.maximum(0.,np.concatenate([truth,truth+C["noise_sd"][1]*z,truth+C["noise_sd"][2]*z],axis=1))


def series(q,fps,ms):
    width=q.shape[1]
    period=CLOCK//fps
    lag=ms*(CLOCK//1000)
    limit=(len(q)-1)*STEP
    t=period
    x=np.broadcast_to(q[0],(len(V),4,width)).copy()
    y=np.broadcast_to(x,(len(TAU),*x.shape)).copy()
    shots=[]
    if lag>=period:raise ValueError("Initial read not available at first exposure")
    for index,z in enumerate(q):
        start=index*STEP+lag
        if start>limit:break
        delta=z-q[index-1] if index else np.zeros_like(z)
        goal=np.maximum(0.,z+delta*((lag+STEP)/STEP))
        aligned=np.maximum(0.,z+delta*((lag+min(STEP,t-start))/STEP))
        diff=np.stack([z,goal,aligned,goal])-x
        velocity=np.sign(diff)*V
        velocity[:,3]=np.clip(diff[:,3]/H,-V[:,0],V[:,0])
        stop=np.abs(diff)/V
        stop[:,3]=H
        while t<=min(start+STEP,limit):
            if t<=start:raise ValueError("Clock")
            a,b=follow(x,y,velocity,stop,(t-start)/CLOCK)
            shots.append(np.concatenate([a[None],b],axis=0))
            t+=period
        if t>limit:break
        a,b=follow(x,y,velocity,stop,H)
        if (np.max(np.abs(a-x)-V*H)>1e-12 or np.max(np.abs(b-y)-V*H)>1e-12
                or np.max(np.abs(b-a)-V*TAU)>1e-12):
            raise ArithmeticError("Limit violated")
        x,y=a,b
    result=np.array(shots)
    if result.shape!=(limit//period,len(TAU)+1,len(V),4,width) or not np.all(np.isfinite(result)):
        raise ArithmeticError("Shape or nonfinite position")
    if np.min(result)<-1.e-12:raise ArithmeticError("Negative position")
    return result


def evaluate(job):
    run_idx,run,slot,points=job
    q=observations(points,run_idx,slot)
    rows=[]
    primary={}
    worst=0.
    for fps,ms in product((7,8),(30,80)):
        prediction=series(q,fps,ms)
        exact=[]
        for c,value in enumerate(C["cap"]):
            exact.append(g.motion(points,fps,ms*(CLOCK//1000),F(value)))
            error=float(np.max(np.abs(prediction[:,0,c,: ,0]-np.asarray(exact[-1],float))))
            worst=max(worst,error)
            if error>1e-12:raise ArithmeticError("Ideal controller mismatch")
        times=range(CLOCK//fps,(len(points)-1)*STEP+1,CLOCK//fps)
        xy=[g.d.label(points,t) for t in times]
        shape=(len(xy),1,1,1,1)
        truth=np.array([float(1/y) for x,y in xy]).reshape(shape)
        for mm,ap in product((35,85),("4","1.8")):
            inside=np.array([abs(x)*mm<=18*y for x,y in xy]).reshape(shape)
            full,visible=len(xy),int(np.sum(inside))
            signed=(prediction-truth)*mm**2/(float(ap)*(1.-mm*prediction/1000))
            if np.min(np.abs(np.abs(signed)-12))<1e-9:
                raise ArithmeticError("Inspect a decision boundary")
            hit=np.abs(signed)<=12
            near=signed>12
            hh=hit.sum(axis=0)
            aa=near.sum(axis=0)
            ih=(hit & inside).sum(axis=0)
            ia=(near & inside).sum(axis=0)
            checks=[g.r.window(mm,ap,12,1/y) for x,y in xy]
            for c,path in enumerate(exact):
                counted=np.array([[low<=p<=high for p in values]
                                  for (low,high),values in zip(checks,path,strict=True)])
                if not np.array_equal(counted,hit[:,0,c,:,0]):raise ArithmeticError("Different baseline")
            if (fps,ms,mm,ap)==(7,30,85,"1.8"):
                for k in ("ramp","secant","timed"):
                    for c,cap in enumerate(C["cap"]):
                        primary[k+"_"+cap]=hh[2,c,g.POL.index(k),DRAW[1]].copy()
            counts=np.stack((hh,aa,full-hh-aa,ih,ia,visible-ih-ia),axis=-1)
            for j,sl in enumerate(DRAW):
                data=counts[:,:,:,sl,:].sum(axis=3)
                for a,c,k in product(range(4),range(2),range(4)):
                    key=(run,slot,fps,ms,mm,ap,C["cap"][c],g.POL[k],C["tau_ms"][a],C["noise_sd"][j])
                    rows.append(dict(zip(KEYS,key,strict=True),shots=full,visible=visible,draws=N if j else 1,
                                     **dict(zip(COUNTS,map(int,data[a,c,k]),strict=True))))
    return rows,primary,worst


def groups(source):
    # Verify previously used segments, then apply the same selection to unused IDs.
    earlier,_=g.groups(source)
    if len(earlier)!=72:raise ValueError("Changed original selection")
    keep=[]
    statuses=[]
    for ri,run in enumerate(g.d.plan()["runs"]):
        tracks=g.d.parse(g.d.source(source,run))
        ids=set(tracks)
        for _ in range(2):ids-=set(g.d.sample(ids))
        if len(ids)!=len(tracks)-24:raise ArithmeticError("Overlap")
        for slot,i in enumerate(g.d.sample(ids),1):
            why,points=g.d.crop(tracks[i])
            statuses.append(dict(run=run,slot=slot,status=why,samples=len(points)))
            if points:keep.append((ri,run,slot,points))
    return keep,statuses


def run(source,out,workers):
    start=time.perf_counter()
    jobs,statuses=groups(source)
    out.mkdir(parents=True)
    g.r.save(out/"segments.csv",statuses)
    totals={}
    worst=0.
    n=0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        with (out/"records.csv.gz").open("xb") as raw, gzip.GzipFile(filename="",fileobj=raw,mode="wb",mtime=0) as packed:
            with io.TextIOWrapper(packed,encoding="utf8",newline="") as stream:
                for i,(rows,sums,err) in enumerate(pool.map(evaluate,jobs)):
                    if not i:
                        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
                        writer.writeheader()
                    writer.writerows(rows)
                    for k,v in sums.items():totals[k]=totals.get(k,0)+v
                    worst=max(worst,err)
                    n+=len(rows)
                    print(i+1,"/",len(jobs),"rows",n,round(time.perf_counter()-start,2),"s",flush=True)
    g.r.save(out/"draws.csv",[dict(draw=i+1,**{k:int(v[i]) for k,v in totals.items()}) for i in range(N)])
    note=dict(segments=len(jobs),rows=n,max_error=worst,plan_hash=HASH,
              sources={p.name:hashlib.sha256(p.read_text("utf8").encode()).hexdigest()
                       for p in (Path(__file__),Path(g.__file__),Path(g.d.__file__),Path(g.r.__file__))})
    (out/"check.json").write_text(json.dumps(note,indent=2)+"\n","utf8",newline="\n")
    print(note)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,default=2)
    args=p.parse_args()
    run(args.source,args.out,args.workers)
