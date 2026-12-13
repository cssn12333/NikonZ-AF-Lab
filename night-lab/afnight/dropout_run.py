"""冻结训练选型、未见输入计分及同观测三种运动的限速下界。"""
from __future__ import annotations
import argparse
from collections import defaultdict
from dataclasses import asdict,dataclass
import csv
import gzip
from io import TextIOWrapper
from itertools import product
import json
from pathlib import Path
from random import Random

from . import dropout as m
from .dropout import DESIGN as D, Policy

ROOT=m.PLAN.parent
prior=m.prior
sim=m.sim
BASES=("last","hold","linear","cap","plain","legacy")
DIGEST=prior.old.fingerprint


def hashes():
    paths=[m.PLAN,Path(__file__),Path(m.__file__),Path(prior.__file__),
           Path(prior.old.__file__),Path(sim.__file__)]
    return {p.name:DIGEST(p) for p in paths}


def write(path,rows):
    with path.open("x",encoding="utf8",newline="") as f:
        table=csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
        table.writeheader()
        table.writerows(rows)


@dataclass
class Count:
    n:int=0
    hits:int=0
    wins:int=0
    losses:int=0
    miss_near:int=0
    absolute:float=0.

    def add(self,errors,mask,ref):
        self.n+=len(errors)
        self.hits+=mask.bit_count()
        self.wins+=(mask&~ref).bit_count()
        self.losses+=(ref&~mask).bit_count()
        self.miss_near+=sum(e>0 and not (mask>>i)&1 for i,e in enumerate(errors))
        self.absolute+=sum(abs(e) for e in errors)

    def row(self):
        return dict(n=self.n,hits=self.hits,wins=self.wins,losses=self.losses,
                    near=self.miss_near,far=self.n-self.hits-self.miss_near,
                    pct=round(100*self.hits/self.n,6),delta_pp=round(100*(self.wins-self.losses)/self.n,6),
                    mae=round(self.absolute/self.n,9))


def compare(totals,name,age):
    def pct(f,k,p,d=0):
        r=totals[f,k,"clear",d,-1,p]
        return r.hits*100/r.n
    def delta(f,k,p="cap",d=0):
        return pct(f,k,name,d)-pct(f,k,p,d)
    motion=D["motion"]
    faults=D["fault"]
    gains={(f,k):delta(f,k) for f,k in product(faults,motion)}
    limits={f+"_"+k:gains[f,k]-h for f in faults for k,h in zip(motion,(-2,0,1))}
    limits.update({"clean_"+k:delta("clean",k)+1 for k in motion})
    limits["worst_duration"]=min(delta(f,k,"cap",d) for f,k,w,d,i,p in totals
                                    if w=="clear" and p==name and d>0 and i==-1)+6
    limits["vs_hold"]=sum(delta(f,"continue","hold") for f in faults)/2-3
    limits["vs_linear"]=sum(delta(f,k,"linear") for f in faults for k in ("stop","reverse"))/4-2
    limits["vs_age"]=sum(delta(f,k,age) for f,k in gains)/6-.5
    if len(limits)!=13:
        raise AssertionError("门槛数不符")
    n=sum(d>=-1e-9 for d in limits.values())
    return dict(name=name,passed=n,eligible=int(n==13),worst=min(limits,key=limits.get),
                shortfall_pp=round(max(0.,-min(limits.values())),8),
                macro_pp=round(sum(gains.values())/6,8),
                **{k+"_margin_pp":round(d,8) for k,d in limits.items()})


