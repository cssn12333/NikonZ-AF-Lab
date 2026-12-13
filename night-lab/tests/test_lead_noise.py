"""Closed-form, startup, synthetic-noise and matched aggregate checks."""
import csv
from fractions import Fraction as F
from itertools import product
import json
import unittest

from afnight import lead_noise as m


class ForecastTests(unittest.TestCase):
    def test_affine_reproduction_and_horizon(self):
        self.assertEqual([m.horizon(ms, extra) for ms, extra in product((30, 80), m.EXTRAS)],
                         list(map(F, ("1.48", "1.98", "2.28", "2.78"))))
        for n, h in product((2, 3, 4), map(F, ("0", "1.48", "1.98", "2.78"))):
            w = m.weights(n, h)
            self.assertEqual(sum(w), 1)
            self.assertEqual(sum(-j*a for j, a in enumerate(w)), h)
            observed = [F(2, 5)-j*F(1, 100) for j in range(n)]
            self.assertEqual(sum(a*y for a, y in zip(w, observed)), F(2, 5)+h/100)
        self.assertEqual(m.weights(4, F("1.98")), tuple(map(F, ("1.294", ".598", "-.098", "-.794"))))
        with self.assertRaises(ValueError):
            m.weights(0, 1)

    def test_optional_original_predictor(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("NumPy only needed to exercise original controller")
        from afnight import lead
        # Small basis perturbations about a positive intercept avoid output clipping.
        for n, ms in product(range(1, 5), (30, 80)):
            h = m.horizon(ms, 0)
            recent = .4 + .001*np.eye(n)
            got = lead.forecasts(recent, float(h))
            for name, actual in zip(lead.POL, got, strict=True):
                k = min(2, n) if name in ("secant", "ramp", "lead2") else n
                w = m.weights(k, h+F(1, 2)*name.startswith("lead"))
                ref = [.4+.001*float(v) for v in (*w, *(0 for _ in range(n-k)))][::-1]
                np.testing.assert_allclose(actual, ref, rtol=0., atol=1e-14)

    def test_covariance_from_all_sign_innovations(self):
        # Independent signs have the same first two moments as iid unit Gaussians.
        # rho=3/5 gives a rational AR innovation scale 4/5.
        for n, h in product((2, 4), (F("1.48"), F("1.98"))):
            values = []
            for signs in product((-1, 1), repeat=n):
                sequence = [signs[0]]
                for z in signs[1:]:
                    sequence.append((3*sequence[-1]+4*z)*F(1, 5))
                w = m.weights(n, h)
                values.append(sum(a*v for a, v in zip(w, reversed(sequence))))
            self.assertEqual(sum(values), 0)
            self.assertEqual(sum(v*v for v in values)/len(values), m.gain(n, h, F(3, 5)))

    def test_variance_limits_and_horizon_cost(self):
        for r in m.RHOS:
            for n in (2, 4):
                self.assertLessEqual(m.gain(n, 1.48, r), m.gain(n, 1.98, r))
                self.assertEqual(m.gain(n, 1.98, 1), 1)
            self.assertLessEqual(m.gain(4, 1.98, r), m.gain(2, 1.98, r))
        self.assertGreater(m.gain(4, 1.98, F(1, 4)), m.gain(4, 1.98, 0))
        self.assertEqual(m.gain(2, 1.48, m.AR), F("2.10112"))

    def test_first_measurement_is_exact(self):
        h = F("1.98")
        for n, r in product((2, 4), (0, m.AR)):
            self.assertEqual(m.startup_gain(n, h, r, 0), 0)
            self.assertEqual(m.startup_gain(n, h, r, 1), (1+h)**2)
            self.assertEqual(m.startup_gain(n, h, r, n), m.gain(n, h, r))
        self.assertGreater(m.startup_gain(4, h, m.AR, 3), m.startup_gain(4, h, 0, 3))

    def test_stopped_and_quadratic_paths(self):
        h = F("1.98")
        for n in (2, 4):
            def curve(t):
                return F(".4")+F(".2")*t+m.ACC*t*t/2
            estimate = sum(w*curve(-j*m.H) for j, w in enumerate(m.weights(n, h)))
            self.assertEqual(estimate-curve(h*m.H), m.bias(n, h, m.ACC))
            self.assertEqual(m.stop_error(n, h, 0), F(".02475"))
            self.assertEqual(m.stop_error(n, h, n-1), 0)
        self.assertEqual(m.stop_error(4, h, 1), F(".021075"))
        self.assertEqual(m.stop_error(4, h, 2), F(".009925"))

    def test_quadratic_crossover(self):
        h = F("1.98")
        for rho in (F(0), m.AR):
            def mse(n, a):
                return m.SD*m.SD*m.gain(n, h, rho) + m.bias(n, h, a)**2
            cutoff = m.break_even(h, rho)
            self.assertAlmostEqual(float(mse(2, cutoff)), float(mse(4, cutoff)), places=15)
            self.assertEqual(mse(4, m.ACC) < mse(2, m.ACC), rho == 0)


class PublicDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = m.check_examples()

    def test_first_counts_and_denominators(self):
        checks = json.loads(self.files["summary.json"])["first_shot_equal_counts"]
        self.assertEqual(checks, dict(iid_vs_ar85=640, fit4_vs_ramp=384, lead4_vs_lead2=384))
        rows = list(csv.DictReader(self.files["opening.csv"].splitlines()))
        for mode in ("exact", "iid", "ar85"):
            first, later = [r for r in rows if r["noise"] == mode]
            self.assertEqual(int(first["total"])+int(later["total"]), 157103*(1 if mode == "exact" else 64))
            if mode != "exact":
                self.assertEqual([int(first[k]) for k in ("slow_lead4", "fast_secant")], [94621, 172926])
                self.assertEqual(float(later["margin_pp"]) > 0, mode == "iid")

    def test_independent_gaussian_checks(self):
        samples = list(csv.DictReader(self.files["simulation.csv"].splitlines()))
        self.assertEqual(len(samples), 8)
        for row in samples:
            self.assertLessEqual(abs(float(row["mean_se_units"])), 5)
            self.assertLessEqual(abs(float(row["variance_se_units"])), 5)


if __name__ == "__main__":
    unittest.main()
