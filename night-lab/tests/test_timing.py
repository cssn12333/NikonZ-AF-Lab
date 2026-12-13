"""Probability, censoring, timing-ambiguity and report integrity tests."""

import csv
from dataclasses import replace
from math import comb,inf
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import json
import unittest

from afnight import timing as t
from afnight import timing_check as check
from afnight import timing_view as view


def frame(i,label,stamp=None):
    return t.Frame("N","near_far","independent",i,30+143*(i-1) if stamp is None else stamp,
                   5,-10,10,label)


class ClockTest(unittest.TestCase):
    def test_bounds_outward_and_ignore_unknown(self):
        a = t.trial([frame(1,"M"),frame(2,"?"),frame(4,"H")])
        self.assertEqual((a.left_ms,a.right_ms,a.kind),(15,474,"interval"))
        self.assertEqual((a.gaps,a.uncertain),(1,1))

    def test_one_sided_and_empty(self):
        a,b,c = (t.trial([frame(1,x)]) for x in ("H","M","?"))
        self.assertEqual((a.kind,a.left_ms,a.right_ms),("left",0,45))
        self.assertEqual((b.kind,b.left_ms,b.right_ms),("right",15,inf))
        self.assertEqual((c.kind,c.left_ms,c.right_ms),("uninformative",0,inf))
        summary,_ = t.describe([b,c])
        self.assertEqual(summary["sample_hi_ms"],inf)
        self.assertIsNone(summary["naive_ms"])

    def test_gaps_not_confirmation_and_relapse_is_retained(self):
        a = t.trial([frame(1,"M"),frame(2,"H"),frame(4,"H"),frame(5,"M"),frame(6,"?"),frame(7,"H")])
        self.assertEqual((a.left_ms,a.right_ms),(15,188))
        self.assertEqual((a.pair_index,a.relapse,a.regained),(None,1,1))
        summary,_ = t.describe([a])
        self.assertEqual(summary["scope"],"onset_proxy")

    def test_unknown_origin_no_duration(self):
        seq = [replace(frame(i,s),clock="unknown",zero_lo_ms=None,zero_hi_ms=None)
               for i,s in enumerate("MHH",1)]
        a = t.trial(seq)
        self.assertIsNone(a.left_ms)
        self.assertEqual(a.pair_index,3)
        r,fit = t.describe([a])
        self.assertIsNone(fit)
        self.assertNotIn("fit_lo_ms",r)
        self.assertEqual(r["elapsed_median_seen_ms"],143)

    def test_reject_mixed_and_invalid(self):
        x = frame(1,"M")
        for bad in ([replace(x,frame=0)],[replace(x,error_ms=-1)],[replace(x,label="X")],
                    [replace(x,t_ms=float("nan"))],[x,x],[replace(x,zero_hi_ms=None)],
                    [replace(x,clock="unknown")],[x,frame(2,"H",10)],
                    [x,replace(frame(2,"H"),direction="far_near")],[frame(1,"H",-99)]):
            with self.assertRaises(ValueError):
                t.trial(bad)

    def test_common_clock_translation(self):
        seq = [frame(1,"M"),frame(2,"H")]
        shifted = [replace(f,t_ms=f.t_ms+640,zero_lo_ms=630,zero_hi_ms=650) for f in seq]
        self.assertEqual(t.trial(seq),t.trial(shifted))


class StatisticsTest(unittest.TestCase):
    def test_one_intersection_cdf_is_an_envelope(self):
        f = t.fit([(0,100),(15,110),(20,75),(5,inf)])
        self.assertEqual(f.quantile_cell(),(20,75))
        self.assertEqual(f.cdf_bounds(20),(0,0))
        self.assertEqual(f.cdf_bounds(50),(0,1))
        self.assertEqual(f.cdf_bounds(75),(1,1))

    def test_touching_cells_censor_tail_and_disjoint_counts(self):
        f = t.fit([(0,100)]*3+[(100,200)]+[(200,inf)]*6)
        for x,y in zip(f.mass,(.3,.1,.6)):
            self.assertAlmostEqual(x,y)
        self.assertEqual(f.quantile_cell(),(200,inf))
        self.assertEqual(t.fit([(0,inf)]).quantile_cell(),(0,inf))

    def test_em_score_and_nonconvergence_flag(self):
        intervals = [(15,30),(20,40),(25,45),(41,inf)]
        f = t.fit(intervals)
        self.assertLessEqual(f.gap,1e-4)
        self.assertAlmostEqual(f.mass[0],2/3,places=4)
        self.assertEqual(t.fit(intervals,limit=0).quantile_cell(),(None,None))
        with self.assertRaises(ValueError):
            t.fit([(5,5)])

    def test_support_against_exhaustive_subset_check(self):
        rng = Random(47)
        for _ in range(100):
            rows = []
            for _ in range(8):
                a = rng.randrange(9)
                rows.append((a,rng.choice([*range(a+1,10),inf])))
            def members(x):
                return frozenset(k for k,(l,r) in enumerate(rows) if l<x<=r)
            sets = {members(x) for row in rows for x in row}
            expected = {x for x in sets if x and not any(x<y for y in sets)}
            self.assertEqual({members(x) for l,x in t.maximal_cells(rows)},expected)

    def test_rank_exact_coverage(self):
        for n in range(1,121):
            k = t.median_rank(n)
            err = 2*sum(comb(n,i) for i in range(k))/2**n
            self.assertLessEqual(err,.05)
            self.assertGreater(err+2*comb(n,k)/2**n,.05)

    def test_shared_truths_across_designs_and_separate_draws(self):
        plan = json.loads((t.HERE/"protocol.json").read_text(encoding="utf-8"))
        self.assertLess(plan["pilot"]["seeds_from"]+2*plan["pilot"]["replicates"],
                        plan["holdout"]["seeds_from"])
        spec = plan["pilot"]
        vals = []
        for setting in plan["settings"]:
            rows = list(check.generate(spec,"near_far",0,172001,setting,16))
            vals.append([v for v,r in rows])
            if setting not in ("screen_as_zero","unknown","relapse"):
                for v,r in rows:
                    tr = t.trial(r)
                    self.assertTrue(tr.left_ms<v<=tr.right_ms)
        self.assertTrue(all(x==vals[0] for x in vals))

    def test_observational_equivalence(self):
        rows = view.counterexamples()
        def obs(key):
            return [(r["exposure_ms"],r["observable_q"],r["label"]) for r in rows if r["case"]==key]
        for c in ("B","C","D"):
            self.assertEqual(obs(c),obs("A"))
        for hidden,time in ((False,271),(True,90)):
            self.assertGreater(view.position(time-1,hidden),.2525)
            self.assertAlmostEqual(view.position(time,hidden),.2525)


class ArtifactTest(unittest.TestCase):
    def test_lock(self):
        lock = json.loads((t.HERE/"frozen.json").read_text(encoding="utf-8"))
        for path in (Path(t.__file__),Path(check.__file__),t.HERE/"protocol.json",
                     t.HERE/"pilot.csv",t.HERE/"pilot_direction.csv"):
            self.assertEqual(check.digest(path),lock[path.name])

    def test_example_report(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            t.report(t.HERE/"input.csv",out)
            for path in (t.HERE/"example").iterdir():
                self.assertEqual((out/path.name).read_text(encoding="utf-8"),
                                 path.read_text(encoding="utf-8"))
            with (out/"summary.csv").open(encoding="utf-8",newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows),3)
            self.assertEqual(rows[-1]["fit_lo_ms"],"")
            self.assertEqual(rows[0]["right"],"1")


if __name__=="__main__":
    unittest.main()
