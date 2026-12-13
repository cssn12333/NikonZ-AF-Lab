"""Post hoc replication. Rebuild from CSV and wall-clock stamps, fit with scikit-learn.

Only this optional audit needs scikit-learn. Never writes per-frame inputs or predictions.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import combinations, groupby, pairwise
import json
import os
from pathlib import Path
import warnings

if __name__ == "__main__":
    for var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[var] = "1"

import numpy as np


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def rebuild(path):
    """Alternative implementation, without invoking any original preparation function."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    chosen = [r for r in rows if (r["lens_model"], r["focus_mode"], r["subject_detect"]) ==
              ("AF-S NIKKOR 500mm f/5.6E PF ED VR", "AF-C", "Birds")]
    require({r["burst_id"] for r in chosen} == {f"B{i:02}" for i in range(6, 31)}, "unexpected cohort")
    require(len(chosen) == 1297, "unexpected frame count")
    epoch = datetime(1970, 1, 1, 8)
    ticks = [int((datetime.strptime(r["timestamp"], "%Y:%m:%d %H:%M:%S.%f") - epoch)
                 // timedelta(milliseconds=1)) for r in chosen]
    require(all(t == Decimal(r["epoch_s"])*1000 and t % 10 == 0
                for t, r in zip(ticks, chosen)), "timestamp precision or offset changed")
    require(all(j > i for i, j in pairwise(ticks)), "time not increasing")
    unavailable = [(r["burst_id"], int(r["frame_in_burst"])) for r in chosen
                   if not r["hw_lens_enc"] or not r["box_tenengrad"]]
    require(unavailable == [("B18", i) for i in range(6)], "unexpected missingness")
    audit = dict(rows=len(rows), cohort=len(chosen), missing_start=unavailable,
                 clock_offset_s=28800, time_grid_ms=10)
    phase_cols = ("pdaf_final_def", "pdaf_rel_span", "pdaf_contrast_span")
    box_cols = ("af_x", "af_y", "box_w", "box_h")
    audit["clock_by_fps"] = {}
    data = []
    for key, block in groupby(zip(chosen, ticks), lambda t: t[0]["burst_id"]):
        all_rows = list(block)
        require(all(int(b["shutter_count"])-int(a["shutter_count"]) == 1
                    for (a, _), (b, _) in pairwise(all_rows)), "gap")
        # The only six missing observations were confirmed to form a leading prefix.
        r, times = zip(*all_rows[6 if key == "B18" else 0:])
        fps = min((10, 20, 60), key=lambda q: abs(q-1000*(len(r)-1)/(times[-1]-times[0])))
        count = audit["clock_by_fps"].setdefault(str(fps), Counter())
        z = np.array([int(v["hw_lens_enc"]) for v in r])
        strength = [Decimal(v["box_tenengrad"]) for v in r]
        for i, (a, b) in enumerate(pairwise(r)):
            require(a["pdaf_defocus"] == a["pdaf_final_def"] and a["e7at_ver"] == "0x03",
                    "unexpected phase or E7AT version")
            prior = z[max(0, i-3):i]
            steps = np.diff(z[max(0, i-3):i+1])
            delta = steps[-1] if i else 0
            ratio = np.log(float(strength[i]/strength[i-1])) if i else 0.
            history = [int(i == 0), np.log1p(times[i]-times[i-1]) if i else 0,
                       np.sign(delta)*np.log1p(abs(delta)),
                       np.log1p(abs(delta)), np.log1p(np.abs(steps).mean()) if i else 0,
                       0., np.log(float(strength[i])), ratio, abs(ratio),
                       np.mean([np.log(int(a[k])) for k in box_cols[2:]]),
                       int(i > 0 and any(a[k] != r[i-1][k] for k in box_cols))]
            if i:
                d = z[i]-np.median(prior)
                history[5] = np.sign(d)*np.log1p(abs(d))
            phase, rel, contrast = [int(a[k]) for k in phase_cols]
            since = z[i]-int(a["lens_pos_at_drive"])
            residual = int(a["drive_target_pos"] or z[i])-z[i]
            age = int(a["drive_age_ms"])
            def dual(d):
                value = np.log1p(abs(d))
                return [np.sign(d)*value, value]
            extras = [*dual(phase), np.log1p(rel), np.log1p(contrast), *dual(since), *dual(residual),
                      int(bool(a["drive_target_pos"])), np.log1p(min(age, 200)), int(age == 65535)]
            same = all(a[k] == b[k] for k in phase_cols)
            count["pairs"] += 1
            count["repeat_phase_triple"] += int(same)
            count["repeat_phase_and_code"] += int(same and z[i] == z[i+1])
            count["age_above_cap_t"] += int(age > 200)
            count["travel_disagreement_t"] += int(since != int(a["travel_since_drive"]))
            data.append((key, int(a["frame_in_burst"]), a["group_id"], history+extras,
                         int(abs(z[i+1]-z[i]) >= 10), int(strength[i+1] <= strength[i]/2)))
    return data, audit


def independent(x, y, b, g, how, model):
    """LeaveOneGroupOut, alternative scaler, L-BFGS instead of the primary Newton fit."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import LeaveOneGroupOut
    from sklearn.preprocessing import StandardScaler

    folds = (LeaveOneGroupOut().split(x, y, g) if how == "group" else
             [(np.flatnonzero(b < "B19"), np.flatnonzero(b >= "B19"))])
    cols = dict(history=np.s_[:11], phase=np.s_[:15], drive=np.r_[0:11, 15:22], full=np.s_[:])
    p = np.full(len(y), np.nan)
    flags = np.zeros(len(y), bool)
    for tr, te in folds:
        require(not set(b[tr]).intersection(b[te]), "leaked run")
        if model == "rate":
            p[te] = (sum(y[tr])+.5)/(len(tr)+1)
            continue
        z = x[:, cols[model]]
        ok = np.ptp(z[tr], axis=0) != 0
        scaled = StandardScaler().fit(z[tr][:, ok]).transform(z[:, ok]).clip(-4, 4)
        fit = LogisticRegression(C=.1, solver="lbfgs", tol=1e-11, max_iter=2000)
        fit.fit(scaled[tr], y[tr])
        prob = fit.predict_proba(scaled)[:, 1]
        p[te] = prob[te]
        flags[te] = prob[te] >= np.percentile(prob[tr], 80)
    return p, flags


def deleted_pairs(y, probs, x, b, g):
    """Worst pair is chosen AFTER inspecting the predictions. Descriptive only."""
    errors = (probs["history"]-y)**2 - (probs["full"]-y)**2
    pairs = [(float(errors[~np.isin(b, both)].mean()), both)
             for both in combinations(sorted(set(b.tolist())), 2)]
    low, worst = min(pairs)
    keep = ~np.isin(b, worst)
    losses = {}
    for model in ("history", "phase", "full"):
        p, _ = independent(x[keep], y[keep], b[keep], g[keep], "group", model)
        losses[model] = float(np.mean((p-y[keep])**2))
    return dict(n_pairs=len(pairs), low=low, high=max(pairs)[0], omitted_for_low=worst,
                kept_n=int(keep.sum()), kept_events=int(y[keep].sum()), refit_brier=losses,
                refit_gain=losses["history"]-losses["full"])


def audit(data, results):
    import sklearn
    from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
    from sklearn.exceptions import ConvergenceWarning
    from . import z8_prediction_data as original
    from .z8_prediction_fit import predict

    original.frozen()
    edges, _ = original.read(data)  # includes all three SHA-256 checks
    rebuilt, stat = rebuild(data/"frames_cleaned.csv")
    require([(r.burst, r.index, r.group) for r in edges] == [r[:3] for r in rebuilt], "keys differ")
    x = np.array([r[3] for r in rebuilt])
    b, g = [np.array([r[k] for r in rebuilt]) for k in (0, 2)]
    np.testing.assert_allclose(x, [r.x for r in edges], rtol=0, atol=1e-12)
    stat.update(sklearn=sklearn.__version__, features_checked=int(x.size), post_hoc=True)
    with (results/"metrics.csv").open(encoding="utf-8-sig", newline="") as f:
        published = {(r["outcome"], r["split"], r["model"]): r for r in csv.DictReader(f)}
    checks = []
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        for k, outcome in enumerate(("move10", "drop20"), 4):
            y = np.array([r[k] for r in rebuilt])
            np.testing.assert_array_equal(y, [r.event(outcome) for r in edges])
            for how in ("group", "forward"):
                primary = predict(np.array([r.x for r in edges]), y.astype(float), b, g, how)
                probs = {}
                for name, baseline in primary.items():
                    p, flag = independent(x, y, b, g, how, name)
                    probs[name] = p
                    sel = np.isfinite(p)
                    np.testing.assert_array_equal(sel, np.isfinite(baseline.p))
                    err = float(np.max(np.abs(p[sel]-baseline.p[sel])))
                    require(err < 1e-5, "model probability discrepancy")
                    if baseline.flag is not None:
                        np.testing.assert_array_equal(flag, baseline.flag)
                    a, pred = y[sel], p[sel]
                    loss = dict(brier=brier_score_loss(a, pred), logloss=log_loss(a, pred),
                                ap=average_precision_score(a, pred), auroc=roc_auc_score(a, pred))
                    record = published[outcome, how, name]
                    require(int(record["n"]) == len(a) and int(record["events"]) == a.sum(), "bad n")
                    diff = max(abs(float(v)-float(record[m])) for m, v in loss.items())
                    require(diff < 1e-6, "summary metrics differ")
                    checks.append(dict(outcome=outcome, split=how, model=name, n=len(a),
                                       max_probability_delta=err, max_metric_delta=diff))
                if how == "group":
                    stat[outcome+"_delete_two"] = deleted_pairs(y, probs, x, b, g)
    stat.update(comparisons=checks, max_abs_probability_delta=max(r["max_probability_delta"] for r in checks),
                max_abs_metric_delta=max(r["max_metric_delta"] for r in checks))
    return stat


def main():
    cli = argparse.ArgumentParser(description="固定版 Z8 表的事后独立对照，验证主划分和顺序留出。")
    cli.add_argument("--data", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True, help="已含 metrics.csv 的结果目录")
    args = cli.parse_args()
    report = audit(args.data, args.out)
    target = args.out/"audit.json"
    if target.is_symlink():
        cli.error("拒绝覆盖符号链接")
    target.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
