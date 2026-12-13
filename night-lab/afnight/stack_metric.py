"""Fixed native-pixel focus measures and controlled perturbations over research photographs."""
from __future__ import annotations

from functools import lru_cache
import numpy as np
from scipy import fft, ndimage

METRICS = ("T", "N", "S", "B")
SEEDS = (9021, 9022, 9023)
CASES = ("clean", "gain_up", "gain_down", "white8", "ramp_up", "ramp_down", "shift", "mixed")
SCHEDULE = [(k, 0) for k in CASES[:3]] + [(k, seed) for seed in SEEDS for k in CASES[3:]]
KERNEL = np.array([1, 4, 6, 4, 1], dtype=np.float32)/16


def regions(h, w):
    """Round center coordinates to nearest even on ties. Positions row-major."""
    side = {(480, 640): 96, (624, 832): 128, (2464, 3280): 512}[h, w]
    pos = (0.2, 0.5, 0.8)
    rects = {}
    for i, y in enumerate(pos):
        for j, x in enumerate(pos):
            rects[f"R{3*i+j+1}"] = (round(x*w)-side//2, round(y*h)-side//2, side, side)
    return rects


def tenengrad(gray):
    y = np.asarray(gray, dtype=np.float32)
    if y.ndim != 2 or min(y.shape) < 3:
        raise ValueError("需要至少 3×3 的灰度数组")
    dx = y[:, 2:] - y[:, :-2]
    dy = y[2:, :] - y[:-2, :]
    gx = dx[:-2] + 2*dx[1:-1] + dx[2:]
    gy = dy[:, :-2] + 2*dy[:, 1:-1] + dy[:, 2:]
    return float(np.mean(gx*gx + gy*gy, dtype=np.float64))


@lru_cache(maxsize=4)
def window(shape):
    h, w = shape
    hann = np.outer(np.hanning(h), np.hanning(w)).astype(np.float32)
    r2 = fft.fftfreq(h)[:, None]**2 + fft.rfftfreq(w)[None, :]**2
    weights = ((r2 >= (1/16)**2) & (r2 < (1/4)**2)).astype(np.float32)
    weights[:, 1:] *= 2
    if not w % 2:
        weights[:, -1] *= .5
    return hann, float(hann.sum(dtype=np.float64)), float((hann**2).sum(dtype=np.float64)), weights


def band_energy(y):
    """Energy per windowed pixel with a weighted DC removal, no gain normalization here."""
    win, mass, energy, weights = window(y.shape)
    mu = float((y*win).sum(dtype=np.float64) / mass)
    coef = fft.rfft2((y-mu)*win, norm="ortho", workers=1)
    return float((np.abs(coef)**2 * weights).sum(dtype=np.float64) / energy)


def measures(gray):
    y = np.asarray(gray, dtype=np.float32)
    if y.ndim != 2 or min(y.shape) < 7 or not np.isfinite(y).all():
        raise ValueError("测区须为有限灰度值且至少 7×7")
    denom = max(float(np.mean(y, dtype=np.float64)), 1.0)**2
    t = tenengrad(y)
    smooth = ndimage.correlate1d(y, KERNEL, axis=1)[:, 2:-2]
    smooth = ndimage.correlate1d(smooth, KERNEL, axis=0)[2:-2, :]
    return t, t/denom, tenengrad(smooth)/denom, band_energy(y)/denom


def variants(y, scene_id, i, n):
    """One draw per frame and seed, reused across all crops and methods."""
    p = i/(n-1)

    def dn(v):
        return np.clip(np.rint(v), 0, 255).astype(np.uint8)

    gain = 0.7 + 0.6*p
    yield "clean", 0, y
    x = y.astype(np.float32)
    yield "gain_up", 0, dn(gain*x)
    yield "gain_down", 0, dn((1.3 - 0.6*p)*x)
    for seed in SEEDS:
        rng = np.random.default_rng([seed, scene_id, i])
        dy, dx = rng.integers(-2, 3, size=2)
        noise = rng.standard_normal(y.shape, dtype=np.float32)
        shifted = np.pad(y, 2, mode="reflect")[2+dy:2+dy+y.shape[0], 2+dx:2+dx+y.shape[1]]
        yield "white8", seed, dn(x+8*noise)
        yield "ramp_up", seed, dn(x+(2+10*p)*noise)
        yield "ramp_down", seed, dn(x+(12-10*p)*noise)
        yield "shift", seed, shifted
        yield "mixed", seed, dn(shifted.astype(np.float32)*gain+(2+10*p)*noise)


def compare(clean, alternative, labels):
    """A displacement measures sensitivity, not focus error."""
    if not (len(clean) == len(alternative) == len(labels)) or len(clean) < 2:
        raise ValueError("分数序列和位置标签长度必须一致，且至少有两张")
    if not all(np.isfinite(x).all() for x in (clean, alternative, labels)):
        raise ValueError("分数和位置必须全部有限")
    best, moved = int(np.argmax(clean)), int(np.argmax(alternative))
    loss = 1 - float(clean[moved])/float(clean[best]) if clean[best] > 0 else None
    return dict(index_clean=best+1, index_test=moved+1, shift=abs(moved-best),
                label_clean=labels[best], label_test=labels[moved],
                label_shift=abs(labels[moved]-labels[best]), loss=loss)
