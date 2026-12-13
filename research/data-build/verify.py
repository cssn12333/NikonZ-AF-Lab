"""Shared readers, numerical checks and cross-table validation."""

import csv
import json


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def near(left, right, tolerance=1e-5):
    require(abs(float(left) - float(right)) < tolerance, f"{left} differs from {right}")


def select(rows, **filters):
    return [r for r in rows if all(r[k] == v for k, v in filters.items())]


def total(row, fields):
    return sum(int(row[k]) for k in fields.split())


def z8_audit(tables):
    for r in tables["z8/direction"]:
        require(total(r, "low_n high_n") == int(r["n"]), "direction pair count")
        require(total(r, "higher tied lower") == int(r["comparable"]), "comparable bursts")
        if r["pooled_pp"]:
            high = int(r["high_y"]) / int(r["high_n"])
            low = int(r["low_y"]) / int(r["low_n"])
            near(r["pooled_pp"], 100 * (high - low))

    for r in tables["z8/review"]:
        require(total(r, "actions no_candidate") == int(r["proposed"]), "review proposals")
        require(total(r, "no_second checked") == int(r["actions"]), "review actions")
        for cost in (1, 5):
            require(int(r[f"U{cost}"]) == int(r["V"]) - cost * int(r["P"]), "review costs")

    def key(row):
        return row["outcome"], row["split"], row["penalty"]

    metrics = {(key(r), r["model"]): r for r in tables["z8/metrics"]}
    for r in tables["z8/gains"]:
        left = metrics[key(r), r["left"]]
        right = metrics[key(r), r["right"]]
        for prefix in ("", "burst_"):
            field = prefix + "brier"
            near(r[prefix + "gain"], float(left[field]) - float(right[field]), 2.1e-9)
    for r in tables["z8/metrics"]:
        near(r["observed"], int(r["events"]) / int(r["n"]))
        if r["split"] == "group":
            bins = select(tables["z8/calibration"], outcome=r["outcome"], model=r["model"])
            for field in ("events", "n"):
                require(sum(int(z[field]) for z in bins) == int(r[field]), f"calibration {field}")


def audit(tables):
    require(len(tables) == 46 and sum(map(len, tables.values())) == 1862, "table size")
    z8_audit(tables)
    for r in tables["z5ii/row12_strict"]:
        require(total(r, "strict ties higher") == int(r["tiles"]), "strict sign count")
        near(r["strict_pct"], int(r["strict"]) * 100 / int(r["tiles"]))

    for r in tables["motion/compare"]:
        n = int(r["shots"]) * int(r["draws"])
        require(n == int(r["total"]), "motion exposures")
        for field, left, right in (
            ("baseline_pp", "sec28", "sec56"),
            ("cross_pp", "lead28", "sec56"),
            ("same_pp", "lead28", "lead56"),
        ):
            near(r[field], 100 * (int(r[left]) - int(r[right])) / n)
    for name in ("wave", "witness", "spacing"):
        for r in tables["model/" + name]:
            require(total(r, "correct wrong_direction held_center unknown") == int(r["total"]), name)
    for name in ("adaptive", "robust"):
        for r in tables["model/" + name]:
            require(total(r, "hits near_miss far_miss") == int(r["n"]), name)
    for r in tables["model/baseline"]:
        require(total(r, "hits near_misses far_misses") == int(r["visible"]), "baseline")

    for variant, expected in (("stock", 2498), ("trial", 0)):
        part = select(tables["tools/exiftool-burst-enumeration"], variant=variant)
        require(sum(int(r["tested"]) for r in part) == 39996, "ExifTool test count")
        require(sum(int(r["missing"]) for r in part) == expected, "ExifTool missing count")
        for r in part:
            require(total(r, "exact missing wrong") == int(r["tested"]), "ExifTool outcomes")

    for r in tables["optics/axial-defocus"]:
        u, f, aperture = (float(r[k]) for k in ("object_mm", "focal_mm", "f_number"))
        for mm in (2, 5, 10, 20, 50):
            for direction, sign in (("toward", -1), ("away", 1)):
                diameter = f**2 * mm / (aperture * (35.9 / 6048) * (u - f) * (u + sign * mm))
                near(r[f"{direction}_{mm}mm_px"], diameter)
