"""Compare paired outdoor AF-C runs on a common clock. No network or third-party scores."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import json
from pathlib import Path
import re
from statistics import mean, median

FIELDS = ("protocol", "pair", "arm", "frame", "t_ms", "grade")
GRADES = {"S", "U", "F", "?"}
# S = strict, U = soft but usable, F = unusable, ? = unjudgeable.
# A dedicated NONE row records a known zero-exposure run, not missing paperwork.


def load(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("列名与顺序须为 " + ",".join(FIELDS))
        data = list(reader)
    runs = defaultdict(list)
    if not data or len({r["protocol"] for r in data}) != 1:
        raise ValueError("每份表只允许一个非空的拍摄方案")
    for r in data:
        if (None in r or None in r.values() or r["arm"] not in ("A", "B") or
                not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", r[k])
                        for k in ("protocol", "pair"))):
            raise ValueError("检查列数、方案和配对编号及 A/B 组名")
        key = (r["pair"], r["arm"])
        if r["grade"] == "NONE" and r["frame"] == r["t_ms"] == "":
            runs[key].append(None)
        elif (r["grade"] in GRADES and r["frame"].isascii() and r["frame"].isdigit()
              and r["t_ms"].isascii() and r["t_ms"].isdigit()):
            runs[key].append((int(r["frame"]), int(r["t_ms"]), r["grade"]))
        else:
            raise ValueError(f"{key} 帧编号、毫秒时刻或等级有误")
    for (pair, arm), rows in runs.items():
        if (pair, "A" if arm == "B" else "B") not in runs:
            raise ValueError(f"缺少 {pair} 的配对趟，不自动当作零拍摄")
        if rows == [None]:
            rows.clear()
        elif None in rows:
            raise ValueError("NONE 需单独占一趟")
    return data[0]["protocol"], runs


def rate(n, d):
    return Fraction(n, d) if d else None


def run(rows, duration, bins):
    """Select the nearest exposure to each interval center, breaking ties in favor of the earlier frame."""
    if not 1 <= bins <= min(duration, 1000):
        raise ValueError("需满足 1 ≤ 分段数 ≤ 时长毫秒数，分段数至多 1000")
    selected = {}
    streak = longest = 0
    for i, (index, t, grade) in enumerate(rows, 1):
        if (index != i or t < 0 or t >= duration or (i > 1 and t < rows[i-2][1])
                or grade not in GRADES):
            raise ValueError("每趟帧号须从 1 连续递增，时刻须在窗口内且非递减，等级须有效")
        streak = streak+1 if grade in ("U", "F") else 0
        longest = max(longest, streak)
        k = t*bins//duration
        distance = abs(2*t*bins - (2*k+1)*duration)
        if k not in selected or distance < selected[k][0]:
            selected[k] = (distance, grade)
    c = Counter(g for _, _, g in rows)
    b = Counter(g for _, g in selected.values())
    n = len(rows)
    return dict(frames=n, strict=c["S"], soft=c["U"], fail=c["F"], unknown=c["?"],
                strict_all=rate(c["S"], n), strict_judged=rate(c["S"], n-c["?"]),
                usable_all=rate(c["S"]+c["U"], n), longest_non_strict=longest,
                bins=bins, empty=bins-len(selected), selected_unknown=b["?"], selected_strict=b["S"],
                yield_low=rate(b["S"], bins), yield_high=rate(b["S"]+b["?"], bins))


def evaluate(path, duration, bins):
    protocol, runs = load(path)
    stats = {key: run(rows, duration, bins) for key, rows in sorted(runs.items())}
    by_run = [dict(protocol=protocol, pair=k, arm=g, **r) for (k, g), r in stats.items()]
    by_pair = []
    for pair in sorted({k for k, _ in stats}):
        a, b = stats[pair, "A"], stats[pair, "B"]
        both = a["frames"] and b["frames"]
        by_pair.append(dict(protocol=protocol, pair=pair,
                            strict_all_pp=100*(a["strict_all"]-b["strict_all"]) if both else None,
                            yield_pp=100*(a["yield_low"]-b["yield_low"]),
                            worst_pp=100*(a["yield_low"]-b["yield_high"]),
                            best_pp=100*(a["yield_high"]-b["yield_low"])))

    def pooled(arm):
        part = [r for r in by_run if r["arm"] == arm]
        return rate(sum(r["strict"] for r in part), sum(r["frames"] for r in part))

    pa, pb = pooled("A"), pooled("B")
    values = [r["strict_all_pp"] for r in by_pair if r["strict_all_pp"] is not None]
    summary = dict(protocol=protocol, duration_ms=duration, bins=bins, pairs=len(by_pair),
                   pooled_strict_A=pa, pooled_strict_B=pb,
                   pooled_pp=100*(pa-pb) if pa is not None and pb is not None else None,
                   comparable_frame_pairs=len(values), mean_pair_pp=mean(values) if values else None,
                   median_pair_pp=median(values) if values else None,
                   mean_yield_pp=mean(r["yield_pp"] for r in by_pair),
                   mean_worst_pp=mean(r["worst_pp"] for r in by_pair),
                   mean_best_pp=mean(r["best_pp"] for r in by_pair))

    def rounded(row):
        return {k: round(float(v), 6) if isinstance(v, Fraction) else v for k, v in row.items()}

    return rounded(summary), {"run.csv": list(map(rounded, by_run)), "pair.csv": list(map(rounded, by_pair))}


def main(argv=None):
    parser = argparse.ArgumentParser(description="同一场景按趟比较 AF-C 盲评，单独核算固定时间段的清晰照片产出。")
    parser.add_argument("--input", required=True, type=Path, help="自行记录且获授权的逐帧标签表")
    parser.add_argument("--duration-ms", required=True, type=int, help="从统一过线事件开始的固定窗口时长")
    parser.add_argument("--bins", required=True, type=int, help="预先规定的等长区间数")
    parser.add_argument("--out", required=True, type=Path, help="写入或更新 run.csv、pair.csv、summary.json")
    args = parser.parse_args(argv)
    try:
        summary, tables = evaluate(args.input, args.duration_ms, args.bins)
        args.out.mkdir(parents=True, exist_ok=True)
        for name in (*tables, "summary.json"):
            target = args.out / name
            if target.is_symlink() or target.resolve() == args.input.resolve():
                raise ValueError("拒绝写入符号链接或覆盖输入文件")
        for name, rows in tables.items():
            with (args.out / name).open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False)+"\n",
                                               "utf-8", newline="\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f'{summary["protocol"]} 共 {summary["pairs"]} 对。分段清晰产出 A−B 均差 '
          f'{summary["mean_yield_pp"]:+.2f} 个百分点。')


if __name__ == "__main__":
    main()
