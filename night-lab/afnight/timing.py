"""Interval-censored time from an observable step to the image sharpness threshold."""

from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import defaultdict
import csv
from dataclasses import asdict, dataclass
from functools import lru_cache
from math import comb, inf, isfinite
import os
from pathlib import Path
import re

for variable in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "1"
import numpy as np

HERE = Path(__file__).resolve().parents[1]/"examples/timing"
DIRECTIONS = ("near_far","far_near")


@dataclass(frozen=True)
class Frame:
    run: str
    direction: str
    clock: str
    frame: int
    t_ms: float
    error_ms: float
    zero_lo_ms: float | None
    zero_hi_ms: float | None
    label: str


@dataclass(frozen=True)
class Trial:
    run: str
    direction: str
    clock: str
    frames: int
    gaps: int
    uncertain: int
    first_index: int | None
    observed_elapsed_ms: float | None
    pair_index: int | None
    observed_after_hit: int
    relapse: int
    regained: int
    kind: str
    left_ms: float | None
    right_ms: float | None
    naive_ms: float | None


@dataclass(frozen=True)
class Fit:
    cells: tuple
    mass: tuple
    gap: float
    iterations: int
    converged: bool

    def quantile_cell(self, p=.5):
        if not self.converged:
            return None,None
        total = 0.
        for cell,weight in zip(self.cells,self.mass):
            total += weight
            if total+1e-12 >= p:
                return cell
        return self.cells[-1]

    def cdf_bounds(self, t):
        if not self.converged:
            return None,None
        return (sum(w for (_,r),w in zip(self.cells,self.mass) if r<=t),
                sum(w for (l,_),w in zip(self.cells,self.mass) if l<t))


def read_csv(path):
    groups = defaultdict(list)
    with Path(path).open(encoding="utf-8-sig",newline="") as src:
        reader = csv.DictReader(src)
        if tuple(reader.fieldnames or []) != tuple(Frame.__dataclass_fields__):
            raise ValueError("表头需为 "+",".join(Frame.__dataclass_fields__))
        for line,r in enumerate(reader,2):
            try:
                if None in r or None in r.values():
                    raise ValueError("列数不符")
                f = Frame(r["run"],r["direction"],r["clock"],int(r["frame"]),
                          float(r["t_ms"]),float(r["error_ms"]),
                          float(r["zero_lo_ms"]) if r["zero_lo_ms"] else None,
                          float(r["zero_hi_ms"]) if r["zero_hi_ms"] else None,r["label"])
            except ValueError as e:
                raise ValueError(f"第 {line} 行数值或列数不符") from e
            groups[f.run].append(f)
    if not groups:
        raise ValueError("表格无测量行")
    return [trial(rows) for rows in groups.values()]


def trial(rows):
    a = rows[0]
    if (not re.fullmatch(r"[\w][\w.-]{0,63}",a.run) or a.direction not in DIRECTIONS
            or a.clock not in ("independent","screen","unknown")):
        raise ValueError(f"请检查序列名、方向或时钟类型 {a.run!r}")
    lo,hi = a.zero_lo_ms,a.zero_hi_ms
    if a.clock=="unknown":
        if lo is not None or hi is not None:
            raise ValueError(f"{a.run} 未知起点须留空")
    elif lo is None or hi is None or not (isfinite(lo) and isfinite(hi) and lo<=hi):
        raise ValueError(f"{a.run} 缺少有效起点区间")
    previous = None
    first = pair = None
    observed_after = relapse = regained = False
    left,right = 0.,inf
    for f in rows:
        if (f.run,f.direction,f.clock,f.zero_lo_ms,f.zero_hi_ms)!=(a.run,a.direction,a.clock,lo,hi):
            raise ValueError(f"{a.run} 同一趟的时钟、方向和起点必须一致")
        if f.frame<1 or f.label not in ("H","M","?") or not (isfinite(f.t_ms) and
                isfinite(f.error_ms) and f.error_ms>=0):
            raise ValueError(f"{a.run} 帧号、时间或标签无效")
        if previous and (f.frame<=previous.frame or f.t_ms<previous.t_ms):
            raise ValueError(f"{a.run} 时间必须非降且帧号严格递增")
        if first is not None and f.label!="?":
            observed_after = True
            if f.label=="M":
                relapse = True
            elif relapse:
                regained = True
        if f.label=="H":
            if first is None:
                first = f
                if lo is not None:
                    right = f.t_ms+f.error_ms-lo
            if pair is None and previous and previous.label=="H" and previous.frame+1==f.frame:
                pair = f.frame
        elif f.label=="M" and first is None and hi is not None:
            left = max(left,f.t_ms-f.error_ms-hi)
        previous = f
    if lo is None:
        kind = "unknown_zero"
        left = right = None
    elif left>=right:
        raise ValueError(f"{a.run} 清晰时间与起点或先前失焦时间矛盾，检查误差范围")
    elif right==inf:
        kind = "uninformative" if left==0 else "right"
    else:
        kind = "left" if left==0 else "interval"
    return Trial(a.run,a.direction,a.clock,len(rows),rows[-1].frame-len(rows),
                 sum(f.label=="?" for f in rows), first.frame if first else None,
                 first.t_ms-a.t_ms if first else None,pair,int(observed_after),
                 int(relapse),int(regained),kind,left,right,
                 first.t_ms-(lo+hi)/2 if first and lo is not None else None)


