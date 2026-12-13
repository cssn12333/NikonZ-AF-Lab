"""Reproducible optical stack stress study. See docs/stack.md for evidence boundaries."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import median
from zipfile import BadZipFile

import numpy as np
import PIL
import scipy

from .stack_metric import CASES, METRICS, SCHEDULE, SEEDS, compare, measures, regions, variants
from .stack_source import (BATH, DEV, HELD, PLAN_HASH, REFERENCE, SOURCES, archive,
                           gray, series, sources)


def rounded(row):
    return {k: round(float(v), 10) if isinstance(v, (float, np.floating)) else v
            for k, v in row.items()}


def summarize(result):
    shifts = [r["shift"] for r in result]
    physical = [r["label_shift"] for r in result]
    losses = [r["loss"] for r in result if r["loss"] is not None]
    return dict(trials=len(result), regions=len({(r["scene"], r["region"]) for r in result}),
                same=sum(s == 0 for s in shifts), within1=sum(s <= 1 for s in shifts),
                median_shift=median(shifts), p90_shift=int(np.percentile(shifts, 90, method="higher")),
                max_shift=max(shifts), median_label_shift=median(physical),
                loss_n=len(losses), median_loss=median(losses) if losses else None,
                lost_gt5=sum(x > .05+1e-12 for x in losses))


def measurements(z, item):
    """Keep numerical scores, never a stack of full-size images or derived rasters."""
    n = len(item.labels)
    scene_id = (BATH+DEV+HELD).index(item.scene)
    scores = {}
    means = defaultdict(list)
    deviations = defaultdict(list)
    for i in range(n):
        y = gray(z, item, i)
        if i == 0:
            centers = regions(*y.shape)
            centers["full"] = (0, 0, y.shape[1], y.shape[0])
            for name in centers:
                schedule = SCHEDULE if name != "full" or item.scene == "USAF_SD" else [("clean", 0)]
                scores[name] = {key: np.empty((n, len(METRICS))) for key in schedule}
        for case, seed, field in variants(y, scene_id, i, n):
            for name, (x, top, width, height) in centers.items():
                if (case, seed) not in scores[name]:
                    continue
                roi = field[top:top+height, x:x+width]
                if case == "clean":
                    means[name].append(float(np.mean(roi)))
                    deviations[name].append(float(np.std(roi)))
                scores[name][case, seed][i] = measures(roi)
    return centers, scores, means, deviations


def evaluate(z, item, detailed=False):
    centers, scores, means, deviations = measurements(z, item)
    info = dict(scene=item.scene, split=item.split, unit=item.unit, n=len(item.labels),
                skipped=list(item.skipped), first=item.labels[0], last=item.labels[-1])
    local, full, comparisons, curves = [], [], [], []
    for name, values in scores.items():
        base = values["clean", 0]
        is_full = name == "full"
        eligible = max(deviations[name]) >= 8 and median(means[name]) >= 8
        x, y, width, height = centers[name]
        common = dict(scene=item.scene, split=item.split, unit=item.unit, region=name)
        if detailed:
            for i, line in enumerate(base):
                curves.append(dict(**common, index=i+1, label=item.labels[i], **dict(zip(METRICS, line))))
        peaks = np.argmax(base, axis=0)
        record = dict(**common, x=x, y=y, w=width, h=height, n=len(base),
                      median_mean=median(means[name]), max_sd=max(deviations[name]),
                      eligible=int(eligible), span=int(np.ptp(peaks)))
        for j, metric in enumerate(METRICS):
            peak = int(peaks[j])
            record[f"{metric}_index"] = peak + 1
            record[f"{metric}_label"] = item.labels[peak]
            record[f"{metric}_near95"] = int(np.sum(base[:, j] >= .95*base[peak, j]))
            record[f"{metric}_boundary"] = int(peak == 0 or peak == len(base)-1)
            for (case, seed), matrix in values.items():
                if not is_full and case == "clean":
                    continue
                delta = compare(base[:, j], matrix[:, j], item.labels)
                row = dict(**common, eligible=int(eligible), case=case, seed=seed, metric=metric, **delta)
                if is_full:
                    row["in_reference"] = (int(REFERENCE[0] <= delta["label_test"] <= REFERENCE[1])
                                           if item.scene in BATH else None)
                    full.append(row)
                else:
                    comparisons.append(row)
        local.append(record)
    kept = [x for x in local if x["region"] != "full" and x["eligible"]]
    info.update(eligible=len(kept), span_le1=sum(r["span"] <= 1 for r in kept),
                median_span=median(r["span"] for r in kept) if kept else None,
                edge_peaks={m: sum(r[f"{m}_boundary"] for r in kept) for m in METRICS},
                median_near95={m: median(r[f"{m}_near95"] for r in kept) if kept else None
                               for m in METRICS})
    return info, local, full, comparisons, curves


def stress_table(rows):
    bins = defaultdict(list)
    for row in rows:
        for group in ("all", "eligible"):
            if group == "eligible" and not row["eligible"]:
                continue
            for level, key in (("scene", row["scene"]), ("split", row["split"])):
                k = (level, key, row["unit"], group, row["case"], row["metric"])
                bins[k].append(row)
    return [dict(level=level, key=k, unit=unit, group=group, case=case, metric=m,
                 **summarize(data))
            for (level, k, unit, group, case, m), data in sorted(bins.items())]


def compute(folder, split="all", fetch=False, detailed=False, progress=None):
    summary = dict(plan_sha256=PLAN_HASH, split=split,
                   versions=dict(numpy=np.__version__, scipy=scipy.__version__, pillow=PIL.__version__),
                   sha256={}, seeds=SEEDS, cases=CASES, manual_interval_z=REFERENCE, scenes=[])
    roi_rows, full_rows, trials, clean = [], [], [], []
    for filename, selected in sources(split):
        with archive(folder/filename, fetch) as z:
            summary["sha256"][filename] = SOURCES[filename][2]
            for scene in selected:
                if progress:
                    progress(scene)
                item = series(z, scene)
                info, region, full, rows, curves = evaluate(z, item, detailed)
                summary["scenes"].append(info)
                roi_rows.extend(region)
                full_rows.extend(full)
                trials.extend(rows)
                clean.extend(curves)
    tables = {"regions.csv": roi_rows, "full.csv": full_rows, "stress.csv": stress_table(trials)}
    if detailed:
        tables.update({"trials.csv": trials, "curves.csv": clean})
    return summary, tables


def save(out, summary, tables):
    out.mkdir(parents=True, exist_ok=True)
    for name in [*tables, "summary.json"]:
        if (out/name).is_symlink():
            raise ValueError(f"输出不能是符号链接 {name}")
    for name, rows in tables.items():
        with (out/name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(map(rounded, rows))
    (out/"summary.json").write_text(json.dumps(summary, allow_nan=False, indent=2)+"\n",
                                    encoding="utf-8", newline="\n")


def main(argv=None):
    p = argparse.ArgumentParser(description="验证真实光学焦栈上的四种清晰度指标。默认仅用已校验的本地数据。")
    p.add_argument("--data", type=Path, required=True, help="USAF.zip 和 sony.zip 所在目录")
    p.add_argument("--out", type=Path, required=True, help="写入或更新 CSV 与汇总 JSON 的目录")
    p.add_argument("--split", choices=["all", "development", "holdout"], default="all",
                   help="development 调用标靶及 Sony 前两场景，holdout 只用后两场景")
    p.add_argument("--details", action="store_true", help="另存逐测区的分数曲线及峰位偏移，不保存照片")
    p.add_argument("--fetch", action="store_true", help="补取缺失的公开研究压缩包，合计约 94 MB，不下载其他内容")
    args = p.parse_args(argv)
    try:
        summary, tables = compute(args.data, args.split, args.fetch, args.details,
                                  progress=lambda scene: print(f"正在计算 {scene}", flush=True))
        save(args.out, summary, tables)
    except (OSError, ValueError, BadZipFile) as exc:
        p.error(str(exc))
    print(f'已完成 {len(summary["scenes"])} 个序列。输出目录 {args.out}')


if __name__ == "__main__":
    main()
