"""Independent paired holdout for the photo-only settling-time experiment."""

from __future__ import annotations

import argparse
import csv
from dataclasses import replace
from io import StringIO
import gzip
from hashlib import sha256
import json
from math import exp, inf, isfinite
from pathlib import Path
from random import Random
from statistics import NormalDist, mean, median
from time import perf_counter

from . import timing as t


def digest(path):
    return sha256(Path(path).read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def generate(spec,direction,index,seed,setting,n):
    """Reseed identically for each design so dropout/label draws do not change the truths."""
    rng = Random(seed)
    for j in range(n):
        base,sd = spec["medians_ms"][index],spec["log_sd"][index]
        long_draw = rng.random() < spec["delayed_probability"]
        x,y = base*exp(sd*rng.gauss(0,1)),rng.uniform(1200,1500)
        truth = y if long_draw else x
        phase = rng.random()*1000/7
        gate = min(truth,550)+rng.uniform(0,20)
        marker = rng.uniform(-18,18)
        display = 85+rng.uniform(-12,12)
        if setting=="fixed":
            phase=35.
        elif setting=="gated":
            phase=gate
        clock,lo,hi = "independent",0.,0.
        if setting=="external":
            lo,hi = marker-18,marker+18
        elif setting.startswith("screen"):
            clock = "screen"
            if setting=="screen_calibrated":
                lo,hi = display-100,display-70
            elif setting=="screen_uncalibrated":
                lo,hi = display-165,display+15
            else:
                lo=hi=display
        elif setting=="unknown":
            clock,lo,hi = "unknown",None,None
        run = f"{direction}_{j+1:03d}"
        complete = setting in ("random","fixed")
        rows = []
        for i in range(6):
            missing,ambiguous = rng.random()<.12,rng.random()<.12
            when = phase+i*1000/7
            if setting=="early_end" and i>=2 or not complete and missing:
                continue
            sharp = when>=truth and not(setting=="relapse" and truth+45<=when<truth+215)
            label = "?" if not complete and ambiguous else ("H" if sharp else "M")
            rows.append(t.Frame(run,direction,clock,i+1,when if complete else 10*round(when/10),
                                0 if complete else 5,lo,hi,label))
        if not rows:
            rows.append(t.Frame(run,direction,clock,1,0.,0.,lo,hi,"?"))
        yield truth,rows


def population_median(spec,i):
    return spec["medians_ms"][i]*exp(spec["log_sd"][i]*
                                   NormalDist().inv_cdf(.5/(1-spec["delayed_probability"])))


def single(spec,direction,i,rep,setting,n):
    seed = spec["seeds_from"]+2*rep+i
    truth,rows = zip(*generate(spec,direction,i,seed,setting,n))
    inconsistent = False
    try:
        trials = [t.trial(r) for r in rows]
    except ValueError:
        if setting != 'screen_as_zero':
            raise
        # An already clear image before a purported zero invalidates this replicate.
        inconsistent = True
        trials = [t.trial([replace(f,clock='unknown',zero_lo_ms=None,zero_hi_ms=None) for f in r])
                  for r in rows]
    report,fit = t.describe(trials)
    target = population_median(spec,i)
    out = dict(setting=setting,n=n,direction=direction,rep=rep,seed=seed,population_ms=target,
               realized_ms=t.lower_median(truth),seen=report["seen"],relapses=report["relapses"],
               after=report["observed_after"],regained=report["regained"])
    if inconsistent:
        out.update(converged=0,iterations=0,finite=0,mid_ms=None,cell_width_ms=None,naive_ms=None,
                   bracket_ms=None,rank95_ms=None,rank_cover=0,sample_cover=0,outside=0,sample_width_ms=None)
    out["inconsistent"] = int(inconsistent)
    if fit is not None:
        l,h = fit.quantile_cell()
        finite = fit.converged and isfinite(h)
        middle = (l+h)/2 if finite else None
        sample_cover = report["sample_lo_ms"]<out["realized_ms"]<=report["sample_hi_ms"]
        rank_cover = report["rank95_lo_ms"]<target<=report["rank95_hi_ms"]
        r95 = report["rank95_hi_ms"]-report["rank95_lo_ms"]
        sample_width = report["sample_hi_ms"]-report["sample_lo_ms"]
        outside = sum(not (trial.left_ms < x <= trial.right_ms) for trial,x in zip(trials,truth))
        out.update(converged=int(fit.converged),iterations=fit.iterations,
                   finite=int(finite),mid_ms=middle,cell_width_ms=h-l if finite else None,
                   naive_ms=report["naive_ms"],bracket_ms=report["mid_bracket_ms"],
                   rank95_ms=r95 if isfinite(r95) else None,rank_cover=int(rank_cover),
                   sample_cover=int(sample_cover),outside=outside,
                   sample_width_ms=sample_width if isfinite(sample_width) else None)
    return out


def metric(values,func=median):
    xs = [x for x in values if x is not None]
    return round(func(xs),5) if xs else None


def summarize(rows):
    n = rows[0]["n"]
    target = rows[0]["population_ms"]
    summary = dict(setting=rows[0]["setting"],direction=rows[0]["direction"],n=n,
                   target_ms=round(target,5),reps=len(rows),inconsistent=sum(r['inconsistent'] for r in rows),seen_pct=metric([r["seen"]*100/n for r in rows],mean),
                   relapses=sum(r["relapses"] for r in rows),observed_after=sum(r["after"] for r in rows),
                   regained=sum(r["regained"] for r in rows))
    if "finite" not in rows[0]:
        return summary
    comparable = [r for r in rows if r["finite"] and r["naive_ms"] is not None]
    summary.update(converged=sum(r["converged"] for r in rows),finite=sum(r["finite"] for r in rows),
                   paired=len(comparable),outside=sum(r["outside"] for r in rows),
                   sample_cover=sum(r["sample_cover"] for r in rows),rank_cover=sum(r["rank_cover"] for r in rows))
    for k in ("mid_ms","naive_ms","bracket_ms"):
        d = [r[k]-target for r in comparable]
        summary[k+"_bias"] = metric(d)
        summary[k+"_medae"] = metric([abs(x) for x in d])
    for k in ("naive_ms","bracket_ms"):
        summary[k+"_n"] = sum(r[k] is not None for r in rows)
        summary[k+"_all_bias"] = metric([r[k]-target for r in rows if r[k] is not None])
    for k in ("cell_width_ms","rank95_ms","sample_width_ms"):
        summary[k+"_n"] = sum(r[k] is not None for r in rows)
        summary[k] = metric([r[k] for r in rows])
    return summary


def experiment(plan,split,out):
    spec = plan[split]
    summaries,all_rows,ordering = [],[],[]
    for setting in plan["settings"]:
        for n in spec["sizes"]:
            both = []
            for i,direction in enumerate(plan["directions"]):
                block = [single(spec,direction,i,rep,setting,n) for rep in range(spec["replicates"])]
                all_rows.extend(block)
                summaries.append(summarize(block))
                both.append(block)
            comparable = [(a,b) for a,b in zip(*both) if a.get("finite") and b.get("finite")
                          and a["naive_ms"] is not None and b["naive_ms"] is not None]
            target = population_median(spec,1)-population_median(spec,0)
            order = dict(setting=setting,n=n,paired=len(comparable),target_gap_ms=round(target,5))
            for name in ("mid_ms","naive_ms","bracket_ms"):
                gaps = [b[name]-a[name] for a,b in comparable]
                order[name+"_correct"] = sum(g>0 for g in gaps)
                order[name+"_medae"] = metric([abs(g-target) for g in gaps])
            ordering.append(order)
    t.write_csv(out/(split+".csv"),summaries)
    t.write_csv(out/(split+"_direction.csv"),ordering)
    raw = StringIO()
    writer = csv.DictWriter(raw,fieldnames=list(dict.fromkeys(k for row in all_rows for k in row)),lineterminator="\n")
    writer.writeheader()
    writer.writerows(all_rows)
    (out/(split+"_runs.csv.gz")).write_bytes(gzip.compress(raw.getvalue().encode("utf-8"),mtime=0))
    return summaries


def verdict(summaries):
    results = []
    for direction in t.DIRECTIONS:
        rows = {r["setting"]:r for r in summaries if r["direction"]==direction and r["n"]==96}
        a,b = rows["random"],rows["fixed"]
        passed = (a["finite"]>=.95*a["reps"] and a["paired"]>=.95*a["reps"] and
                  a["mid_ms_medae"]<a["naive_ms_medae"] and b["cell_width_ms"] is not None
                  and a["cell_width_ms"]<b["cell_width_ms"])
        results.append(dict(direction=direction,passed=int(passed),finite=a["finite"],reps=a["reps"],
                            fit_medae=a["mid_ms_medae"],naive_medae=a["naive_ms_medae"],
                            fit_width=a["cell_width_ms"],fixed_width=b["cell_width_ms"]))
    return results


def main(argv=None):
    p = argparse.ArgumentParser(description="复算 7 fps 首次清晰时间区间的配对模拟。")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--pilot-only",action="store_true")
    args = p.parse_args(argv)
    if args.out.resolve()==t.HERE.resolve():
        p.error("请使用单独输出目录")
    out = args.out
    out.mkdir(parents=True,exist_ok=True)
    start = perf_counter()
    protocol = t.HERE/"protocol.json"
    plan = json.loads(protocol.read_text(encoding="utf-8"))
    experiment(plan,"pilot",out)
    files = [protocol,Path(t.__file__),Path(__file__),out/"pilot.csv",out/"pilot_direction.csv"]
    lock = {f.name:digest(f) for f in files}
    if not args.pilot_only and lock!=json.loads((t.HERE/"frozen.json").read_text(encoding="utf-8")):
        raise ValueError("试运行或代码与冻结记录不一致")
    (out/"frozen.json").write_text(json.dumps(lock,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(f"pilot {perf_counter()-start:.2f}s",flush=True)
    if args.pilot_only:
        return
    scores = verdict(experiment(plan,"holdout",out))
    t.write_csv(out/"verdict.csv",scores)
    print(json.dumps(scores),flush=True)
    print(f"total {perf_counter()-start:.2f}s")


if __name__=="__main__":
    main()
