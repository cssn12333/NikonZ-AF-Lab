"""曝光窗口、逐条送达、共用前缀和留出分母复核。"""
import csv
import gzip
import json
from collections import Counter
import math
from pathlib import Path
import unittest

from afnight import dropout as d
from afnight import dropout_run as runner

ROOT=d.PLAN.parent
FROZEN=json.loads((ROOT/"frozen.json").read_text("utf8"))
FADE=d.Policy(**FROZEN["params"])
POLICIES=[d.Policy(k) for k in runner.BASES]+[d.Policy("age",FADE.tau),FADE]


def read(file):
    with (ROOT/file).open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


def group(fault="missing",duration=260):
    return tuple(d.generate("test",519701,1,fault,duration,k) for k in d.DESIGN["motion"])


class Causal(unittest.TestCase):
    def test_streaming(self):
        case=group()[0]
        tape=tuple((j*20,.3+.001*j if j<4 else None) for j in range(8))
        for policy in POLICIES:
            count=[]
            def samples():
                for i,row in enumerate(tape):
                    count.append(i)
                    yield row
            for j,cmd in enumerate(d.instructions(samples(),case.cfg,policy)):
                self.assertEqual(len(count),j+1)
                self.assertEqual(cmd.sample_ms,j*20)
                self.assertLessEqual(cmd.observed_ms,cmd.sample_ms)
                self.assertEqual(cmd.ready_ms,cmd.sample_ms+case.cfg.measure_ms)
                self.assertEqual(cmd.arrival_ms,cmd.ready_ms+case.cfg.command_ms)
            self.assertEqual(len(count),len(tape))
        with self.assertRaises(ValueError):
            list(d.observer([(10,.3),(10,None)],case.cfg))

    def test_order(self):
        cfg=group()[0].cfg
        cmd=d.sim.Command(0,0,20,30,.4)
        trace=d.trace([cmd],cfg)
        self.assertEqual(trace[30],1/3.8)
        self.assertGreater(trace[31],trace[30])
        self.assertLessEqual(max(abs(a-b) for a,b in zip(trace,trace[1:])),cfg.vmax/1000+1e-12)

    def test_policy_separation(self):
        cfg=d.sim.Config(sigma=.001)
        samples=[(i*20,.28+.001*i) for i in range(12)]+[(240,None),(260,None)]
        result={p.name:list(d.instructions(samples,cfg,p)) for p in POLICIES}
        for seq in result.values():
            self.assertEqual(seq[:12],result["cap"][:12])
        self.assertEqual(result["last"][-1].target,samples[11][1])
        self.assertEqual(result["hold"][-1].target,result["cap"][11].target)
        self.assertGreater(result["fade"][-1].target,result["hold"][-1].target)
        self.assertLess(result["fade"][-1].target,result["cap"][-1].target)
        self.assertEqual(result["linear"][-1],result["cap"][-1])
        self.assertEqual(d.extra(0,.1,FADE),0.)
        self.assertEqual(d.extra(40,math.inf,FADE),0.)
        self.assertLess(d.extra(140,.03,FADE),d.extra(140,.01,FADE))
        self.assertLess(d.extra(140,.03,FADE)*2,d.extra(140,.03,FADE)+140)

    def test_matched(self):
        for f in ("missing","background"):
            trio=group(f)
            a,b,c=trio
            arrival=d.earliest(trio)
            self.assertGreaterEqual(arrival,a.event+a.duration+a.cfg.measure_ms+a.cfg.command_ms)
            self.assertEqual(a.windows(),b.windows())
            self.assertEqual(a.windows(),c.windows())
            self.assertEqual(a.truth[:a.event+1],c.truth[:a.event+1])
            self.assertGreater(a.truth[a.event+100],b.truth[a.event+100])
            self.assertLess(c.truth[a.event+100],b.truth[a.event+100])
            tapes=[d.trajectories(w,POLICIES) for w in trio]
            for p in POLICIES:
                for states in tapes[1:]:
                    self.assertEqual(tapes[0][p.name][:arrival+1],states[p.name][:arrival+1])
                for t in a.windows()["clear"]:
                    n=sum(abs(q[p.name][t]-w.truth[t])>w.cfg.tolerance+d.sim.EPS for q,w in zip(tapes,trio))
                    self.assertGreaterEqual(n,d.lower_bound(trio,arrival,t))
            self.assertEqual(d.lower_bound(trio,arrival,a.event),0)
            self.assertEqual(d.lower_bound(trio,arrival,a.event+a.duration),2)

    def test_old_baseline(self):
        case=group("background")[2]
        self.assertEqual(d.prior.trace(case.samples,case.cfg,d.RULE),
                         d.trace(d.instructions(case.samples,case.cfg,d.Policy("legacy")),case.cfg))


