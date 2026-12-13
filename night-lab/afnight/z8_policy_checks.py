"""Post-hoc symmetric high/low thresholds. Direct integer audit of published flags."""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from .z8_direction import pinned

BUNDLE=Path(__file__).resolve().parents[1]/"examples"/"z8-policy"
LEVELS=(0,10,25,50,100)


def compare(a,b,c,percent):
    """Current candidate b must beat BOTH neighbours in the specified direction."""
    if not percent:
        return b<min(a,c),b>max(a,c)
    return ((100+percent)*b<=100*min(a,c),100*b>=(100+percent)*max(a,c))


def check(data):
    raw,_=pinned(data)
    with (BUNDLE/"signals.csv").open(encoding="utf8",newline="") as f:
        signals={(r["split"],r["burst"],int(r["t"])):r for r in csv.DictReader(f)}
    counts=defaultdict(list)
    verified=0
    for split in ("group","forward"):
        for name in sorted(raw):
            if not ("B06"<=name<="B30") or (split=="forward" and name<"B19"):
                continue
            rows=raw[name]
            last_alert=False
            for t,row in enumerate(rows):
                if not row["hw_lens_enc"]:
                    last_alert=False
                    continue
                flags=signals[split,name,t]
                alert=flags["phase"]=="1"
                proposed=alert and not last_alert
                last_alert=alert
                # Only now inspect the two successors.
                part=rows[t:t+3]
                n=len(part)
                if any(not v["hw_lens_enc"] for v in part):
                    raise ValueError("Unexpected internal gap")
                expected={"pair":n>=2,"triple":n==3,
                          "up10":bool(t and rows[t-1]["hw_lens_enc"] and
                                      int(row["hw_lens_enc"])-int(rows[t-1]["hw_lens_enc"])>=10)}
                if n>=2:
                    a,b=[int(Decimal(v["box_tenengrad"])*100) for v in part[:2]]
                    expected.update(drop=b*2<=a,ge=b>=a)
                if n==3:
                    c=int(Decimal(part[2]["box_tenengrad"])*100)
                    x,y,z=[int(v["hw_lens_enc"]) for v in part]
                    fixed=all(len({v[k] for v in part})==1 and row[k]!="" for k in ("af_x","af_y","box_w","box_h"))
                    expected.update(same_box=fixed,valley=b*2<=a and c*5>=4*a,peak=b>max(a,c),
                                   up=y>=x+10,returned=y>=x+10 and x-(y-x)/2<=z<=x+(y-x)/2)
                    for scope in (("all","same_box") if fixed else ("all",)):
                        counts[split,scope,"population"].append((a,b,c))
                        if proposed:
                            counts[split,scope,"phase_onset"].append((a,b,c))
                if any(str(int(v))!=flags[k] for k,v in expected.items()):
                    raise ValueError(f"Endpoint mismatch at {name}/{t}")
                verified+=1
    if len(signals)!=verified or verified!=1917:
        raise ValueError("Not all origins were verified")
    output=[]
    for (split,scope,policy),triples in counts.items():
        for level in LEVELS:
            low,high=map(sum,zip(*(compare(a,b,c,level) for a,b,c in triples)))
            output.append(dict(split=split,scope=scope,policy=policy,triples=len(triples),
                               percent=level,low=low,high=high,difference=low-high))
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    rows=check(args.data)
    args.out.mkdir(parents=True,exist_ok=False)
    with (args.out/"sensitivity.csv").open("w",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__=="__main__":
    main()

