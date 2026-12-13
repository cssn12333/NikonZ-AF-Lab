"""Independent boundary checks and synthetic registration controls."""

from io import BytesIO
import struct
from unittest import TestCase
from unittest.mock import Mock

import numpy as np

from afnight import geometry as g


class CropTests(TestCase):
    def test_type3_0045_and_malformed_count(self):
        data = bytearray(220)
        for base in (0, 96):
            struct.pack_into("<2sHIH", data, base, b"II", 42, 8, 1)
        struct.pack_into("<HHII", data, 10, 0x8769, 4, 1, 32)
        struct.pack_into("<HHHII", data, 32, 1, 0x927C, 7, 124, 86)
        data[86:96] = b"Nikon\0\2\0\0\0"
        struct.pack_into("<HHII", data, 106, 0x45, 3, 4, 48)
        struct.pack_into("<4H", data, 144, 8, 8, 3984, 2656)
        path = Mock()
        path.open.return_value = BytesIO(data)
        self.assertEqual(g.crop_area(path), (8, 8, 3984, 2656))
        data[110] = 3
        path.open.return_value = BytesIO(data)
        with self.assertRaises(ValueError):
            g.crop_area(path)

    def test_output_window_includes_borders(self):
        fx = (8, 4, 6048, 4032)
        dx = (2, 6064, 4040, 4000, 2672, 1032, 684)
        self.assertEqual(g.nominal_offset(dx, (8, 8, 3984, 2656), fx), (1032, 688))
        with self.assertRaises(ValueError):
            g.nominal_offset(dx, (8, 8, 3984, 2672), fx)

    def test_fx_count_and_unobserved_labels(self):
        r = {(x["mode"], x["model"]): x for x in g.grids()}
        self.assertEqual(r["FX", "fp_full"]["centers_in"], 299)
        self.assertEqual(r["FX", "nfview"]["centers_in"], 299)
        for mode in g.ORDER:
            k = r[mode, "digikam"]
            self.assertEqual((k["first"], k["last"], k["centers_in"]), ("C5", "K19", 135))
            self.assertEqual(k["dk_rect_intersects"], 187)

    def test_exact_boundary_and_m_row_bound(self):
        self.assertFalse(g.intersects((0, 1, 1, 2)))
        self.assertTrue(g.intersects((0, .999, 1, 2)))
        for h in (3400, 4032, 4040, 10**9):
            self.assertGreater(g.dk_rect(287, 4048, h)[1], 1.0937)
            self.assertTrue(g.intersects(g.dk_rect(264, 4048, h)))

    def test_recorded_outside_points(self):
        self.assertEqual(g.z5.label(287), "M12")
        cases = {c["id"]: c for c in g.z5.load_cases()}
        for key, n in ((7735, 0), (7740, 11), (7744, 5)):
            rows = g.rectangle_checks(cases[key], (8, 4, 4032, 4032))
            self.assertEqual(len(rows), n)
            self.assertEqual([r["point"] for r in rows if not r["raw_intersection"]],
                             ["M10", "M11", "M12", "M13"] if key == 7740 else [])
            self.assertTrue(all(r["raw_intersection"] == r["jpeg_intersection"] for r in rows))


class RegistrationTests(TestCase):
    def test_differential_with_projective_terms(self):
        p = np.array([[600., 480.], [760., 140.]])
        H = np.array([[1.2, -.1, 40], [.15, .97, -52], [1e-4, 2e-4, 1.]])
        d = g.local_scale(H, p)
        for i, step in enumerate(np.eye(2) * 1e-3):
            finite = (g.project(H, p + step) - g.project(H, p - step)) / .002
            np.testing.assert_allclose(d[:, i], np.linalg.norm(finite, axis=1), atol=1e-8)

    def test_direct_control_no_model(self):
        points = np.array([[0, 0], [800, 0], [0, 800], [800, 800]])
        ratios = g.direct_scales(points, points * [1.05, .98] + [100, 40])
        self.assertEqual((ratios["direct_x"], ratios["direct_y"]), (1.05, .98))
        self.assertEqual((ratios["lines_x"], ratios["lines_y"]), (2, 2))

    def test_recover_shift_scale_and_negative_control(self):
        try:
            g.backend()
        except ImportError:
            self.skipTest("OpenCV required only for the homography fit")
        rng = np.random.default_rng(511622)
        p = rng.uniform(0, [5700, 3800], size=(480, 2))
        q = p * [.97, 1.01] + [50, -25]
        a = g.registration(p, q, (6048, 4032), (6048, 4032))
        self.assertTrue(a["accepted"])
        self.assertEqual((a["sx"], a["sy"]), (.97, 1.01))
        self.assertLess(a["hold_med_px"], .01)
        self.assertGreater(a["crop_only_med_px"], 35)
        b = g.registration(p, rng.permutation(q), (6048, 4032), (6048, 4032))
        self.assertFalse(b["accepted"])
        c = g.registration(p[:4], q[:4], (6048, 4032), (6048, 4032))
        self.assertFalse(c["accepted"])
