"""Reference via interval union DP on single unbranched paths."""
from fractions import Fraction
import csv
from . import reachable as r

def merge(l):
    done=[]
    for a,b in sorted(l):
        if not done or a>done[-1][1]:done.append([a,b])
        elif b>done[-1][1]:done[-1][1]=b
    return done

def dp(nodes,start,rate):
    prev=0
    table=[[(start,start)]]
    prefix=0
    for j,item in enumerate(nodes,1):
        dt=(item.t-prev)*rate
        prev=item.t
        output=[[] for i in range(len(table)+1)]
        for score,front in enumerate(table):
            for a,b in front:
                output[score].append((max(0,a-dt),b+dt))
                l,u=max(a-dt,item.lo),min(b+dt,item.hi)
                if l<=u:output[score+1].append((l,u))
        if not output[-1]:output.pop()
        table=[merge(front) for front in output]
        if len(table)==j+1:prefix=j
    return len(table)-1,prefix

def full(nodes,start,rate):
    a=b=start
    last=0
    for node in nodes:
        radius=(node.t-last)*rate
        last=node.t
        a,b=max(a-radius,node.lo),min(b+radius,node.hi)
        if a>b:return False
    return True

def check(source=r.ROOT):
    with (source/"scan.csv").open(encoding="utf8",newline="") as f:
        rows=list(csv.DictReader(f))
    n=0
    for row,case in zip(rows,r.cases(),strict=True):
        times,den,both,start,fork,rate=case.build()
        for branch,points in (("A",both[:len(times)]),("R",both[len(times):])):
            count,prefix=dp(points,start,rate)
            assert int(row[branch+"_max"])==count
            assert int(row[branch+"_all_prefix"])==prefix
            _,required,pair=r.prefix(points,start,den,rate)
            if required:
                assert full(points,start,required*den/r.HZ)
                assert not full(points,start,(required-Fraction(1,10**10))*den/r.HZ)
            else:
                assert required is None
                assert not full(points,start,10**20*den)
            n+=1
    print(n,"worlds. Independent interval-union DP matches all maxima and all-hit prefixes. All finite V* exact checks pass; reducing 1e-10 fails.")
    

if __name__=="__main__":
    check()
