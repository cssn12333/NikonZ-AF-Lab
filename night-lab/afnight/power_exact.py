"""Independent probability recursion, a post-design check of the stationary grid only."""
from __future__ import annotations

import argparse
from functools import lru_cache
from itertools import product
import os
from pathlib import Path

if __name__ == "__main__":
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"

import numpy as np
from .power import design, write_table
from .power_core import power_curve


@lru_cache(maxsize=256)
def burst_mass(n, p, rho, missing):
    """Marginal count law [sharp, judgeable], summing out the latent final state."""
    if not (1 <= n <= 40 and 0 <= p <= 1 and 0 <= rho <= 1 and 0 <= missing <= 1):
        raise ValueError("仅适用于 1–40 帧且概率合法的平稳场景")
    # Before the first exposure the stationary law holds. Move the true state even if unseen.
    mass = np.zeros((2, n+1, n+1))
    mass[:, 0, 0] = (1-p, p)
    for _ in range(n):
        sharp = rho*mass[1]+(1-rho)*p*(mass[0]+mass[1])
        soft = rho*mass[0]+(1-rho)*(1-p)*(mass[0]+mass[1])
        mass[0] = missing*soft
        mass[1] = missing*sharp
        mass[0, :, 1:] += (1-missing)*soft[:, :-1]
        mass[1, 1:, 1:] += (1-missing)*sharp[:-1, :-1]
    law = mass.sum(axis=0)
    law.setflags(write=False)
    return law


def direction_law(n, b, rho, delta, missing=.05):
    """Return P(A>B), P(A<B) among all planned pairs, exactly mixing the 16 latent cases."""
    # All count pairs 0 <= sharp <= judgeable <= n. Invalid denominators score zero in both tails.
    a, na = np.triu_indices(n+1)
    delta_num = a[:, None]*na[None, :]-na[:, None]*a[None, :]
    plus = minus = 0.
    for shared, arm_a, arm_b, d in product((-1, 1), repeat=4):
        pa = b+.03*shared+.02*arm_a-delta*(1+.5*d)
        pb = b+.03*shared+.02*arm_b
        x = burst_mass(n, pa, rho, missing)[a, na]
        y = burst_mass(n, pb, rho, missing)[a, na]
        weights = x[:, None]*y[None, :]
        plus += weights[delta_num > 0].sum()/16
        minus += weights[delta_num < 0].sum()/16
    return float(plus), float(minus)


def exact_rows():
    config = design()["base"]
    for b, rho, delta in product(config["b"], config["rho"], config["delta"]):
        plus, minus = direction_law(config["n_per_run"], b, rho, delta)
        h = plus+minus
        q = minus/h
        power = power_curve(max(config["pairs"]), h, q)
        for k in config["pairs"]:
            yield dict(b=b, rho=rho, delta=delta, pairs=k, h=round(h, 10),
                       q_A_lower=round(q, 10), power=round(float(power[k]), 10))


def main(argv=None):
    parser = argparse.ArgumentParser(description="按清晰和可判计数精确递推，交叉核对平稳模拟的符号检验。")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(exist_ok=True, parents=True)
    write_table(args.out/"exact.csv", list(exact_rows()))


if __name__ == "__main__":
    main()
