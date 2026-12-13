"""Frozen 16 Hz cross-collection check with the BaSiGo ordinary TXT archive."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal as D
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from . import transfer_prefix as p

ROOT = p.EXAMPLE.parent/"transfer-site"
PLAN_HASH = "9e80dcd7a55b7e2846a2f65211762d359a61b76ed4e2fe7731540c600dac3393"
HELPER_HASH = "a5f716ee88c9466bf054555a4e6de85a046fcdf4215be37b6224105ae55e639a"
META = "2013unidirectional_metadata.json"
ARCHIVE = "2013unidirectional_trajectories_txt.zip"
META_HASH = "2c1635c73225f8bb36291adeefd4db5831f64c2ced7da5793c266acf0ec3d2c2"
ZIP_HASH = "53832a705358110eb3abe1acd99b7d1b252baced0c0ec6a8ccdad36aa544b787"
RUNS = (3, 4, 5, 6, 7)
CODES = ("ok", "no_entry", "no_exit", "gap_or_duplicate", "jump", "duration", "geometry")
SCOPES = ("first", "first3", "all")
NOISE = ("iid", "ar85")
ARMS = ("sec28", "lead28", "sec56", "lead56")
SIGNS = ("wins", "ties", "losses")
HITS = ARMS+tuple(k+"_in" for k in ARMS)
TOTALS = ("segments", "shots", "visible", *HITS, *SIGNS)
DRAW = p.N
require = p.require


def text_hash(file):
    return hashlib.sha256(file.read_text("utf8").encode()).hexdigest()


def check_plan():
    require(text_hash(ROOT/"plan.md") == PLAN_HASH and text_hash(Path(p.__file__)) == HELPER_HASH,
            "Unexpected protocol or controller")
    require((DRAW, p.H, p.DELAY, p.ADVANCE, p.TAU) == (64, 1/16, .03, .03125, .03125)
            and p.CAP.ravel().tolist() == [.28, .28, .56, .56], "Controller settings")


def select(n):
    size = min(n, 80)
    return [((2*j+1)*n)//(2*size) for j in range(size)]


def parse(raw, direction):
    """Normalize coordinates to transverse offset and longitudinal gate coordinate, cm."""
    require(direction in (-1, 1), "Travel direction")
    tracks = defaultdict(list)
    labels = set()
    for line in raw.splitlines():
        if not line.strip():
            continue
        if line.startswith(b"#"):
            labels.add(b" ".join(line.split()))
            continue
        key, frame, x, y, _ = line.split()
        u, v = D(x.decode("ascii")), D(y.decode("ascii"))
        require(u.is_finite() and v.is_finite(), "Non-finite coordinates")
        tracks[int(key)].append((int(frame), v*100-250, -direction*u*100))
    require(b"# framerate: 16 fps" in labels and b"# id frame x/m y/m z/m" in labels,
            "Expected the ordinary 16 Hz metre file")
    require(tracks, "Empty run")
    return [sorted(tracks[k]) for k in sorted(tracks)]


def geometry(tracks):
    """Check the documented axis using whole-run geometry, before selecting segments."""
    n = inside = aligned = reversed_count = 0
    low = high = None
    for track in tracks:
        first = 0
        for _, offset, g in track:
            if abs(g) <= 150:
                n += 1
                inside += abs(offset) <= 275
                low = offset if low is None else min(low, offset)
                high = offset if high is None else max(high, offset)
            side = int(g > 150)-int(g < -150)
            if side and not first:
                first = side
            elif side and first == -side:
                aligned += int(first == 1)
                reversed_count += int(first == -1)
                first = 2  # Only the first complete crossing determines orientation.
    span = (high-low)/100 if n else D(0)
    confirmed = (n > 0 and inside*100 >= 95*n and span >= 2 and aligned > 0
                 and 5*aligned >= 4*(aligned+reversed_count))
    return dict(central_points=n, lateral_ok=inside, lateral_span_m=str(span),
                forward=aligned, reverse=reversed_count, verified=int(confirmed))


def crop(rows):
    enter = next((j for j in range(1, len(rows)) if rows[j-1][2] > 150 >= rows[j][2]), None)
    if enter is None:
        return "no_entry", []
    leave = next((j for j in range(enter, len(rows)) if rows[j][2] <= -150), None)
    if leave is None:
        return "no_exit", []
    check = rows[enter-1:leave+1]
    if any(b[0] != a[0]+1 for a, b in pairwise(check)):
        return "gap_or_duplicate", []
    if any((a[1]-b[1])**2 + (a[2]-b[2])**2 > 625 for a, b in pairwise(check)):
        return "jump", []
    if not 8 <= leave-enter-1 <= 320:
        return "duration", []
    return "ok", [(offset, g+250) for _, offset, g in rows[enter:leave]]


def inventory(source):
    meta = json.loads(p.checked(source/META, META_HASH))["experiment"]
    require(meta["experiment_name"] == "BaSiGo_unidirectional_corridor", "Wrong experiment")
    rows = {r["run_name"]: r for r in meta["run"]}
    archive = source/ARCHIVE
    p.checked(archive, ZIP_HASH)
    with ZipFile(archive) as z:
        require(len(set(z.namelist())) == len(z.namelist()) == 9, "Member count")
        for run in RUNS:
            name = f"uni_corr_500_{run:02}"
            row = rows[name]
            parms = row["parameter"]
            sign = 1 if run in (3, 5, 7) else -1
            require(parms["movement_direction"] == ("left to right" if sign == 1 else "right to left")
                    and parms["corridor width [m]"] == "5", "Source geometry")
            raw = z.read(name+".txt")
            tracks = parse(raw, sign)
            check = geometry(tracks)
            chosen = select(len(tracks))
            cases = []
            reasons = Counter()
            for ordinal in chosen:
                why, xy = crop(tracks[ordinal]) if check["verified"] else ("geometry", [])
                reasons[why] += 1
                if xy:
                    cases.append((ordinal, xy))
            info = dict(run=run, member_sha256=hashlib.sha256(raw).hexdigest(),
                        direction=sign, declared=row["number_participants"], tracks=len(tracks),
                        chosen=len(chosen), **check, **{k: reasons[k] for k in CODES})
            del tracks
            yield info, cases


def observations(xy, run, ordinal):
    """Two noise cases use the identical sequence of innovations."""
    truth = np.array([float(D(100)/y) for _, y in xy])[:, None]
    rng = np.random.Generator(np.random.PCG64([77103259, 201300+run, ordinal]))
    iid = rng.standard_normal((len(xy), DRAW))
    iid[0] = 0
    ar = iid.copy()
    for j in range(2, len(xy)):
        ar[j] = .85*ar[j-1] + np.sqrt(1-.85**2)*iid[j]
    return np.maximum(0., truth + .0015*np.concatenate([iid, ar], axis=1))


def motion(x, y, velocity, duration, dt):
    """Exact first-order response to a ramp followed by a hold."""
    step = np.minimum(duration, dt)
    command = x + velocity*step
    error = (y-x)*np.exp(-step/p.TAU) + velocity*p.TAU*np.expm1(-step/p.TAU)
    return command, command+error*np.exp(-(dt-step)/p.TAU)


def positions(z):
    """Schedule events on 1/28000 s ticks. No labels or masks are passed."""
    ticks, period, lag, shutter = 28000, 1750, 840, 4000
    v, duration = p.velocities(z)
    x = np.full_like(v[0], z[0, 0])
    y = x.copy()
    next_time = shutter
    limit = (len(z)-1)*period
    shots = []
    for j in range(len(z)):
        t = j*period+lag
        if t > limit:
            break
        if next_time <= min(limit, t+period):
            require(next_time > t, "Exposure order")
            shots.append(motion(x, y, v[j], duration[j], (next_time-t)/ticks)[1])
            next_time += shutter
        if next_time > limit:
            break
        x, y = motion(x, y, v[j], duration[j], p.H)
    path = np.stack(shots)
    require(len(path) == limit//shutter and np.all(np.isfinite(path)) and path.min() >= 0,
            "Invalid controller trace")
    require(np.all(np.abs(np.diff(path, axis=0))*7 <= p.CAP+1e-11), "Speed")
    return path


def check_transfer(xy, run, ordinal, z, path, target, mask):
    """Cross-check every exposure with transfer-v1 using metre-valued rationals."""
    from . import transfer as t

    seq = [(Fraction(x)/100, Fraction(y)/100) for x, y in xy]
    obs = t.measure(seq, 201300+run, ordinal)
    require(np.array_equal(z, obs[:, 1:]), "Noise changed")
    trace = t.lead.positions(obs, 7, 30)
    require(t.lead.POL[::4] == ("secant", "lead4") and t.lead.C["tau_ms"][2] == 31.25,
            "Reference order")
    reference = trace[:, 2, :, ::4, 1:].reshape(path.shape)
    require(np.max(abs(reference-path)) < 1e-12, "Transfer-v1 disagreement")
    points = [t.d.label(seq, j*(t.d.HZ//7)) for j in range(1, len(trace)+1)]
    require(np.array_equal(target, [float(1/y) for _, y in points]) and
            np.array_equal(mask, [abs(x)*85 <= 18*y for x, y in points]), "Truth or field")
    reference_blur = abs((reference-target[:, None, None])*85**2/(1.8*(1-.085*reference)))
    return reference_blur <= 12


def evaluate(xy, run, ordinal, verify=False, original=False):
    z = observations(xy, run, ordinal)
    path = positions(z)
    if verify:
        end = min(len(z), p.RAW_LIMIT)
        ref = p.positions(z[:end])
        require(np.max(abs(path[:len(ref)]-ref)) < 1e-12, "Independent pulse model")
        require(np.array_equal(z[:, :DRAW], p.observations(xy, 201300+run, ordinal)), "IID")
    target, visible = p.labels(xy)
    q = target[:, None, None]
    blur = abs((path-q)*85**2/(1.8*(1-.085*path)))
    a = 12*1.8/85**2
    inside = (path >= (q-a)/(1-.085*a)) & (path <= (q+a)/(1+.085*a))
    require(np.array_equal(blur <= 12, inside) and np.min(abs(blur-12)) > 1e-9,
            "Defocus threshold requires inspection")
    if original:
        require(np.array_equal(check_transfer(xy, run, ordinal, z, path, target, visible), inside),
                "Hit decisions changed")
    require(len(target) >= 3 and np.array_equal(path[0, :, :DRAW], path[0, :, DRAW:]),
            "First shot must have exactly two available readings")
    # Per exposure, per arm and per noise case, integrate matched repeats.
    hits = inside.reshape(len(target), len(ARMS), 2, DRAW).sum(axis=-1)
    totals = np.concatenate([hits, hits*visible[:, None, None]], axis=1)
    return np.cumsum(totals, axis=0)[[0, 2, -1]], np.cumsum(visible)[[0, 2, -1]], len(target)


def by_run(run, data):
    for i, scope in enumerate(SCOPES):
        for j, noise in enumerate(NOISE):
            counts = Counter()
            equal = Fraction()
            for hits, visible, number in data:
                n = (1, 3, number)[i]
                row = dict(zip(HITS, map(int, hits[i, :, j]), strict=True))
                delta = row["lead28"] - row["sec56"]
                equal += Fraction(100*delta, n*DRAW)
                counts.update(row)
                counts.update(segments=1, shots=n, visible=int(visible[i]))
                counts[SIGNS[0 if delta > 0 else 2 if delta < 0 else 1]] += 1
            yield dict(run=run, scope=scope, noise=noise, **{k: counts[k] for k in TOTALS},
                       sum_segment_pp=round(float(equal), 10))


def replay(source):
    records, results = [], []
    for info, cases in inventory(source):
        run = info["run"]
        records.append(info)
        data = [evaluate(xy, run, ordinal, verify=(j == 0), original=True) for j, (ordinal, xy) in enumerate(cases)]
        results.extend(by_run(run, data))
    return records, results


def typed(rows, strings=(), decimal=()):
    return [{k: (v if k in strings else float(v) if k in decimal else int(v))
             for k, v in row.items()} for row in rows]


def read(directory):
    inventory_rows = typed(p.read_csv(directory/"inventory.csv"), ("member_sha256", "lateral_span_m"))
    counts = typed(p.read_csv(directory/"counts.csv"), ("scope", "noise"), ("sum_segment_pp",))
    return inventory_rows, counts


def audit(info, rows):
    require([r["run"] for r in info] == list(RUNS), "Missing or duplicate run")
    expected = [(run, scope, noise) for run in RUNS for scope in SCOPES for noise in NOISE]
    require([(r["run"], r["scope"], r["noise"]) for r in rows] == expected, "Grid")
    for inv in info:
        n = inv["ok"]
        verified = (inv["central_points"] > 0 and inv["lateral_ok"]*100 >= 95*inv["central_points"]
                    and D(inv["lateral_span_m"]) >= 2 and inv["forward"] > 0
                    and 5*inv["forward"] >= 4*(inv["forward"]+inv["reverse"]))
        require(inv["direction"] == (1 if inv["run"] in (3, 5, 7) else -1)
                and inv["lateral_ok"] <= inv["central_points"] and verified == inv["verified"],
                "Orientation or geometry")
        require(min(inv[k] for k in CODES) >= 0
                and inv["chosen"] == min(inv["tracks"], 80) == sum(inv[k] for k in CODES)
                and (inv["geometry"] == 0 if inv["verified"] else inv["geometry"] == inv["chosen"]),
                "Selection")
        group = {(r["scope"], r["noise"]):r for r in rows if r["run"] == inv["run"]}
        for (scope, noise), r in group.items():
            require(n == r["segments"] == sum(r[k] for k in SIGNS) and min(r[k] for k in TOTALS) >= 0
                    and r["visible"] <= r["shots"] and abs(r["sum_segment_pp"]) <= n*100,
                    "Counts")
            if scope != "all":
                require(r["shots"] == n*(1 if scope == "first" else 3), "Prefix")
            for arm in ARMS:
                require(0 <= r[arm+"_in"] <= r["visible"]*DRAW and
                        0 <= r[arm]-r[arm+"_in"] <= (r["shots"]-r["visible"])*DRAW, "Hit accounting")
            require(all(r[k] == group[scope, "iid"][k] for k in ("shots", "visible")), "Exposure grid")
        for noise in NOISE:
            for k in ("shots", "visible", *HITS):
                require(group["first", noise][k] <= group["first3", noise][k]
                        <= group["all", noise][k], "Prefix totals")
        require(all(group["first", "iid"][k] == group["first", "ar85"][k]
                    for k in (*TOTALS, "sum_segment_pp")), "Shared initial readings")


def gap(num, den):
    return round(100*num/(den*DRAW), 9) if den else None


def summarize(info, counts):
    audit(info, counts)
    out = {}
    for scope in SCOPES:
        out[scope] = {}
        for noise in NOISE:
            group = [r for r in counts if (r["scope"], r["noise"]) == (scope, noise)]
            total = {k: sum(r[k] for r in group) for k in TOTALS}
            shots = total["shots"]
            reversals = sum(r["sec28"] < r["sec56"] < r["lead28"] for r in group)
            equal = sum(r["sum_segment_pp"] for r in group)
            out[scope][noise] = dict(**total, reversal_runs=reversals,
                positive_runs=sum(r["lead28"] > r["sec56"] for r in group),
                visible_positive_runs=sum(r["lead28_in"] > r["sec56_in"] for r in group),
                cross_pp=gap(total["lead28"]-total["sec56"], shots),
                baseline_pp=gap(total["sec28"]-total["sec56"], shots),
                same_pp=gap(total["lead28"]-total["lead56"], shots),
                cross_in_pp=gap(total["lead28_in"]-total["sec56_in"], total["visible"]),
                equal_segment_pp=round(equal/total["segments"], 9) if total["segments"] else None)
    primary = out["all"]["iid"]
    enough = all(r["verified"] and r["ok"] >= 20 for r in info)
    decision = dict(eligible=enough, conditional_reversal=None,
                    ar85_negative=None, same_lead_negative=None, first_negative=None)
    if enough:
        decision.update(conditional_reversal=(
            primary["sec28"] < primary["sec56"] < primary["lead28"] and primary["equal_segment_pp"] > 0
            and primary["lead28_in"] > primary["sec56_in"] and primary["reversal_runs"] >= 3),
            ar85_negative=out["all"]["ar85"]["cross_pp"] < 0,
            same_lead_negative=primary["same_pp"] < 0, first_negative=out["first"]["iid"]["cross_pp"] < 0)
    return dict(plan_lf_sha256=PLAN_HASH, controller_lf_sha256=HELPER_HASH,
                metadata_sha256=META_HASH, zip_sha256=ZIP_HASH, repeats=DRAW,
                tested=decision, counts=out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if bool(args.source) != bool(args.out):
        parser.error("Use --source and --out together, or neither")
    check_plan()
    if args.source:
        data = replay(args.source)
        directory = args.out
    else:
        data = read(ROOT)
        directory = ROOT
    report = summarize(*data)
    if args.source:
        directory.mkdir(parents=True, exist_ok=False)
        p.as_csv(directory/"inventory.csv", data[0])
        p.as_csv(directory/"counts.csv", data[1])
        (directory/"summary.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n",
                                               encoding="utf8", newline="\n")
    else:
        require(report == json.loads((ROOT/"summary.json").read_text("utf8")), "Summary differs")
    print("Checked", len(data[0]), "runs,", report["counts"]["all"]["iid"]["segments"], "segments",
          "from original TXT" if args.source else "from run-level counts")
    print(report["tested"])


if __name__ == "__main__":
    main()
