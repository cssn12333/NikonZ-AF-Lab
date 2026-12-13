"""Exact focus reachability on one path or two possible paths with a shared prefix."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
from itertools import product
from math import lcm
from pathlib import Path
import argparse
import csv
import gzip
import json

ROOT=Path(__file__).resolve().parents[1]/"examples/reachable"
HZ=7000  # exact ticks per second for 7 fps and integer milliseconds
START=F(1,4)


@dataclass(frozen=True)
class Point:
    branch:str
    t:int           # physical ticks minus initial lock, floored at zero
    lo:int          # closed focus interval in common integer units
    hi:int


def dist(a,b,fork):
    """Path length, counting the common part only once before divergence."""
    return abs(a.t-b.t) if a.branch==b.branch else a.t+b.t-2*min(a.t,b.t,fork)


def conflicts(nodes,start,fork,speed):
    # A mandatory initial point removes individually unreachable exposures.
    valid=[i for i,a in enumerate(nodes) if a.lo<=start+speed*a.t and a.hi>=start-speed*a.t]
    graph={i:[] for i in valid}
    for k,i in enumerate(valid):
        a=nodes[i]
        for j in valid[k+1:]:
            b=nodes[j]
            margin=speed*dist(a,b,fork)
            if a.hi+margin<b.lo:
                graph[i].append(j)
            elif b.hi+margin<a.lo:
                graph[j].append(i)
    return graph


def solve(nodes,start,fork,speed):
    """Construct a largest compatible set and an equal-size chain cover."""
    graph=conflicts(nodes,start,fork,speed)
    incoming={}
    def augment(i,seen):
        for j in graph[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in incoming or augment(incoming[j],seen):
                incoming[j]=i
                return True
        return False
    for i in graph:
        augment(i,set())
    outgoing={i:j for j,i in incoming.items()}
    chains=[]
    for i in graph:
        if i not in incoming:
            chain=[i]
            while chain[-1] in outgoing:
                chain.append(outgoing[chain[-1]])
            chains.append(chain)
    # Alternating paths from unmatched left vertices in the two copies of the order.
    left=set(graph).difference(outgoing)
    right=set()
    pending=list(left)
    while pending:
        i=pending.pop()
        for j in graph[i]:
            if j!=outgoing.get(i) and j not in right:
                right.add(j)
                k=incoming[j]
                if k not in left:
                    left.add(k)
                    pending.append(k)
    return dict(selected=sorted(left-right),chains=chains)


def verify(nodes,start,fork,speed,certificate):
    """Check bounds without calling the matching algorithm. Return a path witness."""
    chosen=certificate["selected"]
    chains=certificate["chains"]
    def require(ok):
        if not ok:
            raise ValueError("Invalid reachability certificate")
    possible=[i for i,p in enumerate(nodes) if max(p.lo-start,start-p.hi)<=speed*p.t]
    require(sorted(j for c in chains for j in c)==possible)
    require(len(set(chosen))==len(chosen)==len(chains) and set(chosen)<=set(possible))
    for c in chains:
        require(len(c)>0)
        for k,i in enumerate(c):
            for j in c[k+1:]:
                a,b=nodes[i],nodes[j]
                require(b.lo-a.hi>speed*dist(a,b,fork))
    # The envelope is feasible also outside the selected nodes. Include the fork
    # so each branch can be reconstructed by ordinary linear interpolation.
    points=[*nodes,Point("",fork,0,0)]
    path=[]
    for z in points:
        size=max(0,start-speed*z.t)
        for i in chosen:
            size=max(size,nodes[i].lo-speed*dist(z,nodes[i],fork))
        path.append(size)
    require([i for i,a in enumerate(nodes) if a.lo<=path[i]<=a.hi]==sorted(chosen))
    for branch in {p.branch for p in nodes}:
        line=sorted([(0,start)]+[(p.t,v) for p,v in zip(points,path)
                     if p.t<=fork or p.branch==branch])
        for (ta,a),(tb,b) in zip(line,line[1:]):
            require(abs(a-b)<=speed*(tb-ta))
    return path


def window(f_mm,aperture,diameter_um,truth):
    """Inverse-metre interval for an exact thin-lens geometric diameter bound."""
    f=F(f_mm,1000)
    h=F(diameter_um,1_000_000)*F(aperture)/(f*f)
    if not (0<truth<1/f and 0<f*h<1):
        raise ValueError("Nonphysical lens parameters")
    return max(F(0),(truth-h)/(1-f*h)),(truth+h)/(1+f*h)


def truth(branch,speed,t):
    # t in physical ticks; reverse immediately at 2.5 m.
    travel=speed*F(t,HZ)
    if branch=="R" and travel>F(3,2):
        travel=3-travel
    return 1/(4-travel)


@dataclass(frozen=True)
class Case:
    number:int
    f_mm:int
    aperture:str
    um:int
    subject:str
    cap:str
    delay:int

    def build(self):
        speed=F(self.subject)
        lag=self.delay*7
        fork=int(F(3,2)*HZ/speed)
        times=tuple(range(HZ//7,int(3*HZ/speed)+1,HZ//7))
        bounds=[window(self.f_mm,self.aperture,self.um,truth(b,speed,t))
                for b in "AR" for t in times]
        den=lcm(HZ*100,*(x.denominator for pair in bounds for x in pair))
        rate=F(self.cap)*den/HZ
        if rate.denominator!=1:
            raise ValueError("Invalid integer time or speed scale")
        nodes=[Point("AR"[k//len(times)],max(0,t-lag),int(a*den),int(b*den))
               for k,(t,(a,b)) in enumerate(zip(times*2,bounds))]
        return times,den,nodes,den//4,fork,int(rate)


def cases():
    plan=json.loads((ROOT/"plan.json").read_text("utf8"))
    if [plan[k] for k in ("start_m","turn_m","end_approach_m","fps","read_ms")]!=[4,"2.5",1,7,20]:
        raise ValueError("Schedule changed")
    fields=("focal_mm","f_numbers","diameter_um","subject_m_s","actuator_cap_per_s","delay_ms")
    for k,params in enumerate(product(*(plan[key] for key in fields)),1):
        yield Case(k,*params)


def prefix(nodes,start,den,rate):
    """First incompatible prefix and minimum speed needed for *all* samples."""
    best_num,best_dt=0,1
    first=None
    hardest=None
    for j,p in enumerate(nodes,1):
        for i in range(j):
            a=nodes[i-1] if i else Point("",0,start,start)
            dt=p.t-a.t
            gap=max(0,p.lo-a.hi,a.lo-p.hi)
            if gap>rate*dt and first is None:
                first=(i,j)
            if gap*best_dt>best_num*dt:
                best_num,best_dt=gap,dt
                hardest=(i,j)
    required=F(best_num*HZ,den*best_dt) if best_dt else None
    return first,required,hardest


def advance(position,target,travel):
    return max(position-travel,min(position+travel,target))


@lru_cache(maxsize=None)
def controller(branch,subject,cap,delay,times,rule):
    """Acausal single-world centre chasing or causal sampled hold and secant."""
    u=F(subject); vmax=F(cap); lag=delay*7; h=20*7
    path=[]
    position=START
    if rule=="greedy":
        prev=0
        for t in times:
            elapsed=max(0,t-lag)
            position=advance(position,truth(branch,u,t),vmax*(elapsed-prev)/HZ)
            path.append(position)
            prev=elapsed
        return tuple(path)
    if rule not in ("hold","secant"):
        raise ValueError(rule)
    next_arrival=lag
    prev=0
    target=START
    old=None
    for t in times:
        while next_arrival<=t:
            position=advance(position,target,vmax*(next_arrival-prev)/HZ)
            prev=next_arrival
            sample=truth(branch,u,next_arrival-lag)
            target=sample
            if old is not None and rule=="secant":
                target=max(F(0),sample+(sample-old)*F(lag+h,h))
            old=sample
            next_arrival+=h
        path.append(advance(position,target,vmax*(t-prev)/HZ))
    return tuple(path)


def count(path,nodes,den):
    return sum(a.lo<=position*den<=a.hi for a,position in zip(nodes,path,strict=True))


def fmt(x):
    return "inf" if x is None else round(float(x),9)


def pair_id(pair):
    return "-".join(str(n) for n in pair) if pair else ""


def run_case(case,certs=None):
    times,den,both,start,fork,rate=case.build()
    n=len(times)
    row=vars(case).copy()
    row["frames_each"]=n
    records={}
    rows=[]
    causal={}
    witnesses={}
    central=(case.subject=="1" and case.um==12 and case.cap=="0.28" and case.delay in (30,80))
    for label,nodes in (("A",both[:n]),("R",both[n:]),("joint",both)):
        cert=solve(nodes,start,fork,rate) if certs is None else certs[label]
        q=verify(nodes,start,fork,rate,cert)
        records[label]=cert
        witnesses[label]=q
        maximum=len(cert["selected"])
        row[label+"_max"]=maximum
        if label=="joint":
            row.update(joint_A=sum(i<n for i in cert["selected"]),joint_R=sum(i>=n for i in cert["selected"]),
                       unavoidable_speed=2*n-row["A_max"]-row["R_max"],
                       extra_shared=row["A_max"]+row["R_max"]-maximum)
            if row["extra_shared"]<0:
                raise ArithmeticError("joint bound exceeds independent optima")
            for rule in ("hold","secant"):
                left,right=causal["A",rule],causal["R",rule]
                if any(a!=b for a,b,t in zip(left,right,times) if t<=fork+case.delay*7):
                    raise ArithmeticError("causal reference anticipated the branch")
                if row["A_"+rule]+row["R_"+rule]>maximum:
                    raise ArithmeticError("causal policy exceeds joint bound")
            continue
        first,required,hardest=prefix(nodes,start,den,rate)
        k=first[1]-1 if first else n
        nearest=4-F(case.subject)*k/7 if label=="A" else None
        row[label+"_all_prefix"]=k
        if label=="A":
            row["A_prefix_m"]=fmt(nearest) if k else ""
        row[label+"_first_conflict"]=pair_id(first)
        row[label+"_all_min_cap"]=fmt(required)
        row[label+"_binding_pair"]=pair_id(hardest)
        for rule in ("hold","secant","greedy"):
            path=controller(label,case.subject,case.cap,case.delay,times,rule)
            causal[label,rule]=path
            hits=count(path,nodes,den)
            if hits>maximum:
                raise ArithmeticError("reference path exceeds upper bound")
            row[label+"_"+rule]=hits
    if central:
        for branch,offset in (("A",0),("R",n)):
            for j,t in enumerate(times):
                a=both[offset+j]
                independent=witnesses[branch][j]
                shared=witnesses["joint"][offset+j]
                rows.append(dict(number=case.number,branch=branch,shot=j+1,time_s=fmt(F(t,HZ)),
                    target_m=fmt(1/truth(branch,F(case.subject),t)),lo=fmt(F(a.lo,den)),hi=fmt(F(a.hi,den)),
                    independent_q=fmt(F(independent,den)),independent_hit=int(a.lo<=independent<=a.hi),
                    joint_q=fmt(F(shared,den)),joint_hit=int(a.lo<=shared<=a.hi),
                    fork_time_s=fmt(F(fork+case.delay*7,HZ)),fork_q=fmt(F(witnesses["joint"][-1],den)),
                    **{rule:fmt(causal[branch,rule][j]) for rule in ("hold","secant","greedy")}))
    return row,rows,records


def save(path,rows):
    with path.open("w",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def compute(out):
    out.mkdir(exist_ok=False,parents=True)
    scan=[]; paths=[]; cert=[]
    for case in cases():
        row,detail,proof=run_case(case)
        scan.append(row)
        paths.extend(detail)
        cert.append(dict(number=case.number,**proof))
    save(out/"scan.csv",scan)
    save(out/"paths.csv",paths)
    payload="".join(json.dumps(c,separators=(",",":"))+"\n" for c in cert)
    (out/"proofs.jsonl.gz").write_bytes(gzip.compress(payload.encode(),mtime=0))


def audit(root):
    with gzip.open(root/"proofs.jsonl.gz","rt",encoding="utf8") as f:
        cert=[json.loads(line) for line in f]
    with (root/"scan.csv").open(encoding="utf8",newline="") as f:
        scan=list(csv.DictReader(f))
    details=[]
    for case,record,want in zip(cases(),cert,scan,strict=True):
        row,path,_=run_case(case,record)
        if record["number"]!=case.number or {k:str(v) for k,v in row.items()}!=want:
            raise ValueError(f"scan mismatch: {case.number}")
        details.extend(path)
    with (root/"paths.csv").open(encoding="utf8",newline="") as f:
        if list(csv.DictReader(f))!=[{k:str(v) for k,v in r.items()} for r in details]:
            raise ValueError("path mismatch")
    return len(scan)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    m=p.add_mutually_exclusive_group(required=True)
    m.add_argument("--out",type=Path,help="new output directory")
    m.add_argument("--verify",nargs="?",const=ROOT,type=Path,help="verify all archived or supplied certificates")
    a=p.parse_args()
    if a.verify:
        print("Verified cases:",audit(a.verify))
    else:
        compute(a.out)


if __name__=="__main__":
    main()

