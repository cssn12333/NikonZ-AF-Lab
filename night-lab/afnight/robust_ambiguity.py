"""Post-hoc lower bound for indistinguishable distractor and target-switch pairs."""

import argparse
import csv
import gzip
import json
from pathlib import Path

from . import robust as lab
from . import robust_model as m


def shared_limit(a, b, times):
    """Return bit masks for inevitable paired losses before and after input divergence."""
    assert a.cfg == b.cfg and a.shutters == b.shutters
    first = next((t for (t,x),(u,y) in zip(a.samples,b.samples) if x != y), m.sim.DURATION_MS)
    arrival = first + a.cfg.measure_ms + a.cfg.command_ms
    indistinguishable, unreachable = 0, 0
    for i,t in enumerate(times):
        if t < a.event:
            continue
        radius = a.cfg.vmax * max(0,t-arrival)/1000
        if abs(a.truth[t]-b.truth[t]) > 2*(a.cfg.tolerance+radius)+m.sim.EPS:
            if t <= arrival:
                indistinguishable |= 1 << i
            else:
                unreachable |= 1 << i
    return indistinguishable, unreachable


def pairs(data):
    grid = json.loads((lab.EXAMPLES/"protocol.json").read_text(encoding="utf-8"))["test"]
    records = {}
    with gzip.open(data/"trials.csv.gz", "rt", encoding="utf-8", newline="") as src:
        for r in csv.DictReader(src):
            if r["scene"] in ("near","far","switch_near","switch_far"):
                key = (r["scene"],int(r["profile"]),float(r["speed"]),int(r["seed"]),int(r["phase_index"]))
                records[key] = r
    for side in ("near","far"):
        for duration in grid["duration_ms"] + ["all"]:
            n = shared = limited = 0
            policies = ["hold","cv5","short_2.0","robust","quick","slow","linear","no_guard"]
            miss = dict.fromkeys(policies,0)
            for (s,i,speed,seed,phase),row in records.items():
                if s != side or (duration != "all" and int(row["duration"]) != duration):
                    continue
                other = records["switch_"+s,i,speed,seed,phase]
                assert row["times_ms"] == other["times_ms"]
                # Preserve the exact ordinal indices so masks can be checked without remapping.
                times = list(map(int,row["times_ms"].split()))
                mask = int(row["primary_mask"])
                assert (mask & int(other["primary_mask"])) == mask
                a,b = (m.trial(grid,name,i,speed,seed) for name in (s,"switch_"+s))
                before, after = shared_limit(a,b,times)
                n += mask.bit_count()
                shared += (mask & before).bit_count()
                limited += (mask & after).bit_count()
                for p in policies:
                    yes_a, yes_b = int(row[p]), int(other[p])
                    if mask & (before | after) & yes_a & yes_b:
                        raise AssertionError("Both alternatives hit despite the shared-input speed bound")
                    miss[p] += 2*mask.bit_count()-(yes_a&mask).bit_count()-(yes_b&mask).bit_count()
            yield dict(side=side,duration_ms=duration,paired_exposures=n,exposures=2*n,
                       shared_floor=shared,extra_speed_floor=limited,min_misses=shared+limited,
                       min_miss_pct=round(100*(shared+limited)/(2*n),6),
                       **{k+"_misses":v for k,v in miss.items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data",type=Path,required=True)
    path = cli.parse_args().data
    lab.old.write_csv(path/"ambiguity.csv",list(pairs(path)))
