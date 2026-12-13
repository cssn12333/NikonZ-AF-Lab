"""Z5II FX output scale, fixed thin lens, on-axis geometric defocus only.
No images, third-party modules, AF state, or camera access. Lengths in mm.
"""
import argparse
import csv
from decimal import Decimal as D, localcontext
from io import StringIO
import math
from pathlib import Path

PITCH = 35.9 / 6048
LENSES = (85, 35)
STOPS = (1.4, 1.8, 4.0)
DISTANCES = (800, 900, 1200, 1500, 1800, 2000, 2500, 3000, 4000, 5000, 8000)
OFFSETS = (2, 5, 10, 20, 50)
SCALES = (1, 2, 4)
TABLE = Path(__file__).with_name("distances.csv")


def positive(*values):
    if any(not math.isfinite(x) or x <= 0 for x in values):
        raise ValueError("Lengths and f-numbers must be finite and positive")


def object_distance(f, sensor_distance):
    """Larger root of u+v = sensor_distance for an initially focused thin lens."""
    positive(f, sensor_distance)
    if sensor_distance <= 4 * f:
        raise ValueError("Need sensor distance > 4f on the reduced-image branch")
    return (sensor_distance + math.sqrt(sensor_distance * (sensor_distance - 4 * f))) / 2


def diameter(f, n, u, delta):
    """Unsigned diameter in FX output pixels. delta>0 increases separation."""
    positive(f, n, u)
    if not math.isfinite(delta) or min(u, u + delta) <= f:
        raise ValueError("Both object distances must exceed f")
    return f * f * abs(delta) / (n * PITCH * (u - f) * (u + delta))


def shifts(f, n, u, pixels):
    """Positive displacement magnitudes toward and away at one given diameter."""
    positive(f, n, u, pixels)
    if u <= f or pixels * PITCH >= f / n:
        raise ValueError("Requested near boundary is outside the real-image model")
    r = pixels * PITCH * n * (u - f) / (f * f)
    return (u * r / (1 + r), u * r / (1 - r) if r < 1 else math.inf)


def response(pixels, period):
    """Signed sinusoidal amplitude ratio for a uniform disk, periods in pixels."""
    positive(period)
    if not math.isfinite(pixels) or pixels < 0:
        raise ValueError("Disk diameter must be finite and nonnegative")
    if not pixels:
        return 1.0
    a = math.pi * pixels / period
    count = max(192, 2 * math.ceil(a) + 1)
    angles = (math.pi * j / count for j in range(1, count))
    return 2 / count * math.fsum(
        math.sin(t) ** 2 * math.cos(a * math.cos(t)) for t in angles)


def setups():
    for f in LENSES:
        for sensor_mm in DISTANCES:
            for n in STOPS:
                yield f, n, sensor_mm


def table_bytes():
    buf = StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    cols = ["focal_mm", "f_number", "sensor_distance_m", "object_mm",
            "image_mm", "magnification"]
    for k in SCALES:
        cols.extend([f"toward_for_{k}px_mm", f"away_for_{k}px_mm"])
    for mm in OFFSETS:
        cols.extend([f"toward_{mm}mm_px", f"away_{mm}mm_px"])
    cols.extend(["signed_4px_period_toward_10mm", "signed_12px_period_toward_10mm"])
    w.writerow(cols)
    for f, n, sensor_mm in setups():
        u = object_distance(f, sensor_mm)
        v = f * u / (u - f)
        values = [u, v, v / u]
        for k in SCALES:
            values.extend(shifts(f, n, u, k))
        for mm in OFFSETS:
            values.extend(diameter(f, n, u, d) for d in (-mm, mm))
        values.extend(response(diameter(f, n, u, -10), t) for t in (4, 12))
        w.writerow([f, n, sensor_mm / 1000, *(f"{x:.9f}" for x in values)])
    return buf.getvalue().encode("utf-8")


# Independent check using the lens equation, upper/lower marginal rays and
# the Bessel series. Never import the application or any photo software.
def solve_initial(f, total):
    lo, hi = 2 * f, total - f
    for _ in range(170):
        mid = (lo + hi) / 2
        if 1 / mid + 1 / (total - mid) < 1 / f:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def trace(f, n, u, v, delta):
    half = f / (2 * n)

    def intercept(h):
        slope_in = h / (u + delta)
        return h + v * (slope_in - h / f)

    return abs(intercept(half) - intercept(-half)) * 6048 / D("35.9")


def bessel_check(pixels, period):
    """2 J1(x)/x, expanded directly with high-precision arithmetic."""
    pi = D("3.141592653589793238462643383279502884197169399375105820974944592307816406286")
    factor = -(pi * pixels / (2 * period)) ** 2
    term = total = D(1)
    for j in range(1, 512):
        term *= factor / (j * (j + 1))
        total += term
        if abs(term) < D("1e-54"):
            return total
    raise ArithmeticError("Series did not converge")


def validate():
    worst = {}
    counts = {}

    def check(label, value, reference, tolerance):
        gap = abs(float(value) - float(reference))
        if not math.isfinite(gap) or gap > tolerance:
            raise ArithmeticError((label, value, reference, gap))
        worst[label] = max(worst.get(label, 0), gap)
        counts[label] = counts.get(label, 0) + 1

    with localcontext() as ctx:
        ctx.prec = 96
        for f, n, total in setups():
            u = object_distance(f, total)
            fd, nd = D(f), D(str(n))
            ud = solve_initial(fd, D(total))
            vd = D(total) - ud
            check("object_mm", u, ud, 1e-10)
            for mm in (0, *(sign * d for d in OFFSETS for sign in (-1, 1))):
                truth = trace(fd, nd, ud, vd, D(mm))
                px = diameter(f, n, u, mm)
                check("ray_px", px, truth, 1e-10)
                for t in (4, 12):
                    check("signed_response", response(px, t), bessel_check(truth, t), 1e-10)
            for k in SCALES:
                near, far = shifts(f, n, u, k)
                if not 0 < near < far:
                    raise ArithmeticError("Asymmetry lost")
                for offset in (-near, far):
                    cross = trace(fd, nd, ud, vd, D(str(offset)))
                    check("inverted_ray_px", cross, k, 1e-10)
            other = 120 - f
            same_u = object_distance(other, total * other / f)
            check("same_scale", f / (u - f), other / (same_u - other), 1e-13)
        if not math.isinf(shifts(35, 4, 15000, 4)[1]):
            raise ArithmeticError("Expected unbounded far distance")
    for name in worst:
        print(f"{name}  n={counts[name]}  max_abs={worst[name]:.3g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write a new CSV, never overwrite")
    args = parser.parse_args()
    validate()
    data = table_bytes()
    if args.out:
        with args.out.open("xb") as handle:
            handle.write(data)
        print(f"Wrote {len(DISTANCES)*6} rows: {args.out.name}")
    elif TABLE.read_bytes().replace(b"\r\n", b"\n") != data:
        raise SystemExit("Recalculated values differ from distances.csv")
    else:
        print("distances.csv: 66 matching rows")


if __name__ == "__main__":
    main()
