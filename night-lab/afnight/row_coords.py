"""Enumerate two RawTherapee row-selection rules for its Z 6 profile.

Reference commit ed85e6628fdc7a7ef305cb8c32c7075f70111abf, rtengine/
camconst.json L2127-2132 and pdaflinesfilter.cc L134-167, L261-303.
No photographs, pixel filtering or camera lookup. Only [0,12] is modeled.
"""

import argparse
import csv
from hashlib import sha256
import io
from math import exp
from pathlib import Path

TABLE = Path(__file__).resolve().parents[1] / "examples/rows/coords.csv"
HEIGHTS = (2672, 4040)
PERIOD = 12
OFFSET = 32
# SHA-256 of 6,712 rows from an isolated, compiled C++ control-flow check.
# Layout in probe_lines(). This is a check of rows and weights, not images.
CPP_DIGEST = "53992a7efee69d098cf456e9bb394604dd0bd27fd7d2d8038d27fff083a1c278"


def line_weight(y, offset=OFFSET):
    """Individual mosaic row multiplier, including C++ negative-remainder behavior."""
    if y < 0:
        raise ValueError("Expected a zero-based row")
    if y < offset:
        # For a negative C++ remainder the first boundary is zero, with no
        # predecessor. A symmetric Python modulo would wrap the top incorrectly.
        distance = (offset-y) % PERIOD
    else:
        rem = (y-offset) % PERIOD
        distance = min(rem, PERIOD-rem)
    return (1, 1, .8, .5, .2)[distance] if distance < 5 else 0


def marker_rows(height):
    """Centers and calls to the separate bright-outlier detector's markLine()."""
    if height < 3:
        raise ValueError("No interior rows")
    centers = set(range(OFFSET, height-1, PERIOD))
    visits = {y for c in centers for y in (c-1, c, c+1) if 0 < y < height-1}
    return centers, visits


def probe_lines():
    """Canonical C++ output, no header, LF. Offset 33 and 34 are controls."""
    for height in HEIGHTS:
        _, visits = marker_rows(height)
        for y in range(height):
            weights = [line_weight(y, offset) for offset in (32, 33, 34)]
            yield ",".join(map(str, (height, y, *weights, int(y in visits))))+"\n"


def summarize(height):
    centers, visits = marker_rows(height)
    for phase in range(PERIOD):
        ys = range(phase, height, PERIOD)
        row = 48+phase  # beyond all three offsets
        yield dict(height=height, phase=phase, rggb_row="G2 B" if phase % 2 else "R G1",
                   example_y=row, weight32=line_weight(row), control33=line_weight(row, 33),
                   control34=line_weight(row, 34), rows=len(ys),
                   nonzero32=sum(line_weight(y) > 0 for y in ys),
                   full32=sum(line_weight(y) == 1 for y in ys),
                   mark_centers32=sum(y in centers for y in ys),
                   mark_visits32=sum(y in visits for y in ys))


def table_text():
    if sha256("".join(probe_lines()).encode("ascii")).hexdigest() != CPP_DIGEST:
        raise ValueError("Rows differ from the C++ control")
    rows = [r for h in HEIGHTS for r in summarize(h)]
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def compare_blue(phases):
    """Post-hoc comparison of two equally weighted rows. No filter applied."""
    for key in ("7745", "7744", "7746", "3582"):
        rows = [r for r in phases if r["id"] == key and r["cfa"] == "B" and r["metric"] == "h1"]
        if (sorted(int(r["phase"]) for r in rows) != list(range(1, 12, 2))
                or len({r["n"] for r in rows}) != 1):
            raise ValueError("Need one contrast per blue phase from shared tiles")
        c = {int(r["phase"]): float(r["log_contrast"]) for r in rows}
        # Each C compares a phase to the mean log of the other five.
        # The direct log ratio is therefore 5/6 of the two C's difference.
        yield key, 100 * (1 - exp((c[9]-c[7]) * 5/6))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="write a new CSV instead of checking the included table")
    parser.add_argument("--contrast", action="store_true", help="also compare phases 9 and 7 in phases.csv")
    args = parser.parse_args()
    text = table_text()
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as f:
            f.write(text)
    elif TABLE.read_text(encoding="utf-8") != text:
        raise ValueError("Reference table differs")
    if args.contrast:
        with TABLE.with_name("phases.csv").open(encoding="utf-8", newline="") as f:
            for key, value in compare_blue(list(csv.DictReader(f))):
                print(f"{key}: stabilized blue h1, phase 9 vs phase 7, {value:.2f}% lower")
    print(f"Verified {sum(HEIGHTS)} modeled rows against the C++ control digest, no photographs read.")


if __name__ == "__main__":
    main()
