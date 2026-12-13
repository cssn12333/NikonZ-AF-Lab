"""Audit paired aggregate rows without acquiring the source trajectories."""
from collections import defaultdict
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import argparse,csv,gzip,json
from . import lag as m

CONTROLS=[(p,c) for c in m.C["cap"] for p in m.g.POL]


def audit(source):
    note=json.loads((source/"check.json").read_text("utf8"))
    if not (0<=note["max_error"]<=1e-12 and note["plan_hash"]==m.HASH):raise ValueError("Provenance")
    segments=m.g.read(source/"segments.csv")
    wanted={(run,str(i)) for run in m.g.d.plan()["runs"] for i in range(1,13)}
    if {(s["run"],s["slot"]) for s in segments}!=wanted or len(segments)!=36:raise ValueError("Sampling")
    seg={(s["run"],s["slot"]):int(s["samples"]) for s in segments if s["status"]=="ok"}
    if len(seg)!=note["segments"]:raise ValueError("Missing segments")
    ref=defaultdict(dict)
    draws=m.g.read(source/"draws.csv")
    if [int(r['draw']) for r in draws]!=list(range(1,65)):raise ValueError("Draws")
    levels=set(product(("7","8"),("30","80"),("35","85"),("4","1.8"),
                    map(str,m.C["tau_ms"]),map(str,m.C["noise_sd"])))
    n=0
    mask={}
    with gzip.open(source/"records.csv.gz","rt",newline="",encoding="utf8") as f:
        for v in csv.DictReader(f):
            run,slot,fps,delay,mm,ap,c,pol,tau,sd=(v[k] for k in m.KEYS)
            config=(fps,delay,mm,ap,tau,sd)
            if config not in levels or (pol,c) not in CONTROLS:raise ValueError("Unexpected setting")
            number=int(v["shots"])
            seen=int(v["visible"])
            trials=int(v["draws"])
            if ((seg[run,slot]-1)*int(fps)//16!=number or not 0<=seen<=number
                  or trials!=(64 if sd!="0" else 1) or mask.setdefault((run,slot,fps,mm),seen)!=seen):
                raise ValueError("Denominator changed")
            counts=[int(v[k]) for k in m.COUNTS]
            if (min(counts)<0 or sum(counts[:3])!=number*trials or sum(counts[3:])!=seen*trials or
                    any(a<b for a,b in zip(counts[:3],counts[3:],strict=True))):raise ValueError("Counts")
            key=(pol,c,run,slot)
            if key in ref[config]:raise ValueError("Duplicate")
            ref[config][key]=[number,seen,trials,*counts]
            n+=1
    if set(ref)!=levels or n!=len(seg)*len(CONTROLS)*len(levels) or n!=note["rows"]:raise ValueError("Grid")
    flat=[]
    pairs=[]
    for config,frame in sorted(ref.items()):
        fps,delay,mm,ap,tau,sd=config
        common=dict(fps=fps,delay=delay,mm=mm,aperture=ap,tau_ms=tau,sd=sd)
        primary=config==("7","30","85","1.8","31.25","0.0015")
        for policy,cap in CONTROLS:
            rows=[frame[policy,cap,r,s] for r,s in seg]
            count=sum(x[0] for x in rows)
            visible=sum(x[1] for x in rows)
            trials=rows[0][2]
            sums=[sum(col) for col in list(zip(*rows,strict=True))[3:]]
            flat.append(dict(**common,policy=policy,cap=cap,exposures=count,visible=visible,draws=trials,
                         **dict(zip(m.COUNTS,sums,strict=True)),
                         mean_hits=round(sums[0]/trials,6),hit_pct=round(sums[0]*100/(trials*count),6)))
            if primary and policy!="hold" and sum(int(v[policy+"_"+cap]) for v in draws)!=sums[0]:
                raise ValueError("Paired replicates differ")
        for run in (["pooled"]+m.g.d.plan()["runs"] if primary else ["pooled"]):
            names=[k for k in seg if run=="pooled" or k[0]==run]
            for one,two in (("ramp","secant"),("ramp","ramp"),("secant","secant"),("ramp","timed")):
                a=[frame[one,"0.28",*k] for k in names]
                b=[frame[two,"0.56",*k] for k in names]
                diff=[x[3]-y[3] for x,y in zip(a,b,strict=True)]
                trials=a[0][2]
                total=sum(x[0] for x in a)
                pairs.append(dict(**common,run=run,slow=one,fast=two,exposures=total,draws=trials,
                    slow_hits=sum(x[3] for x in a),fast_hits=sum(x[3] for x in b),
                    visible=sum(x[1] for x in a),slow_in=sum(x[6] for x in a),fast_in=sum(x[6] for x in b),
                    mean_gap=round(sum(diff)/trials,6),pp=round(sum(diff)*100/(total*trials),6),
                    equal_pp=round(float(sum(F(100*d,x[0]*trials) for d,x in zip(diff,a,strict=True))/len(diff)),6),
                    wins=sum(v>0 for v in diff),ties=diff.count(0),losses=sum(v<0 for v in diff)))
    return flat,pairs


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,default=m.ROOT)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    tables=audit(a.run)
    a.out.mkdir(parents=True)
    for key,rows in zip(("grid","pairs"),tables,strict=True):
        m.g.r.save(a.out/(key+".csv"),rows)
        print(key,len(rows))
