"""Boundary cases for the paired AF-ON planning experiments."""
import csv
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from scipy.stats import binomtest

from afnight import power, power_core as core, power_exact as exact, power_plan as planner


EXAMPLES = power.DESIGN.parent


def published(name):
    with (EXAMPLES / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class SignInference(unittest.TestCase):
    def test_cutoffs_against_binomial_test(self):
        self.assertEqual(core.critical(0), -1)
        for n in list(range(1, 30))+[60, 120, 160, 200]:
            cut = core.critical(n)
            for j in {cut-1, cut, cut+1, n//2}:
                if 0 <= j <= n//2:
                    self.assertEqual(j <= cut, binomtest(j, n, .5).pvalue <= .05)

    def test_no_power_five_and_discrete_reversals(self):
        observed = core.power_curve(7, 1, .5)
        self.assertTrue(np.all(observed[:6] == 0.))
        self.assertAlmostEqual(observed[6], 2/64)
        self.assertAlmostEqual(observed[7], 2/128)
        np.testing.assert_array_equal(core.power_curve(20, 0, .8), np.zeros(21))
        self.assertAlmostEqual(core.power_curve(6, 1, 1)[6], 1.)
        with self.assertRaises(ValueError):
            core.power_curve(0, .1, .5)

    def test_mixture_by_enumeration(self):
        h, q = .4, .75
        prob = {0: 1-h, -1: h*q, 1: h*(1-q)}
        outcomes = list(product(prob, repeat=7))
        result = 0.
        for x in outcomes:
            a, b = x.count(1), x.count(-1)
            if max(a, b) >= 6 and not min(a, b):
                result += np.prod([prob[v] for v in x])
        self.assertAlmostEqual(core.power_curve(7, h, q)[7], result)
        self.assertAlmostEqual(core.power_curve(7, h, 1-q)[7], result)

    def test_no_informative_denominator(self):
        row = next(core.evaluate(core.Model("grid", .8, .5, .1, missing=1), [10], 4, 10))
        self.assertEqual((row["valid"], row["informative"], row["sign"]), (0., 0., 0.))
        self.assertIsNone(row["median_of_medians_pp"])

    def test_cost_and_conditional_frames(self):
        self.assertAlmostEqual(core.cost(5, 14), 208/60)
        self.assertAlmostEqual(core.effective_frames(14, .5), 5.15786, places=5)
        self.assertEqual(core.effective_frames(14, 0), 14)
        self.assertEqual(core.effective_frames(14, 1), 1)
        for bad in (-1, float("nan"), 0):
            with self.assertRaises(ValueError):
                core.cost(1, 10, fps=bad)


class PowerChecks(unittest.TestCase):
    def test_markov_limits_and_onset(self):
        rng = np.random.default_rng(127)
        probabilities = np.full((30, 10), .4)
        a, na = core.burst(core.Model("grid", .4, 1, .1, missing=0), rng,
                           probabilities, probabilities, "A")
        self.assertTrue(((a == 0) | (a == 14)).all())
        self.assertTrue((na == 14).all())
        for n in [6, 7, 8, 14]:
            model = core.Model("delayed", .4, 1, .1, n, 0)
            a, _ = core.burst(model, rng, np.zeros_like(probabilities), np.ones_like(probabilities), "A")
            self.assertTrue((a == max(0, n-7)).all())

    def test_drift_matches_chronological_order(self):
        # In the implementation the shared and run offsets are drawn before the order term.
        for name in ("drift_alternating", "drift_all_AB"):
            m = core.Model(name, .8, .5, 0.)
            a, _, b = core.probabilities(m, np.random.default_rng(7), 3, 5)
            a0, _, b0 = core.probabilities(core.Model("alternating", .8, .5, 0.),
                                           np.random.default_rng(7), 3, 5)
            order = np.asarray([1, -1, 1, -1, 1]) if name == "drift_alternating" else np.ones(5)
            np.testing.assert_allclose((a-a0)-(b-b0), np.tile(-order*(.05+.05/9), (3, 1)), atol=2e-7)
            self.assertAlmostEqual(float((a-a0).mean()), -.05/9 if name == "drift_alternating"
                                   else -(.025+.025/9), places=6)
        with self.assertRaises(ValueError):
            list(core.evaluate(m, [5, 10], 1, 55))

    def test_exact_distribution_against_hidden_paths(self):
        n, rho, p, miss = 4, .73, .64, .14
        counts = np.zeros((n+1, n+1))
        for states in product((0, 1), repeat=n):
            prob = p if states[0] else 1-p
            for prev, now in zip(states, states[1:]):
                t = (1-rho)*p+rho*prev
                prob *= t if now else 1-t
            for mask in product((0, 1), repeat=n):
                seen = sum(mask)
                counts[np.dot(states, mask), seen] += prob*miss**(n-seen)*(1-miss)**seen
        np.testing.assert_allclose(exact.burst_mass(n, p, rho, miss), counts, atol=1e-14)
        self.assertEqual(exact.burst_mass(n, p, rho, 1)[0, 0], 1.)

    def test_exact_symmetric_and_reference(self):
        plus, minus = exact.direction_law(14, .8, .5, 0.)
        self.assertAlmostEqual(plus, minus)
        plus, minus = exact.direction_law(14, .8, .5, .1)
        self.assertAlmostEqual(core.power_curve(20, plus+minus, minus/(plus+minus))[20], .200855335, places=8)

    def test_frozen_replay_and_holdout(self):
        params = power.design()
        self.assertNotEqual(params["seed"], params["holdout"]["seed"])
        for stem, method in [("stress", power.stress), ("holdout", power.validation)]:
            actual = next(method(params, params["repetitions"]))
            reference = published(stem+".csv")[0]
            for field in ("seed", "sign", "frame_z", "informative", "observed_mean_pp"):
                self.assertEqual(str(actual[field]), reference[field])

    def test_full_grid_crosscheck(self):
        grid, checked = published("grid.csv"), published("exact.csv")
        self.assertEqual(len(grid), 594)
        self.assertEqual(len(checked), len(grid))
        for r, c in zip(grid, checked):
            self.assertTrue(all(r[k] == c[k] for k in ("b", "rho", "delta", "pairs")))
            self.assertEqual(float(r["sign"]) >= .80, float(c["power"]) >= .80)
            self.assertLess(abs(float(r["sign"])-float(c["power"])), .019)


class PilotPlanner(unittest.TestCase):
    def parse(self, text):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"run.csv"
            path.write_text("demo,run,total,judgeable,sharp\n"+text, encoding="utf-8-sig")
            return planner.read_pilot(path)

    def test_reject_incomplete_duplicate_and_invalid(self):
        start = "True,A01,5,5,3\n"
        for row in ["", "True,A1,5,5,3\nTrue,B1,5,5,2", "False,B01,5,5,3", "True,B01,5,2,3",
                    "True,B01,3,5,3", "True,B01,3,3,-2", "True,Z01,5,5,3", "True,B01,0,0,0"]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.parse(start+row)

    def test_exact_tie_and_incomplete_denominator(self):
        p = self.parse("false,A01,2,2,1\nfalse,B01,8,4,2\nfalse,B02,4,0,0\nfalse,A02,3,3,2")
        self.assertEqual((p["h"], p["tie"], p["invalid"], p["unknown"]), (0, 1, 1, 8))
        self.assertFalse(p["demo"])
        self.assertEqual(p["low"], 0.)
        p = self.parse("False,A1,2,2,1\nFalse,B1,8,4,3")
        self.assertEqual((p["down"], p["high"]), (1, 1.))

    def test_demo_planning_and_no_inference_from_direction(self):
        p = planner.read_pilot(EXAMPLES/"pilot.csv")
        self.assertTrue(p["demo"])
        self.assertEqual((p["up"], p["down"], p["tie"], p["invalid"]), (1, 2, 1, 1))
        self.assertAlmostEqual(p["low"], .1466328, places=7)
        expected = json.loads((EXAMPLES/"pilot_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(expected["pilot"], p)
        a = planner.project(p)
        b = planner.project(dict(p, up=3, down=0))
        self.assertEqual(a["curves"], b["curves"])
        self.assertEqual(len(list(planner.rows(a))), 2400)
        self.assertEqual(a["curves"][5]["first80"], 86)


if __name__ == "__main__":
    unittest.main()
