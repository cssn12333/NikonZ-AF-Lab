"""Frozen three-chart experiment. A unit is one setup × one independent rig."""
from __future__ import annotations
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import time

from .tri_optics import generate, cv2
from .tri_target import presets
from .tri_vote import calibrate, classify, check
from .tri_read import measure

ROOT=Path(__file__).resolve().parent
PROTOCOL=ROOT.parent/"examples/tri-bench/protocol.json"
PLAN=json.loads(PROTOCOL.read_text("utf-8"))
MODELS=("raw","calibrated","guarded")


def fingerprint():
    def dig(p):
        return hashlib.sha256(p.read_text("utf-8").replace("\r\n","\n").encode()).hexdigest()
    return {p.name:dig(p) for p in [PROTOCOL,*[ROOT/(n+".py") for n in
        ("tri_optics","tri_read","tri_vote","tri_target","tri_bench")]]}


def cases(config=PLAN):
    for name,step in config["manual_references"].items():
        for rep in range(config["calibration_repeats_each"]):
            yield name,"base",step,rep
    for prof in config["query_profiles"]:
        for step in config["production_steps"]:
            for rep in range(config["queries_per_profile_step"]):
                yield "query",prof,step,rep


def match_audit(cards,truth):
    faulty=False
    for c,t in zip(cards,truth):
        if (math.hypot(c["x"]-t["x"],c["y"]-t["y"])>.08*t["side"]
                or abs(c["side"]/t["side"]-1)>.12):
            faulty=True
    return faulty


def read(gray):
    # There is intentionally no path from generator truth to measure() or classify().
    try:
        obs=measure(gray)
        check(obs)
        return obs
    except ValueError:
        return None


def run_rig(job,out):
    setup_idx,rep,ss=job
    cv2.setNumThreads(1)
    ident=f"s{setup_idx:02d}_r{rep:02d}_x{ss}"
    path=out/"parts"/(ident+".json.gz")
    if path.exists():
        with gzip.open(path,"rt",encoding="utf-8") as f:
            result=json.load(f)
        if len(result["frames"])!=PLAN["samples_per_rig"] or result["job"]!=list(job):
            raise ValueError(f"Invalid checkpoint {path}")
        return ident,"cached"
    s=list(presets())[setup_idx]
    row=setup_idx*PLAN["rig_repeats_per_setup"]+rep
    offset=PLAN["exposure_first"]+row*PLAN["exposure_stride"]
    rig=PLAN["rig_first"]+row
    ref=defaultdict(list)
    frames=[]
    calibrated=False
    cal=None
    for i,(key,condition,step,sample) in enumerate(cases()):
        img,env=generate(s,step,offset+i,condition,ss=ss,rig=rig)
        obs=read(img)
        frame=dict(seed=offset+i,kind=key,profile=condition,step=step,sample=sample,
                   quality=env["quality"],motion=round(env["motion"],6),
                   localization="rejected" if obs is None else (
                       "off" if match_audit(obs,env["cards"]) else "ok"))
        if obs:
            frame["obs"]=[{k:round(c[k],8) for k in ("x","y","side","contrast","score","noise")} for c in obs]
        if key!="query":
            if obs:
                ref[key].append(obs)
        else:
            if not calibrated:
                calibrated=True
                try:
                    cal=calibrate(ref)
                except ValueError:
                    cal=None
            if obs:
                frame.update(classify(obs,cal))
            else:
                frame.update(reason="localization",index=None,**{k:"unknown" for k in MODELS})
        frames.append(frame)
    if len(frames)!=PLAN["samples_per_rig"]:
        raise ValueError("protocol size")
    result=dict(job=job,rig=rig,calibrated=bool(cal),frames=frames)
    buf=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    tmp=path.with_suffix(".part")
    tmp.write_bytes(gzip.compress(buf,compresslevel=4,mtime=0))
    tmp.replace(path)
    return ident,"ok" if cal else "no-cal"


def jobs(count,extra=True):
    primary=[(s,r,2) for r in range(count) for s in range(len(list(presets())))]
    return primary+([(s,0,x) for x in (3,4) for s in range(12)] if extra else [])


def target(step):
    return "near" if step>0 else "far" if step<0 else "center"


def stratum(step):
    return "strong" if abs(step)>=.5 else "weak" if step else "zero"


def roll(group):
    cnt=Counter()
    for pred,step in group:
        expected=target(step)
        cnt["total"]+=1
        if pred==expected: cnt["correct"]+=1
        elif pred=="unknown": cnt["unknown"]+=1
        elif pred=="center": cnt["held_center"]+=1
        else: cnt["wrong_direction"]+=1
    keys="total correct wrong_direction held_center unknown".split()
    n=cnt["total"]
    if n!=sum(cnt[k] for k in keys[1:]):
        raise ValueError("unreconciled")
    return {**{k:cnt[k] for k in keys},
            **{key+"_pct":round(100*cnt[key]/n,4) for key in keys[1:]}}


