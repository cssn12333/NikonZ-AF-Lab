"""Two different measurement processes with identical observable histories."""
import csv
from fractions import Fraction as F
from itertools import product
import json
import unittest

from afnight import telemetry as m


class TelemetryTests(unittest.TestCase):
    def test_all_two_tick_histories(self):
        # A pair of consecutive outputs uses 14 independent signs. Average
        # over all possible histories without using expected_corr or the RNG.
        moments = [[0, 0, 0] for _ in range(3)]
        for signs in product((-1, 1), repeat=14):
            (a, y), (b, other) = m.compare(signs, lambda k: 4000+3*k)
            self.assertEqual(y, other)
            r = [y[0]-3991, y[1]-3994]
            for (u, v), accum in zip((a, b, r), moments, strict=True):
                accum[0] += u
                accum[1] += u*u
                accum[2] += u*v
        self.assertEqual([tuple(F(x, 2**14) for x in row) for row in moments],
                         [(0, 64, 0), (0, 64, 32), (0, 22, 20)])

    def test_stationary_correlations(self):
        w = (1,)*5+(2,)*3+(1,)*5
        self.assertEqual(m.taps(tuple(i+j for i in m.A for j in m.B)), w)
        self.assertEqual(m.expected_corr(m.taps(m.A), 2), F(3, 4))
        self.assertEqual(m.expected_corr(m.taps(m.B), 1), F(1, 2))
        self.assertEqual(m.expected_corr(w, 1), F(10, 11))
        self.assertEqual(m.expected_corr(w, 3), F(8, 11))
        self.assertEqual(m.expected_corr(w, 13), 0)
        for k, var in ((m.taps(m.A), 64), (m.taps(m.B), 64), (w, 22)):
            long_run = var*(1+2*sum(m.expected_corr(k, i) for i in range(1, len(k))))
            self.assertEqual(long_run, 256)
        with self.assertRaises(ValueError):
            m.pearson([1, 1, 1])
        with self.assertRaises(ValueError):
            m.expected_corr(w, -1)

    def test_step_is_visible_only_at_two_times(self):
        trace, step = m.demonstrations([-1, 1]*18)
        self.assertTrue(any(row['error_A'] != row['error_B'] for row in trace))
        self.assertTrue(all(row['code_A'] == row['code_B'] for row in trace))
        expected = {1: 10, 4: -10}
        for row in step:
            diff = expected.get(row['t'], 0)
            self.assertEqual(row['mean_A']-row['mean_B'], diff)
            self.assertEqual(row['paired_A']-row['paired_B'], diff)
            if row['t'] % 3 == 0:
                self.assertEqual(row['paired_A'], row['paired_B'])

    def test_quadratic_breaks_equivalence(self):
        # Average squared age differs by (62-56)/4. Common noise cancels.
        (_, y), (_, other) = m.compare([1]*20, lambda k: 4000+k*k)
        self.assertEqual([x-z for x, z in zip(y, other, strict=True)], [F(3, 2)]*8)

    def test_replay_and_one_pole(self):
        files = m.render()
        for name, text in files.items():
            self.assertEqual((m.BASE/name).read_text(encoding='utf8'), text)
        report = json.loads(files['summary.json'])
        self.assertEqual(report['same_exact_outputs'], 65536)
        a, b = csv.DictReader(files['ar.csv'].splitlines())
        self.assertNotEqual(a['true_error_corr'], b['true_error_corr'])
        self.assertEqual(a['sample_output_corr'], b['sample_output_corr'])
        self.assertAlmostEqual(float(b['error_sd'])**2, 64*3/37, places=5)


if __name__ == "__main__":
    unittest.main()