def maximal_cells(intervals):
    """Each maximal set of simultaneous (L,R] memberships ends at a right endpoint."""
    if not intervals or any(not isfinite(l) or not 0<=l<r for l,r in intervals):
        raise ValueError("需要至少一个非空的正时间区间")
    lefts = sorted(set(l for l,_ in intervals))
    last = -inf
    for upper in sorted(set(r for _,r in intervals)):
        lower = lefts[bisect_left(lefts,upper)-1]
        if lower >= last:
            yield lower,upper
        last = upper


def fit(intervals, tol=1e-4, limit=5000):
    """Turnbull iterations. The gradient gap bounds mean log-likelihood suboptimality."""
    cells = tuple(maximal_cells(intervals))
    bounds = np.asarray(intervals,dtype=float)
    endpoints = np.array([r for _,r in cells])
    a = ((bounds[:,0,None]<endpoints) & (endpoints<=bounds[:,1,None])).astype(float)
    mass = np.full(len(cells),1/len(cells))
    for step in range(limit+1):
        prob = a@mass
        if np.any(prob<=0):
            raise ArithmeticError("区间失去概率质量")
        gradient = a.T@(1/prob)/len(intervals)
        gap = max(0.,float(gradient.max()-1))
        if gap<=tol or step==limit:
            break
        mass *= gradient
        mass /= mass.sum()
    return Fit(cells,tuple(map(float,mass)),gap,step,gap<=tol)


