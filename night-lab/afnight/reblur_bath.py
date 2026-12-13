"""Post hoc check of relative blur on the University of Bath USAF optical stack."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

import numpy as np

from . import reblur, stack_source as source
from .stack_metric import tenengrad


HERE = Path(__file__).resolve().parents[1] / "examples/reblur-bath"
PLAN_HASH = "68ba5ab879571be8633e1a0116c5d18c124a92de5aa7275cafb6bf22b4a351d2"
SHAPES = ("round", "line", "none", "unknown")
REASONS = ("texture", "translation", "model", "gain", "shape")


def digest(path):
    return sha256(path.read_text(encoding="utf-8").encode()).hexdigest()


def checked_plan():
    if digest(HERE / "plan.json") != PLAN_HASH:
        raise ValueError("分析口径指纹不符")
    plan = json.loads((HERE / "plan.json").read_text("utf-8"))
    for name, expected in plan["frozen_lf_sha256"].items():
        if digest(Path(__file__).with_name(name)) != expected:
            raise ValueError("模块指纹不符 " + name)
    spec = plan["source"]
    levels = sorted(i for group in plan["groups"].values() for i in group)
    if (source.SOURCES["USAF.zip"][2] != spec["sha256"] or
            source.STAGES[spec["reference_level"]-1] != spec["reference_z"] or
            list(source.REFERENCE) != spec["range_z"] or
            levels != [i for i in range(1, 21) if i != spec["reference_level"]]):
        raise ValueError("档案或对照级次不符")
    return plan


def reduce_blocks(image, factor):
    if factor == 1:
        return image
    h, w = image.shape
    if h % factor or w % factor:
        raise ValueError("不完整的缩采样块")
    blocks = image.reshape(h // factor, factor, w // factor, factor)
    return np.rint(blocks.mean(axis=(1, 3))).astype(np.uint8)


def centers(shape, grid):
    h, w = shape
    def axis(length, base, count):
        edge = grid["margin"]
        return [round(round(edge + (base-2*edge)*j/(count-1)) * length / base)
                for j in range(count)]
    xs = axis(w, grid["base_width"], grid["columns"])
    ys = axis(h, grid["base_height"], grid["rows"])
    if min(xs[0], ys[0], w-xs[-1], h-ys[-1]) < 34:
        raise ValueError("取样框越界")
    return [(x, y) for y in ys for x in xs]


def patch(image, xy):
    x, y = xy
    return image[y-34:y+34, x-34:x+34]


def half_drop(base, current):
    return int(2 * current <= base) if base > 0 else None


def measure(archive, plan):
    series = {s[-2:]: source.series(archive, s) for s in source.BATH}
    ref = plan["source"]["reference_level"]
    refs = {k: source.gray(archive, s, ref-1) for k, s in series.items()}
    pos = {}
    base = {}
    for scale, factor in plan["scales"].items():
        image = reduce_blocks(refs[scale[:2]], factor)
        pos[scale] = centers(image.shape, plan["grid"])
        points = [patch(image, xy) for xy in pos[scale]]
        base[scale] = [(p, tenengrad(reblur.crop(p, 32))) for p in points]
    keep = [int(np.std(reblur.crop(p, 32)) >= 8) for p, _ in base["SD"]]
    groups = {level: name for name, levels in plan["groups"].items() for level in levels}
    for level in sorted(groups):
        if level == ref:
            raise ValueError("不允许拿参考图自比")
        for camera, item in series.items():
            frame = source.gray(archive, item, level-1)
            for scale, factor in plan["scales"].items():
                if scale[:2] != camera:
                    continue
                image = reduce_blocks(frame, factor)
                for i, xy in enumerate(pos[scale]):
                    p, t = base[scale][i]
                    q = patch(image, xy)
                    result = reblur.read(p, q)
                    current = tenengrad(reblur.crop(q, 32))
                    yield dict(level=level, z=item.labels[level-1], group=groups[level],
                               scale=scale, site=i+1, selected=keep[i], x=xy[0], y=xy[1],
                               shape=result.shape, reason=result.reason, kernel=result.kernel,
                               dx=result.dx, dy=result.dy, t_ref=t, t_obs=current,
                               t_drop=half_drop(t, current))


def counts(rows):
    cases = Counter(r["shape"] for r in rows)
    abstain = Counter(r["reason"] for r in rows if r["shape"] == "unknown")
    shifts = [float(np.hypot(r["dx"], r["dy"])) for r in rows if r["dx"] is not None]
    if set(cases) - set(SHAPES) or set(abstain) - set(REASONS):
        raise ValueError("未登记的输出类别")
    return dict(n=len(rows), **{s: cases[s] for s in SHAPES},
                **{"u_"+s: abstain[s] for s in REASONS},
                t_drop=sum(r["t_drop"] == 1 for r in rows),
                t_unknown=sum(r["t_drop"] is None for r in rows),
                shift_n=len(shifts), shift_median_px=round(median(shifts), 4) if shifts else "")


def direction(near, far):
    if not near["n"] or not far["n"]:
        return "unevaluable"
    more_round = far["round"] * near["n"] > near["round"] * far["n"]
    more_none = near["none"] * far["n"] > far["none"] * near["n"]
    return "pass" if more_round and more_none else "fail"


def summarize(rows, plan):
    groups = plan["groups"]
    scales = plan["scales"]
    grid = plan["grid"]
    size = grid["rows"] * grid["columns"]
    by = defaultdict(list)
    for r in rows:
        by[r["scale"], r["level"]].append(r)
    expected = {(s, level) for s in scales for g in groups.values() for level in g}
    if set(by) != expected:
        raise ValueError("缺少或多出比较级次")
    mask = [r["selected"] for r in by["SD", 1]]
    for v in by.values():
        if ([r["site"] for r in v] != list(range(1, size+1)) or
                [r["selected"] for r in v] != mask):
            raise ValueError("测点或分母改变")
    summary, levels, transitions = [], [], []
    verdict = {}
    for cohort in ("selected", "all"):
        batch = {k: [r for r in v if cohort == "all" or r["selected"]] for k, v in by.items()}
        for scale in scales:
            aggs = {}
            for name, group in groups.items():
                total = counts([r for level in group for r in batch[scale, level]])
                summary.append(dict(cohort=cohort, scale=scale, group=name, **total))
                aggs[name] = total
                for level in group:
                    levels.append(dict(cohort=cohort, scale=scale, group=name, level=level,
                                       z=source.STAGES[level-1], **counts(batch[scale, level])))
            if cohort == "selected":
                verdict[scale] = direction(aggs["near"], aggs["far"])
        for name, group in groups.items():
            pairs = Counter((a["shape"], b["shape"]) for level in group
                            for a, b in zip(batch["HD", level], batch["HD4", level], strict=True))
            for s in SHAPES:
                transitions.append(dict(cohort=cohort, group=name, hd=s,
                                        **{"hd4_"+t: pairs[s, t] for t in SHAPES}))
    check = dict(plan_lf_sha256=PLAN_HASH, sites=size, selected_sites=sum(mask),
                 comparisons=len(rows), direction=verdict)
    return {"summary": summary, "levels": levels, "transitions": transitions}, check


def write(path, rows):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(data, out, details=False):
    plan = checked_plan()
    if out.resolve().is_relative_to(HERE.resolve()):
        raise ValueError("输出请另选目录")
    reblur.cv2.setNumThreads(1)
    with source.archive(data / "USAF.zip") as z:
        rows = list(measure(z, plan))
    tables, check = summarize(rows, plan)
    checked_plan()
    out.mkdir(parents=True, exist_ok=True)
    for name, values in tables.items():
        write(out / (name+".csv"), values)
    (out / "check.json").write_text(json.dumps(check, indent=2)+"\n", encoding="utf-8", newline="\n")
    if details:
        write(out / "details.csv.gz", rows)
    return check


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True, help="含 Bath USAF.zip 的目录")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--details", action="store_true", help="另存逐位置与逐帧的压缩表")
    a = p.parse_args()
    print(run(a.data, a.out, a.details))


if __name__ == "__main__":
    main()
