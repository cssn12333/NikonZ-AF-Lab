"""Paired, previously unused synthetic scenarios. Do not tune v1 on this grid."""
import argparse
from dataclasses import dataclass
from pathlib import Path
from random import Random
from statistics import median

from .sim import _write
from .sim_model import Config, DURATION_MS, EPS, Plant, commands, exposure_times


PHASES = (5, 38, 71, 102, 137)
PAIRS = tuple(zip(range(9401, 9409), (1, 4, 6, 9, 11, 14, 16, 19)))


@dataclass(frozen=True)
class Case:
    scene: str
    speed: float
    occlusion_ms: int
    sigma: float

    def truth(self, t):
        if self.scene == "switch":
            return 1 / (3.8 if t < 1000 else 2.5)
        walking_ms = max(0, t - 200)
        if self.scene == "stop":
            walking_ms = min(walking_ms, 800)
        if self.scene == "reverse" and t > 1000:
            walking_ms = 1800 - t
        return 1 / (3.8 - self.speed * (walking_ms / 1000))

    def masked(self, t):
        return self.scene == "distractor" and 900 <= t < 900 + self.occlusion_ms

    @property
    def event_ms(self):
        if self.scene == "approach":
            return None
        return 900 + self.occlusion_ms if self.scene == "distractor" else 1000

    @property
    def comparison(self):
        if self.scene in ("switch", "distractor"):
            return ("cv5", "guard5")
        return ("hold", "cv5")


def cases():
    for sigma in (0.0006, 0.0024, 0.0048):
        for speed in (.65, 1.25, 1.5):
            for scene in ("approach", "stop", "reverse"):
                yield Case(scene, speed, 0, sigma)
            for gap in (80, 180, 420, 600):
                yield Case("distractor", speed, gap, sigma)
        yield Case("switch", 0, 0, sigma)


def inputs(case, cfg, seed, af_phase):
    rng = Random(seed)
    return [(s, (1 / 8 if case.masked(s) else case.truth(s)) + rng.gauss(0, cfg.sigma))
            for s in range(af_phase, DURATION_MS, cfg.sample_ms)]


def trajectory(q0, cfg, samples, policy):
    """Passing a single precomputed input list prevents strategy-specific noise."""
    actuator = Plant(q0)
    timeline = {c.arrival_ms: c.target for c in commands(samples, cfg, policy)}
    target = q0
    positions = []
    for t in range(DURATION_MS):
        positions.append(actuator.q)
        target = timeline.get(t, target)
        actuator.step(t, target, cfg)
    return positions


def paired(case):
    cfg = Config(sigma=case.sigma)
    base, test = case.comparison
    for seed, af_phase in PAIRS:
        samples = inputs(case, cfg, seed, af_phase)
        a = trajectory(case.truth(0), cfg, samples, base)
        b = trajectory(case.truth(0), cfg, samples, test)
        for phase in PHASES:
            visible = [t for t in exposure_times(phase) if not case.masked(t)]
            post = [t for t in visible if case.event_ms is not None and t >= case.event_ms]
            row = dict(seed=seed, af_phase_ms=af_phase, phase_ms=phase)
            for window, times in (("all", visible), ("post", post), ("first", post[:1])):
                row[window + "_n"] = len(times)
                for key, track in (("base", a), ("test", b)):
                    row[window + "_" + key] = sum(
                        abs(track[t] - case.truth(t)) <= cfg.tolerance + EPS for t in times)
            yield row


def aggregate(case, trials):
    base, test = case.comparison
    result = dict(scene=case.scene, speed_m_s=case.speed, occlusion_ms=case.occlusion_ms,
                  sigma=case.sigma, base=base, test=test)
    for window in ("all", "post", "first"):
        n, b, a = (sum(r[f"{window}_{key}"] for r in trials) for key in ("n", "base", "test"))
        result[f"{window}_n"] = n
        result[f"{window}_base_pct"] = b * 100 / n if n else None
        result[f"{window}_test_pct"] = a * 100 / n if n else None
        result[f"{window}_delta_pp"] = (a - b) * 100 / n if n else None
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="directory for holdout CSVs")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    summary, trials = [], []
    for index, case in enumerate(cases(), 1):
        group = list(paired(case))
        trials.extend(dict(case_id=index, **row) for row in group)
        summary.append(dict(case_id=index, **aggregate(case, group)))
    _write(args.out / "holdout.csv", summary)
    _write(args.out / "holdout_trials.csv", trials)
    print("SYNTHETIC ONLY | test minus base in percentage points")
    for scene, metric in (("approach", "all"), ("stop", "first"), ("reverse", "first"),
                          ("distractor", "post"), ("switch", "post")):
        deltas = [r[f"{metric}_delta_pp"] for r in summary if r["scene"] == scene]
        print(f"{scene:11} {metric:5} positive={sum(d > 0 for d in deltas):2} "
              f"tied={deltas.count(0):2} negative={sum(d < 0 for d in deltas):2} "
              f"median={median(deltas):+.2f} range=[{min(deltas):+.2f}, {max(deltas):+.2f}]")


if __name__ == "__main__":
    main()
