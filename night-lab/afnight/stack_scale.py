"""Exploratory follow-up to the frozen optical-stack study. No parameter fitting."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import numpy as np

from .stack_metric import METRICS, measures, regions
from .stack_source import BATH, DEV, HELD, REFERENCE, archive, gray, series


def block_mean(image, k):
    h, w = image.shape
    if k <= 0 or h % k or w % k:
        raise ValueError("方块边长必须整除图像尺寸")
    return image.reshape(h//k, k, w//k, k).mean(axis=(1, 3), dtype=np.float32)


def spatial_fields(y):
    yield "native", y
    for k in (2, 4, 8):
        yield f"mean{k}", block_mean(y, k)
    for v in range(4):
        for u in range(4):
            yield f"point4_{v}{u}", y[v::4, u::4]


def spatial(data):
    """Average and decimate the same HD frame. Check all 16 phases of pure 4x decimation."""
    results, curves = [], []
    with archive(data/"USAF.zip") as z:
        for scene in BATH:
            stack = series(z, scene)
            values = {}
            for i, position in enumerate(stack.labels):
                y = gray(z, stack, i)
                variants = spatial_fields(y) if scene == "USAF_HD" else [("native", y)]
                for tag, field in variants:
                    score = measures(field)
                    values.setdefault(tag, []).append(score)
                    if not tag.startswith("point"):
                        curves.append(dict(scene=scene, scale=tag, z=position, index=i+1,
                                           mean=round(float(field.mean(dtype=np.float64)), 5),
                                           **{k: round(v, 10) for k, v in zip(METRICS, score)}))
            for tag, matrix in values.items():
                for col, m in enumerate(METRICS):
                    scores = np.array(matrix)[:, col]
                    peak = int(scores.argmax())
                    label = stack.labels[peak]
                    inside = [v for v, pos in zip(scores, stack.labels) if REFERENCE[0] <= pos <= REFERENCE[1]]
                    results.append(dict(scene=scene, scale=tag, metric=m, peak=peak+1, z=label,
                                        in_interval=int(REFERENCE[0] <= label <= REFERENCE[1]),
                                        near95=int(np.sum(scores >= .95*scores.max())),
                                        best_inside_over_peak=round(float(max(inside)/scores.max()), 8)))
    return results, curves


def local(data):
    """Counterfactual: select by full frame and inspect score retained inside each fixed region."""
    result = []
    with archive(data/"sony.zip") as z:
        for scene in DEV+HELD:
            stack = series(z, scene)
            whole, parts = [], {}
            for i in range(len(stack.labels)):
                y = gray(z, stack, i)
                whole.append(measures(y))
                for k, (x, top, w, h) in regions(*y.shape).items():
                    parts.setdefault(k, []).append(measures(y[top:top+h, x:x+w]))
            for j, metric in enumerate(METRICS):
                selected = int(np.argmax(np.array(whole)[:, j]))
                for region, scores in parts.items():
                    curve = np.array(scores)[:, j]
                    best = int(np.argmax(curve))
                    loss = 1-float(curve[selected]/curve[best]) if curve[best] > 0 else None
                    result.append(dict(scene=scene, metric=metric, region=region,
                                       global_index=selected+1, local_index=best+1,
                                       global_m=round(stack.labels[selected], 5),
                                       local_m=round(stack.labels[best], 5),
                                       loss=round(loss, 7) if loss is not None else None,
                                       lost_gt5=int(loss > .05) if loss is not None else None))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="追加检查同一组 HD 标靶的采样尺度，以及 Sony 的整图与局部峰位。")
    parser.add_argument("--data", type=Path, required=True, help="存有两份已校验的原始研究包")
    parser.add_argument("--out", type=Path, required=True, help="写入或更新 scale.csv、profiles.csv、local.csv")
    args = parser.parse_args(argv)
    try:
        scale, profiles = spatial(args.data)
        tables = {"scale.csv": scale, "profiles.csv": profiles, "local.csv": local(args.data)}
        args.out.mkdir(parents=True, exist_ok=True)
        for name, rows in tables.items():
            path = args.out / name
            if path.is_symlink():
                raise ValueError("禁止写入符号链接")
            with path.open("w", encoding="utf-8", newline="") as fp:
                writer = csv.DictWriter(fp, list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"已更新三张追加分析表 {args.out}")


if __name__ == "__main__":
    main()
