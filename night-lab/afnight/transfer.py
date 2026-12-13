"""Partial new-run validation across the available Hermes open-corridor archive."""
from __future__ import annotations
import argparse,csv,hashlib,json,time
from concurrent.futures import ProcessPoolExecutor,as_completed
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import numpy as np
from . import lead

ROOT=Path(__file__).resolve().parents[1]/"examples/transfer"
d=lead.l.g.d
POL=lead.POL
TYPES=("exact","iid","ar85")
PFILE=ROOT/"plan.json"
AFILE=ROOT/"availability.json"
C=json.loads(PFILE.read_text("utf8"))
INV=json.loads(AFILE.read_text("utf8"))
if hashlib.sha256(PFILE.read_text("utf8").encode()).hexdigest()!="80393b084f73db1c24bcf08c200d4e402a996e9fbd4dec2485abb85bbe4a60c8":raise ValueError("Plan hash")
if C["replicates"]!=64 or INV["sha256"]!="dd57948f026440d1c0f0aa947e7ec474861c6a549d235d394fa1a6d8deb05a31":
    raise ValueError("Input protocol")
SETS=tuple(product((7,8),(30,80),(35,85),("4","1.8")))
TAU=lead.C["tau_ms"]
CAP=lead.C["caps"]
BATCH=lead.l.DRAW
PRIMARY=(7,30,85,"1.8")
REASONS=("ok","no_entry","no_exit","gap_or_duplicate","jump","duration")


def metres(value):
    # One published entry explicitly includes the unit. WKT side walls confirm 1.8 m.
    if value not in {"1.8","1.8m","2.4","3"}:raise ValueError("Unexpected corridor width")
    return value.removesuffix("m")


def setup(directory):
    p=d.plan()
    meta=directory/d.META
    if not meta.exists():meta=directory/"metadata.json"
    raw=meta.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=p["metadata_sha256"]:raise ValueError("Metadata hash")
    items=json.loads(raw)["experiment"]["run"]
    archive=directory/C["archive"]
    if archive.stat().st_size!=C["bytes"] or hashlib.sha256(archive.read_bytes()).hexdigest()!=INV["sha256"]:
        raise ValueError("Archive differs")
    check=[]
    tasks=[]
    with ZipFile(archive) as z:
        files=set(z.namelist())
        if len(files)!=29 or len(z.namelist())!=len(files):raise ValueError("ZIP inventory")
        if {v["run_name"]+".txt" for v in items}-{n+".txt" for n in INV["missing"]}!=files:
            raise ValueError("Unexpected members")
        for index,row in enumerate(items):
            run=row["run_name"]
            if run in p["runs"] or run==p["pilot_excluded"]:continue
            width=metres(row["parameter"]["corridor_width [m]"])
            sha=""
            label="unavailable"
            if run+".txt" in files:
                sha=hashlib.sha256(z.read(run+".txt")).hexdigest()
                label="included"
                tasks.append((archive,index,run,width,row["number_participants"],sha))
            check.append(dict(source_index=index,run=run,status=row["status"],use=label,
                          declared=row["number_participants"],width_m=width,member_sha256=sha))
    if len(check)!=28 or len(tasks)!=25:raise ValueError("Run count")
    return tasks,check


def measure(seq,run_index,ordinal):
    actual=np.array([float(1/q[1]) for q in seq])[:,None]
    base=np.random.default_rng([C["seed"],run_index,ordinal]).normal(size=(len(seq),64))
    rho=C["rho"]
    ar=base.copy()
    for i in range(2,len(seq)):ar[i]=rho*ar[i-1]+np.sqrt(1-rho*rho)*base[i]
    ar[0]=base[0]=0.
    return np.maximum(0.,np.concatenate([actual,actual+C["sd"]*base,actual+C["sd"]*ar],axis=1))


