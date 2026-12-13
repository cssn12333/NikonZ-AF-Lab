"""Paired sign inference and static burst simulations. Parameters are assumptions."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
from math import comb

import numpy as np
from scipy.stats import binom


@lru_cache(maxsize=512)
def critical(n):
    """Largest small-tail sign count satisfying the exact two-sided 5% rule, or -1."""
    if n < 0:
        raise ValueError("配对数不可为负")
    tail = 0
    for j in range(n//2+1):
        tail += comb(n, j)
        if 40 * tail > (1 << n):
            return j-1
    return -1


def power_curve(limit, h, q):
    """Unconditional exact sign power when pairs are iid and informative with probability h."""
    if not (1 <= limit <= 500 and 0 <= h <= 1 and 0 <= q <= 1):
        raise ValueError("规划范围 1–500 对，概率须在 [0,1]")
    n = np.arange(limit+1)
    low = np.array([critical(int(i)) for i in n])
    conditional = binom.cdf(low, n, q) + binom.cdf(low, n, 1-q)
    weight = binom.pmf(n[None, :], n[:, None], h)
    return np.sum(weight*conditional[None, :], axis=1)


def cost(k, n, fps=7.0, reset=8.0, review=.7):
    """Wall time assumption in minutes for k pairs and n frames per run."""
    if not all(np.isfinite(v) for v in [k, n, fps, reset, review]) or min(k, n, fps) <= 0 or min(reset, review) < 0:
        raise ValueError("趟数、帧数和帧率须为正值，时间不能为负")
    return 2*k*(reset+1+n/fps+n*review)/60


def effective_frames(n, rho):
    """Variance-equivalent number under conditional stationary binary Markov model only."""
    if n < 1 or not 0 <= rho <= 1:
        raise ValueError("帧数或相关系数无效")
    return n*n/(n+2*sum((n-j)*rho**j for j in range(1, n)))


@dataclass(frozen=True)
class Model:
    profile: str
    b: float
    rho: float
    delta: float
    frames: int = 14
    missing: float = .05


def seed_for(model, root):
    return int.from_bytes(hashlib.sha256(f"{root}|{model!r}".encode("ascii")).digest()[:8], "big")


def signs(rng, shape):
    return (rng.integers(0, 2, size=shape, dtype=np.int8)*2-1).astype("float32")


def probabilities(model, rng, reps, pairs):
    """Conditional baseline and late probabilities, ordered as A then B regardless of firing order."""
    shape = (reps, pairs)
    common = np.full(shape, model.b, dtype=np.float32)
    if model.profile == "iid":
        return common, common-model.delta, common.copy()
    common += .03*signs(rng, shape)
    a = common + .02*signs(rng, shape)
    b = common + .02*signs(rng, shape)
    effect = model.delta*(1+.50*signs(rng, shape))
    if model.profile in ("alternating", "drift_alternating"):
        a_first = np.where(np.arange(pairs) % 2 == 0, 1., -1.).astype("float32")[None, :]
    elif model.profile == "drift_all_AB":
        a_first = np.ones((1, pairs), dtype=np.float32)
    else:
        a_first = signs(rng, shape)
    if model.profile.startswith("drift_") or model.profile == "holdout":
        # Drift at both chronological run positions plus a fixed advantage for the second run.
        midpoint = .05*((2*np.arange(pairs)+.5)/(2*pairs-1)-.5)
        advantage = .025 + .025/(2*pairs-1)
        a += midpoint[None, :]-advantage*a_first
        b += midpoint[None, :]+advantage*a_first
    if model.profile == "day":
        a += .04*signs(rng, (reps, 1))
    late = a-effect
    for probs in (a, late, b):
        if probs.min() < -1e-6 or probs.max() > 1+1e-6:
            raise ValueError("场景概率越界")
        np.clip(probs, 0, 1, out=probs)
    return a, late, b


def burst(model, rng, early, late, arm):
    """Conditional transition probability rho*last+(1-rho)*p implements copy-or-refresh."""
    valid = np.zeros_like(early, dtype=np.int16)
    sharp = valid.copy()
    delayed = model.profile == "delayed"
    contrast = model.profile == "selection" and arm == "A"
    current = None
    for i in range(model.frames):
        p = early if delayed and i < 7 else late
        if current is None or (delayed and i == 7):
            threshold = p
        else:
            threshold = (1-model.rho)*p + np.float32(model.rho)*current
        current = rng.random(p.shape, dtype=np.float32) < threshold
        if model.missing or contrast:
            unjudgeable = model.missing+.40*(~current) if contrast else model.missing
            seen = rng.random(p.shape, dtype=np.float32) >= unjudgeable
            valid += seen
            sharp += current & seen
        else:
            valid += 1
            sharp += current
    return sharp, valid


def direction(a, na, b, nb):
    """Compare ratios exactly. Zero here includes invalid pairs, which callers count separately."""
    return a.astype(np.int32)*nb - b.astype(np.int32)*na


def sign_reject(d, cut):
    plus, minus = (d > 0).sum(axis=1), (d < 0).sum(axis=1)
    return np.minimum(plus, minus) <= cut[plus+minus]


def naive(a, na, b, nb):
    """Intentionally wrong under clustering. Independent frame pooled z test."""
    a, na, b, nb = [arr.sum(axis=1, dtype=np.float64) for arr in (a, na, b, nb)]
    good = (na > 0) & (nb > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = (a+b)/(na+nb)
        v = p*(1-p)*(1/na+1/nb)
        return good & (v > 0) & (np.abs(a/na-b/nb) > 1.959963984540054*np.sqrt(v))


def evaluate(model, grid, reps, root):
    """Replicates are independent. Prefixes share draws only within a stationary design."""
    pairs = max(grid)
    if (model.profile.startswith("drift_") or model.profile == "holdout") and len(grid) != 1:
        raise ValueError("线性漂移按整个试验定义，必须按每个配对数重新模拟")
    if not (0 <= model.rho <= 1 and 0 <= model.missing <= 1 and 1 <= model.frames <= 1000):
        raise ValueError("相关、无法判定率或帧数无效")
    seed = seed_for(model, f"{root}/{pairs}")
    rng = np.random.default_rng(seed)
    early, late, base = probabilities(model, rng, reps, pairs)
    a, na = burst(model, rng, early, late, "A")
    b, nb = burst(model, rng, base, base, "B")
    del early, late, base
    valid = (na > 0) & (nb > 0)
    diff = direction(a, na, b, nb)
    all_diff = a-b
    cuts = np.array([critical(i) for i in range(pairs+1)])
    delta = np.zeros_like(a, dtype=np.float64)
    np.divide(100*diff, na.astype(float)*nb, out=delta, where=valid)
    delta[~valid] = np.nan
    for k in grid:
        col = np.s_[:, :k]
        reject = sign_reject(diff[col], cuts)
        all_reject = sign_reject(all_diff[col], cuts)
        frame_z = naive(a[col], na[col], b[col], nb[col])
        has_pair = valid[col].any(axis=1)
        med = np.nanmedian(delta[col][has_pair], axis=1) if has_pair.any() else []
        p = float(np.mean(reject))
        yield dict(profile=model.profile, b=model.b, rho=model.rho, delta=model.delta,
                   frames=model.frames, missing=model.missing, pairs=k,
                   exposures=2*k*model.frames, minutes=round(cost(k, model.frames), 3),
                   reps=reps, seed=seed, reject_n=int(reject.sum()), sign=round(p, 7),
                   sign_mcse=round(float(np.sqrt(p*(1-p)/reps)), 7),
                   sign_all=round(float(np.mean(all_reject)), 7),
                   frame_z=round(float(np.mean(frame_z)), 7),
                   valid=round(float(valid[col].mean()), 6),
                   informative=round(float(np.mean(diff[col] != 0)), 6),
                   observed_mean_pp=round(float(np.nanmean(delta[col])), 5) if len(med) else None,
                   median_of_medians_pp=round(float(np.median(med)), 5) if len(med) else None,
                   negative_median=round(float(np.mean(med < 0)), 6) if len(med) else None)
