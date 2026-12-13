"""Exploratory supplements after the planned comparison, no export of individual depths."""
from __future__ import annotations

import argparse
from collections import defaultdict
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from statistics import median

from . import reachable_data as d
from . import reachable as r


def prefix(lohi, times, start, lag):
    """Independent feasibility check by propagating reachable intervals."""
    lo = hi = start
    last = 0
    for j, ((lower, upper), t) in enumerate(zip(lohi, times, strict=True)):
        now = max(0, t-lag)
        span = d.CAP*(now-last)/d.HZ
        lo, hi = max(lower, lo-span), min(upper, hi+span)
        if hi < lo:
            return j
        last = now
    return len(times)


def detail(points, mm, aperture, lag_ms, rec):
    times = range(d.HZ//7, (len(points)-1)*d.STEP+1, d.HZ//7)
    xy = [d.label(points, t) for t in times]
    bounds = [r.window(mm, aperture, 12, 1/y) for _, y in xy]
    lag = lag_ms*(d.HZ//1000)
    k = prefix(bounds, times, 1/points[0][1], lag)
    if k != rec["prefix"]:
        raise ValueError("Different longest feasible prefix")
    inside = [abs(x)*mm <= 18*y for x, y in xy]
    if sum(inside) != rec["inside_x"]:
        raise ValueError("Different framing")
    vals = dict(n=len(times), end=xy[k-1][1] if k else None, full=k==len(times), inside=sum(inside))
    for forecast, rule in enumerate(("hold", "secant")):
        path = d.control(points, times, lag, forecast)
        hits = [lo <= q <= hi for (lo, hi), q in zip(bounds, path, strict=True)]
        if sum(hits) != rec[rule]:
            raise ValueError("Different hit count")
        vals[rule] = sum(v and h for v, h in zip(inside, hits, strict=True))
    return vals


def extras(directory, root):
    p = d.plan()
    d.check(root)
    records = {(r["run"], r["slot"], r["mm"], r["aperture"], r["lag_ms"]): r
               for r in d.read(root/"records.csv", ("slot", "mm", "lag_ms", "fps", *d.METRICS))
               if r["motion"] == "measured" and r["fps"] == 7}
    grouped = defaultdict(list)
    for run in p["runs"]:
        tracks = d.parse(d.source(directory, run))
        for slot, ident in enumerate(d.sample(tracks), 1):
            _, points = d.crop(tracks[ident])
            if not points:
                continue
            for s in product(p["focal_mm"], p["apertures"], p["lag_ms"]):
                row = detail(points, *s, records[run, slot, *s])
                grouped[run, *s].append(row)
                grouped["pooled", *s].append(row)
    rows = []
    for (run, mm, ap, lag), group in grouped.items():
        last = [g["end"] for g in group if g["end"] is not None]
        totals = {k: sum(g[k] for g in group) for k in ("n", "inside", "hold", "secant")}
        rows.append(dict(run=run, mm=mm, aperture=ap, lag_ms=lag, segments=len(group),
                         nonempty=len(last), complete=sum(g["full"] for g in group),
                         median_end_m=round(float(median(last)), 4) if last else "", **totals))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    outfile = args.results/"exploratory.csv"
    if outfile.exists():
        parser.error("Output exists")
    r.save(outfile, extras(args.data, args.results))
