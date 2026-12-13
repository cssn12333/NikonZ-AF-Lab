"""Prediction noise at the requested target, before clipping or tracking.

Standard library only. No images, trajectories or camera parameters are read.
Rebuild analytic tables, a synthetic Gaussian check and selected comparisons
from the existing transfer counts. This is not a replay of the actuator.
"""
from __future__ import annotations

import argparse
import csv
from fractions import Fraction as F
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from random import Random

EX = Path(__file__).resolve().parents[1] / "examples"
BASE = EX / "lead-noise"
SOURCES = {
    "lead/plan.json": "5c32bc5fdcd99c7531b1e194642ace3dc6eee02ef4938718b5536b6c34bd8b98",
    "transfer/plan.json": "80393b084f73db1c24bcf08c200d4e402a996e9fbd4dec2485abb85bbe4a60c8",
    "transfer/coverage.csv": "fc5b2113dc8b83407e073164183616d3d90c210ee35a003215fabdb7a62c1e7f",
    "transfer/grid.csv": "6f382eb7e8d430b72975b9d19184fdf1726a81fa2d18d133f68a0a58b7ceeb37",
}
H = F(1, 16)  # seconds
SD = F(15, 10000)
ACC = F(12, 100)  # illustrative inverse-depth acceleration in 1/(m s^2)
AR = F(85, 100)
RHOS = (F(0), F(1, 4), F(1, 2), F(3, 4), AR, F(99, 100), F(1))
EXTRAS = (F(0), H/2)
N, SEED = 131072, 305731


def horizon(delay_ms, extra):
    return 1 + (F(delay_ms, 1000)+extra)/H


def weights(n, h):
    """Causal least squares, newest first. At startup a singleton is held."""
    h = F(str(h))
    if n not in (1, 2, 3, 4) or h < 0:
        raise ValueError("Unexpected window or horizon")
    if n == 1:
        return (F(1),)
    center = F(n-1, 2)
    spread = F(n*(n*n-1), 12)
    return tuple(F(1, n)+(h+center)*(center-j)/spread for j in range(n))


def covariance_gain(w, rho):
    """Variance / marginal input variance for stationary errors."""
    rho = F(str(rho))
    if not -1 <= rho <= 1:
        raise ValueError("Invalid correlation")
    return sum((a*b*rho**abs(i-j) for i, a in enumerate(w)
                for j, b in enumerate(w)), F(0))


def components(n, rho):
    """Noise gains of fitted level at mean time and slope per period."""
    rho = F(str(rho))
    if n == 2:
        return (1+rho)/F(2), 2*(1-rho)
    if n == 4:
        mean = (2+3*rho+2*rho**2+rho**3)/F(8)
        slope = (1-rho)*(10+15*rho+9*rho**2)/F(50)
        return mean, slope
    raise ValueError("Full windows of two or four required")


def gain(n, h, rho):
    h = F(str(h))
    level, slope = components(n, rho)
    result = level + slope*(h+F(n-1, 2))**2
    if result != covariance_gain(weights(n, h), rho):
        raise ArithmeticError("Covariance and closed form disagree")
    return result


def startup_gain(n, h, rho, i):
    """Measurement 0 is exact. Measurement 1 starts the noisy stationary run."""
    if i < 0:
        raise ValueError("Negative index")
    w = weights(min(i+1, n), h)
    # Only indices >=1 contribute. Do not renormalise the remaining weights.
    return covariance_gain(w[:i], rho)


def curvature(n, h):
    """Positive coefficient C of bias = -acceleration * H^2 * C/2."""
    h = F(str(h))
    c = h*h+h if n == 2 else h*h+3*h+1
    if n not in (2, 4):
        raise ValueError("Expected two or four")
    if c != h*h-sum(j*j*w for j, w in enumerate(weights(n, h))):
        raise ArithmeticError("Quadratic bias mismatch")
    return c


def bias(n, h, acceleration):
    return -acceleration*H**2*curvature(n, h)/2


