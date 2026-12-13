"""Independent, pre-specified diagnostic after failed vote-gate training."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter

from . import identity as study
from . import identity_model as m


def latched(samples,steps,cues,gate,mode):
    """Same experts. Decide once per observed jump, without revising a commitment."""
    observer = m.Observer(gate,mode)
    i = 0
    last = None
    current_jump = None
    commit = 1
    deadline = 60
    restoring = False
    samples = iter(samples)
    for step in steps:
        t,q = next(samples)
        while t<step.sample_ms:
            t,q = next(samples)
        if t!=step.sample_ms:
            raise ValueError("Misaligned measurement")
        start = i
        while i<len(cues) and cues[i].ready_ms<=step.ready_ms:
            i += 1
        vote,weight = observer.choose(step,cues[start:i])
        if step.jump_ms!=current_jump:
            restoring = commit is None
            current_jump = step.jump_ms
            commit = None
            jump_distance = abs(q-last)
            deadline = max(60,min(180,240-1000*jump_distance/m.CFG.vmax))
        if q is not None:
            last = q
        if current_jump is None or t-current_jump>500:
            commit = 1
        elif commit is None:
            age = t-current_jump
            if age>=20 and vote==0:
                commit = 0
            elif age>=60:
                if restoring:
                    commit = 1
                elif vote!=2:
                    commit = 1
                else:
                    recent = [c for c in observer.recent if c.captured_ms>=current_jump and
                              step.ready_ms-c.captured_ms<=360]
                    nonperson = (mode in ("fusion","video") and recent and
                                 recent[-1].human is not None and recent[-1].human<.5)
                    if age >= (360 if nonperson else deadline):
                        commit = 1
        yield step,(2 if commit is None else commit),weight


def outcome(w,steps,cues,gate,mode,times,cache):
    tape,policy = m.documented_tape(cues,mode)
    decisions = latched(w.samples,steps,tape,gate,policy)
    choices = tuple(s.choices[i] for s,i,_ in decisions)
    if choices not in cache:
        ys = m.trace({s.arrival_ms:q for s,q in zip(steps,choices)})
        tol = m.CFG.tolerance+m.sim.EPS
        primary,post = times
        hits = sum(1<<i for i,t in enumerate(primary) if abs(ys[t]-w.truth[t])<=tol)
        wrong = sum(1<<i for i,t in enumerate(primary) if w.family!="control" and
                    abs(w.other[t]-w.truth[t])>2*tol and abs(ys[t]-w.other[t])<=tol)
        cache[choices] = study.Result(hits,wrong,sum(abs(ys[t]-w.truth[t])<=tol for t in post))
    return cache[choices]


def run(plan,gate,out):
    rows,summaries = [],[]
    for split in ("test","stress"):
        cells = {cell:{} for cell in study.cells(plan,split)}
        for seed in plan[split]["seeds"]:
            for s in plan["worlds"]:
                w = m.world(plan,split,s,seed)
                steps,times,cache = tuple(m.experts(w.samples)),study.windows(plan,w),{}
                base = study.outcome(w,steps,((),(),()),gate,"baseline",times,cache)
                for (tag,p,lag),totals in cells.items():
                    cues = m.packets(plan,w,p,lag,tag=="neutral")
                    for method in plan["policies"]+["vote"]:
                        if method=="baseline":
                            r = base
                        elif method=="vote":
                            r = study.outcome(w,steps,cues,gate,"fusion",times,cache)
                        else:
                            r = outcome(w,steps,cues,gate,method,times,cache)
                        totals.setdefault((s,method),study.Count()).add(r,base)
        for (tag,p,lag),totals in cells.items():
            rows.extend(dict(split=tag,p=p,lag_ms=lag,**study.scores(plan,totals,method))
                        for method in plan["policies"]+["vote"])
            summaries.extend(dict(split=tag,p=p,lag_ms=lag,scene=s,policy=method,**cnt.row())
                             for (s,method),cnt in totals.items())
        print(split,"complete",flush=True)
    study.old.write_csv(out/"latch_scores.csv",rows)
    study.old.write_csv(out/"latch_summary.csv",summaries)


def main(argv=None):
    cli = argparse.ArgumentParser(description="复算互斥等待策略与首轮算法的配对诊断。")
    cli.add_argument("--out",type=Path,required=True)
    args = cli.parse_args(argv)
    if args.out.resolve()==study.HERE.resolve():
        cli.error("使用独立输出目录")
    args.out.mkdir(parents=True,exist_ok=True)
    plan = study.load_protocol()
    diag = json.loads((study.HERE/"latch.json").read_text(encoding="utf-8"))
    frozen = json.loads((study.HERE/"frozen.json").read_text(encoding="utf-8"))
    lock = json.loads((study.HERE/"latch_frozen.json").read_text(encoding="utf-8"))
    for key,path in (("protocol",study.HERE/"protocol.json"),("runner",study.__file__),
                     ("observer",m.__file__)):
        if frozen[key]!=study.old.fingerprint(path):
            raise ValueError("previous experiment changed")
    for key,path in (("protocol",study.HERE/"latch.json"),("runner",__file__),
                     ("selection",study.HERE/"frozen.json")):
        if lock[key]!=study.old.fingerprint(path):
            raise ValueError("diagnostic specification changed")
    for split in ("test","stress"):
        plan[split]["seeds"] = diag[split+"_seeds"]
    start = perf_counter()
    run(plan,m.Gate(**frozen["choice"]),args.out)
    print(f"elapsed {perf_counter()-start:.2f}s")


if __name__=="__main__":
    main()
