"""Warm-start sensitivity of one hypothetical controller at matched exposures."""
from __future__ import annotations

import argparse
import hashlib
import json
from math import ceil
from collections import Counter, defaultdict
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from . import transfer_prefix as p

ROOT = p.EXAMPLE.parent / "warmup"
PLAN = "e0fd0397352db704a0b3c5e1234ca6f6134fe62dcc2da1739febcdbb0db1e337"
N = p.N
ANCHOR = 8
PERIOD = F(1, 7)
H = F(1, 16)
PHASES = {"early": F(80, 1000), "minus": PERIOD-F(1, 32),
          "nominal": PERIOD, "plus": PERIOD+F(1, 32)}
WARM = (0, 2, 4, 8)
# A separate counterfactual with exact restart and three old noisy observations.
RETAIN = "history"
MODES = (*WARM, RETAIN)
ARMS = ("sec28", "lead28", "sec56", "lead56")
PAIRS = ("cross", "same", "own")
CASES = [(key, mode) for key in PHASES for mode in WARM] + [("nominal", RETAIN)]
TIMES = tuple(ANCHOR*H + first + j*PERIOD for first in PHASES.values() for j in range(3))
NEEDED = 1 + ceil(max(TIMES)/H)
TIME_MATRIX = np.array(list(map(float, TIMES))).reshape(len(PHASES), 3)
PHASE_INDEX = np.array([list(PHASES).index(key) for key, mode in CASES])
COLD = np.array([CASES.index((key, 0)) for key, mode in CASES])
SCORES = (*ARMS, *(name+"_in" for name in ARMS))
SIGNS = tuple(a+"_"+b for a in PAIRS for b in ("wins", "ties", "losses"))
KEYS = ("phase", "mode", "k")
NUMERIC = ("segments", "missing", "shots", "visible", *SCORES, *SIGNS)
FIELDS = ("run", *KEYS, *NUMERIC)


def check_plan():
    text = (ROOT/"plan.md").read_text("utf8")
    p.require(hashlib.sha256(text.encode()).hexdigest() == PLAN, "Plan changed")
    p.require(p.RAW_LIMIT >= NEEDED and N == 64 and p.H == float(H)
              and (p.DELAY, p.TAU, p.ADVANCE) == (.030, .03125, .03125), "Source settings")


def prepare(observations, truth, mode):
    """Shared absolute-index noise; only the starting reading is made exact."""
    start = ANCHOR if mode == RETAIN else ANCHOR-mode
    history = 3 if mode == RETAIN else 0
    p.require(mode in MODES and len(observations) == len(truth) >= NEEDED, "Input window")
    # Keep only measurements that can arrive by the last exposure.
    end = 1 + int((max(TIMES)-F(3, 100))/H)
    observed = observations[start-history:end].copy()
    observed[history] = truth[start]
    return start, history, observed


def commands(z, history):
    if history == 0:
        return p.velocities(z)
    # The history-only control holds the exact position until the anchor
    # reading arrives. Then use the retained history without previous motion.
    p.require(history == 3 and np.all(z[history] == z[history, 0]), "Reset")
    x = np.full((4, z.shape[1]), z[history, 0])
    v = np.zeros((len(z)-history, *x.shape))
    d = np.full_like(v, p.H)
    for j in range(len(v)):
        recent = z[j:j+4]
        lead = p.WEIGHTS[4] @ recent
        sec = recent[3] + (recent[3]-recent[2])*(1+p.DELAY/p.H)
        goal = np.maximum(0., np.stack([sec, lead, sec, lead]))
        dx = np.clip(goal-x, -p.CAP*p.H, p.CAP*p.H)
        v[j, ::2] = np.sign(dx[::2])*p.CAP[::2]
        d[j, ::2] = np.abs(dx[::2])/p.CAP[::2]
        v[j, 1::2] = dx[1::2]/p.H
        x += dx
    return v, d


def response(observed, truth, mode, times):
    """Time arguments are seconds from the first valid gated sample."""
    start, retained, z = prepare(observed, truth, mode)
    v, duration = commands(z, retained)
    p.require(np.min(times) >= start*p.H and np.max(times) <= float(max(TIMES)), "Exposure window")
    arrival = p.DELAY + (start+np.arange(len(v)))*p.H
    age = (np.asarray(times).reshape(-1, 1) - arrival[None, :])[:, :, None, None]
    # The unit-ramp response is identically zero for every unarrived pulse.
    result = z[retained, 0] + ((p.unit_ramp(age)-p.unit_ramp(age-duration))*v).sum(axis=1)
    p.require(np.isfinite(result).all() and result.min() >= 0, "Invalid state")
    return result


