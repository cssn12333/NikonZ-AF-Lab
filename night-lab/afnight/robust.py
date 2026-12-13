"""Reproduce the preregistered synthetic focus comparison with immutable baselines."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, replace
import gzip
from io import TextIOWrapper
from itertools import product
import json
from pathlib import Path
from time import perf_counter

from . import robust_model as m
from .robust_model import Rule, old, sim

EXAMPLES = old.BASE / "examples/robust"
EPS = 1e-9


@dataclass
class Count:
    n: int = 0
    hits: int = 0
    near: int = 0
    wins: int = 0
    losses: int = 0
    absolute: float = 0.0

    def update(self, rows):
        for error, hit, base_hit in rows:
            self.n += 1
            self.hits += hit
            self.near += not hit and error > 0
            self.absolute += abs(error)
            self.wins += hit and not base_hit
            self.losses += not hit and base_hit

    @property
    def pct(self):
        return 100*self.hits/self.n

    def row(self):
        return dict(n=self.n, hits=self.hits, miss_near=self.near, miss_far=self.n-self.hits-self.near,
                    wins_vs_cv5=self.wins, losses_vs_cv5=self.losses,
                    pct=round(self.pct, 6), delta_pp=round(100*(self.wins-self.losses)/self.n, 6),
                    mae_q=round(self.absolute/self.n, 9))


def score(plan, total, name):
    def rate(scene, policy):
        return total[scene,"primary",policy].pct
    gains = {s: rate(s,name)-rate(s,"cv5") for s in plan["scenes"]}
    margins = {s: gains[s]-f for s,f in plan["floors_pp_vs_cv5"].items()}
    reverse_gain = rate("reverse",name)-rate("reverse","short_2.0")
    margins["reverse_vs_short"] = reverse_gain-.5
    violation = max(0.0,-min(margins.values()))
    return dict(policy=name, passed=int(violation <= EPS), worst_violation_pp=round(violation,6),
                worst_floor=min(margins,key=margins.get),
                macro_pp=round(sum(gains.values())/len(gains),6),
                reverse_vs_short_pp=round(reverse_gain,6),
                **{s+"_pp":round(v,6) for s,v in gains.items()})


def count_errors(track, truth, times, tolerance, base):
    rows = []
    for t in times:
        err = track[t]-truth[t]
        rows.append((err, abs(err) <= tolerance+sim.EPS, abs(base[t]-truth[t]) <= tolerance+sim.EPS))
    return rows


def controls(case, policies, selected=None):
    tracks = {p.name:m.trace(case.samples,case.cfg,p) for p in policies}
    if selected:
        for name, args in (("no_measure", {"measure_ms":0}), ("no_command", {"command_ms":0}),
                           ("neither", {"measure_ms":0,"command_ms":0})):
            tracks[name] = m.trace(case.samples, replace(case.cfg, **args), selected)
    return tracks


def speed_bounds(case, times):
    cfg = case.cfg
    targets = [(t,case.truth[t]) for t in times]
    best = sim.speed_only_ceiling(case.truth[0], targets, cfg.vmax, cfg.tolerance)
    impossible_pairs = sum(abs(y-x) > (u-t)*cfg.vmax/1000+2*cfg.tolerance+sim.EPS
                           for (t,x),(u,y) in zip(targets,targets[1:]))
    return len(times)-best, impossible_pairs


def evaluate(plan, split, policies, *, selected=None, raw=None):
    """A complete trajectory is shared across policies and phases. No holdout scoring in train."""
    total, physical = {}, {}
    for case in m.trials(plan,split):
        scene = case.scene
        tracks = controls(case, policies, selected)
        for phase, shutter in enumerate(case.shutters):
            times = [t for t in shutter if 0 <= t < sim.DURATION_MS]
            windows = {"primary":case.primary(times)}
            if selected:
                if scene not in ("static","approach","accelerate"):
                    windows["first"] = windows["primary"][:1]
                    windows["next_two"] = windows["primary"][1:3]
                windows["full"] = times
                windows["lag0"] = case.primary([s-case.shutter_lag for s in shutter
                                                if 0 <= s-case.shutter_lag < sim.DURATION_MS])
            masks = []
            for window, indices in windows.items():
                for name, track in tracks.items():
                    if window == "lag0" and name != selected.name:
                        continue
                    rows = count_errors(track,case.truth,indices,case.cfg.tolerance,tracks["cv5"])
                    total.setdefault((scene,window,name), Count()).update(rows)
                    if window == "full":
                        masks.append(sum(hit << i for i, (_,hit,_) in enumerate(rows)))
            if selected:
                floor, pairs = speed_bounds(case,times)
                n = physical.setdefault(scene,[0,0,0])
                n[0] += len(times)
                n[1] += floor
                n[2] += pairs
                raw.writerow([scene,case.profile,case.speed,case.seed,case.event,case.duration,
                              case.offset,case.af_phase,phase," ".join(map(str,times)),
                              sum(1 << i for i,t in enumerate(times) if t in windows["primary"]),
                              floor,pairs,*masks])
    return total, physical


def train(plan):
    p = plan["candidates"]
    candidates = [Rule(f"H{h}_Z{z}_C{c}",h,z,c)
                  for h,z,c in product(p["history"],p["knot_z"],p["confirm_ms"])]
    total,_ = evaluate(plan,"train",[Rule(n) for n in plan["baselines"]]+candidates)
    rows = [score(plan,total,p.name) for p in candidates]
    i = min(range(len(rows)),key=lambda i:(rows[i]["worst_violation_pp"], -rows[i]["macro_pp"]))
    return candidates[i], rows


def diagnostics(total, physical, chosen):
    for scene, (n, hard, pairs) in physical.items():
        full = total[scene,"full",chosen]
        if full.n-full.hits < hard:
            raise AssertionError("Trajectory exceeds perfect speed-only oracle")
        base, m0, c0, both = (total[scene,"primary",n].pct
                              for n in (chosen,"no_measure","no_command","neither"))
        measure = (m0-base+both-c0)/2
        command = (c0-base+both-m0)/2
        yield dict(scene=scene, full_n=n, full_misses=full.n-full.hits, min_misses=hard,
                   extra_misses=full.n-full.hits-hard, impossible_adjacent_pairs=pairs,
                   min_miss_pct=round(100*hard/n,6), measure_gain_pp=round(measure,6),
                   command_gain_pp=round(command,6), both_gain_pp=round(both-base,6),
                   lag_gain_pp=round(total[scene,"lag0",chosen].pct-base,6))


def holdout(plan, choice, out):
    chosen = replace(choice,name="robust")
    policies = [Rule(n) for n in plan["baselines"]]+[
        chosen,replace(chosen,name="no_guard",confirm_ms=0),replace(chosen,name="linear",knot_z=0),
        replace(chosen,name="quick",confirm_ms=chosen.confirm_ms//2),
        replace(chosen,name="slow",confirm_ms=chosen.confirm_ms*2)]
    with (out/"trials.csv.gz").open("wb") as f, \
            gzip.GzipFile(filename="",mode="wb",fileobj=f,mtime=0) as gz, \
            TextIOWrapper(gz,encoding="utf-8",newline="") as text:
        raw = csv.writer(text,lineterminator="\n")
        raw.writerow(["scene","profile","speed","seed","event","duration","offset","af_phase",
                      "phase_index","times_ms","primary_mask","min_misses","impossible_pairs",
                      *(p.name for p in policies),"no_measure","no_command","neither"])
        total, physical = evaluate(plan,"test",policies,selected=chosen,raw=raw)
    summary = [dict(scene=s,window=w,policy=p,**cnt.row()) for (s,w,p),cnt in total.items()]
    old.write_csv(out/"summary.csv",summary)
    old.write_csv(out/"diagnostics.csv",list(diagnostics(total,physical,chosen.name)))
    scores = [score(plan,total,p.name) for p in policies]
    old.write_csv(out/"scores.csv",scores)
    print(json.dumps(next(row for row in scores if row["policy"] == chosen.name)),flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="复算突变预测、误锁与换人代价。全部为合成数据。")
    parser.add_argument("--out",type=Path,required=True,help="实验输出目录")
    parser.add_argument("--train-only",action="store_true",help="只比较训练候选并保存冻结记录")
    args = parser.parse_args(argv)
    out = args.out
    if out.resolve() == EXAMPLES.resolve():
        parser.error("请使用样例以外的复算目录")
    out.mkdir(parents=True,exist_ok=True)
    protocol = EXAMPLES/"protocol.json"
    plan = json.loads(protocol.read_text(encoding="utf-8"))
    if (old.fingerprint(old.__file__) != plan["ancestor_lf_sha256"] or
            old.fingerprint(sim.__file__) != plan["model_lf_sha256"]):
        raise ValueError("旧基准或执行器与预设版本不一致")
    start = perf_counter()
    choice, rows = train(plan)
    old.write_csv(out/"train.csv",rows)
    lock = dict(choice=choice.name,train_passed=bool(next(r["passed"] for r in rows
                                                        if r["policy"] == choice.name)),
                protocol_lf_sha256=old.fingerprint(protocol), model_lf_sha256=old.fingerprint(m.__file__),
                runner_lf_sha256=old.fingerprint(__file__), train_lf_sha256=old.fingerprint(out/"train.csv"))
    print(json.dumps(lock), f"train {perf_counter()-start:.2f}s", flush=True)
    if not args.train_only and lock != json.loads((EXAMPLES/"frozen.json").read_text(encoding="utf-8")):
        raise ValueError("复算结果与冻结值不一致，未运行留出集")
    (out/"frozen.json").write_text(json.dumps(lock,indent=2)+"\n",encoding="utf-8",newline="\n")
    if not args.train_only:
        holdout(plan,choice,out)
        print(f"total {perf_counter()-start:.2f}s", flush=True)


if __name__ == "__main__":
    main()