def evaluate(split,policies,detailed=False):
    totals=defaultdict(Count)
    seeds=defaultdict(Count)
    bounds=defaultdict(lambda:defaultdict(int))
    raw=[]
    worst=None
    same=None
    for trio in m.cases(split):
        tracks=[m.trajectories(w,policies) for w in trio]
        window=trio[0].windows()
        arrival=m.earliest(trio)
        if detailed:
            core=trio[0]
            for p in policies:
                base=tracks[0][p.name][:arrival+1]
                if any(s[p.name][:arrival+1]!=base for s in tracks[1:]):
                    raise AssertionError("相同输入下执行器提前分叉")
            for time_set,times in window.items():
                b=bounds[core.fault,core.duration,time_set]
                for t in times:
                    floor=m.lower_bound(trio,arrival,t)
                    b["triples"]+=1
                    b["before"]+=int(t<=arrival)
                    b["floor"]+=floor
                    b["floor_before"]+=floor*int(t<=arrival)
                    for p in policies:
                        lost=sum(abs(s[p.name][t]-w.truth[t])>w.cfg.tolerance+sim.EPS
                                 for s,w in zip(tracks,trio))
                        if lost<floor:
                            raise AssertionError("违反三世界失误下界")
                        b[p.name]+=lost
                    if (same is None and core.fault=="missing" and core.duration==max(D["test"]["duration_ms"])
                            and t<=arrival and floor==2):
                        same=(trio,tracks,t)
        for case,states in zip(trio,tracks):
            f,k,d,i=case.fault,case.motion,case.duration,case.profile
            cut=case.cfg.tolerance+sim.EPS
            for tag,times in window.items():
                if not times or not detailed and tag!="clear":
                    continue
                errors={p:[v[t]-case.truth[t] for t in times] for p,v in states.items()}
                masks={p:sum((abs(e)<=cut)<<j for j,e in enumerate(es)) for p,es in errors.items()}
                ref=masks["cap"]
                for p,mask in masks.items():
                    totals[f,k,tag,0,-1,p].add(errors[p],mask,ref)
                    if tag=="clear":
                        if d:
                            totals[f,k,tag,d,-1,p].add(errors[p],mask,ref)
                        if detailed:
                            totals[f,k,tag,d,i,p].add(errors[p],mask,ref)
                            seeds[case.seed,f,k,p].add(errors[p],mask,ref)
                if detailed and tag=="clear":
                    delta=masks["fade"].bit_count()-ref.bit_count()
                    if f!="clean" and (worst is None or delta<worst[0]):
                        worst=(delta,case,states)
                    raw.append(dict(seed=case.seed,profile=i,motion=k,fault=f,duration=d,event=case.event,
                                    speed=case.speed,offset=case.offset,arrival=arrival,
                                    times=" ".join(map(str,times)),**masks))
    return totals,seeds,bounds,raw,worst,same


def train():
    candidates=[Policy(f"t{tau}_s{s}",tau,s) for tau,s in product(D["tau_ms"],D["uncertainty_scale"])]
    ages=[Policy("age"+str(t),t) for t in D["tau_ms"]]
    data=evaluate("train",[Policy(s) for s in ("hold","linear","cap")]+ages+candidates)[0]
    scores=[dict(tau=p.tau,scale=p.scale,**compare(data,p.name,"age"+str(p.tau))) for p in candidates]
    pick=min(range(len(scores)),key=lambda j:(scores[j]["shortfall_pp"],-scores[j]["macro_pp"]))
    c=candidates[pick]
    return Policy("fade",c.tau,c.scale),scores,scores[pick]["eligible"]


def intervals(seeds):
    rng=Random(63251)
    ids=sorted({s for s,*_ in seeds})
    draws=[rng.choices(range(len(ids)),k=len(ids)) for _ in range(4096)]
    cells={}
    for f,k in product(D["fault"],D["motion"]):
        values=[seeds[s,f,k,"fade"] for s in ids]
        cells[f,k]=[100*(v.wins-v.losses)/v.n for v in values]
    cells["macro","all"]=[sum(t)/6 for t in zip(*cells.values())]
    result=[]
    for (f,k),a in cells.items():
        vals=sorted(sum(a[i] for i in pick)/len(ids) for pick in draws)
        def percentile(p):
            u=p*(len(vals)-1)
            i=int(u)
            return round(vals[i]+(vals[i+1]-vals[i])*(u-i),5)
        result.append(dict(fault=f,motion=k,seeds=len(ids),positive=sum(x>0 for x in a),
                           equal=a.count(0),negative=sum(x<0 for x in a),delta_pp=round(sum(a)/len(a),5),
                           lower_pp=percentile(.025),upper_pp=percentile(.975)))
    return result