def break_even(h, rho, sigma=SD):
    """Equal-horizon RMSE crossover, at h>=1 and nonnegative correlation."""
    if h < 1 or not 0 <= rho <= 1 or sigma < 0:
        raise ValueError("Outside crossover comparison")
    saved = gain(2, h, rho) - gain(4, h, rho)
    cost = curvature(4, h)**2-curvature(2, h)**2
    return float(2*sigma/H**2)*math.sqrt(saved/cost)


def stop_error(n, h, since, velocity=F(1, 5)):
    """Exact target bias k samples after a sudden stop on a sampling instant."""
    if since < 0:
        raise ValueError("Negative sample index")
    return -velocity*H*sum(w*max(0, j-since) for j, w in enumerate(weights(n, h)))


def fmt(x):
    return f"{float(x):.9f}"


def tables():
    coeff, variances, initial, matched, stops = [], [], [], [], []
    for delay in (30, 80):
        for extra in EXTRAS:
            h = horizon(delay, extra)
            key = dict(delay_ms=delay, extra_ms=f"{float(extra*1000):g}", h=str(float(h)))
            for n in (2, 4):
                w = weights(n, h)
                fields = {f"w{j}": fmt(w[j]) if j < n else "" for j in range(4)}
                coeff.append(dict(**key, n=n, **fields, curvature=fmt(curvature(n, h))))
                # P_i - P_(i-1); the two windows overlap. This is NOT motion.
                diff = tuple(a-b for a, b in zip((*w, 0), (0, *w), strict=True))
                for rho in RHOS:
                    level, slope = components(n, rho)
                    g = gain(n, h, rho)
                    change = covariance_gain(diff, rho)
                    b = bias(n, h, ACC)
                    variances.append(dict(**key, n=n, rho=str(float(rho)), level_gain=fmt(level),
                                          slope_gain=fmt(slope), target_gain=fmt(g),
                                          target_sd=fmt(SD*math.sqrt(g)), delta_gain=fmt(change),
                                          delta_sd=fmt(SD*math.sqrt(change)), bias=fmt(b),
                                          rmse=fmt(math.sqrt(SD**2*g+b*b))))
                    if rho in (0, AR):
                        for i in range(5):
                            initial.append(dict(**key, n=n, rho=str(float(rho)), index=i,
                                                readings=min(i+1, n), gain=fmt(startup_gain(n, h, rho, i))))
                for i in range(4):
                    stops.append(dict(**key, n=n, after_samples=i, bias=fmt(stop_error(n, h, i))))
            for rho in RHOS:
                ratio = math.sqrt(gain(4, h, rho)/gain(2, h, rho))
                base = horizon(delay, F(0))
                cross = math.sqrt(gain(4, h, rho)/gain(2, base, rho))
                matched.append(dict(**key, rho=str(float(rho)), sd4_over_sd2=fmt(ratio),
                                    sd4_over_unadvanced_sd2=fmt(cross),
                                    break_even_abs_acceleration=fmt(break_even(h, rho))))
    return {"weights": coeff, "variance": variances, "startup": initial,
            "comparison": matched, "stop": stops}


def normal4(rng):
    """Four Gaussian innovations from two independent Box-Muller pairs."""
    result = []
    for _ in range(2):
        radius = math.sqrt(-2*math.log(1-rng.random()))
        angle = math.tau*rng.random()
        result.extend((radius*math.cos(angle), radius*math.sin(angle)))
    return result


def fitted(values):
    """Independent normal-equation fit in seconds, oldest value first."""
    times = [(i-len(values)+1)/16 for i in range(len(values))]
    sx, sy = sum(times), sum(values)
    sxx = sum(t*t for t in times)
    sxy = sum(t*y for t, y in zip(times, values, strict=True))
    n = len(values)
    slope = (n*sxy-sx*sy)/(n*sxx-sx*sx)
    return (sy-slope*sx)/n, slope


