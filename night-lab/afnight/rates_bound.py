"""Independent, offline check of two pointing rules at 85 mm f/1.8.

Use no arguments to check the paired tables only. With --source, reconstruct
the two samples and both upper bounds without importing the original solver.
All times below are in 16 Hz measurement periods. Coordinates stay in cm.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction as F
from hashlib import sha256
import io
from itertools import pairwise, product
import json
from math import lcm
from pathlib import Path
from zipfile import ZipFile

EX = Path(__file__).resolve().parents[1] / "examples"
BASE = EX / "rates-bound"
INPUTS = {
    "reachable-data/audit.csv": "4c3da2e359a7b589eac56da45d11fbb0ebb2ea01a6de116863e892b10c2df27a",
    "reachable-data/plan.json": "d7b64d780c641351e80b12b3bfdf120c5b3eb42b05b2e24e67844949755c8fe0",
    "rates/plan.json": "213d3746ee9d48cba1f76536bd245ad5146379400563b689998d3d92fd02915e",
    "rates/segments.csv": "72834cfa5f7ea6171ba15bb645958f686efb0495cbedbc5509bf7e5fb7cf0a3c",
    "rates/records.csv": "7321a0ddcf90e47965a1ccfee581230c9c3944fb28a75e665aff43220a964411",
}
RECORD_HASH = "1d1c56608ea6c969f7a6189c144bc22f2f2481fcbbf097e143903ba2ff4d09dc"
SPLITS = ("reference", "additional")
CAPS = ("0.28", "0.56")
ID = "split run slot fps lag cap".split()
BASELINE = "shots visible secant ramp secant_in ramp_in maximum".split()
COUNTS = BASELINE + ("aligned_max secant_first ramp_first stationary saturated boundary interior"
                     " both neither gain_near gain_far loss_near loss_far gain_in loss_in").split()
F_MM, AP, DIAMETER = 85, F(9, 5), F(12, 1000)  # diameter in mm


def controls():
    files = {}
    for name, expected in INPUTS.items():
        data = (EX / name).read_bytes().replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() != expected:
            raise ValueError("Unexpected source table or plan")
        text = data.decode("utf8")
        files[name] = list(csv.DictReader(text.splitlines())) if name.endswith(".csv") else json.loads(text)
    return files


def sample_pairs(keys):
    """Pair identical selection slots, not people, across the two fixed splits."""
    ordered = sorted(keys)
    if len(ordered) < 24:
        raise ValueError("Too few source tracks")

    def pick(items):
        return [items[k * len(items) // 24] for k in range(1, 24, 2)]

    first = pick(ordered)
    second = pick([i for i in ordered if i not in first])
    ranks = {key: i for i, key in enumerate(ordered)}
    pairs = list(zip(first, second, strict=True))
    if len(set(first+second)) != 24 or any(abs(ranks[a]-ranks[b]) != 1 for a, b in pairs):
        raise ValueError("Different split structure")
    return pairs


def extract(track):
    points = sorted(track)
    start = next(i+1 for i, (a, b) in enumerate(pairwise(points)) if b[2] <= 400 < a[2])
    stop = next(i for i in range(start, len(points)) if points[i][2] <= 100)
    if not 8 <= stop-start-1 <= 320:
        raise ValueError("Duration")
    for a, b in pairwise(points[start-1:stop+1]):
        if b[0] != a[0]+1 or (a[1]-b[1])**2+(a[2]-b[2])**2 > 625:
            raise ValueError("Position gap")
    return [(x, y) for _, x, y in points[start:stop]]


def tracks(directory, files):
    metadata = directory / "2009unidirectional_open_metadata.json"
    if not metadata.exists():
        metadata = directory / "metadata.json"
    data = metadata.read_bytes()
    if sha256(data).hexdigest() != files["reachable-data/plan.json"]["metadata_sha256"]:
        raise ValueError("Metadata")
    participants = {r["run_name"]: r["number_participants"]
                    for r in json.loads(data)["experiment"]["run"]}
    for source in files["reachable-data/audit.csv"]:
        run = source["run"]
        name = run+".txt"
        if (directory / name).is_file():
            data = (directory / name).read_bytes()
        else:
            with ZipFile(directory / "2009unidirectional_open_trajectories_txt.zip") as archive:
                if archive.namelist().count(name) != 1 or archive.getinfo(name).file_size > 3_000_000:
                    raise ValueError("ZIP member")
                data = archive.read(name)
        if sha256(data).hexdigest() != source["member_sha256"]:
            raise ValueError("Source hash")
        people = defaultdict(list)
        for line in data.decode("ascii").splitlines():
            person, frame, x, y, _ = line.split()
            people[int(person)].append((int(frame), F(x)-90, F(y)+250))
        if len(people) != participants[run]:
            raise ValueError("Track count")
        for slot, pair in enumerate(sample_pairs(people), 1):
            for split, key in zip(SPLITS, pair, strict=True):
                yield (split, run, str(slot)), extract(people[key])


def point(xy, t):
    """Only for scoring and offline bounds. Do not feed interpolated points back."""
    j = t // 1
    if t == j:
        return xy[j]
    return tuple(a+(b-a)*(t-j) for a, b in zip(xy[j], xy[j+1]))


def steps(depths, lag, limit):
    """Common initial state and common endpoint increment at each command."""
    previous = current = F(100) / depths[0]
    for y in depths:
        q = F(100) / y
        goal = max(F(0), q + (q-previous)*(1+lag))
        delta = min(limit, max(-limit, goal-current))
        yield current, delta
        current += delta
        previous = q


def inside(anchor, delta, theta, limit):
    """Compare two paths directly at the same fractional time within a command."""
    if not (0 <= theta <= 1 and 0 < limit and abs(delta) <= limit):
        raise ValueError("Command bounds")
    direct = anchor + min(theta*limit, max(-theta*limit, delta))
    ramp = anchor + theta*delta
    if abs(direct-ramp) > limit*theta*(1-theta):
        raise ArithmeticError("Difference bound")
    return direct, ramp


def image(y_cm):
    """Conjugate image distance in mm at a target distance in centimetres."""
    return 1 / (F(1, F_MM) - F(1, 10)/y_cm)


def judge(ideal, q):
    """A signed miss from similar triangles and pupil diameter f/N."""
    if not 0 <= q < F(1000, F_MM):
        raise ValueError("Nonphysical setting")
    focused = 1 / (F(1, F_MM)-q/1000)
    blur = (focused/ideal-1)*F_MM/AP
    return "hit" if abs(blur) <= DIAMETER else ("near" if blur > 0 else "far")


def window(ideal):
    """Invert the acceptable image-distance interval first, then convert to 1/m."""
    frac = DIAMETER*AP/F_MM
    low, high = ideal*(1-frac), ideal*(1+frac)
    return max(F(0), 1000*(F(1, F_MM)-1/low)), 1000*(F(1, F_MM)-1/high)


def upper(events, start, wait, limit):
    """Maximum hits after a lock, by dominance of transformed interval endpoints.

    At cumulative motion allowance r, state (A,B) allows [A-r,B+r] intersected
    with q>=0. A hit on [lo,hi] updates A=max(A,lo+r), B=min(B,hi-r).
    Keep only nondominated states for each hit count. No interval union,
    conflict matching or use of the scores reported by the original solver.
    """
    updates = []
    for t, lo, hi in events:
        r = limit*max(0, t-wait)
        updates.append((lo+r, hi-r, 2*r))
    scale = lcm(start.denominator, *(v.denominator for row in updates for v in row))
    z = int(start*scale)
    frontier = [[(z, z)]]
    for a, b, width in updates:
        left, right, allowance = [int(v*scale) for v in (a, b, width)]
        frontier.append([])
        for k in range(len(frontier)-1, 0, -1):
            candidates = set(frontier[k])
            for x, y in frontier[k-1]:
                u, v = max(x, left), min(y, right)
                if u-v <= allowance:
                    candidates.add((u, v))
            best = None
            kept = []
            for u, v in sorted(candidates, key=lambda p: (p[0], -p[1])):
                if best is None or v > best:
                    kept.append((u, v))
                    best = v
            frontier[k] = kept
        if not frontier[-1]:
            frontier.pop()
    return len(frontier)-1


def score(xy, fps, lag_ms, cap):
    lag = F(16 * lag_ms, 1000)
    limit = F(cap) / 16
    anchors = list(steps([y for _, y in xy], lag, limit))
    n = (len(xy)-1) * fps // 16
    if not 0 <= lag < F(16, fps) or limit <= 0:
        raise ValueError("Speed must be positive and first reading received before exposure")
    counts = Counter(shots=n)
    events = []
    for k in range(1, n+1):
        t = F(16*k, fps)
        j = (t-lag)//1
        theta = t-lag-j
        x, y = point(xy, t)
        ideal = image(y)
        visible = abs(x)*F_MM <= 18*y
        counts["visible"] += visible
        events.append((t, *window(ideal)))
        anchor, delta = anchors[j]
        direct, ramp = inside(anchor, delta, theta, limit)
        category = ("boundary" if not theta else "stationary" if not delta else
                    "saturated" if abs(delta) == limit else "interior")
        if (direct != ramp) != (category == "interior"):
            raise ArithmeticError("Unexpected command difference")
        counts[category] += 1
        a, b = judge(ideal, direct), judge(ideal, ramp)
        for policy, status in (("secant", a), ("ramp", b)):
            if status == "hit":
                counts[policy] += 1
                counts[policy+"_in"] += visible
                counts[policy+"_first"] += k == 1
        if a == b == "hit":
            counts["both"] += 1
        elif b == "hit":
            counts["gain_"+a] += 1
            counts["gain_in"] += visible
        elif a == "hit":
            counts["loss_"+b] += 1
            counts["loss_in"] += visible
        else:
            counts["neither"] += 1
    start = anchors[0][0]
    counts["maximum"] = upper(events, start, lag, limit)
    counts["aligned_max"] = upper(events, start, lag+1, limit)
    return {k: counts[k] for k in COUNTS}


def inventory(files):
    segments = {tuple(r[k] for k in ID[:3]): int(r["n"])
                for r in files["rates/segments.csv"] if r["status"] == "ok"}
    if len(segments) != 72:
        raise ValueError("Fixed segment count")
    original = {}
    for r in files["rates/records.csv"]:
        if r["cap"] not in CAPS or r["mm"] != "85" or r["aperture"] != "1.8":
            continue
        key = tuple(r[k] for k in ID)
        n = (segments[key[:3]]-1)*int(r["fps"])//16
        if key in original or int(r["shots"]) != n:
            raise ValueError("Original denominator")
        original[key] = {k: int(r[k]) for k in BASELINE}
    if len(original) != 576:
        raise ValueError("Original table size")
    return segments, original


def replay(directory, files):
    segments, _ = inventory(files)
    rows = []
    for seg, xy in tracks(directory, files):
        if len(xy) != segments.pop(seg):
            raise ValueError("Cropped duration")
        for fps, lag, cap in product((7, 8), (30, 80), CAPS):
            key = (*seg, str(fps), str(lag), cap)
            rows.append(dict(zip(ID, key, strict=True), **score(xy, fps, lag, cap)))
    if segments:
        raise ValueError("Missing segments")
    return rows


def validate(row):
    n = row["shots"]
    gain = row["gain_near"] + row["gain_far"]
    loss = row["loss_near"] + row["loss_far"]
    vis_both = row["secant_in"] - row["loss_in"]
    vis_none = row["visible"] - vis_both - row["gain_in"] - row["loss_in"]
    if not (all(0 <= row[k] <= n for k in COUNTS) and
            sum(row[k] for k in ("boundary", "stationary", "saturated", "interior")) == n and
            row["both"] + row["neither"] + gain + loss == n and
            gain + loss <= row["interior"] and
            row["secant"] == row["both"] + loss and row["ramp"] == row["both"] + gain and
            0 <= vis_both <= row["both"] and 0 <= vis_none <= row["neither"] and
            row["ramp_in"] == vis_both + row["gain_in"] and
            row["gain_in"] <= gain and row["loss_in"] <= loss and
            all(row[k+"_first"] <= min(1, row[k]) for k in ("secant", "ramp")) and
            max(row["secant"], row["ramp"]) <= row["aligned_max"] <= row["maximum"]):
        raise ValueError("Paired counts or upper bounds disagree")


def summaries(rows, files):
    _, expected = inventory(files)
    totals = defaultdict(Counter)
    starts = defaultdict(dict)
    for r in rows:
        key = tuple(r[k] for k in ID)
        row = {k: int(r[k]) for k in COUNTS}
        if expected.pop(key, None) != {k: row[k] for k in BASELINE}:
            raise ValueError("Baseline mismatch or duplicate")
        validate(row)
        starts[key[:-1]][key[-1]] = row["aligned_max"]
        total = totals[key[0], *key[3:]]
        total.update(row)
        total["segments"] += 1
    if expected or any(group[CAPS[0]] > group[CAPS[1]] for group in starts.values()):
        raise ValueError("Missing records or lower maximum at higher speed")
    summary, contrasts = [], []
    for split, fps, lag in product(SPLITS, ("7", "8"), ("30", "80")):
        key = dict(split=split, fps=fps, lag=lag)
        slow, fast = [totals[split, fps, lag, c] for c in CAPS]
        if any(slow[k] != fast[k] for k in ("shots", "visible")):
            raise ValueError("Unequal exposure counts")
        for cap, t in zip(CAPS, (slow, fast), strict=True):
            if t["segments"] != 36:
                raise ValueError("Expected 36 segments per split")
            summary.append(dict(**key, cap=cap, **t,
                                gain=t["gain_near"]+t["gain_far"],
                                loss=t["loss_near"]+t["loss_far"],
                                net=t["ramp"]-t["secant"],
                                start_cost=t["maximum"]-t["aligned_max"]))
        a, b = slow["secant"], slow["ramp"]
        c, d = fast["secant"], fast["ramp"]
        contrasts.append(dict(**key, shots=slow["shots"], slow_direct=a, slow_ramp=b,
                              fast_direct=c, fast_ramp=d, slow_gain=b-a, fast_gain=d-c,
                              both_direct_margin=a-c, cross_margin=b-c, both_ramp_margin=b-d,
                              gain_difference=(d-c)-(b-a)))
    return summary, contrasts


def render(rows, files):
    summary, contrasts = summaries(rows, files)
    out = {}
    for name, data in (("records", rows), ("summary", summary), ("contrasts", contrasts)):
        stream = io.StringIO()
        names = ID+COUNTS if name == "records" else list(data[0])
        writer = csv.DictWriter(stream, fieldnames=names, lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
        out[name+".csv"] = stream.getvalue()
    digests = {k: sha256(v.encode()).hexdigest() for k, v in out.items()}
    out["hashes.json"] = json.dumps({"inputs_sha256_lf": INPUTS, "tables_sha256_lf": digests},
                                     indent=2, sort_keys=True)+"\n"
    return out


def check_examples():
    with (BASE/"records.csv").open(encoding="utf8", newline="") as stream:
        out = render(list(csv.DictReader(stream)), controls())
    if sha256(out["records.csv"].encode()).hexdigest() != RECORD_HASH:
        raise ValueError("Unexpected records hash")
    if any((BASE/name).read_text("utf8") != text for name, text in out.items()):
        raise ValueError("Unexpected derived table")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, help="local metadata JSON and three TXT files or numeric ZIP")
    p.add_argument("--out", type=Path, help="new directory for a full offline replay")
    args = p.parse_args()
    if not args.source and not args.out:
        out = check_examples()
        print("Checked public tables only. No coordinates read.")
    else:
        if not args.source or not args.out or args.out.exists():
            p.error("Supply --source and a new --out directory together")
        files = controls()
        out = render(replay(args.source, files), files)
        args.out.mkdir(parents=True)
        for name, value in out.items():
            (args.out/name).write_text(value, encoding="utf8", newline="\n")
        print("Rebuilt both splits, controller pair and both bounds.")
        print("Published record digest matches:", sha256(out["records.csv"].encode()).hexdigest() == RECORD_HASH)
    print(out["contrasts.csv"], end="")


if __name__ == "__main__":
    main()
