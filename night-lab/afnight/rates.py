"""Replaying a fixed speed grid with four causal predictors and an offline bound."""
from collections import defaultdict
from fractions import Fraction as F
from hashlib import sha256
from itertools import product
from math import lcm
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import argparse,csv,json,time

from . import reachable as r
from . import reachable_data as d
from .reachable_check import dp

ROOT=Path(__file__).resolve().parents[1]/"examples/rates"
CLOCK,STEP=d.HZ,d.STEP
POL=("hold","secant","timed","ramp")
PLAN_HASH="213d3746ee9d48cba1f76536bd245ad5146379400563b689998d3d92fd02915e"
KEYS=("split","run","slot","fps","lag","mm","aperture","cap")


def plan():
    s=(ROOT/"plan.json").read_text("utf8")
    if sha256(s.encode()).hexdigest()!=PLAN_HASH:raise ValueError("Plan changed")
    return json.loads(s)


def motion(points,fps,delay,cap):
    """Update only at received readings. Integrate to passive exposure samples."""
    if cap<=0 or not 0<=delay<CLOCK//fps or CLOCK%fps:raise ValueError("Settings")
    cadence=CLOCK//fps
    q0=1/points[0][1]
    state=[q0]*4
    old=None
    previous_time=0
    previous=tuple(state)
    limit=(len(points)-1)*STEP
    t=cadence
    result=[]
    for index,(_,z) in enumerate(points):
        now=index*STEP+delay
        if now>limit:break
        q=1/z
        rate=F() if old is None else (q-old)/STEP
        goal=max(F(),q+rate*(delay+STEP))
        close=max(F(),q+rate*(delay+min(t-now,STEP)))
        targets=(q,goal,close,goal)
        old=q
        def step(ticks):
            distance=cap*ticks/CLOCK
            path=[r.advance(p,a,distance) for p,a in zip(state,targets,strict=True)]
            path[-1]=r.advance(state[-1],state[-1]+(goal-state[-1])*F(ticks,STEP),distance)
            return path
        while t<=min(limit,now+STEP):
            if t<=now:raise ArithmeticError("Exposure boundary")
            values=step(t-now)
            travel=cap*(t-max(previous_time,delay))/CLOCK
            if any(x<0 or abs(x-y)>travel for x,y in zip(values,previous,strict=True)):
                raise ArithmeticError("Speed constraint")
            result.append(tuple(values))
            previous=tuple(values)
            previous_time=t
            t+=cadence
        if t>limit:break
        state=step(STEP)
    if len(result)!=limit//cadence:raise ArithmeticError("Schedule")
    return result


