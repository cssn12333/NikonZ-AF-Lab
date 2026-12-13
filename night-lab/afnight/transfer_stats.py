"""Recheck the available-run transfer accounting without access to any source track."""
from pathlib import Path
from fractions import Fraction as F
from collections import defaultdict,Counter
from itertools import product
import argparse,csv,gzip,io,json
import numpy as np
from . import transfer as t

SAVE=t.lead.l.g.r.save
READ=t.lead.l.g.read
ARMS=t.POL
PRIMARY=(*map(str,t.PRIMARY),"31.25","iid")
KEY=("fps","delay","mm","aperture","tau_ms","noise")
DIM=tuple(map(str,t.TAU))


def bake(source,out):
    merged=[]
    checks=[]
    for item in READ(source/"manifest.csv"):
        if item["use"]!="included":continue
        job=json.loads((source/"parts"/(item["run"]+".json")).read_text("utf8"))
        if job["member"]!=item["member_sha256"] or job["run"]!=item["run"]:raise ValueError("Run provenance")
        tally=job["status"]
        if sum(tally.values())!=int(item["declared"]) or set(tally)-set(t.REASONS):
            raise ValueError("Status count")
        equal=F(int(job["equal_num"]),int(job["equal_den"]))/tally["ok"]
        checks.append(dict(run=job["run"],**{k:tally.get(k,0) for k in t.REASONS},
                      **job["stats"],equal_pp=round(float(equal),12),max_check=job["max_check"]))
        for key,values,n in zip(t.SETS,job["all"],job["n"],strict=True):
            data=np.asarray(values)
            if data.shape!=(3,4,2,5,3):raise ArithmeticError("Control array")
            for a,b,c,k in product(range(3),range(4),range(2),range(5)):
                hit,visible,first=map(int,data[a,b,c,k])
                info=dict(zip(KEY,(*key,t.TAU[b],t.TYPES[a]),strict=True))
                merged.append(dict(run=job["run"],**info,cap=t.CAP[c],policy=ARMS[k],
                                   shots=n[0],visible=n[1],draws=1 if a==0 else 64,
                                   hit=hit,hit_in=visible,first=first))
    out.mkdir(parents=True,exist_ok=False)
    for k in ("manifest.csv","frozen.json"):(out/k).write_bytes((source/k).read_bytes())
    SAVE(out/"coverage.csv",checks)
    with (out/"by_run.csv.gz").open("xb") as raw, gzip.GzipFile(fileobj=raw,mode="wb",filename="",mtime=0) as gz:
        with io.TextIOWrapper(gz,encoding="utf8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(merged[0]),lineterminator="\n")
            w.writeheader()
            w.writerows(merged)


def audit(source):
    meta=READ(source/"manifest.csv")
    names=[r["run"] for r in meta if r["use"]=="included"]
    cover={r["run"]:r for r in READ(source/"coverage.csv")}
    if (len(names)!=25 or set(names)!=set(cover) or len(meta)!=28 or
            {q['run'] for q in meta if q['use']=='unavailable'}!=set(t.INV["missing"])):
        raise ValueError("Incomplete runs")
    for item in meta:
        if item["run"] not in cover:continue
        row=cover[item["run"]]
        if (sum(int(row[k]) for k in t.REASONS)!=int(item["declared"]) or
                sum(int(row[k]) for k in ["wins","ties","losses"])!=int(row["ok"]) or
                not 0<=float(row["max_check"])<=1e-12 or not -100<=float(row["equal_pp"])<=100):
            raise ValueError("Bad coverage")
    possible=set(product(("7","8"),("30","80"),("35","85"),("4","1.8"),DIM,t.TYPES))
    frame=defaultdict(dict)
    sizes={}
    with gzip.open(source/"by_run.csv.gz","rt",encoding="utf8",newline="") as f:
        for r in csv.DictReader(f):
            key=tuple(r[k] for k in KEY)
            run=r["run"]
            index=(run,r["cap"],r["policy"])
            if run not in cover or key not in possible or index in frame[key]:raise ValueError("Bad run/condition")
            if r["cap"] not in t.CAP or r["policy"] not in ARMS:raise ValueError("Strategy")
            n,v,k,h,a,b=(int(r[s]) for s in ["shots","visible","draws","hit","hit_in","first"])
            seg=int(cover[run]["ok"])
            if (not 0<=v<=n or k!=(1 if r["noise"]=="exact" else 64) or
                    sizes.setdefault((run,r["fps"],r["mm"]),(n,v))!=(n,v) or
                    not 0<=a<=v*k or not 0<=h-a<=(n-v)*k or not 0<=b<=seg*k or not 0<=h-b<=(n-seg)*k):
                raise ValueError("Count invariant")
            frame[key][index]=(n,v,k,h,a,b)
    if set(frame)!=possible or any(len(m)!=len(names)*10 for m in frame.values()):raise ValueError("Missing records")
    main=[]
    tests=[]
    grid=[]
    for key,data in sorted(frame.items()):
        condition=dict(zip(KEY,key,strict=True))
        cases=[]
        for name in names:
            n,v,k,old,_,_=data[name,"0.28","secant"]
            _,_,_,target,fi,ff=data[name,"0.56","secant"]
            _,_,_,new,si,sf=data[name,"0.28","lead4"]
            _,_,_,both,_,_=data[name,"0.56","lead4"]
            cases.append(dict(run=name,shots=n,visible=v,draws=k,old=old,slow=new,fast=target,both=both,
                  slow_in=si,fast_in=fi,first_slow=sf,first_fast=ff,
                  pp=round(100*(new-target)/(n*k),9),reversal=old<target<new))
        for cap,policy in product(t.CAP,ARMS):
            items=[data[name,cap,policy] for name in names]
            n,v,_,h,a,b=map(sum,zip(*items,strict=True))
            grid.append(dict(**condition,cap=cap,policy=policy,shots=n,visible=v,draws=k,hit=h,hit_in=a,
                              first=b,hit_pct=round(100*h/(n*k),9)))
        result=combine(cases,cover)
        tests.append(dict(**condition,**result))
        if key==PRIMARY:main=cases
    ref=dict(full=combine(main,cover,True),
             without_revised=combine([m for m in main if m["run"]!="uo-080-300-300"],cover,True))
    for width in ["1.8","2.4","3"]:
        selected={r["run"] for r in meta if r["width_m"]==width}
        ref["width_"+width]=combine([m for m in main if m["run"] in selected],cover,True)
    return main,tests,grid,ref


def combine(cases,cover,primary=False):
    def total(k):return sum(r[k] for r in cases)
    def from_cover(k):return sum(int(cover[r["run"]][k]) for r in cases)
    segments=from_cover("ok")
    n=total("shots")
    k=cases[0]["draws"]
    if any(r["draws"]!=k for r in cases):raise ValueError("Mixed replicate totals")
    out=dict(runs=len(cases),trajectories=segments,draws=k,shots=n,visible=total("visible"),
        old=total("old"),slow=total("slow"),fast=total("fast"),both=total("both"),
        slow_in=total("slow_in"),fast_in=total("fast_in"),
        first_slow=total("first_slow"),first_fast=total("first_fast"),
        reversals=sum(r["reversal"] for r in cases),
        run_wins=sum(r["slow"]>r["fast"] for r in cases),run_ties=sum(r["slow"]==r["fast"] for r in cases),
        gain_pp=round(100*(total("slow")-total("fast"))/(n*k),9),
        equal_run_pp=round(sum(r["pp"] for r in cases)/len(cases),9))
    if primary:
        out.update({key:from_cover(key) for key in ("wins","ties","losses")})
        out["equal_trajectory_pp"]=round(sum(float(cover[r["run"]]["equal_pp"])*int(cover[r["run"]]["ok"])
                                       for r in cases)/segments,9)
        if len(cases)==25:
            out["reversal_bounds_of_28"]=[out["reversals"],out["reversals"]+3]
            out["passes_on_available_with_min_reversals"]=bool(
                out["old"]<out["fast"]<out["slow"] and out["equal_trajectory_pp"]>0 and
                out["slow_in"]>out["fast_in"] and out["reversals"]>14)
    return out


def summarize(source,out):
    main,tests,grid,ref=audit(source)
    out.mkdir(parents=True,exist_ok=False)
    for stem,rows in [("primary",main),("sensitivity",tests),("grid",grid)]:SAVE(out/(stem+".csv"),rows)
    (out/"summary.json").write_text(json.dumps(ref,indent=2)+"\n","utf8",newline="\n")
    return ref


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,help="If supplied, read raw parts from this run and rebuild the release tables.")
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    if args.run:
        bake(args.run,args.out)
        tmp=args.out/"results"
        result=summarize(args.out,tmp)
        for f in tmp.iterdir():f.rename(args.out/f.name)
        tmp.rmdir()
    else:result=summarize(t.ROOT,args.out)
    print(result["full"])
