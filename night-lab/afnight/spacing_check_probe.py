"""Post hoc trace of the NEAR references at the one recovered block. No new cases."""
from __future__ import annotations

import argparse
import csv
import gzip
from pathlib import Path

from . import spacing_check as audit
from .spacing_check_stats import csv_bytes


def detail(trace):
    key = (0, 2, 11)
    gap = 6
    cfg, rig, requests = audit.schedule(key, gap)
    with gzip.open(trace, "rt", encoding="utf8") as f:
        stored = {(row["mode"], int(row["seed"])): row for row in csv.DictReader(f)
                  if int(row["gap"]) == gap and row["group"] == "NEAR"
                  and tuple(int(row[k]) for k in ("setup", "path", "rep")) == key}
    if len(stored) != 15:
        raise ValueError("Incomplete reference trace")
    rows = []
    for mode in audit.MODES:
        render = audit.renderer(mode)
        for group, step, seed, _, j in requests:
            if group != "NEAR":
                continue
            pixels, _, fractions, _, _ = render(cfg, step, rig, seed)
            record = audit.tri_session.record(group, str(seed), pixels)
            saved = stored[mode, seed]
            result = dict(mode=mode, seed=seed, sample=j)
            for card, side, flux in zip(record["cards"], ("left", "middle", "right"), fractions, strict=True):
                if abs(float(saved["flux_" + side]) - flux) > 1e-9 or saved["flags"] != "|".join(record["flags"]):
                    raise ValueError("Trace replay mismatch")
                result["edge_" + side] = round(card["edge"], 8)
                result["flags_" + side] = "|".join(card["flags"])
            rows.append(result)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, default=audit.PLAN.with_name("trace.csv.gz"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    audit.wave.cv2.setNumThreads(1)
    rows = detail(args.trace)
    with args.out.open("xb") as stream:
        stream.write(csv_bytes(rows))


if __name__ == "__main__":
    main()
