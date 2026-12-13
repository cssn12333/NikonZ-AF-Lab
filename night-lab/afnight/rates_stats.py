"""Summarise the fixed-rate grid, retaining ties, visible points, and edge losses."""
import argparse
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path
from . import rates as s

KEYS=("split","fps","lag","mm","aperture")
MEASURES=("shots","visible","maximum",*s.POL,*(p+"_in" for p in s.POL))
FIELDS=("ramp","secant","timed","hold")


def tables(base):
    rows=s.read(base/"records.csv")
    blocks=defaultdict(lambda:defaultdict(dict))
    for r in rows:
        block=blocks[tuple(r[k] for k in KEYS)][r["cap"]]
        i=(r["run"],r["slot"])
        if i in block:raise ValueError("Repeated segment")
        block[i]={k:int(r[k]) for k in MEASURES}
    summary=[]
    edges=[]
    matched=[]
    caps=s.plan()["caps"]
    for k,b in sorted(blocks.items()):
        common=dict(zip(KEYS,k,strict=True))
        if any(set(b[c])!=set(b[caps[0]]) for c in caps):raise ValueError("Not paired")
        previous=None
        for cap in caps:
            items=b[cap]
            totals={name:sum(row[name] for row in items.values()) for name in MEASURES}
            summary.append(dict(**common,cap=cap,segments=len(items),**totals))
            if previous is not None:
                for name in (*FIELDS,"maximum"):
                    delta=[row[name]-b[previous][key][name] for key,row in items.items()]
                    edges.append(dict(**common,slower=previous,faster=cap,method=name,
                                      segment_gain=sum(d>0 for d in delta),equal=delta.count(0),
                                      segment_loss=sum(d<0 for d in delta),
                                      net_gain=sum(delta),worst=min(delta)))
            previous=cap
        refs=b["0.28"]
        fast=b["0.56"]
        for rule1,rule2 in (("ramp","secant"),("ramp","ramp"),("secant","secant"),("timed","secant")):
            pairs=[]
            for key,x in refs.items():
                y=fast[key]
                if x["shots"]!=y["shots"] or x["visible"]!=y["visible"]:raise ValueError("Denominators")
                pairs.append((x[rule1],y[rule2],x["shots"],x[rule1+"_in"],y[rule2+"_in"],x["visible"]))
            one,two,n,iv,jv,v=map(sum,zip(*pairs,strict=True))
            matched.append(dict(**common,slow=rule1,fast=rule2,slow_count=one,fast_count=two,n=n,
              slow_visible=iv,fast_visible=jv,visible=v,pooled_delta_pp=round(100*(one-two)/n,6),
              mean_delta_pp=round(float(100*sum(F(a-b,n) for a,b,n,*_ in pairs)/len(pairs)),6),
              slow_wins=sum(a>b for a,b,*_ in pairs),ties=sum(a==b for a,b,*_ in pairs),
              slow_losses=sum(a<b for a,b,*_ in pairs)))
    return summary,matched,edges


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,default=s.ROOT)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    print(s.verify(args.run))
    results=tables(args.run)
    args.out.mkdir(parents=True,exist_ok=False)
    for name,rows in zip(("grid","pairs","edges"),results,strict=True):
        s.r.save(args.out/(name+".csv"),rows)
        print(name,len(rows))


if __name__=="__main__":main()
