"""Post hoc spacing audit. Local, explicit PSF grids with the original renderer and reader."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import lru_cache, partial
import gzip
import hashlib
import json
from pathlib import Path
from types import FunctionType
import time

import numpy as np

from . import spacing, tri_session, wave

HERE = Path(__file__).resolve()
EX = HERE.parents[1] / "examples"
PLAN = EX / "spacing-check/protocol.json"
ARCHIVE = EX / "spacing/query.csv.gz"
CFG = json.loads(PLAN.read_text("utf8"))
MODES = CFG["modes"]
GAPS = CFG["gaps"]
FRAGILE = {"weak_frame", "weak_match", "weak_texture", "undersampled"}


def fingerprint():
    upstream = json.loads((EX / "spacing/frozen.json").read_text("utf8"))
    if upstream["pilot"] or spacing.hashes() != upstream["hashes"]:
        raise ValueError("Original spacing run does not match source")
    return dict(upstream=upstream["hashes"],
                archive=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
                **{p.name: hashlib.sha256(p.read_text("utf8").encode()).hexdigest() for p in (HERE, PLAN)})


def sample():
    """Selection is fixed by indices and archived retained fractions, never by labels."""
    by_job = {}
    with gzip.open(ARCHIVE, "rt", encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            setup, path, rep = (int(row[k]) for k in ("setup", "motion", "rep"))
            gap = int(float(row["gap"]))
            if setup not in CFG["setups"] or gap not in GAPS or float(row["rms"]) != 0:
                continue
            snapshots = by_job.setdefault((setup, path, rep), {})
            key = gap, int(row["seed"])
            if key in snapshots:
                raise ValueError("Duplicate archived exposure")
            snapshots[key] = row
    jobs = []
    for setup in CFG["setups"]:
        for path in CFG["paths"]:
            flux = {}
            for rep in range(spacing.REPS):
                archived = by_job[setup, path, rep]
                energies = {float(q["flux"]) for (g, _), q in archived.items() if g == 6}
                if len(energies) != 1 or len(archived) != 28:
                    raise ValueError("Incomplete baseline")
                flux[rep] = energies.pop()
            fixed = CFG["fixed_reps"]
            worst = min(set(flux) - set(fixed), key=lambda r: (flux[r], r))
            for rep in [*fixed, worst]:
                key = setup, path, rep
                jobs.append((key, "fixed" if rep in fixed else "stress", by_job[key]))
    return jobs


@lru_cache(maxsize=4)
def pupil(length, grid):
    """Keep coordinates and OPD terms identical. Only translate the indices for zero padding."""
    source = {150: 256, 300: 512}[length]
    if grid < source or grid % 2:
        raise ValueError("Invalid pupil padding")
    y, x, *terms = wave.nodes(source)
    offset = (grid - source) // 2
    return (y + offset, x + offset, *terms)


def _bind(fn, **replacements):
    """Bind local dependencies of the unchanged function. No assignment to module globals."""
    if fn.__closure__ or fn.__kwdefaults__ or not replacements.keys() <= fn.__globals__.keys():
        raise ValueError("Renderer signature changed")
    return FunctionType(fn.__code__, {**fn.__globals__, **replacements}, fn.__name__, fn.__defaults__)


def renderer(mode):
    """Expose each kernel and pre-normalization fraction without changing frame generation."""
    length, grid, extent = MODES[mode]
    mono = _bind(wave.monochrome, nodes=partial(pupil, length))
    steps, kernels, fractions = [], [], []

    def sample_band(diameter, aperture, pitch, wavelength, coeff, n):
        delta = wavelength * aperture / pitch * length / grid
        if n != grid or (grid // 2 - 1) * delta <= extent + .5 / wave.SS:
            raise ValueError("DFT does not cover the selected detector bins")
        steps.append(delta)
        return mono(diameter, aperture, pitch, wavelength, coeff, n, ss=wave.SS, extent=extent)

    color = _bind(wave.polychrome, monochrome=sample_band)

    def sample_card(*args):
        kernel, flux = color(*args)
        kernels.append(kernel)
        fractions.append(flux)
        return kernel, flux

    render = _bind(wave.render, polychrome=sample_card)

    def frame(setup, step, rig, seed):
        steps.clear()
        kernels.clear()
        fractions.clear()
        pixels, _, flux = render(setup, step, rig, seed, grid=grid)
        if len(kernels) != 3 or len(steps) != 9 or min(fractions) != flux:
            raise ValueError("Incomplete optical trace")
        return pixels, kernels.copy(), fractions.copy(), min(steps), max(steps)

    return frame


def tv(base, candidate):
    """Total variation on a common centered lattice, preserving all off-center mass."""
    def normalize(a):
        b = a.astype(float)
        return b / b.sum()
    delta = candidate.shape[0] - base.shape[0]
    if delta < 0 or delta % 2 or base.shape[1] != base.shape[0] or candidate.shape[1] != candidate.shape[0]:
        raise ValueError("Incompatible PSF grids")
    return float(.5 * np.abs(np.pad(normalize(base), delta // 2) - normalize(candidate)).sum())


def schedule(block, gap):
    seed, references, queries = spacing.schedule(block)
    rig = wave.stand(seed, "field")
    fixture = {**rig, "sag": rig["sag"] * 4 / gap, "tilt": rig["tilt"] * 4 / gap}
    setup = wave.Setup(*spacing.PARAM[block[0]], diameter_px=gap)
    requests = [(g, k + e / gap, s, None, i % 3) for i, (g, k, e, s) in enumerate(references)]
    requests += [("query", d / gap, s, d, j) for d, j, s, _ in queries]
    return setup, fixture, requests


def compare_archived(data, archive):
    checked = 0
    for gap in GAPS:
        rows = [r for r in data if r["mode"] == "base" and r["gap"] == gap]
        minimum = min(min(row["flux"]) for row in rows)
        for row in rows:
            if row["group"] != "query":
                continue
            original = archive[gap, row["seed"]]
            if (abs(float(original["flux"]) - minimum) > 1e-6
                    or int(original["demand"]) != row["demand"] or int(original["sample"]) != row["sample"]
                    or int(original["cal"]) != row["calibrated"] or original["flags"] != "|".join(row["flags"])
                    or any(original[k] != row[k] for k in ("display", "guarded", "reason"))):
                raise ValueError(f"Base disagrees with archive, gap {gap}, seed {row['seed']}")
            checked += 1
    if checked != 28:
        raise ValueError("Wrong number of baseline comparisons")


def path_for(folder, block):
    return folder / ("s%d_k%d_r%02d.json.gz" % block)


def run(job, folder):
    wave.cv2.setNumThreads(1)
    block, panel, archive = job
    path = path_for(folder, block)
    if path.exists():
        with gzip.open(path, "rt", encoding="utf8") as f:
            data = json.load(f)
        compare_archived(data, archive)
        if len(data) != 230:
            raise ValueError("Incomplete cached block")
        return path.name, "cached"
    data = []
    for gap in GAPS:
        cfg, rig, requests = schedule(block, gap)
        baseline = {}
        for mode in MODES:
            render = renderer(mode)
            items = []
            for group, step, seed, demand, replicate in requests:
                pixels, kernels, flux, low, high = render(cfg, step, rig, seed)
                if mode == "base":
                    baseline[seed] = kernels
                item = tri_session.record(group, str(seed), pixels)
                item.update(setup=block[0], path=block[1], rep=block[2], panel=panel,
                            gap=gap, mode=mode, seed=seed, demand=demand, sample=replicate,
                            flux=flux, low=low, high=high,
                            tv=[tv(a, b) for a, b in zip(baseline[seed], kernels, strict=True)])
                items.append(item)
            result = tri_session.classify_all(items, synthetic=True)
            for row in result["rows"]:
                clean = {k: v for k, v in row.items() if k not in ("cards", "file", "ratios", "error")}
                clean.update(calibrated=int(bool(result["calibration"])))
                data.append(clean)
            if mode == "base" and gap == GAPS[-1]:
                compare_archived(data, archive)
    if len(data) != 230:
        raise ValueError("Wrong block size")
    temp = path.with_suffix(".part")
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    temp.write_bytes(gzip.compress(payload, mtime=0))
    temp.replace(path)
    return path.name, "ok"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    folder = args.out.resolve()
    marker = folder / "frozen.json"
    hashes = fingerprint()
    if folder.exists():
        if not marker.is_file() or json.loads(marker.read_text("utf8")) != hashes:
            raise ValueError("Please use a new output directory")
    else:
        folder.mkdir(parents=True)
        marker.write_text(json.dumps(hashes, indent=2) + "\n", "utf8", newline="\n")
    jobs = sample()
    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, item in enumerate(pool.map(partial(run, folder=folder), jobs), 1):
            print(i, len(jobs), *item, round(time.perf_counter() - start, 1), flush=True)


if __name__ == "__main__":
    main()
