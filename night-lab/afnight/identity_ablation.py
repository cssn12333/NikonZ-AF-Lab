"""Post-hoc remove-one-channel checks on a fresh, disjoint set of seeds."""

import argparse
from dataclasses import replace
import itertools
import json
from pathlib import Path
from statistics import median

from . import identity as study
from . import identity_model as m


def run(out):
    plan = study.load_protocol()
    spec = json.loads((study.HERE/"ablation.json").read_text("utf-8"))
    plan["test"]["seeds"] = spec["seeds"]
    gate = m.Gate(**json.loads((study.HERE/"frozen.json").read_text("utf-8"))["choice"])
    data = {}
    for seed in spec["seeds"]:
        for name in plan["worlds"][:8]:
            w = m.world(plan,"test",name,seed)
            times = study.windows(plan,w)
            steps,cache = tuple(m.experts(w.samples)),{}
            for p,lag in spec["cells"]:
                original = m.packets(plan,w,p,lag)[0]
                for arm in spec["arms"]:
                    mode, cues = arm,original
                    if "without" in arm:
                        field = "same" if arm.endswith("identity") else "human"
                        cues = tuple(replace(c,**{field:None}) for c in original)
                        mode = "fusion" if arm.startswith("fusion") else "video"
                    r = study.outcome(w,steps,(cues,None,None),gate,mode,times,cache)
                    key = (p,lag,arm,w.family,seed)
                    data[key] = data.get(key,0)+r.mask.bit_count()
    rows = []
    for (p,lag),arm,family in itertools.product(spec["cells"],spec["arms"],
                                                 ("object","return","fast","slow","macro")):
        families = ("object","return","fast","slow") if family=="macro" else [family]
        paired = [sum(data[p,lag,arm,f,s]-data[p,lag,"baseline",f,s] for f in families)
                  for s in spec["seeds"]]
        n = 32*len(families)
        rows.append(dict(p=p,lag_ms=lag,arm=arm,family=family,n=n*len(paired),net_hits=sum(paired),
                         delta_pp=round(sum(paired)*100/n/len(paired),6),
                         wins=sum(x>0 for x in paired),ties=paired.count(0),losses=sum(x<0 for x in paired),
                         median_seed_pp=round(median(paired)*100/n,6)))
    study.old.write_csv(out/"ablation.csv",rows)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args = cli.parse_args()
    if args.out.resolve()==study.HERE.resolve():
        cli.error("请使用独立输出目录")
    args.out.mkdir(parents=True,exist_ok=True)
    run(args.out)
