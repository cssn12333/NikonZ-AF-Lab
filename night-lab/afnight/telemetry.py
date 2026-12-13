"""Synthetic non-identifiability check. No camera data or third-party packages."""
import argparse
import csv
from fractions import Fraction as F
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from random import Random

BASE = Path(__file__).resolve().parents[1] / "examples" / "telemetry"
A = (0, 2, 4, 6)
B = (0, 1, 5, 6)
SEED, N = 20261213, 65536
OFFSET, JUMP = 4000, 40


def taps(indices):
    return tuple(indices.count(i) for i in range(max(indices)+1))


def expected_corr(weights, lag):
    """Lag correlation of a linear combination of independent, unit-variance terms."""
    if lag < 0:
        raise ValueError("Require nonnegative lag")
    return F(sum(x*y for x, y in zip(weights, weights[lag:])), sum(x*x for x in weights))


def pearson(values, lag=1):
    """Pearson correlation of two overlapping, separately centered slices."""
    n = len(values)-lag
    if n < 2 or lag < 0:
        raise ValueError("Bad lag")
    a, b = values[:n], values[lag:]
    sx, sy = sum(a), sum(b)
    vx = n*sum(x*x for x in a)-sx*sx
    vy = n*sum(y*y for y in b)-sy*sy
    if min(vx, vy) <= 0:
        raise ValueError("Undefined correlation")
    return (n*sum(x*y for x, y in zip(a, b))-sx*sy)/math.sqrt(vx*vy)


def sensor(signs, indices):
    """Signs start 12 ticks before the first output. Readings start 6 ticks before."""
    return [4*sum(signs[t-i] for i in indices) for t in range(6, len(signs))]


def response(readings, indices):
    """Direct causal averaging. Float-free on the chosen synthetic signals."""
    out = []
    for t in range(6, len(readings)):
        value = sum(readings[t-i] for i in indices)
        out.append(value//4 if not value % 4 else F(value, 4))
    return out


def compare(signs, target):
    """Use different two-stage cascades with a common innovation sequence."""
    truth = [target(i-6) for i in range(len(signs)-6)]
    results = []
    for measurement, control in ((A, B), (B, A)):
        errors = sensor(signs, measurement)
        observed = response([a+b for a, b in zip(truth, errors, strict=True)], control)
        results.append((errors[6:], observed))
    return results


def encode(value):
    # Hypothetical quantizer only. No mapping to any MakerNote tag.
    return (value+4)//8


def fixed_target(signs):
    (a, y), (b, other) = compare(signs, lambda t: OFFSET)
    if y != other:
        raise ArithmeticError("Constant target disagreement")
    residual = [p-OFFSET for p in y]
    kernel = taps(tuple(i+j for i in A for j in B))
    rows = []
    for lag in range(len(kernel)+1):
        record = {"lag": lag}
        for name, data, weights in (("error_A", a, taps(A)), ("error_B", b, taps(B)),
                                    ("output", residual, kernel)):
            record[name+"_theory"] = str(expected_corr(weights, lag))
            record[name+"_sample"] = f"{pearson(data, lag):.7f}"
        rows.append(record)
    details = dict(kernel=kernel, same_exact_outputs=len(y), every_third_theory=str(expected_corr(kernel, 3)),
                   every_third_sample=round(pearson(residual[::3]), 7))
    return rows, details


def demonstrations(signs):
    moving = lambda t: OFFSET+t
    (a, y), (b, other) = compare(signs[:12+24], moving)
    if y != other:
        raise ArithmeticError("Affine target disagreement")
    trace = [dict(t=t, target=moving(t), error_A=a[t], error_B=b[t], output_A=p, output_B=q,
                  code_A=encode(p), code_B=encode(q)) for t, (p, q) in enumerate(zip(y, other, strict=True))]

    # Include three times before a known input step. No hidden values before
    # index zero are accessed; time is shifted back by three for presentation.
    jump = lambda t: OFFSET+JUMP*(t >= 3)
    demo = signs[:12+12]
    (_, noisy_a), (_, noisy_b) = compare(demo, jump)
    (_, mean_a), (_, mean_b) = compare([0]*len(demo), jump)
    table = []
    for i, (p, q) in enumerate(zip(mean_a, mean_b, strict=True)):
        t = i-3
        delta = {1: JUMP//4, 4: -JUMP//4}.get(t, 0)
        if p-q != delta or noisy_a[i]-noisy_b[i] != delta:
            raise ArithmeticError("Input step disagreement")
        table.append(dict(t=t, target=jump(i), mean_A=p, mean_B=q, expected_difference=delta,
                          paired_A=noisy_a[i], paired_B=noisy_b[i]))
    return trace, table


def ar_pair():
    """Independent versus AR(1) measurement errors. The marginal scales differ."""
    rng = Random(SEED+1)
    rho, sigma = .85, 8.
    small = sigma*math.sqrt((1-rho)/(1+rho))
    # Shared stationary initial output residual and shared Gaussian innovations.
    a = b = rng.gauss(0., small)
    iid, pos, ar = [], [], []
    for _ in range(N):
        z = rng.gauss(0., 1.)
        white = sigma*z
        a = rho*a + (1-rho)*white
        b = rho*b + small*math.sqrt(1-rho*rho)*z
        iid.append(white)
        pos.append(a)
        ar.append(b)
    if max(abs(x-y) for x, y in zip(pos, ar, strict=True)) >= 1e-12:
        raise ArithmeticError("One-pole equivalence")
    return [
        dict(model=name, error_sd=f"{sd:.7f}", response_memory=memory,
             true_error_corr=actual, sample_error_corr=f"{pearson(e):.7f}",
             true_output_corr=rho, sample_output_corr=f"{pearson(out):.7f}")
        for name, sd, memory, actual, e, out in (
            ("smoothed_iid", sigma, rho, 0, iid, pos),
            ("instant_ar", small, 0, rho, ar, ar))
    ]


def render():
    rng = Random(SEED)
    signs = [2*rng.getrandbits(1)-1 for _ in range(N+12)]
    corr, report = fixed_target(signs)
    trace, jump = demonstrations(signs)
    files = {}
    for name, rows in (("correlation", corr), ("moving", trace), ("step", jump), ("ar", ar_pair())):
        stream = io.StringIO()
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        files[name+".csv"] = stream.getvalue()
    report.update(synthetic_only=True, samples=N, sign_seed=SEED, gaussian_seed=SEED+1,
                  ar_output_difference_below=1e-12,
                  table_sha256_lf={k: sha256(v.encode()).hexdigest() for k, v in files.items()})
    files["summary.json"] = json.dumps(report, indent=2, sort_keys=True)+"\n"
    return files


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, help="a new directory for synthetic examples")
    args = p.parse_args()
    files = render()
    if args.out:
        if args.out.exists():
            p.error("Output directory must not exist")
        args.out.mkdir(parents=True)
        for name, value in files.items():
            (args.out/name).write_text(value, encoding="utf8", newline="\n")
    elif any((BASE/name).read_text("utf8") != value for name, value in files.items()):
        raise ValueError("Synthetic examples differ")
    print("Synthetic stationary correlation check. No camera data.")
    print(*files["correlation.csv"].splitlines()[:4], sep="\n")
    print(files["ar.csv"], end="")


if __name__ == "__main__":
    main()
