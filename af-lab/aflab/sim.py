"""Offline focus simulation CLI. All inputs and outputs are synthetic."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from math import ceil
from pathlib import Path
from statistics import fmean, median

from .sim_model import (Config, DURATION_MS, EXPOSURE_PHASES_MS, FPS,
                        POLICIES, SCENES, simulate)


def summarize(rows):
    """Aggregate visible frames; do not treat repeated phases as independent."""
    counts = Counter(r["status"] for r in rows)
    errors = [r["error_q"] for r in rows if r["status"] != "hidden"]
    absolute = sorted(map(abs, errors))
    groups = defaultdict(list)
    phases = defaultdict(list)
    for r in rows:
        groups[r["seed"], r["phase_ms"]].append(r)
        if r["status"] != "hidden":
            phases[r["phase_ms"]].append(r["status"] == "hit")
    ceiling = worst = 0
    first = []
    scene = rows[0]["scene"]
    event = {"stop": 1000, "reverse": 1000, "switch": 1000, "occluded": 1180, "distractor": 1180}.get(scene)
    for trial in groups.values():
        bound = trial[0]["speed_only_max_hits"]
        if sum(r["status"] == "hit" for r in trial) > bound:
            raise ArithmeticError("measured hit count exceeds speed-only ceiling")
        ceiling += bound
        streak = 0
        for r in trial:
            streak = streak + 1 if r["status"] in ("near", "far") else 0
            worst = max(streak, worst)
        if event is not None:
            first.append(next(r for r in trial if r["t_ms"] >= event)["status"] == "hit")
    rates = [100 * fmean(flags) for flags in phases.values()]
    return dict(
        scene=scene, policy=rows[0]["policy"],
        visible=len(errors), hidden=counts["hidden"], hits=counts["hit"],
        near_misses=counts["near"], far_misses=counts["far"],
        hit_pct=100 * counts["hit"] / len(errors),
        speed_only_ceiling_pct=100 * ceiling / len(errors),
        phase_min_pct=min(rates), phase_max_pct=max(rates),
        first_after_event_pct=100 * fmean(first) if first else None,
        worst_miss_streak=worst, bias_q=fmean(errors),
        median_abs_q=median(absolute), p95_abs_q=absolute[ceil(.95 * len(absolute)) - 1],
    )


def sweep_cases(cfg):
    # Full latency × velocity grid, then a separate measurement-noise scan.
    for delay in (0, 20, 45, 80):
        for speed in (0.07, 0.14, 0.28):
            yield ("delay_speed", replace(cfg, measure_ms=delay, vmax=speed),
                   ("approach", "reverse"), ("hold", "cv2", "cv5", "future"))
    for rate in (0.20, 0.35, 0.70, 1.50):
        yield ("guard_rate", replace(cfg, guard_rate=rate),
               ("approach", "distractor", "switch"), ("cv5", "guard5"))
    for noise in (0.0, 0.001, 0.003, 0.006):
        yield ("noise", replace(cfg, sigma=noise),
               ("static", "approach"), POLICIES)


def _records(cfg, scene, policy, seeds):
    return [r for seed in seeds for r in simulate(scene, cfg, policy, seed)]


def _write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 10) if isinstance(v, float) else v
                             for k, v in row.items()})


def run(out, cfg, seeds):
    """Write reproducible CSVs plus assumptions. No camera, SDK, or network."""
    seeds = tuple(seeds)
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("use at least one distinct seed")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    summary, frames, sensitivity = [], [], []
    for scene in SCENES:
        for policy in POLICIES:
            group = _records(cfg, scene, policy, seeds)
            summary.append(summarize(group))
            frames.extend(group)
    for factor, variant, scenes, strategies in sweep_cases(cfg):
        for scene in scenes:
            for policy in strategies:
                aggregate = summarize(_records(variant, scene, policy, seeds))
                sensitivity.append(dict(sweep=factor, **asdict(variant), **aggregate))
    settings = dict(
        experiment="synthetic-v1", synthetic=True, camera_calibration=None,
        distance_unit="m", q_unit="1/m", time_unit="ms",
        baseline=asdict(cfg), seed_list=list(seeds), scenes=SCENES, policies=POLICIES,
        noncausal_policy="future", sample_phase_ms=0, duration_ms=DURATION_MS,
        shutter_fps=FPS, shutter_phases_ms=EXPOSURE_PHASES_MS,
        exclude_from_hit_rate="hidden", p95="nearest rank", timing="see docs/simulation.md",
    )
    _write(out / "exposures.csv", frames)
    _write(out / "summary.csv", summary)
    _write(out / "sensitivity.csv", sensitivity)
    (out / "config.json").write_text(json.dumps(settings, indent=2) + "\n",
                                     encoding="utf-8", newline="\n")
    return summary


def main(argv=None):
    defaults = Config()
    parser = argparse.ArgumentParser(
        description="Synthetic AF exposure benchmark. No Nikon body or motor calibration.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--out", required=True, type=Path, help="directory for CSVs and config.json")
    parser.add_argument("--seed", type=int, default=20261213, help="first independent noise seed")
    parser.add_argument("--trials", type=int, default=8, help="number of consecutive integer seeds")
    options = {
        "sample_ms": "AF sampling interval (integer ms)",
        "measure_ms": "sample to estimate delay (integer ms)",
        "command_ms": "estimate to drive command delay (integer ms)",
        "tau_ms": "velocity controller time constant (integer ms)",
        "reverse_ms": "extra dwell after braking for reversal (integer ms)",
        "coast_ms": "maximum extra extrapolation during dropout (integer ms)",
        "vmax": "speed cap (1/m/s)", "amax": "acceleration cap (1/m/s^2)",
        "guard_rate": "assumed subject q rate for rejecting jumps (1/m/s)",
        "sigma": "synthetic measurement noise SD (1/m)",
        "tolerance": "absolute exposure error for a hit (1/m)",
    }
    for field, help_text in options.items():
        value = getattr(defaults, field)
        parser.add_argument("--" + field.replace("_", "-"), type=type(value), default=value,
                            help=help_text)
    args = parser.parse_args(argv)
    if args.trials < 1:
        parser.error("--trials must be positive")
    try:
        cfg = Config(**{name: getattr(args, name) for name in options})
    except ValueError as exc:
        parser.error(str(exc))
    results = run(args.out, cfg, range(args.seed, args.seed + args.trials))
    print("SYNTHETIC ONLY | visible exposure hit rates (%) | future is noncausal")
    print(f"{'scene':<13}" + "".join(f"{s:>9}" for s in (*POLICIES, "ceiling")))
    for scene in SCENES:
        rates = [r for r in results if r["scene"] == scene]
        print(f"{scene:<13}" + "".join(f"{r['hit_pct']:9.2f}" for r in rates) +
              f"{rates[0]['speed_only_ceiling_pct']:9.2f}")
    print(f"Saved summary.csv, exposures.csv, sensitivity.csv, config.json in {args.out}")


if __name__ == "__main__":
    main()