def labels(xy):
    """Exact interpolation, with the horizontal boundary included."""
    depths, visible = [], []
    for t in TIMES:
        value = t/H
        a, b = value.numerator, value.denominator
        j, r = divmod(a, b)
        x, y = xy[j]
        x1, y1 = xy[j+1] if r else xy[j]
        sx, sy = (b-r)*x + r*x1, (b-r)*y + r*y1
        depths.append(float(D(100*b)/sy))
        visible.append(85*abs(sx) <= 18*sy)
    return (np.array(depths).reshape(-1, 3)[PHASE_INDEX],
            np.array(visible).reshape(-1, 3)[PHASE_INDEX])


def evaluate(xy, run_index, ordinal):
    if len(xy) < NEEDED:
        return None
    xy = xy[:NEEDED]
    q = np.array([float(D(100)/y) for _, y in xy])
    z = p.observations(xy, run_index, ordinal)
    paths = np.empty((len(CASES), 3, 4, N))
    for mode in MODES:
        ix = [i for i, (_, w) in enumerate(CASES) if w == mode]
        times = TIME_MATRIX[PHASE_INDEX[ix]]
        positions = response(z, q, mode, times).reshape(len(ix), 3, 4, N)
        p.require(np.all(abs(np.diff(positions, axis=1))*7 <= p.CAP + 1e-11), "Speed")
        paths[ix] = positions
    p.require(np.all(paths[0, 0] == q[ANCHOR]), "Early exposure moved before second read")
    ref, mask = labels(xy)
    sensor = 1/(1/85-paths/1000)
    scene = 1/(1/85-ref[:, :, None, None]/1000)
    blur = (1000*85/1.8)*abs(sensor/scene - 1)
    p.require(np.min(abs(blur-12)) > 1e-9, "Inspect threshold")
    hits = (blur <= 12).sum(axis=-1)
    # Each cell contains [eligible exposures, visible exposures, four all-frame
    # hits and four visible hits]. Preserve paired signs before summing tracks.
    values = np.zeros((len(CASES), 3, 10), dtype=np.int64)
    values[:, :, 0] = 1
    values[:, :, 1] = mask
    values[:, :, 2:6] = hits
    values[:, :, 6:10] = hits*mask[:, :, None]
    return values.cumsum(axis=1)[:, [0, 2]]


def summarize_run(name, data, eligible):
    p.require(len(data) > 0 and len(data) <= eligible, "Empty or overfull run")
    values = np.stack(data)
    totals = values.sum(axis=0)
    for i, (phase, mode) in enumerate(CASES):
        for j, k in enumerate((1, 3)):
            arms = values[:, i, j, 2:6]
            comparisons = (arms[:, 2], arms[:, 3], values[:, COLD[i], j, 3])
            signs = [n for target in comparisons for n in p.count_sign(arms[:, 1]-target)]
            numbers = (len(data), eligible-len(data), *map(int, totals[i, j]), *signs)
            yield dict(run=name, phase=phase, mode=str(mode), k=k,
                       **dict(zip(NUMERIC, numbers, strict=True)))


def replay(source):
    metadata = source/p.META if (source/p.META).is_file() else source/"metadata.json"
    items = json.loads(p.checked(metadata, p.META_HASH))["experiment"]["run"]
    archive = source/p.ZIP
    p.checked(archive, p.ZIP_HASH)
    manifest = {r["run"]: r for r in p.read_csv(p.TRANSFER/"manifest.csv")}
    coverage = {r["run"]: r for r in p.read_csv(p.TRANSFER/"coverage.csv")}
    rows = []
    with ZipFile(archive) as z:
        for index, item in enumerate(items):
            name = item["run_name"]
            if name in p.USED or manifest[name]["use"] == "unavailable":
                continue
            raw = z.read(name+".txt")
            p.require(hashlib.sha256(raw).hexdigest() == manifest[name]["member_sha256"], "Member")
            tracks = defaultdict(list)
            for line in raw.decode("ascii").splitlines():
                ident, frame, x, y, _ = line.split()
                tracks[int(ident)].append((int(frame), D(x), D(y)))
            p.require(len(tracks) == item["number_participants"], "Track count")
            width = item["parameter"]["corridor_width [m]"].removesuffix("m")
            center = D(50)*D(width)
            status = Counter()
            data = []
            for ordinal, ident in enumerate(sorted(tracks)):
                why, xy = p.crop(tracks[ident], center)
                status[why] += 1
                if xy:
                    record = evaluate(xy, index, ordinal)
                    if record is not None:
                        data.append(record)
            p.require(all(int(coverage[name][key]) == value for key, value in status.items()), "Selection")
            rows.extend(summarize_run(name, data, status["ok"]))
    return rows


