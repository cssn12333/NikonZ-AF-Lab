"""External lens chart. No network, camera, or external PDF required for these tests."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

from afnight import timing, timing_external as ext, timing_external_audit as audit


class GridTests(unittest.TestCase):
    def test_loss_recovery_and_right_censoring(self):
        hits = [False, True, False, True, True, False]
        self.assertEqual(ext.outcome(hits, range(6)), (1, 4, 1))
        self.assertIsNone(ext.suffix(hits))
        self.assertEqual(ext.suffix(hits + [True, True]), 6)
        self.assertEqual(ext.suffix([True, True]), 0)
        self.assertEqual(ext.outcome(hits, (0, 2, 5)), (None, None, 0))
        self.assertEqual(ext.outcome(hits, (1, 3)), (1, 3, 0))
        self.assertIsNone(ext.outcome(hits, (0, 1, 2, 3))[1])
        self.assertFalse(audit.check(hits, "MHMHHM", (0, 1))["quiet_followup"])

    def test_missing_suffix_not_scored_as_success(self):
        row = dict(sign="up", shift_px=0, band_pct=10, ink="center", step_ms=1,
                   first_ms=1.0, pair_ms="", relapse=1, ref_suffix_ms="", first_early="", pair_early="")
        for group in ext.summarize([row]):
            self.assertEqual(group["n"], 1)
            self.assertEqual(group["valid_suffix"], 0)
            self.assertEqual(group["observed_first"], 0)

    def test_threshold_and_unknown_labels(self):
        edge = dict(clipped=0, nearest_pct=9, error_pct=-10, farthest_pct=10)
        over = dict(clipped=0, nearest_pct=11, error_pct=12, farthest_pct=13)
        cut = dict(clipped=1, nearest_pct="", error_pct="", farthest_pct="")
        self.assertEqual(ext.track([edge, over, cut], 10, "center"), [True, False, False])
        self.assertEqual(audit.classify([edge] * 3, 10), "H")
        self.assertEqual(audit.classify([over] * 3, 10), "M")
        for uncertain in (over, cut, dict(edge, farthest_pct=10.01)):
            self.assertEqual(audit.classify([edge, edge, uncertain], 10), "?")


class ChartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = ext.read(ext.HERE / "samples.csv")
        cls.curves, cls.probes = ext.evaluate(cls.rows)
        cls.summary = ext.summarize(cls.probes)
        cls.extra, cls.cases = audit.audit(cls.rows)

    def test_original_files_and_positions(self):
        digests = {
            "protocol.json": "831b3e365ffc6fea941da5c3ff606e67a61d117a6210aadcbbc5bf462566e200",
            "calibration.json": "1267ed5e5d5c82b052424f01df584208d6beb96ae309f8cca6c2287fd4b55d23",
            "samples.csv": "d4709967fd6a8b66bdf91ebc44e3ce4c2f36777cae24a429c302e62b801ab068",
        }
        for name, digest in digests.items():
            data = (ext.HERE / name).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(sha256(data).hexdigest(), digest)
        self.assertEqual(len(self.rows), 6 * 80 * 3)
        self.assertEqual(len(self.curves), 6 * 3 * 3 * 3)
        self.assertEqual(len(self.probes), 6 * 3 * 3 * 3 * (4 + 8 + 16 + 32))
        self.assertEqual(len(self.cases), 360)
        self.assertEqual(len(self.extra), 12)
        with self.assertRaisesRegex(ValueError, "PDF"):
            ext.extract(ext.HERE / "samples.csv")

    def test_damaged_curve_rejected(self):
        damaged = self.rows.copy()
        with self.assertRaises(ValueError):
            ext.group_curves(damaged[:-1])
        for overrides in (dict(start_ma=90), dict(time_ms=0.25), dict(error_pct="nan"), dict(clipped=1)):
            damaged[0] = dict(self.rows[0], **overrides)
            with self.assertRaises(ValueError):
                ext.group_curves(damaged)

    def test_reference_and_primary_counts(self):
        dense = [r for r in self.curves if not r["shift_px"] and r["ink"] == "center" and r["band_pct"] == 10]
        self.assertEqual([r["suffix_ms"] for r in dense], [10.75, 10.25, 11, 10.25, 11.75, 11])
        self.assertEqual(sum(r["clipped"] for r in dense), 28)
        self.assertEqual(sum(r["unknown_crossings"] for r in dense), 45)
        self.assertTrue(all(r["relapse"] for r in dense))
        main = [r for r in self.summary if not r["shift_px"] and r["ink"] == "center"
                and r["band_pct"] == 10 and r["sign"] == "both"]
        self.assertEqual([(r["step_ms"], r["first_early"], r["pair_early"], r["observed_pair"],
                           r["missed_relapse"]) for r in main],
                         [(1, 24, 17, 24, 1), (2, 47, 22, 48, 14), (4, 71, 28, 96, 50),
                          (8, 99, 1, 101, 82)])
        for r in self.summary:
            self.assertEqual(r["valid_suffix"], r["n"])
            self.assertEqual(r["first_early"], r["observed_relapse"] + r["missed_relapse"])
            self.assertLessEqual(r["pair_early"], r["observed_pair"])

    def test_crosscheck_every_nominal_bracket_against_timing(self):
        # The direction is a required but unused field in trial(). Do not fit a camera.
        for r in self.cases:
            step, phase = r["step_ms"], r["phase_ms"]
            tr = timing.trial([timing.Frame("chart", "near_far", "independent", n + 1,
                                           phase + n * step, 0, 0, 0, v)
                               for n, v in enumerate(r["labels"])])
            self.assertEqual((tr.left_ms, tr.right_ms), (r["left_ms"], r["right_ms"]))
            self.assertEqual(r["bracket_miss"], not tr.left_ms < r["dense_first_ms"] <= tr.right_ms)
            self.assertEqual(r["quiet_followup"], tr.observed_after_hit and not tr.relapse)

    def test_two_illustrated_phases_and_conservative_check(self):
        points = {r["phase_ms"]: r for r in self.cases
                  if (r["start_ma"], r["end_ma"], r["step_ms"]) == (70, 190, 4)}
        a, b = points[2.25], points[3.5]
        self.assertEqual((a["strict_labels"], a["strict_pair_early"]), ("HHHHH", 1))
        self.assertEqual((b["strict_labels"], b["strict_miss"], b["left_ms"], b["right_ms"]),
                         ("MMHHH", 1, 7.5, 11.5))
        group = next(r for r in self.extra if (r["band_pct"], r["step_ms"]) == (10, 4))
        self.assertEqual([group[k] for k in ("bracket_miss", "quiet_followup", "quiet_miss",
                                             "strict_followup", "strict_miss", "strict_pair_early")],
                         [55, 75, 54, 12, 5, 7])
        for r in self.cases:
            if r["strict_followup"]:
                self.assertEqual(r["labels"], r["strict_labels"])
                self.assertTrue(r["quiet_followup"])
            if r["strict_miss"]:
                self.assertTrue(r["quiet_miss"])

    def test_offline_replay_and_attribution(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            ext.main(["--out", tmp])
            for name in ("dense.csv", "phases.csv", "summary.csv", "posthoc.csv",
                         "posthoc_cases.csv", "results.svg"):
                self.assertEqual((Path(tmp) / name).read_text("utf-8"), (ext.HERE / name).read_text("utf-8"))
            svg = ElementTree.parse(Path(tmp) / "results.svg")
            credit = svg.findtext("{http://www.w3.org/2000/svg}metadata")
            self.assertIn("10.1038/s41598-019-48900-z", credit)
            self.assertIn("creativecommons.org/licenses/by/4.0/", credit)


if __name__ == "__main__":
    unittest.main()
