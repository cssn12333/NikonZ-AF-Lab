"""Rebuild the RAW summaries from the corrected v1.1 counts and published grids."""

import csv
from collections import defaultdict
from statistics import mean
from zipfile import ZipFile

from verify import near, read, require, select, total


def build(lab, emit):
    samples = lab / "night-lab/examples"

    def counts(name, source):
        with ZipFile(lab / "release" / (name + ".zip")) as package:
            data = package.read(name + "/strict-counts.csv").decode("utf-8-sig")
        rows = list(csv.DictReader(data.splitlines()))
        require(rows == read(samples / "row-ties" / source), f"strict counts in {name}")
        return rows

    rawpy = counts("Nikon-Row12-CC0-v1.1", "primary.csv") + read(samples / "row-ties/holdout.csv")
    dnglab = counts("Nikon-NEF-Dither-Reproducer-v1.1", "decoder_change.csv")
    archive = select(read(samples / "rows/primary.csv"), model="Z5II")
    reviews = select(read(samples / "rows/holdout.csv"), model="Z5II")
    groups = {
        "archive": {r["id"] + ".NEF" for r in archive},
        "reviews": {r["file"] for r in reviews},
    }
    require([len(v) for v in groups.values()] == [3, 4], "lossless RAW sample sizes")
    category = "Z5II 样片汇总"
    signs = []
    for label, files in groups.items():
        for decoder, rows in (("rawpy", rawpy), ("dnglab", dnglab)):
            subset = [r for r in rows if r["file"] in files]
            require(len(subset) == len(files) == len({r["file"] for r in subset}), decoder)
            for r in subset:
                require(int(r["phase"]) == 9 and total(r, "strict positive ties") == int(r["n"]),
                        "phase 9 tile counts")
                near(100 * int(r["strict"]) / int(r["n"]), r["strict_pct"], 1e-6)
            n, strict, ties, higher = (
                sum(int(r[field]) for r in subset) for field in ("n", "strict", "ties", "positive")
            )
            signs.append(dict(
                cohort=label, decoder=decoder, files=len(files), remainder=9, tiles=n,
                strict=strict, ties=ties, higher=higher, strict_pct=round(100 * strict / n, 6),
                files_passed=sum(r["strict_pass"] == "True" for r in subset),
            ))
    emit("z5ii/row12_strict", "蓝位水平残差的整数判号及解码器对照", category, signs, 4)

    effects = []
    for label, filename in (("archive", "phases.csv"), ("reviews", "holdout_phases.csv")):
        source = read(samples / "rows" / filename)
        rows = select(source, model="Z5II", cfa="B", metric="h1")
        require(len(rows) == 6 * len(groups[label]), "blue row phases")
        for phase in (1, 3, 5, 7, 9, 11):
            subset = select(rows, phase=str(phase))
            require(len(subset) == len(groups[label]) == len({r["id"] for r in subset}), label)
            wins = sum(
                all(float(r["log_contrast"]) < float(other["log_contrast"])
                    for other in rows if other["id"] == r["id"] and other["phase"] != r["phase"])
                for r in subset
            )
            effects.append(dict(
                cohort=label, files=len(subset), remainder=phase,
                mean_reduction_pct=round(mean(float(r["reduction_pct"]) for r in subset), 6),
                files_lowest=wins,
            ))
    emit("z5ii/row12_effects", "六组蓝位行余数的平均残差降幅与最低点计数", category, effects, 12)

    frequencies = defaultdict(list)
    for path in sorted((samples / "spectral/first").glob("*_96.csv")):
        require(path.name.split("_")[0] + ".NEF" in groups["archive"], "spectral input")
        rows = select(read(path), method="log")
        require(len(rows) == 368, "spectral grid size")
        for r in rows:
            m = int(r["m"])
            near(192 / m, r["period_px"], 1e-7)
            frequencies[r["axis"], "p" + r["parity"], m].append(r)
    grid = []
    for (axis, parity, m), rows in sorted(frequencies.items()):
        require(len(rows) == 3, "spectral sample count")
        grid.append(dict(
            axis=axis, parity=parity, m=m, period_px=round(192 / m, 6), files=len(rows),
            mean_R=round(mean(float(r["R"]) for r in rows), 7),
            files_passed=sum(float(r["p_max"]) <= 0.01 for r in rows),
        ))
    emit("z5ii/spectral_grid", "三份归档无损样片的全频点一致性检验", category, grid, 368)

    summary = read(lab / "af-lab/examples/z5/summary.csv")
    projection = [{k: v for k, v in r.items() if not k.startswith("nfview_")} for r in summary]
    require(sum(int(r["observations"]) for r in projection) == 287, "projection count")
    require(sum(int(r["frames"]) for r in projection) == 11, "projection sample size")
    emit("z5ii/projection", "按画幅比较候选对焦点中心的投影差异", category, projection, 4)
