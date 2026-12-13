"""Spacing PSF sampling, schedule isolation, and recount from the published compact trace."""
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import unittest

import numpy as np

from afnight import spacing_check as audit
from afnight import wave

PUBLIC = Path(__file__).resolve().parents[1] / "examples/spacing-check"


class Sampling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        wave.cv2.setNumThreads(1)

    def test_padding_preserves_power_at_every_second_bin(self):
        def power(grid):
            y, x, r, *rest = audit.pupil(150, grid)
            p = np.zeros((grid, grid, 2), np.float32)
            p[y, x, 0] = np.cos(33*r)
            p[y, x, 1] = np.sin(33*r)
            f = wave.cv2.dft(p)
            return (f**2).sum(axis=2)
        small = power(256)
        large = power(512)
        self.assertLess(float(abs(small - large[::2, ::2]).max()) / float(small.max()), 2e-6)
        with self.assertRaises(ValueError):
            audit.pupil(300, 256)

    def test_wider_window_same_single_band_samples(self):
        original, f = wave.monochrome(14, 4.08, 5.936)
        wide, g = wave.monochrome(14, 4.08, 5.936, extent=18)
        self.assertGreater(g, f)
        self.assertEqual((original.shape, wide.shape), ((37,37), (73,73)))
        np.testing.assert_allclose(f * original, g * wide[18:55, 18:55], atol=1e-12)
        self.assertAlmostEqual(audit.tv(original, wide), 1 - f/g, places=10)

    def test_base_keeps_pixels_and_local_binding(self):
        cfg = wave.Setup(35, 4, 1.8, diameter_px=6)
        rig = wave.stand(777777, "field")
        original = wave.polychrome
        pixels, _, minimum = wave.render(cfg, .5, rig, 987654)
        replay, kernels, fractions, lo, hi = audit.renderer("base")(cfg, .5, rig, 987654)
        self.assertTrue(np.array_equal(pixels, replay))
        self.assertEqual(minimum, min(fractions))
        self.assertTrue(all(k.shape == (37,37) for k in kernels))
        self.assertGreater(127*lo, 18.25)
        _, wide, _, low, high = audit.renderer("padded")(cfg, .5, rig, 987654)
        self.assertTrue(all(k.shape == (73,73) for k in wide))
        self.assertEqual((lo/2, hi/2), (low, high))
        self.assertIs(wave.polychrome, original)

    def test_unsupported_aperture_and_bad_tv_shape(self):
        cfg = wave.Setup(35, 1.8, 1.8, diameter_px=6)
        with self.assertRaisesRegex(ValueError, "DFT"):
            audit.renderer("wide")(cfg, .5, wave.stand(777777, "field"), 987654)
        with self.assertRaises(ValueError):
            audit.tv(np.ones((3, 3)), np.ones((4, 4)))


class Trace(unittest.TestCase):
    def test_selection_and_freeze(self):
        jobs = audit.sample()
        self.assertEqual(len({b for b, _, _ in jobs}), 48)
        self.assertEqual(Counter(p for _, p, _ in jobs), {"fixed": 32, "stress": 16})
        for block, panel, archive in jobs:
            self.assertEqual(block[2] in (3, 13), panel == "fixed")
            self.assertEqual(len(archive), 28)
        self.assertEqual(audit.fingerprint(), json.loads((PUBLIC / "frozen.json").read_text("utf8")))

    def test_posthoc_border_case(self):
        with (PUBLIC / "edge.csv").open(encoding="utf8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 15)
        flags = Counter(r["mode"] for r in rows if r["flags_right"])
        self.assertEqual(flags, {"base": 3, "wide": 1})
        for r in rows:
            self.assertFalse(r["flags_left"] or r["flags_middle"])
            self.assertEqual(float(r["edge_right"]) < .62, r["flags_right"] == "weak_frame")

    def test_recount_exposures_and_changes(self):
        runs = defaultdict(dict)
        references = Counter()
        seen = set()
        with gzip.open(PUBLIC / "trace.csv.gz", "rt", encoding="utf8") as f:
            for row in csv.DictReader(f):
                panel, gap, mode = row["panel"], row["gap"], row["mode"]
                key = (panel, gap, mode)
                identity = (row["setup"], row["path"], row["rep"], row["seed"])
                self.assertNotIn(key + identity, seen)
                seen.add(key + identity)
                if row["group"] == "query":
                    runs[key][identity] = row
                else:
                    references[key] += 1
        self.assertEqual((len(seen), sum(references.values()), len(runs)), (11040, 4320, 20))
        with (PUBLIC / "changes.csv").open(encoding="utf8") as f:
            changes = list(csv.DictReader(f))
        self.assertEqual(len(changes), 48)
        for r in changes:
            k = r["method"]
            a, b = [runs[r["panel"], r["gap"], r[side]] for side in ("before", "after")]
            self.assertEqual(a.keys(), b.keys())
            self.assertEqual(len(a), 448 if r["panel"] == "fixed" else 224)
            diff = [j for j in a if a[j][k] != b[j][k]]
            self.assertEqual(len(diff), int(r["changed"]))
            self.assertEqual(len({j[:3] for j in diff}), int(r["affected_blocks"]))
            self.assertEqual(sum(a[j][k] == "unknown" for j in diff), int(r["recovered"]))
            self.assertEqual(sum(b[j][k] == "unknown" for j in diff), int(r["lost"]))

        with (PUBLIC / "summary.csv").open(encoding="utf8") as f:
            summary = list(csv.DictReader(f))
        self.assertEqual(len(summary), 60)
        for row in summary:
            key = row["panel"], row["gap"], row["mode"]
            subset = [t for t in runs[key].values() if row["setup"] in ("pooled", t["setup"])]
            n = int(row["rigs"])
            self.assertEqual(len(subset), 14*n)
            for bucket in ("strong", "small", "zero"):
                rows = [t for t in subset if ("strong" if abs(int(t["demand"])) >= 2
                        else "small" if int(t["demand"]) else "zero") == bucket]
                self.assertEqual(len(rows), int(row[bucket + "_n"]))
                correct = sum(t["display"] == ("near" if int(t["demand"]) > 0
                              else "far" if int(t["demand"]) < 0 else "center") for t in rows)
                self.assertEqual(correct, int(row[bucket + "_correct"]))
                self.assertEqual(sum(t["display"] == "unknown" for t in rows), int(row[bucket + "_unknown"]))


if __name__ == "__main__":
    unittest.main()
