"""Causality, shared observations, identification and physical bound checks."""

import csv
import gzip
import json
import unittest

from afnight import robust as runner
from afnight import robust_model as m

POLICY = m.Rule("probe",8,2.4,60)
CFG = m.sim.Config(sigma=.001,measure_ms=23,command_ms=11)
PLAN = json.loads((runner.EXAMPLES/"protocol.json").read_text(encoding="utf-8"))


class InformationTest(unittest.TestCase):
    def test_stream_reads_exactly_one_item_per_prediction(self):
        tape = [(t,.26+t*.0001) for t in range(0,180,20)]
        tape += [(180,.4),(200,None),(220,.4),(240,.4),(260,.286)]
        seen = []
        def stream():
            for item in tape:
                seen.append(item)
                yield item
        plan = m.commands(stream(),CFG,POLICY)
        for i, item in enumerate(tape):
            cmd = next(plan)
            self.assertEqual(len(seen), i+1)
            self.assertEqual(cmd, list(m.commands(tape[:i+1],CFG,POLICY))[-1])
            self.assertEqual(cmd.ready_ms,item[0]+CFG.measure_ms)
            self.assertEqual(cmd.arrival_ms,cmd.ready_ms+CFG.command_ms)
            self.assertLessEqual(cmd.observed_ms,item[0])

    def test_identical_prefix_transient_and_real_switch(self):
        for side in ("near","far"):
            a,b = (m.trial(PLAN["train"],s,0,1,55012) for s in (side,"switch_"+side))
            end = a.event+a.duration
            self.assertNotEqual(a.truth[a.event],b.truth[b.event])
            self.assertEqual([r for r in a.samples if r[0]<end],[r for r in b.samples if r[0]<end])
            self.assertEqual(a.shutters,b.shutters)
            prefix = end+a.cfg.measure_ms+a.cfg.command_ms+1
            self.assertEqual(m.trace(a.samples,a.cfg,POLICY)[:prefix],m.trace(b.samples,b.cfg,POLICY)[:prefix])

    def test_zero_lookahead_switch_and_wait(self):
        events = [(i*20,.3 if i<5 else .37) for i in range(11)]
        plan = list(m.commands(events,CFG,POLICY))
        self.assertAlmostEqual(plan[7].target,.3)
        self.assertAlmostEqual(plan[8].target,.37)
        self.assertEqual(plan[7].observed_ms,80)
        self.assertEqual(plan[8].observed_ms,160)

    def test_isolated_spike_ignored_in_both_directions(self):
        tape = [(i*20,.3) for i in range(15)]
        for impulse in (.24,.36):
            sample = list(tape)
            sample[9] = (180,impulse)
            for cmd in m.commands(sample,CFG,POLICY):
                self.assertAlmostEqual(cmd.target,.3)

    def test_no_initial_ghost_command_or_unbounded_gap(self):
        readings = [(0,None),(20,None)]+[(t,.30+t*.0001) for t in range(40,180,20)]
        readings.extend((t,None) for t in range(180,420,20))
        commands = list(m.commands(readings,CFG,POLICY))
        self.assertEqual(commands[0].sample_ms,40)
        self.assertEqual(commands[-1].target,commands[-5].target)
        self.assertEqual(commands[-1].observed_ms,160)

    def test_unchanged_previous_baselines(self):
        a = m.trial(PLAN["train"],"drop_reverse",1,1.0,55013)
        for p in (m.old.Policy("hold"),m.old.Policy("cv5"),m.old.Policy("short_2.0","short",2)):
            self.assertEqual(m.old.trace(a.samples,a.cfg,p),m.trace(a.samples,a.cfg,m.Rule(p.name)))

    def test_irregular_time_linear_fit_and_symmetric_reversal(self):
        times = [0,20,40,60,100,120,140,160]
        q,v = m.fit([(t,.25+t*.00012) for t in times],.001,POLICY)
        self.assertAlmostEqual(v,.12)
        self.assertAlmostEqual(q,.25+.00012*160)
        def fit(sign):
            return m.fit([(t,.30-abs(t-100)*.00012*sign) for t in times],.0001,POLICY)
        self.assertLess(fit(1)[1],-.10)
        self.assertAlmostEqual(fit(1)[1],-fit(-1)[1])

    def test_frozen_splits(self):
        train, test = PLAN["train"], PLAN["test"]
        for name in ("seeds","offset_q","duration_ms","speeds"):
            self.assertTrue(set(train[name]).isdisjoint(test[name]))
        for a,b in list(zip(zip(*train["profiles"]),zip(*test["profiles"])))[:6]:
            self.assertTrue(set(a).isdisjoint(b))

    def test_impossible_pairs_not_double_counted(self):
        # Both jumps are infeasible, but one skipped middle exposure suffices.
        case = m.trial(PLAN["train"],"near",0,1.0,55011)
        truth = [case.truth[0]]*201
        truth[100] += .06
        result = runner.speed_bounds(runner.replace(case,truth=truth),[0,100,200])
        self.assertEqual(result,(1,2))

    def test_paired_floor_strict_inequality_at_equal_reach(self):
        from afnight.robust_ambiguity import shared_limit
        c = m.trial(PLAN["train"],"near",0,1.0,55011)
        a = runner.replace(c,event=80,cfg=m.sim.Config(measure_ms=0,command_ms=0),
                           samples=((80,.3),(100,.3)),truth=[.3]*120)
        truth = list(a.truth)
        truth[90], truth[100], truth[110], truth[111] = .308, .309, .3136, .315
        b = runner.replace(a,samples=((80,.3),(100,.31)),truth=truth)
        # 90 and 110 are equality cases, hence neither is ruled out by speed alone.
        self.assertEqual(shared_limit(a,b,[90,100,110,111]),(2,8))

    def test_delay_factorial_additivity(self):
        total = {}
        for p, hits in [("robust",43),("no_measure",67),("no_command",51),("neither",77)]:
            total["static","primary",p] = runner.Count(100,hits)
        total["static","full","robust"] = total["static","lag0","robust"] = runner.Count(100,45)
        [r] = list(runner.diagnostics(total,{"static":[100,0,0]},"robust"))
        self.assertEqual((r["measure_gain_pp"],r["command_gain_pp"],r["both_gain_pp"]),(25,9,34))


