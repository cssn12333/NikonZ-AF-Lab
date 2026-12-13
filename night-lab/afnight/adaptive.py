"""Causal braking on synthetic focus observations, frozen before holdout."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
from math import sqrt
from pathlib import Path
from random import Random
import sys

BASE = Path(__file__).resolve().parents[1]
EXAMPLES = BASE / "examples/adaptive"
PREVIOUS = BASE.parent / "af-lab"
sys.path.insert(0, str(PREVIOUS))
try:
    from aflab import sim_model as sim
finally:
    sys.path.pop(0)
if Path(sim.__file__).resolve() != (PREVIOUS / "aflab/sim_model.py").resolve():
    raise ImportError("请使用相邻 af-lab 中的 sim_model.py")


def fingerprint(path):
    return sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


@dataclass(frozen=True)
class Policy:
    name: str
    action: str = ""
    k: float = 0.0
    span: int = 3


def slowing(history, value, sigma, k):
    """Compare the current observation to a one-step prediction from five older ones."""
    if len(history) != 5:
        return False
    a, b, c, d, e = (q for _, q in history)
    slope = (2 * (e - a) + d - b) / 10   # q per observation, uniform sample period
    if slope == 0 or abs(slope) < 0.8 * sigma:
        return False
    residual = value - ((a + b + c + d + e) / 5 + 3 * slope)
    return (residual if slope < 0 else -residual) > k * sqrt(2.1) * sigma


def commands(samples, cfg, policy):
    """Consume delivered measurements in order. No event, truth or shutter inputs."""
    if policy.name in ("hold", "cv5"):
        yield from sim.commands(samples, cfg, policy.name)
        return
    if policy.name != "half" and policy.action not in ("short", "brake"):
        raise ValueError(policy)
    history = []
    age = None
    for t, value in samples:
        if value is None:
            age = None
            if not history:
                continue
        else:
            if history and t - history[-1][0] != cfg.sample_ms:
                history.clear()
                age = None
            if policy.action and age is None and slowing(history, value, cfg.sigma, policy.k):
                age = 0
            history.append((t, value))
            history = history[-5:]
        if policy.name == "half":
            # Same fit as cv5, half the lead and any coasting extension.
            q = (sim.predict(history, t, "fit5", cfg) + sim.predict(history, t, "cv5", cfg)) / 2
        elif age is None:
            q = sim.predict(history, t, "cv5", cfg)
        else:
            q = value if policy.action == "brake" else sim.predict(history[-(2 + age):], t, "cv5", cfg)
            age = age + 1 if age + 1 < policy.span else None
        ready = t + cfg.measure_ms
        yield sim.Command(t, history[-1][0], ready, ready + cfg.command_ms, max(0.0, q))


def trace(samples, cfg, policy):
    """Same one-ms actuator and read-before-step convention as aflab.sim_model."""
    timeline = {cmd.arrival_ms: cmd.target for cmd in commands(samples, cfg, policy)}
    plant = sim.Plant(1 / 3.8)
    target = plant.q
    states = []
    for t in range(sim.DURATION_MS):
        states.append(plant.q)
        target = timeline.get(t, target)
        plant.step(t, target, cfg)
    return states


@dataclass(frozen=True)
class Case:
    scene: str
    speed: float
    event: int
    cfg: sim.Config

    def truth(self, t):
        walk = max(0, t - 200)
        if self.scene == "stop" and t > self.event:
            walk = self.event - 200
        elif self.scene in ("reverse", "blind_reverse") and t > self.event:
            walk = self.event - 200 - (t - self.event)
        return 1 / (3.8 - self.speed * walk / 1000)

    def readings(self, seed, af):
        rng = Random(seed)
        for t in range(af, sim.DURATION_MS, self.cfg.sample_ms):
            q = self.truth(t) + rng.gauss(0, self.cfg.sigma)
            if self.scene == "blind_reverse" and self.event <= t < self.event + 100:
                q = None
            elif self.event <= t < self.event + self.cfg.sample_ms:
                if self.scene == "spike_far":
                    q -= 0.030
                if self.scene == "spike_near":
                    q += 0.030
            yield t, q

    def windows(self, samples, shutters):
        if self.scene == "static":
            return {"primary": [t for t in shutters]}
        if self.scene == "approach":
            return {"primary": [t for t in shutters if t >= 400]}
        if self.scene.startswith("spike"):
            event = next(t for t, _ in samples if t >= self.event)
            return {"primary": [t for t in shutters if t >= event][:3]}
        post = [t for t in shutters if t >= self.event]
        first_input = next(t for t, q in samples if t > self.event and q is not None)
        earliest = first_input + self.cfg.measure_ms + self.cfg.command_ms + 1
        timing = "can_respond" if post[0] >= earliest else "too_early"
        return {"primary": post[:1], timing: post[:1], "next_two": post[1:3]}


def cases(grid):
    for scene in grid["scenes"]:
        speeds = [0.0] if scene == "static" else grid["speed_m_s"]
        events = [0] if scene in ("static", "approach") else grid["event_ms"]
        for speed, event, (measure, command), sigma in product(
                speeds, events, grid["delays_ms"], grid["sigma"]):
            yield Case(scene, speed, event, sim.Config(measure_ms=measure, command_ms=command, sigma=sigma))


@dataclass
class Counts:
    n: int = 0
    hits: int = 0
    near: int = 0
    wins: int = 0
    losses: int = 0
    error: float = 0.0

    def add(self, err, hit_cv5, limit):
        hit = abs(err) <= limit
        self.n += 1
        self.hits += hit
        self.near += err > limit
        self.wins += hit and not hit_cv5
        self.losses += hit_cv5 and not hit
        self.error += abs(err)

    @property
    def rate(self):
        return self.hits * 100 / self.n

    def row(self):
        return dict(n=self.n, hits=self.hits, near_miss=self.near, far_miss=self.n-self.hits-self.near,
                    wins_vs_cv5=self.wins, losses_vs_cv5=self.losses, hit_pct=round(self.rate, 5),
                    delta_pp=round((self.wins-self.losses)*100/self.n, 5),
                    mae_q=round(self.error/self.n, 9))


def evaluate(grid, policies):
    """Expose the *same* simulated lens trace at multiple shutter phases."""
    total, cells = {}, []
    exposures = [sim.exposure_times(p) for p in grid["shutter_ms"]]
    for case in cases(grid):
        cfg = case.cfg
        local = {}
        for seed, af in grid["seed_af_ms"]:
            samples = tuple(case.readings(seed, af))
            tracks = {p.name: trace(samples, cfg, p) for p in policies}
            for shutter in exposures:
                for window, times in case.windows(samples, shutter).items():
                    for t in times:
                        q = case.truth(t)
                        limit = cfg.tolerance + sim.EPS
                        baseline = abs(tracks["cv5"][t] - q) <= limit
                        for name, positions in tracks.items():
                            for table in (local, total):
                                key = case.scene, window, name
                                if key not in table:
                                    table[key] = Counts()
                                table[key].add(positions[t]-q, baseline, limit)
        for (scene, window, name), count in local.items():
            if window == "primary":
                cells.append(dict(scene=scene, policy=name, speed_m_s=case.speed, event_ms=case.event,
                                  measure_ms=cfg.measure_ms, command_ms=cfg.command_ms,
                                  sigma=cfg.sigma, **count.row()))
    return total, cells


def train(plan):
    options = [Policy(f"{action}_{k}", action, k) for action, k in product(plan["actions"], plan["gates"])]
    baselines = [Policy(s) for s in plan["baselines"]]
    total, _ = evaluate(plan["train"], baselines + options)
    weights = plan["selection"]["weights"]
    floors = plan["selection"]["minimum_delta_pp"]
    rows = []
    for p in baselines + options:
        rates = {s: total[s, "primary", p.name].rate for s in weights}
        ok = all(rates[s] - total[s, "primary", "cv5"].rate >= floor - sim.EPS
                 for s, floor in floors.items())
        score = sum(rates[s]*weights[s] for s in weights)
        rows.append(dict(policy=p.name, eligible=int(ok), score=round(score, 8),
                         **{s+"_pct": round(v, 6) for s, v in rates.items()}))
    index = max(range(len(baselines), len(rows)), key=lambda i: (rows[i]["eligible"], rows[i]["score"]))
    return options[index-len(baselines)], rows, rows[index]["eligible"]


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description="急停与反向的因果预测实验，仅合成数据。")
    parser.add_argument("--out", required=True, type=Path, help="保存训练和留出汇总的目录")
    parser.add_argument("--train-only", action="store_true", help="只跑调参集，生成冻结记录")
    args = parser.parse_args(argv)
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    protocol = EXAMPLES / "protocol.json"
    plan = json.loads(protocol.read_text(encoding="utf-8"))
    # The earlier model has mixed line endings. Accept normalized checkouts as well.
    model_hash = fingerprint(sim.__file__)
    if model_hash != "84cc5cb5ec5980c22383bfd85ce9a6db5030c3f826c2820736f53e8dc3dea350":
        raise ValueError("相邻仿真模型与预设版本不符")
    chosen, rows, eligible = train(plan)
    write_csv(out / "train.csv", rows)
    frozen = dict(protocol_sha256=fingerprint(protocol), model_lf_sha256=model_hash,
                  code_lf_sha256=fingerprint(__file__), train_sha256=fingerprint(out / "train.csv"),
                  choice=chosen.name, train_eligible=bool(eligible))
    print(json.dumps(frozen), flush=True)
    if not args.train_only:
        expected = json.loads((EXAMPLES / "frozen.json").read_text(encoding="utf-8"))
        if frozen != expected:
            raise ValueError("训练结果或代码与冻结记录不一致，中止留出运行")
    (out / "frozen.json").write_text(json.dumps(frozen, indent=2) + "\n", encoding="utf-8", newline="\n")
    if args.train_only:
        return
    policies = [Policy(s) for s in plan["baselines"]] + [
        chosen, Policy("once", chosen.action, chosen.k, 1), Policy("half")]
    total, cells = evaluate(plan["test"], policies)
    summary = [dict(scene=s, window=w, policy=p, **cnt.row())
               for (s, w, p), cnt in total.items()]
    write_csv(out / "summary.csv", summary)
    write_csv(out / "cells.csv", cells)
    for row in summary:
        if row["policy"] == chosen.name:
            print(f"{row['scene']:14} {row['window']:12} {row['hit_pct']:7.3f}% "
                  f"{row['delta_pp']:+7.3f} pp vs cv5, n={row['n']}")


if __name__ == "__main__":
    main()