def simulation():
    """Disjoint windows, common innovations across the two noise models."""
    def scene(t):
        return .4+.2*t+float(ACC)*t*t/2

    rng = Random(SEED)
    base = [scene(i/16) for i in range(-3, 1)]
    settings = [(h, float(h*H), scene(float(h*H))) for h in (horizon(30, e) for e in EXTRAS)]
    stats = {(r, n, h): [0., 0.] for r in (0, AR) for n in (2, 4) for h, _, _ in settings}
    rho, sigma = float(AR), float(SD)
    innovation_scale = math.sqrt(1-rho*rho)
    for _ in range(N):
        iid = normal4(rng)
        ar = [iid[0]]
        for z in iid[1:]:
            ar.append(rho*ar[-1]+innovation_scale*z)
        for key, noise in ((0, iid), (AR, ar)):
            measured = [v+sigma*e for v, e in zip(base, noise, strict=True)]
            for n in (2, 4):
                a, b = fitted(measured[-n:])
                for h, t, truth in settings:
                    error = a+b*t-truth
                    store = stats[key, n, h]
                    store[0] += error
                    store[1] += error*error
    output = []
    for (r, n, h), (total, squares) in stats.items():
        mean = total/N
        empirical = (squares-total*mean)/(N-1)
        expected = float(SD**2*gain(n, h, r))
        expected_mean = float(bias(n, h, ACC))
        z1 = (mean-expected_mean)/math.sqrt(expected/N)
        z2 = (empirical/expected-1)*math.sqrt((N-1)/2)
        if max(abs(z1), abs(z2)) > 5:
            raise ArithmeticError("Check simulated moments")
        output.append(dict(rho=str(float(r)), n=n, h=str(float(h)), mean=fmt(mean),
                           expected_mean=fmt(expected_mean), variance_gain=f"{empirical/sigma**2:.6f}",
                           expected_gain=fmt(expected/sigma**2), rmse=fmt(math.sqrt(squares/N)),
                           expected_rmse=fmt(math.sqrt(expected+expected_mean**2)),
                           mean_se_units=f"{z1:.5f}", variance_se_units=f"{z2:.5f}"))
    return output


def first_checks(grid, segments):
    """Test the startup predictions against all paired first-exposure counts."""
    counts = {}
    for row in grid:
        f, delay = int(row["fps"]), int(row["delay"])
        if F(1, f) >= 2*H+F(delay, 1000):
            raise ValueError("Third measurement could affect first shot")
        key = tuple(row[k] for k in ("fps", "delay", "mm", "aperture", "tau_ms", "cap"))
        group = (key, row["noise"], row["policy"])
        count = int(row["first"])
        if group in counts or not 0 <= count <= int(row["draws"])*segments:
            raise ValueError("Invalid first-exposure count")
        counts[group] = count
    pairs = {"iid_vs_ar85": 0, "fit4_vs_ramp": 0, "lead4_vs_lead2": 0}
    for (key, mode, policy), count in counts.items():
        if mode == "iid":
            if counts[key, "ar85", policy] != count:
                raise ValueError("Paired first innovations disagree")
            pairs["iid_vs_ar85"] += 1
        if policy in ("fit4", "lead4"):
            other = "ramp" if policy == "fit4" else "lead2"
            if counts[key, mode, other] != count:
                raise ValueError("Same fitting window at startup")
            pairs[f"{policy}_vs_{other}"] += 1
    if len(counts) != 1920 or tuple(pairs.values()) != (640, 384, 384):
        raise ValueError("Unexpected comparison count")
    return pairs