def witness(trio,tracks,t):
    w=trio[0]
    arr=m.earliest(trio)
    rows=[]
    for x in range(w.event-80,w.event+w.duration+151):
        row=dict(t=x,event=w.event,seed=w.seed,profile=w.profile,arrival=arr,exposure=int(x==t),
                 shared=int(x<=arr),floor=m.lower_bound(trio,arr,x))
        for case,states in zip(trio,tracks):
            k=case.motion
            row[k+"_truth"]=case.truth[x]
            row[k+"_sample"]=dict(case.samples).get(x,"-")
            for p in ("hold","cap","linear","fade"):
                row[k+"_"+p]=states[p][x]
        rows.append(row)
    return rows


def bad_case(delta,case,states,fade):
    plan={s.arrival_ms:s for s in m.instructions(case.samples,case.cfg,fade)}
    times=case.windows()["clear"]
    rows=[]
    for x in range(case.event-80,max(times)+1):
        key=plan.get(x)
        rows.append(dict(t=x,net=delta,motion=case.motion,fault=case.fault,event=case.event,seed=case.seed,
                         profile=case.profile,duration=case.duration,truth=case.truth[x],
                         measurement=dict(case.samples).get(x,"-"),exposure=int(x in times),
                         accepted_ms=key.observed_ms if key else None,target=key.target if key else None,
                         **{p:v[x] for p,v in states.items()}))
    return rows


def test(out,fade):
    policies=[Policy(s) for s in BASES]+[Policy("age",fade.tau),fade]
    totals,seeds,bounds,raw,worst,same=evaluate("test",policies,True)
    score=compare(totals,"fade","age")
    summary=[]
    for (f,k,w,d,i,p),cnt in sorted(totals.items()):
        summary.append(dict(fault=f,motion=k,window=w,duration=d,profile=i,policy=p,**cnt.row()))
    rows=[dict(fault=f,duration=d,window=w,**counts)
          for (f,d,w),counts in sorted(bounds.items()) if counts["triples"]]
    write(out/"summary.csv",summary)
    write(out/"bounds.csv",rows)
    write(out/"scores.csv",[score])
    write(out/"intervals.csv",intervals(seeds))
    write(out/"worst.csv",bad_case(*worst,fade))
    write(out/"witness.csv",witness(*same))
    with (out/"trials.csv.gz").open("xb") as f,gzip.GzipFile(filename="",mode="wb",mtime=0,fileobj=f) as gz, \
            TextIOWrapper(gz,encoding="utf8",newline="") as t:
        writer=csv.DictWriter(t,fieldnames=raw[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(raw)
    print(json.dumps(score),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--train-only",action="store_true")
    a=parser.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    start=hashes()
    fade,rows,ok=train()
    if start!=hashes():
        raise RuntimeError("训练时源码有变化")
    write(a.out/"train.csv",rows)
    frozen=dict(hashes=start,params=asdict(fade),train_passed=bool(ok),train_lf_sha256=DIGEST(a.out/"train.csv"))
    (a.out/"frozen.json").write_text(json.dumps(frozen,indent=2)+"\n",encoding="utf8",newline="\n")
    print(frozen,flush=True)
    if a.train_only:
        return
    if frozen!=json.loads((ROOT/"frozen.json").read_text("utf8")):
        raise ValueError("训练复算与事前冻结不符，未运行留出")
    test(a.out,fade)
    if start!=hashes():
        raise RuntimeError("留出时源码有变化")


if __name__=="__main__":
    main()