def table(points,fps,delay,mm,aperture):
    times=range(CLOCK//fps,(len(points)-1)*STEP+1,CLOCK//fps)
    positions=[d.label(points,t) for t in times]
    mask=[abs(x)*mm<=18*y for x,y in positions]
    bounds=[r.window(mm,aperture,12,1/y) for x,y in positions]
    initial=1/points[0][1]
    den=lcm(CLOCK*100,initial.denominator,*(v.denominator for pair in bounds for v in pair))
    nodes=[r.Point("A",t-delay,int(lo*den),int(hi*den))
           for t,(lo,hi) in zip(times,bounds,strict=True)]
    return bounds,mask,nodes,int(initial*den),den


def record(paths,cap,setup):
    bounds,mask,nodes,start,den=setup
    speed=cap*den/CLOCK
    if speed.denominator!=1:raise ArithmeticError("Inexact scaling")
    speed=int(speed)
    count,_=dp(nodes,start,speed)
    cert=r.solve(nodes,start,nodes[-1].t,speed)
    r.verify(nodes,start,nodes[-1].t,speed,cert)
    if len(cert["selected"])!=count:raise ArithmeticError("Optimality check")
    scores=dict(shots=len(bounds),visible=sum(mask),maximum=count)
    for rule,series in zip(POL,zip(*paths,strict=True),strict=True):
        hits=[lo<=v<=hi for v,(lo,hi) in zip(series,bounds,strict=True)]
        scores[rule]=sum(hits)
        scores[rule+"_in"]=sum(int(ok and vis) for ok,vis in zip(hits,mask,strict=True))
        if scores[rule]>count:raise ArithmeticError("Over upper bound")
    return scores


def compute(job):
    split,run,slot,points=job
    cfg=d.plan()
    out=[]
    for fps,lag in product(cfg["fps"],cfg["lag_ms"]):
        delay=lag*(CLOCK//1000)
        designs={(m,a):table(points,fps,delay,m,a) for m,a in product(cfg["focal_mm"],cfg["apertures"])}
        for label in plan()["caps"]:
            cap=F(label)
            series=motion(points,fps,delay,cap)
            for (m,a),setup in designs.items():
                row=dict(zip(KEYS,(split,run,slot,fps,lag,m,a,label),strict=True))
                row.update(record(series,cap,setup))
                out.append(row)
    return out


def groups(source):
    p=d.plan()
    path=source/d.META
    data=(path if path.exists() else source/"metadata.json").read_bytes()
    if sha256(data).hexdigest()!=p["metadata_sha256"]:raise ValueError("Metadata")
    declared={v["run_name"]:v["number_participants"] for v in json.loads(data)["experiment"]["run"]}
    samples=[]
    work=[]
    for run in p["runs"]:
        tracks=d.parse(d.source(source,run))
        if len(tracks)!=declared[run]:raise ValueError("Source size")
        previous=d.sample(tracks)
        added=d.sample(set(tracks)-set(previous))
        if len(set(previous+added))!=24:raise ValueError("Overlap")
        for name,ids in [("reference",previous),("additional",added)]:
            for slot,key in enumerate(ids,1):
                reason,points=d.crop(tracks[key])
                samples.append(dict(split=name,run=run,slot=slot,status=reason,n=len(points)))
                if points:work.append((name,run,slot,points))
    return work,samples


def run(source,out,workers):
    work,samples=groups(source)
    out.mkdir(parents=True,exist_ok=False)
    r.save(out/"segments.csv",samples)
    t0=time.perf_counter()
    rows=[]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i,records in enumerate(ex.map(compute,work),1):
            rows.extend(records)
            print(i,"/",len(work),len(rows),round(time.perf_counter()-t0,1),"s",flush=True)
    r.save(out/"records.csv",rows)
    return verify(out)


def read(path):
    with path.open(encoding="utf8",newline="") as f:return list(csv.DictReader(f))


def verify(folder):
    cfg=d.plan()
    rows=read(folder/"records.csv")
    prev={(v["run"],v["slot"],v["fps"],v["lag_ms"],v["mm"],v["aperture"]):v
          for v in read(d.ROOT/"records.csv") if v["motion"]=="measured"}
    samples=read(folder/"segments.csv")
    full=set(product(("reference","additional"),cfg["runs"],map(str,range(1,13))))
    if len(samples)!=72 or {(v["split"],v["run"],v["slot"]) for v in samples}!=full:
        raise ValueError("Split inventory")
    checks=[(v["split"],v["run"],v["slot"]) for v in samples if v["status"]=="ok"]
    goal=set((*key,str(fps),str(lag),str(mm),a,c) for key,fps,lag,mm,a,c in
             product(checks,cfg["fps"],cfg["lag_ms"],cfg["focal_mm"],cfg["apertures"],plan()["caps"]))
    last=defaultdict(dict)
    hits=0
    for v in rows:
        key=tuple(v[k] for k in KEYS)
        if key not in goal:raise ValueError("Unexpected row")
        goal.remove(key)
        n,vis,best=map(int,(v["shots"],v["visible"],v["maximum"]))
        if not (0<=vis<=n and 0<=best<=n and n):raise ValueError("Denominator")
        for rule in POL:
            ct,inside=int(v[rule]),int(v[rule+"_in"])
            if not (0<=inside<=vis and inside<=ct<=best and ct-inside<=n-vis):
                raise ValueError("Hit count")
        last[key[:-1]][F(key[-1])]=(n,vis,best)
        if key[0]=="reference" and key[-1]=="0.28":
            ref=prev[key[1:-1]]
            if (v["visible"]!=ref["inside_x"] or any(v[k]!=ref[k] for k in ("shots","hold","secant","maximum"))):
                raise ValueError("Original baseline")
            hits+=1
    if hits!=len(prev) or goal:raise ValueError("Incomplete table")
    for values in last.values():
        result=[values[key] for key in sorted(values)]
        if result!=sorted(result) or len({z[:2] for z in result})!=1:raise ValueError("Nonmonotone bound")
    return dict(rows=len(rows),prior_matches=hits,segments=len(checks))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--verify",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--workers",type=int,default=2)
    a=p.parse_args()
    if a.verify:print(verify(a.verify))
    elif not a.out:p.error("Need --out")
    else:print(run(a.source,a.out,a.workers))


if __name__=="__main__":main()
