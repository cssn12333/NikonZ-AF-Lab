"""Synthetic checks run offline. Integration checks need the three pinned tables."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from aflab import z8


DATA = Path(__file__).resolve().parents[2] / "private" / "data" / "z8"


def sample(i, score=1, **changes):
    row = dict(frame_in_burst=str(i), shutter_count=str(300+i), burst_id="T",
               frame_phase="STEADY_VALID", focus_result="1", iso="100", shutter_s="1/250",
               fnumber="4", af_x="10", af_y="12", box_w="2", box_h="3",
               box_tenengrad=str(score), hw_lens_enc_clean="9", dma_fallback_flag="0", lens_dist_code="108")
    return {**row, **changes}


class PairTests(unittest.TestCase):
    def test_rejects_gaps_before_filtering(self):
        self.assertEqual(list(z8.adjacent([sample(0), sample(2)])), [])
        for change in (dict(frame_phase="DROP_NO_AF_BOX"), dict(focus_result="0"), dict(iso="200"),
                       dict(box_tenengrad="0"), dict(burst_id="U"), dict(shutter_count="303")):
            seq = [sample(0), sample(1, **change), sample(2)]
            self.assertEqual(list(z8.adjacent(seq)), [])

    def test_pair_retains_original_parity_and_fallback(self):
        pairs = list(z8.adjacent([sample(1, 2), sample(2), sample(3, 3, box_w="3", dma_fallback_flag="1")]))
        self.assertFalse(pairs[0]["even"])
        self.assertTrue(pairs[0]["same"])
        self.assertEqual((pairs[0]["ratio"], pairs[0]["step"]), (2., 0))
        self.assertFalse(pairs[1]["same"])
        self.assertIsNone(pairs[1]["step"])


class SignalTests(unittest.TestCase):
    def test_uneven_drift_and_box_switch(self):
        t = np.arange(80)/20 + .004*np.sin(np.arange(80))
        labels = (np.arange(80) % 3 == 0).astype(int)
        y = 200*labels - 15*t + np.sin(2*np.pi*6.3*t + 1)
        fit = z8.harmonic(t, y, labels)
        self.assertEqual(fit["peak_hz"], 6.3)
        self.assertEqual(fit["band_r2"], 1.)

    def test_against_direct_least_squares(self):
        rng = np.random.default_rng(664)
        t = np.cumsum(rng.uniform(.04, .06, 55))
        y = rng.normal(size=len(t))
        fit = z8.harmonic(t, y)
        phase = 2 * np.pi * t * fit["band_hz"]
        base = np.column_stack((np.ones_like(t), t))
        full = np.column_stack((base, np.sin(phase), np.cos(phase)))
        sse = lambda x: np.linalg.lstsq(x, y, rcond=None)[1].item()
        self.assertAlmostEqual(fit["band_r2"], 1 - sse(full)/sse(base), delta=6e-6)

    def test_alias_and_degeneracy(self):
        t = np.arange(50)/10
        y = np.cos(2*np.pi*6*t)
        np.testing.assert_allclose(y, np.cos(2*np.pi*4*t))
        self.assertIsNone(z8.harmonic(t, y))
        self.assertIsNone(z8.harmonic(t/2, t))
        self.assertIsNone(z8.harmonic(t/2, y, list(range(50))))
        with self.assertRaises(ValueError):
            z8.harmonic(t[::-1], y)

    def test_turns_ignore_flat_steps_not_time(self):
        self.assertEqual(z8.changes([2, 2, 4, 4, 3, 3, 10], 1), 2)
        self.assertEqual(z8.changes([2, 2, 4, 4, 3, 3, 10], 2), 0)
        self.assertEqual(z8.changes([8, 8, 8, 8], 1), 0)


class SourceTests(unittest.TestCase):
    def test_failed_checksum_does_not_overwrite_or_fetch(self):
        with TemporaryDirectory() as temp, patch.object(z8, "build_opener") as mock:
            path = Path(temp)/"frames_cleaned.csv"
            path.write_bytes(b"altered")
            with self.assertRaises(ValueError):
                z8.read_pinned(path.parent, fetch=True)
            self.assertEqual(path.read_bytes(), b"altered")
            mock.assert_not_called()

    def test_offline_default(self):
        with TemporaryDirectory() as temp, patch.object(z8, "build_opener") as mock:
            with self.assertRaises(FileNotFoundError):
                z8.read_pinned(Path(temp))
            mock.assert_not_called()

    @unittest.skipUnless(all((DATA/name).is_file() for name in z8.PINS), "optional pinned Z8 tables absent")
    def test_public_snapshot(self):
        result, tables = z8.compute(DATA)
        self.assertEqual((result["frames"], result["bursts"]), (1651, 34))
        self.assertEqual(result["viltrox"]["mount"], {"Z_THIRD_PARTY":81, "FTZ_F_MOUNT":117, "0x4":1})
        self.assertEqual(result["viltrox"]["flagged_clean_filled"], 24)
        self.assertEqual(result["harmonic"]["recorded"]["n"], 23)
        self.assertEqual(result["harmonic"]["recorded"]["peak_in_band"], 0)
        self.assertEqual(result["rate_60"]["1"]["pooled"], 5.35055)
        self.assertEqual(result["fps60"]["B27"]["age_prefix_n"], 58)
        self.assertEqual(result["fps60"]["B28"]["age_prefix_n"], 103)
        self.assertEqual(result["pf_bird_20"]["sentinel_candidate_n"], 554)
        bins = result["step_bins"]["unchanged_dist"]
        self.assertEqual([(bins[k]["ge2"], bins[k]["n"]) for k in ("zero", "1_to_9", "10_plus")],
                         [(1, 269), (1, 278), (53, 152)])
        self.assertEqual(result["box_contrast"]["same_box"]["higher"], 17)
        pairs = {x["group"]: (x["n"], x["n_ge_2"]) for x in tables["pairs.csv"] if x["subset"] == "same_box"}
        self.assertEqual([pairs["L"+str(i)] for i in range(4)], [(53,0),(60,0),(25,4),(42,4)])
        self.assertEqual(pairs["PF_Birds"], (709,55))
        self.assertEqual([x["burst"] for x in tables["spectrum.csv"] if not x["usable"]], ["B25", "B26"])


if __name__ == "__main__":
    unittest.main()
