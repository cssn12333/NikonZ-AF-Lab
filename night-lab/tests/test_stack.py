import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from scipy.signal import convolve2d

from afnight import stack_metric as sm, stack_scale as scale, stack_source as src, stack_view

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "stack"
DATA = ROOT.parent / "private" / "night" / "focusstack"


def read_csv(name):
    with (EXAMPLE/name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def direct(y):
    """Independent two-dimensional kernels and full complex spectrum."""
    k = np.outer([1, 2, 1], [-1, 0, 1])
    w = np.outer([1, 4, 6, 4, 1], [1, 4, 6, 4, 1])/256
    den = max(float(y.mean()), 1)**2

    def t(a):
        return np.mean(sum(convolve2d(a, kernel, mode="valid")**2 for kernel in [k, k.T]))

    h, width = y.shape
    win = np.outer(np.hanning(h), np.hanning(width))
    field = win*(y-(y*win).sum()/win.sum())
    power = np.abs(np.fft.fft2(field, norm="ortho"))**2
    radius = np.hypot(np.fft.fftfreq(h)[:, None], np.fft.fftfreq(width)[None, :])
    b = power[(radius >= 1/16) & (radius < 1/4)].sum()/(win**2).sum()
    return t(y), t(y)/den, t(convolve2d(y, w, mode="valid"))/den, b/den


class StackMetricTests(unittest.TestCase):
    def test_reference_convolution_and_fft(self):
        rng = np.random.default_rng(12)
        for shape in [(21, 23), (30, 32), (96, 96)]:
            y = rng.integers(0, 256, size=shape)
            np.testing.assert_allclose(sm.measures(y), direct(y), rtol=5e-6)

    def test_gain_with_no_quantization_or_clipping(self):
        y = np.random.default_rng(12).integers(15, 95, size=(70, 81))
        a, b = np.array(sm.measures(y)), np.array(sm.measures(2*y))
        np.testing.assert_allclose(b / a, [4, 1, 1, 1], rtol=1e-6)

    def test_constant_and_invalid(self):
        np.testing.assert_allclose(sm.measures(np.zeros((25, 25))), 0)
        for image in [np.zeros((6, 9)), np.zeros((8, 9, 3)), np.full((12, 13), np.nan)]:
            with self.assertRaises(ValueError):
                sm.measures(image)

    def test_displacements_use_original_curve_and_ties(self):
        r = sm.compare([5, 10, 10, 8], [90, 100, 110, 120], [5, 3, 2, 1])
        self.assertEqual((r["index_clean"], r["index_test"], r["shift"], r["label_shift"]), (2, 4, 2, 2))
        self.assertAlmostEqual(r["loss"], .2)
        self.assertIsNone(sm.compare([0, 0], [5, 3], [1, 2])["loss"])
        with self.assertRaises(ValueError):
            sm.compare([0, 0], [5, 3], [1, np.nan])

    def test_variants_deterministic_and_ordered(self):
        src_image = np.arange(96*96).reshape((96, 96)).astype("uint8")
        cases = list(sm.variants(src_image, 3, 0, 17))
        self.assertEqual([(c, s) for c, s, _ in cases], sm.SCHEDULE)
        self.assertEqual(len(cases), 18)
        for (_, _, a), (_, _, b) in zip(cases, sm.variants(src_image, 3, 0, 17)):
            np.testing.assert_array_equal(a, b)
            self.assertEqual(a.shape, src_image.shape)
        self.assertFalse(np.array_equal(cases[3][2], cases[8][2]))

    def test_regions_and_block_mean(self):
        for h, w in ((480, 640), (624, 832), (2464, 3280)):
            rects = sm.regions(h, w)
            self.assertEqual(len(rects), 9)
            for x, y, side, _ in rects.values():
                self.assertGreaterEqual(min(x, y, w-x-side, h-y-side), 2)
        a = np.arange(64).reshape(8, 8)
        np.testing.assert_allclose(scale.block_mean(a, 4), [[13.5, 17.5], [45.5, 49.5]])
        self.assertEqual(len(list(scale.spatial_fields(a))), 20)

    def test_no_automatic_fetch_or_unverified_input(self):
        with TemporaryDirectory() as root:
            p = Path(root)/"sony.zip"
            with self.assertRaises(FileNotFoundError):
                src.archive(p)
            p.write_bytes(b"incorrect")
            with self.assertRaises(ValueError):
                src.archive(p, fetch=True)
            self.assertEqual(p.read_bytes(), b"incorrect")

    def test_frozen_definition_and_plan(self):
        # Restore the frozen PowerShell line ending if a checkout normalized line endings.
        p = (EXAMPLE / "plan.json").read_text("utf-8").removesuffix("\n").encode() + b"\r\n"
        self.assertEqual(sha256(p).hexdigest(), src.PLAN_HASH)
        plan = json.loads(p)
        self.assertEqual(plan["analysis"]["cases"], list(sm.CASES))
        self.assertEqual(plan["analysis"]["seeds"], list(sm.SEEDS))
        self.assertEqual(plan["bath"]["reference_z_inclusive"], list(src.REFERENCE))
        self.assertEqual(plan["sony"]["holdout"], list(src.HELD))
        for filename, (_, size, digest) in src.SOURCES.items():
            self.assertEqual(plan["files"][filename], dict(bytes=size, sha256=digest))

    def test_local_explorer(self):
        page = stack_view.render(EXAMPLE)
        self.assertEqual(page, (EXAMPLE/"explore.html").read_text("utf-8"))
        self.assertNotIn("@@DATA@@", page)
        self.assertNotIn("<img", page)
        self.assertNotIn("fetch(", page)

    def test_aggregate_cross_checks(self):
        profiles = read_csv("profiles.csv")
        checks = read_csv("scale.csv")
        for row in checks:
            if row["scale"].startswith("point"):
                continue
            q = [r for r in profiles if (r["scene"], r["scale"]) == (row["scene"], row["scale"])]
            self.assertEqual(len(q), 20)
            self.assertEqual(max(q, key=lambda r: float(r[row["metric"]]))["z"], row["z"])
        for row in read_csv("stress.csv"):
            self.assertLessEqual(int(row["same"]), int(row["within1"]))
            self.assertLessEqual(int(row["within1"]), int(row["trials"]))
            self.assertLessEqual(int(row["lost_gt5"]), int(row["loss_n"]))

    @unittest.skipUnless(all((DATA/name).is_file() for name in src.SOURCES), "本地缺少公开研究包")
    def test_real_labels_and_tiny_recalculation(self):
        with src.archive(DATA / "sony.zip") as z:
            scene = src.series(z, "sony03")
            self.assertEqual(scene.skipped, (100,))
            self.assertEqual(len(scene.labels), 99)
            self.assertTrue(np.all(np.diff(scene.labels) < 0))
        with src.archive(DATA / "USAF.zip") as z:
            scene = src.series(z, "USAF_SD")
            scores = [sm.measures(src.gray(z, scene, i)) for i in range(len(scene.labels))]
            self.assertEqual(list(np.argmax(scores, axis=0)+1), [15]*4)


if __name__ == "__main__":
    unittest.main()
