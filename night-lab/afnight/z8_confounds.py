"""固定 Z8 数据的趟内支持度、顺序对照和同码复查。仅离线读三份表。"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
from hashlib import sha256
import io
from itertools import pairwise, product
import json
from pathlib import Path

REV = "3e77842768520eded453d0a0907fa7e2c874fd68"
PINS = {
    "frames_cleaned.csv": "17b688cef43c42ff916a208699e66d8d46c3e67df321ed5c1813b9cce3336401",
    "bursts_cleaned.csv": "37f8624014e07ddb4c683b04a78cd1f2c2e8524cba62be3214afcdfff756b736",
    "cleaning_manifest.json": "777f56671ca5e6699b57d0bdb086ebebdace2125660c05ff63e23afdd59d7663",
}
EXAMPLES = Path(__file__).resolve().parents[1] / "examples/z8-confounds"
FRAME = ("af_w", "af_h", "af_x", "af_y", "box_w", "box_h")
EXPOSURE = ("iso", "shutter_s", "fnumber")
PF = "AF-S NIKKOR 500mm f/5.6E PF ED VR"


def load(folder):
    files = {}
    for name, digest in PINS.items():
        raw = (folder / name).read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f"来源版本有误 {name}")
        files[name] = raw.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(files["frames_cleaned.csv"])))
    bursts = list(csv.DictReader(io.StringIO(files["bursts_cleaned.csv"])))
    manifest = json.loads(files["cleaning_manifest.json"])
    by_run = defaultdict(list)
    for line, row in enumerate(rows, 2):
        v = Decimal(row["box_tenengrad"] or "0") * 100
        if not v.is_finite() or v != int(v) or v < 0:
            raise ValueError(f"分数格式异常 {line}")
        row.update(i=int(row["frame_in_burst"]), score=int(v), line=line,
                   box=tuple(row[k] for k in FRAME), exp=tuple(row[k] for k in EXPOSURE))
        by_run[row["burst_id"]].append(row)
    if not (len(by_run) == len(bursts) == manifest["total_bursts"]
            and len(rows) == len({r["file"] for r in rows}) == manifest["total_images_parsed"]
            and Counter(r["frame_phase"] for r in rows) == manifest["phase_counts"]):
        raise ValueError("逐趟总数或清洗计数不一致")
    for b in bursts:
        run = by_run[b["burst_id"]]
        if not (len(run) == int(b["total_frames"])
                and all(r["i"] == i and r["group_id"] == b["group_id"] for i, r in enumerate(run))
                and all(int(y["shutter_count"]) == 1 + int(x["shutter_count"]) for x, y in pairwise(run))
                and sum(int(r["dma_fallback_flag"]) for r in run) == int(b["dma_fallback_cleaned"])
                and len({(r["focus_mode"], r["lens_model"], r["ext"]) for r in run}) == 1):
            raise ValueError(f"趟内帧序或条件不一致 {b['burst_id']}")
    return dict(by_run)


def usable(row):
    return (row["has_e7at"] == "3" and row["dma_fallback_flag"] == "0"
            and row["hw_lens_enc_clean"] != "" and row["score"] > 0
            and all(row["exp"]) and all(int(v) > 0 for v in row["box"]))


def position(row):
    return int(row["hw_lens_enc_clean"])


def same_distance(a, b):
    return a["lens_dist_code"] != "" and a["lens_dist_code"] == b["lens_dist_code"]


def flags(runs):
    groups = defaultdict(list)
    for rows in runs.values():
        for r in rows:
            label = tuple(r[k] for k in ("focus_mode", "af_focus_status", "lock_flag",
                                          "focus_result", "lock_hold_bit"))
            groups[label].append((r, r is rows[-1]))
    for (mode, status, lock, result, hold), values in sorted(groups.items()):
        yield dict(mode=mode, status=status, lock=lock, result=result, hold=hold,
                   n=len(values), runs=len({r["burst_id"] for r, _ in values}),
                   at_end=sum(end for _, end in values), usable=sum(usable(r) for r, _ in values))


def changes(run):
    for a, b in pairwise(run):
        for col in ("focus_result", "lock_hold_bit", "af_focus_status"):
            if not (a[col] and b[col] and a[col] != b[col]):
                continue
            valid = usable(a) and usable(b)
            yield dict(burst=b["burst_id"], field=col, prev=a["i"], curr=b["i"],
                       start=a[col], stop=b[col], at_end=int(b is run[-1]),
                       same_box=int(a["box"] == b["box"]), same_exp=int(a["exp"] == b["exp"]),
                       same_dist=int(same_distance(a, b)), raw_line=b["line"],
                       step=position(b)-position(a) if valid else "",
                       score_ratio=round(b["score"]/a["score"], 6) if valid else "")


def matched(run):
    """每对由一个 0 和一个 1 构成。保留不同照片数和顺序对照。"""
    neg, pos = ([r for r in run if usable(r) and r["focus_result"] == val] for val in ("0", "1"))
    if not neg or not pos:
        return
    within = [(a, b) for a, b in product(neg, pos) if a["exp"] == b["exp"]]
    box = [(a, b) for a, b in within if a["box"] == b["box"]]
    dist = [(a, b) for a, b in box if same_distance(a, b)]
    def gap(a, b):
        return abs(position(a) - position(b))

    for subset, pairs in (
        ("exposure", within), ("box", box), ("distance", dist),
        ("near", [(a, b) for a, b in dist if gap(a, b) <= 9]),
        ("equal", [(a, b) for a, b in dist if gap(a, b) == 0]),
        ("allow_box_change", [(a, b) for a, b in within if gap(a, b) == 0 and same_distance(a, b)]),
        ("adjacent", [(a, b) for a, b in dist if abs(a["i"] - b["i"]) == 1]),
    ):
        yield dict(burst=run[0]["burst_id"], subset=subset, pairs=len(pairs),
                   zero_rows=len({a["i"] for a, b in pairs}), one_rows=len({b["i"] for a, b in pairs}),
                   higher_one=sum(b["score"] > a["score"] for a, b in pairs),
                   ties=sum(b["score"] == a["score"] for a, b in pairs),
                   later_one=sum(b["i"] > a["i"] for a, b in pairs),
                   min_position_gap=min((gap(a, b) for a, b in pairs), default=""))


def control(r):
    return (usable(r) and r["lens_model"] == PF and r["subject_detect"] == "Birds"
            and r["focus_mode"] == "AF-C" and bool(r["lens_dist_code"])
            and r["lock_flag"] == r["lock_hold_bit"] == r["focus_result"] == "1")


def repeated(run):
    """分层后每个重复组只计一次。保留最先两张和组内极差。"""
    cells = defaultdict(list)
    for r in run:
        if not control(r):
            continue
        key = r["box"], r["exp"], r["lens_dist_code"], position(r)
        cells[key].append(r)
    for group in cells.values():
        if len(group) < 2:
            continue
        s = [r["score"] for r in group]
        yield dict(burst=group[0]["burst_id"], ext=group[0]["ext"], n=len(s),
                   frames=" ".join(str(r["i"]) for r in group),
                   first_ratio=round(max(s[:2])/min(s[:2]), 6), first_2x=int(max(s[:2]) >= 2*min(s[:2])),
                   full_ratio=round(max(s)/min(s), 6), full_2x=int(max(s) >= 2*min(s)),
                   min_line=group[s.index(min(s))]["line"], max_line=group[s.index(max(s))]["line"])


def support(name, run):
    return dict(burst=name, mode=run[0]["focus_mode"], n=len(run), usable=sum(map(usable, run)),
                exposure_kinds=len({r["exp"] for r in run}),
                zero=sum(r["focus_result"] == "0" for r in run),
                pull=sum(r["frame_phase"] == "PULL_IN_ACQ" for r in run),
                states=len({r["af_focus_status"] for r in run if r["af_focus_status"]}),
                missing_status=sum(not r["af_focus_status"] for r in run),
                missing_score=sum(not r["score"] for r in run),
                fallback=sum(int(r["dma_fallback_flag"]) for r in run),
                missing_position=sum(not r["hw_lens_enc_clean"] for r in run),
                missing_distance=sum(not r["lens_dist_code"] for r in run),
                bird_control=sum(map(control, run)))


def tables(runs):
    return {"support.csv": [support(k, v) for k, v in runs.items()],
            "flags.csv": list(flags(runs)),
            "changes.csv": [item for run in runs.values() for item in changes(run)],
            "pairs.csv": [item for run in runs.values() for item in matched(run)],
            "repeat.csv": [item for run in runs.values() for item in repeated(run)]}


def render(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def aligned(runs):
    """不换框且同时保留 t−2 到 t+1 的结果跳变。"""
    for run in runs.values():
        for event in changes(run):
            i = event["curr"]
            if event["field"] != "focus_result" or i < 2 or i+1 >= len(run):
                continue
            window = run[i-2:i+2]
            if all(usable(r) and r["box"] == run[i]["box"] and r["exp"] == run[i]["exp"]
                   and same_distance(r, run[i]) for r in window):
                yield window


def plot(runs):
    panels = list(aligned(runs))
    if len(panels) != 4:
        raise ValueError("预期四次同框变化")
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="466" viewBox="0 0 1040 466">',
             '<title>四次同框的 FocusResult 变化</title>',
             '<desc>分数相对标志变化当帧归一化。下方按原编号对齐末次结果、保持位和镜位码。</desc>',
             '<rect width="1040" height="466" fill="#f7f8f4"/>']
    def text(x, y, label, size=15, color="#183549", bold=False, anchor="middle"):
        lines.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                     f'font-family="Microsoft YaHei, sans-serif" font-weight="{700 if bold else 400}" '
                     f'fill="{color}">{label}</text>')
    text(22, 34, "四次同框变化前后，分数何时上升？", 23, bold=True, anchor="start")
    text(22, 62, "浅色竖带标出 FocusResult 变化的那一帧。每趟以该帧的框内分数为 100%，横轴按原帧号等距排列。", 16, anchor="start")
    for j, label in enumerate(("帧号", "结果", "保持位", "镜位码")):
        text(15, 313+30*j, label, 15, anchor="start")
    for j, window in enumerate(panels):
        x = 80 + 240*j
        lines.append(f'<rect x="{x}" y="82" width="228" height="337" rx="8" fill="white"/>')
        lines.append(f'<rect x="{x+117}" y="123" width="48" height="290" rx="5" fill="#dcefed"/>')
        lines.append(f'<path d="M{x+6} 290 h216" stroke="#c9d8de"/>')
        tag = "固定靶" if window[0]["group_id"] == "L1" else "带前景鸟靶"
        text(x+114, 110, window[0]["burst_id"]+"　"+tag, 17, bold=True)
        ratios = [r["score"]/window[2]["score"] for r in window]
        xs = [x+33+54*k for k in range(4)]
        ys = [round(278 - 112*a, 2) for a in ratios]
        pts = " ".join(f"{u},{v}" for u,v in zip(xs,ys))
        lines.append(f'<polyline points="{pts}" fill="none" stroke="#234565" stroke-width="2.5"/>')
        for r, ratio, u, v in zip(window, ratios, xs, ys):
            color = "#006d68" if r["focus_result"] == "1" else "#99460c"
            lines.append(f'<circle cx="{u}" cy="{v}" r="5" fill="{color}"/>')
            text(u, v-13, f"{ratio:.1%}", 13, color, True)
            text(u, 313, r["i"])
            text(u, 343, r["focus_result"], 18, color, True)
            text(u, 373, r["lock_hold_bit"])
            text(u, 403, position(r))
    text(22, 448, "结果是表中 FocusResult 的原值，保持位取自实验遥测。相同框坐标不保证框中纹理相同。", 15, anchor="start")
    return "\n".join(lines+["</svg>", ""])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True, help="固定版本的三份表所在目录")
    p.add_argument("--out", type=Path, help="可选，另存到新目录。省略时对照随附表。")
    args = p.parse_args()
    runs = load(args.data)
    data = {name: render(rows) for name, rows in tables(runs).items()}
    data["changes.svg"] = plot(runs)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    for name, text in data.items():
        if args.out:
            (args.out / name).write_text(text, encoding="utf8", newline="\n")
        elif (EXAMPLES / name).read_text("utf8") != text:
            raise ValueError(f"与附表不一致 {name}")
        print(name)


if __name__ == "__main__":
    main()
