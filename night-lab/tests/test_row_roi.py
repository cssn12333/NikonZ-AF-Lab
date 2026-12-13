"""Synthetic rank controls, a scalar reference and the redacted-table audit."""
import csv
import unittest
import numpy as np

from afnight import row_roi as rr


def pattern(target=None):
    cells = np.full((1, 1, 2, 18), 100., dtype=float)
    cells[:, :, 1] = 96
    if target is not None:
        cells[:, :, :, target::6] *= .3
    return cells


class RankChecks(unittest.TestCase):
    def test_input_hashes_and_roles(self):
        self.assertEqual(list(rr.pinned()), ["7745.NEF", "7744.NEF", "7746.NEF",
                                             "DK-04.nef", "DK-06.nef", "PB-01.nef", "PB-02.nef"])

    def test_uniform_control(self):
        x = rr.evaluate(*rr.windows(pattern(), [0], 12))
        for k in x:
            np.testing.assert_allclose(x[k], .04 if k == "gap" else 0)

    def test_rotation_tracks_the_attenuated_class(self):
        for k in range(6):
            s, m, r = rr.windows(pattern(k), [0], 12)
            self.assertTrue(rr.screen(s, m)[1][0])
            x = rr.evaluate(s, m, r)
            self.assertEqual(x["target"][0, 0, 0], 0)  # balanced shift cancels the stationary class
            self.assertEqual(np.argmax(x["change"][0,0]), k)
            if k == 4:
                self.assertEqual(x["target"][0,0,1], .5)
                np.testing.assert_array_equal(x["sides"][0,0], [0,1])
                self.assertEqual(x["control"][0,0,1], 0)
            else:
                self.assertEqual(x["target"][0,0,1], .1)
                self.assertEqual(x["control"][0,0,1], .2)

    def test_staggered_start_preserves_global_labels(self):
        for start in range(6):
            v = pattern((4-start) % 6)
            s, m, order = rr.windows(v, [start], 12)
            self.assertEqual(np.argmax(m[0,0,0]), 4)
            self.assertEqual(order[0,4], (4-start) % 6)
            self.assertEqual(np.unique(s[0,0,0]).size, 1)

    def test_boundary_effect_is_bidirectional(self):
        for delta in (70, -70):
            v = pattern()
            v[..., 16] += delta
            result = rr.evaluate(*rr.windows(v, [0], 12))
            self.assertEqual(result["target"][0,0,0], .5)
            self.assertEqual(result["control"][0,0,0], 0)

    def test_exact_ties_and_common_screen(self):
        v = pattern()
        v[...,16] += 48
        out = rr.evaluate(*rr.windows(v, [0], 12))
        self.assertEqual(out["target"][0,0,0], 0)
        self.assertEqual(out["tie"][0,0,0], .5)
        s, m, order = rr.windows(pattern(), [0], 12)
        m[0,0,0,2] = m[0,0,1,2]
        aligned, final = rr.screen(s, m)
        self.assertTrue(aligned[0])
        self.assertFalse(final[0])

    def test_independent_scalar_scores(self):
        z = np.random.default_rng(129).integers(980, 16384, (2, 3, 18, 16)).astype(float)
        scores = rr.response(z)
        for t in range(2):
            for m in range(4):
                line = z[t, m % 3, 8]
                for j, kernel in enumerate(([0.,1.,0.], [1/32,30/32,1/32])):
                    v = np.convolve(line, kernel, mode="valid")
                    row_sum = 0.
                    for x in range(1, 13):
                        row_sum += (abs(2*v[x]-v[x-1]-v[x+1]) if m == 3 else (v[x-1]-v[x+1])**2)
                    self.assertEqual(row_sum, scores[t,m,j,8])

    def test_scalar_ranking_matches_all_ordered_omissions(self):
        gen = np.random.default_rng(102)
        v = gen.integers(5, 80, (3, 4, 2, 18)).astype(float)
        starts = [0, 1, 5]
        out = rr.evaluate(*rr.windows(v, starts, 12))
        for i, origin in enumerate(starts):
            for m in range(4):
                def total(version, group):
                    return sum(v[i,m,version,j] for j in range(12) if (origin+j) % 6 != group)
                for group, key in [(True, "target"), (False, "control")]:
                    flips = [total(0,a) < total(1,b) for a in range(6) for b in range(6)
                             if a != b and ((4 in (a,b)) == group)]
                    self.assertAlmostEqual(float(out[key][i,m,1]), float(np.mean(flips)))

    def test_guard_columns_and_clipping(self):
        data = np.random.default_rng(8).integers(1600, 3500, size=(58,40), dtype=np.uint16)
        tally, bands = rr.scan(data, 1008, 16383, 12)
        self.assertEqual(tally["total"], 1)
        self.assertEqual(tally["exposure_ok"], 1)
        data[2*6,2*4] = 16383
        self.assertEqual(rr.scan(data, 1008, 16383, 12)[0]["exposure_ok"], 0)
        self.assertEqual(rr.scan(np.zeros_like(data)+1010, 1008, 16383, 12)[0]["exposure_ok"], 0)

    def test_published_denominators_and_conservation(self):
        for stage in ("pilot", "media"):
            verdict = rr.verify(stage)
            self.assertFalse(any(verdict.values()))

            def parse(key):
                with (rr.OUT/stage/(key+".csv")).open(encoding="utf-8", newline="") as f:
                    return list(csv.DictReader(f))

            counts = {(r["file"], r["size"]): int(r["accepted"]) for r in parse("coverage")}
            rows = parse("classes")
            for score in parse("scores"):
                subset = [r for r in rows if all(r[k] == score[k] for k in ("file", "size", "score"))]
                self.assertEqual([int(r["blue_row_mod12"]) for r in subset], [1,3,5,7,9,11])
                # Each retained row appears in exactly five of the six masks.
                self.assertAlmostEqual(sum(float(r["omission_score_change_pct"]) for r in subset),
                                       0, delta=3.1e-6)
                if score["comparison"] == "shift":
                    risk = [float(r["shift_flip_pct"]) for r in subset]
                    self.assertEqual(float(score["target_pct"]), risk[4])
                    self.assertAlmostEqual(float(score["control_pct"]), (sum(risk)-risk[4])/5,
                                           delta=1.1e-6)
                    trials = (2, 10)
                else:
                    sides = [float(score["target_omitted_"+k+"_pct"]) for k in ("original", "blur")]
                    self.assertAlmostEqual(float(score["target_pct"]), sum(sides)/2, delta=1.1e-6)
                    trials = (10, 20)
                n = counts[score["file"], score["size"]]
                for group, repeats in zip(("target", "control"), trials):
                    for what in ("_pct", "_tie_pct"):
                        events = float(score[group+what])*n*repeats/100
                        self.assertAlmostEqual(events, round(events), delta=5.1e-9*n*repeats)

    def test_band_bootstrap_repeats_and_weights_tiles(self):
        b = rr.evaluate(*rr.windows(pattern(4), [0], 12))
        data = [b, {k: np.repeat(v, 5, axis=0) for k,v in b.items()}]
        lo, hi = rr.intervals(data, 8)
        np.testing.assert_allclose(lo, [[0,.5]])
        np.testing.assert_allclose(lo, hi)
        self.assertTrue(np.array_equal(rr.intervals(data, 8), rr.intervals(data, 8)))


if __name__ == "__main__":
    unittest.main()
