"""Independent audit of the Z8 04.24 public tables. Never reads camera binaries."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from itertools import groupby, pairwise
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener

import numpy as np

REV = "3e77842768520eded453d0a0907fa7e2c874fd68"
SOURCE = ("https://raw.githubusercontent.com/Tony-Liu217/"
          f"Nikon-Z8-Expeed7-AF-Research-and-Optimization/{REV}/data/4.24_official/")
PINS = {
    "frames_cleaned.csv": "17b688cef43c42ff916a208699e66d8d46c3e67df321ed5c1813b9cce3336401",
    "bursts_cleaned.csv": "37f8624014e07ddb4c683b04a78cd1f2c2e8524cba62be3214afcdfff756b736",
    "cleaning_manifest.json": "777f56671ca5e6699b57d0bdb086ebebdace2125660c05ff63e23afdd59d7663",
}
NIKKOR = "AF-S NIKKOR 500mm f/5.6E PF ED VR"
VILTROX = "Viltrox AF 50/2.0 Z"
STEADY = "STEADY_VALID"
BOX = ("af_x", "af_y", "box_w", "box_h")
FREQ = np.arange(100, 801) / 100.0


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_pinned(folder: Path, fetch=False):
    """Load only known text data. Check the bytes we will parse, before saving."""
    files = {}
    for name, digest in PINS.items():
        path = folder / name
        if path.is_file():
            data = path.read_bytes()
        elif fetch:
            with build_opener(_NoRedirect).open(SOURCE + name, timeout=30) as stream:
                data = stream.read(1_000_000)
        else:
            raise FileNotFoundError(f"缺少 {name}。可加 --fetch 获取三份固定版本的数据表。")
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"{name} 的 SHA-256 不匹配，未继续。请保留原文件并换空目录。")
        files[name] = data
    if fetch:
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            path = folder / name
            if not path.exists():
                with path.open("xb") as stream:
                    stream.write(data)

    def table(name):
        return list(csv.DictReader(io.StringIO(files[name].decode("utf-8-sig"))))

    return table("frames_cleaned.csv"), table("bursts_cleaned.csv"), json.loads(files["cleaning_manifest.json"])


def index_data(rows, bursts, manifest):
    idx = defaultdict(list)
    for row in rows:
        idx[row["burst_id"]].append(row)
    checks = (
        len(rows) == manifest["total_images_parsed"],
        len(set(x["file"] for x in rows)) == len(rows),
        len(bursts) == len(idx) == manifest["total_bursts"],
        Counter(x["frame_phase"] for x in rows) == manifest["phase_counts"],
        Counter(x["group_id"] for x in rows) == manifest["confirmed_group_counts"],
        sum(int(x["dma_fallback_flag"]) for x in rows) ==
        sum(int(b["dma_fallback_cleaned"]) for b in bursts),
    )
    if not all(checks):
        raise ValueError("逐帧记录与清洗清单不一致")
    for b in bursts:
        s = idx[b["burst_id"]]
        good = [x for x in s if x["frame_phase"] == STEADY]
        enc = [int(x["hw_lens_enc_clean"]) for x in good if x["hw_lens_enc_clean"]]
        if not all((
            len(s) == int(b["total_frames"]),
            len(good) == int(b["steady_frames"]),
            len(enc) == int(b["steady_clean_hw_frames"]),
            max(enc) - min(enc) == int(b["steady_hw_p2p"]),
            all(int(x["frame_in_burst"]) == i and x["group_id"] == b["group_id"]
                for i, x in enumerate(s)),
            all(int(y["shutter_count"]) == int(x["shutter_count"]) + 1 for x, y in pairwise(s)),
        )):
            raise ValueError(f"{b['burst_id']} 的帧序或汇总不一致")
    return idx


def box(x):
    return tuple(x[k] for k in BOX)


def adjacent(rows):
    """Filter after pairing to avoid bridging gaps. Keep original frame parity."""
    for x, y in pairwise(rows):
        if (x["burst_id"] != y["burst_id"] or
                int(y["frame_in_burst"]) != int(x["frame_in_burst"]) + 1 or
                int(y["shutter_count"]) != int(x["shutter_count"]) + 1):
            continue
        if any(z["frame_phase"] != STEADY or z["focus_result"] != "1" for z in (x, y)):
            continue
        if any(x[k] != y[k] for k in ("iso", "shutter_s", "fnumber")):
            continue
        values = [float(z["box_tenengrad"] or 0) for z in (x, y)]
        if min(values) <= 0 or not np.isfinite(values).all():
            continue
        valid = all(z["dma_fallback_flag"] == "0" and z["hw_lens_enc_clean"] for z in (x, y))
        step = abs(int(x["hw_lens_enc_clean"]) - int(y["hw_lens_enc_clean"])) if valid else None
        yield dict(burst=x["burst_id"], same=box(x) == box(y),
                   same_dist=bool(x["lens_dist_code"] and x["lens_dist_code"] == y["lens_dist_code"]),
                   ratio=max(values) / min(values), step=step,
                   even=int(x["frame_in_burst"]) % 2 == 0)


def pair_table(idx):
    groups = defaultdict(list)
    for rows in idx.values():
        groups[rows[0]["group_id"]].extend(adjacent(rows))
    groups["PF_Birds"] = [p for rows in idx.values() if is_bird(rows[0]) for p in adjacent(rows)]
    for label, ps in groups.items():
        splits = {
            "all": ps,
            "changed_box": [p for p in ps if not p["same"]],
            "same_box": [p for p in ps if p["same"]],
            "same_even_start": [p for p in ps if p["same"] and p["even"]],
            "same_zero_code_change": [p for p in ps if p["same"] and p["step"] == 0],
            "same_nonzero_code_change": [p for p in ps if p["same"] and p["step"]],
        }
        for name, pairs in splits.items():
            scores = [p["ratio"] for p in pairs]
            yield dict(group=label, subset=name, n=len(pairs),
                       n_bursts=len({p["burst"] for p in pairs}),
                       n_ge_1p5=sum(v >= 1.5 for v in scores),
                       n_ge_2=sum(v >= 2 for v in scores), n_ge_3=sum(v >= 3 for v in scores),
                       bursts_ge_2=len({p["burst"] for p in pairs if p["ratio"] >= 2}),
                       max_ratio=round(max(scores), 4) if scores else None)


def is_bird(x):
    return x["lens_model"] == NIKKOR and x["focus_mode"] == "AF-C" and x["subject_detect"] == "Birds"


def harmonic(t, y, labels=None, freq=FREQ):
    """Partial R² for sinusoidal regressors after removing nuisance terms from both sides."""
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    freq = np.asarray(freq, dtype=float)
    if len(t) != len(y) or len(t) < 6 or not np.all(np.diff(t) > 0):
        raise ValueError("时间与读数长度须一致，且至少六个时点严格递增")
    if not np.isfinite(y).all() or not np.isfinite(t).all():
        raise ValueError("输入必须有限")
    t = t - t[0]
    # A conservative effective-rate gate, not an exact irregular-sampling Nyquist bound.
    if max(freq) >= 0.5 * (len(t) - 1) / t[-1]:
        return None
    base = np.column_stack([np.ones_like(t), t])
    if labels is not None:
        categories = dict.fromkeys(labels)
        base = np.column_stack([t] + [[float(a == k) for a in labels] for k in categories])
    rank = np.linalg.matrix_rank(base)
    if len(t) - rank < 4:
        return None
    trend = np.linalg.qr(base)[0] if rank == base.shape[1] else np.linalg.svd(base, full_matrices=False)[0][:, :rank]

    def residual(a):
        return a - trend @ (trend.T @ a)

    yr = residual(y)
    ss = yr @ yr
    if ss < max(1., float(y @ y)) * 1e-20:
        return None
    phase = 2 * np.pi * t[:, None] * freq
    sin = residual(np.sin(phase))
    cos = residual(np.cos(phase))
    # Solve the 2 x 2 normal equations independently at each frequency.
    a = np.sum(sin * sin, axis=0)
    b = np.sum(sin * cos, axis=0)
    c = np.sum(cos * cos, axis=0)
    u, v = yr @ sin, yr @ cos
    det = a*c - b*b
    if np.any(det <= 1e-12):
        raise ValueError("正余弦在此时基或分组下不可辨识")
    power = (c*u*u - 2*b*u*v + a*v*v) / (ss * det)
    band = np.flatnonzero((freq >= 5) & (freq <= 7))
    best = int(np.argmax(power))
    target = band[np.argmax(power[band])]
    return dict(df=int(len(t)-rank), peak_hz=float(freq[best]), peak_r2=round(float(power[best]), 5),
                band_hz=float(freq[target]), band_r2=round(float(power[target]), 5))


def summarize(rows):
    return dict(n=len(rows), peak_in_band=sum(5 <= x["peak_hz"] <= 7 for x in rows),
                median_band_r2=round(float(np.median([x["band_r2"] for x in rows])), 5),
                max_band_r2=max(x["band_r2"] for x in rows))


def challenge(t, y):
    """Positive control: would a stable, additive 84-code peak-to-peak wave be visible?"""
    trials = []
    for f in (5, 6, 7):
        for p in range(12):
            wave = 42 * np.sin(2 * np.pi * (f * t + p/12))
            fit = harmonic(t, y + wave)
            trials.append((abs(fit["peak_hz"] - f), fit["band_r2"]))
    return dict(trials=len(trials), recovered_within_0p5=sum(a <= 0.5 for a, _ in trials),
                min_band_r2=min(b for _, b in trials))


def inspect_fast(rows, t, y):
    ages = [int(x["drive_age_ms"]) for x in rows]
    # The prefix is defined by the first 65535 sentinel, not a hand-picked window.
    cut = ages.index(65535) if 65535 in ages else len(ages)
    prefix = rows[:cut]
    windows = []
    for start in range(0, len(y)-29, 6):
        piece = slice(start, start+30)
        fit = harmonic(t[piece], y[piece], freq=FREQ[FREQ >= 2])
        if fit:
            windows.append(fit)
    runs = [(len(list(g)), int(value)) for value, g in groupby(y)]
    # Independent timing checks only. The packet sequence is not an exposure timestamp.
    deltas = np.diff([int(x["lens_pkt_seq"]) for x in rows]) % 256
    packet = np.cumsum(np.r_[0, deltas]) / 1000
    return dict(
        age_prefix_n=cut, age_start_ms=ages[0], age_end_ms=ages[cut-1],
        age_increasing=bool(np.all(np.diff(ages[:cut]) > 0)),
        at_drive_unique=len({x["lens_pos_at_drive"] for x in prefix}),
        enc_unique=len(set(y[:cut])), enc_p2p=int(np.ptp(y)),
        longest_flat_n=max(runs)[0], longest_flat_code=max(runs)[1],
        af_seq_deltas=sorted(set(map(int, np.diff([int(x["af_seq"]) for x in rows])))),
        packet_dt_range=[int(min(deltas)), int(max(deltas))],
        packet_elapsed_s=round(float(packet[-1]), 3),
        packet_clock=harmonic(packet, y) if min(deltas) > 0 else None,
        wider_search=harmonic(t, y, freq=np.arange(100, 2501)/100),
        windows=summarize(windows) if windows else None,
        positive_control=challenge(t, y),
    )


def spectra(idx):
    output, fast = [], {}
    for key, rows in idx.items():
        if not is_bird(rows[0]):
            continue
        good = [x for x in rows if x["frame_phase"] == STEADY and
                x["dma_fallback_flag"] == "0" and x["hw_lens_enc_clean"]]
        centis = np.rint(np.array([float(x["epoch_s"]) for x in good]) * 100).astype(np.int64)
        t = (centis - centis[0]) / 100
        y = np.array([int(x["hw_lens_enc_clean"]) for x in good])
        fps = (len(t) - 1) / t[-1]
        labels = [box(x) for x in good]
        cases = {
            "recorded": (t, y, None),
            "uniform": (np.linspace(0, t[-1], len(t)), y, None),
            "winsor": (t, np.clip(y, *np.percentile(y, [5, 95])), None),
            "box_adjusted": (t, y, labels),
        }
        for case, (ts, values, boxes) in cases.items():
            fit = harmonic(ts, values, boxes)
            if fit is None and case != "recorded":
                continue
            output.append(dict(burst=key, group=rows[0]["group_id"], scene=rows[0]["scene_occlusion"],
                               series=case, n=len(t), span_s=float(t[-1]), fps=round(float(fps), 3),
                               max_gap_ms=int(np.max(np.diff(centis))*10), n_boxes=len(set(labels)),
                               usable=bool(fit), **(fit or {})))
        if fps > 50:
            fast[key] = inspect_fast(good, t, y)
    return output, fast
def changes(y, threshold):
    """Count sign changes of retained increments. No interpolation over flat runs."""
    d = np.diff(y)
    direction = np.signbit(d[np.abs(d) >= threshold])
    return int(np.count_nonzero(direction[1:] != direction[:-1]))


def turn_table(idx, bursts):
    for b in bursts:
        s = idx[b["burst_id"]]
        if not is_bird(s[0]):
            continue
        q = [x for x in s if x["frame_phase"] == STEADY and
             x["dma_fallback_flag"] == "0" and x["hw_lens_enc_clean"]]
        y = np.array([int(x["hw_lens_enc_clean"]) for x in q])
        seconds = round(float(q[-1]["epoch_s"]) - float(q[0]["epoch_s"]), 2)
        if changes(y, 1) != int(b["steady_hw_rev"]):
            raise ValueError("换向数未复现 " + b["burst_id"])
        item = dict(burst=b["burst_id"], group=b["group_id"], span_s=seconds, n=len(y))
        for k in [1, 2, 5, 10]:
            count = changes(y, k)
            item[f"rev_{k}"] = count
            item[f"cycles_per_s_{k}"] = round(count / (2*seconds), 5)
        yield item


def step_bins(idx):
    # Fixed decimal cut points, reserved for one lens. Do not tune on observed sharpness.
    pairs = [p for rows in idx.values() if is_bird(rows[0]) for p in adjacent(rows)
             if p["same"] and p["step"] is not None]
    result = {}
    for label, same in (("all", False), ("unchanged_dist", True)):
        sub = [p for p in pairs if p["same_dist"] or not same]
        groups = {"total": sub, "zero": [p for p in sub if p["step"] == 0],
                  "1_to_9": [p for p in sub if 1 <= p["step"] <= 9],
                  "10_plus": [p for p in sub if p["step"] >= 10]}
        result[label] = {k: dict(n=len(ps), ge2=sum(p["ratio"] >= 2 for p in ps),
                                bursts=len({p["burst"] for p in ps})) for k, ps in groups.items()}
    return result


def box_compare(idx):
    """Observed risk difference, first averaged within burst then across bursts."""
    results = {}
    for subset in ("same_box", "same_even", "same_odd", "changed_box"):
        diffs = []
        pooled = Counter()
        for rows in idx.values():
            if not is_bird(rows[0]):
                continue
            pairs = [p for p in adjacent(rows) if p["same"] == subset.startswith("same")
                     and p["step"] is not None]
            if subset in {"same_even", "same_odd"}:
                pairs = [p for p in pairs if p["even"] == (subset == "same_even")]
            rates = []
            for changed in (False, True):
                seq = [p for p in pairs if bool(p["step"]) == changed]
                hits = sum(p["ratio"] >= 2 for p in seq)
                label = "moved" if changed else "still"
                pooled[label] += len(seq)
                pooled[label+"_ge2"] += hits
                if seq:
                    rates.append(hits / len(seq))
            if len(rates) == 2:
                diffs.append(rates[1] - rates[0])
        if len(diffs) >= 2:
            loo = [(sum(diffs)-v) / (len(diffs)-1) for v in diffs]
            results[subset] = dict(pooled=pooled, comparable_bursts=len(diffs),
                                   higher=sum(d > 0 for d in diffs), tied=diffs.count(0),
                                   lower=sum(d < 0 for d in diffs),
                                   mean_diff=round(sum(diffs)/len(diffs), 6),
                                   leave_one_burst_range=[round(f(loo), 6) for f in (min, max)])
    return results


def timing_summary(rows):
    targets = [x for x in rows if x["drive_target_pos"]]
    special = [x for x in targets if x["servo_cmd_step"] == "-682"]
    return dict(
        n=len(rows), nonblank_target=len(targets),
        age_median_ms=float(np.median([int(x["drive_age_ms"]) for x in rows])),
        sentinel_candidate_n=len(special),
        target_above=sum(int(x["drive_target_pos"]) > int(x["lens_pos_at_drive"]) for x in special),
        target_below=sum(int(x["drive_target_pos"]) < int(x["lens_pos_at_drive"]) for x in special),
        same_as_target_minus_start=sum(
            int(x["servo_cmd_step"]) == int(x["drive_target_pos"])-int(x["lens_pos_at_drive"])
            for x in targets),
    )


def compute(folder, fetch=False):
    rows, bursts, manifest = read_pinned(folder, fetch)
    idx = index_data(rows, bursts, manifest)
    series, fast = spectra(idx)
    turns = list(turn_table(idx, bursts))
    usable = [x for x in series if x["series"] == "recorded" and x["usable"]]
    pf20 = [x for b in usable if b["fps"] < 30 for x in idx[b["burst"]] if x["frame_phase"] == STEADY]
    v = [x for x in rows if x["lens_model"] == VILTROX]
    flagged = [x for x in v if x["dma_fallback_flag"] == "1"]
    mount = {k: dict(Counter(x["mount"] for x in s))
             for k, s in idx.items() if s[0]["lens_model"] == VILTROX}
    summary = dict(
        revision=REV, sha256=PINS, frames=len(rows), bursts=len(bursts),
        phase=dict(Counter(x["frame_phase"] for x in rows)),
        steady_not_one=[x["file"] for x in rows if x["frame_phase"] == STEADY and x["focus_result"] != "1"],
        no_box_but_one=sum(x["frame_phase"] == "DROP_NO_AF_BOX" and x["focus_result"] == "1" for x in rows),
        viltrox=dict(n=len(v), mount=dict(Counter(x["mount"] for x in v)),
                     by_burst=mount, flagged_n=len(flagged),
                     flagged_mount=dict(Counter(x["mount"] for x in flagged)),
                     flagged_clean_filled=sum(bool(x["hw_lens_enc_clean"]) for x in flagged),
                     unflagged_mount=dict(Counter(x["mount"] for x in v if x["dma_fallback_flag"] == "0"))),
        pf_bird_20=timing_summary(pf20), fps60=fast, box_contrast=box_compare(idx),
        harmonic={case: summarize([x for x in series if x["series"] == case and x["usable"]])
                  for case in ("recorded", "uniform", "winsor", "box_adjusted")},
        step_bins=step_bins(idx),
        by_scene={scene: summarize([x for x in usable if x["scene"] == scene])
                  for scene in sorted({x["scene"] for x in usable})},
        max_gap_le_90ms=summarize([x for x in usable if x["max_gap_ms"] <= 90]),
    )
    for label, keys in (("rate_eligible", {x["burst"] for x in usable}), ("rate_60", set(fast))):
        selected = [x for x in turns if x["burst"] in keys]
        summary[label] = {}
        for k in [1, 2, 5, 10]:
            rates = [x[f"cycles_per_s_{k}"] for x in selected]
            summary[label][str(k)] = dict(
                n=len(selected), n_in_band=sum(5 <= rate <= 7 for rate in rates),
                median=round(float(np.median(rates)), 5),
                pooled=round(sum(x[f"rev_{k}"] for x in selected) / (2*sum(x["span_s"] for x in selected)), 5))
    return summary, {"pairs.csv": list(pair_table(idx)), "spectrum.csv": series, "turns.csv": turns}


def save(out, summary, tables):
    out.mkdir(parents=True, exist_ok=True)
    names = ["summary.json", *tables]
    for name in names:
        path = out / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"输出路径无效 {path}")
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n")
    for name, values in tables.items():
        with (out / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(values[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(values)


def main(argv=None):
    parser = argparse.ArgumentParser(description="复核 Z8 04.24 连拍的清洗、相邻帧、换向数与周期性")
    parser.add_argument("--data", type=Path, required=True, help="三份上游 CSV/JSON 所在目录")
    parser.add_argument("--out", type=Path, required=True, help="写入或更新汇总 JSON 和三张聚合 CSV 的目录")
    parser.add_argument("--fetch", action="store_true", help="仅补取缺失的数据表，固定提交并校验 SHA-256，不获取固件")
    args = parser.parse_args(argv)
    try:
        summary, tables = compute(args.data, args.fetch)
        save(args.out, summary, tables)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    h = summary["harmonic"]["recorded"]
    print(f"已校验 {summary['frames']} 帧，{summary['bursts']} 趟。"
          f"500 PF 鸟靶 1–8 Hz 搜索中，{h['peak_in_band']}/{h['n']} 趟主峰在 5–7 Hz。"
          f"汇总目录 {args.out}")


if __name__ == "__main__":
    main()
