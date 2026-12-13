import hashlib
import unittest
from decimal import Decimal as D

import numpy as np

from afnight import lead, warmup as w


class TestWarmup(unittest.TestCase):
    @staticmethod
    def signals():
        true = .25 + np.arange(17)*.012
        noise = np.random.default_rng(702).normal(size=(17, 3))*.0015
        return true, true[:, None] + noise

    def test_frame_clock_and_paired_inputs(self):
        truth, z = self.signals()
        original = z.copy()
        self.assertEqual(w.NEEDED, 17)
        self.assertAlmostEqual(w.TIME_MATRIX[2, 0], .5+1/7)
        states = {}
        for mode in w.MODES:
            start, retained, q = w.prepare(z, truth, mode)
            self.assertEqual(start, 8 if mode == "history" else 8-mode)
            self.assertEqual(retained, 3 if mode == "history" else 0)
            self.assertTrue((q[retained] == truth[start]).all())
            np.testing.assert_array_equal(q[retained+1:], z[start+1:15])
            if retained:
                np.testing.assert_array_equal(q[:retained], z[5:8])
            states[mode] = q
        np.testing.assert_array_equal(z, original)
        self.assertFalse(np.array_equal(states[8][8], states[0][0]))

    def test_early_and_constant_controls(self):
        truth, z = self.signals()
        first = w.response(z, truth, 0, w.TIME_MATRIX[:, 0])
        self.assertTrue((first[0] == truth[8]).all())
        self.assertTrue((first[1] > truth[8]).all())
        for mode in w.MODES:
            x = w.response(np.full_like(z, .25), np.full_like(truth, .25), mode, w.TIME_MATRIX)
            np.testing.assert_allclose(x, .25, atol=1e-14, rtol=0)

    def test_future_exclusion_and_reset(self):
        truth, z = self.signals()
        # Reading 10 arrives at .655, after the nominal first exposure, before the next.
        other = z.copy()
        other[10:] += .1
        for mode in w.MODES:
            a = w.response(z, truth, mode, w.TIME_MATRIX[2])
            b = w.response(other, truth, mode, w.TIME_MATRIX[2])
            np.testing.assert_array_equal(a[0], b[0])
            self.assertFalse(np.array_equal(a[1:], b[1:]))
        history = w.response(z, truth, w.RETAIN, [.5, .529, .6])
        self.assertTrue((history[:2] == truth[8]).all())
        self.assertFalse((history[2] == truth[8]).all())
        past = z.copy()
        past[:8] += .05
        for mode in (0, w.RETAIN):
            a = w.response(z, truth, mode, w.TIME_MATRIX[2])
            b = w.response(past, truth, mode, w.TIME_MATRIX[2])
            self.assertEqual(np.array_equal(a, b), mode == 0)

    def test_against_previous_piecewise_controller(self):
        truth, z = self.signals()
        for mode in (0, 8):
            start = 8-mode
            readings = z[start:].copy()
            readings[0] = truth[start]
            reference = lead.positions(readings, 7, 30)[:, 2]
            desired = reference[:, :, [0, 4], :].reshape(len(reference), 4, -1)
            times = start/16 + np.arange(1, len(reference)+1)/7
            allowed = times <= float(max(w.TIMES))
            computed = w.response(z, truth, mode, times[allowed])
            np.testing.assert_allclose(computed, desired[allowed], atol=1e-12, rtol=0)

    def test_short_segments_and_frame_edge(self):
        edge = [(D(36), D(170))]*17
        outside = [(D("36.1"), D(170))]*17
        self.assertIsNone(w.evaluate(edge[:-1], 4, 3))
        a = w.evaluate(edge, 4, 3)
        b = w.evaluate(outside, 4, 3)
        np.testing.assert_array_equal(a[:, :, 0], a[:, :, 1])
        self.assertFalse(b[:, :, 1].any())
        np.testing.assert_array_equal(a[:, :, 2:6], b[:, :, 2:6])
        np.testing.assert_array_equal(a[:, :, 2:6], a[:, :, 6:])
        self.assertFalse(b[:, :, 6:].any())
        row = next(w.summarize_run("synthetic", [a, b], 3))
        self.assertEqual((row["segments"], row["missing"], row["visible"]), (2, 1, 1))

    def test_archive_and_signs(self):
        w.check_plan()
        rows = w.archive(w.ROOT)
        summaries = w.summarize(rows)
        self.assertEqual((len(rows), len(summaries)), (850, 34))
        read = w.p.read_csv(w.ROOT/"summary.csv")
        self.assertEqual([{k: str(v) for k, v in r.items()} for r in summaries], read)
        table = {(r["phase"], r["mode"], r["k"]): r for r in summaries}
        cold = table["nominal", "0", 1]
        hot = table["nominal", "8", 1]
        self.assertEqual((cold["lead28"], hot["lead28"], hot["lead56"]), (78306, 238671, 238900))
        self.assertEqual((hot["own_wins"], hot["own_ties"], hot["own_losses"]), (4825, 64, 121))
        self.assertEqual(table["early", "0", 1]["same_ties"], 5010)
        self.assertEqual(table["nominal", "8", 3]["visible"], 9445)
        digest = hashlib.sha256((w.ROOT/"by-run.csv").read_text("utf8").encode()).hexdigest()
        self.assertEqual(digest, "f2e214157b84707ebad108c877db06ef5dcd1a33d018043a3405f410d915777c")

    def test_reject_bad_denominators(self):
        rows = w.archive(w.ROOT)
        with self.assertRaises(ValueError):
            w.validate(rows[:-1]+rows[:1])
        with self.assertRaises(ValueError):
            w.validate([dict(rows[0], visible=rows[0]["shots"]+1), *rows[1:]])
        with self.assertRaises(ValueError):
            w.validate([dict(rows[0], sec28=rows[0]["sec28"]+1), *rows[1:]])
        with self.assertRaises(ValueError):
            w.validate([dict(rows[0], own_wins=1), *rows[1:]])


if __name__ == "__main__":
    unittest.main()