def assess(seq,run_index,ordinal,check):
    measured=measure(seq,run_index,ordinal)
    data={}
    denominators={}
    error=0.
    for fps,delay in product((7,8),(30,80)):
        times=range(d.HZ//fps,(len(seq)-1)*d.STEP+1,d.HZ//fps)
        xy=[d.label(seq,t) for t in times]
        actual=np.array([float(1/y) for x,y in xy]).reshape((-1,1,1,1,1))
        result=lead.positions(measured,fps,delay)
        if check:
            for ci,cap in enumerate(CAP):
                reference=np.array(lead.l.g.motion(seq,fps,delay*14,F(cap)),float)[:,[1,3]]
                error=max(error,float(np.max(np.abs(reference-result[:,0,ci,:2,0]))))
            if error>1e-12:raise ArithmeticError("Control mismatch")
        for mm in (35,85):
            mask=np.array([abs(x)*mm<=18*y for x,y in xy])
            unsigned=mm**2*np.abs(result-actual)/(1-result*mm/1000.)
            for ap in ("4","1.8"):
                key=(fps,delay,mm,ap)
                denominators[key]=np.array([len(xy),int(mask.sum())],dtype=np.int64)
                if np.min(np.abs(unsigned-12*float(ap)))<1e-9:raise ArithmeticError("Inspect threshold")
                hit=unsigned<=12*float(ap)
                # [time, tau, cap, policy, draw] -> [noise, tau, cap, policy, metric]
                pooled=np.stack((hit.sum(axis=0),hit[mask].sum(axis=0),hit[0]),axis=-1)
                data[key]=np.stack([pooled[:,:,:,sl,:].sum(axis=3) for sl in BATCH])
    return data,denominators,error


def worker(job,parts):
    archive,ri,name,width,expected,sha=job
    dest=parts/(name+".json")
    if dest.exists():
        previous=json.loads(dest.read_text("utf8"))
        if previous["run"]!=name or previous["member"]!=sha:raise ValueError("Partial mismatch")
        return name,previous["status"]
    with ZipFile(archive) as z:member=z.read(name+".txt")
    if hashlib.sha256(member).hexdigest()!=sha:raise ValueError("Archive changed")
    tracks=d.parse(member)
    if len(tracks)!=expected:raise ValueError("Track count")
    correction=d.CAM_X-F(width)/2
    status=Counter()
    stats=defaultdict_int()
    totals={key:np.zeros((3,4,2,5,3),dtype=np.int64) for key in SETS}
    denom={key:np.zeros(2,dtype=np.int64) for key in SETS}
    exact=F()
    err=0.
    for ordinal,ident in enumerate(sorted(tracks)):
        reason,xy=d.crop(tracks[ident])
        status[reason]+=1
        if not xy:continue
        seq=[(x+correction,y) for x,y in xy]
        values,ns,e=assess(seq,ri,ordinal,status["ok"]==1)
        err=max(e,err)
        for key in SETS:
            totals[key]+=values[key]
            denom[key]+=ns[key]
        main=values[PRIMARY][1,2,:,:,0]
        slow=int(main[0,4])
        fast=int(main[1,0])
        delta=slow-fast
        stats["wins" if delta>0 else "losses" if delta<0 else "ties"]+=1
        exact+=F(100*delta,64*int(ns[PRIMARY][0]))
    if not status["ok"] or set(status)-set(REASONS):raise ValueError("Unexpected exclusion")
    payload=dict(run=name,member=sha,status=dict(status),stats=stats,equal_num=str(exact.numerator),
         equal_den=str(exact.denominator),max_check=err,all=[totals[k].tolist() for k in SETS],
         n=[denom[k].tolist() for k in SETS])
    tmp=dest.with_suffix(".pending")
    tmp.write_text(json.dumps(payload,separators=(",",":")),"utf8")
    tmp.replace(dest)
    return name,payload["status"]


def defaultdict_int():
    return {"wins":0,"ties":0,"losses":0}


def run(source,out,workers):
    tasks,check=setup(source)
    stamp={f.name:hashlib.sha256(f.read_text("utf8").encode()).hexdigest() for f in
           (PFILE,AFILE,Path(__file__),Path(d.__file__),Path(lead.__file__),Path(lead.l.__file__),Path(lead.l.g.__file__))}
    parts=out/"parts"
    if out.exists():
        if json.loads((out/"frozen.json").read_text("utf8"))!=stamp:raise ValueError("Inputs changed")
    else:
        parts.mkdir(parents=True)
        (out/"frozen.json").write_text(json.dumps(stamp,indent=2)+"\n","utf8",newline="\n")
        lead.l.g.r.save(out/"manifest.csv",check)
    start=time.perf_counter()
    processed=0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i,t in enumerate(as_completed([pool.submit(worker,j,parts) for j in tasks]),1):
            name,status=t.result()
            processed+=sum(status.values())
            print(i,"/ 25",processed,"/ 5014",name,status,round(time.perf_counter()-start,1),flush=True)
    print("All available runs complete")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,default=2)
    args=p.parse_args()
    run(args.source,args.out,args.workers)
