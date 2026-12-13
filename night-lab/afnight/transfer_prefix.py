"""Independent post-hoc short-burst replay of the transfer-v1 primary condition."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal as D
from itertools import pairwise
from pathlib import Path
from zipfile import ZipFile

import numpy as np

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "transfer-prefix"
TRANSFER = EXAMPLE.parent / "transfer"
PLAN_HASH = "2cf6208e4fe6d7272ec043aaf7a3451e812f157a5f13f9cfc25ac69cd35605ab"
META_HASH = "34b4992ff11c631da957ff97215b1247912d2cbeb98097c325c7e8124a09b781"
ZIP_HASH = "dd57948f026440d1c0f0aa947e7ec474861c6a549d235d394fa1a6d8deb05a31"
META = "2009unidirectional_open_metadata.json"
ZIP = "2009unidirectional_open_trajectories_txt.zip"
USED = {"uo-050-180-180", "uo-060-180-180", "uo-180-180-180", "uo-180-180-095"}
SCOPES = ("available", "at_least_12")
N, K = 64, 12
RAW_LIMIT = 1 + (16*K + 6)//7  # raw samples through the right interpolation neighbor
H, DELAY, TAU, ADVANCE = 1/16, .030, .03125, .03125
# base and fast are secant at caps .28 and .56. Slow and same are lead4.
METHODS = ("base", "slow", "fast", "same")
CAP = np.array([.28, .28, .56, .56])[:, None]
COLUMNS = ("shots", "visible", *METHODS, *(m + "_in" for m in METHODS))
FIELDS = ("scope", "run", "k", "segments", "appearing", *COLUMNS, "wins", "ties", "losses")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_csv(path):
    with path.open("r", encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def as_csv(path, rows):
    with path.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def checked(path, sha):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == sha, f"Source checksum mismatch ({path.name})")
    return raw


def crop(track, center_cm):
    """Use the full record for eligibility only. All lengths below are cm."""
    rows = sorted(track)
    start = next((i for i in range(1, len(rows)) if rows[i-1][2] > 150 >= rows[i][2]), None)
    if start is None:
        return "no_entry", []
    end = next((i for i in range(start, len(rows)) if rows[i][2] <= -150), None)
    if end is None:
        return "no_exit", []
    span = rows[start-1:end+1]
    if any(b[0]-a[0] != 1 for a, b in pairwise(span)):
        return "gap_or_duplicate", []
    if any((a[1]-b[1])**2 + (a[2]-b[2])**2 > 625 for a, b in pairwise(span)):
        return "jump", []
    if not 8 <= end-start-1 <= 320:
        return "duration", []
    points = rows[start:min(start + RAW_LIMIT, end)]
    return "ok", [(x-center_cm, y+250) for _, x, y in points]


def observations(xy, index, ordinal):
    # The original noise field was longer. Same leading draws, including the
    # unused first row. Ordinals include tracks subsequently rejected by crop.
    true = np.array([float(D(100)/y) for _, y in xy])
    rng = np.random.Generator(np.random.PCG64([77103259, index, ordinal]))
    noise = rng.standard_normal((len(xy), N))
    noise[0] = 0
    return np.maximum(0., true[:, None] + .0015*noise)


def labels(xy):
    depth, mask = [], []
    for i in range(1, (len(xy)-1)*7//16 + 1):
        j, r = divmod(16*i, 7)
        x, y = xy[j]
        u, v = xy[j+1] if r else xy[j]
        sx, sy = (7-r)*x + r*u, (7-r)*y + r*v
        depth.append(float(D(700)/sy))
        mask.append(85*abs(sx) <= 18*sy)
    return np.array(depth), np.array(mask)


def regression(n):
    # Last n readings end at time zero, in seconds.
    design = np.column_stack((np.ones(n), np.arange(1-n, 1)*H))
    inverse = np.linalg.lstsq(design, np.eye(n), rcond=None)[0]
    return np.array([1., H + DELAY + ADVANCE]) @ inverse


WEIGHTS = {n: regression(n) for n in (2, 3, 4)}


def velocities(z):
    """Finite velocity pulses. Only arrived measurements can define a pulse."""
    require(z.ndim == 2 and len(z) >= 3 and z.shape[1] > 0 and np.all(z[0] == z[0, 0]), "Initial readings")
    x = np.full((4, z.shape[1]), z[0, 0])
    velocity = np.zeros((len(z), *x.shape))
    duration = np.full_like(velocity, H)
    for i in range(1, len(z)):
        recent = z[max(0, i-3):i+1]
        lead = WEIGHTS[len(recent)] @ recent
        sec = z[i] + (z[i]-z[i-1]) * (1 + DELAY/H)
        target = np.maximum(0., np.stack((sec, lead, sec, lead)))
        travel = np.clip(target-x, -CAP*H, CAP*H)
        # Secant stops on arrival. Lead4 traverses the whole next interval.
        velocity[i, ::2] = np.sign(travel[::2])*CAP[::2]
        duration[i, ::2] = abs(travel[::2])/CAP[::2]
        velocity[i, 1::2] = travel[1::2]/H
        x += travel
    return velocity, duration


def unit_ramp(t):
    s = np.maximum(t, 0.)
    return s + TAU*np.expm1(-s/TAU)


def positions(z):
    """Superpose the response to every past pulse at the exposure times."""
    speeds, travel_times = velocities(z)
    times = np.arange(1, (len(z)-1)*7//16 + 1)/7
    age = (times[:, None] - np.arange(len(z))[None, :]*H - DELAY)[:, :, None, None]
    response = unit_ramp(age) - unit_ramp(age-travel_times)
    q = z[0, 0] + (speeds*response).sum(axis=1)
    require(np.all(np.isfinite(q)) and q.min() >= 0, "Invalid response")
    require(np.all(abs(np.diff(q, axis=0))*7 <= CAP+1e-11), "Speed exceeded")
    return q


def score(xy, index, ordinal):
    q = positions(observations(xy, index, ordinal))
    truth, mask = labels(xy)
    require(1 <= len(truth) <= K, "Unsupported burst length")
    # Thin lens: allowable inverse-distance interval for a 12 micrometre blur.
    a = 12*1.8/85**2
    lo = (truth-a)/(1-.085*a)
    hi = (truth+a)/(1+.085*a)
    hit = (q >= lo[:, None, None]) & (q <= hi[:, None, None])
    sensor = 1/(1/85-q/1000)
    scene = 1/(1/85-truth[:, None, None]/1000)
    blur = (1000*85/1.8)*abs(sensor/scene-1)
    require(np.array_equal(hit, blur <= 12) and np.min(abs(blur-12)) > 1e-9,
            "Inspect threshold")
    out = np.zeros((K, len(COLUMNS)), dtype=np.int64)
    present = out[:len(mask)]
    present[:, 0] = 1
    present[:, 1] = mask
    present[:, 2:6] = hit.sum(axis=2)
    present[:, 6:] = present[:, 2:6]*mask[:, None]
    return out


def count_sign(delta):
    return tuple(int(x.sum()) for x in (delta > 0, delta == 0, delta < 0))


def by_run(name, data):
    """Zero padding retains earlier hits but never creates missing frames."""
    for scope, subset in zip(SCOPES, (data, data[data[:, -1, 0] == 1]), strict=True):
        require(len(subset) > 0, "Empty run subset")
        series = subset.cumsum(axis=1)
        for j in range(K):
            cumulative = series[:, j]
            wins, ties, losses = count_sign(cumulative[:, 3]-cumulative[:, 4])
            yield dict(scope=scope, run=name, k=j+1, segments=len(subset),
                       appearing=int(subset[:, j, 0].sum()),
                       **dict(zip(COLUMNS, map(int, cumulative.sum(axis=0)), strict=True)),
                       wins=wins, ties=ties, losses=losses)


def replay(source):
    meta = source/META if (source/META).is_file() else source/"metadata.json"
    items = json.loads(checked(meta, META_HASH))["experiment"]["run"]
    manifest = {r["run"]: r for r in read_csv(TRANSFER/"manifest.csv")}
    coverage = {r["run"]: r for r in read_csv(TRANSFER/"coverage.csv")}
    archive = source/ZIP
    checked(archive, ZIP_HASH)
    rows = []
    with ZipFile(archive) as z:
        listed = z.namelist()
        missing = {r["run_name"] for r in items} - {f.removesuffix(".txt") for f in listed}
        require(len(listed) == len(set(listed)) == 29 and len(missing) == 3, "Inventory")
        require(missing == {r for r in manifest if manifest[r]["use"] == "unavailable"}, "Missing")
        for index, row in enumerate(items):
            name = row["run_name"]
            if name in USED or name in missing:
                continue
            raw = z.read(name + ".txt")
            require(hashlib.sha256(raw).hexdigest() == manifest[name]["member_sha256"], "Member")
            width = row["parameter"]["corridor_width [m]"].removesuffix("m")
            require(width in {"1.8", "2.4", "3"}, "Width")
            center = D(50)*D(width)
            tracks = defaultdict(list)
            for line in raw.decode("ascii").splitlines():
                i, t, x, y, _ = line.split()
                tracks[int(i)].append((int(t), D(x), D(y)))
            require(len(tracks) == row["number_participants"], "Declared count")
            data = []
            outcomes = Counter()
            for ordinal, ident in enumerate(sorted(tracks)):
                reason, xy = crop(tracks[ident], center)
                outcomes[reason] += 1
                if xy:
                    data.append(score(xy, index, ordinal))
            require(all(int(coverage[name][k]) == v for k, v in outcomes.items()), "Selection")
            rows.extend(by_run(name, np.stack(data)))
    return rows


def validate(rows):
    reference = {r["run"]: r for r in read_csv(TRANSFER/"primary.csv")}
    coverage = {r["run"]: int(r["ok"]) for r in read_csv(TRANSFER/"coverage.csv")}
    require(len(reference) == len(coverage) == 25 and sum(coverage.values()) == 5010, "Reference runs")
    index = {(r["scope"], r["run"], r["k"]): r for r in rows}
    require(len(rows) == len(index) == len(reference)*K*2, "Duplicate or missing run")
    for name, ref in reference.items():
        for scope in SCOPES:
            prior = dict.fromkeys(COLUMNS, 0)
            length = index[scope, name, 1]["segments"]
            require(0 < length <= coverage[name], "Segment count")
            for k in range(1, K+1):
                row = index[scope, name, k]
                require(row["segments"] == length and sum(row[x] for x in ("wins","ties","losses")) == length
                        and min(row[x] for x in FIELDS[2:]) >= 0, "Segment accounting")
                diff = row["slow"] - row["fast"]
                wins, losses = row["wins"], row["losses"]
                require(wins - N*k*losses <= diff <= N*k*wins - losses, "Inconsistent segment signs")
                n = row["shots"] - prior["shots"]
                v = row["visible"] - prior["visible"]
                require(0 <= v <= n == row["appearing"] <= prior.get("appearing", length), "Exposure count")
                if k == 1 or scope == SCOPES[1]:
                    require(n == length, "Cohort changed")
                for method in METHODS:
                    h = row[method] - prior[method]
                    h_in = row[method+"_in"] - prior[method+"_in"]
                    require(0 <= h_in <= v*N and 0 <= h-h_in <= (n-v)*N, "Hit conservation")
                if scope == SCOPES[1]:
                    outer = index[SCOPES[0], name, k]
                    require(all(row[s] <= outer[s] for s in FIELDS[3:]), "Subset exceeds parent")
                elif k == 1:
                    require(length == coverage[name] and row["slow"] == int(ref["first_slow"])
                            and row["fast"] == int(ref["first_fast"]), "First shot mismatch")
                prior = row


def percentage(delta, n):
    require(n > 0, "Empty denominator")
    return round(100*delta/(N*n), 8)


def summarize(rows):
    validate(rows)
    out = []
    for scope in SCOPES:
        last = 0
        for k in range(1, K+1):
            group = [r for r in rows if r["scope"] == scope and r["k"] == k]
            s = {key: sum(r[key] for r in group) for key in FIELDS[3:]}
            win, tie, loss = count_sign(np.array([r["slow"]-r["fast"] for r in group]))
            n, m = s["shots"], s["visible"]
            gap = s["slow"]-s["fast"]
            gap_in = s["slow_in"]-s["fast_in"]
            out.append(dict(scope=scope, k=k, runs=len(group), segments=s["segments"],
                            shots=n, appearing=s["appearing"], visible=m,
                            **{a: s[a] for a in METHODS},
                            baseline_pp=percentage(s["base"]-s["fast"], n), gap=gap,
                            pp=percentage(gap, n), same_pp=percentage(s["slow"]-s["same"], n),
                            gap_in=gap_in, in_pp=percentage(gap_in, m),
                            same_in_pp=percentage(s["slow_in"]-s["same_in"], m),
                            kth_gap=gap-last, kth_pp=percentage(gap-last, s["appearing"]),
                            wins=s["wins"], ties=s["ties"], losses=s["losses"],
                            runs_up=win, runs_tied=tie, runs_down=loss))
            last = gap
    return out


def archived(path):
    values = read_csv(path/"by-run.csv")
    require(values and tuple(values[0]) == FIELDS, "Unexpected format")
    return [{k: (v if k in FIELDS[:2] else int(v)) for k, v in r.items()} for r in values]


def check_plan():
    text = (EXAMPLE/"plan.md").read_text("utf8")
    require(hashlib.sha256(text.encode("utf8")).hexdigest() == PLAN_HASH, "Plan changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Folder with the original ZIP and metadata")
    parser.add_argument("--out", type=Path, help="New directory for an independent replay")
    args = parser.parse_args()
    if args.out and not args.source:
        parser.error("--out requires --source")
    check_plan()
    detail = replay(args.source) if args.source else archived(EXAMPLE)
    summary = summarize(detail)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        as_csv(args.out/"by-run.csv", detail)
        as_csv(args.out/"prefix.csv", summary)
    if args.source:
        require(detail == archived(EXAMPLE), "Replay differs by run")
    generated = [{k: str(v) for k, v in r.items()} for r in summary]
    require(generated == read_csv(EXAMPLE/"prefix.csv"), "Summary mismatch")
    print("Verified", len(detail), "run rows and", len(summary), "totals",
          "from source" if args.source else "from aggregate rows")


if __name__ == "__main__":
    main()

