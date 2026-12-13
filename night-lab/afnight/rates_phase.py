"""Post hoc timing sensitivity. Independent path implementation, direct blur in um."""
from __future__ import annotations
import argparse
import math
from collections import defaultdict
from pathlib import Path
from . import rates as grid

# 16 shifts over one 16 Hz readout period. Integer event times, float positions.
TICK=224000
STEP=TICK//16
SHIFTS=tuple(range(0,STEP,STEP//16))


def paths(xy,fps,ms,cap,shift,restrict=True):
    interval=TICK//fps
    lag=ms*(TICK//1000)
    end=(len(xy)-1)*STEP
    limit=(end-(SHIFTS[-1] if restrict else shift))//interval
    times=[n*interval+shift for n in range(1,limit+1)]
    samples=[i*STEP+lag for i in range(len(xy)) if i*STEP+lag<=end]
    events=sorted([(v,1,i) for i,v in enumerate(samples)]+[(v,0,i) for i,v in enumerate(times)])
    pos=[1./xy[0][1]]*4
    targets=pos[:]
    speeds=[0.]*4
    last=0
    previous=None
    result=[]
    next_shot=0
    for t,read,i in events:
        for k,speed in enumerate(speeds):
            delta=speed*(t-last)/TICK
            if abs(delta)>=abs(targets[k]-pos[k]):
                pos[k]=targets[k]
            else:
                pos[k]+=delta
        last=t
        if read:
            q=1./xy[i][1]
            diff=0 if previous is None else q-previous
            previous=q
            before_next=times[next_shot]-t if next_shot<len(times) else STEP
            if before_next<=0:raise ArithmeticError("Non-future exposure")
            goal=max(q+diff*(1+lag/STEP),0.)
            timed=max(q+diff*(lag+min(STEP,before_next))/STEP,0.)
            targets=[q,goal,timed,goal]
            speeds=[math.copysign(cap,target-p) for target,p in zip(targets,pos,strict=True)]
            speeds[3]=max(-cap,min(cap,(goal-pos[3])*16.))
        else:
            if i!=next_shot:raise ArithmeticError("Exposure order")
            next_shot+=1
            j,f=divmod(t,STEP)
            x,y=xy[j]
            if f:
                x+=(xy[j+1][0]-x)*(f/STEP)
                y+=(xy[j+1][1]-y)*(f/STEP)
            result.append((x,y,tuple(pos)))
    if len(result)!=len(times):raise ArithmeticError("Exposure count")
    return result


def assess(events,mm,ap):
    tallies=[]
    for index in range(4):
        counts=[0,0,0,0,0,0] # hits, near misses, far misses, hits in view, near in view, far in view
        for x,y,positions in events:
            q=positions[index]
            signed=mm**2*(q-1/y)/(ap*(1-q*mm/1000))
            if abs(abs(signed)-12)<1e-8:raise ArithmeticError("Verify threshold exactly")
            kind=0 if abs(signed)<12 else 1 if signed>0 else 2
            counts[kind]+=1
            if abs(x)*mm<=18*y+1e-12:counts[kind+3]+=1
        tallies.append(counts)
    return tallies


def cross(work):
    expected={tuple(q[k] for k in grid.KEYS):q for q in grid.read(grid.ROOT/"records.csv")}
    checks=0
    for split,run,slot,points in work:
        xy=[(float(x),float(y)) for x,y in points]
        for fps in (7,8):
            for lag in (30,80):
                for cap in grid.plan()["caps"]:
                    base=paths(xy,fps,lag,float(cap),0,restrict=False)
                    for mm in (35,85):
                        for aperture in ("4","1.8"):
                            key=(split,run,str(slot),str(fps),str(lag),str(mm),aperture,cap)
                            ref=expected.pop(key)
                            for pol,t in zip(grid.POL,assess(base,mm,float(aperture)),strict=True):
                                if (t[0],t[3],sum(t[:3]),sum(t[3:]))!=tuple(int(ref[k]) for k in (pol,pol+"_in","shots","visible")):
                                    raise ArithmeticError((key,pol,t))
                                checks+=1
    if expected:raise ValueError("Reference rows remain")
    return checks


def replay(work):
    # Exploratory. Only the additional trajectories and one fixed optical design.
    result=defaultdict(lambda:[0]*6)
    for split,run,slot,points in work:
        if split!="additional":continue
        xy=[(float(x),float(y)) for x,y in points]
        for fps in (7,8):
            for lag in (30,80):
                for cap in ("0.28","0.56"):
                    for i,offset in enumerate(SHIFTS):
                        tested=assess(paths(xy,fps,lag,float(cap),offset),85,1.8)
                        for k,v in zip(grid.POL,tested,strict=True):
                            entry=result[fps,lag,cap,i,k]
                            for j,n in enumerate(v):entry[j]+=n
    rows=[]
    for (fps,lag,cap,i,k),z in sorted(result.items()):
        rows.append(dict(fps=fps,lag=lag,cap=cap,shift=i,shift_ms=SHIFTS[i]*1000/TICK,policy=k,
                    shots=sum(z[:3]),hits=z[0],near=z[1],far=z[2],visible=sum(z[3:]),
                    hits_in=z[3],near_in=z[4],far_in=z[5]))
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    work,_=grid.groups(a.source)
    print("checks",cross(work),flush=True)
    rows=replay(work)
    a.out.mkdir(parents=True,exist_ok=False)
    grid.r.save(a.out/"phase.csv",rows)
    print("phase rows",len(rows))


if __name__=="__main__":main()
