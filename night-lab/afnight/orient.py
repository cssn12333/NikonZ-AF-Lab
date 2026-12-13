"""自制灰度目标和双子孔径位移代理。所有坐标均以原格像素计。"""
from __future__ import annotations
import json
import math
from functools import lru_cache
from pathlib import Path
import numpy as np
from scipy.special import ndtr

PLAN = Path(__file__).resolve().parents[1] / "examples/orient/protocol.json"
CFG = json.loads(PLAN.read_text("utf8"))
N = CFG["side"]
PHASES = np.array(CFG["phase_px"])
GRID = np.arange(-200, 201) / 40.
RULE = CFG["guard"]
LABEL = ("ok", "bins", "boundary", "peak", "rival")


def draws(block):
    """每个区组内位移和噪声成对，跨区组独立抽取。"""
    if not 0 <= block < CFG["blocks"]:
        raise ValueError("区组超界")
    rng = np.random.default_rng([CFG["seed"], block])
    s, w = rng.uniform(.8, 3.8), rng.uniform(.12, .48)
    for scope, d in (("strong", s), ("strong", -s), ("weak", w), ("weak", -w), ("zero", 0.)):
        yield scope, d, rng.standard_normal((2, N, N))


def normal(deg):
    # 正交时精确为零，避免引入极小的伪梯度。
    return (math.cos(math.radians(deg)) if deg != 90 else 0., math.sin(math.radians(deg)))


@lru_cache(maxsize=5)
def positions(deg):
    c, s = normal(deg)
    x = np.arange(N) - (N - 1) / 2
    return c*x + s*x[:, None] - PHASES[:, None, None]


def target(u, texture, sigma):
    """解析计算连续纹理与单位质量高斯的卷积，再取样。"""
    if texture == "edge":
        return .2 + .6 * ndtr(u / sigma)
    if texture == "bars":
        out = np.full_like(u, .2, dtype=float)
        for j, x in enumerate([-14, -11, -6, -5, -2, 3, 5, 12]):
            out += (.6 if j % 2 == 0 else -.6) * ndtr((u - x) / sigma)
        return out
    if texture in ("repeat", "broken"):
        k = 2*np.pi/6
        pattern = .5 + .25 * math.exp(-.5*(sigma*k)**2) * np.cos(k*u)
        if texture == "broken":
            pattern += .3 * (ndtr(u / sigma) - .5)
        return pattern
    raise ValueError(texture)


@lru_cache(maxsize=32)
def pupil(c, order):
    """将正半圆投影到纹理法线，返回沿法线的坐标与归一化权重。"""
    if not 0 <= c <= 1 or order < 1:
        raise ValueError("非法半圆参数")
    a = math.sqrt(1 - c*c)
    knots = sorted({-np.pi/2, -math.asin(a), math.asin(a), np.pi/2})
    nodes, weights = np.polynomial.legendre.leggauss(order)
    pts, mass = [], []
    for lo, hi in zip(knots, knots[1:]):
        theta = (lo + hi)/2 + nodes*(hi-lo)/2
        t, h = np.sin(theta), np.cos(theta)
        length = np.clip(h + c*t/a, 0, 2*h) if a else np.where(t>0, 2*h, 0.)
        pts.extend(t)
        mass.extend(weights*(hi-lo)/2 * h * length * (2/np.pi))
    p, w = np.asarray(pts), np.asarray(mass)
    if abs(w.sum()-1) > 1e-10:
        raise ArithmeticError("半圆积分未归一")
    return p[w>0], w[w>0]/w.sum()


def clean(deg, axis, texture, sigma, d, order=0):
    """返回 [相位, 视图, 行, 列]。order=0 为理想的两点子孔径。"""
    c = normal(deg)[{"x": 0, "y": 1}[axis]]
    u = positions(deg)
    if order == 0 or d == 0:
        delta = d*c/2
        return np.stack([target(u+delta, texture, sigma), target(u-delta, texture, sigma)], axis=1)
    t, w = pupil(c, order)
    z = 3*np.pi*d/8 * t
    # 按正负位移共用投影网格。合并相同坐标以减少重复计算。
    v, inv = np.unique(u.ravel(), return_inverse=True)
    if texture == "repeat":
        k = np.pi/3
        coef = np.dot(np.exp(1j*k*z), w)
        field = .25*math.exp(-.5*(sigma*k)**2) * np.exp(1j*k*v)
        projected = [.5+(field*factor).real for factor in (coef, coef.conjugate())]
    else:
        projected = [target(v[:,None]+shift, texture, sigma) @ w for shift in (z,-z)]
    return np.stack([p[inv].reshape(u.shape) for p in projected], axis=1)


def views(image, axis, sampling):
    """将基线方向转到最后一轴。两视图使用同一采样位置。"""
    if axis == "y":
        image = image.swapaxes(-2, -1)
    elif axis != "x":
        raise ValueError(axis)
    if sampling == "full":
        return image, 1
    return image[..., {"even": 0, "odd": 1}[sampling]::2], 2


@lru_cache(maxsize=2)
def basis(n, pitch):
    freq = np.arange(1, n//2)/(n*pitch)
    return np.exp(2j*np.pi*np.outer(freq, GRID))


def estimate(images, pitch):
    """输入仅含成对视图和采样间距。无真值、纹理名或噪声水平。"""
    if (images.ndim != 4 or images.shape[1] != 2 or pitch not in (1,2)
            or images.shape[-1] * pitch != N or not np.isfinite(images).all()):
        raise ValueError("需要同格采样的成对视图")
    n = images.shape[-1]
    diff = np.diff(images, axis=-1) * np.hanning(n-1)
    f = np.fft.rfft(diff, n=n, axis=-1)[..., 1:-1]
    a, b = f[:,0], f[:,1]
    cross = (a.conj()*b).sum(axis=1)
    norm = np.sqrt((np.abs(a)**2).sum(axis=1)*(np.abs(b)**2).sum(axis=1))
    amp = np.abs(cross)
    coherence = np.divide(amp, norm, out=np.zeros_like(amp), where=norm>0)
    unit = np.divide(cross, amp, out=np.zeros_like(cross), where=amp>0)
    mask = coherence >= RULE["coherence"]
    used = mask.sum(axis=1)
    mat = basis(n, pitch)
    raw = GRID[(unit @ mat).real.argmax(axis=1)]
    score = ((unit*mask) @ mat).real / np.maximum(1,used[:,None])
    idx = score.argmax(axis=1)
    candidate = GRID[idx]
    peak = score.max(axis=1)
    distant = np.abs(np.arange(len(GRID))-idx[:,None]) >= round(RULE["rival_distance_px"]*40)
    margin = peak - np.where(distant,score,-np.inf).max(axis=1)
    code = np.select([used<RULE["min_bins"], (idx==0)|(idx==len(GRID)-1),
                      peak<RULE["min_peak"], margin<RULE["min_margin"]], [1,2,3,4], default=0)
    return raw, candidate, code, used, peak, margin


def observe(image, axis):
    """按每相位的三个模板批量计算，复用相同的图像和噪声实现。"""
    full, p = views(image,axis,"full")
    sparse = np.concatenate([views(image,axis,t)[0] for t in CFG["sampling"][1:]])
    left = estimate(full,p)
    right = estimate(sparse,2)
    return np.stack([np.concatenate([a,b]).reshape(3,-1) for a,b in zip(left,right)],axis=-1)
