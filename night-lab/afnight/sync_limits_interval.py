"""Exact red-pulse timing integration for fixed shot and phone phases."""
from __future__ import annotations

import argparse
from pathlib import Path
from dataclasses import replace

from . import sync_limits as model


def uncovered(radius, half, samples):
    """Length of [-radius, radius] outside the union of equal-radius intervals."""
    total, last = 0, -radius
    for t in sorted(samples):
        left, right = t-half, t+half
        total += max(0, min(left, radius)-last)
        last = max(last, right)
        if last >= radius:
            break
    return total+max(0, radius-last)


def integrate(c, grid):
    if c.hz != 60 or c.step != 50 or c.event != "red_gap":
        raise ValueError("Expected a 50 ms slot at 60 Hz and one red interval")
    slot = model.schedule(c, 40)
    hc = c.shutter*model.MS//2
    hp = c.integrate*model.MS//2
    red = model.times(c.lcd)//2
    radii = (50*model.MS, red, red+hc)
    counts = [[0, 0, 0] for _ in range(2)]
    for phase in model.phases(model.times(c.phone), 2*grid):
        first, around, _ = model.witnesses(slot, c, phase)
        for shot in model.phases(slot.duration, grid):
            if model.direct(slot, shot, hc) != 0:
                continue
            for j, frames in enumerate((first, around)):
                if not frames:
                    continue
                times = [t-shot+(c.phone_offset-c.camera_offset)*model.MS for t in frames]
                for col, radius in enumerate(radii):
                    counts[j][col] += uncovered(radius, red+hp, times)
    for rule, (yes, mid, whole) in zip(("first", "guard"), counts):
        scale = 100*model.MS * grid * 2*grid
        yield dict(case=c.id, rule=rule, grid=grid,
                   G_pct_all=round(100*yes/scale, 6),
                   G_mid_error_pct_all=round(100*mid/scale, 6),
                   mid_pct_of_G=round(100*mid/yes, 6),
                   window_pct_of_G=round(100*whole/yes, 6))


def table():
    rows = []
    for c in (replace(model.GAP, id="red_gap30", phone=30), model.GAP,
              replace(model.GAP, id="red_gap_fast_lcd", lcd=120)):
        for grid in (50, 100, 200):
            rows.extend(integrate(c, grid))
    return model.as_csv(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="write one new CSV instead of comparing")
    args = parser.parse_args()
    result = table()
    if args.out is not None:
        with args.out.open("x", encoding="utf-8", newline="") as f:
            f.write(result)
    elif (model.OUT/"interval.csv").read_text(encoding="utf-8") != result:
        raise SystemExit("Interval table mismatch")
    print("interval.csv", len(result.splitlines())-1)


if __name__ == "__main__":
    main()
