"""Replay fixed, anonymised open-corridor tracks through the reachability model."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from fractions import Fraction as F
from hashlib import sha256
from itertools import pairwise, product
import json
from math import lcm, sqrt
from pathlib import Path
from zipfile import ZipFile

from . import reachable as r
from .reachable_check import dp

ROOT = Path(__file__).resolve().parents[1] / "examples/reachable-data"
PLAN_HASH = "d7b64d780c641351e80b12b3bfdf120c5b3eb42b05b2e24e67844949755c8fe0"
HASHES = {
    "uo-060-180-180": "4bb081eb4c7f035b638c6223b45a7836eb5f4a3db8cdd80c11f037ac5743c698",
    "uo-180-180-180": "e2e00a6c1698bc09066c600a1828a6637d09eaa00353936a2f1451252beaa24b",
    "uo-180-180-095": "e93b333c268facda336612704100cd903fbeb36b01d11396110521ca734d77e2",
}
ARCHIVE = "2009unidirectional_open_trajectories_txt.zip"
META = "2009unidirectional_open_metadata.json"
HZ = 14000  # common integer clock, ticks per second
HZ_IN = 16
STEP = HZ // HZ_IN
CAP = F("0.28")
CAM_X, CAM_Y = F("0.90"), F("-2.50")
GATE = F("1.5")
FIELDS = ("motion", "fps", "mm", "aperture", "lag_ms")
METRICS = ("shots", "inside_x", "maximum", "prefix", "hold", "secant")


def plan():
    text = (ROOT / "plan.json").read_text(encoding="utf8")
    if sha256(text.encode()).hexdigest() != PLAN_HASH:
        raise ValueError("Frozen plan changed")
    return json.loads(text)


def source(directory, run):
    name = run + ".txt"
    if (directory / name).is_file():
        data = (directory / name).read_bytes()
    else:
        with ZipFile(directory / ARCHIVE) as z:
            if z.namelist().count(name) != 1 or z.getinfo(name).file_size > 3_000_000:
                raise ValueError("Unexpected ZIP member")
            data = z.read(name)
    if sha256(data).hexdigest() != HASHES[run]:
        raise ValueError("Wrong input hash: " + name)
    return data


def parse(data):
    tracks = defaultdict(list)
    for line in data.decode("ascii").splitlines():
        ident, frame, x, y, _ = line.split()
        tracks[int(ident)].append((int(frame), F(x)/100, F(y)/100))
    return {i: sorted(v) for i, v in tracks.items()}


def sample(ids):
    ids = sorted(ids)
    if len(ids) < 12:
        raise ValueError("Not enough tracks")
    return [ids[(2*j+1)*len(ids)//24] for j in range(12)]


def jump2(a, b):
    return (a[1]-b[1])**2 + (a[2]-b[2])**2


def inspect(run, tracks, declared):
    duplicates = gaps = jumps = 0
    worst = 0
    for track in tracks.values():
        for a, b in pairwise(track):
            dt = b[0]-a[0]
            duplicates += dt == 0
            gaps += dt > 1
            if dt == 1:
                step2 = jump2(a, b)
                jumps += step2 > F(1, 16)
                worst = max(worst, step2)
    return dict(run=run, rows=sum(map(len, tracks.values())), ids=len(tracks),
                participants=declared, duplicates=duplicates, gaps=gaps,
                jumps_over_25cm=jumps, max_step_m=round(sqrt(worst), 6),
                member_sha256=HASHES[run])


def crop(track):
    """Use raw crossing times. Do not bridge gaps or interpolate the start."""
    start = next((i for i, (a, b) in enumerate(pairwise(track), 1)
                  if a[2] > GATE >= b[2]), None)
    if start is None:
        return "no_entry", []
    stop = next((i for i in range(start, len(track)) if track[i][2] <= -GATE), None)
    if stop is None:
        return "no_exit", []
    checked = track[start-1:stop+1]
    if any(b[0] != a[0]+1 for a, b in pairwise(checked)):
        return "gap_or_duplicate", []
    if any(jump2(a, b) > F(1, 16) for a, b in pairwise(checked)):
        return "jump", []
    if not 8 <= stop-start-1 <= 320:
        return "duration", []
    return "ok", [(x-CAM_X, y-CAM_Y) for _, x, y in track[start:stop]]


def lerp(a, b, weight):
    return tuple(x+(y-x)*weight for x, y in zip(a, b, strict=True))


def chord(points):
    return [lerp(points[0], points[-1], F(i, len(points)-1)) for i in range(len(points))]


def label(points, t):
    j, delta = divmod(t, STEP)
    return lerp(points[j], points[j+1], F(delta, STEP)) if delta else points[j]


def control(points, times, lag, forecast):
    """Use only measured depths whose delayed read has arrived."""
    active = position = 1 / points[0][1]
    previous = None
    last = 0
    j = 0
    for t in times:
        while j*STEP + lag <= t:
            now = j*STEP + lag
            position = r.advance(position, active, CAP*(now-last)/HZ)
            q = 1 / points[j][1]
            active = q
            if forecast and previous is not None:
                active = max(F(0), q+(q-previous)*F(lag+STEP, STEP))
            previous = q
            last = now
            j += 1
        yield r.advance(position, active, CAP*(t-last)/HZ)


def score(points, fps, mm, aperture, lag_ms):
    lag = lag_ms*(HZ//1000)
    times = range(HZ//fps, (len(points)-1)*STEP+1, HZ//fps)
    xy = [label(points, t) for t in times]
    bounds = [r.window(mm, aperture, 12, 1/d) for _, d in xy]
    q0 = 1 / points[0][1]
    den = lcm(HZ*100, q0.denominator, *(v.denominator for pair in bounds for v in pair))
    start, rate = int(q0*den), int(CAP*den/HZ)
    nodes = [r.Point("A", max(0, t-lag), int(lo*den), int(hi*den))
             for t, (lo, hi) in zip(times, bounds, strict=True)]
    end = nodes[-1].t
    cert = r.solve(nodes, start, end, rate)
    r.verify(nodes, start, end, rate, cert)
    first, _, _ = r.prefix(nodes, start, den, rate)  # only indices, not 7000 Hz speed
    k = first[1]-1 if first else len(nodes)
    if dp(nodes, start, rate) != (len(cert["selected"]), k):
        raise ValueError("Interval DP disagrees with certificate or prefix")
    return dict(shots=len(nodes), inside_x=sum(abs(x)*mm <= 18*d for x, d in xy),
                maximum=len(cert["selected"]), prefix=k,
                hold=r.count(control(points, times, lag, False), nodes, den),
                secant=r.count(control(points, times, lag, True), nodes, den))


def settings(p):
    return product(p["conditions"], p["fps"], p["focal_mm"], p["apertures"], p["lag_ms"])


def summary(records):
    groups = defaultdict(list)
    for rec in records:
        for run in (rec["run"], "pooled"):
            groups[run, *(rec[k] for k in FIELDS)].append(rec)
    rows = []
    for key, group in groups.items():
        totals = {k: sum(g[k] for g in group) for k in METRICS}
        rows.append(dict(zip(("run", *FIELDS), key), segments=len(group), **totals,
                         wins=sum(g["secant"] > g["hold"] for g in group),
                         ties=sum(g["secant"] == g["hold"] for g in group),
                         losses=sum(g["secant"] < g["hold"] for g in group)))
    return rows


def replay(directory, out):
    p = plan()
    path = directory / META
    data = (path if path.exists() else directory / "metadata.json").read_bytes()
    if sha256(data).hexdigest() != p["metadata_sha256"]:
        raise ValueError("Wrong metadata hash")
    meta = {r["run_name"]: r["number_participants"]
            for r in json.loads(data)["experiment"]["run"]}
    audit, samples, records = [], [], []
    for run in p["runs"]:
        tracks = parse(source(directory, run))
        audit.append(inspect(run, tracks, meta[run]))
        for slot, ident in enumerate(sample(tracks), 1):
            reason, xy = crop(tracks[ident])
            entry = dict(run=run, slot=slot)
            samples.append(dict(**entry, status=reason, samples=len(xy),
                                positive_dy=sum(a[1] < b[1] for a, b in pairwise(xy))))
            if not xy:
                continue
            paths = {"measured": xy, "chord": chord(xy)}
            for setting in settings(p):
                result = score(paths[setting[0]], *setting[1:])
                records.append(dict(**entry, **dict(zip(FIELDS, setting)), **result))
    out.mkdir(parents=True, exist_ok=False)
    r.save(out/"audit.csv", audit)
    r.save(out/"segments.csv", samples)
    r.save(out/"records.csv", records)
    r.save(out/"summary.csv", summary(records))
    return check(out)


def read(path, integers):
    with path.open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            for key in integers:
                row[key] = int(row[key])
            yield row


def check(root):
    """Verify the public accounting, not the source or optimality proofs."""
    p = plan()
    audit = list(read(root/"audit.csv", ("ids", "rows")))
    if [a["run"] for a in audit] != p["runs"] or any(
        a["ids"] < 12 or a["rows"] < a["ids"] or a["member_sha256"] != HASHES[a["run"]]
        for a in audit
    ):
        raise ValueError("Source inventory mismatch")
    segments = read(root/"segments.csv", ("slot", "samples", "positive_dy"))
    records = list(read(root/"records.csv", ("slot", "fps", "mm", "lag_ms", *METRICS)))
    it = iter(records)
    for (run, slot), s in zip(product(p["runs"], range(1, 13)), segments, strict=True):
        n = s["samples"]
        if (s["run"], s["slot"]) != (run, slot) or not 0 <= s["positive_dy"] <= max(0, n-1):
            raise ValueError("Bad segment")
        if s["status"] != "ok":
            if n or s["status"] not in {"no_entry", "no_exit", "jump", "gap_or_duplicate", "duration"}:
                raise ValueError("Bad exclusion")
            continue
        if not 9 <= n <= 321:
            raise ValueError("Duration outside plan")
        for setting in settings(p):
            rec = next(it, None)
            if rec is None or (rec["run"], rec["slot"], *(rec[k] for k in FIELDS)) != (run, slot, *setting):
                raise ValueError("Incomplete or mixed records")
            if (rec["shots"] != (n-1)*rec["fps"]//HZ_IN or
                not 0 <= rec["inside_x"] <= rec["shots"] or
                not 0 <= rec["maximum"] <= rec["shots"] or
                any(not 0 <= rec[k] <= rec["maximum"] for k in ("prefix", "hold", "secant"))):
                raise ValueError("Infeasible counts")
    stored = list(read(root/"summary.csv", ("fps", "mm", "lag_ms", "segments", *METRICS,
                                              "wins", "ties", "losses")))
    if next(it, None) is not None or summary(records) != stored:
        raise ValueError("Summary mismatch")
    return len(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--data", type=Path, help="directory with JSON and TXT or numeric ZIP")
    group.add_argument("--verify", nargs="?", const=ROOT, type=Path, help="check derived tables")
    parser.add_argument("--out", type=Path, help="new directory for all four CSVs")
    args = parser.parse_args()
    if bool(args.data) != bool(args.out):
        parser.error("Use --data with --out, or --verify alone")
    print("Checked records:", check(args.verify) if args.verify else replay(args.data, args.out))


if __name__ == "__main__":
    main()
