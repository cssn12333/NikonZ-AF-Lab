"""Fixed look-ahead and least squares ablation on an additional trajectory split."""
from __future__ import annotations
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as F
from pathlib import Path
from itertools import product
import argparse,csv,gzip,hashlib,io,json
import numpy as np
from . import lag as l

ROOT=Path(__file__).resolve().parents[1]/"examples/lead"
HASH="5c32bc5fdcd99c7531b1e194642ace3dc6eee02ef4938718b5536b6c34bd8b98"
plan=(ROOT/"plan.json").read_text("utf8")
if hashlib.sha256(plan.encode()).hexdigest()!=HASH:raise ValueError("Plan mismatch")
C=json.loads(plan)
if not (C["noise"]==l.C["noise_sd"] and C["tau_ms"]==l.C["tau_ms"] and
        C["caps"]==l.C["cap"] and C["draws"]==l.N):raise ValueError("Incompatible grid")
POL=("secant","ramp","fit4","lead2","lead4")
LEAD=C["assumed_lead_ms"]/1000
K=l.CLOCK//1000


def groups(source):
    known,_=l.groups(source)
    if len(known)!=36:raise ValueError("Unexpected previous split")
    jobs=[]
    checks=[]
    for ri,run in enumerate(l.g.d.plan()["runs"]):
        records=l.g.d.parse(l.g.d.source(source,run))
        ids=set(records)
        for _ in range(3):
            ids-=set(l.g.d.sample(ids))
        if len(ids)!=len(records)-36:raise ValueError("Earlier splits overlap")
        for slot,num in enumerate(l.g.d.sample(ids),1):
            why,path=l.g.d.crop(records[num])
            checks.append(dict(run=run,slot=slot,status=why,samples=len(path)))
            if path:jobs.append((ri,run,slot,path))
    return jobs,checks


def forecasts(recent,horizon):
    """horizon in units of the 16 Hz measurement interval. Time of newest sample = 0."""
    n=len(recent)
    if n<1 or n>4:raise ValueError("Reading count")
    last=recent[-1]
    if n==1:return np.stack([last]*5)
    k=np.arange(n)-(n-1)*.5
    slope=(k[:,None]*recent).sum(axis=0)/np.dot(k,k)
    center=np.mean(recent,axis=0)+slope*((n-1)*.5)
    rate=last-recent[-2]
    h2=horizon+LEAD/l.H
    simple=last+rate*horizon
    return np.maximum(0.,np.stack([simple,simple,center+slope*horizon,last+rate*h2,center+slope*h2]))


