"""Local-only, matched-window sensitivity analysis for seven pinned Z5II mosaics."""
from __future__ import annotations

import argparse
import csv
from hashlib import file_digest, sha256
import io
import json
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1] / "examples"
OUT = BASE / "row-roi"
PLAN = "82e425450e548228e95e1fbb0290ac8602d5a8d061bc979b9a0ef007602fc66e"
CHECKED = "d9eac7ccac7e2362cfd9b6791d37259caf835926fe937331edbd83d1aa288d11"
PILOT = {
    "7745.NEF": "387d613e1f81e43a704bc349d7c64ef297880a8f306b001baf8be39856c532de",
    "7744.NEF": "133d8a624f2d39769dec3cb9e7b9ae81971ae8787b5e8d0675bc6ecd27ddef4b",
    "7746.NEF": "ba6c66ece60b18eaf6a3461ecfbccd346af785a1db311b3e651ae0284232a1c8",
}
SCORES = ("B_grad", "G2_grad", "M_grad", "B_second")
SIZES = (12, 24)
TARGET = 4  # y = 2*k+1, k mod 6 == 4 -> y mod 12 == 9
DRAWS = 2000


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def pinned():
    checked = normalized(BASE / "rows/checked.csv")
    if sha256(checked).hexdigest() != CHECKED or sha256(normalized(OUT/"protocol.md")).hexdigest() != PLAN:
        raise ValueError("Manifest or protocol mismatch")
    additional = {r["file"]: r["sha256"] for r in csv.DictReader(checked.decode().splitlines())}
    return dict(PILOT, **additional)


def response(z):
    """Sum horizontal scores by row. Shape is tile, metric, version, row.

    z has B, G2 and cell mean, plus two guard columns on either side.
    All values are dyadic and compared on equal support before division.
    """
    center = z[..., 1:-1]
    blurred = (z[..., :-2] + 30*center + z[..., 2:])/32
    both = np.stack((center, blurred), axis=2)
    grad = np.square(both[..., 2:] - both[..., :-2]).sum(axis=-1)
    b = both[:, :1]
    second = np.abs(2*b[..., 1:-1] - b[..., 2:] - b[..., :-2]).sum(axis=-1)
    return np.concatenate((grad, second), axis=1)


