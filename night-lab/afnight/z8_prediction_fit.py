"""Fixed binary ridge models. All preprocessing fitted within the training fold."""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np
from scipy.special import expit

from .z8_prediction_data import FEATURES, N_HISTORY, N_PHASE

COLUMNS = dict(history=np.arange(N_HISTORY),
               phase=np.arange(N_HISTORY+N_PHASE),
               drive=np.r_[0:N_HISTORY, N_HISTORY+N_PHASE:len(FEATURES)],
               full=np.arange(len(FEATURES)))
MODELS = ("rate", *COLUMNS)


def folds(burst, group, how):
    """Yield whole-unit training and test indices. Forward prediction deliberately leaves a prefix unscored."""
    if how == "forward":
        idx = burst <= "B18"
        yield np.flatnonzero(idx), np.flatnonzero(~idx)
        return
    if how == "family":
        keys = np.asarray([s[:2] for s in group])
    elif how in ("group", "burst"):
        keys = group if how == "group" else burst
    else:
        raise ValueError("未知划分")
    for key in np.unique(keys):
        mask = keys == key
        yield np.flatnonzero(~mask), np.flatnonzero(mask)


def transform(train, test):
    mean, sd = train.mean(axis=0), train.std(axis=0)
    scale = np.where(sd < 1e-12, np.inf, sd)
    return [np.clip((a-mean)/scale, -4, 4) for a in (train, test)]


def ridge(x, y, penalty=10.):
    """Newton iterations with step halving. First column is the unpenalized intercept."""
    if penalty <= 0 or not 0 < y.sum() < len(y):
        raise ValueError("需要正惩罚与两类训练记录")
    w = np.zeros(x.shape[1])
    w[0] = np.log(y.sum()/(len(y)-y.sum()))
    diag = np.full(len(w), penalty, dtype=float)
    diag[0] = 0.

    def loss(a):
        eta = x@a
        return np.logaddexp(0, eta).sum()-y@eta+.5*np.dot(a*diag, a)

    for _ in range(40):
        p = expit(x@w)
        grad = x.T@(p-y)+diag*w
        hessian = (x.T*(p*(1-p)))@x+np.diag(diag)
        step = np.linalg.solve(hessian, grad)
        if np.max(np.abs(step)) < 1e-9:
            return w
        origin = loss(w)
        for _ in range(24):
            if loss(w-step) <= origin+1e-10:
                w -= step
                break
            step *= .5
        else:
            raise ArithmeticError("未找到下降步")
    raise ArithmeticError("惩罚逻辑回归未收敛")


@dataclass
class Prediction:
    p: np.ndarray
    flag: np.ndarray | None


def fit_one(train, y, test, penalty):
    a, b = transform(train, test)
    a = np.column_stack([np.ones(len(train)), a])
    b = np.column_stack([np.ones(len(test)), b])
    beta = ridge(a, y, penalty)
    p = expit(b@beta)
    return p, p >= np.quantile(expit(a@beta), .8)


def predict(x, y, burst, group, how="group", penalty=10., models=MODELS):
    result = {m: Prediction(np.full(len(y), np.nan), None if m == "rate" else np.zeros(len(y), bool))
              for m in models}
    for train, test in folds(burst, group, how):
        if not len(train) or not len(test) or np.intersect1d(burst[train], burst[test]).size:
            raise ValueError("测试趟与训练趟重叠或为空")
        for name, out in result.items():
            if np.isfinite(out.p[test]).any():
                raise ValueError("验证记录重复")
            if name == "rate":
                out.p[test] = (y[train].sum()+.5)/(len(train)+1)
            else:
                col = COLUMNS[name]
                out.p[test], out.flag[test] = fit_one(
                    x[np.ix_(train, col)], y[train], x[np.ix_(test, col)], penalty)
    expected = burst >= "B19" if how == "forward" else np.ones(len(y), bool)
    if not all(np.array_equal(np.isfinite(r.p), expected) for r in result.values()):
        raise ValueError("留出预测数量错误")
    return result


def ranking(y, p):
    """Noninterpolated average precision and ROC area. Equal scores enter as a single block."""
    positives = y.sum()
    negatives = len(y)-positives
    if not positives:
        return None, None
    idx = np.argsort(-p)
    end = np.r_[np.flatnonzero(np.diff(p[idx]) != 0), len(p)-1]
    tp = np.cumsum(y[idx])[end]
    fp = 1+end-tp
    recall = np.r_[0., tp/positives]
    ap = np.dot(np.diff(recall), tp/(1+end))
    if not negatives:
        return float(ap), None
    fpr = np.r_[0., fp/negatives]
    return float(ap), float(np.dot(np.diff(fpr), (recall[:-1]+recall[1:])/2))


def describe(y, p, burst, group, flag=None):
    if not len(y) or not np.isfinite(p).all():
        raise ValueError("评分范围错误")
    err = (p-y)**2
    ap, auc = ranking(y, p)
    v = np.clip(p, 1e-12, 1-1e-12)
    return dict(n=len(y), events=int(y.sum()), bursts=len(set(burst)), groups=len(set(group)),
                positive_bursts=len(set(burst[y == 1])), positive_groups=len(set(group[y == 1])),
                observed=float(y.mean()), predicted=float(p.mean()), brier=float(err.mean()),
                burst_brier=float(np.mean([err[burst == b].mean() for b in set(burst)])),
                logloss=float(-np.mean(y*np.log(v)+(1-y)*np.log1p(-v))), ap=ap, auroc=auc,
                alerts=int(flag.sum()) if flag is not None else None,
                hits=int(y[flag].sum()) if flag is not None else None,
                precision=float(y[flag].mean()) if flag is not None and flag.any() else None,
                recall=float(y[flag].sum()/y.sum()) if flag is not None and y.sum() else None)


def gains(y, left, right, burst, group):
    """Positive gain means the right-hand model has lower Brier loss."""
    d = (left-y)**2-(right-y)**2
    keys = np.unique(burst)
    by_run = [d[burst == key].mean() for key in keys]
    by_group = [d[group == key].mean() for key in np.unique(group)]
    without = [d[burst != key].mean() for key in keys]
    return dict(gain=float(d.mean()), burst_gain=float(np.mean(by_run)), groups=len(by_group),
                group_wins=int(np.sum(np.asarray(by_group)>0)), bursts=len(keys),
                burst_wins=int(np.sum(np.asarray(by_run)>0)), low_without_one=float(min(without)),
                high_without_one=float(max(without)))


def shifted(x, burst, rng):
    """Temporal negative control only. Never used for an operational prediction."""
    out = x.copy()
    for key in np.unique(burst):
        idx = np.flatnonzero(burst == key)
        offset = rng.integers(1, len(idx))
        out[idx, N_HISTORY:] = x[np.roll(idx, offset), N_HISTORY:]
    return out