class PublishedDataTest(unittest.TestCase):
    def test_fingerprints(self):
        path = runner.EXAMPLES
        lock = json.loads((path/"frozen.json").read_text(encoding="utf-8"))
        for k,src in [("model",m.__file__),("runner",runner.__file__),
                      ("protocol",path/"protocol.json"),("train",path/"train.csv")]:
            self.assertEqual(lock[k+"_lf_sha256"],m.old.fingerprint(src))

    def test_rebuild_primary_from_individual_masks(self):
        path = runner.EXAMPLES
        counts = {}
        with gzip.open(path/"trials.csv.gz","rt",encoding="utf-8",newline="") as src:
            reader = csv.DictReader(src)
            policies = reader.fieldnames[13:]
            size = 0
            for row in reader:
                size += 1
                mask, base = int(row["primary_mask"]),int(row["cv5"])
                n = len(row["times_ms"].split())
                self.assertLess(mask,1<<n)
                for name in policies:
                    pred = int(row[name])
                    self.assertLess(pred,1<<n)
                    self.assertGreaterEqual(n-pred.bit_count(),int(row["min_misses"]))
                    c = counts.setdefault((row["scene"],name),[0,0,0,0])
                    c[0] += mask.bit_count()
                    c[1] += (mask & pred).bit_count()
                    c[2] += (mask & pred & ~base).bit_count()
                    c[3] += (mask & base & ~pred).bit_count()
        self.assertEqual(size,6*20*(11*3+1)*4)
        with (path/"summary.csv").open(encoding="utf-8",newline="") as src:
            for row in csv.DictReader(src):
                if row["window"]=="primary":
                    key = row["scene"],row["policy"]
                    self.assertEqual(counts.pop(key),[int(row[k]) for k in
                                     ("n","hits","wins_vs_cv5","losses_vs_cv5")])
        self.assertFalse(counts)

    def test_replay_worst_examples(self):
        from afnight.robust_report import replay
        path = runner.EXAMPLES
        with (path/"worst.csv").open(encoding="utf-8",newline="") as src:
            for row in csv.DictReader(src):
                records = replay(path,row["scene"],int(row["profile"]),float(row["speed"]),
                                 int(row["seed"]),int(row["phase_index"]))
                exposures = [r for r in records if r["exposure"]]
                for name in PLAN["baselines"]+["robust"]:
                    mask = sum(1<<i for i,r in enumerate(exposures)
                               if abs(r[name+"_lens_q"]-r["truth_q"])<=.004+m.sim.EPS)
                    self.assertEqual(mask,int(row[name]))


if __name__ == "__main__":
    unittest.main()