def write_csv(path,rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def summarize(folder,expected_jobs):
    p=folder/"parts"
    buckets=defaultdict(list)
    groups=defaultdict(list)
    by_step=defaultdict(list)
    reasons=Counter()
    local=Counter()
    calib=Counter()
    main={}
    compare=defaultdict(list)
    perrig=[]
    config=list(presets())
    examples=[]
    for job in expected_jobs:
        si,rep,ss=job
        f=p/f"s{si:02d}_r{rep:02d}_x{ss}.json.gz"
        with gzip.open(f,"rt",encoding="utf-8") as z:
            result=json.load(z)
        if tuple(result["job"])!=job or len(result["frames"])!=PLAN["samples_per_rig"]:
            raise ValueError(f)
        setup=config[si]
        all_rows=result["frames"]
        if ss==2:
            calib[str(bool(result["calibrated"]))]+=1
            for item in all_rows:
                local[item["localization"]]+=1
        subset=defaultdict(list)
        for row in all_rows:
            if row["kind"]!="query":
                continue
            profile=row["profile"]
            step=row["step"]
            bucket=stratum(step)
            if ss!=2:
                for model in MODELS:
                    compare[ss,profile,model].append(row[model]==main[row["seed"],model])
                continue
            reasons[profile,row["reason"]]+=1
            for model in MODELS:
                pred=row[model]
                main[row["seed"],model]=pred
                buckets[profile,model,bucket].append((pred,step))
                by_step[profile,model,step].append((pred,step))
                if profile=="base":
                    groups[setup.f_mm,setup.aperture,model,bucket].append((pred,step))
                if model=="guarded":
                    subset[profile,bucket].append((pred,step))
            if bucket=="strong" and row["guarded"] not in ("unknown","center",target(step)):
                ex=dict(profile=profile,setup=si,rep=rep,seed=row["seed"],step=step,
                        guarded=row["guarded"],index=round(row["index"],6))
                examples.append(ex)
        if ss==2:
            for (prof,b),values in sorted(subset.items()):
                perrig.append(dict(setup=si,rep=rep,profile=prof,bucket=b,**roll(values)))
    stats=[dict(profile=k[0],method=k[1],bucket=k[2],**roll(v)) for k,v in sorted(buckets.items())]
    grid=[dict(profile=k[0],method=k[1],step=k[2],**roll(v)) for k,v in sorted(by_step.items())]
    optics=[dict(f_mm=k[0],aperture=k[1],method=k[2],bucket=k[3],**roll(v)) for k,v in sorted(groups.items())]
    changes=[dict(ss=k[0],profile=k[1],method=k[2],n=len(v),changed=len(v)-sum(v),
                  agreement_pct=round(100*sum(v)/len(v),4)) for k,v in sorted(compare.items())]
    checks=[]
    for r in optics:
        if r["method"]!="guarded" or r["bucket"]=="weak": continue
        n=r["total"]
        passed=(r["correct"]>=.9*n and r["wrong_direction"]<=.01*n if r["bucket"]=="strong"
                else r["wrong_direction"]<=.05*n and r["unknown"]<=.10*n)
        checks.append({**r,"pass":passed})
    counts=[dict(profile=k[0],reason=k[1],count=v) for k,v in sorted(reasons.items())]
    report={"synthetic":True,"primary_rigs":sum(calib.values()),"calibration":dict(calib),
            "localization_all_primary_including_calibration":dict(local),
            "sensitivity_rigs":len(expected_jobs)-sum(calib.values()),
            "n_checks":len(checks),"passed":sum(r["pass"] for r in checks),
            "gates":checks,"opposite_sign_examples":examples[:10],"opposite_sign_total":len(examples)}
    for name,rows in [("summary",stats),("steps",grid),("optics",optics),("stability",changes),
                      ("rejections",counts),("rigs",perrig)]:
        if rows:
            write_csv(folder/(name+".csv"),rows)
    (folder/"result.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n","utf-8",newline="\n")
    print("gates:",report["passed"],"/",report["n_checks"],"primary rigs",report["primary_rigs"],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,default=1,choices=(1,2,3,4))
    p.add_argument("--quick",action="store_true",help="first 12 primary rigs only")
    p.add_argument("--summarize",action="store_true",help="only recompute aggregates")
    a=p.parse_args()
    folder=a.out.resolve()
    stamp=folder/"frozen.json"
    freeze=dict(hashes=fingerprint(),quick=a.quick)
    if stamp.exists():
        if freeze!=json.loads(stamp.read_text("utf-8")):
            raise ValueError("Source, protocol or run mode changed. Choose new output path.")
    else:
        if folder.exists():
            raise ValueError("Choose a new folder")
        folder.mkdir(parents=True)
        (folder/"parts").mkdir()
        stamp.write_text(json.dumps(freeze,indent=2,sort_keys=True)+"\n","utf-8",newline="\n")
    all_jobs=jobs(1,False) if a.quick else jobs(PLAN["rig_repeats_per_setup"])
    if not a.summarize:
        t=time.monotonic()
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            for n,(name,status) in enumerate(pool.map(partial(run_rig,out=folder),all_jobs),1):
                print(n,"/",len(all_jobs),name,status,round(time.monotonic()-t,1),"s",flush=True)
    if fingerprint()!=freeze["hashes"]:
        raise RuntimeError("Source edited during experiment")
    summarize(folder,all_jobs)


if __name__=="__main__":
    main()
