"""Supplementary distribution check on disjoint seeds, including a photo-bracketed origin."""

import argparse
from collections import defaultdict
from dataclasses import replace
from math import log
import json
from pathlib import Path
from statistics import NormalDist,median

from . import timing as t
from .timing_check import generate


def benchmark():
    p = json.loads((t.HERE/"protocol.json").read_text(encoding="utf-8"))
    spec = p["holdout"]
    for setting in ("random","fixed","rounded","external","photo_bracket","early_end","relapse"):
        for i,direction in enumerate(t.DIRECTIONS):
            values = defaultdict(list)
            intervals = []
            for rep in range(32):
                source = "random" if setting=="photo_bracket" else setting
                trials = []
                for _,frames in generate(spec,direction,i,731000+rep*2+i,source,96):
                    if setting=="photo_bracket":
                        # Change known only between last pre-event and first post-event exposure.
                        # Allow 1 microsecond per slot to cover the sub-ms time representation.
                        frames = [replace(f,t_ms=(f.frame-1)*1000/7,error_ms=.001,
                                          zero_lo_ms=-1000/7,zero_hi_ms=0.) for f in frames]
                    trials.append(t.trial(frames))
                report,fit = t.describe(trials)
                intervals.append(report["sample_hi_ms"]-report["sample_lo_ms"])
                if fit.converged:
                    for d in (175,250,350,500,750):
                        lo,hi = fit.cdf_bounds(d)
                        numerator = sum(r.naive_ms is not None and r.naive_ms<=d for r in trials)
                        values[d].append((lo,hi,numerator/96))
            for d,v in values.items():
                truth = (1-spec["delayed_probability"])*NormalDist().cdf(
                    log(d/spec["medians_ms"][i])/spec["log_sd"][i])
                yield dict(setting=setting,direction=direction,deadline_ms=d,reps_total=32,
                           fit_reps=len(v),population_pct=round(100*truth,4),
                           fit_low_pct=round(100*median(a for a,b,c in v),4),
                           fit_high_pct=round(100*median(b for a,b,c in v),4),
                           fit_center_medae_pp=round(100*median(abs((a+b)/2-truth) for a,b,c in v),4),
                           first_seen_medae_pp=round(100*median(abs(c-truth) for a,b,c in v),4),
                           sample_median_span_ms=round(median(intervals),4))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    if args.out.resolve()==t.HERE.resolve():
        parser.error("请指定独立复算目录")
    args.out.mkdir(parents=True,exist_ok=True)
    t.write_csv(args.out/"curves.csv",list(benchmark()))