class Results(unittest.TestCase):
    def test_frozen(self):
        self.assertEqual(runner.hashes(),FROZEN["hashes"])
        self.assertEqual(runner.DIGEST(ROOT/"train.csv"),FROZEN["train_lf_sha256"])
        train=read("train.csv")
        self.assertEqual(len(train),12)
        pick=min(train,key=lambda x:(float(x["shortfall_pp"]),-float(x["macro_pp"])))
        self.assertEqual(FADE.tau,int(pick["tau"]))
        self.assertEqual(FADE.scale,float(pick["scale"]))
        cfg=d.DESIGN
        self.assertLess(cfg["train"]["start_seed"]+cfg["train"]["seeds"],cfg["test"]["start_seed"])
        self.assertFalse(set(cfg["train"]["duration_ms"]) & set(cfg["test"]["duration_ms"]))

    def test_masks(self):
        hits=Counter()
        keys=set()
        with gzip.open(ROOT/"trials.csv.gz","rt",encoding="utf8",newline="") as f:
            for r in csv.DictReader(f):
                k=tuple(r[x] for x in ("seed","profile","fault","duration","motion"))
                self.assertNotIn(k,keys)
                keys.add(k)
                ts=list(map(int,r["times"].split()))
                self.assertEqual(len(ts),8)
                self.assertGreaterEqual(min(ts),int(r["event"])+int(r["duration"]))
                for p in POLICIES:
                    mask=int(r[p.name])
                    self.assertIn(mask,range(256))
                    hits[r["fault"],r["motion"],p.name]+=mask.bit_count()
        self.assertEqual(len(keys),1944)
        for r in read("summary.csv"):
            self.assertEqual(int(r["n"]),sum(int(r[k]) for k in ("near","far","hits")))
            if r["window"]=="clear" and r["duration"]=="0" and r["profile"]=="-1":
                key=r["fault"],r["motion"],r["policy"]
                self.assertEqual(hits[key],int(r["hits"]))
                self.assertEqual(int(r["n"]),576 if r["fault"]=="clean" else 2304)
                self.assertEqual(int(r["wins"])-int(r["losses"]),hits[key]-hits[key[:2]+("cap",)])
        for row in read("bounds.csv"):
            for p in POLICIES:
                self.assertGreaterEqual(int(row[p.name]),int(row["floor"]))

    def test_release(self):
        s,=read("scores.csv")
        errors={k[:-10] for k,v in s.items() if k.endswith("_margin_pp") and float(v)<0}
        self.assertEqual(errors,{"missing_stop","missing_reverse","background_reverse","worst_duration","vs_age"})
        self.assertEqual((s["passed"],s["eligible"]),("8","0"))
        self.assertTrue(all(int(r["eligible"])==0 for r in read("train.csv")))
        sample=read("clear_example.csv")
        self.assertEqual([r["motion"] for r in sample],d.DESIGN["motion"])
        for k in ("arrival","exposure","hold","linear","fade","cap"):
            self.assertEqual(len({r[k] for r in sample}),1)
        for r,w in zip(sample,group()):
            t=int(r["exposure"])
            self.assertIn(t,w.windows()["clear"])
            self.assertEqual(float(r["truth"]),w.truth[t])
            self.assertLessEqual(t,int(r["arrival"]))
            self.assertEqual(d.lower_bound(group(),int(r["arrival"]),t),2)
        table=read("gate.csv")
        self.assertEqual(len(table),12)
        for duration,count in ((40,0),(100,33),(180,56),(260,72)):
            self.assertEqual(sum(int(r["accepted_background"]) for r in table if int(r["duration"])==duration),count)

    def test_viewer(self):
        markup=(ROOT/"index.html").read_text("utf8")
        data=json.loads(markup.split("const data=")[1].split(",$=id=>")[0])
        self.assertEqual(len(data),30)
        for r in read("summary.csv"):
            if r["window"]=="clear" and r["fault"]!="clean" and r["profile"]=="-1":
                key="/".join(r[k] for k in ("fault","duration","motion"))
                self.assertEqual(data[key][r["policy"]],[int(r["hits"]),int(r["n"])])

    def test_witness(self):
        row=next(r for r in read("witness.csv") if r["exposure"]=="1")
        self.assertEqual(row["shared"],"1")
        self.assertEqual(row["floor"],"2")
        self.assertEqual(len({row[k+"_fade"] for k in d.DESIGN["motion"]}),1)
        targets=sorted(float(row[k+"_truth"]) for k in d.DESIGN["motion"])
        self.assertGreater(min(b-a for a,b in zip(targets,targets[1:])),.008)


if __name__=="__main__":
    unittest.main()
