"""Synthetic geometry and signal tests. No photographs or local files required."""
import csv
from functools import lru_cache
import json
from pathlib import Path
import unittest

import numpy as np

from afnight.tri_read import cv2, measure
from afnight.tri_target import squares


@lru_cache(maxsize=4)
def _art(kind):
    # The print has 5 mm of white clearance and dark surroundings.
    art = np.full((901, 901), 224, np.uint8)
    for i, (value, poly) in enumerate(squares()):
        if i >= 2 and kind != "chart":
            break
        coords = np.rint((np.asarray(poly)+45)*10).astype(np.int32)
        cv2.fillPoly(art, [coords], 224 if value else 24)
    if kind == "other":
        random = np.random.default_rng(23)
        art[130:770, 130:770] = cv2.resize(
            np.where(random.random((40, 40)) > .5, 224, 24).astype(np.uint8),
            (640, 640), interpolation=cv2.INTER_NEAREST)
    return art


def scene(sizes=(255, 230, 203), angles=(12, 0, -12), sigma=(.65, .65, .65),
          kinds=("chart", "chart", "chart"), gain=1., noise=0., height=None,
          crowded=False, full=False):
    """Project a known chart by rotation and scaling. Truth used only in assertions."""
    gap = int(max(sizes)*1.65)
    h = int(max(sizes)*1.8)
    w = gap*len(sizes)
    rng = np.random.default_rng(18)
    if crowded:
        frame = rng.integers(20, 151, size=(h, w), dtype=np.uint8)
        for _ in range(8):
            x, y = rng.integers([0, 0], [w-90, h-90])
            cv2.rectangle(frame, (x, y), (x+90, y+90), 20, 3)
    else:
        frame = np.full((h, w), 92, np.uint8)
    truth = []
    for i, side in enumerate(sizes):
        x = int(gap*(.5+i))
        y = h//2 if height is None else height[i]
        truth.append((x, y))
        if kinds[i] is None:
            continue
        t = cv2.getRotationMatrix2D((450, 450), angles[i], side/800.)
        t[:, 2] += (x-450, y-450)
        patch = cv2.warpAffine(_art(kinds[i]), t, (w, h), borderValue=92)
        if sigma[i]:
            patch = cv2.GaussianBlur(patch, (0, 0), sigma[i])
        frame[:, i*gap:(i+1)*gap] = np.where(
            patch[:, i*gap:(i+1)*gap] != 92, patch[:, i*gap:(i+1)*gap], frame[:, i*gap:(i+1)*gap])
    frame = np.uint8(np.clip(frame*gain+rng.normal(0, noise, size=frame.shape), 0, 255))
    if full:
        outer = np.full((4032, 6048), 96, np.uint8)
        outer[1543:1543+h, 1663:1663+w] = frame
        frame = outer
        truth = [(x+1663, y+1543) for x, y in truth]
    return frame, truth


SCENES = {
    "baseline": {},
    "half_gain": dict(gain=.5),
    "dim_noisy": dict(gain=.25, noise=3.),
    "clipped": dict(gain=1.6),
    "dark": dict(gain=.085),
    "busy_background": dict(crowded=True, noise=3.),
    "small_24mp": dict(sizes=(100, 100, 100), full=True),
    "large_24mp": dict(sizes=(720, 675, 590), full=True),
    "large_size_ratio": dict(sizes=(300, 220, 155)),
    "large_y_offset": dict(height=(150, 229, 285), angles=(0, 0, 0)),
    "large_rotation": dict(angles=(25, 0, 0)),
    "missing_right": dict(kinds=("chart", "chart", None)),
    "empty_frame": dict(kinds=("chart", "chart", "empty")),
    "different_print": dict(kinds=("chart", "chart", "other")),
    "same_unrelated_print": dict(kinds=("other",)*3),
    "four_prints": dict(sizes=(200,)*4, angles=(0,)*4, sigma=(.65,)*4, kinds=("chart",)*4),
    "heavy_blur": dict(sigma=(4., 5., 6.)),
    "extreme_blur": dict(sigma=(7., 7., 7.)),
}
for blur in (.5, 1., 1.5, 2., 2.5, 3., 4., 5., 6., 7., 8.):
    SCENES[f"sigma_{blur:.1f}"] = dict(sizes=(255,)*3, sigma=(blur,)*3)


