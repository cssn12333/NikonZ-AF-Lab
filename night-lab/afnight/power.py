"""Single-thread simulation for paired static AF-ON planning. No empirical fit."""
from __future__ import annotations

import argparse
import csv
import hashlib
from itertools import product
import json
import os
from pathlib import Path

if __name__ == "__main__":
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"

import numpy as np
import scipy
from .power_core import Model, effective_frames, evaluate

DESIGN = Path(__file__).resolve().parents[1]/"examples"/"power"/"design.json"
DIGEST = "661fa35be5b61da85e132f0a29757f11a8c712532c5c41d907d168dca7f8bbf7"


def design():
    # Normalize any checkout-specific newlines back to the originally recorded bytes.
    data = DESIGN.read_text("utf-8").removesuffix("\n").encode("utf-8")+b"\r\n"
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("设计记录已变化，不沿用原始模拟设定")
    return json.loads(data)


def stationary(plan, reps):
    config = plan["base"]
    for b, rho, d in product(config["b"], config["rho"], config["delta"]):
        model = Model("grid", b, rho, d, config["n_per_run"])
        yield from evaluate(model, config["pairs"], reps, plan["seed"])


def budget(plan, reps):
    config = plan["budget"]
    for k, n in config["total_140"] + config["total_560"]:
        for rho, name in product(config["rho"], ("stationary", "delayed")):
            model = Model(name, config["b"], rho, config["delta"], n)
            yield from evaluate(model, [k], reps, plan["seed"])


def stress(plan, reps):
    config = plan["diagnostics"]
    for k, d in product(config["pairs"], config["delta"]):
        for name in ("iid", "alternating", "drift_coin", "drift_alternating", "drift_all_AB",
                     "missing20", "selection", "day"):
            rho = 0.0 if name == "iid" else config["rho"]
            missing = {"iid": 0., "missing20": .2}.get(name, .05)
            model = Model(name, config["b"], rho, d, config["n_per_run"], missing)
            yield from evaluate(model, [k], reps, plan["seed"])


def validation(plan, reps):
    config = plan["holdout"]
    for b, rho, d, k in product(config["b"], config["rho"], config["delta"], config["pairs"]):
        model = Model("holdout", b, rho, d, config["n_per_run"], config["missing"])
        yield from evaluate(model, [k], reps, config["seed"])


def thresholds(grid):
    """Report only the first tested size above target; gaps and reversals remain in grid.csv."""
    for b, rho in sorted({(r["b"], r["rho"]) for r in grid}):
        group = [r for r in grid if (r["b"], r["rho"]) == (b, rho)]
        for level, field, index in [("pairs", "delta", "pairs"), ("delta", "pairs", "delta")]:
            for fixed in sorted({r[field] for r in group}):
                if field == "delta" and fixed == 0:
                    continue
                data = sorted([r for r in group if r[field] == fixed], key=lambda r: r[index])
                eligible = [r for r in data if r["sign"] >= .8]
                target = eligible[0] if eligible else None
                yield dict(b=b, rho=rho, seek=level, fixed=fixed, largest_checked=data[-1][index],
                           first80=target[index] if target else None,
                           at_first=target["sign"] if target else None,
                           later_below=sum(r[index] > target[index] and r["sign"] < .8
                                           for r in data) if target else None)


def write_table(path, rows):
    if path.is_symlink():
        raise ValueError("拒绝覆盖符号链接")
    with path.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description="按冻结的假设模拟 AF-ON 配对、顺序与预算。未使用相机实测。")
    parser.add_argument("--out", type=Path, required=True, help="写入或更新模拟表的目录")
    parser.add_argument("--stage", choices=("main", "holdout", "both"), default="both")
    args = parser.parse_args(argv)
    plan = design()
    reps = plan["repetitions"]
    args.out.mkdir(exist_ok=True, parents=True)
    if args.stage != "holdout":
        grid = []
        for name, func in (("grid", stationary), ("budget", budget), ("stress", stress)):
            print(f"{name} · {reps}", flush=True)
            rows = list(func(plan, reps))
            write_table(args.out/(name+".csv"), rows)
            if name == "grid":
                grid = rows
        write_table(args.out/"thresholds.csv", list(thresholds(grid)))
    if args.stage != "main":
        print(f"holdout · {reps}", flush=True)
        write_table(args.out/"holdout.csv", list(validation(plan, reps)))
    meta = dict(design_sha256=DIGEST, numpy=np.__version__, scipy=scipy.__version__, reps=reps,
                simulated=True, max_mcse=.5/np.sqrt(reps),
                effective_frames_14={str(r): round(effective_frames(14, r), 5) for r in plan["base"]["rho"]})
    if (args.out/"summary.json").is_symlink():
        parser.error("拒绝覆盖符号链接")
    (args.out/"summary.json").write_text(json.dumps(meta, indent=2)+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
