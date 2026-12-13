"""Prepare independent prefixes and adjacent, still-unfiltered targets from pinned Z8 tables."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
from math import copysign, log, log1p
from pathlib import Path
from statistics import median

import numpy as np

from .z8_direction import LENS, MATCH, PINS, REV, pinned

PLAN = Path(__file__).resolve().parents[1]/"examples"/"z8_prediction"/"plan.json"
PLAN_SHA = "15216b4b174a3dd4faed73b73ea70b1238901ee006c7d67b82d2fbeb291ff35e"
BOX = ("af_x", "af_y", "box_w", "box_h")
HISTORY = ("start", "log_ms", "step", "abs_step", "mean_abs3", "offset3",
           "score", "log_ratio", "abs_ratio", "box_size", "box_changed")
PHASE = ("defocus", "abs_defocus", "rel_span", "contrast_span")
DRIVE = ("travel", "abs_travel", "residual", "abs_residual", "target_present",
         "age", "age_saturated")
FEATURES = HISTORY + PHASE + DRIVE
N_HISTORY = len(HISTORY)
N_PHASE = len(PHASE)


def frozen():
    raw = PLAN.read_text(encoding="utf-8").encode("utf-8")
    if hashlib.sha256(raw).hexdigest() != PLAN_SHA or json.loads(raw)["rev"] != REV:
        raise ValueError("本次冻结的方案与数据提交不匹配")
    return json.loads(raw)


def score(row):
    value = Decimal(row["box_tenengrad"] or 0)*100
    if not value.is_finite() or value < 0 or int(value) != value:
        raise ValueError("锐度分数不可读")
    return int(value)


def measured(row):
    return row["has_e7at"] == "3" and row["hw_lens_enc"] != "" and score(row) > 0


def signed(x):
    return copysign(log1p(abs(x)), x)


def code(row):
    return int(row["hw_lens_enc"])


def ms(row):
    return int((Decimal(row["epoch_s"])*1000).to_integral_value())


def comparable(a, b):
    """Retrospective slice, never part of eligibility, training or features."""
    return (all(r["frame_phase"] == "STEADY_VALID" and r["focus_result"] == "1"
                and r["dma_fallback_flag"] == "0" and r["hw_lens_enc_clean"] for r in (a, b))
            and all(a[k] and a[k] == b[k] for k in MATCH))


def prefix_features(prefix):
    """Input contains only the last 1..4 consecutive readable records ending at t."""
    row = prefix[-1]
    history = prefix[-4:-1]
    score_t = log(score(row)/100)
    z = code(row)
    if history:
        prev = history[-1]
        dt = ms(row)-ms(prev)
        if dt <= 0:
            raise ValueError("时间顺序错误")
        positions = [code(r) for r in history]
        step = signed(z-positions[-1])
        travel = sum(abs(y-x) for x, y in zip(positions, positions[1:]+[z]))
        center = signed(z-median(positions))
        ratio = log(score(row)/score(prev))
        moved = int(any(row[k] != prev[k] for k in BOX))
    else:
        dt = step = travel = center = ratio = moved = 0
    box = .5*log(int(row["box_w"])*int(row["box_h"]))
    common = (int(not history), log1p(dt), step, abs(step), log1p(travel/max(len(history), 1)),
              center, score_t, ratio, abs(ratio), box, moved)
    phase = signed(int(row["pdaf_final_def"]))
    optical = (phase, abs(phase), log1p(int(row["pdaf_rel_span"])), log1p(int(row["pdaf_contrast_span"])))
    at = signed(z-int(row["lens_pos_at_drive"]))
    available = row["drive_target_pos"] != ""
    residual = signed(int(row["drive_target_pos"])-z) if available else 0
    age = int(row["drive_age_ms"])
    drive = (at, abs(at), residual, abs(residual), int(available), log1p(min(age, 200)),
             int(age == 65535))
    return common + optical + drive


def features_by_time(rows):
    """Compute all prefixes before attaching any t+1 labels."""
    prefix, out = [], []
    for i, row in enumerate(rows):
        if (int(row["frame_in_burst"]) != i or
                (i and (rows[i-1]["burst_id"] != row["burst_id"] or
                        int(row["shutter_count"]) != int(rows[i-1]["shutter_count"])+1))):
            raise ValueError("趟内编号或快门号不连续")
        if measured(row):
            prefix = prefix[-3:]+[row]
            out.append(prefix_features(prefix))
        else:
            prefix.clear()
            out.append(None)
    return out


@dataclass(frozen=True)
class Sample:
    burst: str
    group: str
    fps: int
    index: int
    x: tuple
    previous: tuple | None
    step: int
    before: int
    after: int
    same: bool
    delta_ms: int
    delta_seq: int

    def event(self, outcome):
        if outcome.startswith("move"):
            return abs(self.step) >= int(outcome[4:])
        scale = {"drop15": 15, "drop20": 20, "drop30": 30}[outcome]
        return 10*self.before >= scale*self.after


def samples(rows):
    """In the pinned cohort both outcomes have exactly the same coverage."""
    features = features_by_time(rows)
    audit = Counter(all_edges=len(rows)-1, missing_t=0, missing_next=0)
    out = []
    for i, (a, b) in enumerate(zip(rows, rows[1:])):
        if features[i] is None:
            audit["missing_t"] += 1
            continue
        if features[i+1] is None:
            if bool(b["hw_lens_enc"]) != bool(score(b)):
                raise ValueError("两终点缺失模式不同，须分别审计")
            audit["missing_next"] += 1
            continue
        g = a["group_id"]
        fps = {"L6b-10fps": 10, "L6b-60fps": 60}.get(g, 20)
        out.append(Sample(a["burst_id"], g, fps, i, features[i], features[i-1] if i else None,
                          code(b)-code(a), score(a), score(b), comparable(a, b),
                          ms(b)-ms(a), (int(b["af_seq"])-int(a["af_seq"])) % 65536))
    audit["scorable"] = len(out)
    return out, audit


def read(folder):
    source, bursts = pinned(folder)
    edges, counts = [], Counter()
    telemetry = []
    for burst in bursts:
        key = burst["burst_id"]
        if not "B06" <= key <= "B30":
            continue
        records = source[key]
        if len(records) != int(burst["total_frames"]):
            raise ValueError("趟长与记录不一致")
        for r in records:
            if (r["lens_model"], r["focus_mode"], r["subject_detect"], r["group_id"]) != (
                    LENS, "AF-C", "Birds", burst["group_id"]):
                raise ValueError("原始分组已变化")
            if bool(r["hw_lens_enc"]) != bool(score(r)) or bool(r["hw_lens_enc"]) != measured(r):
                raise ValueError("两终点或遥测的缺失模式已变，须分别审计")
            if measured(r):
                telemetry.append(r)
        part, log_counts = samples(records)
        edges.extend(part)
        for k, n in log_counts.items():
            counts[k] += n
    audit = dict(commit=REV, pins=PINS, plan_sha256=PLAN_SHA, all_frames=sum(map(len, source.values())),
                 cohort_frames=counts["all_edges"]+len({x.burst for x in edges}),
                 counts=dict(counts), recorded=len(telemetry),
                 raw_vs_clean=sum(r["hw_lens_enc"] != r["hw_lens_enc_clean"] for r in telemetry),
                 recomputed_travel_differences=sum(int(r["travel_since_drive"]) != code(r)-int(r["lens_pos_at_drive"])
                                                   for r in telemetry),
                 target_absent=sum(not r["drive_target_pos"] for r in telemetry),
                 common_servo=dict(Counter(r["servo_cmd_step"] for r in telemetry).most_common(3)),
                 phase_q8=dict(Counter(r["pdaf_defocus_q8"] for r in telemetry)),
                 age_ms_34=sum(r["drive_age_ms"] == "34" for r in telemetry),
                 saturated_age=sum(r["drive_age_ms"] == "65535" for r in telemetry),
                 features=FEATURES)
    return edges, audit


def arrays(edges, outcome, delay=False):
    x = np.asarray([r.previous if delay else r.x for r in edges], dtype=np.float64)
    if x.shape != (len(edges), len(FEATURES)) or not np.isfinite(x).all():
        raise ValueError("存在缺失或非法预测变量")
    return (x, np.asarray([r.event(outcome) for r in edges], dtype=float),
            np.asarray([r.burst for r in edges]), np.asarray([r.group for r in edges]))