def windows(v, origin, n):
    """Seven starts and six omissions. Preserve first and last sample columns."""
    if v.shape[-1] != n+6 or n % 6 or v.shape[0] != len(origin):
        raise ValueError("Window geometry")
    starts = np.stack([v[..., i:i+n].sum(axis=-1) for i in range(7)], axis=-1)
    groups = v[..., :n].reshape(*v.shape[:-1], n//6, 6).sum(axis=-2)
    # Column j in the output always denotes global class j, despite the stagger.
    order = (np.arange(6)-np.asarray(origin)[:, None]) % 6
    groups = np.take_along_axis(groups, order[:, None, None, :], axis=-1)
    return starts, starts[..., :1]-groups, order


def screen(starts, omit):
    aligned = (starts[:, :, 0] > starts[:, :, 1]).all(axis=(1, 2))
    matching = (omit[:, :, 0] > omit[:, :, 1]).all(axis=(1, 2))
    return aligned, aligned & matching


def evaluate(starts, omit, order):
    """Return per-tile contrasts. Both directions count equally. Ties stay separate."""
    ref, blur = starts[:, :, 0], starts[:, :, 1]
    step = np.stack((ref[..., :-1]-blur[..., 1:], ref[..., 1:]-blur[..., :-1]), axis=-1)
    step = np.take_along_axis(step, order[:, None, :, None], axis=2)
    a, b = omit[:, :, 0], omit[:, :, 1]
    pair = a[..., :, None] - b[..., None, :]
    other = np.arange(6) != TARGET
    outsider_pairs = other[:, None] & other[None, :] & ~np.eye(6, dtype=bool)

    def fractions(test):
        per_edge = test(step).mean(axis=-1)
        combos = test(pair)
        ref_out = combos[..., TARGET, other].mean(axis=-1)
        blur_out = combos[..., other, TARGET].mean(axis=-1)
        sides = np.stack((ref_out, blur_out), axis=-1)
        target = np.stack((per_edge[..., TARGET], sides.mean(axis=-1)), axis=-1)
        control = np.stack((per_edge[..., other].mean(axis=-1),
                            combos[..., outsider_pairs].mean(axis=-1)), axis=-1)
        return target, control, per_edge, sides

    tar, ctrl, edge, sides = fractions(lambda x: x < 0)
    eq, eq_ctrl, _, _ = fractions(lambda x: x == 0)
    change = a*6/(5*ref[..., :1])-1
    return dict(target=tar, control=ctrl, tie=eq, tie_control=eq_ctrl, edge=edge,
                sides=sides, gap=1-blur[..., 0]/ref[..., 0], change=change)


def scan(raw, black, white, n):
    """Work in horizontal strips, never returning image patches."""
    if n not in SIZES or not 0 <= black < white or raw.ndim != 2:
        raise ValueError("Unrecognized input")
    h, w = (d//2 for d in raw.shape)
    cols = (w-8)//n
    if not cols:
        raise ValueError("No columns")
    offsets = 4+n*np.arange(cols)[:, None]+np.arange(n+4)
    tally = dict(total=0, exposure_ok=0, aligned_ok=0, accepted=0, bands=0)
    kept = []
    for i, start in enumerate(range(6, h-n-10, n+12)):
        tally["total"] += cols
        stagger = (np.arange(cols)+i) % 6
        y = stagger[:, None]+np.arange(n+6)
        slab = raw[2*start:2*(start+n+11), :2*w].reshape(n+11, 2, w, 2).transpose(0, 2, 1, 3)
        cells = slab[y[:, :, None], offsets[:, None, :]]
        green = (cells[..., 0, 1].astype(float)+cells[..., 1, 0]).mean(axis=(1, 2))/2
        eligible = ((cells.max(axis=(1, 2, 3, 4)) < .95*white) & (green > black+64))
        tally["exposure_ok"] += int(eligible.sum())
        if not eligible.any():
            continue
        cells = cells[eligible]
        z = np.stack((cells[..., 1, 1], cells[..., 1, 0], cells.mean(axis=(3, 4))), axis=1)
        starts, omit, order = windows(response(z), stagger[eligible], n)
        aligned, ok = screen(starts, omit)
        tally["aligned_ok"] += int(aligned.sum())
        tally["accepted"] += int(ok.sum())
        if ok.any():
            kept.append(evaluate(starts[ok], omit[ok], order[ok]))
    tally["bands"] = len(kept)
    return tally, kept


def intervals(bands, seed):
    """Resample represented horizontal window rows, retaining tile counts."""
    sums = np.stack([(b["target"]-b["control"]).sum(axis=0) for b in bands])
    sizes = np.array([len(b["target"]) for b in bands])
    picks = np.random.default_rng(seed).integers(len(bands), size=(DRAWS, len(bands)))
    values = sums[picks].sum(axis=1)/sizes[picks].sum(axis=1)[:, None, None]
    return np.quantile(values, [.025, .975], axis=0)


def pct(value):
    return round(float(value)*100, 6)


def summarize(name, number, n, tally, bands):
    if not bands:
        raise ValueError("No usable windows for "+name)
    common = dict(file=name, size=n)
    scores, phases = [], []
    lo, hi = intervals(bands, 731121 + 100*number + n)
    merged = {k: np.concatenate([b[k] for b in bands]) for k in bands[0]}
    mean = {k: values.mean(axis=0) for k, values in merged.items()}
    gaps = np.median(merged["gap"], axis=0)
    for m, metric in enumerate(SCORES):
        for j, kind in enumerate(("shift", "omit")):
            gap = mean["target"][m,j]-mean["control"][m,j]
            scores.append(dict(**common, score=metric, comparison=kind,
                               median_blur_gap_pct=pct(gaps[m]), target_pct=pct(mean["target"][m,j]),
                               control_pct=pct(mean["control"][m,j]), excess_pp=pct(gap),
                               lower_pp=pct(lo[m,j]), upper_pp=pct(hi[m,j]),
                               target_tie_pct=pct(mean["tie"][m,j]),
                               control_tie_pct=pct(mean["tie_control"][m,j]),
                               target_omitted_original_pct=pct(mean["sides"][m,0]) if j else "",
                               target_omitted_blur_pct=pct(mean["sides"][m,1]) if j else ""))
        for k in range(6):
            phases.append(dict(**common, score=metric, cell_class=k, blue_row_mod12=2*k+1,
                               shift_flip_pct=pct(mean["edge"][m,k]),
                               omission_score_change_pct=pct(mean["change"][m,k])))
    return dict(**common, **tally), scores, phases


def as_csv(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def verdict(coverage, scores):
    primary = {r["file"]:r for r in scores if int(r["size"]) == 12 and
               r["score"] == "B_grad" and r["comparison"] == "shift"}
    return {r["file"]: int(r["accepted"]) >= 100 and int(r["bands"]) >= 10
            and float(primary[r["file"]]["excess_pp"]) >= 2
            and float(primary[r["file"]]["lower_pp"]) > 0 for r in coverage if int(r["size"]) == 12}


def decode(path, digest):
    import rawpy
    with path.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError("Unrecognized input digest")
    with rawpy.imread(str(path)) as raw:
        levels = raw.black_level_per_channel
        if (raw.raw_image.ndim != 2 or raw.sizes.top_margin or raw.sizes.left_margin
                or raw.color_desc != b"RGBG" or raw.raw_pattern.tolist() != [[0,1],[3,2]]
                or len(levels) != 4 or len(set(levels)) != 1):
            raise ValueError("Unexpected Bayer origin or levels")
        return raw.raw_image.copy(), int(levels[0]), int(raw.white_level)


def run(stage, folders):
    import rawpy
    coverage, scores, phases = [], [], []
    for number, (name, digest) in enumerate(pinned().items(), 1):
        if (name in PILOT) != (stage == "pilot"):
            continue
        paths = [p/name for p in folders if (p/name).is_file()]
        if len(paths) != 1 or paths[0].is_symlink():
            raise ValueError("Missing or ambiguous source for "+name)
        data = decode(paths[0], digest)
        for n in SIZES:
            cov, stats, classes = summarize(name, number, n, *scan(*data, n))
            coverage.append(cov)
            scores.extend(stats)
            phases.extend(classes)
        del data
    tables = {"coverage.csv": as_csv(coverage), "scores.csv": as_csv(scores), "classes.csv": as_csv(phases)}
    report = dict(stage=stage, numpy=np.__version__, rawpy=rawpy.__version__, libraw=list(rawpy.libraw_version),
                  protocol=PLAN, code=sha256(normalized(Path(__file__))).hexdigest(),
                  tables={k: sha256(v.encode()).hexdigest() for k, v in tables.items()},
                  criterion=verdict(coverage, scores))
    tables["summary.json"] = json.dumps(report, sort_keys=True, indent=2)+"\n"
    return tables


def verify(stage):
    names = [name for name in pinned() if (name in PILOT) == (stage == "pilot")]
    folder = OUT/stage
    report = json.loads(normalized(folder/"summary.json"))
    if (report["stage"] != stage or report["protocol"] != PLAN
            or report["code"] != sha256(normalized(Path(__file__))).hexdigest()):
        raise ValueError("Version mismatch")
    data = {}
    for key, n in (("coverage", 2), ("scores", 16), ("classes", 48)):
        filename = key+".csv"
        text = normalized(folder/filename)
        if sha256(text).hexdigest() != report["tables"][filename]:
            raise ValueError("Output digest mismatch")
        rows = list(csv.DictReader(text.decode().splitlines()))
        if [r["file"] for r in rows] != [name for name in names for _ in range(n)]:
            raise ValueError("Output coverage mismatch")
        data[key] = rows
    if verdict(data["coverage"], data["scores"]) != report["criterion"]:
        raise ValueError("Criterion mismatch")
    return report["criterion"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", choices=("pilot", "media"))
    p.add_argument("--inputs", nargs="+", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if not any((a.stage, a.inputs, a.out)):
        print(json.dumps({k: verify(k) for k in ("pilot", "media")}, indent=2))
        return
    if not a.inputs or not a.stage or not a.out or a.out.exists():
        p.error("Provide a stage, local input directories, and a new output directory")
    tables = run(a.stage, a.inputs)
    a.out.mkdir(parents=True)
    for filename, value in tables.items():
        (a.out/filename).write_text(value, encoding="utf-8", newline="\n")
    print(tables["summary.json"], end="")


if __name__ == "__main__":
    main()