def positions(meas,fps,delay):
    step=l.STEP
    period=l.CLOCK//fps
    lag=delay*K
    bound=(len(meas)-1)*step
    x=np.broadcast_to(meas[0],(2,len(POL),meas.shape[1])).copy()
    y=np.broadcast_to(x,(3,*x.shape)).copy()
    outputs=[]
    exposure=period
    for i in range(len(meas)):
        start=i*step+lag
        if start>bound:break
        goals=forecasts(meas[max(0,i-3):i+1],1+lag/step)
        diff=goals-x
        velocity=np.clip(diff/l.H,-l.V,l.V)
        velocity[:,0]=np.sign(diff[:,0])*l.V[:,0]
        stop=np.full_like(diff,l.H)
        stop[:,0]=np.abs(diff[:,0])/l.V[:,0]
        if start<exposure<=min(start+step,bound):
            a,b=l.follow(x,y,velocity,stop,(exposure-start)/l.CLOCK)
            outputs.append(np.concatenate([a[None],b],axis=0))
            exposure+=period
        if exposure>bound:break
        a,b=l.follow(x,y,velocity,stop,l.H)
        if (np.max(np.abs(a-x)-l.V*l.H)>1e-12 or np.max(np.abs(b-y)-l.V*l.H)>1e-12 or
                np.max(np.abs(a[:,0]-a[:,1]))>1e-12):raise ArithmeticError("Path check")
        x,y=a,b
    result=np.array(outputs)
    if (len(result)!=bound//period or np.any(result<-1.e-12) or not np.isfinite(result).all()):
        raise ArithmeticError("Exposure check")
    return result


def synthetic():
    rows=[]
    for kind,trend in (("continue",1),("stop",0),("reverse",-1)):
        def desired(t):return .25+.2*(min(t,1)+trend*max(0,t-1))
        q=np.array([desired(i/16) for i in range(33)])[:,None]
        sampled=positions(q,7,30)
        for ic,cap in enumerate(C["caps"]):
            for k,name in enumerate(POL):
                for i,actual in enumerate(sampled[7:,2,ic,k,0],1):
                    target=desired(1+i/7)
                    amount=85**2*(actual-target)/(1.8*(1-actual*.085))
                    rows.append(dict(kind=kind,cap=cap,method=name,after_shot=i,
                          defocus_um=round(float(amount),6),hit=int(abs(amount)<=12)))
    return rows


def test(job):
    ri,run,slot,path=job
    rows=[]
    trial=None
    level=np.array([float(1/p[1]) for p in path])[:,None]
    noise=np.random.default_rng([C["seed"],ri,slot]).normal(size=(len(path),l.N))
    noise[0]=0
    measurements=np.maximum(0,np.concatenate([level,level+noise*C["noise"][1],level+noise*C["noise"][2]],axis=1))
    worst=0.
    for fps,ms in product((7,8),(30,80)):
        values=positions(measurements,fps,ms)
        for c,cap in enumerate(C["caps"]):
            path0=np.array(l.g.motion(path,fps,ms*K,F(cap)),float)[:,[1,3]]
            worst=max(worst,float(np.max(np.abs(path0-values[:,0,c,:2,0]))))
        if worst>1.e-12:raise ArithmeticError("Baseline")
        times=range(l.CLOCK//fps,(len(path)-1)*l.STEP+1,l.CLOCK//fps)
        xy=[l.g.d.label(path,t) for t in times]
        shape=(len(xy),1,1,1,1)
        goal=np.array([float(1/y) for x,y in xy]).reshape(shape)
        for mm,ap in product((35,85),("4","1.8")):
            inside=np.array([abs(x)*mm<=18*y for x,y in xy]).reshape(shape)
            signed=mm**2*(values-goal)/(float(ap)*(1-values*mm/1000.))
            if np.min(np.abs(np.abs(signed)-12))<1.e-9:raise ArithmeticError("Inspect boundary")
            hit=np.abs(signed)<=12
            full=hit.sum(axis=0)
            selected=(hit & inside).sum(axis=0)
            if (fps,ms,mm,ap)==(7,30,85,"1.8"):trial=full[2,:,:,l.DRAW[1]].copy()
            for j,sl in enumerate(l.DRAW):
                all_hits=full[...,sl].sum(axis=-1)
                all_in=selected[...,sl].sum(axis=-1)
                for a,c in product(range(4),range(2)):
                    key=dict(run=run,slot=slot,fps=fps,delay=ms,mm=mm,aperture=ap,cap=C["caps"][c],
                          tau_ms=C["tau_ms"][a],sd=C["noise"][j],shots=len(xy),visible=int(inside.sum()),
                          draws=l.N if j else 1)
                    for k,method in enumerate(POL):
                        key[method]=int(all_hits[a,c,k])
                        key[method+"_in"]=int(all_in[a,c,k])
                    rows.append(key)
    return rows,trial,worst


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=2)
    args=parser.parse_args()
    jobs,items=groups(args.source)
    out=args.out
    out.mkdir(parents=True,exist_ok=False)
    l.g.r.save(out/"segments.csv",items)
    l.g.r.save(out/"stop.csv",synthetic())
    worst=0.
    sums=np.zeros((2,5,l.N),dtype=np.int64)
    count=0
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        with (out/"records.csv.gz").open("xb") as raw,gzip.GzipFile(filename="",fileobj=raw,mode="wb",mtime=0) as f:
            with io.TextIOWrapper(f,encoding="utf8",newline="") as stream:
                for i,(rows,trial,error) in enumerate(pool.map(test,jobs),1):
                    if i==1:
                        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
                        writer.writeheader()
                    writer.writerows(rows)
                    worst=max(worst,error)
                    sums+=trial
                    count+=len(rows)
                    print(i,"/",len(jobs),count,flush=True)
    l.g.r.save(out/"draws.csv",[dict(draw=v+1,**{method+"_"+cap:int(sums[c,k,v])
              for c,cap in enumerate(C["caps"]) for k,method in enumerate(POL)}) for v in range(l.N)])
    note=dict(segments=len(jobs),rows=count,max_error=worst,plan=HASH,
              sources={p.name:hashlib.sha256(p.read_text("utf8").encode()).hexdigest()
                       for p in (Path(__file__),Path(l.__file__),Path(l.g.__file__),Path(l.g.d.__file__))})
    (out/"check.json").write_text(json.dumps(note,indent=2)+"\n","utf8",newline="\n")
    print(note)


if __name__=="__main__":main()