def archive(directory):
    rows = p.read_csv(directory/"by-run.csv")
    p.require(rows and tuple(rows[0]) == FIELDS, "Unexpected columns")
    return [{k: v if k in ("phase", "mode", "run") else int(v) for k, v in r.items()}
            for r in rows]


def validate(rows):
    coverage = {r["run"]: int(r["ok"]) for r in p.read_csv(p.TRANSFER/"coverage.csv")}
    cases = [(phase, str(m), k) for phase, m in CASES for k in (1, 3)]
    index = {(r["run"], r["phase"], r["mode"], r["k"]): r for r in rows}
    expected = {(name, *case) for name in coverage for case in cases}
    p.require(len(coverage) == 25 and sum(coverage.values()) == 5010, "Runs")
    p.require(set(index) == expected and len(index) == len(rows), "Grid")
    for name in coverage:
        included = index[name, "early", "0", 1]["segments"]
        for phase, mode, k in cases:
            row = index[name, phase, mode, k]
            cold = index[name, phase, "0", k]
            p.require(min(row[a] for a in NUMERIC) >= 0, "Negative count")
            p.require(0 < row["segments"] == included == coverage[name]-row["missing"], "Paired segments")
            p.require(row["visible"] == cold["visible"] <= row["shots"] == k*included, "Masks")
            for a in ARMS:
                full, visible = row[a], row[a+"_in"]
                p.require(visible <= N*row["visible"] and
                          0 <= full-visible <= N*(row["shots"]-row["visible"]), "Counts")
                if k == 3:
                    start = index[name, phase, mode, 1]
                    frames = row["visible"] - start["visible"]
                    more = visible - start[a+"_in"]
                    p.require(0 <= more <= N*frames and
                              0 <= full-start[a]-more <= N*(2*included-frames), "Later hits")
            for pair, target in zip(PAIRS, (row["sec56"], row["lead56"], cold["lead28"]), strict=True):
                w, t, l = (row[pair+"_"+a] for a in ("wins", "ties", "losses"))
                p.require(w+t+l == included and w-l*N*k <= row["lead28"]-target <= w*N*k-l, "Signs")
            if mode == "0":
                p.require(row["own_ties"] == included, "Identity comparison")
            if (phase, mode, k) == ("early", "0", 1):
                p.require(len({row[a] for a in ARMS}) == len({row[a+"_in"] for a in ARMS}) == 1 and
                          all(row[a+"_ties"] == included for a in PAIRS), "Early negative control")
    return index, list(coverage)


def pp(diff, frames):
    return round(100*int(diff)/(N*frames), 8) if frames else ""


def summarize(rows):
    index, names = validate(rows)
    totals = []
    for phase, w in CASES:
        for k in (1, 3):
            group = [index[name, phase, str(w), k] for name in names]
            cold = [index[name, phase, "0", k] for name in names]
            result = dict(phase=phase, mode=str(w), k=k,
                          **{a: sum(r[a] for r in group) for a in NUMERIC})
            for a in ARMS:
                result[a+"_pct"] = pp(result[a], result["shots"])
            for label, ref, a in (("cross", group, "sec56"), ("same", group, "lead56"),
                                  ("own", cold, "lead28")):
                diff = np.array([r["lead28"]-b[a] for r, b in zip(group, ref, strict=True)])
                selected = result["lead28_in"] - sum(r[a+"_in"] for r in ref)
                result[label+"_pp"] = pp(diff.sum(), result["shots"])
                result[label+"_in_pp"] = pp(selected, result["visible"])
                for sign, n in zip(("up", "ties", "down"), p.count_sign(diff), strict=True):
                    result[label+"_runs_"+sign] = n
            result["baseline_pp"] = pp(result["sec28"]-result["sec56"], result["shots"])
            totals.append(result)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Local Hermes metadata and trajectory ZIP")
    parser.add_argument("--out", type=Path, help="New directory for the recomputed aggregate tables")
    args = parser.parse_args()
    if args.out and not args.source:
        parser.error("--out requires --source")
    check_plan()
    rows = replay(args.source) if args.source else archive(ROOT)
    totals = summarize(rows)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        p.as_csv(args.out/"by-run.csv", rows)
        p.as_csv(args.out/"summary.csv", totals)
    if args.source:
        p.require(rows == archive(ROOT), "Replay differs from archived counts")
    saved = p.read_csv(ROOT/"summary.csv")
    p.require([{k: str(v) for k, v in r.items()} for r in totals] == saved, "Different summary")
    print("Verified", len(rows), "run rows and", len(totals), "summaries",
          "from local inputs" if args.source else "from aggregate tables")


if __name__ == "__main__":
    main()

