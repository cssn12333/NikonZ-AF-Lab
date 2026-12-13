"""Offline, burst-blocked next-index forecasts in the Z8 Birds 500 PF cohort."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
import os
from pathlib import Path

if __name__ == "__main__":
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"

import numpy as np
import scipy

from .z8_prediction_data import arrays, frozen, read
from .z8_prediction_fit import describe, gains, predict, shifted

PAIRS = (("rate", "history"), ("history", "phase"), ("history", "drive"),
         ("history", "full"), ("phase", "full"), ("drive", "full"))
BINS = (0., .05, .10, .20, .40, .60, .80, 1.)


def add_metrics(table, tag, y, burst, group, results, mask):
    for model, pred in results.items():
        flag = None if pred.flag is None else pred.flag[mask]
        table.append(dict(**tag, model=model, **describe(
            y[mask], pred.p[mask], burst[mask], group[mask], flag)))


def calibration(y, predictions):
    for name, pred in predictions.items():
        p = pred.p
        indices = np.searchsorted(BINS[1:-1], p, side="right")
        for i, (a, b) in enumerate(zip(BINS, BINS[1:])):
            sel = indices == i
            yield dict(model=name, low=a, high=b, n=int(sel.sum()), events=int(y[sel].sum()),
                       predicted=float(p[sel].mean()) if sel.any() else None,
                       observed=float(y[sel].mean()) if sel.any() else None)


def stratify(tables, outcome, edges, y, burst, group, results):
    for cell in calibration(y, results):
        tables["calibration"].append(dict(outcome=outcome, **cell))
    for unit, keys in (("burst", burst), ("group", group)):
        for key in np.unique(keys):
            mask = keys == key
            tag = dict(outcome=outcome, unit=unit, name=key, group=group[mask][0])
            add_metrics(tables["units"], tag, y, burst, group, results, mask)
    masks = {"same": np.array([r.same for r in edges]),
             "other": np.array([not r.same for r in edges])}
    for fps in (10, 20, 60):
        masks[f"fps{fps}"] = np.array([r.fps == fps for r in edges])
    for j in (0, 1):
        masks[f"start_mod2_{j}"] = np.array([r.index % 2 == j for r in edges])
    for name, mask in masks.items():
        add_metrics(tables["slices"], dict(outcome=outcome, subset=name), y, burst, group, results, mask)


def record(tables, edges, outcome, scheme="group", how="group", penalty=10., delay=False):
    x, y, burst, group = arrays(edges, outcome, delay)
    results = predict(x, y, burst, group, how, penalty)
    tag = dict(outcome=outcome, split=scheme, penalty=penalty)
    mask = np.isfinite(results["history"].p)
    add_metrics(tables["metrics"], tag, y, burst, group, results, mask)
    for left, right in PAIRS:
        gain = gains(y[mask], results[left].p[mask], results[right].p[mask], burst[mask], group[mask])
        tables["gains"].append(dict(**tag, left=left, right=right, **gain))
    return x, y, burst, group, results


def controls(tables, outcome, pack, plan):
    x, y, burst, group, results = pack
    rng = np.random.default_rng(plan["seed"])  # identical offsets for both outcomes
    history = np.mean((results["history"].p-y)**2)
    gain = float(history-np.mean((results["full"].p-y)**2))
    values = []
    for i in range(plan["shifts"]):
        z = shifted(x, burst, rng)
        guess = predict(z, y, burst, group, models=("full",))["full"].p
        value = float(history-np.mean((guess-y)**2))
        values.append(value)
        tables["shifts"].append(dict(outcome=outcome, repetition=i+1, gain=value))
    return dict(observed=gain, shifts=len(values), median=float(np.median(values)),
                p95=float(np.quantile(values, .95)), maximum=max(values),
                at_least_observed=sum(v >= gain for v in values))


def assess(tables, outcome, negative):
    compare = {r["split"]: r for r in tables["gains"] if r["outcome"] == outcome and
               r["left"] == "history" and r["right"] == "full"}
    main = compare["group"]
    tests = dict(group_pooled=main["gain"] > 0, group_by_run=main["burst_gain"] > 0,
                 majority_wins=main["burst_wins"] > main["bursts"]/2,
                 burst=compare["burst"]["gain"] > 0, forward=compare["forward"]["gain"] > 0,
                 shift=negative["observed"] > negative["p95"])
    return dict(checks=tests, consistent=all(tests.values()), shift=negative)


def run(data):
    plan = frozen()
    edges, audit = read(data)
    tables = defaultdict(list)
    audit.update(numpy=np.__version__, scipy=scipy.__version__, seed=plan["seed"])
    for fps in (10, 20, 60):
        part = [e for e in edges if e.fps == fps]
        intervals = Counter((e.delta_ms, e.delta_seq) for e in part)
        tables["clock"].extend(dict(nominal_fps=fps, interval_ms=dt, af_seq_step=dseq, n=count)
                               for (dt, dseq), count in sorted(intervals.items()))
    for outcome, others in (("move10", ("move5", "move20")), ("drop20", ("drop15", "drop30"))):
        print(outcome, "· group / burst / family / forward", flush=True)
        pack = record(tables, edges, outcome)
        stratify(tables, outcome, edges, *pack[1:])
        for how in ("burst", "family", "forward"):
            record(tables, edges, outcome, scheme=how, how=how)
        record(tables, [r for r in edges if r.fps == 20], outcome, scheme="only20")
        for penalty in (1., 100.):
            record(tables, edges, outcome, scheme=f"lambda{int(penalty)}", penalty=penalty)
        for other in others:
            record(tables, edges, other, scheme="threshold")
        triples = [r for r in edges if r.previous is not None]
        record(tables, triples, outcome, scheme="triples_now")
        record(tables, triples, outcome, scheme="triples_lag1", delay=True)
        print(outcome, "·", plan["shifts"], "negative-control shifts", flush=True)
        negative = controls(tables, outcome, pack, plan)
        audit[outcome] = assess(tables, outcome, negative)
    return tables, audit


def save(folder, tables, audit):
    folder.mkdir(exist_ok=True, parents=True)
    paths = [folder/(name+".csv") for name in tables] + [folder/"summary.json"]
    if any(p.is_symlink() for p in paths):
        raise ValueError("拒绝覆盖符号链接")
    for name, rows in tables.items():
        with (folder/(name+".csv")).open("w", encoding="utf-8", newline="") as f:
            out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            out.writeheader()
            for row in rows:
                out.writerow({k: round(v, 9) if isinstance(v, float) else v for k, v in row.items()})
    paths[-1].write_text(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                         encoding="utf-8", newline="\n")


def main(argv=None):
    cli = argparse.ArgumentParser(description="离线复核 Z8 下一相邻区间的镜位码和框内梯度，仅按记录索引预测。")
    cli.add_argument("--data", type=Path, required=True, help="固定版本的两份表及清洗清单")
    cli.add_argument("--out", type=Path, required=True, help="写入聚合 CSV 和 summary.json，更新同名输出")
    args = cli.parse_args(argv)
    save(args.out, *run(args.data))


if __name__ == "__main__":
    main()