def transfer():
    """Compare full-system hit counts. No trajectory or synthetic noise generation here."""
    files = {}
    for relative, expected in SOURCES.items():
        raw = (EX / relative).read_bytes().replace(b"\r\n", b"\n")
        if sha256(raw).hexdigest() != expected:
            raise ValueError("Unexpected plan or transfer table")
        files[relative] = raw.decode("utf8")
    plan = json.loads(files["transfer/plan.json"])
    lead = json.loads(files["lead/plan.json"])
    if (float(AR), float(SD), float(500*H)) != (plan["rho"], plan["sd"], lead["assumed_lead_ms"]):
        raise ValueError("Noise or advance mismatch")
    coverage = list(csv.DictReader(files["transfer/coverage.csv"].splitlines()))
    segments = sum(int(row["ok"]) for row in coverage)
    if (len(coverage), segments) != (25, 5010):
        raise ValueError("Trajectory count")
    grid = list(csv.DictReader(files["transfer/grid.csv"].splitlines()))
    checks = first_checks(grid, segments)
    selected, hits = {}, {}
    for row in grid:
        if [row[k] for k in ("fps", "delay", "mm", "aperture", "tau_ms")] != ["7", "30", "85", "1.8", "31.25"]:
            continue
        mode, cap, method = [row[k] for k in ("noise", "cap", "policy")]
        if int(row["shots"]) != 157103 or int(row["draws"]) != (1 if mode == "exact" else 64):
            raise ValueError("Denominator")
        key = mode, cap, method
        if key in selected:
            raise ValueError("Duplicate row")
        hits[key] = int(row["first"]), int(row["hit"])-int(row["first"])
        selected[key] = F(100*int(row["hit"]), int(row["shots"])*int(row["draws"]))
    if len(selected) != 30:
        raise ValueError("Wrong primary comparison")
    out, opening = [], []
    for mode in ("exact", "iid", "ar85"):
        data = dict(noise=mode, shots=157103, draws=1 if mode == "exact" else 64)
        for prefix, cap in (("slow", "0.28"), ("fast", "0.56")):
            for method in ("secant", "ramp", "fit4", "lead2", "lead4"):
                data[f"{prefix}_{method}_pct"] = fmt(selected[mode, cap, method])
            for a, b in (("fit4", "ramp"), ("lead4", "lead2"), ("lead2", "ramp"),
                         ("lead4", "fit4"), ("ramp", "secant")):
                data[f"{prefix}_{a}_minus_{b}_pp"] = fmt(selected[mode, cap, a] - selected[mode, cap, b])
        data["slow_lead4_minus_fast_secant_pp"] = fmt(selected[mode, "0.28", "lead4"] -
                                                      selected[mode, "0.56", "secant"])
        out.append(data)
        slow, fast = hits[mode, "0.28", "lead4"], hits[mode, "0.56", "secant"]
        for i, label in enumerate(("first", "later")):
            total = data["draws"]*(segments if not i else data["shots"]-segments)
            opening.append(dict(noise=mode, subset=label, total=total, slow_lead4=slow[i],
                                fast_secant=fast[i], margin_pp=fmt(F(100*(slow[i]-fast[i]), total))))
    return out, opening, checks


def render():
    data = tables()
    data["transfer"], data["opening"], checks = transfer()
    data["simulation"] = simulation()
    out = {}
    for name, rows in data.items():
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        out[name+".csv"] = stream.getvalue()
    settings = dict(period_s=float(H), sigma=float(SD), acceleration=float(ACC), seed=SEED,
                    independent_windows=N, simulation_max_se=5, input_sha256_lf=SOURCES,
                    first_shot_equal_counts=checks,
                    table_sha256_lf={k: sha256(v.encode()).hexdigest() for k, v in out.items()})
    out["summary.json"] = json.dumps(settings, indent=2, sort_keys=True)+"\n"
    return out


def check_examples():
    out = render()
    if any((BASE/k).read_text("utf8") != value for k, value in out.items()):
        raise ValueError("Published tables or simulation differ")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, help="new directory for regenerated tables")
    args = p.parse_args()
    if args.out:
        if args.out.exists():
            p.error("Provide a new directory")
        out = render()
        args.out.mkdir(parents=True)
        for name, value in out.items():
            (args.out/name).write_text(value, encoding="utf8", newline="\n")
    else:
        out = check_examples()
    print("Analytic and Monte Carlo moments checked. Existing transfer counts only.")
    print(out["simulation.csv"], end="")


if __name__ == "__main__":
    main()
