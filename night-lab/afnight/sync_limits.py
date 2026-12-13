"""Reproducible timing counterexamples for a static target and a direct number board.

All devices and delays here are hypothetical. Standard library only.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, replace
from io import StringIO
from math import gcd
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "examples/sync-limits"
MS = 14_400
SEC = 1000 * MS
GRID = 50


def times(rate):
    if SEC % rate:
        raise ValueError("Not an exact frame period")
    return SEC // rate


def phases(length, count):
    """Equal-weight bin centers on [0, length), exact in our integer units."""
    if length % (2*count):
        raise ValueError("Off grid")
    return range(length//(2*count), length, length//count)


@dataclass(frozen=True)
class Setup:
    id: str
    event: str = "steady"
    step: int = 50
    hz: int = 60
    phone: int = 60
    lcd: int = 60
    shutter: int = 4
    integrate: int = 2
    camera_offset: int = 0   # paper row minus board row on the still
    phone_offset: int = 0    # LCD row minus direct board row on the phone
    browser: str = "normal"
    drop: str = "none"
    grid: int = GRID


BASE = Setup("steady")
GAP = replace(BASE, id="red_gap", event="red_gap")
FALL = replace(BASE, id="fall", event="fall")
SKEW = replace(FALL, id="fall_skew", camera_offset=8, phone_offset=-6)
CASES = (
    BASE, replace(BASE, id="red", event="red"),
    replace(BASE, id="panel75", hz=75),
    replace(BASE, id="panel120", hz=120),
    replace(BASE, id="late", browser="late"),
    replace(BASE, id="skip", browser="skip"),
    replace(BASE, id="known_loss", drop="flagged"),
    replace(BASE, id="long_still", shutter=16),
    replace(BASE, id="long_phone", integrate=8),
    replace(BASE, id="long_both", shutter=16, integrate=8),
    replace(BASE, id="slow_board", step=100),
    replace(BASE, id="steady30", phone=30),
    replace(BASE, id="steady120", phone=120),
    FALL, replace(FALL, id="fall100", step=100),
    SKEW, replace(SKEW, id="fall_skew_reverse", camera_offset=-8, phone_offset=6),
    GAP, replace(GAP, id="red_gap30", phone=30),
    replace(GAP, id="red_gap120", phone=120),
    replace(GAP, id="red_gap100", step=100),
    replace(GAP, id="red_gap30_100", phone=30, step=100),
    replace(GAP, id="red_gap_skew", camera_offset=8, phone_offset=-6),
    replace(GAP, id="red_gap_fast_lcd", lcd=120),
    replace(GAP, id="red_gap_known_loss", drop="flagged"),
    replace(GAP, id="red_gap_hidden_loss", drop="hidden"),
    replace(GAP, id="black", event="black"),
    replace(GAP, id="black30", event="black", phone=30),
    replace(GAP, id="black_short", event="black", lcd=120),
    replace(GAP, id="fine_red_gap30", phone=30, grid=100),
    replace(FALL, id="fine_fall", grid=100),
)


@dataclass(frozen=True)
class Slot:
    previous: int
    duration: int
    after: int
    successor: int


def schedule(c, k):
    """Times at the same physical line of the board, relative to code k onset."""
    frame = times(c.hz)

    def present(num):
        return ((num*c.step*MS + frame-1)//frame)*frame

    a, b, d, e = (present(k+i)-present(k) for i in (-1, 1, 2, 3))
    if c.browser == "skip":
        return Slot(a, d, e, 2)  # k+1 never appears
    if c.browser == "late":
        b += frame
    if not a < 0 < b < d or c.browser not in ("late", "normal"):
        raise ValueError("Unsupported schedule")
    return Slot(a, b, d, 1)


def direct(slot, center, half):
    """Return relative code or None for a mixed/absent number."""
    low, high = center-half, center+half
    if 0 <= low and high <= slot.duration:
        return 0
    if slot.previous <= low and high <= 0:
        return -1
    if slot.duration <= low and high <= slot.after:
        return slot.successor
    return None


def pulse(c, center):
    """Single displayed interruption or change. Time 0 is paper exposure center."""
    if c.event == "steady":
        return "R", 0, 0
    if c.event == "red":
        return "R", -SEC, SEC
    if c.event == "fall":
        return "R", center, SEC
    if c.event in ("red_gap", "black"):
        half = times(c.lcd)//2
        return ("R" if c.event == "red_gap" else "U"), center-half, center+half
    raise ValueError("Unknown event")


def state(event, t, half):
    """Integrate the LCD light for a full interval. Mixed or black is unknown."""
    color, start, end = event
    if start == end:
        return "G"
    if not half:
        return color if start <= t < end else "G"
    if t+half <= start or t-half >= end:
        return "G"
    if start <= t-half and t+half <= end:
        return color
    return "U"


def classify(labels):
    """Accept only unanimous, unobscured samples."""
    if "U" in labels:
        return "obscured"
    if labels.count(labels[0]) != len(labels):
        return "change"
    return labels[0]


def witnesses(slot, c, phone_phase):
    """Get matching frames and immediate neighbours, before looking at LCD colour."""
    fp, hp = times(c.phone), c.integrate*MS//2
    matching = [t for t in range(phone_phase, slot.duration, fp) if direct(slot, t, hp) == 0]
    if matching and c.drop != "none":
        matching.pop(0)  # first clean k frame is lost
    if not matching:
        return (), (), "missing"
    first = (matching[0],)
    if c.drop == "flagged":
        return first, (), "loss"
    left = matching[0]-fp*(1+int(c.drop == "hidden"))
    right = matching[-1]+fp
    if direct(slot, left, hp) != -1 or direct(slot, right, hp) != 1:
        return first, (), "neighbour"
    return first, (left, *matching, right), ""


def theoretical(slot, c):
    """Bounds on absolute distance from midpoint to one supporting LCD sample."""
    diff = abs(c.phone_offset-c.camera_offset)*MS
    radius = (c.shutter+c.integrate)*MS//2
    return (slot.duration-radius+diff,
            max(times(c.phone)*(1+int(c.drop == "hidden"))//2, diff-radius))


class Counts:
    def __init__(self, name, rule):
        self.name, self.rule = name, rule
        self.outcome = dict(photo=0, missing=0, neighbour=0, loss=0,
                            obscured=0, change=0, G=0, R=0)
        self.mid_miss = self.window_miss = self.all_green = self.green_refused = 0
        self.max_distance = self.bound = 0

    def record(self, verdict, distance, bound, middle, whole):
        self.outcome[verdict] += 1
        self.all_green += int(whole == "G")
        if verdict in ("G", "R"):
            if distance > bound:
                raise AssertionError("Analytic bound failed")
            self.max_distance = max(self.max_distance, distance)
            self.bound = max(self.bound, bound)
        elif whole == "G":
            self.green_refused += 1
        if verdict == "G":
            self.mid_miss += int(middle != "G")
            self.window_miss += int(whole != "G")

    def row(self):
        counts = self.outcome
        n = sum(counts.values())
        refused = n-counts["G"]-counts["R"]
        judged = n > refused
        return dict(case=self.name, rule=self.rule, n=n, **counts, refused=refused,
                    whole_green=self.all_green, green_refused=self.green_refused,
                    G_mid_error=self.mid_miss, G_window_error=self.window_miss,
                    refused_pct=round(100*refused/n, 4),
                    mid_pct_of_G=round(100*self.mid_miss/counts["G"], 4) if counts["G"] else "",
                    window_pct_of_G=round(100*self.window_miss/counts["G"], 4) if counts["G"] else "",
                    max_nearest_ms=round(self.max_distance/MS, 5) if judged else "",
                    bound_ms=round(self.bound/MS, 5) if judged else "")


def simulate(c):
    grid = c.grid
    stats = [Counts(c.id, rule) for rule in ("first", "guard")]
    hc, hp = c.shutter*MS//2, c.integrate*MS//2
    if c.event in ("red_gap", "fall"):
        events = [pulse(c, t-50*MS) for t in phases(100*MS, 2*grid)]
    elif c.event == "black":
        period = times(c.lcd)
        events = [pulse(c, t-period//2) for t in phases(period, 2*grid)]
    else:
        events = [pulse(c, 0)]
    light = [(e, state(e, 0, 0), state(e, 0, hc)) for e in events]
    # Enumerate a full phase cycle between nominal switches and physical refresh.
    num = 1000//gcd(c.step*c.hz, 1000)
    for k in range(40, 40+num):
        slot = schedule(c, k)
        bounds = theoretical(slot, c)
        # Twice as many phone bins to resolve 2 ms integrations even at 30 fps.
        samples = [witnesses(slot, c, p) for p in phases(times(c.phone), 2*grid)]
        for shot in phases(slot.duration, grid):
            clean = direct(slot, shot, hc) == 0
            shift = (c.phone_offset-c.camera_offset)*MS-shot
            for first, group, why in samples:
                for i, frames in enumerate((first, group)):
                    rejection = "photo" if not clean else (why if not frames else "")
                    offsets = tuple(t+shift for t in frames)
                    distance = min(map(abs, offsets), default=0)
                    for event, middle, whole in light:
                        result = rejection or classify([state(event, t, hp) for t in offsets])
                        stats[i].record(result, distance, bounds[i], middle, whole)
    return [s.row() for s in stats]


def examples():
    """Hand-placed counterexamples in integer milliseconds, independent of the grid."""
    for name, fps, phone_phase, shot, offset, event in (
        ("first_only", 50, 9, 40, 0, ("R", -10, 1000)),
        ("invisible_red", 25, 9, 29, 0, ("R", -8, 8)),
        ("invisible_black", 25, 9, 29, 0, ("U", -8, 8)),
        ("skew_change", 50, 14, 46, -14, ("R", -2, 1000)),
        ("window_edge", 25, 9, 29, 0, ("R", 1, 8)),
    ):
        c = replace(BASE, phone=fps, phone_offset=offset)
        slot = schedule(c, 40)
        e = (event[0], event[1]*MS, event[2]*MS)
        first, group, reason = witnesses(slot, c, phone_phase*MS)
        if reason or direct(slot, shot*MS, 2*MS) != 0:
            raise AssertionError(name)
        readings = [t//MS-shot+offset for t in group]
        labels = [state(e, t*MS, MS) for t in readings]
        yield dict(case=name, phone_fps=fps, camera_code_center_ms=shot, phone_offset_ms=offset,
                   direct_ms=" ".join(str(t//MS) for t in group),
                   lcd_relative_ms=" ".join(map(str, readings)),
                   interruption=e[0], start_relative_ms=event[1], end_relative_ms=event[2],
                   LCD="".join(labels), first=labels[1], guard=classify(labels),
                   midpoint=state(e, 0, 0), whole=state(e, 0, 2*MS))


def as_csv(rows):
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def tables():
    return {"cases.csv": as_csv([vars(c) for c in CASES]),
            "results.csv": as_csv([r for c in CASES for r in simulate(c)]),
            "counterexamples.csv": as_csv(list(examples()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="write a new directory instead of comparing")
    args = parser.parse_args()
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=False)
    for name, content in tables().items():
        if args.out:
            (args.out/name).write_text(content, encoding="utf-8", newline="\n")
        elif (OUT/name).read_text(encoding="utf-8") != content:
            raise SystemExit("Mismatch: "+name)
        print(name, len(content.splitlines())-1)


if __name__ == "__main__":
    main()
