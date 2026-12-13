"""Precommitted synthetic overlay study with matched no-information controls."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
import gzip
from io import TextIOWrapper
from itertools import product
import json
from pathlib import Path
from time import perf_counter

from . import identity_model as m

old,sim = m.prior.old,m.sim
HERE = old.BASE/"examples/identity"


def load_protocol():
    path = HERE/"protocol.json"
    plan = json.loads(path.read_text(encoding="utf-8"))
    if (old.fingerprint(m.prior.__file__) != plan["model_lf_sha256"] or
            old.fingerprint(sim.__file__) != plan["plant_lf_sha256"]):
        raise ValueError("Previous model changed")
    return plan


@dataclass(frozen=True)
class Result:
    mask: int
    other_mask: int
    post: int


def windows(plan,w):
    primary,post = [],[]
    for phase in plan["fixed"]["shutters_ms"]:
        times = sim.exposure_times(phase)
        primary.extend([t for t in times if t>=w.event][:4])
        post.extend([t for t in times if t>=w.action_ms][:2])
    if len(primary)!=16 or len(post)!=8:
        raise ValueError("Truncated scoring window")
    return primary,post


def outcome(w,steps,cues,gate,mode,times,cache):
    tape,policy = m.documented_tape(cues,mode)
    choices = tuple(step.choices[i] for step,i,_ in m.decisions(steps,tape,gate,policy))
    if choices not in cache:
        ys = m.trace({s.arrival_ms:q for s,q in zip(steps,choices)})
        tol = m.CFG.tolerance+sim.EPS
        primary,post = times
        hits = sum(1<<i for i,t in enumerate(primary) if abs(ys[t]-w.truth[t])<=tol)
        wrong = sum(1<<i for i,t in enumerate(primary) if w.family!="control" and
                    abs(w.other[t]-w.truth[t])>2*tol and abs(ys[t]-w.other[t])<=tol)
        late = sum(abs(ys[t]-w.truth[t])<=tol for t in post)
        cache[choices] = Result(hits,wrong,late)
    return cache[choices]


@dataclass
class Count:
    n: int = 0
    hits: int = 0
    post_hits: int = 0
    wrong: int = 0
    wins: int = 0
    losses: int = 0

    def add(self,obs,ref):
        self.n += 16
        self.hits += obs.mask.bit_count()
        self.post_hits += obs.post
        self.wrong += obs.other_mask.bit_count()
        self.wins += (obs.mask&~ref.mask).bit_count()
        self.losses += (ref.mask&~obs.mask).bit_count()

    @property
    def pct(self):
        return 100*self.hits/self.n

    def row(self):
        return dict(**asdict(self),pct=round(self.pct,6),post_n=self.n//2,
                    delta_pp=round(100*(self.wins-self.losses)/self.n,6),
                    post_pct=round(200*self.post_hits/self.n,6))


def scores(plan,totals,policy):
    names = plan["worlds"]
    def pct(name,method):
        return totals[name,method].pct
    diff = {k:pct(k,policy)-pct(k,"baseline") for k in names}
    macro = sum(diff[k] for k in names[:8])/8
    vs_fake = sum(pct(k,policy)-pct(k,"placebo") for k in names[:8])/8
    gains = {family:sum(diff[k] for k in names if k.startswith(family+"_"))/2
             for family in ("object","return","fast","slow")}
    gains["control"] = (diff["approach"]+diff["reverse"])/2
    margins = {f:gains[f]-limit for f,limit in plan["floors_vs_baseline_pp"].items()}
    worst = min(diff[k] for k in names[:8])
    margins["macro_vs_placebo"] = vs_fake-plan["other_floors_pp"]["macro_vs_placebo"]
    margins["worst_of_eight"] = worst-plan["other_floors_pp"]["worst_of_eight_vs_baseline"]
    deficit = max(0.,-min(margins.values()))
    return dict(policy=policy,passed=int(deficit<1e-9),deficit_pp=round(deficit,6),
                tightest=min(margins,key=margins.get),worst_world_pp=round(worst,6),
                macro_pp=round(macro,6),vs_placebo_pp=round(vs_fake,6),
                **{k+"_pp":round(v,6) for k,v in gains.items()})


def train(plan):
    gates = [m.Gate(t,d) for t,d in product(plan["search"]["threshold"],plan["search"]["memory_ms"])]
    totals = [{} for _ in gates]
    for seed in plan["train"]["seeds"]:
        for name in plan["worlds"]:
            w = m.world(plan,"train",name,seed)
            steps = tuple(m.experts(w.samples))
            cache,times = {},windows(plan,w)
            base = outcome(w,steps,((),(),()),gates[0],"baseline",times,cache)
            for p,d in plan["train"]["profiles"]:
                cues = m.packets(plan,w,p,d)
                for gate,table in zip(gates,totals):
                    for mode in ("baseline","fusion","placebo"):
                        obs = base if mode=="baseline" else outcome(w,steps,cues,gate,mode,times,cache)
                        table.setdefault((name,mode),Count()).add(obs,base)
    rows = [dict(**asdict(gate),**scores(plan,table,"fusion")) for gate,table in zip(gates,totals)]
    pick = min(range(len(rows)),key=lambda i:(rows[i]["deficit_pp"],-rows[i]["macro_pp"]))
    return gates[pick],rows,rows[pick]["passed"]


def cells(plan,split):
    if split=="test":
        for p,lag in product(plan["test"]["p"],plan["test"]["lag_ms"]):
            yield ("test",p,lag)
    else:
        for p,lag in plan["stress"]["profiles"]:
            for tag in ("stress","neutral"):
                yield tag,p,lag


def projected(c,mode):
    data = [c.box_x,c.confidence]
    if mode in ("fusion","video"):
        data.extend((c.human,c.same))
    if mode in ("fusion","request"):
        data.append(c.request_x)
    return data


def first_divergence(a,b,a_tape,b_tape,mode):
    """Earliest arrival of a potentially different command in either paired world."""
    ta = next((t for (t,x),(_,y) in zip(a.samples,b.samples) if x!=y),sim.DURATION_MS)
    if mode!="baseline":
        ready = next((x.ready_ms for x,y in zip(a_tape,b_tape)
                      if projected(x,mode)!=projected(y,mode)),sim.DURATION_MS)
        ta = min(ta,next((t for t,_ in a.samples if t+m.CFG.measure_ms>=ready),sim.DURATION_MS))
    return ta+m.CFG.measure_ms+m.CFG.command_ms


def paired_floor(a,b,times,arrival):
    return sum(1<<i for i,t in enumerate(times) if abs(a.truth[t]-b.truth[t]) >
               2*(m.CFG.tolerance+m.CFG.vmax*max(0,t-arrival)/1000)+sim.EPS)


def evaluate(plan,gate,split,writer):
    totals = {cell:{} for cell in cells(plan,split)}
    bounds = {}
    for seed in plan[split]["seeds"]:
        worlds = {name:m.world(plan,split,name,seed) for name in plan["worlds"]}
        steps = {s:tuple(m.experts(w.samples)) for s,w in worlds.items()}
        caches = {s:{} for s in worlds}
        for cell,table in totals.items():
            tag,p,lag = cell
            tapes,results = {},{}
            for s,w in worlds.items():
                tape = m.packets(plan,w,p,lag,neutral=tag=="neutral")
                tapes[s] = tape[0]
                times = windows(plan,w)
                outcomes = {method:outcome(w,steps[s],tape,gate,method,times,caches[s])
                            for method in plan["policies"]}
                results[s] = outcomes
                for mode,r in outcomes.items():
                    table.setdefault((s,mode),Count()).add(r,outcomes["baseline"])
                writer.writerow([*cell,seed,s,w.event,w.duration,w.slow,w.offset,
                                 *(v for r in outcomes.values() for v in (r.mask,r.other_mask,r.post))])
            for side, pair, mode in product(("near","far"),("return-fast","fast-slow"),
                                            ("baseline","video","request","fusion")):
                x,y = (k+"_"+side for k in pair.split("-"))
                a,b = worlds[x],worlds[y]
                times = windows(plan,a)[0]
                arrival = first_divergence(a,b,tapes[x],tapes[y],mode)
                forced = paired_floor(a,b,times,arrival)
                ha,hb = results[x][mode].mask,results[y][mode].mask
                if ha & hb & forced:
                    raise AssertionError("Both hits violate common-prefix bound")
                ctr = bounds.setdefault((cell,pair,side,mode),[0,0,0])
                ctr[0] += 32
                ctr[1] += forced.bit_count()
                ctr[2] += 32-ha.bit_count()-hb.bit_count()
    return totals,bounds


def holdout(plan,gate,out):
    summary,stats,impossible = [],[],[]
    with (out/"windows.csv.gz").open("wb") as f, \
            gzip.GzipFile(fileobj=f,filename="",mode="wb",mtime=0) as compressed, \
            TextIOWrapper(compressed,encoding="utf-8",newline="") as text:
        writer = csv.writer(text,lineterminator="\n")
        writer.writerow(["split","p","lag_ms","seed","scene","event_ms","duration_ms","slow_ms","offset_q",
                         *(n+suffix for n in plan["policies"] for suffix in ("","_wrong","_post"))])
        for split in ("test","stress"):
            totals,bounds = evaluate(plan,gate,split,writer)
            for (tag,p,lag),table in totals.items():
                summary.extend(dict(split=tag,p=p,lag_ms=lag,scene=key,policy=mode,**cnt.row())
                               for (key,mode),cnt in table.items())
                stats.extend(dict(split=tag,p=p,lag_ms=lag,**scores(plan,table,mode))
                             for mode in plan["policies"])
            for ((tag,p,lag),pair,side,mode),(n,hard,misses) in bounds.items():
                impossible.append(dict(split=tag,p=p,lag_ms=lag,pair=pair,side=side,policy=mode,
                                       n=n,forced=hard,misses=misses,floor_pct=round(100*hard/n,6)))
            print(split,"complete",flush=True)
    for name,rows in [("summary",summary),("scores",stats),("bounds",impossible)]:
        old.write_csv(out/(name+".csv"),rows)
    for row in stats:
        if row["p"]==.9 and row["lag_ms"]==40 and row["policy"]=="fusion":
            print(json.dumps(row))


def main(argv=None):
    p = argparse.ArgumentParser(description="模拟主体线索和独立选点记录的价值。仅合成验证。")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--train-only",action="store_true")
    args = p.parse_args(argv)
    out = args.out
    if out.resolve()==HERE.resolve():
        p.error("请用独立目录复算")
    out.mkdir(parents=True,exist_ok=True)
    plan = load_protocol()
    start = perf_counter()
    gate,rows,passed = train(plan)
    old.write_csv(out/"train.csv",rows)
    lock = dict(choice=asdict(gate),train_passed=bool(passed),
                protocol=old.fingerprint(HERE/"protocol.json"),runner=old.fingerprint(__file__),
                observer=old.fingerprint(m.__file__),train=old.fingerprint(out/"train.csv"))
    print(json.dumps(lock),f"train {perf_counter()-start:.2f}s",flush=True)
    if not args.train_only and lock!=json.loads((HERE/"frozen.json").read_text(encoding="utf-8")):
        raise ValueError("训练结果或代码不符合冻结记录")
    (out/"frozen.json").write_text(json.dumps(lock,indent=2)+"\n",encoding="utf-8",newline="\n")
    if not args.train_only:
        holdout(plan,gate,out)
        print(f"total {perf_counter()-start:.2f}s")


if __name__=="__main__":
    main()
