"""Check every paired exposure and summarize the spacing numerical audit."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path

import numpy as np

from .spacing_check import CFG, MODES, GAPS, FRAGILE, sample, schedule, path_for, compare_archived, fingerprint

PANELS = ("fixed", "stress")
NAMES = ("near", "center", "far", "unknown")


def load(folder):
    if json.loads((folder / "frozen.json").read_text("utf8")) != fingerprint():
        raise ValueError("Source hashes differ")
    parsed = []
    for block, panel, archived in sample():
        with gzip.open(path_for(folder, block), "rt", encoding="utf8") as f:
            data = json.load(f)
        compare_archived(data, archived)
        expected = [(g, m, role, seed, d, j) for g in GAPS for m in MODES
                    for role, _, seed, d, j in schedule(block, g)[2]]
        got = [(r["gap"], r["mode"], r["group"], r["seed"], r["demand"], r["sample"]) for r in data]
        if got != expected:
            raise ValueError("Exposure identity or order changed")
        for r in data:
            if (r["panel"] != panel or (r["setup"], r["path"], r["rep"]) != block
                    or r["guarded"] not in NAMES or r["display"] not in (r["guarded"], "unknown")
                    or len(r["flux"]) != 3 or not all(0 < f < 1.001 for f in r["flux"])
                    or len(r["tv"]) != 3 or not all(0 <= d <= 1.000001 for d in r["tv"])
                    or r["mode"] == "base" and any(r["tv"])
                    or not 0 < r["low"] <= r["high"] < 1):
                raise ValueError("Malformed PSF trace")
        parsed.extend(data)
    if len(parsed) != 11040:
        raise ValueError("Incomplete experiment")
    return parsed


def key(r):
    return r["setup"], r["path"], r["rep"]


def fragile(r):
    return r["group"] != "query" and bool(FRAGILE.intersection(r["flags"]))


def blocks(rows):
    by_rig = defaultdict(list)
    for r in rows:
        by_rig[key(r)].append(r)
    result = []
    for (s, p, rep), group in by_rig.items():
        refs = [q for q in group if q["group"] != "query"]
        if len(group) != 23 or len(refs) != 9 or len({r["calibrated"] for r in group}) != 1:
            raise ValueError("Missing references or inconsistent calibration")
        trigger = [r for r in refs if fragile(r)]
        blocked = bool(trigger or not group[0]["calibrated"])
        for r in group:
            expected = "unknown" if blocked or r["flags"] else r["guarded"]
            if r["display"] != expected:
                raise ValueError("Historical display state changed")
        result.append(dict(setup=s, path=p, rep=rep, calibrated=group[0]["calibrated"],
                           fragile=int(bool(trigger)), blocked=int(blocked), fragile_refs=len(trigger),
                           triggers="|".join(str(r["seed"]) for r in trigger),
                           min_flux=min(min(r["flux"]) for r in group)))
    return result


def counts(rows, label):
    totals = Counter()
    for r in rows:
        d = r["demand"]
        prediction = r[label]
        truth = "near" if d > 0 else "far" if d < 0 else "center"
        verdict = ("correct" if prediction == truth else "unknown" if prediction == "unknown"
                   else "held" if prediction == "center" else "opposite")
        totals[verdict] += 1
    return {k: totals[k] for k in ("correct", "opposite", "held", "unknown")}


def group_summary(rows, primary):
    rigs = blocks(rows)
    refs = [r for r in rows if r["group"] != "query"]
    queries = [r for r in rows if r["group"] == "query"]
    sample = {k: [r for r in queries if condition(abs(r["demand"]))]
              for k, condition in (("strong", lambda x: x >= 2), ("small", lambda x: x == 1),
                                   ("zero", lambda x: x == 0))}
    sizes = [len(section) for section in sample.values()]
    n = len(rigs)
    if sizes != [8*n, 4*n, 2*n]:
        raise ValueError("Incorrect denominator")
    measures = {f"{bucket}_{outcome}": count for bucket, subset in sample.items()
                for outcome, count in counts(subset, "display").items()}
    tv = np.asarray([r["tv"] for r in rows])
    mini = [b["min_flux"] for b in rigs]
    return dict(rigs=n, calibrated=sum(b["calibrated"] for b in rigs),
                fragile_blocks=sum(b["fragile"] for b in rigs), blocked=sum(b["blocked"] for b in rigs),
                ref_frames=len(refs), ref_fragile=sum(fragile(r) for r in refs),
                ref_localization_fails=sum(r["reason"] == "localization" for r in refs),
                min_flux=round(min(mini), 9), blocks_below_98=sum(f < .98 for f in mini),
                psf_count=tv.size, tv_median=round(float(np.median(tv)), 9),
                tv_p95=round(float(np.quantile(tv, .95)), 9), tv_max=round(float(tv.max()), 9),
                strong_n=sizes[0], small_n=sizes[1], zero_n=sizes[2], **measures,
                four_pass=int(measures["strong_correct"] * 10 >= 9 * sizes[0]
                              and measures["strong_opposite"] * 100 <= sizes[0]
                              and measures["zero_opposite"] * 20 <= sizes[2]
                              and measures["zero_unknown"] * 10 <= sizes[2]) if primary else "")


def compare(before, after, method):
    def indexed(rows):
        return {(key(r), r["seed"]): r for r in rows}
    source, target = indexed(before), indexed(after)
    if source.keys() != target.keys() or len(source) != len(before) or len(target) != len(after):
        raise ValueError("Incomplete or duplicated matches")
    ref0 = {key(r) for r in before if fragile(r)}
    ref1 = {key(r) for r in after if fragile(r)}
    delta = Counter()
    affected = set()
    n = 0
    for k, a in source.items():
        b = target[k]
        if (a["group"], a["demand"], a["sample"]) != (b["group"], b["demand"], b["sample"]):
            raise ValueError("Pair identity changed")
        if a["group"] != "query":
            delta["ref_flags_changed"] += set(a["flags"]) != set(b["flags"])
            continue
        n += 1
        u, v = a[method], b[method]
        if u == v:
            continue
        affected.add(key(a))
        step = abs(a["demand"])
        delta["strong" if step >= 2 else "small" if step else "zero"] += 1
        kind = ("recovered" if u == "unknown" else "lost" if v == "unknown" else
                "reversed" if {u, v} == {"near", "far"} else "center_sign")
        delta[kind] += 1
    names = ("strong", "small", "zero", "recovered", "lost", "reversed", "center_sign", "ref_flags_changed")
    changed = sum(delta[k] for k in names[:3])
    if changed != sum(delta[k] for k in names[3:7]):
        raise ValueError("Mismatched transition totals")
    return dict(queries=n, changed=changed, affected_blocks=len(affected),
                fragile_removed=len(ref0 - ref1), fragile_added=len(ref1 - ref0),
                **{k: delta[k] for k in names})

def trace(r):
    item = {k: r[k] for k in ("panel", "setup", "path", "rep", "gap", "mode", "group", "seed",
                               "demand", "sample", "calibrated", "guarded", "display", "reason")}
    item["flags"] = "|".join(r["flags"])
    for key0 in ("flux", "tv"):
        for card, val in zip(("left", "middle", "right"), r[key0], strict=True):
            item[key0 + "_" + card] = round(val, 10)
    item.update(step_min=round(r["low"], 10), step_max=round(r["high"], 10))
    return item


def csv_bytes(rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def summarize(data):
    tables = defaultdict(list)
    by = defaultdict(list)
    for r in data:
        by[r["panel"], r["gap"], r["mode"]].append(r)
    for panel in PANELS:
        for gap in GAPS:
            for mode in MODES:
                group = by[panel, gap, mode]
                common = dict(panel=panel, gap=gap, mode=mode)
                tables["blocks"].extend(dict(**common, **r) for r in blocks(group))
                for setup in ("pooled", *CFG["setups"]):
                    subset = [r for r in group if setup in ("pooled", r["setup"])]
                    stats = group_summary(subset, panel == "fixed" and setup == "pooled")
                    tables["summary"].append(dict(**common, setup=setup, **stats))
            for a, b in CFG["comparisons"]:
                for method in ("display", "guarded"):
                    diff = compare(by[panel, gap, a], by[panel, gap, b], method)
                    tables["changes"].append(dict(panel=panel, gap=gap, before=a, after=b, method=method, **diff))
    for mode, (length, grid, extent) in MODES.items():
        subset = [r for r in data if r["mode"] == mode]
        low, high = min(r["low"] for r in subset), max(r["high"] for r in subset)
        tables["sampling"].append(dict(mode=mode, pupil_diameter=length, grid=grid, extent=extent,
                kernel_width=4*extent+1, step_min=round(low, 9), step_max=round(high, 9),
                positive_support_min=round((grid//2-1)*low, 9), positive_support_max=round((grid//2-1)*high, 9)))
    return tables


def export(folder, dest):
    data = load(folder)
    tables = summarize(data)
    report = dict(synthetic=True, renderings=len(data), blocks=len({key(r) for r in data}),
                  base_queries=sum(r["mode"] == "base" and r["group"] == "query" for r in data),
                  references=sum(r["group"] != "query" for r in data),
                  queries=sum(r["group"] == "query" for r in data),
                  psf_total=3*len(data),
                  analysis_sha256=hashlib.sha256(Path(__file__).read_text("utf8").encode()).hexdigest())
    dest.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        (dest / (name + ".csv")).write_bytes(csv_bytes(rows))
    (dest / "trace.csv.gz").write_bytes(gzip.compress(csv_bytes([trace(r) for r in data]), mtime=0))
    (dest / "frozen.json").write_bytes((folder / "frozen.json").read_bytes())
    (dest / "result.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    print(export(args.run, args.out))


if __name__ == "__main__":
    main()
