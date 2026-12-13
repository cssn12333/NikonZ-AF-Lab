import unittest

from aflab.metric_check import check


class TestSyntheticMetric(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {(r["target_radius"], r["background_radius"], r["noise_sigma"]): r
                    for r in check()}

    def test_background_isolated(self):
        self.assertEqual(len(self.rows), 7)
        for radius in (0.25, 2.6):
            a, b = self.rows[radius, 2.4, 0], self.rows[radius, 0.1, 0]
            for key in ("roi_dx0", "roi_dx20"):
                self.assertEqual(a[key], b[key])
            self.assertLess(a["full"], b["full"])
            self.assertLess(a["roi_dx40"], b["roi_dx40"])

    def test_target_blur_at_fixed_background(self):
        for bg in (0.1, 2.4):
            a, b = self.rows[0.25, bg, 0], self.rows[2.6, bg, 0]
            self.assertLess(b["roi_dx0"], a["roi_dx0"] / 10)
            self.assertLess(b["full"], a["full"])

    def test_rank_reversal(self):
        a, b = self.rows[0.25, 2.4, 0], self.rows[2.6, 0.1, 0]
        for key in ("full", "roi_dx160", "roi_dx240"):
            self.assertGreater(b[key], a[key])
        for key in ("roi_dx0", "roi_dx20", "roi_dx40", "roi_dx80"):
            self.assertLess(b[key], a[key])

    def test_noise_only(self):
        clean = self.rows[2.6, 2.4, 0]["roi_dx0"]
        for sigma in (8, 16, 32):
            rise = self.rows[2.6, 2.4, sigma]["roi_dx0"] - clean
            # Two Sobel kernels each have squared norm 12. Allow sampling
            # variation, rounding and clipping in this fixed example.
            expected = 24 * sigma**2
            self.assertAlmostEqual(rise, expected, delta=expected * 0.05)
        self.assertGreater(self.rows[2.6, 2.4, 32]["roi_dx0"], 3 * clean)


if __name__ == "__main__":
    unittest.main()