def audit(destination):
    """Development controls, independent of the forward model and holdout."""
    with Path(destination).open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["control", "result", "width_px", "height_px", "max_center_error_px",
                         "max_relative_side_error", "score_left", "score_center", "score_right",
                         "min_edge", "flags_or_reason"])
        for key, options in SCENES.items():
            frame, truth = scene(**options)
            try:
                cards = measure(frame)
            except ValueError as error:
                writer.writerow([key, "rejected", *frame.shape[::-1], *[""]*6, str(error)])
                continue
            sizes = options.get("sizes", (255, 230, 203))
            offset = max(np.hypot(c["x"]-x, c["y"]-y) for c, (x, y) in zip(cards, truth))
            size = max(abs(c["side"]/s-1) for c, s in zip(cards, sizes))
            flags = sorted({flag for card in cards for flag in card["flags"]})
            writer.writerow([key, "warning" if flags else "measured", *frame.shape[::-1],
                             round(float(offset), 4), round(size, 6),
                             *(round(c["score"], 6) for c in cards),
                             round(min(c["edge"] for c in cards), 4), "|".join(flags)])


class TestTriRead(unittest.TestCase):
    def sample(self, key):
        options = SCENES[key]
        gray, truth = scene(**options)
        before = gray.copy()
        result = measure(gray)
        np.testing.assert_array_equal(before, gray)
        self.assertEqual(len(result), 3)
        json.dumps(result, allow_nan=False)
        sizes = options.get("sizes", (255, 230, 203))
        for row, (x, y), side in zip(result, truth, sizes):
            self.assertLess(np.hypot(row["x"]-x, row["y"]-y), 1.5)
            self.assertLess(abs(row["side"]/side-1), .035)
            self.assertGreater(row["contrast"], 0)
            self.assertGreater(row["score"], 0)
            self.assertAlmostEqual(row["score"], row["gradient"]*row["side"]/80)
        return result

    def test_rotation_scale_center_and_output(self):
        result = self.sample("baseline")
        self.assertTrue(all(not row["flags"] for row in result))

    def test_native_scale_24mp(self):
        self.sample("large_24mp")
        for row in self.sample("small_24mp"):
            self.assertIn("undersampled", row["flags"])

    def test_busy_background(self):
        self.sample("busy_background")

    def test_brightness_invariance_is_approximate(self):
        for normal, half in zip(self.sample("baseline"), self.sample("half_gain")):
            self.assertAlmostEqual(half["contrast"]/normal["contrast"], .5, delta=.03)
            self.assertAlmostEqual(half["score"]/normal["score"], 1., delta=.03)

    def test_exposure_warnings_and_darkness(self):
        for row in self.sample("dim_noisy"):
            self.assertIn("low_contrast", row["flags"])
            self.assertGreater(row["noise"], 1)
        for row in self.sample("clipped"):
            self.assertIn("clipping_risk", row["flags"])
        with self.assertRaises(ValueError):
            measure(scene(**SCENES["dark"])[0])

    def test_three_matching_cards_required(self):
        for key in ("missing_right", "empty_frame", "different_print", "four_prints"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                measure(scene(**SCENES[key])[0])

    def test_misplaced_or_cropped(self):
        for key in ("large_size_ratio", "large_y_offset", "large_rotation"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                measure(scene(**SCENES[key])[0])
        with self.assertRaises(ValueError):
            measure(scene()[0][:, 120:])

    def test_increasing_blur_reduces_score_over_working_range(self):
        seq = [self.sample(f"sigma_{s:.1f}") for s in (.5, 1., 1.5, 2., 2.5, 3.)]
        for same_card in zip(*seq):
            self.assertTrue(np.all(np.diff([c["score"] for c in same_card]) < 0))

    def test_heavy_blur_is_flagged_or_rejected(self):
        for row in self.sample("heavy_blur"):
            self.assertIn("weak_frame", row["flags"])
        with self.assertRaises(ValueError):
            measure(scene(**SCENES["extreme_blur"])[0])

    def test_equal_patterns_are_not_proof_of_identity(self):
        # Deliberately document the template-free limitation. A different
        # but repeated pattern also meets the geometry and consistency checks.
        self.sample("same_unrelated_print")

    def test_rebound_at_extreme_blur_is_flagged(self):
        for key in ("sigma_6.0", "sigma_7.0", "sigma_8.0"):
            for row in self.sample(key):
                self.assertIn("weak_frame", row["flags"])

    def test_invalid_input_and_blank(self):
        for wrong in (None, [], np.zeros((512, 1024, 3), np.uint8), np.zeros((80, 800), np.uint8),
                      np.zeros((512, 1024), np.float32), np.full((512, 1024), 190, np.uint8)):
            with self.assertRaises(ValueError):
                measure(wrong)

    def test_noncontiguous_input(self):
        gray, _ = scene()
        normal = measure(gray)
        flipped = measure(gray[:, ::-1])
        for row, other in zip(normal, reversed(flipped)):
            self.assertAlmostEqual(row["x"]+other["x"], gray.shape[1]-1, delta=1)
            self.assertAlmostEqual(row["score"]/other["score"], 1., delta=.02)


if __name__ == "__main__":
    unittest.main()
