"""Direction, shared endpoints and alignment of Z8 score changes. Offline, pinned inputs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, replace
from decimal import Decimal
import hashlib
from html import escape
import io
from itertools import pairwise, combinations
import json
from pathlib import Path
from statistics import mean

REV = "3e77842768520eded453d0a0907fa7e2c874fd68"
PINS = {
    "frames_cleaned.csv": "17b688cef43c42ff916a208699e66d8d46c3e67df321ed5c1813b9cce3336401",
    "bursts_cleaned.csv": "37f8624014e07ddb4c683b04a78cd1f2c2e8524cba62be3214afcdfff756b736",
    "cleaning_manifest.json": "777f56671ca5e6699b57d0bdb086ebebdace2125660c05ff63e23afdd59d7663",
}
PLAN = "52528109807ec6864c87d976ae748ab28f349086e68ffec76b7726550ac64fc1"
LENS = "AF-S NIKKOR 500mm f/5.6E PF ED VR"
MATCH = ("af_x", "af_y", "box_w", "box_h", "iso", "shutter_s", "fnumber", "lens_dist_code")
OUTCOMES = ("any", "down", "up")


@dataclass(frozen=True)
class Edge:
    burst: str
    start: int
    delta: int
    left: int  # score in hundredths, zero denotes ineligible
    right: int

    def direction(self, ratio=2):
        if not self.left or not self.right:
            return 0
        if self.right >= ratio * self.left:
            return 1
        return -1 if self.left >= ratio * self.right else 0


def pinned(folder):
    files = {}
    for name, sha in PINS.items():
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError(f"SHA-256 校验失败，停止读取 {name}")
        files[name] = data.decode("utf-8-sig")
    frames, bursts = (list(csv.DictReader(io.StringIO(files[k])))
                      for k in ("frames_cleaned.csv", "bursts_cleaned.csv"))
    manifest = json.loads(files["cleaning_manifest.json"])
    groups = defaultdict(list)
    for row in frames:
        groups[row["burst_id"]].append(row)
    if (len(frames) != manifest["total_images_parsed"] or
            len(bursts) != len(groups) or len(bursts) != manifest["total_bursts"] or
            Counter(r["frame_phase"] for r in frames) != manifest["phase_counts"]):
        raise ValueError("清单与帧表不符")
    return groups, bursts


def score(row):
    if row["frame_phase"] != "STEADY_VALID" or row["focus_result"] != "1":
        return 0
    value = Decimal(row["box_tenengrad"] or 0) * 100
    if not value.is_finite() or value <= 0:
        return 0
    if value != int(value):
        raise ValueError("分数精度超出百分位")
    return int(value)


def edges(rows):
    """Return all step intervals for shifts. Mark inadmissible comparisons with zero scores."""
    result = []
    for a, b in pairwise(rows):
        i = int(a["frame_in_burst"])
        if (a["burst_id"] != b["burst_id"] or int(b["frame_in_burst"]) != i + 1 or
                int(b["shutter_count"]) != int(a["shutter_count"]) + 1):
            raise ValueError("趟内帧序或快门号断裂")
        if any(r["dma_fallback_flag"] != "0" or not r["hw_lens_enc_clean"] for r in (a, b)):
            continue  # Skip unreadable code edges before constructing contiguous runs.
        delta = int(b["hw_lens_enc_clean"]) - int(a["hw_lens_enc_clean"])
        ok = all(a[k] and a[k] == b[k] for k in MATCH)
        left, right = (score(a), score(b)) if ok else (0, 0)
        result.append(Edge(a["burst_id"], i, delta, left, right))
    return result


def dataset(folder):
    groups, bursts = pinned(folder)
    meta, raw, valid = {}, [], []
    for burst in bursts:
        key = burst["burst_id"]
        rows = groups[key]
        if len(rows) != int(burst["total_frames"]) or rows[0]["frame_in_burst"] != "0":
            raise ValueError(f"{key} 帧数或编号不符")
        if (burst["lens_model"], burst["focus_mode"], burst["subject_detect"]) != (LENS, "AF-C", "Birds"):
            continue
        fields = ("iso", "shutter_s", "fnumber", "scene_occlusion", "ext",
                  "lens_model", "focus_mode", "subject_detect")
        if any(row[k] != burst[k] for k in fields for row in rows):
            raise ValueError(f"{key} 趟内分组字段不一致")
        span = Decimal(rows[-1]["epoch_s"]) - Decimal(rows[0]["epoch_s"])
        rate = (len(rows) - 1) / span
        meta[key] = dict(group=burst["group_id"], scene=burst["scene_occlusion"], distance=burst["dist_m"],
                         exposure=f"ISO{burst['iso']}_{burst['shutter_s']}_f{burst['fnumber']}",
                         fps_bin=10 if rate < 15 else 60 if rate > 40 else 20, ext=burst["ext"])
        meta[key]["intervals"] = len(rows)-1
        run = edges(rows)
        raw.extend(chains(run))
        valid.extend(e for e in run if e.left and e.right)
    return meta, raw, valid, groups


def chains(rows):
    """Maximal connected runs in original order, never crossing an omitted edge."""
    result = []
    for e in rows:
        if not result or result[-1][-1].burst != e.burst or result[-1][-1].start + 1 != e.start:
            result.append([])
        result[-1].append(e)
    return result


def counts(rows, ratio=2):
    hits = [e for e in rows if e.direction(ratio)]
    groups = chains(hits)
    motifs, links = Counter(), Counter()
    recovered = 0
    for group in groups:
        pattern = "".join("U" if e.direction(ratio) > 0 else "D" for e in group)
        links.update(a+b for a, b in pairwise(pattern))
        motifs[pattern if len(pattern) <= 2 else "longer"] += 1
        a, b = group[0].left, group[-1].right
        if pattern == "DU" and 2*max(a, b) < 3*min(a, b):
            recovered += 1
    return dict(n=len(rows), bursts=len({e.burst for e in rows}), events=len(hits),
                down=sum(e.direction(ratio) == -1 for e in hits),
                up=sum(e.direction(ratio) == 1 for e in hits),
                hit_bursts=len({e.burst for e in hits}), clusters=len(groups),
                event_frames=len(hits)+len(groups), singleton=motifs["U"]+motifs["D"],
                du=motifs["DU"], ud=motifs["UD"], repeat=motifs["DD"]+motifs["UU"],
                longer=motifs["longer"], longest=max(map(len, groups), default=0),
                du_close_endpoints=recovered, du_links=links["DU"], ud_links=links["UD"],
                repeat_links=links["UU"]+links["DD"])


def outcome(edge, ratio, name):
    direction = edge.direction(ratio)
    if name == "any":
        return direction != 0
    return direction == {"down": -1, "up": 1}[name]


def contrast(rows, ratio=2, cutoff=10, name="any"):
    """Pooled and equal-burst differences, omitting bursts missing either arm from the latter."""
    totals, hits = Counter(), Counter()
    arms = defaultdict(Counter)
    for e in rows:
        high = abs(e.delta) >= cutoff
        hit = outcome(e, ratio, name)
        totals[high] += 1
        hits[high] += hit
        arms[e.burst][high, "n"] += 1
        arms[e.burst][high, "y"] += hit

    diffs = [100*(c[True, "y"]/c[True, "n"] - c[False, "y"]/c[False, "n"])
             for c in arms.values() if c[True, "n"] and c[False, "n"]]
    loo = [(sum(diffs)-d)/(len(diffs)-1) for d in diffs] if len(diffs) >= 2 else []
    pooled = (100*(hits[True]/totals[True] - hits[False]/totals[False])
              if totals[True] and totals[False] else None)
    return dict(ratio=ratio, cutoff=cutoff, outcome=name, n=len(rows), bursts=len(arms),
                low_n=totals[False], low_y=hits[False], high_n=totals[True], high_y=hits[True],
                pooled_pp=round(pooled, 5) if pooled is not None else None,
                comparable=len(diffs), higher=sum(d > 0 for d in diffs), tied=diffs.count(0),
                lower=sum(d < 0 for d in diffs), equal_burst_pp=round(mean(diffs), 5) if diffs else None,
                loo_min_pp=round(min(loo), 5) if loo else None, loo_max_pp=round(max(loo), 5) if loo else None)


def align(segments, radius, lag):
    """At a positive lag compare score edge i with the earlier step i-lag."""
    if radius < 0 or abs(lag) > radius:
        raise ValueError("时滞超出窗口")
    return [replace(s[i], delta=s[i-lag].delta)
            for s in segments for i in range(radius, len(s) - radius)]


def rotations(segments, name="any"):
    """Exact distribution of overlap under independent cyclic shifts including shift zero."""
    dist = Counter({0: 1})
    variable = aligned = size = 0
    for group in segments:
        n = len(group)
        size += n
        moved = [int(abs(e.delta) >= 10) for e in group]
        events = [i for i, e in enumerate(group) if outcome(e, 2, name)]
        overlap = [sum(moved[(i-k) % n] for i in events) for k in range(n)]
        aligned += overlap[0]
        freq = Counter(overlap)
        variable += len(freq) > 1
        merged = Counter()
        for a, ca in dist.items():
            for b, cb in freq.items():
                merged[a+b] += ca*cb
        dist = merged
    total = sum(dist.values())
    tail = sum(c for x, c in dist.items() if x >= aligned)

    def quantile(q):
        cumulative = 0
        for x in sorted(dist):
            cumulative += dist[x]
            if 100*cumulative >= q*total:
                return x

    return dict(outcome=name, grid_n=size, segments=len(segments), variable=variable,
                observed=aligned, expected=round(sum(x*c for x, c in dist.items()) / total, 5),
                q05=quantile(5), q95=quantile(95), maximum=max(dist),
                fraction_ge=tail/total, count_ge=str(tail), count_all=str(total))


def signs(rows, ratio=2, cutoff=10):
    moved = [e for e in rows if abs(e.delta) >= cutoff]
    active = [e for e in moved if e.direction(ratio)]
    return dict(large=len(moved), positive=sum(e.delta > 0 for e in moved),
                positive_down=sum(e.delta > 0 and e.direction(ratio) < 0 for e in moved),
                positive_up=sum(e.delta > 0 and e.direction(ratio) > 0 for e in moved),
                negative_down=sum(e.delta < 0 and e.direction(ratio) < 0 for e in moved),
                negative_up=sum(e.delta < 0 and e.direction(ratio) > 0 for e in moved),
                opposite_all=sum((e.right-e.left)*e.delta < 0 for e in moved),
                ties_all=sum(e.right == e.left for e in moved),
                opposite_event=sum(e.direction(ratio)*e.delta < 0 for e in active))


def context(edge, groups, index):
    """Explore why an eligible pair may not have two eligible neighbors."""
    rows = groups[edge.burst]
    adjacent = (edge.start-1, edge.start+1)
    if all((edge.burst, i) in index for i in adjacent):
        return "interior"
    if any(0 <= i < len(rows)-1 and score(rows[i]) and score(rows[i+1]) and
           any(rows[i][k] != rows[i+1][k] for k in MATCH[:4]) for i in adjacent):
        return "next_to_box_change"
    return "other_boundary"


def top_deletions(by_run):
    """Include every top-three removal in the presence of ties."""
    rank = sorted(by_run, key=by_run.get, reverse=True)
    limit = by_run[rank[2]]
    definite = [b for b in rank if by_run[b] > limit]
    tied = [b for b in rank if by_run[b] == limit]
    return [tuple(sorted((*definite, *choice))) for choice in combinations(tied, 3-len(definite))]


def neighbor_table(segments, radius, single, meta, loose):
    """Compare both sides of the very same qualifying event, not two separately selected samples."""
    triples = [(s[i-radius], s[i], s[i+radius]) for s in segments
               for i in range(radius, len(s)-radius) if s[i].direction()]
    filters = {"all": lambda e: True}
    if loose:
        filters.update(singleton=lambda e: e in single, even=lambda e: e.start % 2 == 0,
                       odd=lambda e: e.start % 2 == 1, fps20=lambda e: meta[e.burst]["fps_bin"] == 20)
    for subset, keep in filters.items():
        for name in OUTCOMES:
            active = [(a, b, c) for a, b, c in triples if keep(b) and outcome(b, 2, name)]
            by_case = defaultdict(list)
            for a, b, c in active:
                by_case[abs(a.delta) >= 10, abs(c.delta) >= 10].append(b.burst)
            before, after = by_case[True, False], by_case[False, True]
            yield dict(grid="readable" if loose else "eligible", distance=radius, subset=subset,
                       outcome=name, n=len(active), prior_only=len(before), later_only=len(after),
                       both=len(by_case[True, True]), neither=len(by_case[False, False]),
                       prior_only_bursts=len(set(before)), later_only_bursts=len(set(after)))


def compute(folder):
    meta, raw, valid, groups = dataset(folder)
    runs = []
    for b, info in meta.items():
        part = [e for e in valid if e.burst == b]
        grid = [s for s in raw if s[0].burst == b]
        compare = contrast(part)
        runs.append(dict(burst=b, **info, readable=sum(map(len, grid)), **counts(part), **signs(part),
                         low_y=compare["low_y"], pooled_pp=compare["pooled_pp"]))
    subsets = {"all": valid, "even": [e for e in valid if e.start % 2 == 0],
               "odd": [e for e in valid if e.start % 2 == 1]}
    for field in ("exposure", "fps_bin", "scene", "distance"):
        for key in sorted({m[field] for m in meta.values()}):
            subsets[f"{field}_{key}"] = [e for e in valid if meta[e.burst][field] == key]
    index = {(e.burst, e.start) for e in valid}
    for e in valid:
        subsets.setdefault(context(e, groups, index), []).append(e)
    ranking = {r["burst"]: r["events"] for r in runs}
    for drop in top_deletions(ranking):
        subsets["drop_" + "_".join(drop)] = [e for e in valid if e.burst not in drop]
    sensitivity = []
    for label, part in subsets.items():
        cuts = (5, 10, 20) if label == "all" else (10,)
        ratios = (1.5, 2, 3) if label == "all" else (2,)
        for ratio in ratios:
            for cutoff in cuts:
                for name in OUTCOMES:
                    sensitivity.append(dict(subset=label, **contrast(part, ratio, cutoff, name)))

    strict = chains(valid)
    single = {s[0] for s in chains(e for e in valid if e.direction()) if len(s) == 1}
    lags, neighbors, shift = [], [], []
    for grid, segments in (("eligible", strict), ("readable", raw)):
        for radius in (1, 2):
            neighbors.extend(neighbor_table(segments, radius, single, meta, grid == "readable"))
            for lag in range(-radius, radius+1):
                part = [e for e in align(segments, radius, lag) if e.left and e.right]
                for name in OUTCOMES:
                    lags.append(dict(grid=grid, radius=radius, lag=lag, **contrast(part, name=name)))
        for name in OUTCOMES:
            shift.append(dict(grid=grid, **rotations(segments, name)))

    summary = dict(revision=REV, sha256=PINS, private_plan_sha256=PLAN,
                   thresholds=[dict(ratio=q, **counts(valid, q)) for q in (1.5, 2, 3)],
                   signs={k: signs(part) for k, part in subsets.items()},
                   threshold_signs=[dict(ratio=q, cutoff=k, **signs(valid, q, k))
                                    for q in (1.5, 2, 3) for k in (5, 10, 20)],
                   top_three_shares={key: sum(sorted((r[key] for r in runs), reverse=True)[:3])
                                     for key in ("events", "clusters")},
                   intervals=sum(m["intervals"] for m in meta.values()),
                   readable=sum(map(len, raw)), rotations=shift)
    return summary, {"bursts.csv": runs, "sensitivity.csv": sensitivity,
                     "lags.csv": lags, "neighbors.csv": neighbors}


def chart(summary, tables):
    """Self-contained vector chart, generated exclusively from aggregate tables."""
    totals = next(x for x in summary["thresholds"] if x["ratio"] == 2)
    runs = tables["bursts.csv"]
    ink, muted, teal, clay = "#102d32", "#435f61", "#087b70", "#ac4d24"
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 728" width="1120" height="728" '
           'role="img" aria-labelledby="title desc">',
           '<title id="title">Z8 同框连拍的两倍分数波动与相邻镜位差</title>',
           '<desc id="desc">上图按趟分列升降和合格帧对数。下图比较同批分数事件与前一步、'
           '同一步或后一步大镜位码差的重合次数。</desc>',
           '<rect width="1120" height="728" fill="#f4f4ef"/>',
           '<g font-family="Microsoft YaHei, PingFang SC, sans-serif">']

    def text(x, y, label, size=16, color=ink, anchor="start", weight=400):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                   f'fill="{color}" font-weight="{weight}">{escape(str(label))}</text>')

    def bar(x, y, w, h, color):
        svg.append(f'<rect x="{x}" y="{y}" width="{w:.2f}" height="{h}" fill="{color}" rx="2"/>')

    text(40, 42, "Z8  /  500 PF     ·     静态鸟靶     /     同框、同曝光、同距离码", 16, muted)
    text(40, 87, f'{totals["events"]} 对分数波动，合成 {totals["clusters"]} 个不共享照片的簇', 30, ink, weight=700)
    text(40, 120, f'{totals["n"]} 对中有 {totals["down"]} 降、{totals["up"]} 升。每格为一趟，柱长表示对数，未按趟长归一。', 17)
    text(42, 201, "升", 18, teal)
    text(42, 302, "降", 18, clay)
    text(42, 376, "趟", 16, muted)
    text(42, 402, "对数", 16, muted)
    bar(88, 245, 995, 2, "#bfcac7")
    for j, r in enumerate(runs):
        x = 106 + 40*j
        up, down = r["up"], r["down"]
        if up:
            bar(x-10, 245-15*up, 20, 15*up, teal)
            text(x, 237-15*up, up, 16, teal, "middle", 700)
        if down:
            bar(x-10, 247, 20, 15*down, clay)
            text(x, 266+15*down, down, 16, clay, "middle", 700)
        if not (up or down):
            text(x, 229, 0, 14, muted, "middle")
        text(x, 376, r["burst"], 14, ink, "middle", 600)
        text(x, 402, r["n"], 15, muted, "middle")
    bar(40, 425, 1040, 1, "#bfcac7")
    text(40, 466, "大镜位码差与分数波动在哪一步重合？", 24, ink, weight=700)
    text(40, 498, "固定中心事件，分别看前、同、后一步的 |Δ码| 是否达到 10。两种筛选各自使用同一分母。", 16, muted)
    for x, grid, title in [(40, "eligible", "前后帧对也合格"), (578, "readable", "前后只要求有可读镜位码")]:
        rows = [r for r in tables["lags.csv"] if r["grid"] == grid and r["radius"] == 1
                and r["outcome"] == "any"]
        text(x, 537, f'{title}  ·  {rows[0]["n"]} 对', 18, ink, weight=600)
        for j, (row, label) in enumerate(zip(reversed(rows), ("前一步", "同一步", "后一步"))):
            y = 556 + j*36
            den = row["high_y"] + row["low_y"]
            text(x, y+15, label)
            bar(x+76, y, 300, 16, "#dce3df")
            bar(x+76, y, 300*row["high_y"]/den if den else 0, 16, teal if j == 1 else muted)
            text(x+395, y+15, f'{row["high_y"]} / {den}', 16, ink, weight=600)
    text(40, 698, "相邻两步共享一帧。分数取自框内梯度，重合只能说明记录上的对齐，不能估计对焦延迟。", 16, muted)
    return "\n".join([*svg, "</g></svg>", ""])


def save(out, summary, tables):
    out.mkdir(parents=True, exist_ok=True)
    for name in [*tables, "summary.json", "direction.svg"]:
        if (out / name).is_symlink():
            raise ValueError(f"输出文件不能是符号链接 {name}")
    for name, rows in tables.items():
        with (out / name).open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2,
                                                  allow_nan=False)+"\n", "utf-8", newline="\n")
    (out / "direction.svg").write_text(chart(summary, tables), "utf-8", newline="\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description="离线复核 Z8 500 PF 静态鸟靶的相邻分数方向、重叠与时序。")
    parser.add_argument("--data", type=Path, required=True, help="固定版本的两张 CSV 和清洗清单所在目录")
    parser.add_argument("--out", type=Path, required=True, help="写入或更新四张聚合表、汇总 JSON 与 SVG 的目录")
    args = parser.parse_args(argv)
    try:
        summary, tables = compute(args.data)
        save(args.out, summary, tables)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    stats = next(x for x in summary["thresholds"] if x["ratio"] == 2)
    print(f'{stats["n"]} 对中有 {stats["down"]} 降、{stats["up"]} 升，'
          f'共 {stats["clusters"]} 个不共享帧的簇，涉及 {stats["hit_bursts"]} 趟。输出目录 {args.out}')


if __name__ == "__main__":
    main()
