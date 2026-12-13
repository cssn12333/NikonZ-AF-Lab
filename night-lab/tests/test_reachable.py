"""Integer path exhaustion and independent physical checks for reachability."""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import csv
import gzip
import json
import random
import unittest

from afnight import reachable as r


def all_paths(start,speed,fork,end):
    """At each tick orient the path independently only once the branch is known."""
    def append(path,n):
        if n==0:
            yield path
            return
        for delta in range(-speed,speed+1):
            if path[-1]+delta>=0:
                yield from append(path+[path[-1]+delta],n-1)
    for common in append([start],fork):
        continuations=list(append(common,end-fork))
        for a,b in product(continuations,repeat=2):
            yield {"A":a,"R":b}


def exhaustive(nodes,paths):
    return max(sum(p.lo<=path[p.branch][p.t]<=p.hi for p in nodes) for path in paths)


class ProofTests(unittest.TestCase):
    def test_exhaustive(self):
        rng=random.Random(612401)
        for speed,fork,end in ((0,1,3),(1,0,3),(1,1,3),(1,2,3),(1,3,3),(2,1,2)):
            paths=list(all_paths(2,speed,fork,end))
            for _ in range(28):
                nodes=[r.Point(b,t,*sorted((rng.randint(0,7),rng.randint(0,7))))
                       for t in range(end+1) for b in "AR"]
                result=r.solve(nodes,2,fork,speed)
                r.verify(nodes,2,fork,speed,result)
                self.assertEqual(len(result["selected"]),exhaustive(nodes,paths))

    def test_must_sacrifice_before_unknown_turn(self):
        nodes=[r.Point("A",2,4,4),r.Point("R",2,0,0)]
        self.assertEqual(len(r.solve(nodes,2,0,1)["selected"]),2)
        self.assertEqual(len(r.solve(nodes,2,1,1)["selected"]),1)
        self.assertEqual(len(r.solve(nodes,2,1,2)["selected"]),2)

    def test_closed_interval_unreachable_and_invalid_certificate(self):
        nodes=[r.Point("A",0,3,4),r.Point("A",1,2,5),r.Point("A",2,0,1)]
        proof=r.solve(nodes,1,2,1)
        self.assertEqual(proof["selected"],[1,2])
        self.assertEqual(r.verify(nodes,1,2,1,proof)[:3],[1,2,1])
        with self.assertRaises(ValueError):
            r.verify(nodes,1,2,1,dict(selected=[1],chains=[[1,2]]))
        first,speed,_=r.prefix(nodes,1,1,1)
        self.assertEqual(first,(0,1))
        self.assertIsNone(speed)

    def test_nonadjacent_conflict_and_greedy_mistake(self):
        # Consecutive tolerances overlap yet t1 to t3 needs too much travel.
        nodes=[r.Point("A",1,0,0),r.Point("A",2,0,3),r.Point("A",3,3,3)]
        first,required,_=r.prefix(nodes,0,1,1)
        self.assertEqual(first,(1,3))
        self.assertEqual(required,F(3*r.HZ,2))
        self.assertEqual(len(r.solve(nodes,0,2,1)["selected"]),2)
        # At t1 the centre is 1. Moving to the near edge 2 allows t2 at 3.
        nodes=[r.Point("A",1,0,2),r.Point("A",2,3,3)]
        pos=r.advance(1,1,1)
        self.assertLess(r.advance(pos,3,1),3)
        self.assertEqual(len(r.solve(nodes,1,2,1)["selected"]),2)

    def test_optical_edges_are_exact(self):
        for f,n,distance in product((35,85),("1.8","4"),(1,2,4)):
            q=F(1,distance)
            for x in r.window(f,n,12,q):
                lens=F(f,1000)
                diameter=abs(q-x)*lens*lens/(F(n)*(1-lens*x))
                self.assertEqual(diameter,F(12,1_000_000))

    def test_causal_prefix_through_arrival(self):
        # t=1.5 s is the turn, sampled at 1.5 and then 1.52. Commands arrive 80 ms later.
        times=[int(F(t*r.HZ,1000)) for t in (1490,1500,1580,1600,1621)]
        for mode in ("hold","secant"):
            a,b=[r.controller(branch,"1","0.56",80,tuple(times),mode) for branch in "AR"]
            self.assertEqual(a[:-1],b[:-1])
            self.assertNotEqual(a[-1],b[-1])


class ArchiveTests(unittest.TestCase):
    @unittest.skipUnless((r.ROOT/"scan.csv").is_file(),"scan not generated")
    def test_all_rows_and_sampled_witnesses(self):
        with (r.ROOT/"scan.csv").open(encoding="utf8",newline="") as f:
            table=list(csv.DictReader(f))
        with gzip.open(r.ROOT/"proofs.jsonl.gz","rt",encoding="utf8") as f:
            proofs=[json.loads(line) for line in f]
        self.assertEqual(len(table),576)
        for case,expected,proof in zip(r.cases(),table,proofs,strict=True):
            n=int(expected["frames_each"])
            hits=int(expected["joint_max"])
            self.assertEqual(hits,len(proof["joint"]["chains"]))
            self.assertEqual(hits,len(proof["joint"]["selected"]))
            self.assertEqual(hits+int(expected["unavoidable_speed"])+int(expected["extra_shared"]),2*n)
            if case.number%37==0 or case.number==1:
                row,_,_=r.run_case(case,proof)
                self.assertEqual({k:str(v) for k,v in row.items()},expected)


if __name__=="__main__":
    unittest.main()

