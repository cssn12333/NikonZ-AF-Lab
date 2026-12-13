"""Classify direction from calibrated three-card images. No training labels for query frames."""
from __future__ import annotations
from dataclasses import dataclass
import math
from statistics import median

NAMES=("near","center","far")


def check(rows):
    if rows is None or len(rows)!=3:
        raise ValueError("Expected three targets")
    for row in rows:
        for k in ("x","y","score","side","contrast"):
            if not math.isfinite(row[k]) or row[k]<=0:
                raise ValueError("Invalid "+k)
    if not rows[0]["x"]<rows[1]["x"]<rows[2]["x"]:
        raise ValueError("Expected left, center, right order")


def delta(rows):
    check(rows)
    return math.log(rows[0]["score"])-math.log(rows[2]["score"])


@dataclass(frozen=True)
class Calibration:
    reference:tuple
    peaks:tuple
    middle:float
    positive:float
    negative:float
    dead:float


def calibrate(refs):
    if set(refs)!=set(NAMES) or any(len(v)<3 for v in refs.values()):
        raise ValueError("每个焦面必须有至少三张有效参考。")
    axis={key:[delta(r) for r in rows] for key,rows in refs.items()}
    mid=median(axis["center"])
    pos=median(axis["near"])-mid
    neg=mid-median(axis["far"])
    if min(pos,neg)<math.log(1.08):
        raise ValueError("前后参考梯度差不足或方向相反，请核对卡片位置和手动合焦。")
    # Use a center-only dispersion estimate and fixed minimum dead zone.
    dead=3*1.4826*median(abs(v-mid) for v in axis["center"])
    if dead>=.75*min(pos,neg):
        raise ValueError("中卡参考波动过大。")
    reference=tuple({key:median(row[i][key] for row in refs["center"])
                     for key in ("x","y","side","contrast")} for i in range(3))
    peaks=tuple(median(r[i]["score"] for r in refs[key]) for i,key in enumerate(NAMES))
    return Calibration(reference,peaks,mid,pos,neg,dead)


def classify(rows,cal):
    """Index is a normalized contrast asymmetry. It is not a lens or distance scale."""
    check(rows)
    raw=NAMES[max(range(3),key=lambda j:rows[j]["score"])]
    if not cal:
        return {"raw":raw,"calibrated":"unknown","guarded":"unknown",
                "reason":"no_calibration","index":None,"ratios":None}
    diff=delta(rows)-cal.middle
    index=diff/(cal.positive if diff>0 else cal.negative)
    label="center" if abs(index)<.25 or abs(diff)<cal.dead else "near" if diff>0 else "far"
    ratios=[r["score"]/p for r,p in zip(rows,cal.peaks)]
    reason="ok"
    for row,ref in zip(rows,cal.reference):
        if not .92<=row["side"]/ref["side"]<=1.08:
            reason="size";break
        if math.hypot(row["x"]-ref["x"],row["y"]-ref["y"])>.20*ref["side"]:
            reason="placement";break
        if not .55<=row["contrast"]/ref["contrast"]<=1.50:
            reason="contrast";break
    if reason=="ok" and not .45<=max(ratios)<=1.65:
        reason="energy"
    return {"raw":raw, "calibrated":label, "guarded":label if reason=="ok" else "unknown",
            "reason":reason,"index":index,"ratios":ratios}
