"""Compare fixed methods under every response and noise setting."""
from collections import defaultdict
from itertools import product
from fractions import Fraction as F
from pathlib import Path
import argparse,csv,gzip,json
from . import lead as x

CONDITION=("fps","delay","mm","aperture","tau_ms","sd")
PRIMARY=("7","30","85","1.8","31.25","0.0015")


def audit(root):
    note=json.loads((root/"check.json").read_text("utf8"))
    if note["plan"]!=x.HASH or not 0<=note["max_error"]<1.e-12:raise ValueError("Provenance")
    segments=x.l.g.read(root/"segments.csv")
    expected=set(product(x.l.g.d.plan()["runs"],map(str,range(1,13))))
    if len(segments)!=36 or expected!={(r["run"],r["slot"]) for r in segments}:raise ValueError("Sampling")
    paths={(v["run"],v["slot"]):int(v["samples"]) for v in segments if v["status"]=="ok"}
    if len(paths)!=note["segments"]:raise ValueError("Segments")
    data=defaultdict(dict)
    seen={}
    n=0
    with gzip.open(root/"records.csv.gz","rt",newline="",encoding="utf8") as f:
        for r in csv.DictReader(f):
            key=tuple(r[k] for k in CONDITION)
            cap=r["cap"]
            i=(r["run"],r["slot"])
            v={k:int(r[k]) for k in ["shots","visible","draws",*x.POL,*(p+"_in" for p in x.POL)]}
            a,b,t=v["shots"],v["visible"],v["draws"]
            if ((paths[i]-1)*int(key[0])//16!=a or t!=(1 if key[-1]=="0" else 64) or
                seen.setdefault((i,key[0],key[2]),b)!=b or not 0<=b<=a):
                raise ValueError("Denominator")
            for method in x.POL:
                u,w=v[method],v[method+"_in"]
                if not 0<=w<=u<=t*a or w>t*b or u-w>t*(a-b):raise ValueError("Count")
            if (cap,i) in data[key]:raise ValueError("Repeated row")
            data[key][cap,i]=v
            n+=1
    want=set(product(("7","8"),("30","80"),("35","85"),("4","1.8"),map(str,x.C["tau_ms"]),map(str,x.C["noise"])))
    if set(data)!=want or n!=note["rows"] or n!=len(paths)*len(want)*2:raise ValueError("Incomplete")
    draws=x.l.g.read(root/"draws.csv")
    if [r["draw"] for r in draws]!=list(map(str,range(1,65))):raise ValueError("Replicates")
    summary=[]
    paired=[]
    for key,case in sorted(data.items()):
        common=dict(zip(CONDITION,key,strict=True))
        for cap in x.C["caps"]:
            rows=[case[cap,i] for i in paths]
            shots=sum(r["shots"] for r in rows)
            visible=sum(r["visible"] for r in rows)
            trials=rows[0]["draws"]
            for p in x.POL:
                count=sum(r[p] for r in rows)
                inside=sum(r[p+"_in"] for r in rows)
                if key==PRIMARY and sum(int(r[p+"_"+cap]) for r in draws)!=count:raise ValueError("Draw check")
                summary.append(dict(**common,cap=cap,method=p,shots=shots,draws=trials,hits=count,visible=visible,
                                 hits_in=inside,mean_hits=round(count/trials,6),hit_pct=round(100*count/(trials*shots),6)))
        for run in (["pooled"]+x.l.g.d.plan()["runs"] if key==PRIMARY else ["pooled"]):
            paired.append(compare(common,run,case,[i for i in paths if run=="pooled" or i[0]==run]))
    return summary,paired


def compare(common,run,case,selection):
    slow=[case["0.28",i] for i in selection]
    fast=[case["0.56",i] for i in selection]
    before=sum(r["secant"] for r in slow)
    after=sum(r["lead4"] for r in slow)
    target=sum(r["secant"] for r in fast)
    visible_gap=sum(r["lead4_in"] for r in slow)-sum(r["secant_in"] for r in fast)
    delta=[a["lead4"]-b["secant"] for a,b in zip(slow,fast,strict=True)]
    trials=slow[0]["draws"]
    n=sum(v["shots"] for v in slow)
    even=sum(F(100*d,r["shots"]*trials) for d,r in zip(delta,slow,strict=True))/len(slow)
    wins=sum(d>0 for d in delta)
    losses=sum(d<0 for d in delta)
    passed=before<target<after and even>0 and wins>losses and visible_gap>0
    return dict(**common,run=run,shots=n,draws=trials,baseline=before,lead4=after,fast_secant=target,
             fast_lead4=sum(r["lead4"] for r in fast),wins=wins,ties=delta.count(0),losses=losses,
             mean_gap=round(sum(delta)/trials,6),pooled_pp=round(sum(delta)*100/(trials*n),6),
             equal_pp=round(float(even),6),visible=sum(r["visible"] for r in slow),
             visible_gap=visible_gap,conditional_reversal=passed)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,default=x.ROOT)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    tables=audit(a.run)
    a.out.mkdir(parents=True)
    for key,rows in zip(("grid","pairs"),tables,strict=True):
        x.l.g.r.save(a.out/(key+".csv"),rows)
        print(key,len(rows))
