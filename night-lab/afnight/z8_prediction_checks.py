"""Exploratory checks after the frozen primary analysis. No model selection."""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
from pathlib import Path

if __name__ == "__main__":
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"

import numpy as np

from .z8_prediction_data import FEATURES, N_HISTORY, PLAN, arrays, frozen, read
from .z8_prediction_fit import describe, gains, predict, ranking

EXTRA_SHA = "94c1cc6ef8c20373ec2576177c698932f9909c510f2a8c9834f17fa4a66c5c71"
SUBGROUPS = {"defocus_pair": ["defocus", "abs_defocus"], "abs_only": ["abs_defocus"],
             "signed_only": ["defocus"], "spans_only": ["rel_span", "contrast_span"],
             "travel_only": ["travel", "abs_travel"],
             "target_only": ["residual", "abs_residual", "target_present"],
             "age_only": ["age", "age_saturated"]}


def variant(x, columns, y, b, g):
    z = x.copy()
    for j in range(N_HISTORY, x.shape[1]):
        if FEATURES[j] not in columns:
            z[:, j] = 0.
    return predict(z, y, b, g, models=("full",))["full"]


def macro_rank(y, p, b):
    values = []
    for key in np.unique(b):
        sel = b == key
        if 0 < y[sel].sum() < sel.sum():
            values.append(ranking(y[sel], p[sel]))
    return dict(mixed_runs=len(values),
                run_ap=float(np.mean([a for a, _ in values])) if values else None,
                run_auc=float(np.mean([r for _, r in values])) if values else None)


def compare(outcome, scenario, y, b, g, results, mask=None):
    mask = np.isfinite(results["history"].p) if mask is None else mask
    ref = results["history"].p[mask]
    y, b, g = y[mask], b[mask], g[mask]
    for name, pred in results.items():
        p = pred.p[mask]
        flag = pred.flag[mask] if pred.flag is not None else None
        yield dict(outcome=outcome, scenario=scenario, model=name,
                   **describe(y, p, b, g, flag), **macro_rank(y, p, b),
                   **{k: v for k, v in gains(y, ref, p, b, g).items() if k not in ("groups", "bursts")})


def checks(edges, outcome):
    x, y, b, g = arrays(edges, outcome)
    results = predict(x, y, b, g)
    yield from compare(outcome, "primary", y, b, g, results)
    first = np.array([r.previous is None for r in edges])
    masks = {"first": first, "later": ~first, "far": b >= "B29", "near20": b <= "B24",
             "matched20": np.array([r.same and r.fps == 20 and r.previous is not None
                                    and 40 <= r.delta_ms <= 60 and r.delta_seq == 5 for r in edges])}
    for name, mask in masks.items():
        yield from compare(outcome, name, y, b, g, results, mask)
    parts = {"history": results["history"]}
    for name, columns in SUBGROUPS.items():
        parts[name] = variant(x, columns, y, b, g)
    yield from compare(outcome, "components", y, b, g, parts)
    no_score = x.copy()
    no_score[:, [FEATURES.index(k) for k in ("score", "log_ratio", "abs_ratio")]] = 0.
    for how in ("group", "forward"):
        yield from compare(outcome, "no_score_"+how, y, b, g, predict(no_score, y, b, g, how))
    triples = [r for r in edges if r.previous is not None]
    x, y, b, g = arrays(triples, outcome)
    now = predict(x, y, b, g)
    prev = arrays(triples, outcome, delay=True)[0]
    stale = x.copy()
    stale[:, N_HISTORY:] = prev[:, N_HISTORY:]
    for key, pred in predict(stale, y, b, g, models=("phase", "drive", "full")).items():
        now[key+"_lag"] = pred
    yield from compare(outcome, "mixed_time", y, b, g, now)


def main(argv=None):
    cli = argparse.ArgumentParser(description="探索性追加检查，分解相位与驱动变量、趟内排序和一步错位。")
    cli.add_argument("--data", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    frozen()
    text = PLAN.with_name("exploratory.json").read_text(encoding="utf-8")
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != EXTRA_SHA:
        cli.error("追加检查记录有变化")
    edges, _ = read(args.data)
    rows = [r for outcome in ("move10", "drop20") for r in checks(edges, outcome)]
    args.out.mkdir(exist_ok=True, parents=True)
    path = args.out/"exploratory.csv"
    if path.is_symlink():
        cli.error("拒绝覆盖符号链接")
    with path.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        for row in rows:
            out.writerow({k: round(v, 9) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
