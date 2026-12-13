"""Summarize paired holdout masks and replay individual failures without refitting."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import gzip
import json
from pathlib import Path

from . import robust as lab
from . import robust_model as model


@dataclass
class Group:
    n: int = 0
    hits: int = 0
    cv: int = 0
    short: int = 0
    hold: int = 0
    wins: int = 0
    losses: int = 0

    def update(self, mask, robust, cv, short, hold):
        self.n += mask.bit_count()
        self.hits += (robust & mask).bit_count()
        self.cv += (cv & mask).bit_count()
        self.short += (short & mask).bit_count()
        self.hold += (hold & mask).bit_count()
        self.wins += (robust & ~cv & mask).bit_count()
        self.losses += (~robust & cv & mask).bit_count()

    def row(self):
        return dict(n=self.n, hits=self.hits, cv5_hits=self.cv, short_hits=self.short,
                    hold_hits=self.hold, wins=self.wins, losses=self.losses,
                    delta_cv5_pp=round(100*(self.hits-self.cv)/self.n,6),
                    delta_short_pp=round(100*(self.hits-self.short)/self.n,6),
                    delta_hold_pp=round(100*(self.hits-self.hold)/self.n,6))


def unpack(raw):
    return [int(raw[k]) for k in ("primary_mask","robust","cv5","short_2.0","hold")]


def summarize(path):
    groups, worst = {}, {}
    with gzip.open(path/"trials.csv.gz","rt",encoding="utf-8",newline="") as f:
        for r in csv.DictReader(f):
            s = r["scene"]
            values = unpack(r)
            for key in ["seed","profile","speed"] + (["duration"] if s in ("near","far") else []):
                groups.setdefault((s,key,r[key]),Group()).update(*values)
            mask,a,b,_,_ = values
            loss = (b&mask).bit_count()-(a&mask).bit_count()
            if s not in worst or worst[s]["net_loss"] < loss:
                worst[s] = {"net_loss":loss,**r}
    lab.old.write_csv(path/"groups.csv",[dict(scene=s,axis=k,value=v,**g.row())
                                          for (s,k,v),g in groups.items()])
    lab.old.write_csv(path/"worst.csv",list(worst.values()))


def replay(path, scene, profile, speed, seed, phase):
    plan = json.loads((lab.EXAMPLES/"protocol.json").read_text(encoding="utf-8"))
    choice = json.loads((path/"frozen.json").read_text(encoding="utf-8"))["choice"]
    h,z,c = choice.split("_")
    primary = model.Rule("robust",int(h[1:]),float(z[1:]),int(c[1:]))
    if scene not in plan["scenes"] or speed not in ([0.0] if scene=="static" else plan["test"]["speeds"]):
        raise ValueError("场景或速度不在留出集中")
    trial = model.trial(plan["test"],scene,profile,speed,seed)
    exposures = [t for t in trial.shutters[phase] if 0<=t<model.sim.DURATION_MS]
    samples = dict(trial.samples)
    times = sorted(set(samples) | set(exposures))
    rules = [model.Rule(n) for n in plan["baselines"]] + [primary]
    tracks = lab.controls(trial,rules)
    issued = {n.sample_ms:n for n in model.commands(trial.samples,trial.cfg,primary)}
    rows = []
    for t in times:
        cmd = issued.get(t)
        row = dict(t_ms=t, sample=int(t in samples), reading_q=samples.get(t), truth_q=trial.truth[t],
                   accepted_ms=cmd.observed_ms if cmd else None,
                   command_q=cmd.target if cmd else None, arrives_ms=cmd.arrival_ms if cmd else None,
                   exposure=int(t in exposures), primary=int(t in trial.primary(exposures)))
        rows.append({**row,**{name+"_lens_q":ys[t] for name,ys in tracks.items()}})
    return rows


def main(argv=None):
    p = argparse.ArgumentParser(description="汇总每个种子、参数组和最差窗口，或按记录复算一个输入序列。")
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--replay",nargs=5,metavar=("SCENE","PROFILE","SPEED","SEED","PHASE"))
    args = p.parse_args(argv)
    if args.replay:
        s,i,v,seed,phase = args.replay
        rows = replay(args.data,s,int(i),float(v),int(seed),int(phase))
        lab.old.write_csv(args.data/"replay.csv",rows)
    else:
        summarize(args.data)


if __name__ == "__main__":
    main()