@lru_cache(maxsize=256)
def median_rank(n):
    """Largest k with 2 P[Bin(n,0.5) <= k-1] <= 0.05, zero means unbounded."""
    count = 0
    for k in range(1,n//2+1):
        count += comb(n,k-1)
        if 40*count > 2**n:
            return k-1
    return n//2


def lower_median(values):
    data = sorted(values)
    return data[(len(data)-1)//2] if data else None


def describe(trials):
    a,n = trials[0],len(trials)
    if any((t.clock,t.direction)!=(a.clock,a.direction) for t in trials):
        raise ValueError("禁止合并不同方向或参考时钟")
    known = a.clock!="unknown"
    early = [t for t in trials if t.first_index is not None]
    report = dict(direction=a.direction,clock=a.clock,n=n,seen=len(early),not_seen=n-len(early),
                  first_frame_median_seen=lower_median(t.first_index for t in early),
                  elapsed_median_seen_ms=lower_median(t.observed_elapsed_ms for t in early),
                  observed_after=sum(t.observed_after_hit for t in trials),
                  relapses=sum(t.relapse for t in trials),regained=sum(t.regained for t in trials),
                  adjacent_hits=sum(t.pair_index is not None for t in trials),
                  gaps=sum(t.gaps for t in trials),uncertain=sum(t.uncertain for t in trials))
    if not known:
        return dict(**report,scope="unknown_zero"),None
    intervals = [(t.left_ms,t.right_ms) for t in trials]
    low,high = sorted(l for l,_ in intervals),sorted(r for _,r in intervals)
    est = fit(intervals)
    l,r = est.quantile_cell()
    k = median_rank(n)
    report.update(scope="onset_proxy" if report["relapses"] else "assume_single_transition",
                  left=sum(t.kind=="left" for t in trials),right=sum(t.kind=="right" for t in trials),
                  uninformative=sum(t.kind=="uninformative" for t in trials),
                  sample_lo_ms=lower_median(low),sample_hi_ms=lower_median(high),
                  rank95_lo_ms=low[k-1] if k else 0,rank95_hi_ms=high[n-k] if k else inf,
                  fit_lo_ms=l,fit_hi_ms=r,fit_ok=int(est.converged),
                  gradient_gap=round(est.gap,10),iterations=est.iterations,
                  naive_ms=lower_median(t.naive_ms for t in early),
                  mid_bracket_ms=lower_median((l+r)/2 for l,r in intervals if r<inf))
    return report,est


def write_csv(path,rows,fields=None):
    if fields is None:
        fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w",encoding="utf-8",newline="") as dst:
        writer = csv.DictWriter(dst,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def num(value):
    if value is None:
        return "—"
    return "无上界" if value==inf else f"{value:.1f}"


def report(path,out):
    trials = read_csv(path)
    out.mkdir(parents=True,exist_ok=True)
    names = ("intervals.csv","summary.csv","mass.csv","cdf.csv","report.md")
    if path.resolve() in ((out/f).resolve() for f in names):
        raise ValueError("输入文件不能与输出重名")
    groups = defaultdict(list)
    for t in trials:
        groups[t.direction,t.clock].append(t)
    summary,cells,curves = [],[],[]
    lines = ["# 照片清晰时间记录","",
             "所有时间均为毫秒。基准是所填的可观察起点，无法拆出机身和马达延迟。"
             "有界计时误差采用外扩区间工作似然。支持格不是置信区间，未见清晰不作删行处理。",""]
    for (direction,clock),group in groups.items():
        row,est = describe(group)
        summary.append(row)
        tag = dict(direction=direction,clock=clock)
        title = "近到远" if direction=="near_far" else "远到近"
        clock_name = {"unknown":"无起点","screen":"屏幕参照","independent":"独立参照"}[clock]
        lines += [f"## {title} · {clock_name}","",
                  f"共 {row['n']} 趟，见清晰 {row['seen']} 趟，未见 {row['not_seen']} 趟。"
                  f"不确定 {row['uncertain']} 帧，序号缺口 {row['gaps']} 帧。",
                  f"连续两张可确认清晰 {row['adjacent_hits']} 趟。首次清晰后还有可判照片 "
                  f"{row['observed_after']} 趟，其中再次失焦 {row['relapses']} 趟，又恢复 {row['regained']} 趟。",
                  f"只在见过清晰的趟中，首次清晰帧号的下中位数为 {row['first_frame_median_seen'] or '—'}，"
                  f"距首张保留照片的表面时间中位数 {num(row['elapsed_median_seen_ms'])}。",""]
        if est is None:
            lines += ["**起点未知，不能拟合绝对响应时间。** 首张保留照片不能代替 AF 启动。",""]
            continue
        if row["relapses"]:
            lines += ["**检测到清晰后又失焦。** 下列拟合只作为首次可见过渡的假设性结果，"
                      "不能报告为持续合焦时间或已经确定的首次物理合焦时间。",""]
        lines += [f"不要求单调时，样本中位首次进入时间只能保守限制为 (0, {num(row['sample_hi_ms'])}]。",
                  f"假定每趟只有一次从不清晰转到清晰，样本中位可行界 "
                  f"({num(row['sample_lo_ms'])}, {num(row['sample_hi_ms'])}]。"
                  f"若另满足独立同分布与误差包络假设，总体中位保守 95% 秩区间 "
                  f"({num(row['rank95_lo_ms'])}, {num(row['rank95_hi_ms'])}]。",
                  (f"工作似然中位支持格 ({num(row['fit_lo_ms'])}, {num(row['fit_hi_ms'])}]。"
                   if est.converged else "优化未通过收敛检查，不报告拟合值。"),""]
        if not est.converged:
            continue
        for (l,r),mass in zip(est.cells,est.mass):
            cells.append(dict(**tag,left_ms=l,right_ms=r,mass=mass))
        for t in range(0,1201,25):
            l,r = est.cdf_bounds(t)
            curves.append(dict(**tag,time_ms=t,lower=l,upper=r))
    write_csv(out/names[0],[asdict(t) for t in trials])
    write_csv(out/names[1],summary)
    write_csv(out/names[2],cells,["direction","clock","left_ms","right_ms","mass"])
    write_csv(out/names[3],curves,["direction","clock","time_ms","lower","upper"])
    (out/names[4]).write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")


def main(argv=None):
    cli = argparse.ArgumentParser(description="按方向及起点来源统计照片首次清晰时间。")
    cli.add_argument("--input",required=True,type=Path,help="帧级 CSV。列名见 examples/timing/input.csv")
    cli.add_argument("--out",required=True,type=Path,help="保存报告和区间表的目录")
    args = cli.parse_args(argv)
    try:
        report(args.input,args.out)
    except (OSError,ValueError,ArithmeticError) as exc:
        cli.error(str(exc))
    print(args.out/"report.md")


if __name__=="__main__":
    main()
